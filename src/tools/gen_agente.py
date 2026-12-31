# -*- coding: utf-8 -*-
"""GENESIS - agente programador con ciclo completo verificado.

El agente escribe (o parte de) un programa GENESIS, lo compila con el pipeline
real del compilador, ejecuta las pruebas contra el ejecutable generado, lee
los diagnosticos o fallos de prueba y propone una correccion. Repite hasta que
todas las pruebas pasan o se agota el numero de intentos.

El generador de codigo es una funcion `generador(mensajes) -> str` con el
formato de mensajes de chat. Por defecto se puede usar un modelo local
compatible con OpenAI (`generador_openai`), configurado con `--url`/`--modelo`
o con las variables `GENESIS_LLM_URL`, `GENESIS_LLM_MODEL` y
`GENESIS_LLM_API_KEY`. Sin modelo, el ciclo puede partir de un borrador
(`texto_inicial`) y corregir errores conocidos con `gen_repair.repara`.

Nada se declara correcto sin compilar el programa y ejecutar sus pruebas.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from urllib.parse import urlparse

RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.abspath(os.path.join(RAIZ, '..'))
for _sub in ('', 'parser', 'semantica', 'ir', 'tools', 'compiler'):
    _p = os.path.join(SRC, _sub) if _sub else SRC
    if _p not in sys.path:
        sys.path.insert(0, _p)

from diagnostico import analiza_fuente, desde_excepcion  # noqa: E402

_VIA_VALIDAS = ('c', 'llvm', 'ssa', 'ssa-opt')

SISTEMA_PROMPT = """Eres un agente programador de GENESIS. Escribes programas completos y validos.
Responde SOLO con el codigo del programa, sin explicaciones ni texto adicional.
No muestres razonamiento ni analices en voz alta: empieza directamente por `module`.
No uses bloques markdown ni texto antes o despues del codigo.

Forma basica de GENESIS:
module nombre;
fn suma(a: i32, b: i32) -> i32 = a + b;
fn main() -> i32 {
    let mut total = 0;
    for i in 1..101 {
        total += i;
    }
    println("{}", total);
    return total;
}

Notas:
- La primera linea es `module nombre;` con punto y coma obligatorio.
- Usa `let mut` para variables que se reasignan.
- `argv(i)` lee el argumento i como i32; el argumento 0 es el nombre del programa.
- `println("{}", valor)` imprime un valor; el programa debe tener `fn main() -> i32`.
- El valor de retorno de `main` es el codigo de salida del ejecutable.
- No inventes funciones que no existan; usa solo lo que necesites y comprueba los tipos.
"""


def _normaliza_codigo(texto):
    if texto is None:
        return ''
    t = str(texto).replace('\ufeff', '').replace('\r\n', '\n').replace('\r', '\n')
    t = t.strip()
    return (t + '\n') if t else ''


def _completa_module(texto):
    """Anade el `;` si el modelo escribio `module nombre` sin punto y coma."""
    return re.sub(r'(?m)^(\s*module\s+[A-Za-z_]\w*)[ \t]*(?=\n|$)', r'\1;', texto, count=1)


def extrae_codigo(texto):
    """Extrae el programa GENESIS de una respuesta con o sin bloques markdown."""
    if not isinstance(texto, str):
        return ''
    t = texto.replace('\ufeff', '').replace('\r\n', '\n').replace('\r', '\n')
    bloques = re.findall(r'```[^\n]*\n(.*?)```', t, re.S)
    if not bloques:
        m = re.search(r'```[^\n]*\n(.*)', t, re.S)
        if m:
            bloques = [m.group(1)]
    if bloques:
        for b in bloques:
            if re.search(r'(?m)^\s*(module|fn)\b', b):
                return _normaliza_codigo(_completa_module(b))
        return _normaliza_codigo(_completa_module(bloques[0]))
    m = re.search(r'(?m)^\s*module\s+[A-Za-z_]\w*\s*;?', t)
    if m and m.start() > 0:
        t = t[m.start():]
    return _normaliza_codigo(_completa_module(t))


def parsea_prueba(texto):
    """Convierte una prueba de CLI (`rc=42;stdout=hola`) o JSON en dict normal."""
    if isinstance(texto, dict):
        return dict(texto)
    s = str(texto).strip()
    if not s:
        raise ValueError('prueba vacia')
    if s.startswith('{'):
        datos = json.loads(s)
        if not isinstance(datos, dict):
            raise ValueError('la prueba JSON debe ser un objeto')
        return datos
    datos = {}
    for parte in s.split(';'):
        if not parte.strip():
            continue
        if '=' not in parte:
            raise ValueError('prueba invalida (use clave=valor): %r' % parte.strip())
        clave, valor = parte.split('=', 1)
        clave = clave.strip()
        valor = valor.strip()
        if clave == 'args':
            datos['args'] = valor.split()
        elif clave == 'rc':
            datos['rc'] = int(valor)
        elif clave == 'timeout':
            datos['timeout'] = float(valor)
        elif clave in ('nombre', 'stdout', 'stderr', 'entrada'):
            datos[clave] = valor
        else:
            raise ValueError('campo de prueba desconocido: %r' % clave)
    return datos


def normaliza_prueba(prueba, indice=0, timeout=10.0):
    """Normaliza una prueba a un dict completo con valores por defecto."""
    datos = parsea_prueba(prueba) if isinstance(prueba, str) else dict(prueba or {})
    args = datos.get('args', [])
    if isinstance(args, str):
        args = args.split()
    elif args is None:
        args = []
    else:
        args = [str(a) for a in args]
    rc = datos.get('rc', 0)
    if rc is not None:
        rc = int(rc)
    salida = {
        'nombre': str(datos.get('nombre') or 'prueba %d' % (indice + 1)),
        'args': args,
        'rc': rc,
        'timeout': float(datos.get('timeout', timeout)),
    }
    if 'stdout' in datos and datos['stdout'] is not None:
        salida['stdout'] = str(datos['stdout'])
    if 'stderr' in datos and datos['stderr'] is not None:
        salida['stderr'] = str(datos['stderr'])
    if 'entrada' in datos and datos['entrada'] is not None:
        salida['entrada'] = str(datos['entrada'])
    return salida


<<<<<<< HEAD
_ENDPOINTS_CONFIABLES = {'api.openai.com', 'localhost', '127.0.0.1', '::1'}


def _host_endpoint(url):
    from urllib.parse import urlparse
    p = urlparse(url)
    return (p.hostname or '').lower()


def _endpoint_privado(host):
    if host.startswith('10.') or host.startswith('192.168.') or host.startswith('127.'):
        return True
    if host.startswith('172.'):
        try:
            n = int(host.split('.')[1])
            return 16 <= n <= 31
        except Exception:
            return False
    return host in ('localhost', '::1')


def _endpoint_permite_clave(endpoint):
    if os.environ.get('GENESIS_LLM_ALLOW_UNSAFE_ENDPOINT') == '1':
        return True
    host = _host_endpoint(endpoint)
    if host in _ENDPOINTS_CONFIABLES or _endpoint_privado(host):
        return True
    return False
=======
_ENDPOINTS_PERMITIDOS_BASE = ('api.openai.com', '127.0.0.1', 'localhost', '::1')


def _endpoints_permitidos():
    """Lista blanca de hosts; se amplia con GENESIS_LLM_ENDPOINTS_PERMITIDOS."""
    hosts = set(_ENDPOINTS_PERMITIDOS_BASE)
    extra = os.environ.get('GENESIS_LLM_ENDPOINTS_PERMITIDOS', '')
    for h in extra.split(','):
        h = (h or '').strip().lower()
        if h:
            hosts.add(h)
    return hosts
>>>>>>> origin/buffy/p0-ssa-completa


def _url_chat(url):
    u = (url or '').strip().rstrip('/')
    if not u:
        raise ValueError('URL del modelo vacia')
    if u.endswith('/chat/completions'):
        return u
    if u.endswith('/v1'):
        return u + '/chat/completions'
    return u + '/v1/chat/completions'


def _valida_endpoint(url):
    endpoint = _url_chat(url)
    p = urlparse(endpoint)
    if p.scheme not in ('http', 'https'):
        raise ValueError('URL del modelo debe usar http o https')
    host = (p.hostname or '').lower()
    permitidos = _endpoints_permitidos()
    if not host or host not in permitidos:
        raise ValueError(
            'endpoint no permitido: %s (permitidos: %s; amplie con '
            'GENESIS_LLM_ENDPOINTS_PERMITIDOS)' % (
                host or '?', ', '.join(sorted(permitidos))))
    return endpoint


def generador_openai(url, modelo=None, api_key=None, timeout=120,
                     sistema=None, max_tokens=4096):
    """Devuelve un generador que consulta un modelo compatible con OpenAI."""
    endpoint = _valida_endpoint(url)
    host_endpoint = (urlparse(endpoint).hostname or '').lower()

    def generador(mensajes):
        cuerpo = {
            'model': modelo or os.environ.get('GENESIS_LLM_MODEL', 'qwen4'),
            'messages': mensajes,
            'max_tokens': max_tokens,
            'temperature': 0.2,
        }
        cabeceras = {'Content-Type': 'application/json'}
        clave = api_key or os.environ.get('GENESIS_LLM_API_KEY')
        # OPENAI_API_KEY solo se envia al endpoint oficial de OpenAI.
        if not clave and host_endpoint == 'api.openai.com':
            clave = os.environ.get('OPENAI_API_KEY')
        if clave:
            if not _endpoint_permite_clave(endpoint):
                raise ValueError(
                    'rechazado: no se envia API key a endpoint no confiable: %s '
                    '(usa localhost/red privada/api.openai.com o GENESIS_LLM_ALLOW_UNSAFE_ENDPOINT=1)' % endpoint)
            cabeceras['Authorization'] = 'Bearer ' + clave
        pet = urllib.request.Request(
            endpoint, data=json.dumps(cuerpo, ensure_ascii=False).encode('utf-8'),
            headers=cabeceras, method='POST')
        with urllib.request.urlopen(pet, timeout=timeout) as resp:
            datos = json.loads(resp.read().decode('utf-8'))
        try:
            msg = datos['choices'][0]['message']
        except (KeyError, IndexError, TypeError):
            raise RuntimeError('respuesta del modelo sin choices[0].message')
        contenido = (msg.get('content') or '').strip()
        if not contenido:
            for clave in ('reasoning_content', 'reasoning', 'thinking'):
                extra = (msg.get(clave) or '').strip()
                if extra and re.search(r'(?m)^\s*(module|fn)\b', extra):
                    contenido = extra
                    break
        if not contenido:
            raise RuntimeError('el modelo devolvio una respuesta vacia')
        return contenido

    return generador


def _formatea_pruebas(pruebas):
    lineas = []
    for i, p in enumerate(pruebas):
        partes = []
        if p.get('args'):
            partes.append('argv=%s' % ' '.join(repr(a) for a in p['args']))
        if p.get('rc') is not None:
            partes.append('codigo_retorno=%d' % p['rc'])
        if 'stdout' in p:
            partes.append('stdout=%r' % p['stdout'])
        if 'stderr' in p:
            partes.append('stderr=%r' % p['stderr'])
        if 'entrada' in p:
            partes.append('entrada_stdin=%r' % p['entrada'])
        lineas.append('%d. %s: %s' % (i + 1, p['nombre'], ', '.join(partes) or 'ejecucion'))
    return '\n'.join(lineas)


def _mensajes_iniciales(tarea, pruebas):
    t = (tarea or '').strip() or 'Escribe un programa GENESIS valido que cumpla las pruebas.'
    return [
        {'role': 'system', 'content': SISTEMA_PROMPT},
        {'role': 'user', 'content': (
            'Tarea:\n%s\n\nPruebas que debe pasar el ejecutable:\n%s\n\n'
            'Escribe el programa GENESIS completo.' % (t, _formatea_pruebas(pruebas)))},
    ]


def _mensajes_reintento(base, codigo, feedback):
    return list(base) + [
        {'role': 'assistant', 'content': '```genesis\n%s```' % codigo.strip()},
        {'role': 'user', 'content': (
            '%s\n\nCorrige el programa y responde SOLO con el codigo GENESIS actualizado.'
            % feedback)},
    ]


def _guarda_diagnosticos(res, diags):
    res['diagnosticos'] = [d.to_dict() for d in diags]
    res['errores'] = [str(d) for d in diags]


def _pide_generador(generador, mensajes):
    """Pide codigo al modelo; devuelve (codigo, motivo_fallo, error)."""
    try:
        bruto = generador(mensajes)
    except Exception as e:
        return None, 'fallo del generador: %s' % e, str(e)
    codigo = extrae_codigo(bruto)
    if not codigo:
        return None, 'el modelo devolvio codigo vacio', 'respuesta vacia'
    return codigo, None, None


def _entrada_generador(intento, motivo, error):
    return {'intento': intento, 'origen': 'modelo', 'fase': 'generador',
            'ok': False, 'texto': '', 'diagnosticos': [], 'pruebas': [],
            'errores': [error], 'feedback': motivo}


def _compila_codigo(texto, directorio, via='c', opt=2, ruta='<agente>'):
    """Ejecuta frontend, IR y backend real hasta producir un ejecutable."""
    res = {'ok': False, 'diagnosticos': [], 'errores': [], 'exe': None,
           'via': via, 'tiempo_ms': 0.0}
    t0 = time.perf_counter()
    diags, arts = analiza_fuente(texto, ruta, efectos=True)
    if diags:
        _guarda_diagnosticos(res, diags)
        res['tiempo_ms'] = round((time.perf_counter() - t0) * 1000, 2)
        return res
    try:
        from gen_opt import optimiza
        from gen_llvm_pipeline import herramientas, compila_llvm
        efectos = arts.get('efectos')
        ir = arts['ir']
        ir_opt = optimiza(ir, efectos=efectos)
        from gen_verificador import exige_ir_valida
        exige_ir_valida(ir_opt, efectos=efectos)
        exe = os.path.join(directorio, 'programa.exe')
        if via == 'c':
            from gen_c import c_de_ir
            from gen_entorno import flags_libm
            from diagnostico import ErrorBackendRuntime
            gcc = herramientas().get('gcc')
            if not gcc:
                raise ErrorBackendRuntime('no hay gcc disponible', codigo='C001',
                                          fase='backend_c')
            fuente = os.path.join(directorio, 'programa.c')
            with open(fuente, 'w', encoding='utf-8') as f:
                f.write(c_de_ir(ir_opt))
            env = dict(os.environ)
            env['PATH'] = os.path.dirname(gcc) + os.pathsep + env.get('PATH', '')
            r = subprocess.run([gcc, fuente, '-O%d' % opt, '-o', exe] + flags_libm(),
                               capture_output=True, text=True, env=env,
                               encoding='utf-8', errors='replace')
            if r.returncode != 0:
                detalle = (r.stderr or r.stdout or '')[:800]
                raise ErrorBackendRuntime('gcc: ' + detalle, codigo='C001',
                                          fase='backend_c')
        else:
            compila_llvm(ir, exe, opt=opt, ssa=(via in ('ssa', 'ssa-opt')),
                         optimizar_ssa=(via == 'ssa-opt'), efectos=efectos)
        res['ok'] = True
        res['exe'] = exe
    except Exception as e:
        _guarda_diagnosticos(res, desde_excepcion(e, 'backend', ruta))
    res['tiempo_ms'] = round((time.perf_counter() - t0) * 1000, 2)
    return res


def _norm_salida(s):
    return (s or '').replace('\r\n', '\n').replace('\r', '\n').strip()


def ejecuta_pruebas(exe, pruebas, timeout=10.0):
    """Ejecuta todas las pruebas contra el ejecutable y devuelve sus resultados."""
    resultados = []
    for p in pruebas:
        res = {'nombre': p['nombre'], 'args': list(p.get('args', [])),
               'ok': False, 'rc': None, 'esperado_rc': p.get('rc'),
               'stdout': '', 'stderr': '', 'motivo': ''}
        try:
            r = subprocess.run(
                [exe] + list(p.get('args', [])), capture_output=True, text=True,
                input=p.get('entrada'), timeout=p.get('timeout', timeout),
                encoding='utf-8', errors='replace')
            res['rc'] = r.returncode
            res['stdout'] = r.stdout or ''
            res['stderr'] = r.stderr or ''
            motivos = []
            if p.get('rc') is not None and r.returncode != p['rc']:
                motivos.append('codigo de salida %s, esperaba %s' % (
                    r.returncode, p['rc']))
            if 'stdout' in p and _norm_salida(r.stdout) != _norm_salida(p['stdout']):
                motivos.append('stdout %r, esperaba %r' % (
                    _norm_salida(r.stdout), _norm_salida(p['stdout'])))
            if 'stderr' in p and _norm_salida(r.stderr) != _norm_salida(p['stderr']):
                motivos.append('stderr %r, esperaba %r' % (
                    _norm_salida(r.stderr), _norm_salida(p['stderr'])))
            res['motivo'] = '; '.join(motivos)
            res['ok'] = not motivos
        except subprocess.TimeoutExpired:
            res['motivo'] = 'tiempo agotado tras %s s' % p.get('timeout', timeout)
        except OSError as e:
            res['motivo'] = 'no se pudo ejecutar: %s' % e
        resultados.append(res)
    return resultados


def _feedback_compilacion(intento, texto, comp, ruta):
    lineas = ['Intento %d fallo en la compilacion.' % intento]
    for error in comp.get('errores', []):
        lineas.append('- %s' % error)
    try:
        from gen_explica import explica_texto
        exps = explica_texto(texto, ruta)
        vistos = set()
        for e in exps[:4]:
            clave = (e.get('codigo'), e.get('linea'), e.get('mensaje'))
            if clave in vistos:
                continue
            vistos.add(clave)
            if e.get('causa'):
                lineas.append('  causa: %s' % e['causa'])
            if e.get('sugerencia'):
                lineas.append('  sugerencia: %s' % e['sugerencia'])
    except Exception:
        pass
    return '\n'.join(lineas)


def _feedback_pruebas(intento, pruebas):
    lineas = ['Intento %d compilo, pero fallaron las pruebas.' % intento]
    for p in pruebas:
        if p.get('ok'):
            continue
        lineas.append('- prueba %r: %s' % (p.get('nombre'), p.get('motivo')))
        if p.get('stdout'):
            lineas.append('  stdout obtenido: %r' % p['stdout'][:500])
        if p.get('stderr'):
            lineas.append('  stderr obtenido: %r' % p['stderr'][:500])
    return '\n'.join(lineas)


def _peso_programa(texto):
    """Tamano significativo del programa sin espacios ni comentarios sueltos."""
    peso = 0
    for linea in _normaliza_codigo(texto).splitlines():
        s = linea.strip()
        if not s or s.startswith('//'):
            continue
        peso += len(''.join(s.split()))
    return peso


def _encoge_programa(peso_previo, texto_nuevo):
    return peso_previo is not None and _peso_programa(texto_nuevo) < peso_previo


def _reparacion_local(texto, ruta):
    try:
        from gen_repair import repara
        r = repara(texto, ruta)
    except Exception:
        return None
    if (r.get('nueva_verificada') and r.get('cambios')
            and r.get('texto') and r['texto'] != texto):
        return {'texto': _normaliza_codigo(r['texto']), 'titulo': r.get('titulo')}
    return None


def ejecuta_agente(tarea='', pruebas=None, generador=None, texto_inicial=None,
                   max_intentos=5, via='c', opt=2, ruta='<agente>',
                   reparar=True, timeout=10.0, url=None, modelo=None,
                   api_key=None, timeout_llm=120, guardar=None,
                   directorio_trabajo=None):
    """Ciclo completo: escribir, compilar, probar, leer errores y corregir.

    Devuelve un dict con `ok`, `intentos`, `fuente`, `historial`, `pruebas`,
    `diagnosticos`, `errores` y `motivo` (None si tuvo exito). El exito solo se
    marca cuando el ejecutable compilado pasa todas las pruebas.
    """
    if via not in _VIA_VALIDAS:
        raise ValueError('via invalida: %r (use %s)' % (via, ', '.join(_VIA_VALIDAS)))
    if opt not in (0, 1, 2, 3):
        raise ValueError('opt invalido: %r (use 0, 1, 2 o 3)' % (opt,))
    max_intentos = int(max_intentos)
    if max_intentos < 1:
        raise ValueError('max_intentos debe ser >= 1')
    if generador is None and (url or os.environ.get('GENESIS_LLM_URL')):
        generador = generador_openai(
            url or os.environ.get('GENESIS_LLM_URL'),
            modelo or os.environ.get('GENESIS_LLM_MODEL'),
            api_key or os.environ.get('GENESIS_LLM_API_KEY'),
            timeout=timeout_llm)
    if texto_inicial is None and generador is None:
        raise ValueError('se requiere texto_inicial o un generador de codigo')
    if pruebas is None:
        pruebas = []
    pruebas_norm = [normaliza_prueba(p, i, timeout=timeout)
                    for i, p in enumerate(pruebas)]
    if not pruebas_norm:
        if texto_inicial is not None:
            raise ValueError('el modo borrador requiere al menos una prueba (--prueba)')
        pruebas_norm = [normaliza_prueba({'nombre': 'ejecucion', 'rc': 0}, timeout=timeout)]

    if directorio_trabajo:
        directorio = directorio_trabajo
        os.makedirs(directorio, exist_ok=True)
        propio = False
    else:
        directorio = tempfile.mkdtemp(prefix='genesis_agente_')
        propio = True

    t_inicio = time.perf_counter()
    historial = []
    mensajes_base = _mensajes_iniciales(tarea, pruebas_norm)
    texto_actual = extrae_codigo(texto_inicial) if texto_inicial is not None else None
    origen = 'borrador' if texto_actual is not None else 'modelo'
    peso_programa = _peso_programa(texto_actual) if texto_actual is not None else None
    intentos = 0
    motivo = None
    pruebas_finales = []
    diagnosticos_finales = []
    errores_finales = []
    ok_final = False

    def falla(motivo_falla):
        no_ok = {
            'ok': False, 'tarea': tarea, 'intentos': intentos,
            'max_intentos': max_intentos, 'via': via,
            'fuente': texto_actual or '', 'texto': texto_actual or '',
            'historial': historial, 'pruebas': pruebas_finales,
            'diagnosticos': diagnosticos_finales, 'errores': errores_finales,
            'motivo': motivo_falla,
            'tiempo_total_ms': round((time.perf_counter() - t_inicio) * 1000, 2),
        }
        return no_ok

    try:
        while intentos < max_intentos:
            if texto_actual is None:
                intento_gen = intentos + 1
                codigo, motivo_gen, error_gen = _pide_generador(
                    generador, list(mensajes_base))
                if motivo_gen:
                    historial.append(_entrada_generador(
                        intento_gen, motivo_gen, error_gen))
                    intentos = intento_gen
                    motivo = motivo_gen
                    break
                texto_actual = codigo
                origen = 'modelo'
                peso_programa = _peso_programa(texto_actual)

            intento = intentos + 1
            t_comp = time.perf_counter()
            comp = _compila_codigo(texto_actual, directorio, via=via, opt=opt, ruta=ruta)
            tiempo_comp = round((time.perf_counter() - t_comp) * 1000, 2)

            if not comp['ok']:
                diagnostico_entrada = {
                    'intento': intento, 'origen': origen, 'fase': 'compilacion',
                    'ok': False, 'texto': texto_actual,
                    'diagnosticos': comp['diagnosticos'], 'pruebas': [],
                    'errores': list(comp['errores']), 'tiempo_ms': tiempo_comp,
                }
                feedback = _feedback_compilacion(intento, texto_actual, comp, ruta)
                diagnostico_entrada['feedback'] = feedback
                historial.append(diagnostico_entrada)
                intentos = intento
                diagnosticos_finales = comp['diagnosticos']
                errores_finales = list(comp['errores'])
                pruebas_finales = []

                rep = _reparacion_local(texto_actual, ruta) if reparar else None
                if rep is not None and _encoge_programa(peso_programa, rep['texto']):
                    rep = None
                    motivo_encoge = 'la reparacion local encoge el programa'
                else:
                    motivo_encoge = None
                if rep is not None and intento < max_intentos:
                    texto_actual = rep['texto']
                    peso_programa = max(peso_programa or 0,
                                        _peso_programa(texto_actual))
                    origen = 'reparacion_local'
                    continue
                if generador is None:
                    motivo = motivo_encoge or 'sin reparacion local ni generador para corregir la compilacion'
                    break
                if intento >= max_intentos:
                    motivo = 'se agotaron los %d intentos' % max_intentos
                    break
                msgs = _mensajes_reintento(mensajes_base, texto_actual, feedback)
                nuevo, motivo_gen, error_gen = _pide_generador(generador, msgs)
                if motivo_gen:
                    historial.append(_entrada_generador(
                        intento + 1, motivo_gen, error_gen))
                    errores_finales.append(
                        motivo_gen if error_gen == 'respuesta vacia'
                        else 'generador: ' + error_gen)
                    intentos = intento + 1
                    motivo = motivo_gen
                    break
                if _encoge_programa(peso_programa, nuevo):
                    historial.append({
                        'intento': intento + 1, 'origen': 'modelo', 'fase': 'tamano',
                        'ok': False, 'texto': nuevo, 'diagnosticos': [], 'pruebas': [],
                        'errores': ['el codigo propuesto encoge el programa'],
                        'feedback': 'El codigo propuesto encoge el programa; no elimines codigo para corregir.',
                    })
                    intentos = intento + 1
                    motivo = 'el codigo propuesto encoge el programa'
                    break
                texto_actual = nuevo
                peso_programa = max(peso_programa or 0, _peso_programa(texto_actual))
                origen = 'modelo'
                continue

            pruebas_res = ejecuta_pruebas(comp['exe'], pruebas_norm, timeout=timeout)
            todas_ok = all(p['ok'] for p in pruebas_res)
            if todas_ok:
                historial.append({
                    'intento': intento, 'origen': origen, 'fase': 'ok', 'ok': True,
                    'texto': texto_actual, 'diagnosticos': [], 'pruebas': pruebas_res,
                    'errores': [], 'tiempo_ms': tiempo_comp,
                })
                intentos = intento
                pruebas_finales = pruebas_res
                diagnosticos_finales = []
                errores_finales = []
                ok_final = True
                break

            feedback = _feedback_pruebas(intento, pruebas_res)
            historial.append({
                'intento': intento, 'origen': origen, 'fase': 'pruebas',
                'ok': False, 'texto': texto_actual, 'diagnosticos': [],
                'pruebas': pruebas_res,
                'errores': [p.get('motivo') or ('prueba fallida: %s' % p['nombre'])
                            for p in pruebas_res if not p['ok']],
                'tiempo_ms': tiempo_comp, 'feedback': feedback,
            })
            intentos = intento
            pruebas_finales = pruebas_res
            diagnosticos_finales = []
            errores_finales = [p.get('motivo') or ('prueba fallida: %s' % p['nombre'])
                               for p in pruebas_res if not p['ok']]

            if generador is None:
                motivo = 'sin generador para corregir las pruebas fallidas'
                break
            if intento >= max_intentos:
                motivo = 'se agotaron los %d intentos' % max_intentos
                break
            msgs = _mensajes_reintento(mensajes_base, texto_actual, feedback)
            nuevo, motivo_gen, error_gen = _pide_generador(generador, msgs)
            if motivo_gen:
                historial.append(_entrada_generador(
                    intento + 1, motivo_gen, error_gen))
                errores_finales.append(
                    motivo_gen if error_gen == 'respuesta vacia'
                    else 'generador: ' + error_gen)
                intentos = intento + 1
                motivo = motivo_gen
                break
            if _encoge_programa(peso_programa, nuevo):
                historial.append({
                    'intento': intento + 1, 'origen': 'modelo', 'fase': 'tamano',
                    'ok': False, 'texto': nuevo, 'diagnosticos': [], 'pruebas': [],
                    'errores': ['el codigo propuesto encoge el programa'],
                    'feedback': 'El codigo propuesto encoge el programa; no elimines codigo para corregir.',
                })
                intentos = intento + 1
                errores_finales.append('el codigo propuesto encoge el programa')
                motivo = 'el codigo propuesto encoge el programa'
                break
            texto_actual = nuevo
            peso_programa = max(peso_programa or 0, _peso_programa(texto_actual))
            origen = 'modelo'

        if not ok_final and motivo is None:
            motivo = 'se agotaron los %d intentos' % max_intentos
        if not ok_final:
            return falla(motivo or 'no se pudo completar el ciclo')
        if guardar:
            carpeta = os.path.dirname(os.path.abspath(guardar))
            if carpeta:
                os.makedirs(carpeta, exist_ok=True)
            with open(guardar, 'w', encoding='utf-8') as f:
                f.write(texto_actual)
        return {
            'ok': True, 'tarea': tarea, 'intentos': intentos,
            'max_intentos': max_intentos, 'via': via,
            'fuente': texto_actual, 'texto': texto_actual,
            'historial': historial, 'pruebas': pruebas_finales,
            'diagnosticos': [], 'errores': [], 'motivo': None,
            'guardado': guardar if guardar else None,
            'tiempo_total_ms': round((time.perf_counter() - t_inicio) * 1000, 2),
        }
    finally:
        if propio:
            shutil.rmtree(directorio, ignore_errors=True)


# alias en espanol para el ciclo completo
ciclo_agente = ejecuta_agente
