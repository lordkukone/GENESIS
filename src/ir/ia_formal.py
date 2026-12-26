# -*- coding: utf-8 -*-
"""ia_formal.py — prueba FORMAL (SMT con Z3) de las reglas de ia_verificada.

Por que existe: la auditoria del 26/12/2026 (IA verificada 8,5, baja de 8,7) dijo que
`ia_verificada.equivalente` es por MUESTREO (rangos + 10.000 aleatorios deterministas) y no
una prueba formal para todos los i32. Pide SMT (Z3) con overflow y panicos.

Semantica i32 de GENESIS (la misma que _eval_i32): + - * / % panican si el resultado sale de
[-2^31, 2^31-1]; / y % panican si el divisor es 0 o si (a=-2^31, b=-1). / y % TRUNCAN hacia cero.

Para una regla (original, propuesta) se pregunta a Z3 si existe (x, y) en i32 tal que:
  - una expresion panica y la otra no, o
  - las dos terminan y dan valores distintos.
  unsat   -> PROBADA para TODOS los i32
  sat     -> contraejemplo (modelo)
  unknown -> no se decide (y se queda con el muestreo de ia_verificada)

Uso:  python ia_formal.py            (tabla de las PROPUESTAS)
"""
_MIN = -(2 ** 31)
_MAX = 2 ** 31 - 1


def _trunc_div(a, b):
    """Division entera truncando hacia cero (como C/Rust), con divisor != 0."""
    import z3
    return z3.If(b > 0,
                 z3.If(a >= 0, a / b, -((-a) / b)),
                 z3.If(a >= 0, -(a / (-b)), (-a) / (-b)))


def _expr(e, x, y):
    """(valor, ok): valor Int de Z3 y `ok` Bool (True = no panica)."""
    import z3
    op = e[0]
    if op == 'x':
        return x, z3.BoolVal(True)
    if op == 'y':
        return y, z3.BoolVal(True)
    if op == 'num':
        return z3.IntVal(e[1]), z3.BoolVal(True)
    va, oka = _expr(e[1], x, y)
    vb, okb = _expr(e[2], x, y)
    base = z3.And(oka, okb)
    if op in ('+', '-', '*'):
        r = (va + vb) if op == '+' else ((va - vb) if op == '-' else (va * vb))
        return r, z3.And(base, r >= _MIN, r <= _MAX)
    if op in ('/', '%'):
        q = _trunc_div(va, vb)
        seguro = z3.And(base, vb != 0, z3.Not(z3.And(va == _MIN, vb == -1)))
        if op == '/':
            return q, z3.And(seguro, q >= _MIN, q <= _MAX)
        return va - q * vb, seguro
    raise ValueError(op)


def prueba_formal(original, propuesta, timeout_ms=15000):
    """('probada' | 'contraejemplo' | 'desconocida', modelo|None)."""
    import z3
    x = z3.Int('x')
    y = z3.Int('y')
    v1, ok1 = _expr(original, x, y)
    v2, ok2 = _expr(propuesta, x, y)
    s = z3.Solver()
    s.set('timeout', timeout_ms)
    s.add(x >= _MIN, x <= _MAX, y >= _MIN, y <= _MAX)
    s.add(z3.Or(z3.Xor(ok1, ok2), z3.And(ok1, ok2, v1 != v2)))
    r = s.check()
    if r == z3.unsat:
        return 'probada', None
    if r == z3.sat:
        m = s.model()
        return 'contraejemplo', (m.eval(x, model_completion=True).as_long(),
                                 m.eval(y, model_completion=True).as_long())
    return 'desconocida', None


def terna():
    """Prueba las PROPUESTAS de ia_verificada. Devuelve lista de dicts."""
    import ia_verificada as iv
    out = []
    for original, propuesta in iv.PROPUESTAS:
        est, m = prueba_formal(original, propuesta)
        muestreo, _ = iv.equivalente(original, propuesta)
        out.append({'regla': '%s => %s' % (iv.muestra(original), iv.muestra(propuesta)),
                    'formal': est, 'muestreo': muestreo, 'modelo': m})
    return out


def main():
    filas = terna()
    cuenta = {}
    for f in filas:
        cuenta[f['formal']] = cuenta.get(f['formal'], 0) + 1
        extra = ('   contraej x=%s y=%s' % f['modelo']) if f['modelo'] else ''
        print('%-13s muestreo=%-5s  %s%s' % (f['formal'], f['muestreo'], f['regla'], extra))
    print()
    print('resumen:', cuenta)
    for f in filas:
        if (f['formal'] == 'probada') != bool(f['muestreo']):
            print('DISCREPANCIA:', f['regla'], 'formal=', f['formal'], 'muestreo=', f['muestreo'])
    return 0


if __name__ == '__main__':
    import sys
    sys.exit(main())
