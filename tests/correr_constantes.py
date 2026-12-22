# -*- coding: utf-8 -*-
"""GENESIS - pruebas de constantes, limites de arrays y division segura.

Cubre:
- semantica: indices constantes calculados, division/resto por cero y
  desbordamiento i32 en expresiones constantes;
- verificador: IR094/IR095 con indices constantes derivados, e IR101/IR102/
  IR103 para division/resto por cero, overflow de division y overflow aritmetico;
- ejecucion C, LLVM y SSA+LLVM: mismo resultado en casos validos y panico
  comun en division/resto por cero, INT_MIN / -1 y overflow de +, -, * y
  negacion.
Uso: python correr_constantes.py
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
from gen_parser import parsear  # noqa: E402
from gen_tipos import ErrorTipos, analiza  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_verificador import verificar_ir, exige_ir_valida  # noqa: E402
from gen_c import c_de_ir  # noqa: E402
from gen_llvm import llvm_de_ir  # noqa: E402
from gen_ssa import a_ssa  # noqa: E402

GCC = r'C:\msys64\mingw64\bin\gcc.exe'
CLANG = r'C:\Program Files\LLVM\bin\clang.exe'
ENTORNO = dict(os.environ)
ENTORNO['PATH'] = (r'C:\msys64\mingw64\bin;C:\Program Files\LLVM\bin;'
                   + ENTORNO.get('PATH', ''))

SEMANTICA_MAL = [
    ('array_indice_suma', '''module t;
fn main() -> i32 {
    let a = [10, 20, 30];
    return a[1 + 3];
}
''', 'indice 4 fuera de limites para array[3]'),
    ('array_indice_negativo_calculado', '''module t;
fn main() -> i32 {
    let a = [10, 20, 30];
    return a[1 - 5];
}
''', 'indice -4 fuera de limites para array[3]'),
    ('array_indice_mult', '''module t;
fn main() -> i32 {
    let a = [10, 20, 30];
    return a[2 * 2];
}
''', 'indice 4 fuera de limites para array[3]'),
    ('division_cero_literal', '''module t;
fn main() -> i32 {
    let x = 10 / 0;
    return x;
}
''', 'division por cero'),
    ('modulo_cero_literal', '''module t;
fn main() -> i32 {
    let x = 10 % 0;
    return x;
}
''', 'modulo por cero'),
    ('division_cero_expresion', '''module t;
fn main() -> i32 {
    let x = 10 / (2 - 2);
    return x;
}
''', 'division por cero'),
    ('division_cero_variable_izq', '''module t;
fn main() -> i32 {
    let x = 10;
    return x / (3 - 3);
}
''', 'division por cero'),
    ('compuesto_division_cero', '''module t;
fn main() -> i32 {
    mut x = 10;
    x /= 0;
    return x;
}
''', 'division por cero'),
    ('compuesto_modulo_cero', '''module t;
fn main() -> i32 {
    mut x = 10;
    x %= 0;
    return x;
}
''', 'modulo por cero'),
    ('division_const_overflow', '''module t;
fn main() -> i32 {
    let x = (-2147483647 - 1) / -1;
    return x;
}
''', 'desbordamiento en division'),
    ('modulo_const_overflow', '''module t;
fn main() -> i32 {
    let x = (-2147483647 - 1) % -1;
    return x;
}
''', 'desbordamiento en modulo'),
    ('suma_const_overflow', '''module t;
fn main() -> i32 {
    let x = 2147483647 + 1;
    return x;
}
''', 'desbordamiento aritmetico'),
    ('resta_const_overflow', '''module t;
fn main() -> i32 {
    let x = -2147483647 - 2;
    return x;
}
''', 'desbordamiento aritmetico'),
    ('mult_const_overflow', '''module t;
fn main() -> i32 {
    let x = 100000 * 100000;
    return x;
}
''', 'desbordamiento aritmetico'),
]

SEMANTICA_BIEN = [
    ('array_indice_expresion_valido', '''module t;
fn main() -> i32 {
    let a = [10, 20, 30];
    return a[1 + 1];
}
'''),
    ('division_negativa_valida', '''module t;
fn main() -> i32 {
    let a = -7 / 2;
    let b = 7 % -2;
    let c = (-2147483647 - 1) / 2;
    return a + b + c + 1000000000;
}
'''),
    ('limites_i32_validos', '''module t;
fn main() -> i32 {
    let a = 2147483647 + 0;
    let b = (-2147483647 - 1) % 2;
    return a - 2147483647 + b;
}
'''),
]

VERIFICADOR_MAL = [
    ('getindex_const_fuera', '''fn main() -> i32 {
    slot array i32[3] %a
    %t1 = const 3
    %t2 = getindex %a, %t1
    %t3 = const 0
    ret %t3
}''', 'IR095'),
    ('getindex_expresion_fuera', '''fn main() -> i32 {
    slot array i32[3] %a
    %t1 = const 1
    %t2 = const 3
    %t3 = + %t1, %t2
    %t4 = getindex %a, %t3
    %t5 = const 0
    ret %t5
}''', 'IR095'),
    ('getindex_negativo_temp', '''fn main() -> i32 {
    slot array i32[3] %a
    %t1 = const 1
    %t2 = -%t1
    %t3 = getindex %a, %t2
    %t4 = const 0
    ret %t4
}''', 'IR095'),
    ('division_cero_literal', '''fn main() -> i32 {
    %t1 = const 5
    %t2 = / %t1, 0
    %t3 = const 0
    ret %t3
}''', 'IR101'),
    ('division_cero_temp', '''fn main() -> i32 {
    %t1 = const 5
    %t2 = const 0
    %t3 = / %t1, %t2
    %t4 = const 0
    ret %t4
}''', 'IR101'),
    ('division_cero_expresion', '''fn main() -> i32 {
    %t1 = const 2
    %t2 = const 2
    %t3 = - %t1, %t2
    %t4 = const 10
    %t5 = / %t4, %t3
    %t6 = const 0
    ret %t6
}''', 'IR101'),
    ('modulo_cero_temp', '''fn main() -> i32 {
    %t1 = const 5
    %t2 = const 0
    %t3 = % %t1, %t2
    %t4 = const 0
    ret %t4
}''', 'IR101'),
    ('division_overflow_const', '''fn main() -> i32 {
    %t1 = const -2147483648
    %t2 = const -1
    %t3 = / %t1, %t2
    %t4 = const 0
    ret %t4
}''', 'IR102'),
    ('modulo_overflow_const', '''fn main() -> i32 {
    %t1 = const -2147483648
    %t2 = const -1
    %t3 = % %t1, %t2
    %t4 = const 0
    ret %t4
}''', 'IR102'),
    ('suma_overflow_const', '''fn main() -> i32 {
    %t1 = const 2147483647
    %t2 = const 1
    %t3 = + %t1, %t2
    %t4 = const 0
    ret %t4
}''', 'IR103'),
    ('mult_overflow_const', '''fn main() -> i32 {
    %t1 = const 100000
    %t2 = const 100000
    %t3 = * %t1, %t2
    %t4 = const 0
    ret %t4
}''', 'IR103'),
    ('unario_overflow_const', '''fn main() -> i32 {
    %t1 = const -2147483648
    %t2 = -%t1
    %t3 = const 0
    ret %t3
}''', 'IR103'),
]

VERIFICADOR_BIEN = [
    ('getindex_const_en_rango', '''fn main() -> i32 {
    slot array i32[3] %a
    %t1 = const 2
    %t2 = getindex %a, %t1
    %t3 = const 0
    ret %t3
}'''),
    ('division_const_valida', '''fn main() -> i32 {
    %t1 = const 20
    %t2 = const 3
    %t3 = / %t1, %t2
    %t4 = const -2147483648
    %t5 = const 2
    %t6 = / %t4, %t5
    %t7 = const 0
    ret %t7
}'''),
    ('modulo_const_valido', '''fn main() -> i32 {
    %t1 = const -7
    %t2 = const 2
    %t3 = % %t1, %t2
    %t4 = const 0
    ret %t4
}'''),
    ('suma_const_valida', '''fn main() -> i32 {
    %t1 = const 2147483647
    %t2 = const 0
    %t3 = + %t1, %t2
    %t4 = const 0
    ret %t4
}'''),
]

RUNTIME_CASOS = [
    ('division_cero_dinamica', '''module t;
fn main() -> i32 {
    let d = 0;
    let x = 10 / d;
    println("{}", x);
    return 0;
}
''', 1, 'PANIC: division por cero'),
    ('modulo_cero_dinamico', '''module t;
fn main() -> i32 {
    let d = 0;
    let x = 10 % d;
    println("{}", x);
    return 0;
}
''', 1, 'PANIC: modulo por cero'),
    ('division_overflow_dinamica', '''module t;
fn main() -> i32 {
    let a = -2147483647 - 1;
    let b = -1;
    let x = a / b;
    println("{}", x);
    return 0;
}
''', 1, 'PANIC: desbordamiento en division'),
    ('modulo_overflow_dinamico', '''module t;
fn main() -> i32 {
    let a = -2147483647 - 1;
    let b = -1;
    let x = a % b;
    println("{}", x);
    return 0;
}
''', 1, 'PANIC: desbordamiento en modulo'),
    ('compuesto_division_cero_dinamica', '''module t;
fn main() -> i32 {
    mut x = 10;
    let d = 0;
    x /= d;
    println("{}", x);
    return 0;
}
''', 1, 'PANIC: division por cero'),
    ('suma_overflow_dinamica', '''module t;
fn main() -> i32 {
    let a = 2147483647;
    let b = 1;
    let x = a + b;
    println("{}", x);
    return 0;
}
''', 1, 'PANIC: desbordamiento en suma'),
    ('resta_overflow_dinamica', '''module t;
fn main() -> i32 {
    let a = -2147483647 - 1;
    let b = 1;
    let x = a - b;
    println("{}", x);
    return 0;
}
''', 1, 'PANIC: desbordamiento en resta'),
    ('multiplicacion_overflow_dinamica', '''module t;
fn main() -> i32 {
    let a = 100000;
    let b = 100000;
    let x = a * b;
    println("{}", x);
    return 0;
}
''', 1, 'PANIC: desbordamiento en multiplicacion'),
    ('negacion_overflow_dinamica', '''module t;
fn main() -> i32 {
    let a = -2147483647 - 1;
    let x = -a;
    println("{}", x);
    return 0;
}
''', 1, 'PANIC: desbordamiento en negacion'),
    ('compuesto_suma_overflow_dinamica', '''module t;
fn main() -> i32 {
    mut x = 2147483647;
    let b = 1;
    x += b;
    println("{}", x);
    return 0;
}
''', 1, 'PANIC: desbordamiento en suma'),
    ('division_y_modulo_validos', '''module t;
fn main() -> i32 {
    let a = -7;
    let b = 2;
    let c = -2;
    let d = 7;
    println("{} {} {} {}", a / b, d / c, a % b, d % c);
    return 0;
}
''', 0, '-3 -3 -1 1'),
    ('aritmetica_valida', '''module t;
fn main() -> i32 {
    let a = 2000000000;
    let b = 147483647;
    let c = -2000000000;
    let d = 46340;
    let e = -46340;
    println("{} {} {} {}", a + b, c - b, d * d, d * e);
    return 0;
}
''', 0, '2147483647 -2147483647 2147395600 -2147395600'),
]


def _compila_y_ejecuta(compilador, fuente, ext, d, prefijo):
    src = os.path.join(d, prefijo + ext)
    exe = os.path.join(d, prefijo + '.exe')
    open(src, 'w', encoding='utf-8').write(fuente)
    r = subprocess.run([compilador, src, '-o', exe], capture_output=True, text=True, env=ENTORNO)
    if r.returncode != 0:
        raise RuntimeError('compilacion: ' + (r.stderr or r.stdout or '')[:400])
    r = subprocess.run([exe], input='', capture_output=True, text=True)
    return r.returncode, r.stdout


def pruebas_semantica():
    for nombre, fuente, esperado in SEMANTICA_MAL:
        try:
            analiza(parsear(fuente))
            yield ('semantica rechaza ' + nombre, False, 'no lanzo ErrorTipos')
        except ErrorTipos as e:
            ok = esperado in str(e) and e.linea is not None and e.columna is not None
            yield ('semantica rechaza ' + nombre, ok, str(e))
    for nombre, fuente in SEMANTICA_BIEN:
        try:
            analiza(parsear(fuente))
            yield ('semantica acepta ' + nombre, True, '')
        except Exception as e:
            yield ('semantica acepta ' + nombre, False, '%s: %s' % (type(e).__name__, e))


def pruebas_verificador():
    for nombre, ir, codigo in VERIFICADOR_MAL:
        ds = verificar_ir(ir)
        ok = any(d.codigo == codigo for d in ds)
        yield ('verificador %s -> %s' % (nombre, codigo), ok,
               '; '.join(str(d) for d in ds) or 'sin diagnosticos')
    for nombre, ir in VERIFICADOR_BIEN:
        ds = verificar_ir(ir)
        yield ('verificador acepta ' + nombre, not ds,
               '; '.join(str(d) for d in ds))


def pruebas_ejecucion():
    d = tempfile.mkdtemp(prefix='genesis_const_')
    try:
        for nombre, fuente, rc_esp, texto_esp in RUNTIME_CASOS:
            try:
                ast = parsear(fuente)
                analiza(ast)
                ir = a_ir(ast)
                exige_ir_valida(ir)
                res_c = _compila_y_ejecuta(GCC, c_de_ir(ir), '.c', d, nombre + '_c')
                res_ll = _compila_y_ejecuta(CLANG, llvm_de_ir(ir), '.ll', d, nombre + '_ll')
                res_ssa = _compila_y_ejecuta(CLANG, llvm_de_ir(a_ssa(ir)), '.ll', d, nombre + '_ssa')
            except Exception as e:
                yield ('ejecucion ' + nombre, False, '%s: %s' % (type(e).__name__, e))
                continue
            iguales = res_c == res_ll == res_ssa
            if rc_esp == 0:
                ok = iguales and res_c[0] == 0 and res_c[1].strip() == texto_esp
            else:
                ok = (iguales and res_c[0] != 0 and res_c[0] == rc_esp
                      and texto_esp in res_c[1])
            yield ('ejecucion ' + nombre, ok,
                   'C=%r LLVM=%r SSA=%r' % (res_c, res_ll, res_ssa))
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main():
    fallos = 0
    total = 0
    for grupo in (pruebas_semantica, pruebas_verificador, pruebas_ejecucion):
        for nombre, ok, detalle in grupo():
            total += 1
            if ok:
                print('OK     %s' % nombre)
            else:
                fallos += 1
                print('FALLO  %s: %s' % (nombre, detalle))
    print()
    print('Constantes y seguridad aritmetica: %d pruebas · %d fallos' % (total, fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
