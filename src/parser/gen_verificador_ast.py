# -*- coding: utf-8 -*-
"""GENESIS - verificador estructural del AST y de sus spans.

Comprueba que un AST producido por el parser tiene:
- nodos con kind conocido y atributos requeridos;
- spans con linea/columna validas y fin >= inicio;
- hijos que son Nodo/lista/tupla/dict con estructura coherente;
- sin ciclos accidentales en la estructura.

Las reglas semanticas (tipos, nombres, control de flujo) las comprueba
`gen_tipos.analiza`; este verificador es independiente y se puede ejecutar
antes o despues de la semantica. No modifica el AST.
"""
import json
import os
import sys

RAIZ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, RAIZ)
from gen_parser import Nodo, parsear, parsear_archivo  # noqa: E402

ATRIBUTOS_REQUERIDOS = {
    'programa': ('decls',),
    'module': ('nombre',),
    'use': ('ruta',),
    'fn': ('nombre', 'receptor', 'genericos', 'params', 'ret', 'cuerpo'),
    'param': ('nombre', 'tipo'),
    'struct': ('nombre', 'genericos', 'campos'),
    'enum': ('nombre', 'genericos', 'variantes'),
    'variante': ('nombre', 'forma', 'campos'),
    'trait': ('nombre', 'metodos'),
    'impl': ('rasgo', 'tipo', 'metodos'),
    'bloque': ('sentencias',),
    'let': ('nombre', 'mutable', 'tipo', 'valor'),
    'assign': ('target', 'op', 'valor'),
    'exprstmt': ('expr',),
    'if': ('cond', 'si', 'no'),
    'while': ('cond', 'cuerpo'),
    'for': ('var', 'ini', 'fin', 'cuerpo'),
    'match': ('valor', 'brazos'),
    'break': (),
    'continue': (),
    'return': ('valor',),
    'assert': ('cond',),
    'panic': ('msg',),
    'gpu': ('unidad', 'cuerpo'),
    'num': ('valor',),
    'float': ('valor', 'tipo'),
    'bool': ('valor',),
    'str': ('valor',),
    'id': ('nombre',),
    'unop': ('op', 'valor'),
    'binop': ('op', 'izq', 'der'),
    'cast': ('valor', 'tipo'),
    'llamada': ('fn', 'args'),
    'campo': ('base', 'nombre'),
    'index': ('base', 'indice'),
    'propagar': ('valor',),
    'structlit': ('tipo', 'campos'),
    'arraylit': ('items',),
    'constructor': ('variante', 'tipo'),
    'enumvar': ('enum', 'variante'),
    'enumctor': ('variante', 'tipo', 'valores'),
    'lambda': ('params', 'cuerpo'),
}

# Listas que deben contener Nodo si tienen elementos (o tuplas de Nodo).
LISTAS_NODO = (
    'decls', 'params', 'metodos', 'campos', 'sentencias', 'args', 'items',
    'brazos', 'cuerpo', 'variantes', 'valores',
)


class DiagnosticoAST(object):
    def __init__(self, codigo, mensaje, linea=None, columna=None):
        self.codigo = codigo
        self.mensaje = mensaje
        self.linea = linea
        self.columna = columna

    def to_dict(self):
        return {
            'codigo': self.codigo,
            'mensaje': self.mensaje,
            'linea': self.linea,
            'columna': self.columna,
        }

    def __str__(self):
        if self.linea is not None:
            return 'linea %s:%s [%s]: %s' % (
                self.linea, self.columna, self.codigo, self.mensaje)
        return '[%s]: %s' % (self.codigo, self.mensaje)

    def __repr__(self):
        return 'DiagnosticoAST(%r, %r, %r, %r)' % (
            self.codigo, self.mensaje, self.linea, self.columna)


class ErrorAST(Exception):
    def __init__(self, diagnosticos):
        self.diagnosticos = diagnosticos
        super().__init__('; '.join(str(d) for d in diagnosticos))


def verificar_ast(ast, exigir_span=True, comprobar_json=True):
    """Devuelve una lista de DiagnosticoAST; vacia si el AST es valido."""
    diagnosticos = []

    if not isinstance(ast, Nodo):
        diagnosticos.append(DiagnosticoAST(
            'AST001', 'la raiz no es un Nodo: %s' % type(ast).__name__))
        return diagnosticos
    if ast.kind != 'programa':
        diagnosticos.append(DiagnosticoAST(
            'AST001', 'la raiz debe ser programa, es %r' % ast.kind))
    en_pila = set()
    visitados = set()

    def diag(codigo, mensaje, nodo):
        span = nodo.span if isinstance(nodo, Nodo) and nodo.span else {}
        diagnosticos.append(DiagnosticoAST(
            codigo, mensaje, span.get('linea'), span.get('columna')))

    def revisa_span(n):
        if not exigir_span:
            return
        s = n.span
        if not isinstance(s, dict):
            diag('AST003', 'nodo %s sin span valido' % n.kind, n)
            return
        faltan = [k for k in ('linea', 'columna', 'linea_fin', 'columna_fin')
                  if k not in s]
        if faltan:
            diag('AST003', 'span de %s sin claves: %s' % (
                n.kind, ', '.join(faltan)), n)
            return
        try:
            li, co, lf, cf = s['linea'], s['columna'], s['linea_fin'], s['columna_fin']
            if not all(isinstance(x, int) and not isinstance(x, bool)
                       for x in (li, co, lf, cf)):
                raise TypeError('no enteros')
            if li < 1 or co < 1 or (lf, cf) < (li, co):
                raise ValueError('fuera de rango')
        except Exception:
            diag('AST003', 'span invalido en %s: %r' % (n.kind, s), n)

    def revisa_valor(valor, padre, clave):
        if isinstance(valor, Nodo):
            revisa_nodo(valor)
        elif isinstance(valor, (list, tuple)):
            for i, x in enumerate(valor):
                if isinstance(x, (list, tuple)):
                    revisa_valor(x, padre, '%s[%d]' % (clave, i))
                elif isinstance(x, Nodo):
                    revisa_nodo(x)
        elif isinstance(valor, dict):
            for k, x in valor.items():
                if isinstance(x, Nodo):
                    revisa_nodo(x)

    def revisa_nodo(n):
        if not isinstance(n, Nodo):
            return
        oid = id(n)
        if oid in en_pila:
            diag('AST005', 'ciclo detectado en el AST en %s' % n.kind, n)
            return
        if oid in visitados:
            return
        visitados.add(oid)
        en_pila.add(oid)
        try:
            revisa_span(n)
            if not isinstance(n.kind, str) or not n.kind:
                diag('AST001', 'nodo sin kind valido', n)
                return
            req = ATRIBUTOS_REQUERIDOS.get(n.kind)
            if req is None:
                diag('AST001', 'kind de nodo desconocido: %r' % n.kind, n)
            else:
                for clave in req:
                    if clave not in n.attrs:
                        diag('AST002', 'nodo %s sin atributo %s' % (
                            n.kind, clave), n)
            if n.kind == 'programa':
                decls = n.attrs.get('decls')
                if not isinstance(decls, list):
                    diag('AST004', 'programa.decls no es lista', n)
            elif n.kind == 'fn':
                if n.attrs.get('params') is not None and not isinstance(
                        n.attrs.get('params'), list):
                    diag('AST004', 'fn.params no es lista', n)
                if n.attrs.get('genericos') is not None and not isinstance(
                        n.attrs.get('genericos'), list):
                    diag('AST004', 'fn.genericos no es lista', n)
            elif n.kind == 'bloque':
                if not isinstance(n.attrs.get('sentencias'), list):
                    diag('AST004', 'bloque.sentencias no es lista', n)
            elif n.kind == 'match':
                if not isinstance(n.attrs.get('brazos'), list):
                    diag('AST004', 'match.brazos no es lista', n)
            for clave in LISTAS_NODO:
                v = n.attrs.get(clave)
                if isinstance(v, list) and v:
                    if n.kind == 'match' and clave == 'brazos':
                        for arm in v:
                            if not isinstance(arm, (tuple, list)) or len(arm) != 2:
                                diag('AST004',
                                     'brazo de match mal formado', n)
                    elif n.kind in ('struct', 'variante') and clave == 'campos':
                        for campo in v:
                            if not isinstance(campo, (tuple, list)) or len(campo) != 2:
                                diag('AST004', 'campo de struct mal formado', n)
                            elif not isinstance(campo[0], str):
                                diag('AST004', 'nombre de campo no es str', n)
                    elif n.kind == 'enumctor' and clave == 'valores':
                        for item in v:
                            if not isinstance(item, (tuple, list)) or len(item) != 2:
                                diag('AST004', 'valor de enum mal formado', n)
            for clave, v in n.attrs.items():
                revisa_valor(v, n, clave)
        finally:
            en_pila.discard(oid)

    revisa_nodo(ast)
    if comprobar_json:
        try:
            json.dumps(ast.to_dict(), ensure_ascii=False)
        except Exception as e:
            diagnosticos.append(DiagnosticoAST(
                'AST006', 'AST no serializable a JSON: %s' % e,
                ast.span.get('linea') if ast.span else None,
                ast.span.get('columna') if ast.span else None))
    return diagnosticos


def exige_ast_valida(ast, exigir_span=True, comprobar_json=True):
    ds = verificar_ast(ast, exigir_span, comprobar_json)
    if ds:
        raise ErrorAST(ds)
    return ast


def main():
    if len(sys.argv) != 2:
        sys.stderr.write('uso: gen_verificador_ast.py programa.gen\n')
        return 2
    try:
        ast = parsear_archivo(sys.argv[1])
    except Exception as e:
        sys.stderr.write('error de parseo: %s\n' % e)
        return 1
    ds = verificar_ast(ast)
    print(json.dumps([d.to_dict() for d in ds], ensure_ascii=False, indent=2))
    return 1 if ds else 0


if __name__ == '__main__':
    sys.exit(main())
