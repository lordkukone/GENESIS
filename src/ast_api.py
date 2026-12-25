# -*- coding: utf-8 -*-
"""GENESIS - API de lectura, escritura y edicion del AST.

No es solo una salida JSON: carga codigo o AST JSON, recorre y consulta nodos,
reconstruye `Nodo` desde JSON, muta el AST (renombrado, sustitucion, edicion
profunda) y valida el resultado con `gen_verificador_ast` y la semantica.
"""
import copy
import json
import os
import sys

RAIZ = os.path.dirname(os.path.abspath(__file__))
for _sub in ('parser', 'semantica', 'ir'):
    _r = os.path.join(RAIZ, _sub)
    if _r not in sys.path:
        sys.path.insert(0, _r)

from gen_parser import Nodo, parsear, parsear_archivo, nombres_patron  # noqa: E402


def _a_nodo(valor):
    if isinstance(valor, dict) and 'kind' in valor:
        attrs = {k: _a_nodo(v) for k, v in valor.items() if k not in ('kind', 'span')}
        return Nodo(valor['kind'], span=copy.deepcopy(valor.get('span')), **attrs)
    if isinstance(valor, list):
        return [_a_nodo(v) for v in valor]
    return copy.deepcopy(valor)


def ast_desde_dict(datos):
    if not isinstance(datos, dict) or 'kind' not in datos:
        raise ValueError('AST JSON invalido: falta kind')
    return _a_nodo(datos)


def ast_a_dict(ast):
    return ast.to_dict()


def carga_ast(fuente, es_archivo=False):
    """Carga un AST desde codigo fuente, ruta .gen o ruta .json."""
    if es_archivo or (isinstance(fuente, str) and '\n' not in fuente
                      and os.path.isfile(fuente)):
        if fuente.lower().endswith('.json'):
            with open(fuente, encoding='utf-8') as f:
                return ast_desde_dict(json.load(f))
        return parsear_archivo(fuente)
    if isinstance(fuente, str) and fuente.lstrip().startswith('{'):
        return ast_desde_dict(json.loads(fuente))
    return parsear(fuente)


def ast_desde_json(texto_json):
    return ast_desde_dict(json.loads(texto_json))


def ast_a_json(ast, indent=2):
    return json.dumps(ast.to_dict(), ensure_ascii=False, indent=indent)


def guarda_ast(ast, ruta_json, indent=2):
    """Escribe el AST a JSON de forma atomica."""
    ruta_json = os.path.abspath(ruta_json)
    temporal = ruta_json + '.tmp'
    with open(temporal, 'w', encoding='utf-8') as f:
        f.write(ast_a_json(ast, indent))
        f.write('\n')
    os.replace(temporal, ruta_json)
    return ruta_json


def clona_ast(ast):
    return ast_desde_dict(ast.to_dict())


def recorre(nodo, kind=None, _vistos=None):
    """Genera todos los Nodo en orden de profundidad, opcionalmente por kind."""
    if _vistos is None:
        _vistos = set()
    if isinstance(nodo, Nodo):
        if id(nodo) in _vistos:
            return
        _vistos.add(id(nodo))
        if kind is None or nodo.kind == kind:
            yield nodo
        for v in nodo.attrs.values():
            yield from recorre(v, kind, _vistos)
    elif isinstance(nodo, (list, tuple)):
        for v in nodo:
            yield from recorre(v, kind, _vistos)
    elif isinstance(nodo, dict):
        for v in nodo.values():
            yield from recorre(v, kind, _vistos)


def busca(ast, kind):
    return list(recorre(ast, kind))


def nodos_en_span(ast, linea):
    return [n for n in recorre(ast)
            if n.span and n.span.get('linea') == linea]


def _tipo_texto(t):
    if isinstance(t, tuple):
        return '(%s)' % ', '.join(_tipo_texto(x) for x in t)
    if isinstance(t, dict):
        if 'ref' in t:
            return ('&mut ' if t.get('mut') else '&') + _tipo_texto(t['ref'])
        return 'array'
    if isinstance(t, tuple) and len(t) == 3 and t[0] == 'ref':
        return ('&mut ' if t[1] else '&') + _tipo_texto(t[2])
    return str(t) if t is not None else '?'


def simbolos(ast):
    """Tabla de simbolos con spans de declaracion para LSP/MCP/refactor."""
    syms = []
    decls = ast.attrs.get('decls', []) if ast is not None else []

    def add(nombre, clase, nodo, tipo=None, ambito=None):
        if not nombre or nombre == '_':
            return
        syms.append({
            'nombre': nombre,
            'clase': clase,
            'tipo': _tipo_texto(tipo),
            'span': dict(nodo.span) if getattr(nodo, 'span', None) else None,
            'ambito': ambito or '<global>',
        })

    def recorre_bloque(bloque, ambito, fn_nombre):
        if not isinstance(bloque, Nodo):
            return
        if bloque.kind == 'bloque':
            for s in bloque.attrs.get('sentencias', []):
                recorre_sent(s, ambito, fn_nombre)
        else:
            recorre_sent(bloque, ambito, fn_nombre)

    def recorre_sent(s, ambito, fn_nombre):
        if not isinstance(s, Nodo):
            return
        k = s.kind
        if k == 'let':
            if s.attrs.get('patron') is not None:
                for nombre in nombres_patron(s.attrs['patron']):
                    add(nombre, 'let', s, None, ambito)
            else:
                add(s.attrs.get('nombre'), 'let', s, s.attrs.get('tipo'), ambito)
        elif k == 'if':
            recorre_bloque(s.attrs.get('si'), ambito, fn_nombre)
            if s.attrs.get('no'):
                recorre_bloque(s.attrs.get('no'), ambito, fn_nombre)
        elif k in ('for', 'while'):
            if k == 'for':
                add(s.attrs.get('var'), 'for', s, 'i32', ambito)
            recorre_bloque(s.attrs.get('cuerpo'), ambito, fn_nombre)
        elif k == 'match':
            for pat, cuerpo in s.attrs.get('brazos', []):
                for nm in nombres_patron(pat):
                    syms.append({'nombre': nm, 'clase': 'patron', 'tipo': '?',
                                 'span': dict(s.span) if s.span else None,
                                 'ambito': ambito})
                recorre_bloque(cuerpo, ambito, fn_nombre)

    for d in decls:
        if not isinstance(d, Nodo):
            continue
        if d.kind in ('fn', 'struct', 'enum', 'trait'):
            add(d.attrs.get('nombre'), d.kind, d, d.attrs.get('ret'), '<global>')
        if d.kind == 'fn':
            fn_nombre = d.attrs.get('nombre')
            for p in d.attrs.get('params', []):
                add(p.attrs.get('nombre'), 'param', p, p.attrs.get('tipo'), fn_nombre)
            recorre_bloque(d.attrs.get('cuerpo'), fn_nombre, fn_nombre)
        elif d.kind == 'impl':
            for m in d.attrs.get('metodos', []):
                fn_nombre = '%s_%s' % (d.attrs.get('tipo'), m.attrs.get('nombre'))
                add(m.attrs.get('nombre'), 'metodo', m, m.attrs.get('ret'), fn_nombre)
                for p in m.attrs.get('params', []):
                    add(p.attrs.get('nombre'), 'param', p, p.attrs.get('tipo'), fn_nombre)
                recorre_bloque(m.attrs.get('cuerpo'), fn_nombre, fn_nombre)
        elif d.kind == 'struct':
            for campo, tipo in d.attrs.get('campos', []):
                syms.append({'nombre': campo, 'clase': 'campo', 'tipo': _tipo_texto(tipo),
                             'span': dict(d.span) if d.span else None,
                             'ambito': d.attrs.get('nombre')})
        elif d.kind == 'enum':
            for v in d.attrs.get('variantes', []):
                syms.append({'nombre': v.attrs.get('nombre'), 'clase': 'variante',
                             'tipo': d.attrs.get('nombre'),
                             'span': dict(v.span) if v.span else None,
                             'ambito': d.attrs.get('nombre')})
    return syms


def _renombra_patron(pat, viejo, nuevo):
    if isinstance(pat, str):
        if pat == viejo:
            return nuevo, 1
        return pat, 0
    if isinstance(pat, (tuple, list)) and pat:
        if pat[0] == 'tuplepat':
            binds = []
            cambios = 0
            for sub in pat[1] or []:
                nb, nc = _renombra_patron(sub, viejo, nuevo)
                binds.append(nb)
                cambios += nc
            return (pat[0], tuple(binds), pat[2]), cambios
        if pat[0] == 'structpat':
            binds = []
            cambios = 0
            for cn, sub in pat[2] or []:
                nb, nc = _renombra_patron(sub, viejo, nuevo)
                binds.append((cn, nb))
                cambios += nc
            return (pat[0], pat[1], tuple(binds), pat[3]), cambios
    return pat, 0


def renombra_ast(ast, viejo, nuevo):
    """Renombra en el AST identificadores y declaraciones (mutacion in-place)."""
    if not nuevo or not (nuevo.replace('_', '').isalnum() and nuevo[0].isalpha()):
        raise ValueError('nombre invalido: %r' % nuevo)
    cambios = 0
    for n in recorre(ast):
        if n.kind == 'id' and n.attrs.get('nombre') == viejo:
            n.attrs['nombre'] = nuevo
            cambios += 1
        elif n.kind == 'let' and n.attrs.get('patron') is not None:
            pat, nc = _renombra_patron(n.attrs['patron'], viejo, nuevo)
            if nc:
                n.attrs['patron'] = pat
                cambios += nc
        elif n.kind in ('fn', 'struct', 'enum', 'trait', 'let', 'param') \
                and n.attrs.get('nombre') == viejo:
            n.attrs['nombre'] = nuevo
            cambios += 1
        elif n.kind == 'for' and n.attrs.get('var') == viejo:
            n.attrs['var'] = nuevo
            cambios += 1
    return cambios


def sustituye_nodo(ast, objetivo, nuevo):
    """Sustituye un nodo por identidad dentro del arbol; devuelve True si lo hallo."""
    reemplazado = [False]

    def rec(valor):
        if valor is objetivo:
            reemplazado[0] = True
            return nuevo
        if isinstance(valor, Nodo):
            for k, v in list(valor.attrs.items()):
                valor.attrs[k] = rec(v)
        elif isinstance(valor, list):
            return [rec(v) for v in valor]
        elif isinstance(valor, tuple):
            return tuple(rec(v) for v in valor)
        return valor

    if isinstance(ast, Nodo):
        for k, v in list(ast.attrs.items()):
            ast.attrs[k] = rec(v)
    return reemplazado[0]


def edita_ast(ast, funcion):
    """Clona el AST, aplica funcion(ast) y devuelve el clon editado."""
    clon = clona_ast(ast)
    funcion(clon)
    return clon


def valida_ast(ast):
    """Devuelve (diagnosticos_ast, diagnosticos_semanticos) sin lanzar."""
    from gen_verificador_ast import verificar_ast
    from gen_tipos import analiza, ErrorTipos
    d_ast = verificar_ast(ast)
    if d_ast:
        return d_ast, []
    try:
        analiza(ast)
    except ErrorTipos as e:
        return [], [str(e)]
    except Exception as e:
        return [], [str(e)]
    return verificar_ast(ast), []


def ast_resumen(ast):
    """Resumen legible para agentes: funciones, structs, enums y conteos."""
    return {
        'declaraciones': len(ast.attrs.get('decls', [])),
        'funciones': [n.attrs['nombre'] for n in busca(ast, 'fn')],
        'structs': [n.attrs['nombre'] for n in busca(ast, 'struct')],
        'enums': [n.attrs['nombre'] for n in busca(ast, 'enum')],
        'sentencias': len(busca(ast, 'let')),
        'simbolos': len(simbolos(ast)),
    }
