# -*- coding: utf-8 -*-
"""IA verificada - el nucleo del autopilot de GENESIS.
La IA PROPONE reglas de optimizacion. El compilador las VERIFICA (equivalencia
exhaustiva) y solo las correctas entran en la base de reglas.

Demo: hay propuestas buenas y propuestas MALAS a proposito - el verificador
tiene que aceptar las buenas y rechazar las malas.
"""
import itertools

RANGO_X = range(-30, 31)
RANGO_Y = range(-15, 16)


def evalua(expr, x, y):
    """expr en forma prefija: ('+', a, b) | ('x',) | ('y',) | ('num', n)"""
    if expr[0] == 'x':
        return x
    if expr[0] == 'y':
        return y
    if expr[0] == 'num':
        return expr[1]
    a = evalua(expr[1], x, y)
    b = evalua(expr[2], x, y)
    if expr[0] == '+':
        return a + b
    if expr[0] == '-':
        return a - b
    if expr[0] == '*':
        return a * b
    raise ValueError(expr[0])


def equivalente(e1, e2):
    for x in RANGO_X:
        for y in RANGO_Y:
            if evalua(e1, x, y) != evalua(e2, x, y):
                return False, (x, y)
    return True, None


def muestra(e):
    if e[0] in ('x', 'y'):
        return e[0]
    if e[0] == 'num':
        return str(e[1])
    return '(%s %s %s)' % (muestra(e[1]), e[0], muestra(e[2]))


# ---------- propuestas de la "IA" (algunas correctas, otras inventadas) ----------
X = ('x',)
Y = ('y',)
PROPUESTAS = [
    (('*', X, ('num', 2)), ('+', X, X)),
    (('+', X, ('num', 0)), X),
    (('*', X, ('num', 1)), X),
    (('*', X, ('num', 0)), ('num', 0)),
    (('-', ('+', X, ('num', 1)), ('num', 1)), X),
    (('+', X, Y), ('+', Y, X)),
    # MALAS a proposito (la IA tambien se equivoca):
    (('*', X, ('num', 2)), ('+', X, ('num', 1))),
    (('+', X, Y), ('*', X, Y)),
    (('-', X, X), ('num', 1)),
]

base = []
print('bucle: IA propone -> compilador verifica')
print('=' * 60)
for original, propuesta in PROPUESTAS:
    ok, contra = equivalente(original, propuesta)
    texto = '%s  ->  %s' % (muestra(original), muestra(propuesta))
    if ok:
        base.append((original, propuesta))
        print('ACEPTADA   ' + texto)
    else:
        print('RECHAZADA  ' + texto + '   (falla en x=%d, y=%d)' % contra)

print()
print('base de reglas verificada: %d reglas' % len(base))
for o, p in base:
    print('   ', muestra(o), '=>', muestra(p))
