# -*- coding: utf-8 -*-
"""GENESIS - suite diferencial C vs LLVM vs SSA+LLVM.
Para cada programa .gen valido compila las tres vias y exige el mismo codigo de
salida y la misma salida impresa. Para los programas con '// error:' exige que
los analisis rechacen el programa.
Uso: python correr_diferencial.py
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(RAIZ, '..', 'src')
sys.path.insert(0, os.path.join(SRC, 'parser'))
sys.path.insert(0, os.path.join(SRC, 'semantica'))
sys.path.insert(0, os.path.join(SRC, 'ir'))
sys.path.insert(0, os.path.join(SRC, 'compiler'))
from gen_parser import parsear, parsear_archivo, tiene_main  # noqa: E402
from gen_tipos import ErrorTipos, analiza  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_ssa import a_ssa  # noqa: E402
from gen_c import c_de_ir  # noqa: E402
from gen_llvm import llvm_de_ir  # noqa: E402

GCC = r'C:\msys64\mingw64\bin\gcc.exe'
CLANG = r'C:\Program Files\LLVM\bin\clang.exe'
CARPETA = os.path.join(RAIZ, 'programas')


def compila_y_ejecuta(compilador, fuente, nombre, ext, d, env, args=()):
    src = os.path.join(d, nombre + ext)
    exe = os.path.join(d, nombre + '.exe')
    open(src, 'w', encoding='utf-8').write(fuente)
    r = subprocess.run([compilador, src, '-o', exe], capture_output=True, text=True, env=env)
    if r.returncode != 0:
        motivo = [l for l in (r.stderr or '').splitlines() if 'error' in l]
        raise RuntimeError('compilacion: ' + (motivo[0] if motivo else (r.stderr or '')[:120]))
    r = subprocess.run([exe] + list(args), input='', capture_output=True, text=True)
    return r.returncode, r.stdout


def argumentos(texto):
    m = re.search(r'//\s*argv:\s*(.*)', texto)
    return m.group(1).split() if m else []


ARGV_REAL = '''module t;
fn leer(i: i32) -> i32 = argv(i)
fn main() -> i32 {
    let a = argv(1);
    let b = leer(2);
    let s = a + b;
    println("{}", s);
    return s;
}
'''


def regresion_argv_real(env):
    d = tempfile.mkdtemp(prefix='genesis_diff_argv_')
    try:
        try:
            ast = parsear(ARGV_REAL)
            analiza(ast)
            ir = a_ir(ast)
            args = ['20', '22']
            r_c = compila_y_ejecuta(GCC, c_de_ir(ir), 'argv_c', '.c', d, env, args)
            r_ll = compila_y_ejecuta(CLANG, llvm_de_ir(ir), 'argv_ll', '.ll', d, env, args)
            r_ssa = compila_y_ejecuta(CLANG, llvm_de_ir(a_ssa(ir)), 'argv_ssa', '.ll', d, env, args)
        except Exception as e:
            print('FALLO  regresion %-24s %s' % ('argv_real', str(e)[:140]))
            return 1
        ok = r_c == r_ll == r_ssa and r_c == (42, '42\n')
        if ok:
            print('OK     regresion %-24s codigo=%d salida=%r' % ('argv_real', r_c[0], r_c[1]))
            return 0
        print('FALLO  regresion %-24s C=%r LLVM=%r SSA=%r' % ('argv_real', r_c, r_ll, r_ssa))
        return 1
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main():
    env = dict(os.environ)
    env['PATH'] = (r'C:\msys64\mingw64\bin;C:\Program Files\LLVM\bin;' + env.get('PATH', ''))
    fallos = 0
    total = 0
    iguales = 0
    d = tempfile.mkdtemp(prefix='genesis_diff_')
    try:
        for n in sorted(os.listdir(CARPETA)):
            if not n.endswith('.gen'):
                continue
            total += 1
            ruta = os.path.join(CARPETA, n)
            texto = open(ruta, encoding='utf-8').read()
            es_error = bool(re.search(r'//\s*error:', texto))
            if es_error:
                try:
                    analiza(parsear(texto))
                    fallos += 1
                    print('FALLO  %-26s debia fallar en tipos y no fallo' % n)
                except ErrorTipos:
                    iguales += 1
                    print('OK     %-26s error de tipos en C/LLVM/SSA' % n)
                continue
            try:
                ast = parsear_archivo(ruta)
                if not tiene_main(ast):
                    iguales += 1
                    print('OK     %-26s biblioteca (sin main): se salta' % n)
                    continue
                analiza(ast)
                ir = a_ir(ast)
                args = argumentos(texto)
                r_c = compila_y_ejecuta(GCC, c_de_ir(ir), 'c_' + n[:-4], '.c', d, env, args)
                r_ll = compila_y_ejecuta(CLANG, llvm_de_ir(ir), 'll_' + n[:-4], '.ll', d, env, args)
                r_ssa = compila_y_ejecuta(CLANG, llvm_de_ir(a_ssa(ir)), 'ssa_' + n[:-4], '.ll', d, env, args)
            except Exception as e:
                fallos += 1
                print('FALLO  %-26s %s' % (n, str(e)[:140]))
                continue
            if r_c == r_ll == r_ssa:
                iguales += 1
                print('OK     %-26s codigo=%d salida=%r' % (n, r_c[0], r_c[1][:40]))
            else:
                fallos += 1
                print('FALLO  %-26s C=%r LLVM=%r SSA=%r' % (n, r_c, r_ll, r_ssa))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    fallos_reg = regresion_argv_real(env)
    fallos += fallos_reg
    print()
    print('Diferencial: %d/%d programas iguales en C, LLVM y SSA+LLVM · %d fallos' % (
        iguales, total, fallos))
    print('Regresion argv real: %d/%d OK' % (1 - fallos_reg, 1))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
