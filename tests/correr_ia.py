# -*- coding: utf-8 -*-
"""Suite de la IA verificada de GENESIS (gen_ia_loop + ia_verificada).
- 25 reglas aceptadas / 10 rechazadas / 21 aplicables al SSA
- aplicador: constantes a la derecha e izquierda, x-x->0, x%1->0, conmutativas + y *,
  x*2/3/4 -> sumas, x*-1 y x/-1 -> 0-x (en los dos ordenes)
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
    ok = (acc == 25 and rec == 10 and ap == 23)
    print(('[OK]' if ok else '[FALLA]') + ' reglas: aceptadas=%d rechazadas=%d aplicables=%d' % (acc, rec, ap))
    if not ok: fallos.append('reglas')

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
        # ampliacion IA 10 (26/12)
        ('fn f() -> i32 {\n    %t1 = * %t2, 2\n    ret %t1\n}\n', '%t1 = + %t2, %t2', 'x*2->x+x'),
        ('fn f() -> i32 {\n    %t1 = * 2, %t2\n    ret %t1\n}\n', '%t1 = + %t2, %t2', '2*x->x+x'),
        ('fn f() -> i32 {\n    %t1 = * %t2, 3\n    ret %t1\n}\n', '%t1 = + %t3, %t2', 'x*3->(x+x)+x'),
        ('fn f() -> i32 {\n    %t1 = * %t2, 4\n    ret %t1\n}\n', '%t1 = + %t3, %t3', 'x*4->(x+x)+(x+x)'),
        ('fn f() -> i32 {\n    %t1 = * %t2, -1\n    ret %t1\n}\n', '%t1 = - 0, %t2', 'x*-1->0-x'),
        ('fn f() -> i32 {\n    %t1 = / %t2, -1\n    ret %t1\n}\n', '%t1 = - 0, %t2', 'x/-1->0-x'),
        ('fn f() -> i32 {\n    %t1 = + %t2, %t2\n    ret %t1\n}\n', '%t1 = * %t2, 2', 'x+x->x*2'),
        ('fn f() -> i32 {\n    %t1 = - 0, %t2\n    ret %t1\n}\n', '%t1 = * %t2, -1', '0-x->x*-1'),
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
    total = 1 + len(casos) + 1
    print('TOTAL=%d OK=%d FALLA=%d' % (total, total - len(fallos), len(fallos)))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
