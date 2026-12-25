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
    'const': ('nombre', 'tipo', 'valor'),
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
    'ifexpr': ('cond', 'si', 'no'),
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
    'interp': ('partes',),
    'id': ('nombre',),
    'unop': ('op', 'valor'),
    'ref': ('mutable', 'valor'),
    'binop': ('op', 'izq', 'der'),
    'cast': ('valor', 'tipo'),
    'llamada': ('fn', 'args'),
    'campo': ('base', 'nombre'),
    'index': ('base', 'indice'),
    'propagar': ('valor',),
    'spawn': ('expr',),
    'await': ('expr',),
    'structlit': ('tipo', 'campos'),
    'tuplelit': ('items',),
    'arraylit': ('items',),
    'constructor': ('variante', 'valor', 'tipo'),
    'enumvar': ('enum', 'variante'),
    'enumctor': ('variante', 'tipo', 'valores'),
    'lambda': ('params', 'cuerpo'),
}

# Atributos que, si existen, deben ser listas.
ATRIBUTOS_LISTA = (
    'decls', 'params', 'metodos', 'campos', 'sentencias', 'args', 'items',
    'brazos', 'variantes', 'valores', 'genericos', 'partes',
)
# Listas de pares (nombre/patron, valor) que se validan como tuplas de 2.
PARES_LISTA = ('campos', 'brazos', 'valores')


class DiagnosticoAST(object):
    fase = 'ast'

    def __init__(self, codigo, mensaje, linea=None, columna=None):
        self.codigo = codigo
        self.mensaje = mensaje
        self.linea = linea
        self.columna = columna

    def to_dict(self):
        return {
            'fase': self.fase,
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
    fase = 'ast'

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
        span = ast.span if isinstance(ast.span, dict) else {}
        diagnosticos.append(DiagnosticoAST(
            'AST001', 'la raiz debe ser programa, es %r' % ast.kind,
            span.get('linea'), span.get('columna')))
    en_pila = set()
    visitados = set()

    def diag(codigo, mensaje, nodo):
        span = nodo.span if isinstance(nodo, Nodo) and isinstance(
            nodo.span, dict) else {}
        diagnosticos.append(DiagnosticoAST(
            codigo, mensaje, span.get('linea'), span.get('columna')))

    def revisa_span(n):
        if not exigir_span:
            return
        s = n.span
        if not isinstance(s, dict):
            diag('AST003', 'nodo %s sin span valido' % n.kind, n)
            return
        claves = ('linea', 'columna', 'linea_fin', 'columna_fin')
        faltan = [k for k in claves if k not in s]
        if faltan:
            diag('AST003', 'span de %s sin claves: %s' % (
                n.kind, ', '.join(faltan)), n)
            return
        valores = [s[k] for k in claves]
        if not all(isinstance(x, int) and not isinstance(x, bool)
                   for x in valores):
            diag('AST003', 'span invalido en %s: %r' % (n.kind, s), n)
            return
        li, co, lf, cf = valores
        if li < 1 or co < 1 or lf < 1 or cf < 1 or (lf, cf) < (li, co):
            diag('AST003', 'span invalido en %s: %r' % (n.kind, s), n)

    def revisa_valor(valor, nodo):
        if isinstance(valor, Nodo):
            revisa_nodo(valor)
            return
        if not isinstance(valor, (list, tuple, dict)):
            return
        oid = id(valor)
        if oid in en_pila:
            diag('AST005', 'ciclo detectado en la estructura de %s' % (
                nodo.kind), nodo)
            return
        en_pila.add(oid)
        try:
            elementos = valor.values() if isinstance(valor, dict) else valor
            for x in elementos:
                revisa_valor(x, nodo)
        finally:
            en_pila.discard(oid)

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
            if not isinstance(n.attrs, dict):
                diag('AST002', 'atributos de %s no son dict' % n.kind, n)
                return
            req = ATRIBUTOS_REQUERIDOS.get(n.kind)
            if req is None:
                diag('AST001', 'kind de nodo desconocido: %r' % n.kind, n)
            else:
                for clave in req:
                    if clave not in n.attrs:
                        diag('AST002', 'nodo %s sin atributo %s' % (
                            n.kind, clave), n)
            for clave in ATRIBUTOS_LISTA:
                if clave in n.attrs and not isinstance(n.attrs[clave], list):
                    diag('AST004', '%s.%s no es lista' % (n.kind, clave), n)
            for clave in PARES_LISTA:
                v = n.attrs.get(clave)
                if not isinstance(v, list):
                    continue
                for par in v:
                    if not isinstance(par, (tuple, list)) or len(par) != 2:
                        diag('AST004', '%s.%s mal formado' % (
                            n.kind, clave), n)
                        continue
                    if clave in ('campos', 'valores') and not isinstance(
                            par[0], str):
                        diag('AST004', 'nombre de %s no es str en %s' % (
                            clave, n.kind), n)
                    if n.kind in ('match', 'structlit', 'enumctor') and not isinstance(
                            par[1], Nodo):
                        diag('AST004', '%s de %s sin Nodo' % (
                            clave, n.kind), n)
            for v in n.attrs.values():
                revisa_valor(v, n)
        finally:
            en_pila.discard(oid)

    revisa_nodo(ast)
    if comprobar_json:
        try:
            json.dumps(ast.to_dict(), ensure_ascii=False)
        except Exception as e:
            span = ast.span if isinstance(ast.span, dict) else {}
            diagnosticos.append(DiagnosticoAST(
                'AST006', 'AST no serializable a JSON: %s' % e,
                span.get('linea'), span.get('columna')))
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
