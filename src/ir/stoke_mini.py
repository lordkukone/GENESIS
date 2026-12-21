# -*- coding: utf-8 -*-
"""Optimizador estocastico de GENESIS (estilo STOKE).
Mutaciones aleatorias de un programa + verificacion exhaustiva de equivalencia.
Solo se acepta una mutacion si el programa sigue siendo equivalente Y es mas corto.

Demo: optimiza f(x) = x*x + 2*x + 1
"""
import random

RANGO = range(-40, 41)
random.seed(11)

X = ('x',)
OPS = ['+', '-', '*']
CONST = [0, 1, 2, 3]


def evalua(e, x):
    if e[0] == 'x':
        return x
    if e[0] == 'num':
        return e[1]
    a, b = evalua(e[1], x), evalua(e[2], x)
    return a + b if e[0] == '+' else (a - b if e[0] == '-' else a * b)


def equivalente(e1, e2):
    return all(evalua(e1, x) == evalua(e2, x) for x in RANGO)


def coste(e):
    return 1 if e[0] in ('x', 'num') else 1 + coste(e[1]) + coste(e[2])


def muestra(e):
    if e[0] in ('x', 'num'):
        return str(e[1]) if e[0] == 'num' else 'x'
    return '(%s %s %s)' % (muestra(e[1]), e[0], muestra(e[2]))


def aleatorio(prof=0):
    if prof >= 2 or random.random() < 0.35:
        return X if random.random() < 0.5 else ('num', random.choice(CONST))
    return (random.choice(OPS), aleatorio(prof + 1), aleatorio(prof + 1))


def muta(e):
    """devuelve una variante aleatoria de e"""
    if random.random() < 0.25:
        return aleatorio()
    if e[0] in ('x', 'num'):
        return random.choice([X, ('num', random.choice(CONST)), e])
    a, b = e[1], e[2]
    r = random.random()
    if r < 0.4:
        return (random.choice(OPS), a, b)
    if r < 0.7:
        return (e[0], muta(a), b)
    return (e[0], a, muta(b))


if __name__ == '__main__':
    # objetivo escrito de forma larga: x*x + 2*x + 1
    objetivo = ('+', ('+', ('*', X, X), ('*', ('num', 2), X)), ('num', 1))
    actual = objetivo
    print('objetivo inicial:', muestra(actual), ' coste', coste(actual))
    mejor = actual
    for paso in range(20000):
        cand = muta(actual)
        # VERIFICACION: misma funcion para todo x en el rango
        if equivalente(cand, objetivo) and coste(cand) <= coste(actual):
            if coste(cand) < coste(actual):
                print('paso %5d: %-28s coste %d' % (paso, muestra(cand), coste(cand)))
            actual = cand
    print()
    print('MEJOR ENCONTRADO:', muestra(actual), ' coste', coste(actual))
    print('(verificado en x de -40 a 40)')
