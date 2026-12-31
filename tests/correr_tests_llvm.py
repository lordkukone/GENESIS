# -*- coding: utf-8 -*-
"""GENESIS - bateria de tests por la via LLVM (clang).
Mismos programas que correr_tests.py, pero compilados con gen_llvm + clang.
Uso: python correr_tests_llvm.py

Modo estricto: un fallo de generacion, de clang o de resultado cuenta como FALLO.
Solo NotImplementedError se cuenta como NO-SOPORTADO, y tambien hace fallar la bateria.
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
from gen_llvm import llvm_de_ir  # noqa: E402
from arnes import argumentos, esperado, panico_correcto, ubicacion_correcta  # noqa: E402
from gen_entorno import clang_path, path_con, flags_libm  # noqa: E402

CLANG = clang_path()
CARPETA = os.path.join(RAIZ, 'programas')

REGRESIONES = [
    {'nombre': 'etiquetas_personalizadas',
     'ir': '''fn main() -> i32 {
    %t1 = boolconst 1
    brfalse %t1, .sino
    ; comentario entre brfalse y etiqueta
.caida:
    %t2 = const 3
    jump .hecho
.sino:
    %t3 = const 4
    jump .hecho
.hecho:
    %t4 = phi i32 .caida: %t2, .sino: %t3
    ret %t4
}''',
     'rc': 3},
    {'nombre': 'funcion_sin_terminador',
     'ir': '''fn nada() -> void {
    %t1 = const 7
}
fn main() -> i32 {
    call nada()
    %t2 = const 0
    ret %t2
}''',
     'rc': 0},
    {'nombre': 'param_load_sin_slot',
     'ir': '''fn id(x: i32) -> i32 {
    %t1 = load %x
    ret %t1
}
fn main() -> i32 {
    %t2 = const 7
    %t3 = call id(%t2)
    ret %t3
}''',
     'rc': 7},
    {'nombre': 'float_exponente',
     'ir': '''fn main() -> i32 {
    %t1 = fconst 1e20
    %t2 = const 0
    ret %t2
}''',
     'rc': 0, 'contiene': ['0x4415AF1D80000000']},
    {'nombre': 'fcmp_ne_une',
     'ir': '''fn main() -> i32 {
    %t1 = fconst 1.0
    %t2 = fconst 2.0
    %t3 = fcmp_ne %t1, %t2
    %t4 = const 0
    ret %t4
}''',
     'rc': 0, 'contiene': ['fcmp une float']},
    {'nombre': 'ret_sin_operando',
     'ir': '''fn vacia() -> void {
    ret
}
fn main() -> i32 {
    call vacia()
    %t1 = const 0
    ret %t1
}''',
     'rc': 0},
    {'nombre': 'phi_str_null',
     'ir': '''fn main() -> i32 {
    %t1 = boolconst 1
    brfalse %t1, .b
.a:
    %t2 = const "x"
    jump .fin
.b:
    jump .fin
.fin:
    %t3 = phi str .a: %t2, .b: null
    %t4 = const 0
    ret %t4
}''',
     'rc': 0, 'contiene': ['phi ptr', 'null']},
    {'nombre': 'phi_tras_assert',
     'ir': '''fn main() -> i32 {
    %t0 = const 0
    %t1 = boolconst 1
    assert %t1
.L1:
    %t2 = phi i32 entry: %t0, .B1: %t4
    %t3 = const 1
    %t5 = const 5
    %t6 = < %t2, %t5
    brfalse %t6, .L2
.B1:
    %t4 = + %t2, %t3
    jump .L1
.L2:
    ret %t2
}''',
     'rc': 5},
    {'nombre': 'assert_falla',
     'ir': '''fn main() -> i32 {
    %t1 = boolconst 0
    assert %t1
    %t2 = const 0
    ret %t2
}''',
     'rc': 1, 'salida': 'ASSERT FALLIDO',
     'no_contiene': ['@abort']},
    {'nombre': 'loadargstr_sin_uso',
     'ir': '''fn main() -> i32 {
    %t1 = const 0
    ret %t1
}''',
     'rc': 0,
     'no_contiene': ['@__gen_readargstr', '@__gen_empty_str']},
    {'nombre': 'loadargstr_con_uso',
     'ir': '''fn main() -> i32 {
    %t1 = const 0
    argv %t1
    %t2 = loadargstr
    %t3 = const 0
    ret %t3
}''',
     'rc': 0, 'contiene': ['@__gen_readargstr']},
]


def ejecuta_llvm(ll, prefijo, args=()):
    d = tempfile.mkdtemp(prefix=prefijo)
    try:
        src = os.path.join(d, 'p.ll')
        exe = os.path.join(d, 'p.exe')
        open(src, 'w', encoding='utf-8').write(ll)
        env = dict(os.environ)
        env['PATH'] = path_con(CLANG, base=env.get('PATH', ''))
        r = subprocess.run([CLANG, src, '-o', exe] + flags_libm(), capture_output=True, text=True, env=env)
        if r.returncode != 0:
            motivo = [l for l in (r.stderr or '').splitlines() if 'error' in l]
            return None, 'clang: ' + (motivo[0] if motivo else (r.stderr or 'fallo')[:100]), ''
        r = subprocess.run([exe] + list(args), capture_output=True, text=True)
        return r.returncode, None, (r.stdout or '') + (r.stderr or '')
    finally:
        shutil.rmtree(d, ignore_errors=True)


def corre_uno(ruta):
    texto = open(ruta, encoding='utf-8').read()
    tipo, valor = esperado(texto)
    if tipo == 'error':
        codigo, linea, columna = valor
        try:
            analiza(parsear(texto))
            return 'FALLO', 'debia fallar y no fallo (%s)' % codigo
        except ErrorTipos as e:
            if not ubicacion_correcta(e, valor):
                return 'FALLO', 'error en %s:%s, esperaba %s:%s (%s)' % (
                    e.linea, e.columna, linea, columna, str(e)[:80])
            return 'OK', 'fallo correcto: ' + str(e)[:60]
        except Exception as e:
            return 'FALLO', 'excepcion inesperada: ' + str(e)[:60]
    try:
        ast = parsear_archivo(ruta)
        if not tiene_main(ast):
            return 'OK', 'biblioteca (sin main): se salta'
        analiza(ast)
        ll = llvm_de_ir(a_ir(ast))
    except NotImplementedError as e:
        return 'NO-SOPORTADO', str(e)[:80]
    except Exception as e:
        return 'FALLO', 'generacion: ' + type(e).__name__ + ': ' + str(e)[:80]
    rc, error, salida = ejecuta_llvm(ll, 'genesis_llvm_', argumentos(texto))
    if error:
        return 'FALLO', error
    if tipo == 'panico':
        if not panico_correcto(rc, salida, valor):
            return 'FALLO', 'no hubo panico esperado (rc=%s, salida=%r)' % (rc, salida[:120])
        return 'OK', 'panico correcto: ' + valor
    if rc != valor:
        return 'FALLO', 'devolvio %s, esperaba %d' % (rc, valor)
    return 'OK', 'devuelve %d' % rc


def corre_regresion(caso):
    try:
        ll = llvm_de_ir(caso['ir'])
        for texto in caso.get('contiene', []):
            if texto not in ll:
                return 'FALLO', 'falta en LLVM: ' + texto
        for texto in caso.get('no_contiene', []):
            if texto in ll:
                return 'FALLO', 'no deberia estar en LLVM: ' + texto
        rc, error, salida = ejecuta_llvm(ll, 'genesis_llvm_reg_')
        if error:
            return 'FALLO', error
        if rc != caso['rc']:
            return 'FALLO', 'devolvio %s, esperaba %d' % (rc, caso['rc'])
        if caso.get('salida') is not None and caso['salida'] not in salida:
            return 'FALLO', 'salida sin %r: %r' % (caso['salida'], salida[:120])
        if caso.get('salida') is not None:
            return 'OK', 'salida=%r rc=%d' % (caso['salida'], rc)
        return 'OK', 'devuelve %d' % rc
    except Exception as e:
        return 'FALLO', 'generacion: ' + type(e).__name__ + ': ' + str(e)[:100]


def main():
    cuenta = {'OK': 0, 'FALLO': 0, 'NO-SOPORTADO': 0}
    for n in sorted(os.listdir(CARPETA)):
        if not n.endswith('.gen'):
            continue
        estado, detalle = corre_uno(os.path.join(CARPETA, n))
        cuenta[estado] += 1
        print('%-13s %-26s %s' % (estado, n, detalle))
    fallos_reg = 0
    print()
    for caso in REGRESIONES:
        estado, detalle = corre_regresion(caso)
        if estado != 'OK':
            fallos_reg += 1
        print('%-13s regresion %-24s %s' % (estado, caso['nombre'], detalle))
    print()
    print('LLVM: %d OK · %d FALLO · %d no soportados' % (cuenta['OK'], cuenta['FALLO'], cuenta['NO-SOPORTADO']))
    print('Regresiones LLVM: %d/%d OK' % (len(REGRESIONES) - fallos_reg, len(REGRESIONES)))
    return 1 if (cuenta['FALLO'] or cuenta['NO-SOPORTADO'] or fallos_reg) else 0


if __name__ == '__main__':
    sys.exit(main())
