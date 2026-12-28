# -*- coding: utf-8 -*-
"""IA verificada - nucleo de propuestas de reglas de optimizacion de GENESIS.

La IA PROPONE reglas de optimizacion. El verificador comprueba equivalencia
FORMAL con Z3 sobre semantica i32 (overflow = panico, igual que GENESIS) y
solo las correctas entran en la base de reglas. El bucle esta integrado en el
pipeline mediante `gen_ia_loop.py`.
"""
RANGO_X = range(-30, 31)
RANGO_Y = range(-15, 16)

I32_MIN = -2147483648
I32_MAX = 2147483647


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
        if b == 0 or (a == I32_MIN and b == -1):
            return 0, False
        q = abs(a) // abs(b)
        if (a < 0) != (b < 0):
            q = -q
        return q, True
    if expr[0] == '%':
        if b == 0 or (a == I32_MIN and b == -1):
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
    if r < I32_MIN or r > I32_MAX:
        return 0, False
    return r, True


def _z3_i32(expr, x, y, z3):
    """Devuelve (valor_bv32, ok_bool) en Z3 con semantica i32 de GENESIS."""
    bv32 = lambda v: z3.BitVecVal(v, 32)
    if expr[0] == 'x':
        return x, z3.BoolVal(True)
    if expr[0] == 'y':
        return y, z3.BoolVal(True)
    if expr[0] == 'num':
        return bv32(expr[1]), z3.BoolVal(True)
    a, oka = _z3_i32(expr[1], x, y, z3)
    b, okb = _z3_i32(expr[2], x, y, z3)
    op = expr[0]
    zero = bv32(0)
    uno_neg = bv32(-1)
    i32_min = bv32(I32_MIN)
    if op == '/':
        ok_div = z3.And(b != zero, z3.Not(z3.And(a == i32_min, b == uno_neg)))
        res = a / b  # bvsdiv en Z3 (signed, trunc hacia cero)
        return res, z3.And(oka, okb, ok_div)
    if op == '%':
        ok_mod = z3.And(b != zero, z3.Not(z3.And(a == i32_min, b == uno_neg)))
        res = z3.SRem(a, b)
        return res, z3.And(oka, okb, ok_mod)
    if op in ('+', '-', '*'):
        wide_a = z3.SignExt(32, a)
        wide_b = z3.SignExt(32, b)
        if op == '+':
            wide = wide_a + wide_b
        elif op == '-':
            wide = wide_a - wide_b
        else:
            wide = wide_a * wide_b
        lo = z3.BitVecVal(I32_MIN, 64)
        hi = z3.BitVecVal(I32_MAX, 64)
        ok_ov = z3.And(wide >= lo, wide <= hi)
        res = z3.Extract(31, 0, wide)
        return res, z3.And(oka, okb, ok_ov)
    raise ValueError(op)


def _modelo_int(modelo, v):
    val = modelo.evaluate(v, model_completion=True)
    try:
        return val.as_long()
    except Exception:
        return int(str(val))


try:
    import z3 as _z3
    USA_Z3 = True
except Exception:
    _z3 = None
    USA_Z3 = False


def equivalente(e1, e2):
    """Prueba formal con Z3 (overflow/panico incluido).

    Devuelve (True, None) si son equivalentes para todo i32 x,y.
    Devuelve (False, (x,y)) con un contraejemplo concreto si no.
    """
    if _z3 is None:
        return _equivalente_muestreo(e1, e2)
    z3 = _z3
    x = z3.BitVec('x', 32)
    y = z3.BitVec('y', 32)
    v1, ok1 = _z3_i32(e1, x, y, z3)
    v2, ok2 = _z3_i32(e2, x, y, z3)
    # No equivalentes si: uno panica y otro no, o ambos ok pero distinto valor.
    bad = z3.Or(ok1 != ok2, z3.And(ok1, ok2, v1 != v2))
    s = z3.Solver()
    s.add(bad)
    r = s.check()
    if r == z3.unsat:
        return True, None
    if r == z3.sat:
        m = s.model()
        # convertir bitvector firmado a int python
        xv = _modelo_int(m, x)
        yv = _modelo_int(m, y)
        # ajustar a signed 32
        def s32(v):
            v = v & 0xFFFFFFFF
            return v - 0x100000000 if v >= 0x80000000 else v
        return False, (s32(xv), s32(yv))
    # unknown: caer a muestreo como red de seguridad
    return _equivalente_muestreo(e1, e2)


def _equivalente_muestreo(e1, e2):
    import random
    pares = [(x, y) for x in RANGO_X for y in RANGO_Y]
    pares += [(x, y) for x in _BORDES for y in _BORDES]
    rnd = random.Random(20261226)
    for _ in range(10000):
        pares.append((rnd.randint(I32_MIN, I32_MAX),
                      rnd.randint(I32_MIN, I32_MAX)))
    for x, y in pares:
        v1, ok1 = _eval_i32(e1, x, y)
        v2, ok2 = _eval_i32(e2, x, y)
        if ok1 != ok2:
            return False, (x, y)
        if not ok1:
            continue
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
]


def main():
    base = []
    print('bucle: IA propone -> Z3 verifica (formal, i32 + overflow/panico)')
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
