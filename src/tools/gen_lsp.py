#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GENESIS LSP completo (JSON-RPC por stdio, Content-Length).

Soporta: diagnosticos, hover, autocompletado contextual, ir a definicion,
referencias, renombrar y code actions (quickfix verificado + formatear).
"""
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.stdin.reconfigure(encoding='utf-8', errors='replace')
RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.abspath(os.path.join(RAIZ, '..'))
for _sub in ('', 'parser', 'semantica', 'ir', 'tools', 'compiler'):
    _p = os.path.join(SRC, _sub) if _sub else SRC
    if _p not in sys.path:
        sys.path.insert(0, _p)
for _p in (RAIZ,):
    if _p not in sys.path:
        sys.path.insert(0, _p)

DOCT = {}
PALABRAS = ['module', 'use', 'struct', 'enum', 'trait', 'impl', 'fn', 'let', 'mut',
            'if', 'else', 'for', 'in', 'while', 'match', 'return', 'break',
            'continue', 'assert', 'panic', 'println', 'lee', 'argv', 'gpu', 'rt',
            'i32', 'f32', 'f64', 'bool', 'str', 'void', 'true', 'false']
DESCRIPCIONES = {
    'module': 'declara el modulo actual',
    'use': 'importa otro modulo .gen',
    'fn': 'declara una funcion',
    'let': 'declara una variable local',
    'mut': 'hace mutable una variable local',
    'struct': 'declara un struct',
    'enum': 'declara un enum con variantes',
    'trait': 'declara un trait',
    'impl': 'implementa metodos o un trait',
    'match': 'pattern matching exhaustivo',
    'println': 'imprime texto o valores con formato',
    'lee': 'lee un entero de la entrada estandar',
    'argv': 'lee un argumento de linea de comandos',
    'gpu': 'bloque GPU para el backend CUDA',
    'rt': 'bloque de runtime',
}
KIND_LSP = {
    'fn': 3, 'metodo': 2, 'let': 6, 'param': 6, 'for': 6, 'patron': 6,
    'struct': 22, 'enum': 23, 'trait': 8, 'campo': 5, 'variante': 20,
}


def envia(obj):
    cuerpo = json.dumps(obj, ensure_ascii=False).encode('utf-8')
    sys.stdout.buffer.write(b'Content-Length: %d\r\n\r\n' % len(cuerpo) + cuerpo)
    sys.stdout.buffer.flush()


def responde(id_, resultado):
    envia({'jsonrpc': '2.0', 'id': id_, 'result': resultado})


def error_respuesta(id_, codigo, mensaje):
    envia({'jsonrpc': '2.0', 'id': id_,
           'error': {'code': codigo, 'message': mensaje}})


def diagnosticos_lsp(texto, uri=''):
    """Devuelve diagnosticos en formato LSP (lineas/columnas 0-based)."""
    from diagnostico import analiza_fuente
    diags, _ = analiza_fuente(texto, uri)
    salida = []
    for d in diags:
        linea = max(0, (d.linea or 1) - 1)
        col = max(0, (d.columna or 1) - 1)
        salida.append({
            'range': {'start': {'line': linea, 'character': col},
                      'end': {'line': linea, 'character': col + 1}},
            'severity': 1,
            'code': d.codigo,
            'source': 'genesis-%s' % d.fase,
            'message': d.mensaje,
        })
    return salida


def publica(uri):
    envia({'jsonrpc': '2.0', 'method': 'textDocument/publishDiagnostics',
           'params': {'uri': uri,
                      'diagnostics': diagnosticos_lsp(DOCT.get(uri, ''), uri)}})


def _palabra_en_posicion(texto, line, character):
    lineas = texto.splitlines()
    if line < 0 or line >= len(lineas):
        return ''
    linea = lineas[line]
    ini = min(max(character, 0), len(linea))
    while ini > 0 and (linea[ini - 1].isalnum() or linea[ini - 1] == '_'):
        ini -= 1
    fin = min(max(character, 0), len(linea))
    while fin < len(linea) and (linea[fin].isalnum() or linea[fin] == '_'):
        fin += 1
    return linea[ini:fin]


def _offset_de(texto, linea, columna):
    if linea is None:
        return len(texto)
    lineas = texto.splitlines(True)
    if not lineas:
        return 0
    linea = max(1, min(linea, len(lineas)))
    base = sum(len(l) for l in lineas[:linea - 1])
    return min(len(texto), base + max(1, columna or 1) - 1)


def _pos_0(texto, offset):
    offset = max(0, min(offset, len(texto)))
    linea = texto.count('\n', 0, offset)
    inicio = texto.rfind('\n', 0, offset) + 1
    return {'line': linea, 'character': offset - inicio}


def _rango_de_offsets(texto, ini, fin):
    return {'start': _pos_0(texto, ini), 'end': _pos_0(texto, fin)}


def _rango_contiene(rango, pos):
    if not rango:
        return False
    p = {'line': pos.get('line', 0), 'character': pos.get('character', 0)}
    return (rango['start']['line'] <= p['line'] <= rango['end']['line']
            and (p['line'] != rango['start']['line'] or p['character'] >= rango['start']['character'])
            and (p['line'] != rango['end']['line'] or p['character'] <= rango['end']['character']))


def _token_id_en_posicion(texto, line, character):
    from gen_parser import lex
    try:
        tokens = lex(texto)
    except Exception:
        return None
    mejor = None
    for tipo, valor, ln, col in tokens:
        if tipo != 'ID' or ln != line + 1:
            continue
        ini = col - 1
        fin = ini + len(valor)
        if ini <= character < fin or (character == fin and ini < character):
            # prefiere el token que contiene exactamente, no el que termina antes
            if ini <= character < fin:
                return {'nombre': valor, 'linea': ln, 'columna': col,
                        'range': {'start': {'line': ln - 1, 'character': ini},
                                  'end': {'line': ln - 1, 'character': fin}}}
            if mejor is None:
                mejor = {'nombre': valor, 'linea': ln, 'columna': col,
                         'range': {'start': {'line': ln - 1, 'character': ini},
                                   'end': {'line': ln - 1, 'character': fin}}}
    return mejor


def _localiza_nombre(texto, nombre, span):
    """Localiza el token del nombre dentro del span del nodo."""
    if not span or not nombre:
        return None
    off_ini = _offset_de(texto, span.get('linea'), span.get('columna'))
    off_fin = _offset_de(texto, span.get('linea_fin'), span.get('columna_fin'))
    off_fin = max(off_fin, off_ini + 1)
    # incluye el final de la linea por si columna_fin es la ultima columna
    fin_linea = texto.find('\n', off_ini)
    if fin_linea < 0:
        fin_linea = len(texto)
    tope = min(len(texto), max(off_fin + 2, fin_linea) if span.get('linea_fin') == span.get('linea') else off_fin + 200)
    segmento = texto[off_ini:tope]
    m = re.search(r'(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])' % re.escape(nombre), segmento)
    if not m:
        return None
    ini = off_ini + m.start()
    fin = off_ini + m.end()
    return _rango_de_offsets(texto, ini, fin)


def _contexto(texto):
    from gen_parser import parsear
    from ast_api import simbolos, recorre
    try:
        ast = parsear(texto)
    except Exception:
        return [], {}
    syms = simbolos(ast)
    ambitos = {}
    for n in recorre(ast, 'fn'):
        if n.span:
            ambitos[n.attrs.get('nombre')] = n.span
    for d in ast.attrs.get('decls', []):
        if getattr(d, 'kind', '') == 'impl':
            for m in d.attrs.get('metodos', []):
                if m.span:
                    ambitos['%s_%s' % (d.attrs.get('tipo'), m.attrs.get('nombre'))] = m.span
    salida = []
    for s in syms:
        rng = _localiza_nombre(texto, s['nombre'], s.get('span'))
        if not rng:
            continue
        item = dict(s)
        item['range'] = rng
        item['scope_span'] = ambitos.get(s.get('ambito')) if s.get('clase') in (
            'let', 'param', 'for', 'patron') else None
        salida.append(item)
    return salida, ambitos


def _resuelve_simbolo(texto, pos, nombre=None, syms=None):
    line = pos.get('line', 0) + 1
    char = pos.get('character', 0)
    if nombre is None:
        tok = _token_id_en_posicion(texto, pos.get('line', 0), char)
        if not tok:
            return None
        nombre = tok['nombre']
    if syms is None:
        syms, _ = _contexto(texto)
    cands = [s for s in syms if s['nombre'] == nombre]
    if not cands:
        return None
    locales = [s for s in cands if s.get('scope_span')
               and s['scope_span']['linea'] <= line <= s['scope_span']['linea_fin']]
    if locales:
        # el ambito mas pequeno que contiene la linea, y si hay varios, el mas cercano
        locales.sort(key=lambda s: abs((s['range']['start']['line'] + 1) - line))
        return locales[0]
    globales = [s for s in cands if not s.get('scope_span')
                and s['clase'] not in ('let', 'param', 'for', 'patron')]
    if globales:
        return globales[0]
    # simbolo local fuera de su ambito: si el cursor esta en su declaracion, valido
    for s in cands:
        if _rango_contiene(s['range'], pos):
            return s
    return None


def definicion(texto, uri, pos):
    sym = _resuelve_simbolo(texto, pos)
    if not sym:
        return None
    return {'uri': uri, 'range': sym['range']}


def _tokens_renombrables(texto):
    from gen_parser import lex
    try:
        return lex(texto)
    except Exception:
        return []


def referencias(texto, uri, pos, incluir_declaracion=True):
    sym = _resuelve_simbolo(texto, pos)
    if not sym:
        return []
    nombre = sym['nombre']
    scope = sym.get('scope_span')
    line_scope = (scope['linea'], scope['linea_fin']) if scope else None
    refs = []
    vistos = set()
    for tipo, valor, ln, col in _tokens_renombrables(texto):
        if tipo != 'ID' or valor != nombre:
            continue
        if line_scope and not (line_scope[0] <= ln <= line_scope[1]):
            continue
        rng = {'start': {'line': ln - 1, 'character': col - 1},
               'end': {'line': ln - 1, 'character': col - 1 + len(valor)}}
        clave = (ln, col)
        if clave in vistos:
            continue
        if not incluir_declaracion and rng == sym['range']:
            continue
        vistos.add(clave)
        refs.append({'uri': uri, 'range': rng})
    return refs


RESERVADOS = {'module', 'use', 'struct', 'enum', 'trait', 'impl', 'fn', 'let', 'mut',
              'if', 'else', 'for', 'in', 'while', 'match', 'return', 'break',
              'continue', 'i32', 'f32', 'f64', 'bool', 'str', 'void', 'true', 'false'}


def renombrar(texto, uri, pos, nuevo):
    if not re.match(r'^[A-Za-z_]\w*$', nuevo or ''):
        return None, 'nombre invalido: %r' % nuevo
    if nuevo in RESERVADOS:
        return None, 'nombre reservado: %r' % nuevo
    tok = _token_id_en_posicion(texto, pos.get('line', 0), pos.get('character', 0))
    if not tok:
        return None, 'no hay simbolo bajo el cursor'
    sym = _resuelve_simbolo(texto, pos, tok['nombre'])
    if not sym:
        return None, 'simbolo no resuelto'
    viejo = sym['nombre']
    scope = sym.get('scope_span')
    line_scope = (scope['linea'], scope['linea_fin']) if scope else None
    ediciones = []
    for tipo, valor, ln, col in _tokens_renombrables(texto):
        if tipo != 'ID' or valor != viejo:
            continue
        if line_scope and not (line_scope[0] <= ln <= line_scope[1]):
            continue
        ediciones.append({
            'range': {'start': {'line': ln - 1, 'character': col - 1},
                      'end': {'line': ln - 1, 'character': col - 1 + len(valor)}},
            'newText': nuevo})
    if not ediciones:
        return None, 'sin ocurrencias'
    # validacion semantica real del resultado antes de proponer el edit
    prueba = texto
    for ed in sorted(ediciones, key=lambda e: (
            e['range']['start']['line'], e['range']['start']['character']), reverse=True):
        ini = _offset_de(prueba, ed['range']['start']['line'] + 1, ed['range']['start']['character'] + 1)
        fin = _offset_de(prueba, ed['range']['end']['line'] + 1, ed['range']['end']['character'] + 1)
        prueba = prueba[:ini] + nuevo + prueba[fin:]
    from diagnostico import analiza_fuente
    diags = analiza_fuente(prueba, uri)[0]
    if diags:
        return None, 'el renombrado deja diagnosticos: %s' % diags[0].mensaje
    return {'changes': {uri: ediciones}}, None


def _full_range(texto):
    lineas = texto.split('\n')
    return {'start': {'line': 0, 'character': 0},
            'end': {'line': len(lineas) - 1, 'character': len(lineas[-1])}}


def code_actions(texto, uri, rango=None, contexto=None, only=None):
    acciones = []
    from gen_repair import sugerencias_reparacion
    from gen_format import formatea
    from diagnostico import analiza_fuente
    diags = analiza_fuente(texto, uri)[0]
    if diags:
        candidatos = sugerencias_reparacion(texto, uri)
        for i, (titulo, nuevo) in enumerate(candidatos[:5]):
            acciones.append({
                'title': 'Reparar: %s' % titulo,
                'kind': 'quickfix',
                'isPreferred': i == 0,
                'edit': {'changes': {uri: [{'range': _full_range(texto),
                                             'newText': nuevo}]}},
            })
    formateado = formatea(texto)
    if formateado != texto:
        acciones.append({
            'title': 'Formatear documento GENESIS',
            'kind': 'source.fixAll.genesis',
            'edit': {'changes': {uri: [{'range': _full_range(texto),
                                         'newText': formateado}]}},
        })
    if only:
        acciones = [a for a in acciones
                    if any(a['kind'] == k or a['kind'].startswith(k + '.') or k.startswith(a['kind'])
                           for k in only)]
    return acciones


def hover(texto, uri, pos):
    palabra = _palabra_en_posicion(texto, pos.get('line', 0), pos.get('character', 0))
    if not palabra:
        return None
    sym = _resuelve_simbolo(texto, pos, palabra)
    if sym:
        tipo = sym.get('tipo') or '?'
        ambito = sym.get('ambito') or '<global>'
        valor = ('**%s** `%s`\n\n- clase: `%s`\n- tipo: `%s`\n- ambito: `%s`\n- linea: %d'
                 % (palabra, sym.get('clase', 'simbolo'), sym.get('clase'), tipo,
                    ambito, sym['range']['start']['line'] + 1))
        return {'contents': {'kind': 'markdown', 'value': valor},
                'range': sym['range']}
    if palabra in PALABRAS:
        desc = DESCRIPCIONES.get(palabra, 'palabra clave de GENESIS')
        return {'contents': {'kind': 'markdown',
                             'value': '**%s** - %s' % (palabra, desc)}}
    return None


def completado(texto, uri, pos):
    items = []
    vistos = set()
    for p in PALABRAS:
        items.append({'label': p, 'kind': 14, 'detail': 'palabra clave'})
        vistos.add(p)
    syms, _ = _contexto(texto)
    line = pos.get('line', 0) + 1
    for s in sorted(syms, key=lambda x: x['nombre']):
        n = s['nombre']
        if n in vistos:
            continue
        if s.get('scope_span') and not (s['scope_span']['linea'] <= line <= s['scope_span']['linea_fin']):
            continue
        if s.get('scope_span') and s['range']['start']['line'] + 1 > line:
            continue  # variable local aun no declarada en esta linea
        vistos.add(n)
        items.append({'label': n, 'kind': KIND_LSP.get(s.get('clase'), 6),
                      'detail': '%s: %s' % (s.get('clase'), s.get('tipo'))})
    return {'isIncomplete': False, 'items': items}


def _doc_uri(params):
    return (params.get('textDocument') or {}).get('uri')


def procesa(msg):
    metodo = msg.get('method')
    id_ = msg.get('id')
    params = msg.get('params') or {}
    uri = _doc_uri(params)
    if metodo == 'initialize':
        responde(id_, {'capabilities': {
            'hoverProvider': True,
            'definitionProvider': True,
            'referencesProvider': True,
            'renameProvider': {'prepareProvider': False},
            'codeActionProvider': {'codeActionKinds': ['quickfix', 'source.fixAll.genesis']},
            'completionProvider': {'triggerCharacters': [' ', '.', ':']},
            'textDocumentSync': 1,
            'diagnosticProvider': True,
        }, 'serverInfo': {'name': 'genesis-lsp', 'version': '0.3'}})
    elif metodo == 'textDocument/didOpen':
        doc = params['textDocument']
        DOCT[doc['uri']] = doc.get('text', '')
        publica(doc['uri'])
    elif metodo == 'textDocument/didChange':
        cambios = params.get('contentChanges') or []
        if uri and cambios:
            DOCT[uri] = cambios[-1].get('text', DOCT.get(uri, ''))
        if uri:
            publica(uri)
    elif metodo == 'textDocument/didSave':
        if uri:
            if 'text' in params:
                DOCT[uri] = params['text']
            publica(uri)
    elif metodo == 'textDocument/didClose':
        if uri:
            DOCT.pop(uri, None)
            envia({'jsonrpc': '2.0', 'method': 'textDocument/publishDiagnostics',
                   'params': {'uri': uri, 'diagnostics': []}})
    elif metodo == 'textDocument/hover':
        texto = DOCT.get(uri, '')
        responde(id_, hover(texto, uri, params.get('position') or {}))
    elif metodo == 'textDocument/definition':
        texto = DOCT.get(uri, '')
        responde(id_, definicion(texto, uri, params.get('position') or {}))
    elif metodo == 'textDocument/references':
        texto = DOCT.get(uri, '')
        responde(id_, referencias(texto, uri, params.get('position') or {},
                                  params.get('context', {}).get('includeDeclaration', True)))
    elif metodo == 'textDocument/prepareRename':
        texto = DOCT.get(uri, '')
        pos = params.get('position') or {}
        sym = _resuelve_simbolo(texto, pos)
        responde(id_, sym['range'] if sym else None)
    elif metodo == 'textDocument/rename':
        texto = DOCT.get(uri, '')
        res, err = renombrar(texto, uri, params.get('position') or {}, params.get('newName', ''))
        if err:
            error_respuesta(id_, -32602, err)
        else:
            responde(id_, res)
    elif metodo == 'textDocument/codeAction':
        texto = DOCT.get(uri, '')
        responde(id_, code_actions(texto, uri, params.get('range'),
                                   params.get('context'), params.get('only')))
    elif metodo == 'textDocument/completion':
        texto = DOCT.get(uri, '')
        responde(id_, completado(texto, uri, params.get('position') or {}))
    elif metodo == 'shutdown':
        responde(id_, None)
    elif id_ is not None:
        responde(id_, None)


def main():
    while True:
        cabecera = b''
        while not cabecera.endswith(b'\r\n\r\n'):
            b = sys.stdin.buffer.read(1)
            if not b:
                return
            cabecera += b
        longitud = 0
        for l in cabecera.decode('ascii', 'replace').split('\r\n'):
            if l.lower().startswith('content-length:'):
                try:
                    longitud = int(l.split(':', 1)[1].strip())
                except ValueError:
                    longitud = 0
        cuerpo = sys.stdin.buffer.read(longitud)
        try:
            msg = json.loads(cuerpo.decode('utf-8'))
        except Exception:
            continue
        if msg.get('method') == 'exit':
            return
        try:
            procesa(msg)
        except Exception as e:
            if msg.get('id') is not None:
                error_respuesta(msg.get('id'), -32603, str(e)[:500])


if __name__ == '__main__':
    main()
