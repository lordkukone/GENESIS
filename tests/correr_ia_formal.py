# -*- coding: utf-8 -*-
"""Suite de la IA formal (SMT con Z3): ia_formal.py cruzado con ia_verificada/gen_ia_loop.

- 25 reglas PROBADAS por Z3 (unsat: no existe (x,y) i32 que las separe)
- 10 reglas con CONTRAEJEMPLO (sat)
- 0 desconocidas
- acuerdo total: probadas == aceptadas por el bucle; contraejemplos == rechazadas por el muestreo
- sin Z3 instalado la suite lo avisa y no falla (la prueba formal es opcional)
Uso: python correr_ia_formal.py
"""
import os
import sys

RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(RAIZ, '..', 'src')
for d in ('parser', 'semantica', 'ir', 'compiler'):
    sys.path.insert(0, os.path.join(SRC, d))


def main():
    try:
        import z3  # noqa: F401
    except ImportError:
        print('[AVISO] Z3 no instalado: no se ejecuta la prueba formal (pip install z3-solver)')
        print('TOTAL=0 OK=0 FALLA=0')
        return 0
    import ia_formal
    import gen_ia_loop
    filas = ia_formal.terna()
    prob = [f for f in filas if f['formal'] == 'probada']
    ce = [f for f in filas if f['formal'] == 'contraejemplo']
    des = [f for f in filas if f['formal'] == 'desconocida']
    fallos = []

    ok = (len(prob) == 25 and len(ce) == 10 and len(des) == 0)
    print(('[OK]' if ok else '[FALLA]') + ' formal: probadas=%d contraejemplos=%d desconocidas=%d'
          % (len(prob), len(ce), len(des)))
    if not ok:
        fallos.append('cuentas')

    r = gen_ia_loop.bucle_ia_verificado()
    aceptadas = set(x['regla'] for x in r['aceptadas'])
    probadas = set(f['regla'] for f in prob)
    ok2 = (aceptadas == probadas)
    print(('[OK]' if ok2 else '[FALLA]') + ' acuerdo formal <-> bucle: aceptadas=%d probadas=%d'
          % (len(aceptadas), len(probadas)))
    if not ok2:
        fallos.append('acuerdo')
        for x in sorted(aceptadas ^ probadas):
            print('    solo en uno:', x)

    disc = [f for f in filas if (f['formal'] == 'probada') != bool(f['muestreo'])]
    ok3 = not disc
    print(('[OK]' if ok3 else '[FALLA]') + ' formal == muestreo en las %d reglas' % len(filas))
    if not ok3:
        fallos.append('muestreo')
        for f in disc:
            print('    discrepancia:', f['regla'], f['formal'], f['muestreo'])

    modelos = [f for f in ce if f['modelo'] and
               -2147483648 <= f['modelo'][0] <= 2147483647 and -2147483648 <= f['modelo'][1] <= 2147483647]
    ok4 = (len(modelos) == 10)
    print(('[OK]' if ok4 else '[FALLA]') + ' contraejemplos con modelo i32 valido: %d/%d' % (len(modelos), len(ce)))
    if not ok4:
        fallos.append('modelos')

    total = 4
    print('TOTAL=%d OK=%d FALLA=%d' % (total, total - len(fallos), len(fallos)))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
