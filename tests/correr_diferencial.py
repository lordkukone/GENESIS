# -*- coding: utf-8 -*-
"""GENESIS - suite diferencial C vs LLVM vs SSA+LLVM.
Para cada programa .gen valido compila las tres vias y exige el mismo codigo de
salida y la misma salida impresa. Para los programas con '// error:' exige que
los analisis rechacen el programa.
Uso: python correr_diferencial.py
"""
import os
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
from gen_opt_ssa import optimiza_ssa  # noqa: E402
from arnes import argumentos, esperado, panico_correcto, ubicacion_correcta  # noqa: E402

from gen_entorno import gcc_path, clang_path, path_de, path_con, entorno_toolchain, flags_libm  # noqa: E402
GCC = gcc_path()
CLANG = clang_path()
CARPETA = os.path.join(RAIZ, 'programas')


def compila_y_ejecuta(compilador, fuente, nombre, ext, d, env, args=()):
    src = os.path.join(d, nombre + ext)
    exe = os.path.join(d, nombre + '.exe')
    open(src, 'w', encoding='utf-8').write(fuente)
    r = subprocess.run([compilador, src, '-o', exe] + flags_libm(), capture_output=True, text=True, env=env)
    if r.returncode != 0:
        motivo = [l for l in (r.stderr or '').splitlines() if 'error' in l]
        raise RuntimeError('compilacion: ' + (motivo[0] if motivo else (r.stderr or '')[:120]))
    r = subprocess.run([exe] + list(args), input='', capture_output=True, text=True)
    return r.returncode, r.stdout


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


def compara_vias(ir, d, env, prefijo, args=()):
    return (
        compila_y_ejecuta(GCC, c_de_ir(ir), prefijo + '_c', '.c', d, env, args),
        compila_y_ejecuta(CLANG, llvm_de_ir(ir), prefijo + '_ll', '.ll', d, env, args),
        compila_y_ejecuta(CLANG, llvm_de_ir(a_ssa(ir)), prefijo + '_ssa', '.ll', d, env, args),
    )


def compara_vias_opt(ir, efectos, d, env, prefijo, args=(),
                     pruebas_internas=False):
    """Diferencial en 4 vias: C, LLVM, SSA+LLVM y SSA-opt+LLVM."""
    ssa_opt = optimiza_ssa(a_ssa(ir), efectos=efectos,
                           pruebas_internas=pruebas_internas)
    return (
        compila_y_ejecuta(GCC, c_de_ir(ir), prefijo + '_c', '.c', d, env, args),
        compila_y_ejecuta(CLANG, llvm_de_ir(ir), prefijo + '_ll', '.ll', d, env, args),
        compila_y_ejecuta(CLANG, llvm_de_ir(a_ssa(ir)), prefijo + '_ssa', '.ll', d, env, args),
        compila_y_ejecuta(CLANG, llvm_de_ir(ssa_opt), prefijo + '_ssaopt', '.ll', d, env, args),
    )


def regresion_argv_real(env):
    d = tempfile.mkdtemp(prefix='genesis_diff_argv_')
    try:
        ast = parsear(ARGV_REAL)
        analiza(ast)
        r_c, r_ll, r_ssa = compara_vias(a_ir(ast), d, env, 'argv', ['20', '22'])
        ok = r_c == r_ll == r_ssa and r_c == (42, '42\n')
        if ok:
            print('OK     regresion %-24s codigo=%d salida=%r' % ('argv_real', r_c[0], r_c[1]))
            return 0
        print('FALLO  regresion %-24s C=%r LLVM=%r SSA=%r' % ('argv_real', r_c, r_ll, r_ssa))
        return 1
    except Exception as e:
        print('FALLO  regresion %-24s %s' % ('argv_real', str(e)[:140]))
        return 1
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main():
    env = dict(os.environ)
    env['PATH'] = path_con(GCC, CLANG, base=env.get('PATH', ''))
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
            tipo, valor = esperado(texto)
            if tipo == 'error':
                codigo, linea, columna = valor
                try:
                    analiza(parsear(texto))
                    fallos += 1
                    print('FALLO  %-26s debia fallar en tipos y no fallo' % n)
                except ErrorTipos as e:
                    if not ubicacion_correcta(e, valor):
                        fallos += 1
                        print('FALLO  %-26s ubicacion %s:%s, esperaba %s:%s' % (
                            n, e.linea, e.columna, linea, columna))
                        continue
                    iguales += 1
                    print('OK     %-26s error de tipos en C/LLVM/SSA (%s)' % (n, str(e)[:60]))
                continue
            try:
                ast = parsear_archivo(ruta)
                if not tiene_main(ast):
                    iguales += 1
                    print('OK     %-26s biblioteca (sin main): se salta' % n)
                    continue
                analiza(ast)
                ir = a_ir(ast)
                r_c, r_ll, r_ssa = compara_vias(ir, d, env, n[:-4], argumentos(texto))
            except Exception as e:
                fallos += 1
                print('FALLO  %-26s %s' % (n, str(e)[:140]))
                continue
            if tipo == 'panico':
                msg = valor
                if r_c == r_ll == r_ssa and panico_correcto(r_c[0], r_c[1], msg):
                    iguales += 1
                    print('OK     %-26s panico=%r codigo=%d' % (n, msg, r_c[0]))
                else:
                    fallos += 1
                    print('FALLO  %-26s panico esperado, C=%r LLVM=%r SSA=%r' % (n, r_c, r_ll, r_ssa))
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
