# -*- coding: utf-8 -*-
"""GENESIS - suite de herramientas para agentes e IA verificada integrada.

Cubre: API de lectura/escritura del AST, reparacion y refactorizacion
verificadas, explicaciones de errores generadas y comprobadas, bucle IA
verificado integrado en el pipeline/CLI, ciclo completo del agente programador
(escribe, compila, ejecuta pruebas, lee errores y se corrige), LSP completo
(definicion, referencias, rename, code actions, hover, completado,
diagnosticos) y MCP propio por stdio.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(RAIZ, '..', 'src')
TOOLS = os.path.join(SRC, 'tools')
for _sub in ('', 'parser', 'semantica', 'ir', 'compiler', 'tools'):
    _p = os.path.abspath(os.path.join(SRC, _sub))
    if _p not in sys.path:
        sys.path.insert(0, _p)

from gen_parser import parsear  # noqa: E402
from gen_tipos import analiza  # noqa: E402
from diagnostico import analiza_fuente  # noqa: E402
from ast_api import (  # noqa: E402
    ast_a_json, ast_desde_json, ast_a_dict, ast_resumen, carga_ast, clona_ast,
    edita_ast, guarda_ast, recorre, busca, renombra_ast, simbolos,
    sustituye_nodo, valida_ast)
from gen_repair import (  # noqa: E402
    repara, sugerencias_reparacion, refactoriza_renombrar,
    refactoriza_anota_tipo)
from gen_explica import explica_texto, verifica_explicacion  # noqa: E402
from gen_ia_loop import (  # noqa: E402
    aplica_ia_ssa, bucle_ia_verificado, resumen_ia, verifica_regla_compilador)
from gen_agente import (  # noqa: E402
    ejecuta_agente, extrae_codigo, normaliza_prueba)
from gen_opt_ssa import optimiza_ssa  # noqa: E402
from gen_parser import lex  # noqa: E402
import gen_lsp as LSP  # noqa: E402
import gen_mcp as MCP  # noqa: E402

CLI = os.path.join(TOOLS, 'gen_cli.py')
CODIGO = ('module t;\n'
          'fn suma(a: i32, b: i32) -> i32 { let q: i32 = a + b; return q; }\n'
          'fn doble(x: i32) -> i32 { return x + x; }\n'
          'fn main() -> i32 { let total = suma(2, 3); return total; }\n')
MAL = 'module t;\nfn main() -> i32 { let q = 3; return r; }\n'


def _pos_de(texto, aguja, aparicion=1):
    """Posicion LSP 0-based de una aguja en el texto."""
    i = -1
    for _ in range(aparicion):
        i = texto.index(aguja, i + 1)
    antes = texto[:i]
    linea = antes.count('\n')
    col = i - (antes.rfind('\n') + 1)
    return {'line': linea, 'character': col}


def _aplica_workspace_edit(texto, edits):
    """Aplica ediciones LSP (rangos 0-based) de atras adelante."""
    def offset(line, ch):
        lineas = texto.split('\n')
        return sum(len(l) + 1 for l in lineas[:line]) + ch
    for ed in sorted(edits, key=lambda e: (e['range']['start']['line'],
                                           e['range']['start']['character']), reverse=True):
        ini = offset(ed['range']['start']['line'], ed['range']['start']['character'])
        fin = offset(ed['range']['end']['line'], ed['range']['end']['character'])
        texto = texto[:ini] + ed['newText'] + texto[fin:]
    return texto


def prueba_ast_api():
    ast = parsear(CODIGO)
    res = ast_resumen(ast)
    yield ('AST API lee y resume', res['funciones'] == ['suma', 'doble', 'main']
           and res['simbolos'] >= 8, res)
    js = ast_a_json(ast)
    ast2 = ast_desde_json(js)
    yield ('AST API ida y vuelta JSON conserva nodos',
           ast_a_dict(ast2) == ast_a_dict(ast) and ast_resumen(ast2) == res,
           ast_resumen(ast2))
    yield ('AST API recorre y busca nodos',
           len(busca(ast, 'fn')) == 3 and len(busca(ast, 'id')) > 5
           and any(n.kind == 'return' for n in recorre(ast)), len(busca(ast, 'id')))
    syms = simbolos(ast)
    yield ('AST API tabla de simbolos con spans',
           any(s['nombre'] == 'suma' and s['clase'] == 'fn' and s['span'] for s in syms)
           and any(s['nombre'] == 'q' and s['clase'] == 'let' and s['ambito'] == 'suma' for s in syms),
           syms[:3])
    d = tempfile.mkdtemp(prefix='genesis_ast_')
    try:
        ruta = os.path.join(d, 'programa.ast.json')
        guarda_ast(ast, ruta)
        cargado = carga_ast(ruta, es_archivo=True)
        yield ('AST API guarda y carga AST desde archivo JSON',
               ast_a_dict(cargado) == ast_a_dict(ast) and os.path.isfile(ruta), ruta)
        gen = os.path.join(d, 'p.gen')
        open(gen, 'w', encoding='utf-8').write(CODIGO)
        cargado_gen = carga_ast(gen, es_archivo=True)
        yield ('AST API carga desde archivo .gen', len(busca(cargado_gen, 'fn')) == 3, gen)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    clon = edita_ast(ast, lambda a: renombra_ast(a, 'suma', 'sumar'))
    analiza(clon)
    yield ('AST API edita clon sin mutar el original',
           ast_resumen(clon)['funciones'] == ['sumar', 'doble', 'main']
           and ast_resumen(ast)['funciones'] == ['suma', 'doble', 'main'],
           ast_resumen(clon))
    # sustitucion de nodo por identidad
    ret = busca(ast, 'return')[0]
    from gen_parser import Nodo
    nuevo_ret = Nodo('return', span=ret.span,
                     valor=Nodo('num', span=ret.span, valor=7))
    sustituye_nodo(ast, ret, nuevo_ret)
    d_ast, d_sem = valida_ast(ast)
    yield ('AST API sustituye nodo y valida', not d_ast and not d_sem,
           '%r %r' % (d_ast, d_sem))
    yield ('AST API clona AST de forma independiente',
           clona_ast(ast) is not ast and ast_a_dict(clona_ast(ast)) == ast_a_dict(ast), 'ok')


def prueba_reparacion_refactor():
    r = repara(MAL)
    yield ('repara variable no declarada y verifica',
           r['cambios'] and r['nueva_verificada']
           and not analiza_fuente(r['texto'])[0]
           and 'return q;' in r['texto'], r.get('titulo'))
    yield ('repara no declarada: sugerencias verificadas',
           len(sugerencias_reparacion(MAL)) >= 1
           and all(not analiza_fuente(t)[0] for _, t in sugerencias_reparacion(MAL)),
           sugerencias_reparacion(MAL))
    falta = 'module t;\nfn f() -> i32 { let x = 1; }\nfn main() -> i32 = 0\n'
    r2 = repara(falta)
    yield ('repara retorno faltante y verifica',
           r2['nueva_verificada'] and 'return 0;' in r2['texto']
           and not analiza_fuente(r2['texto'])[0], r2.get('titulo'))
    match = 'module t;\nfn main() -> i32 { let x = 1; match x { 1 => println("uno") } return 0; }\n'
    r3 = repara(match)
    yield ('repara match no exhaustivo con comodin',
           r3['nueva_verificada'] and '_ =>' in r3['texto']
           and not analiza_fuente(r3['texto'])[0], r3.get('titulo'))
    sinpunto = 'module t;\nfn main() -> i32 { let x = 3; return x }\n'
    r4 = repara(sinpunto)
    yield ('repara punto y coma faltante',
           r4['nueva_verificada'] and 'return x;' in r4['texto'].replace('return x ;', 'return x;')
           and not analiza_fuente(r4['texto'])[0], r4.get('titulo'))
    rb = repara(CODIGO)
    yield ('repara no toca codigo valido',
           rb['nueva_verificada'] and not rb['cambios'] and rb['texto'] == CODIGO, rb.get('titulo'))
    ref = refactoriza_renombrar(CODIGO, 'suma', 'sumar')
    ok = ref['nueva_verificada'] and not analiza_fuente(ref['texto'])[0]
    ok = ok and 'fn sumar(' in ref['texto'] and 'sumar(2, 3)' in ref['texto']
    ok = ok and 'fn suma(' not in ref['texto']
    yield ('refactor renombrar funcion verificado', ok, ref.get('diagnosticos'))
    try:
        refactoriza_renombrar(CODIGO, 'suma', 'fn')
        rechazado = False
    except ValueError:
        rechazado = True
    yield ('refactor rechaza nombre reservado', rechazado, 'fn')
    anot = refactoriza_anota_tipo('module t;\nfn main() -> i32 { let x = 3; return x; }\n')
    yield ('refactor anota tipo de let y verifica',
           anot['cambios'] and anot['nueva_verificada']
           and 'let x: i32 = 3;' in anot['texto']
           and not analiza_fuente(anot['texto'])[0], anot)
    ref_mal = refactoriza_renombrar(MAL, 'q', 'numero')
    yield ('refactor no empeora codigo con errores',
           ref_mal['cambios'] and len(ref_mal['diagnosticos']) <= 1, ref_mal.get('diagnosticos'))


def prueba_explicaciones():
    exps = explica_texto(MAL)
    yield ('explica diagnostico real y lo comprueba',
           len(exps) == 1 and exps[0]['comprobada'] and exps[0]['reparacion_verificada']
           and exps[0]['causa'] and exps[0]['sugerencia']
           and verifica_explicacion(exps[0], MAL), exps)
    sinrep = 'module t;\nfn main() -> i32 { return x; }\n'
    exps2 = explica_texto(sinrep)
    yield ('explica todos los diagnosticos aunque no haya reparacion',
           len(exps2) >= 1 and all(e['comprobada'] for e in exps2)
           and all(verifica_explicacion(e, sinrep) for e in exps2),
           [(e['codigo'], e['comprobada'], e.get('reparacion_verificada')) for e in exps2])
    falso = dict(exps[0])
    falso['mensaje'] = 'mensaje inventado'
    yield ('explicacion inventada no pasa la comprobacion',
           not verifica_explicacion(falso, MAL), falso['mensaje'])
    exp_syn = explica_texto('module t;\nfn main() -> i32 { let x = 3; return x }\n')
    yield ('explica error de sintaxis con causa y sugerencia',
           len(exp_syn) == 1 and exp_syn[0]['fase'] == 'sintaxis'
           and exp_syn[0]['comprobada'] and exp_syn[0]['reparacion_verificada'], exp_syn)
    valido = explica_texto(CODIGO)
    yield ('explica devuelve lista vacia sin errores', valido == [], valido)


def prueba_bucle_ia():
    datos = bucle_ia_verificado()
    yield ('bucle IA acepta reglas equivalentes y rechaza malas',
           len(datos['aceptadas']) == 25 and len(datos['rechazadas']) == 10
           and all(r['verificada'] for r in datos['aceptadas'])
           and all('motivo' in r and 'contraejemplo' in r['motivo'] for r in datos['rechazadas']),
           (len(datos['aceptadas']), len(datos['rechazadas'])))
    res = resumen_ia()
    yield ('bucle IA identifica reglas aplicables al SSA',
           '(x + 0) => x' in res['aplicables']
           and '(x * 1) => x' in res['aplicables']
           and '(x * 0) => 0' in res['aplicables']
           and '(x * 2) => (x + x)' in res['aplicables']
           and '(x * -1) => (0 - x)' in res['aplicables'], res)
    yield ('reglas aceptadas pasan por el compilador (tipos, IR, SSA)',
           all(verifica_regla_compilador((r['origen'], r['destino']))
               for r in datos['aceptadas'] if r['origen'][1] == ('x',)),
           'ok')
    ssa = ('fn f() -> i32 {\n'
           '    %t1 = const 0\n'
           '    %t2 = + %a, %t1\n'
           '    ret %t2\n'
           '}\n')
    nueva, cambios = aplica_ia_ssa(ssa)
    yield ('aplica reglas IA verificadas sobre SSA',
           cambios == 1 and '%t2 = alias %a' in nueva, nueva)
    ssa_mul = ('fn f() -> i32 {\n'
               '    %t1 = const 0\n'
               '    %t2 = * %a, %t1\n'
               '    ret %t2\n'
               '}\n')
    nueva_mul, cambios_mul = aplica_ia_ssa(ssa_mul)
    yield ('aplica x*0 -> 0 verificado',
           cambios_mul == 1 and '%t2 = const 0' in nueva_mul, nueva_mul)
    # integracion real en el optimizador SSA (por defecto)
    opt = optimiza_ssa(ssa)
    yield ('bucle IA integrado en optimiza_ssa por defecto',
           opt.startswith('; opt-ssa:') and 'ret %a' in opt
           and ' = + ' not in opt and '= alias' not in opt, opt)
    from gen_ssa import a_ssa
    from gen_ir import a_ir
    from gen_verificador import verificar_ir
    ast = parsear(CODIGO)
    analiza(ast)
    ssa_real = a_ssa(a_ir(ast))
    opt_real = optimiza_ssa(ssa_real)
    yield ('optimiza_ssa con IA produce SSA valida',
           verificar_ir(opt_real, exigir_ssa=True) == [] and 'call' not in opt_real
           and 'const 5' in opt_real, opt_real)


def prueba_agente():
    bruto = ('Aqui esta el programa:\n```genesis\n'
             'module t;\nfn main() -> i32 = 42\n```\nListo.')
    yield ('agente extrae codigo de bloque markdown',
           extrae_codigo(bruto) == 'module t;\nfn main() -> i32 = 42\n',
           extrae_codigo(bruto))
    sin_punto = 'module main\nfn main() -> i32 { return 1; }\n'
    yield ('agente completa punto y coma del module',
           extrae_codigo(sin_punto) == 'module main;\nfn main() -> i32 { return 1; }\n',
           extrae_codigo(sin_punto))
    sin_cerrar = '```genesis\nmodule t;\nfn main() -> i32 = 3;\n'
    yield ('agente extrae codigo de bloque markdown sin cerrar',
           extrae_codigo(sin_cerrar) == 'module t;\nfn main() -> i32 = 3;\n',
           extrae_codigo(sin_cerrar))
    p = normaliza_prueba('nombre=suma;rc=5;stdout=5;args=2 3', 0)
    yield ('agente normaliza prueba de CLI',
           p['nombre'] == 'suma' and p['rc'] == 5 and p['args'] == ['2', '3']
           and p['stdout'] == '5', p)

    llamadas = []
    respuestas = [
        '```genesis\nmodule t;\nfn main() -> i32 { return z; }\n```',
        'module t;\nfn main() -> i32 { return 1; }\n',
        'module t;\nfn main() -> i32 { return 42; }\n',
    ]
    it = iter(respuestas)

    def gen(msgs):
        llamadas.append(msgs)
        return next(it)

    r = ejecuta_agente(tarea='Devuelve 42',
                       pruebas=[{'nombre': 'retorno 42', 'rc': 42}],
                       generador=gen, max_intentos=4)
    fases = [h['fase'] for h in r['historial']]
    yield ('agente escribe, compila, prueba y se corrige hasta pasar',
           r['ok'] and r['intentos'] == 3 and fases == ['compilacion', 'pruebas', 'ok']
           and len(r['historial'][0]['diagnosticos']) >= 1
           and r['historial'][1]['pruebas'][0]['rc'] == 1
           and not r['historial'][1]['pruebas'][0]['ok']
           and r['pruebas'][0]['ok'] and r['pruebas'][0]['rc'] == 42
           and r['fuente'].strip().endswith('return 42; }'),
           (r.get('ok'), r.get('intentos'), r.get('motivo'), fases))
    yield ('agente pasa diagnosticos y fallos de prueba como retroalimentacion',
           len(llamadas) == 3
           and 'SEM001' in llamadas[1][-1]['content']
           and 'no declarado' in llamadas[1][-1]['content']
           and 'retorno 42' in llamadas[2][-1]['content']
           and 'codigo de salida 1' in llamadas[2][-1]['content'],
           [len(llamadas), llamadas[1][-1]['content'][:90],
            llamadas[2][-1]['content'][:90]])

    def generador_caido(mensajes):
        raise RuntimeError('modelo caido')

    rf = ejecuta_agente(tarea='fallo', generador=generador_caido, max_intentos=2)
    yield ('agente informa fallo del generador y cuenta el intento',
           not rf['ok'] and rf['intentos'] == 1 and len(rf['historial']) == 1
           and rf['historial'][0]['fase'] == 'generador'
           and 'modelo caido' in (rf.get('motivo') or ''),
           (rf.get('ok'), rf.get('intentos'), rf.get('motivo'), rf['historial']))
    re = ejecuta_agente(tarea='vacio', generador=lambda m: '', max_intentos=2)
    yield ('agente informa respuesta vacia del generador',
           not re['ok'] and re['intentos'] == 1 and len(re['historial']) == 1
           and re['historial'][0]['fase'] == 'generador'
           and 'vacio' in (re.get('motivo') or ''),
           (re.get('ok'), re.get('intentos'), re.get('motivo'), re['historial']))

    codigo_via = 'module t;\nfn main() -> i32 { let x = 40; return x + 2; }\n'
    rechazos = []
    for kwargs in ({'via': 'cuda'}, {'opt': 9}):
        try:
            ejecuta_agente(texto_inicial=codigo_via, pruebas=[{'rc': 42}], **kwargs)
            rechazos.append(None)
        except ValueError as e:
            rechazos.append(str(e))
    yield ('agente rechaza via u opt invalidos',
           len(rechazos) == 2 and rechazos[0] and 'via invalida' in rechazos[0]
           and rechazos[1] and 'opt invalido' in rechazos[1], rechazos)
    for via in ('llvm', 'ssa', 'ssa-opt'):
        rv = ejecuta_agente(
            tarea='Devuelve 42 por %s' % via, texto_inicial=codigo_via,
            pruebas=[{'nombre': 'retorno 42', 'rc': 42}], via=via)
        yield ('agente compila, ejecuta y prueba via %s' % via,
               rv['ok'] and rv['via'] == via and rv['intentos'] == 1
               and rv['historial'][0]['fase'] == 'ok'
               and rv['pruebas'][0]['ok'] and rv['pruebas'][0]['rc'] == 42,
               (rv.get('ok'), rv.get('via'), rv.get('intentos'),
                rv.get('motivo'), rv.get('errores')))

    programa_argv = (
        'module t;\n'
        'fn main() -> i32 {\n'
        '    let a = argv(1);\n'
        '    let b = argv(2);\n'
        '    println("{}", a + b);\n'
        '    return a + b;\n'
        '}\n')
    r2 = ejecuta_agente(
        tarea='suma argumentos', pruebas=[
            {'nombre': '2+3', 'args': ['2', '3'], 'rc': 5, 'stdout': '5'},
            {'nombre': '7+8', 'args': ['7', '8'], 'rc': 15, 'stdout': '15'}],
        generador=lambda m: programa_argv)
    yield ('agente ejecuta varias pruebas con argv y stdout',
           r2['ok'] and r2['intentos'] == 1 and len(r2['pruebas']) == 2
           and all(x['ok'] for x in r2['pruebas'])
           and r2['pruebas'][0]['stdout'].strip() == '5', r2.get('pruebas'))

    r3 = ejecuta_agente(texto_inicial=MAL,
                        pruebas=[{'nombre': 'retorno 3', 'rc': 3}],
                        max_intentos=3)
    yield ('agente sin modelo repara borrador con reparacion local verificada',
           r3['ok'] and r3['intentos'] == 2
           and r3['historial'][0]['fase'] == 'compilacion'
           and r3['historial'][1]['origen'] == 'reparacion_local'
           and 'return q;' in r3['fuente'] and r3['pruebas'][0]['rc'] == 3,
           (r3.get('ok'), r3.get('intentos'), r3.get('motivo'),
            [h.get('origen') for h in r3['historial']]))

    siempre_mal = lambda m: 'module t;\nfn main() -> i32 { return 1; }\n'
    r4 = ejecuta_agente(pruebas=[{'nombre': 'espera 9', 'rc': 9}],
                        generador=siempre_mal, max_intentos=2)
    yield ('agente se detiene al agotar intentos sin declarar exito',
           not r4['ok'] and r4['intentos'] == 2 and len(r4['historial']) == 2
           and 'agotaron' in (r4.get('motivo') or '')
           and r4['pruebas'][0]['rc'] == 1,
           (r4.get('ok'), r4.get('intentos'), r4.get('motivo')))

    r5 = ejecuta_agente(texto_inicial=MAL, pruebas=[{'rc': 3}],
                        reparar=False, max_intentos=2)
    yield ('agente sin generador informa fallo de compilacion',
           not r5['ok'] and r5['intentos'] == 1 and bool(r5['diagnosticos'])
           and 'sin reparacion' in (r5.get('motivo') or ''),
           r5.get('motivo'))

    try:
        ejecuta_agente(tarea='sin codigo ni generador')
        falta_gen = False
    except ValueError:
        falta_gen = True
    yield ('agente exige codigo inicial o generador', falta_gen, 'ok')

    try:
        ejecuta_agente(texto_inicial='module t;\nfn main() -> i32 = 0;\n')
        falta_prueba = False
    except ValueError as e:
        falta_prueba = 'prueba' in str(e) and 'borrador' in str(e)
    yield ('agente exige prueba en modo borrador', falta_prueba, 'ok')

    borrador_largo = (
        'module t;\n'
        'fn suma(a: i32, b: i32) -> i32 { return a + b; }\n'
        'fn main() -> i32 {\n'
        '    let a = 1;\n'
        '    let b = 2;\n'
        '    return suma(a, b);\n'
        '}\n')
    r_encoge = ejecuta_agente(
        texto_inicial=borrador_largo,
        pruebas=[{'nombre': 'retorno 6', 'rc': 6}],
        generador=lambda m: 'module t;\nfn main() -> i32 = 6;\n',
        max_intentos=2)
    yield ('agente rechaza soluciones que encogen el programa',
           not r_encoge['ok']
           and 'encoge' in (r_encoge.get('motivo') or '')
           and 'fn suma' in r_encoge['fuente'],
           (r_encoge.get('ok'), r_encoge.get('motivo'), r_encoge.get('fuente')))

    import http.server
    import threading
    peticiones = []
    respuestas_http = [
        'module t;\nfn main() -> i32 { return 0; }\n',
        '```genesis\nmodule t;\nfn main() -> i32 { return 7; }\n```',
    ]

    class Manejador(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers.get('Content-Length', '0'))
            cuerpo = json.loads(self.rfile.read(n).decode('utf-8'))
            peticiones.append({'ruta': self.path, 'cuerpo': cuerpo,
                               'auth': self.headers.get('Authorization')})
            i = min(len(peticiones) - 1, len(respuestas_http) - 1)
            datos = json.dumps({'choices': [
                {'message': {'content': respuestas_http[i]}}]}).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(datos)))
            self.end_headers()
            self.wfile.write(datos)

        def log_message(self, *args):
            pass

    servidor = http.server.HTTPServer(('127.0.0.1', 0), Manejador)
    hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()
    try:
        puerto = servidor.server_address[1]
        r6 = ejecuta_agente(
            tarea='Devuelve 7', pruebas=[{'nombre': 'siete', 'rc': 7}],
            url='http://127.0.0.1:%d/v1' % puerto, modelo='modelo-prueba',
            api_key='clave-prueba', max_intentos=3, timeout_llm=10)
    finally:
        servidor.shutdown()
        servidor.server_close()
    yield ('agente usa modelo OpenAI local y se corrige con el fallo',
           r6['ok'] and r6['intentos'] == 2 and len(peticiones) == 2
           and peticiones[0]['ruta'] == '/v1/chat/completions'
           and peticiones[0]['cuerpo']['model'] == 'modelo-prueba'
           and peticiones[0]['auth'] == 'Bearer clave-prueba'
           and 'fallaron las pruebas' in peticiones[1]['cuerpo']['messages'][-1]['content']
           and 'esperaba 7' in peticiones[1]['cuerpo']['messages'][-1]['content'],
           (r6.get('ok'), r6.get('intentos'), len(peticiones), r6.get('motivo')))

    class ManejadorRazonamiento(Manejador):
        def do_POST(self):
            n = int(self.headers.get('Content-Length', '0'))
            self.rfile.read(n)
            datos = json.dumps({'choices': [{'message': {
                'content': '',
                'reasoning': 'Pienso la respuesta.\n```genesis\nmodule t;\n'
                             'fn main() -> i32 { return 5; }\n```'}}]}).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(datos)))
            self.end_headers()
            self.wfile.write(datos)

    servidor_r = http.server.HTTPServer(('127.0.0.1', 0), ManejadorRazonamiento)
    hilo_r = threading.Thread(target=servidor_r.serve_forever, daemon=True)
    hilo_r.start()
    try:
        puerto_r = servidor_r.server_address[1]
        rr = ejecuta_agente(
            tarea='Devuelve 5', pruebas=[{'nombre': 'cinco', 'rc': 5}],
            url='http://127.0.0.1:%d/v1' % puerto_r, modelo='modelo-razona',
            max_intentos=1, timeout_llm=10)
    finally:
        servidor_r.shutdown()
        servidor_r.server_close()
    yield ('agente extrae codigo del campo reasoning si content esta vacio',
           rr['ok'] and rr['intentos'] == 1
           and rr['fuente'] == 'module t;\nfn main() -> i32 { return 5; }\n',
           (rr.get('ok'), rr.get('intentos'), rr.get('motivo'), rr.get('fuente')))


def prueba_lsp_unidad():
    pos_suma = _pos_de(CODIGO, 'suma(2, 3)', 1)
    pos_suma['character'] += 1
    d = LSP.definicion(CODIGO, 'file:///t.gen', pos_suma)
    yield ('LSP ir a definicion de funcion',
           d and d['range']['start']['line'] == 1 and d['range']['start']['character'] == 3, d)
    pos_q = _pos_de(CODIGO, 'q: i32')
    dq = LSP.definicion(CODIGO, 'file:///t.gen', {'line': pos_q['line'], 'character': pos_q['character'] + 1})
    yield ('LSP ir a definicion de variable local',
           dq and dq['range']['start']['line'] == pos_q['line']
           and dq['range']['start']['character'] == pos_q['character'], dq)
    refs = LSP.referencias(CODIGO, 'file:///t.gen', pos_suma)
    yield ('LSP referencias de funcion',
           len(refs) == 2 and all(r['range']['start']['line'] in (1, 3) for r in refs), refs)
    dos = ('module t;\n'
           'fn f() -> i32 { let x = 1; return x; }\n'
           'fn g() -> i32 { let x = 2; return x; }\n')
    pos_xg = _pos_de(dos, 'x;', 2)
    refs_x = LSP.referencias(dos, 'file:///d.gen', {'line': pos_xg['line'], 'character': pos_xg['character']})
    yield ('LSP referencias locales respetan ambito',
           len(refs_x) == 2 and all(r['range']['start']['line'] == 2 for r in refs_x), refs_x)
    edit, err = LSP.renombrar(CODIGO, 'file:///t.gen', pos_suma, 'sumar')
    yield ('LSP rename de funcion devuelve edit valido',
           err is None and edit and 'file:///t.gen' in edit['changes']
           and len(edit['changes']['file:///t.gen']) == 2, err or edit)
    nuevo = _aplica_workspace_edit(CODIGO, edit['changes']['file:///t.gen']) if edit else ''
    yield ('LSP rename produce codigo sin diagnosticos',
           nuevo and not analiza_fuente(nuevo)[0]
           and 'fn sumar(' in nuevo and 'sumar(2, 3)' in nuevo, nuevo)
    edit_x, err_x = LSP.renombrar(dos, 'file:///d.gen', {'line': pos_xg['line'], 'character': pos_xg['character']}, 'valor')
    nuevo_x = _aplica_workspace_edit(dos, edit_x['changes']['file:///d.gen']) if edit_x else ''
    yield ('LSP rename local no toca otra funcion',
           err_x is None and nuevo_x.count('valor') == 2 and 'let x = 1' in nuevo_x
           and not analiza_fuente(nuevo_x)[0], nuevo_x)
    edit_malo, err_malo = LSP.renombrar(CODIGO, 'file:///t.gen', pos_suma, 'fn')
    yield ('LSP rename rechaza nombres invalidos o reservados',
           edit_malo is None and bool(err_malo), err_malo)
    h = LSP.hover(CODIGO, 'file:///t.gen', pos_suma)
    yield ('LSP hover muestra simbolo y tipo',
           h and 'suma' in h['contents']['value'] and 'fn' in h['contents']['value']
           and 'i32' in h['contents']['value'], h)
    hk = LSP.hover(CODIGO, 'file:///t.gen', _pos_de(CODIGO, 'return total'))
    yield ('LSP hover de palabra clave', hk and 'return' in hk['contents']['value'], hk)
    comp = LSP.completado(CODIGO, 'file:///t.gen', _pos_de(CODIGO, 'total'))
    labels = [i['label'] for i in comp['items']]
    yield ('LSP autocompletado contextual incluye simbolos y palabras clave',
           'suma' in labels and 'doble' in labels and 'let' in labels and 'total' in labels,
           labels[:10])
    mal_pos = _pos_de(MAL, 'r;')
    acts = LSP.code_actions(MAL, 'file:///mal.gen')
    yield ('LSP code actions ofrece quickfix verificado',
           any(a['kind'] == 'quickfix' for a in acts), [a['title'] for a in acts])
    qa = [a for a in acts if a['kind'] == 'quickfix'][0]
    texto_fix = _aplica_workspace_edit(MAL, qa['edit']['changes']['file:///mal.gen'])
    yield ('LSP quickfix aplicado elimina diagnosticos',
           not analiza_fuente(texto_fix)[0], texto_fix)
    feo = 'module t;\nfn main() -> i32 {\nreturn 0;\n}\n'
    acts_f = LSP.code_actions(feo, 'file:///feo.gen')
    yield ('LSP code actions ofrece formatear',
           any(a['kind'].startswith('source') for a in acts_f), [a['title'] for a in acts_f])
    diags = LSP.diagnosticos_lsp(MAL, 'mal.gen')
    yield ('LSP diagnosticos con rango',
           len(diags) == 1 and diags[0]['code'] == 'SEM001', diags)


def _lsp_protocolo():
    def marco(obj):
        cuerpo = json.dumps(obj).encode('utf-8')
        return b'Content-Length: %d\r\n\r\n' % len(cuerpo) + cuerpo
    p = subprocess.Popen([sys.executable, os.path.join(TOOLS, 'gen_lsp.py')],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE)
    uri = 'file:///t.gen'
    pos_suma = _pos_de(CODIGO, 'suma(2, 3)')
    pos_suma['character'] += 1
    mensajes = [
        {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'capabilities': {}}},
        {'jsonrpc': '2.0', 'method': 'textDocument/didOpen', 'params': {'textDocument': {
            'uri': uri, 'languageId': 'genesis', 'version': 1, 'text': CODIGO}}},
        {'jsonrpc': '2.0', 'id': 2, 'method': 'textDocument/definition',
         'params': {'textDocument': {'uri': uri}, 'position': pos_suma}},
        {'jsonrpc': '2.0', 'id': 3, 'method': 'textDocument/references',
         'params': {'textDocument': {'uri': uri}, 'position': pos_suma,
                    'context': {'includeDeclaration': True}}},
        {'jsonrpc': '2.0', 'id': 4, 'method': 'textDocument/rename',
         'params': {'textDocument': {'uri': uri}, 'position': pos_suma, 'newName': 'sumar'}},
        {'jsonrpc': '2.0', 'id': 5, 'method': 'textDocument/codeAction',
         'params': {'textDocument': {'uri': uri}, 'range': {'start': {'line': 0, 'character': 0},
                                                            'end': {'line': 0, 'character': 1}},
                    'context': {'diagnostics': []}, 'only': ['quickfix']}},
        {'jsonrpc': '2.0', 'id': 6, 'method': 'textDocument/completion',
         'params': {'textDocument': {'uri': uri}, 'position': pos_suma}},
        {'jsonrpc': '2.0', 'id': 7, 'method': 'textDocument/hover',
         'params': {'textDocument': {'uri': uri}, 'position': pos_suma}},
        {'jsonrpc': '2.0', 'id': 8, 'method': 'shutdown'},
        {'jsonrpc': '2.0', 'method': 'exit'},
    ]
    salida, err = p.communicate(b''.join(marco(m) for m in mensajes), timeout=30)
    respuestas = {}
    notificaciones = []
    i = 0
    while i < len(salida):
        fin = salida.find(b'\r\n\r\n', i)
        if fin < 0:
            break
        cab = salida[i:fin].decode('ascii', 'replace')
        largo = 0
        for l in cab.split('\r\n'):
            if l.lower().startswith('content-length:'):
                largo = int(l.split(':', 1)[1].strip())
        cuerpo = salida[fin + 4:fin + 4 + largo]
        try:
            obj = json.loads(cuerpo.decode('utf-8'))
        except Exception:
            break
        if obj.get('id') is not None:
            respuestas[obj['id']] = obj
        else:
            notificaciones.append(obj)
        i = fin + 4 + largo
    return respuestas, notificaciones, err, p.returncode


def prueba_lsp_protocolo():
    resp, notis, err, rc = _lsp_protocolo()
    caps = (resp.get(1) or {}).get('result', {}).get('capabilities', {})
    yield ('LSP protocolo: capabilities completas',
           caps.get('definitionProvider') and caps.get('referencesProvider')
           and caps.get('renameProvider') and caps.get('codeActionProvider')
           and caps.get('hoverProvider') and caps.get('completionProvider'), caps)
    yield ('LSP protocolo: publica diagnosticos al abrir',
           any(n.get('method') == 'textDocument/publishDiagnostics'
               and n['params']['uri'] == 'file:///t.gen'
               and n['params']['diagnostics'] == [] for n in notis), notis)
    d = (resp.get(2) or {}).get('result')
    yield ('LSP protocolo: definition', d and d['range']['start']['line'] == 1, d)
    refs = (resp.get(3) or {}).get('result') or []
    yield ('LSP protocolo: references', len(refs) == 2, refs)
    ren = (resp.get(4) or {}).get('result')
    yield ('LSP protocolo: rename', ren and len(ren['changes'][uri_ok]) == 2, ren)
    acts = (resp.get(5) or {}).get('result')
    yield ('LSP protocolo: codeAction', isinstance(acts, list), acts)
    items = ((resp.get(6) or {}).get('result') or {}).get('items') or []
    yield ('LSP protocolo: completion', any(i.get('label') == 'suma' for i in items), len(items))
    hov = (resp.get(7) or {}).get('result')
    yield ('LSP protocolo: hover', hov and 'suma' in hov['contents']['value'], hov)
    yield ('LSP protocolo: cierra limpio', rc == 0, (rc, err[:120]))


uri_ok = 'file:///t.gen'


def _mcp_stdout(entrada):
    p = subprocess.Popen([sys.executable, os.path.join(TOOLS, 'gen_mcp.py')],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE)
    salida, err = p.communicate(entrada, timeout=30)
    objs = []
    for linea in salida.decode('utf-8', 'replace').splitlines():
        linea = linea.strip()
        if linea:
            try:
                objs.append(json.loads(linea))
            except Exception:
                pass
    return objs, err, p.returncode


def prueba_mcp_directo():
    nombres = [t['name'] for t in MCP.HERRAMIENTAS]
    esperados = ['genesis_check', 'genesis_ast', 'genesis_ast_edit', 'genesis_format',
                 'genesis_repair', 'genesis_refactor', 'genesis_explain',
                 'genesis_optimize', 'genesis_ai_loop', 'genesis_agent']
    yield ('MCP declara herramientas para agentes',
           all(n in nombres for n in esperados)
           and all(t.get('description') and t.get('inputSchema', {}).get('type') == 'object'
                   for t in MCP.HERRAMIENTAS), nombres)
    chk = json.loads(MCP.ejecuta('genesis_check', {'texto': CODIGO}))
    yield ('MCP genesis_check valido', chk['ok'] and chk['diagnosticos'] == [] and chk['tiene_ir'], chk)
    chk_mal = json.loads(MCP.ejecuta('genesis_check', {'texto': MAL, 'ruta': 'x.gen'}))
    yield ('MCP genesis_check con error', not chk_mal['ok'] and chk_mal['diagnosticos'][0]['codigo'] == 'SEM001',
           chk_mal['diagnosticos'])
    ast_res = json.loads(MCP.ejecuta('genesis_ast', {'texto': CODIGO, 'formato': 'resumen'}))
    ast_json = json.loads(MCP.ejecuta('genesis_ast', {'texto': CODIGO, 'formato': 'json'}))
    ast_syms = json.loads(MCP.ejecuta('genesis_ast', {'texto': CODIGO, 'formato': 'simbolos'}))
    yield ('MCP genesis_ast lee resumen, JSON y simbolos',
           ast_res['funciones'] == ['suma', 'doble', 'main'] and ast_json.get('kind') == 'programa'
           and any(s['nombre'] == 'suma' for s in ast_syms), (ast_res, len(ast_syms)))
    ed = json.loads(MCP.ejecuta('genesis_ast_edit', {'texto': CODIGO, 'operacion': 'renombrar',
                                                    'viejo': 'suma', 'nuevo': 'sumar'}))
    yield ('MCP genesis_ast_edit edita y valida AST',
           ed['valido'] and ed['cambios'] >= 2
           and 'sumar' in json.dumps(ed['ast']), ed['cambios'])
    fmt = json.loads(MCP.ejecuta('genesis_format', {'texto': 'module t;\nfn main() -> i32 {\nreturn 0;\n}\n'}))
    yield ('MCP genesis_format formatea', '    return 0;' in fmt['texto'], fmt)
    rep = json.loads(MCP.ejecuta('genesis_repair', {'texto': MAL}))
    yield ('MCP genesis_repair verifica reparacion',
           rep['nueva_verificada'] and 'return q;' in rep['texto'], rep.get('titulo'))
    ref = json.loads(MCP.ejecuta('genesis_refactor', {'texto': CODIGO, 'operacion': 'renombrar',
                                                     'viejo': 'suma', 'nuevo': 'sumar'}))
    ref2 = json.loads(MCP.ejecuta('genesis_refactor', {'texto': 'module t;\nfn main() -> i32 { let x = 3; return x; }\n',
                                                      'operacion': 'anotar_tipos'}))
    yield ('MCP genesis_refactor renombra y anota tipos verificados',
           ref['nueva_verificada'] and 'fn sumar(' in ref['texto']
           and ref2['nueva_verificada'] and 'let x: i32' in ref2['texto'], (ref.get('nueva_verificada'), ref2.get('nueva_verificada')))
    exp = json.loads(MCP.ejecuta('genesis_explain', {'texto': MAL}))
    yield ('MCP genesis_explain genera y comprueba explicaciones',
           exp['hay_errores'] and exp['todas_comprobadas']
           and exp['explicaciones'][0]['causa'] and exp['explicaciones'][0]['reparacion_verificada'], exp)
    opt = json.loads(MCP.ejecuta('genesis_optimize', {'texto': CODIGO}))
    yield ('MCP genesis_optimize integra el bucle IA',
           opt['ok'] and opt['cambios'] >= 1 and 'const 5' in opt['ssa_optimizada']
           and opt['ia']['aceptadas'] == 25, (opt.get('cambios'), opt.get('ia')))
    ia = json.loads(MCP.ejecuta('genesis_ai_loop', {}))
    yield ('MCP genesis_ai_loop devuelve reglas verificadas',
           ia['resumen']['aceptadas'] == 25 and ia['resumen']['rechazadas'] == 10
           and len(ia['aceptadas']) == 25, ia['resumen'])
    ag = json.loads(MCP.ejecuta('genesis_agent', {
        'texto': MAL, 'pruebas': [{'nombre': 'tres', 'rc': 3}], 'max_intentos': 3}))
    yield ('MCP genesis_agent completa el ciclo con reparacion y pruebas',
           ag['ok'] and ag['intentos'] == 2 and ag['pruebas'][0]['rc'] == 3
           and 'return q;' in ag['fuente'],
           (ag.get('ok'), ag.get('intentos'), ag.get('motivo')))
    ag_ssa = json.loads(MCP.ejecuta('genesis_agent', {
        'texto': 'module t;\nfn main() -> i32 = 42\n',
        'pruebas': [{'rc': 42}], 'via': 'ssa'}))
    yield ('MCP genesis_agent usa via ssa',
           ag_ssa['ok'] and ag_ssa['via'] == 'ssa' and ag_ssa['pruebas'][0]['rc'] == 42,
           (ag_ssa.get('ok'), ag_ssa.get('via'), ag_ssa.get('motivo')))
    try:
        MCP.ejecuta('genesis_agent', {'texto': CODIGO, 'via': 'cuda'})
        via_mala = False
    except ValueError as e:
        via_mala = 'via invalida' in str(e)
    yield ('MCP genesis_agent rechaza via invalida', via_mala, 'ok')
    try:
        MCP.ejecuta('genesis_agent', {'texto': CODIGO, 'pruebas': 'rc=0'})
        pruebas_malas = False
    except TypeError as e:
        pruebas_malas = 'pruebas' in str(e)
    yield ('MCP genesis_agent exige pruebas en lista', pruebas_malas, 'ok')
    try:
        MCP.ejecuta('genesis_agent', {'texto': CODIGO})
        mcp_sin_prueba = False
    except ValueError as e:
        mcp_sin_prueba = 'prueba' in str(e)
    yield ('MCP genesis_agent exige prueba con borrador', mcp_sin_prueba, 'ok')
    try:
        MCP.ejecuta('genesis_check', {'texto': 123})
        raro = False
    except Exception:
        raro = True
    yield ('MCP errores de entrada se manejan', raro, 'ok')


def prueba_mcp_protocolo():
    peticiones = [
        {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize',
         'params': {'protocolVersion': '2025-06-18', 'capabilities': {}}},
        {'jsonrpc': '2.0', 'method': 'notifications/initialized', 'params': {}},
        {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'},
        {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call',
         'params': {'name': 'genesis_check', 'arguments': {'texto': CODIGO}}},
        {'jsonrpc': '2.0', 'id': 4, 'method': 'tools/call',
         'params': {'name': 'genesis_repair', 'arguments': {'texto': MAL}}},
        {'jsonrpc': '2.0', 'id': 5, 'method': 'tools/call',
         'params': {'name': 'genesis_explain', 'arguments': {'texto': MAL}}},
        {'jsonrpc': '2.0', 'id': 6, 'method': 'tools/call',
         'params': {'name': 'genesis_ai_loop', 'arguments': {'texto': CODIGO}}},
        {'jsonrpc': '2.0', 'id': 7, 'method': 'tools/call',
         'params': {'name': 'genesis_inexistente', 'arguments': {}}},
        {'jsonrpc': '2.0', 'id': 8, 'method': 'ping'},
        {'jsonrpc': '2.0', 'method': 'exit'},
    ]
    entrada = ''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in peticiones).encode('utf-8')
    objs, err, rc = _mcp_stdout(entrada)
    resp = {o.get('id'): o for o in objs if o.get('id') is not None}
    init = (resp.get(1) or {}).get('result', {})
    yield ('MCP protocolo: initialize con capabilities tools',
           init.get('protocolVersion') == '2025-06-18' and 'tools' in init.get('capabilities', {})
           and init.get('serverInfo', {}).get('name') == 'genesis-mcp', init)
    tools = ((resp.get(2) or {}).get('result') or {}).get('tools') or []
    yield ('MCP protocolo: tools/list', len(tools) == len(MCP.HERRAMIENTAS)
           and any(t['name'] == 'genesis_repair' for t in tools)
           and any(t['name'] == 'genesis_agent' for t in tools), len(tools))
    def contenido(i):
        res = (resp.get(i) or {}).get('result') or {}
        return res, (res.get('content') or [{}])[0].get('text', '')
    r3, t3 = contenido(3)
    r4, t4 = contenido(4)
    r5, t5 = contenido(5)
    r6, t6 = contenido(6)
    yield ('MCP protocolo: tools/call check',
           not r3.get('isError') and json.loads(t3)['ok'], t3[:120])
    yield ('MCP protocolo: tools/call repair',
           not r4.get('isError') and json.loads(t4)['nueva_verificada'], t4[:120])
    yield ('MCP protocolo: tools/call explain',
           not r5.get('isError') and json.loads(t5)['todas_comprobadas'], t5[:120])
    ia = json.loads(t6) if t6 else {}
    yield ('MCP protocolo: tools/call ai_loop con optimizacion',
           not r6.get('isError') and ia.get('optimizacion', {}).get('ok')
           and ia['resumen']['aceptadas'] == 25, t6[:120])
    r7, t7 = contenido(7)
    yield ('MCP protocolo: herramienta desconocida devuelve isError',
           r7.get('isError') and 'desconocida' in t7, t7)
    yield ('MCP protocolo: ping y cierre limpio',
           (resp.get(8) or {}).get('result') == {} and rc == 0, (rc, err[:120]))


def _cli(*args, cwd=None):
    r = subprocess.run([sys.executable, CLI] + list(args), capture_output=True,
                       text=True, cwd=cwd)
    return r.returncode, r.stdout.replace('\r\n', '\n'), r.stderr


def prueba_cli_agentes():
    d = tempfile.mkdtemp(prefix='genesis_agentes_cli_')
    try:
        valido = os.path.join(d, 'valido.gen')
        malo = os.path.join(d, 'malo.gen')
        feo = os.path.join(d, 'feo.gen')
        open(valido, 'w', encoding='utf-8').write(CODIGO)
        open(malo, 'w', encoding='utf-8').write(MAL)
        open(feo, 'w', encoding='utf-8').write('module t;\nfn main() -> i32 {\nreturn 0;\n}\n')
        rc, out, err = _cli('explain', malo, '--json')
        ej = json.loads(out) if out.strip().startswith('{') else {}
        yield ('CLI explain --json explica y comprueba',
               rc == 0 and ej.get('todas_comprobadas') and len(ej.get('explicaciones', [])) == 1,
               (rc, out[:120], err[:120]))
        rc, out, err = _cli('repair', malo, '--json')
        rj = json.loads(out) if out.strip().startswith('{') else {}
        yield ('CLI repair --json repara verificado',
               rc == 0 and rj.get('nueva_verificada') and 'return q;' in rj.get('texto', ''),
               (rc, out[:120], err[:120]))
        rc, out, err = _cli('repair', malo, '--write')
        rc2, out2, _ = _cli('check', malo)
        yield ('CLI repair --write deja el archivo valido',
               rc == 0 and rc2 == 0 and out2.startswith('OK'), (rc, rc2, out2[:80]))
        rc, out, err = _cli('refactor', valido, 'rename', 'suma', 'sumar', '--json')
        rj = json.loads(out) if out.strip().startswith('{') else {}
        yield ('CLI refactor rename verificado',
               rc == 0 and rj.get('nueva_verificada') and 'fn sumar(' in rj.get('texto', ''),
               (rc, out[:120], err[:120]))
        rc, out, err = _cli('ast', valido, '--formato', 'simbolos')
        syms = json.loads(out) if out.strip().startswith('[') else []
        yield ('CLI ast lee simbolos del AST',
               rc == 0 and any(s['nombre'] == 'suma' for s in syms), (rc, out[:100], err[:100]))
        rc, out, err = _cli('ast', valido, '--guardar', os.path.join(d, 'v.ast.json'))
        rc2, out2, _ = _cli('ast', os.path.join(d, 'v.ast.json'), '--formato', 'resumen')
        yield ('CLI ast guarda y recarga AST JSON',
               rc == 0 and rc2 == 0 and json.loads(out2)['funciones'] == ['suma', 'doble', 'main'],
               (rc, rc2, out2[:100]))
        rc, out, err = _cli('emit', 'ssa-opt', valido)
        yield ('CLI emit ssa-opt integra bucle IA en el pipeline',
               rc == 0 and 'opt-ssa:' in out and 'const 5' in out, (rc, out[:160], err[:120]))
        rc, out, err = _cli('profile', valido)
        pj = json.loads(out) if out.strip().startswith('{') else {}
        yield ('CLI profile informa reglas IA verificadas',
               rc == 0 and pj.get('ia_verificada', {}).get('reglas_aceptadas') == 25
               and pj.get('rc') == 5, (rc, pj.get('ia_verificada'), pj.get('rc'), err[:120]))
        rc, out, err = _cli('fmt', feo)
        yield ('CLI fmt formatea', rc == 0 and '    return 0;' in out, (rc, out[:80], err[:80]))
        ag_malo = os.path.join(d, 'agente_malo.gen')
        ag_bueno = os.path.join(d, 'agente_bueno.gen')
        ag_via = os.path.join(d, 'agente_via.gen')
        open(ag_malo, 'w', encoding='utf-8').write(MAL)
        open(ag_via, 'w', encoding='utf-8').write('module t;\nfn main() -> i32 = 42\n')
        rc, out, err = _cli('agent', '--borrador', ag_malo, '--prueba', 'rc=3',
                            '--json', '--salida', ag_bueno)
        aj = json.loads(out) if out.strip().startswith('{') else {}
        yield ('CLI agent repara, compila, prueba y guarda el resultado',
               rc == 0 and aj.get('ok') and aj.get('intentos') == 2
               and os.path.isfile(ag_bueno)
               and 'return q;' in open(ag_bueno, encoding='utf-8').read(),
               (rc, aj.get('ok'), aj.get('intentos'), aj.get('motivo'), err[:100]))
        rc, out, err = _cli('agent', '--borrador', ag_via, '--prueba', 'rc=42',
                            '--via', 'ssa-opt', '--json')
        av = json.loads(out) if out.strip().startswith('{') else {}
        yield ('CLI agent usa via ssa-opt',
               rc == 0 and av.get('ok') and av.get('via') == 'ssa-opt'
               and av.get('pruebas', [{}])[0].get('rc') == 42,
               (rc, av.get('ok'), av.get('via'), av.get('motivo'), err[:100]))
        rc, out, err = _cli('agent', '--borrador', ag_malo, '--prueba', 'rc=3',
                            '--sin-reparacion', '--json')
        af = json.loads(out) if out.strip().startswith('{') else {}
        yield ('CLI agent informa fallo en JSON',
               rc == 1 and af.get('ok') is False and af.get('intentos') == 1
               and bool(af.get('motivo')) and bool(af.get('diagnosticos')),
               (rc, af.get('ok'), af.get('intentos'), af.get('motivo'), err[:100]))
        rc, out, err = _cli('agent')
        yield ('CLI agent exige tarea o borrador',
               rc == 2 and 'uso:' in err, (rc, err[:100]))
        rc, out, err = _cli('agent', '--borrador', ag_via, '--json')
        yield ('CLI agent exige prueba en modo borrador',
               rc == 2 and 'prueba' in err and not out.strip(),
               (rc, err[:120]))
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main():
    pruebas = []
    for grupo in (prueba_ast_api, prueba_reparacion_refactor, prueba_explicaciones,
                  prueba_bucle_ia, prueba_agente, prueba_lsp_unidad,
                  prueba_lsp_protocolo, prueba_mcp_directo, prueba_mcp_protocolo,
                  prueba_cli_agentes):
        pruebas.extend(grupo())
    fallos = 0
    for nombre, ok, detalle in pruebas:
        print(('OK     ' if ok else 'FALLO  ') + nombre)
        if not ok:
            print('       ' + str(detalle))
            fallos += 1
    print()
    print('Agentes e IA verificada: %d pruebas · %d fallos' % (len(pruebas), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
