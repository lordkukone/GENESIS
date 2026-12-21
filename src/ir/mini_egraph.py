# -*- coding: utf-8 -*-
"""Mini e-graph (equality saturation) para expresiones aritmeticas de GENESIS.
Demostracion real: se aplican reglas de reescritura y se extrae la expresion
mas pequena equivalente. Sin dependencias.

Uso: python mini_egraph.py
"""
from collections import defaultdict


class EGraph:
    def __init__(self):
        self.padre = []       # union-find
        self.nodos = []       # id -> (op, [hijos])
        self.clases = defaultdict(list)  # clase -> [e-nodo ids]

    # ---------- union-find ----------
    def nuevo(self):
        i = len(self.padre)
        self.padre.append(i)
        return i

    def find(self, x):
        while self.padre[x] != x:
            self.padre[x] = self.padre[self.padre[x]]
            x = self.padre[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        self.padre[max(ra, rb)] = min(ra, rb)
        return True

    # ---------- e-nodos ----------
    def add(self, op, hijos):
        hijos = [self.find(h) for h in hijos]
        clave = (op, tuple(hijos))
        for nid in self.clases[self.find(hijos[0])] if hijos else []:
            n = self.nodos[nid]
            if (n[0], tuple(self.find(h) for h in n[1])) == clave:
                return self.find(nid)
        i = self.nuevo()
        self.nodos.append((op, hijos))
        self.clases[i].append(i)
        return self.find(i)

    def rebuild(self):
        for _ in range(10):
            cambio = False
            for nid, (op, hijos) in enumerate(self.nodos):
                clave = (op, tuple(self.find(h) for h in hijos))
                for otro in list(self.clases[self.find(hijos[0])] if hijos else []):
                    if otro == nid:
                        continue
                    o2 = self.nodos[otro]
                    if (o2[0], tuple(self.find(h) for h in o2[1])) == clave:
                        if self.union(nid, otro):
                            cambio = True
            if not cambio:
                break


def construye(expr):
    """expr: arbol (op, izq, der) o ('var', nombre) o ('num', n)"""
    eg = EGraph()
    def rec(e):
        if e[0] == 'var':
            return eg.add('var:' + e[1], [])
        if e[0] == 'num':
            return eg.add('num:' + str(e[1]), [])
        a = rec(e[1]); b = rec(e[2])
        return eg.add(e[0], [a, b])
    raiz = rec(expr)
    return eg, raiz


def satura(eg, vueltas=5):
    reglas_aplicadas = 0
    for _ in range(vueltas):
        cambios = 0
        nodos = list(eg.nodos)
        for nid, (op, hijos) in enumerate(nodos):
            if op in ('+', '-', '*') and len(hijos) == 2:
                a, b = eg.find(hijos[0]), eg.find(hijos[1])
                na, nb = eg.nodos[a], eg.nodos[b]
                # x + 0 = x ; x * 1 = x ; x * 0 = 0
                if op == '+' and nb[0] == 'num:0':
                    if eg.union(nid, a): cambios += 1
                if op == '+' and na[0] == 'num:0':
                    if eg.union(nid, b): cambios += 1
                if op == '*' and nb[0] == 'num:1':
                    if eg.union(nid, a): cambios += 1
                if op == '*' and na[0] == 'num:1':
                    if eg.union(nid, b): cambios += 1
                if op == '*' and (na[0] == 'num:0' or nb[0] == 'num:0'):
                    cero = eg.add('num:0', [])
                    if eg.union(nid, cero): cambios += 1
                # conmutatividad
                if op in ('+', '*'):
                    alt = eg.add(op, [b, a])
                    if eg.union(nid, alt): cambios += 1
        eg.rebuild()
        reglas_aplicadas += cambios
        if cambios == 0:
            break
    return reglas_aplicadas


def tamano(eg, clase, memo=None):
    memo = memo or {}
    clase = eg.find(clase)
    if clase in memo:
        return memo[clase]
    mejor = None
    mejor_expr = None
    for nid in eg.clases[clase]:
        op, hijos = eg.nodos[nid]
        if not hijos:
            t, e = 1, op
        else:
            sub = [tamano(eg, h, memo) for h in hijos]
            t = 1 + sum(s[0] for s in sub)
            e = '(%s %s %s)' % (sub[0][1], op, sub[1][1])
        if mejor is None or t < mejor:
            mejor, mejor_expr = t, e
    memo[clase] = (mejor, mejor_expr)
    return memo[clase]


if __name__ == '__main__':
    # ((x * 1) + 0) * (y + 0)
    x = ('var', 'x')
    y = ('var', 'y')
    expr = ('*', ('+', ('*', x, ('num', 1)), ('num', 0)), ('+', y, ('num', 0)))
    eg, raiz = construye(expr)
    n = satura(eg)
    tam, texto = tamano(eg, raiz)
    print('expresion original: ((x * 1) + 0) * (y + 0)')
    print('reglas aplicadas:', n)
    print('clases:', len(set(eg.find(i) for i in range(len(eg.padre)))))
    print('MEJOR EXTRAIDA ...', texto)
