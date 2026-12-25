#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GENESIS MCP propio (JSON-RPC 2.0 por stdio, mensajes JSON por linea).

Expone herramientas para agentes: check, AST (leer/editar), simbolos,
formatear, reparar, refactorizar, explicar errores, optimizar con el bucle IA
verificado y consultar las reglas verificadas. Soporta tambien entrada con
cabeceras Content-Length por compatibilidad.
"""
import json
import os
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.stdin.reconfigure(encoding='utf-8', errors='replace')
RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.abspath(os.path.join(RAIZ, '..'))
for _sub in ('', 'parser', 'semantica', 'ir', 'tools', 'compiler'):
    _p = os.path.join(SRC, _sub) if _sub else SRC
    if _p not in sys.path:
        sys.path.insert(0, _p)
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

PROTOCOLO = '2025-06-18'

HERRAMIENTAS = [
    {
        'name': 'genesis_check',
        'description': 'Analiza codigo GENESIS y devuelve diagnosticos uniformes (sintaxis, AST, semantica, IR, efectos).',
        'inputSchema': {
            'type': 'object',
            'properties': {
                'texto': {'type': 'string', 'description': 'Codigo fuente GENESIS'},
                'ruta': {'type': 'string', 'description': 'Ruta logica opcional'},
            },
            'required': ['texto'],
        },
    },
    {
        'name': 'genesis_ast',
        'description': 'Lee el AST de GENESIS: JSON completo, resumen o tabla de simbolos con spans.',
        'inputSchema': {
            'type': 'object',
            'properties': {
                'texto': {'type': 'string'},
                'formato': {'type': 'string', 'enum': ['json', 'resumen', 'simbolos'], 'default': 'resumen'},
            },
            'required': ['texto'],
        },
    },
    {
        'name': 'genesis_ast_edit',
        'description': 'Edita el AST (renombrar simbolos o sustituir el nombre de un nodo) y devuelve el AST JSON resultante con validacion.',
        'inputSchema': {
            'type': 'object',
            'properties': {
                'texto': {'type': 'string'},
                'operacion': {'type': 'string', 'enum': ['renombrar']},
                'viejo': {'type': 'string'},
                'nuevo': {'type': 'string'},
            },
            'required': ['texto', 'operacion', 'viejo', 'nuevo'],
        },
    },
    {
        'name': 'genesis_format',
        'description': 'Formatea codigo GENESIS de forma idempotente.',
        'inputSchema': {
            'type': 'object',
            'properties': {'texto': {'type': 'string'}},
            'required': ['texto'],
        },
    },
    {
        'name': 'genesis_repair',
        'description': 'Repara automaticamente errores comunes y verifica que el fuente resultante no tenga diagnosticos.',
        'inputSchema': {
            'type': 'object',
            'properties': {'texto': {'type': 'string'}, 'ruta': {'type': 'string'}},
            'required': ['texto'],
        },
    },
    {
        'name': 'genesis_refactor',
        'description': 'Refactoriza codigo verificado: renombrar identificador o anotar tipos de let.',
        'inputSchema': {
            'type': 'object',
            'properties': {
                'texto': {'type': 'string'},
                'operacion': {'type': 'string', 'enum': ['renombrar', 'anotar_tipos'], 'default': 'renombrar'},
                'viejo': {'type': 'string'},
                'nuevo': {'type': 'string'},
            },
            'required': ['texto'],
        },
    },
    {
        'name': 'genesis_explain',
        'description': 'Genera explicaciones de causa y sugerencia para cada diagnostico y las comprueba contra el fuente.',
        'inputSchema': {
            'type': 'object',
            'properties': {'texto': {'type': 'string'}, 'ruta': {'type': 'string'}},
            'required': ['texto'],
        },
    },
    {
        'name': 'genesis_optimize',
        'description': 'Ejecuta el pipeline hasta IR SSA y la optimizacion SSA con el bucle IA verificado integrado.',
        'inputSchema': {
            'type': 'object',
            'properties': {'texto': {'type': 'string'}},
            'required': ['texto'],
        },
    },
    {
        'name': 'genesis_ai_loop',
        'description': 'Ejecuta el bucle IA verificado (propuestas -> equivalencia -> compilador) y devuelve reglas aceptadas, rechazadas y aplicables.',
        'inputSchema': {
            'type': 'object',
            'properties': {
                'texto': {'type': 'string', 'description': 'Codigo opcional para optimizar con las reglas'},
            },
        },
    },
    {
        'name': 'genesis_agent',
        'description': 'Ciclo completo del agente: escribe o parte de codigo GENESIS, compila, ejecuta las pruebas, lee los errores y se corrige hasta que pasen o se agoten los intentos.',
        'inputSchema': {
            'type': 'object',
            'properties': {
                'tarea': {'type': 'string', 'description': 'Descripcion de lo que debe hacer el programa'},
                'texto': {'type': 'string', 'description': 'Codigo GENESIS inicial o borrador (opcional si hay modelo)'},
                'pruebas': {
                    'type': 'array',
                    'items': {
                        'type': 'object',
                        'properties': {
                            'nombre': {'type': 'string'},
                            'args': {'type': 'array', 'items': {'type': 'string'}},
                            'rc': {'type': 'integer'},
                            'stdout': {'type': 'string'},
                            'stderr': {'type': 'string'},
                            'entrada': {'type': 'string'},
                            'timeout': {'type': 'number'},
                        },
                    },
                    'description': 'Pruebas de ejecucion: codigo de salida, stdout/stderr esperados y argumentos',
                },
                'max_intentos': {'type': 'integer', 'default': 5},
                'via': {'type': 'string', 'enum': ['c', 'llvm', 'ssa', 'ssa-opt'], 'default': 'c'},
                'reparar': {'type': 'boolean', 'default': True},
                'url': {'type': 'string', 'description': 'Endpoint OpenAI-compatible opcional'},
                'modelo': {'type': 'string'},
            },
        },
    },
]


def _diags_json(diags):
    return [d.to_dict() for d in diags]


def _diagnostica(texto, ruta='<mcp>', efectos=False):
    from diagnostico import analiza_fuente, formatea_diagnosticos
    diags, arts = analiza_fuente(texto, ruta, efectos=efectos)
    return diags, arts, formatea_diagnosticos(diags)


def _herramienta_check(args):
    texto = args.get('texto', '')
    diags, arts, formateado = _diagnostica(texto, args.get('ruta', '<mcp>'),
                                            efectos=True)
    return json.dumps({
        'ok': not diags,
        'diagnosticos': _diags_json(diags),
        'formateado': formateado,
        'tiene_ir': bool(arts.get('ir')),
    }, ensure_ascii=False)


def _herramienta_ast(args):
    from ast_api import carga_ast, ast_a_dict, ast_resumen, simbolos
    ast = carga_ast(args.get('texto', ''))
    formato = args.get('formato', 'resumen')
    if formato == 'json':
        return json.dumps(ast_a_dict(ast), ensure_ascii=False)
    if formato == 'simbolos':
        return json.dumps(simbolos(ast), ensure_ascii=False)
    return json.dumps(ast_resumen(ast), ensure_ascii=False)


def _herramienta_ast_edit(args):
    from ast_api import carga_ast, renombra_ast, ast_a_json, valida_ast
    from gen_tipos import analiza, ErrorTipos
    ast = carga_ast(args.get('texto', ''))
    op = args.get('operacion', 'renombrar')
    if op != 'renombrar':
        raise ValueError('operacion AST no soportada: %s' % op)
    cambios = renombra_ast(ast, args['viejo'], args['nuevo'])
    valido = True
    errores = []
    try:
        analiza(ast)
    except ErrorTipos as e:
        valido = False
        errores.append(str(e))
    except Exception as e:
        valido = False
        errores.append(str(e))
    return json.dumps({'cambios': cambios, 'valido': valido, 'errores': errores,
                       'ast': ast.to_dict()}, ensure_ascii=False)


def _herramienta_format(args):
    from gen_format import formatea
    return json.dumps({'texto': formatea(args.get('texto', ''))}, ensure_ascii=False)


def _herramienta_repair(args):
    from gen_repair import repara
    r = repara(args.get('texto', ''), args.get('ruta', '<mcp>'))
    r = {k: v for k, v in r.items() if k != 'texto_original'}
    return json.dumps(r, ensure_ascii=False)


def _herramienta_refactor(args):
    from gen_repair import refactoriza_renombrar, refactoriza_anota_tipo
    op = args.get('operacion', 'renombrar')
    texto = args.get('texto', '')
    if op == 'renombrar':
        r = refactoriza_renombrar(texto, args.get('viejo', ''), args.get('nuevo', ''))
    elif op == 'anotar_tipos':
        r = refactoriza_anota_tipo(texto)
    else:
        raise ValueError('operacion de refactor no soportada: %s' % op)
    r = {k: v for k, v in r.items() if k != 'texto_original'}
    return json.dumps(r, ensure_ascii=False)


def _herramienta_explain(args):
    from gen_explica import explica_texto, verifica_explicacion
    texto = args.get('texto', '')
    exps = explica_texto(texto, args.get('ruta', '<mcp>'))
    for e in exps:
        e['recomprobada'] = verifica_explicacion(e, texto)
    return json.dumps({'explicaciones': exps,
                       'todas_comprobadas': all(e['comprobada'] and e['recomprobada'] for e in exps),
                       'hay_errores': bool(exps)}, ensure_ascii=False)


def _herramienta_optimize(args):
    import re as _re
    from gen_ssa import a_ssa
    from gen_opt_ssa import optimiza_ssa
    from gen_verificador import exige_ir_valida
    from gen_ia_loop import resumen_ia
    texto = args.get('texto', '')
    diags, arts, _ = _diagnostica(texto, '<mcp>', efectos=True)
    if diags:
        return json.dumps({'ok': False, 'diagnosticos': _diags_json(diags)})
    efectos = arts['efectos']
    ir = arts['ir']
    ssa = a_ssa(ir)
    exige_ir_valida(ssa, exigir_ssa=True, efectos=efectos)
    ssa_opt = optimiza_ssa(ssa, efectos=efectos)
    m = _re.search(r'opt-ssa:\s*(\d+)\s*cambios', ssa_opt)
    cambios = int(m.group(1)) if m else 0
    return json.dumps({'ok': True, 'ssa': ssa, 'ssa_optimizada': ssa_opt,
                       'cambios': cambios, 'ia': resumen_ia()}, ensure_ascii=False)


def _herramienta_ai_loop(args):
    from gen_ia_loop import bucle_ia_verificado, resumen_ia
    datos = bucle_ia_verificado()
    datos['resumen'] = resumen_ia()
    texto = args.get('texto')
    if texto:
        try:
            opt = json.loads(_herramienta_optimize({'texto': texto}))
            datos['optimizacion'] = opt
        except Exception as e:
            datos['optimizacion_error'] = str(e)
    return json.dumps(datos, ensure_ascii=False)


def _herramienta_agent(args):
    from gen_agente import ejecuta_agente
    pruebas = args.get('pruebas')
    if pruebas is None:
        pruebas = []
    if not isinstance(pruebas, list):
        raise TypeError('el campo pruebas debe ser una lista')
    r = ejecuta_agente(
        tarea=args.get('tarea', ''), pruebas=pruebas,
        texto_inicial=args.get('texto'),
        max_intentos=args.get('max_intentos', 5),
        via=args.get('via', 'c'), reparar=bool(args.get('reparar', True)),
        url=args.get('url'), modelo=args.get('modelo'))
    return json.dumps(r, ensure_ascii=False)


def ejecuta(nombre, args):
    args = args or {}
    if 'texto' in args and not isinstance(args['texto'], str):
        raise TypeError('el campo texto debe ser una cadena')
    despacho = {
        'genesis_check': _herramienta_check,
        'genesis_ast': _herramienta_ast,
        'genesis_ast_edit': _herramienta_ast_edit,
        'genesis_format': _herramienta_format,
        'genesis_repair': _herramienta_repair,
        'genesis_refactor': _herramienta_refactor,
        'genesis_explain': _herramienta_explain,
        'genesis_optimize': _herramienta_optimize,
        'genesis_ai_loop': _herramienta_ai_loop,
        'genesis_agent': _herramienta_agent,
    }
    if nombre not in despacho:
        raise ValueError('herramienta desconocida: %s' % nombre)
    return despacho[nombre](args)


def envia(obj):
    cuerpo = json.dumps(obj, ensure_ascii=False).encode('utf-8')
    sys.stdout.buffer.write(cuerpo + b'\n')
    sys.stdout.buffer.flush()
    sys.stdout.flush()


def _lee_mensaje():
    """Lee JSON por linea o con cabecera Content-Length. Devuelve dict o None."""
    linea = sys.stdin.buffer.readline()
    if not linea:
        return None
    if linea.lower().startswith(b'content-length:'):
        cabecera = linea
        while not cabecera.endswith(b'\r\n\r\n'):
            b = sys.stdin.buffer.readline()
            if not b:
                return None
            cabecera += b
        longitud = 0
        for l in cabecera.decode('ascii', 'replace').split('\r\n'):
            if l.lower().startswith('content-length:'):
                try:
                    longitud = int(l.split(':', 1)[1].strip())
                except ValueError:
                    longitud = 0
        cuerpo = sys.stdin.buffer.read(longitud)
    else:
        cuerpo = linea
    try:
        return json.loads(cuerpo.decode('utf-8'))
    except Exception:
        return None


def procesa(msg):
    metodo = msg.get('method')
    id_ = msg.get('id')
    params = msg.get('params') or {}
    if metodo == 'initialize':
        pv = params.get('protocolVersion') or PROTOCOLO
        envia({'jsonrpc': '2.0', 'id': id_, 'result': {
            'protocolVersion': pv if isinstance(pv, str) else PROTOCOLO,
            'capabilities': {'tools': {'listChanged': False}},
            'serverInfo': {'name': 'genesis-mcp', 'version': '1.0'},
        }})
    elif metodo in ('notifications/initialized', 'initialized'):
        return
    elif metodo == 'ping':
        if id_ is not None:
            envia({'jsonrpc': '2.0', 'id': id_, 'result': {}})
    elif metodo == 'tools/list':
        envia({'jsonrpc': '2.0', 'id': id_, 'result': {'tools': HERRAMIENTAS}})
    elif metodo == 'tools/call':
        nombre = params.get('name')
        args = params.get('arguments') or {}
        try:
            texto = ejecuta(nombre, args)
            envia({'jsonrpc': '2.0', 'id': id_, 'result': {
                'content': [{'type': 'text', 'text': texto}],
                'isError': False}})
        except Exception as e:
            envia({'jsonrpc': '2.0', 'id': id_, 'result': {
                'isError': True,
                'content': [{'type': 'text', 'text': str(e)[:800]}]}})
    elif id_ is not None:
        envia({'jsonrpc': '2.0', 'id': id_, 'result': None})


def main():
    while True:
        msg = _lee_mensaje()
        if msg is None:
            return
        if msg.get('method') == 'exit':
            return
        try:
            procesa(msg)
        except Exception as e:
            if msg.get('id') is not None:
                envia({'jsonrpc': '2.0', 'id': msg.get('id'),
                       'error': {'code': -32603, 'message': str(e)[:500]}})


if __name__ == '__main__':
    main()
