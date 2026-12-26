# -*- coding: utf-8 -*-
"""IA verificada - nucleo de propuestas de reglas de optimizacion de GENESIS.

La IA PROPONE reglas de optimizacion. El verificador comprueba equivalencia
exhaustiva en un rango de enteros y solo las correctas entran en la base de
reglas. El bucle esta integrado en el pipeline mediante `gen_ia_loop.py`.
"""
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
    if expr[0] == '/':
        if b == 0:
            raise ZeroDivisionError
        return int(a / b)
    if expr[0] == '%':
        if b == 0:
            raise ZeroDivisionError
        return a - int(a / b) * b
    raise ValueError(expr[0])


_BORDES = [-2147483648, -2147483647, -1073741824, -65536, -46341, -32768,
           -1, 0, 1, 2, 32767, 32768, 46340, 46341, 65535, 65536,
           1073741824, 2147483646, 2147483647]


def _eval_i32(expr, x, y):
    """(valor, ok). ok=False si una operacion sale de i32 (ahi GENESIS panica)."""
    if expr[0] == 'x':
        return x, True
    if expr[0] == 'y':
        return y, True
    if expr[0] == 'num':
        return expr[1], True
    a, oka = _eval_i32(expr[1], x, y)
    if not oka:
        return 0, False
    b, okb = _eval_i32(expr[2], x, y)
    if not okb:
        return 0, False
    if expr[0] == '/':
        if b == 0 or (a == -2147483648 and b == -1):
            return 0, False
        q = abs(a) // abs(b)
        if (a < 0) != (b < 0):
            q = -q
        return q, True
    if expr[0] == '%':
        if b == 0 or (a == -2147483648 and b == -1):
            return 0, False
        q = abs(a) // abs(b)
        if (a < 0) != (b < 0):
            q = -q
        return a - q * b, True
    if expr[0] == '+':
        r = a + b
    elif expr[0] == '-':
        r = a - b
    elif expr[0] == '*':
        r = a * b
    else:
        return 0, False
    if r < -2147483648 or r > 2147483647:
        return 0, False
    return r, True


def equivalente(e1, e2):
    import random
    pares = [(x, y) for x in RANGO_X for y in RANGO_Y]
    pares += [(x, y) for x in _BORDES for y in _BORDES]
    rnd = random.Random(20261226)
    for _ in range(10000):
        pares.append((rnd.randint(-2147483648, 2147483647),
                      rnd.randint(-2147483648, 2147483647)))
    for x, y in pares:
        v1, ok1 = _eval_i32(e1, x, y)
        v2, ok2 = _eval_i32(e2, x, y)
        if ok1 != ok2:
            return False, (x, y)      # uno peta y el otro no: NO equivalentes
        if not ok1:
            continue                  # los dos petan igual
        if v1 != v2:
            return False, (x, y)
    return True, None


def muestra(e):
    if e[0] in ('x', 'y'):
        return e[0]
    if e[0] == 'num':
        return str(e[1])
    return '(%s %s %s)' % (muestra(e[1]), e[0], muestra(e[2]))


X = ('x',)
Y = ('y',)
PROPUESTAS = [
    (('*', X, ('num', 2)), ('+', X, X)),
    (('+', X, ('num', 0)), X),
    (('*', X, ('num', 1)), X),
    (('*', X, ('num', 0)), ('num', 0)),
    (('-', ('+', X, ('num', 1)), ('num', 1)), X),
    (('+', X, Y), ('+', Y, X)),
    (('-', X, ('num', 0)), X),
    (('/', X, ('num', 1)), X),
    (('%', X, ('num', 1)), ('num', 0)),
    (('-', X, X), ('num', 0)),
    (('*', X, ('num', 2)), ('+', X, X)),
    (('+', ('num', 0), X), X),
    (('*', ('num', 1), X), X),
    (('*', ('num', 0), X), ('num', 0)),
    (('*', ('num', 2), X), ('+', X, X)),
    (('*', X, Y), ('*', Y, X)),
    # MALAS a proposito (la IA tambien se equivoca):
    (('*', X, ('num', 2)), ('+', X, ('num', 1))),
    (('+', X, Y), ('*', X, Y)),
    (('-', X, X), ('num', 1)),
    # --- ampliacion 26/12 (IA 10): identidades que respetan el panico por overflow de i32
    (('*', X, ('num', 3)), ('+', ('+', X, X), X)),
    (('*', ('num', 3), X), ('+', ('+', X, X), X)),
    (('*', X, ('num', 4)), ('+', ('+', X, X), ('+', X, X))),
    (('*', X, ('num', -1)), ('-', ('num', 0), X)),
    (('*', ('num', -1), X), ('-', ('num', 0), X)),
    (('/', X, ('num', -1)), ('-', ('num', 0), X)),
    (('-', ('num', 0), X), ('*', X, ('num', -1))),
    (('+', X, X), ('*', X, ('num', 2))),
    (('+', ('*', X, ('num', 0)), Y), Y),
    (('*', ('-', X, X), Y), ('num', 0)),
    # MALAS nuevas (tentadoras y falsas: el verificador debe cazarlas con contraejemplo)
    (('/', X, X), ('num', 1)),
    (('%', X, ('num', -1)), ('num', 0)),
    (('-', ('+', X, Y), Y), X),
    (('/', ('*', X, ('num', 2)), ('num', 2)), X),
    (('-', ('*', X, ('num', 2)), X), X),
    (('/', ('num', 0), X), ('num', 0)),
]


def main():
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


if __name__ == '__main__':
    main()
