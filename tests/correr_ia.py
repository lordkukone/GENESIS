# -*- coding: utf-8 -*-
"""Suite de la IA verificada de GENESIS (gen_ia_loop + ia_verificada).
- 15 reglas aceptadas / 4 rechazadas / 12 aplicables al SSA
- aplicador: constantes a la derecha e izquierda, x-x->0, x%1->0, conmutativas + y *
- speedup: cadena de 8 patrones -> opt-ssa deja `ret %a`
Uso: python correr_ia.py"""
import os, subprocess, sys, tempfile
RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(RAIZ, '..', 'src')
for d in ('parser', 'semantica', 'ir', 'compiler'):
    sys.path.insert(0, os.path.join(SRC, d))
import gen_ia_loop as ia


def main():
    fallos = []
    r = ia.bucle_ia_verificado()
    acc = len(r['aceptadas']); rec = len(r['rechazadas'])
    ap = sum(1 for x in r['aceptadas'] if x['aplicable'])
    ok = (acc == 15 and rec == 4 and ap == 12)
    print(('[OK]' if ok else '[FALLA]') + ' reglas: aceptadas=%d rechazadas=%d aplicables=%d' % (acc, rec, ap))
    if not ok: fallos.append('reglas')

    # verificacion formal por Z3 (no muestreo)
    try:
        import ia_verificada as _iav
        usa_z3 = bool(getattr(_iav, 'USA_Z3', False))
    except Exception:
        usa_z3 = False
    print(('[OK]' if usa_z3 else '[FALLA]') + ' verificacion formal Z3 activa')
    if not usa_z3: fallos.append('z3')

    # caso que solo el modelo con overflow/panico detecta formalmente:
    # (x+1)-1 == x NO es equivalente en i32 porque x=INT_MAX panica en la izquierda.
    X = ('x',)
    ok2, contra = _iav.equivalente(('-', ('+', X, ('num', 1)), ('num', 1)), X)
    ok_over = (ok2 is False and contra is not None)
    print(('[OK]' if ok_over else '[FALLA]') + ' overflow-panico detectado por prueba formal: %s' % (contra,))
    if not ok_over: fallos.append('overflow-formal')

    casos = [
        ('fn f() -> i32 {\n    %t1 = + %t2, 0\n    ret %t1\n}\n', '%t1 = alias %t2', 'x+0->x'),
        ('fn f() -> i32 {\n    %t1 = + 0, %t2\n    ret %t1\n}\n', '%t1 = alias %t2', '0+x->x'),
        ('fn f() -> i32 {\n    %t1 = * 1, %t2\n    ret %t1\n}\n', '%t1 = alias %t2', '1*x->x'),
        ('fn f() -> i32 {\n    %t1 = * %t2, 0\n    ret %t1\n}\n', '%t1 = const 0', 'x*0->0'),
        ('fn f() -> i32 {\n    %t1 = - %t2, 0\n    ret %t1\n}\n', '%t1 = alias %t2', 'x-0->x'),
        ('fn f() -> i32 {\n    %t1 = / %t2, 1\n    ret %t1\n}\n', '%t1 = alias %t2', 'x/1->x'),
        ('fn f() -> i32 {\n    %t1 = % %t2, 1\n    ret %t1\n}\n', '%t1 = const 0', 'x%1->0'),
        ('fn f() -> i32 {\n    %t1 = - %t2, %t2\n    ret %t1\n}\n', '%t1 = const 0', 'x-x->0'),
        ('fn f() -> i32 {\n    %t1 = + %t2, %t3\n    ret %t1\n}\n', '%t1 = + %t3, %t2', 'x+y->y+x'),
        ('fn f() -> i32 {\n    %t1 = * %t2, %t3\n    ret %t1\n}\n', '%t1 = * %t3, %t2', 'x*y->y*x'),
    ]
    for fuente, esperado, nom in casos:
        out, n = ia.aplica_ia_ssa(fuente)
        ok = (n >= 1 and esperado in out)
        print(('[OK]' if ok else '[FALLA]') + ' aplica ' + nom + ('' if ok else ' -> ' + out.replace('\n', ' ')[:120]))
        if not ok: fallos.append(nom)

    # speedup: cadena de 8 patrones -> opt-ssa la colapsa a ret %a
    prog = 'module t;\nfn f(a: i32) -> i32 {\n'
    prog += '    mut b = a + 0;\n'
    for _ in range(3):
        prog += '    b = b * 1;\n    b = b - 0;\n'
    prog += '    return b;\n}\nfn main() -> i32 { return f(7); }\n'
    fd, p = tempfile.mkstemp(suffix='.gen'); os.close(fd)
    try:
        open(p, 'w', encoding='utf-8', newline='\n').write(prog)
        cli = os.path.join(SRC, 'tools', 'gen_cli.py')
        r1 = subprocess.run([sys.executable, cli, 'emit', 'ssa', p], capture_output=True, text=True, encoding='utf-8', errors='replace')
        r2 = subprocess.run([sys.executable, cli, 'emit', 'ssa-opt', p], capture_output=True, text=True, encoding='utf-8', errors='replace')
        i1 = r1.stdout.count('    ')
        i2 = r2.stdout.count('    ')
        ok = ('ret %a' in r2.stdout) and i2 < i1
        print(('[OK]' if ok else '[FALLA]') + ' speedup: ssa %d instr -> ssa-opt %d instr (ret %%a: %s)' % (i1, i2, 'ret %a' in r2.stdout))
        if not ok: fallos.append('speedup')
    finally:
        os.unlink(p)
    total = 14
    print('TOTAL=%d OK=%d FALLA=%d' % (total, total - len(fallos), len(fallos)))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
