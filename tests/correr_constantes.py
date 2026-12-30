# -*- coding: utf-8 -*-
"""GENESIS - pruebas de constantes, limites de arrays y division segura.

Cubre:
- semantica: indices constantes calculados, division/resto por cero y
  desbordamiento i32 en expresiones constantes;
- verificador: IR094/IR095 con indices constantes derivados, IR101/IR102/
  IR103 para division/resto por cero, overflow de division y overflow aritmetico,
  e IR104 para desplazamientos constantes fuera de 0..31;
- ejecucion C, LLVM y SSA+LLVM: mismo resultado en casos validos y panico
  comun en division/resto por cero, INT_MIN / -1, overflow de +, -, * y
  negacion, cast de flotante a i32 con NaN, infinito o fuera de rango, y
  desplazamientos: bordes validos 0 y 31 y contador dinamico fuera de 0..31.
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

from gen_entorno import gcc_path, clang_path, path_de, path_con, entorno_toolchain, flags_libm  # noqa: E402
GCC = gcc_path()
CLANG = clang_path()
from gen_entorno import entorno_toolchain  # noqa: E402
ENTORNO = entorno_toolchain()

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
    ('cast_const_fuera_rango_f32', '''module t;
fn main() -> i32 {
    let x = 3000000000.0 as i32;
    return x;
}
''', 'cast constante fuera de rango i32'),
    ('cast_const_fuera_rango_f64', '''module t;
fn main() -> i32 {
    let x = 3000000000.0f64 as i32;
    return x;
}
''', 'cast constante fuera de rango i32'),
    ('cast_const_fuera_rango_negativo', '''module t;
fn main() -> i32 {
    let x = (-3000000000.0) as i32;
    return x;
}
''', 'cast constante fuera de rango i32'),
    ('cast_const_f32_borde_redondeado', '''module t;
fn main() -> i32 {
    let x = 2147483647.0 as i32;
    return x;
}
''', 'cast constante fuera de rango i32'),
    ('cast_const_nan', '''module t;
fn main() -> i32 {
    let x = (0.0 / 0.0) as i32;
    return x;
}
''', 'cast constante NaN a i32'),
    ('cast_const_infinito', '''module t;
fn main() -> i32 {
    let x = (1.0 / 0.0) as i32;
    return x;
}
''', 'cast constante infinito a i32'),
    ('cast_const_infinito_negativo', '''module t;
fn main() -> i32 {
    let x = (-1.0 / 0.0) as i32;
    return x;
}
''', 'cast constante infinito a i32'),
    ('shift_izq_const_fuera', '''module t;
fn main() -> i32 {
    let x = 1 << 32;
    return x;
}
''', 'desplazamiento fuera de rango 0..31'),
    ('shift_der_const_fuera', '''module t;
fn main() -> i32 {
    let x = 1 >> 32;
    return x;
}
''', 'desplazamiento fuera de rango 0..31'),
    ('shift_izq_const_negativo', '''module t;
fn main() -> i32 {
    let x = 1 << -1;
    return x;
}
''', 'desplazamiento fuera de rango 0..31'),
    ('shift_der_const_negativo', '''module t;
fn main() -> i32 {
    let x = 1 >> -1;
    return x;
}
''', 'desplazamiento fuera de rango 0..31'),
    ('shift_const_expresion', '''module t;
fn main() -> i32 {
    let x = 1 << (1 << 5);
    return x;
}
''', 'desplazamiento fuera de rango 0..31'),
    ('shift_const_izq_dinamica', '''module t;
fn main() -> i32 {
    let x = 1;
    let y = x << 32;
    return y;
}
''', 'desplazamiento fuera de rango 0..31'),
    ('const_global_tipo_malo', '''module t;
const A: i32 = "x";
fn main() -> i32 = 0
''', 'const A: el valor debe ser una constante de tipo i32'),
    ('const_global_no_constante', '''module t;
const A: i32 = B;
fn main() -> i32 = 0
''', 'const A: B no es constante'),
    ('const_global_circular', '''module t;
const A: i32 = B + 1;
const B: i32 = A + 1;
fn main() -> i32 = 0
''', 'const A: referencia circular'),
    ('const_global_duplicado', '''module t;
const A: i32 = 1;
const A: i32 = 2;
fn main() -> i32 = 0
''', 'const duplicado: A'),
    ('const_global_asignacion', '''module t;
const A: i32 = 1;
fn main() -> i32 {
    A = 2;
    return A;
}
''', 'no se puede modificar la constante global: A'),
    ('const_global_array_longitud', '''module t;
const A: [i32; 3] = [1, 2];
fn main() -> i32 = 0
''', 'const A: array de longitud 3, das 2'),
    ('const_global_array_abierto', '''module t;
const A: [i32] = [1, 2];
fn main() -> i32 = 0
''', 'const A: los arrays necesitan longitud fija ([T; N])'),
    ('const_global_nombre_fn', '''module t;
const F: i32 = 1;
fn F() -> i32 { return 2; }
fn main() -> i32 = 0
''', 'const F: nombre ya declarado'),
    ('const_global_nombre_builtin', '''module t;
const println: i32 = 1;
fn main() -> i32 = 0
''', 'const println: nombre ya declarado'),
    ('const_global_tipo_struct', '''module t;
struct S { x: i32 }
const S0: S = S { x: 1 };
fn main() -> i32 = 0
''', 'const S0: tipo no soportado en constantes globales: S'),
    ('const_global_overflow', '''module t;
const A: i32 = 2147483647 + 1;
fn main() -> i32 = 0
''', 'const A: desbordamiento aritmetico'),
    ('const_global_division_cero', '''module t;
const A: i32 = 1 / 0;
fn main() -> i32 = 0
''', 'const A: division por cero'),
    ('const_global_asignacion_indice', '''module t;
const A: [i32; 2] = [1, 2];
fn main() -> i32 {
    A[0] = 3;
    return 0;
}
''', 'no se puede modificar la constante global: A'),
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
    ('cast_const_validos', '''module t;
fn main() -> i32 {
    let a = 3.9 as i32;
    let b = (-3.9) as i32;
    let c = 2147483520.0 as i32;
    let d = 2147483647.0f64 as i32;
    let e = (-2147483648.0) as i32;
    let f = (1.5 + 2.5) as i32;
    return a + b + c + d + e + f - (a + b + c + d + e + f);
}
'''),
    ('shift_const_limites_validos', '''module t;
fn main() -> i32 {
    let a = 1 << 0;
    let b = 1 >> 31;
    let c = 1 << 31;
    let d = 1 >> 0;
    return 0;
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
    ('shift_izq_const_fuera', '''fn main() -> i32 {
    %t1 = const 1
    %t2 = const 32
    %t3 = << %t1, %t2
    %t4 = const 0
    ret %t4
}''', 'IR104'),
    ('shift_der_const_fuera', '''fn main() -> i32 {
    %t1 = const 1
    %t2 = const 32
    %t3 = >> %t1, %t2
    %t4 = const 0
    ret %t4
}''', 'IR104'),
    ('shift_const_negativo', '''fn main() -> i32 {
    %t1 = const 1
    %t2 = const -1
    %t3 = << %t1, %t2
    %t4 = const 0
    ret %t4
}''', 'IR104'),
    ('shift_der_const_negativo', '''fn main() -> i32 {
    %t1 = const 1
    %t2 = const -1
    %t3 = >> %t1, %t2
    %t4 = const 0
    ret %t4
}''', 'IR104'),
    ('shift_const_derivada_arith', '''fn main() -> i32 {
    %t1 = const 8
    %t2 = const 4
    %t3 = * %t1, %t2
    %t4 = const 1
    %t5 = << %t4, %t3
    %t6 = const 0
    ret %t6
}''', 'IR104'),
    ('shift_const_derivada_shift', '''fn main() -> i32 {
    %t1 = const 2
    %t2 = const 5
    %t3 = << %t1, %t2
    %t4 = const 1
    %t5 = >> %t4, %t3
    %t6 = const 0
    ret %t6
}''', 'IR104'),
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
    ('shift_limites_validos', '''fn main() -> i32 {
    %t1 = const 1
    %t2 = << %t1, 0
    %t3 = >> %t1, 0
    %t4 = << %t1, 31
    %t5 = >> %t1, 31
    %t6 = const 0
    ret %t6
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
    ('cast_nan_dinamico', '''module t;
fn main() -> i32 {
    let z = 0.0;
    let n = z / z;
    let x = n as i32;
    println("{}", x);
    return 0;
}
''', 1, 'PANIC: cast a i32 con NaN'),
    ('cast_infinito_f32_dinamico', '''module t;
fn main() -> i32 {
    let uno = 1.0;
    let z = 0.0;
    let inf = uno / z;
    let x = inf as i32;
    println("{}", x);
    return 0;
}
''', 1, 'PANIC: cast a i32 con infinito'),
    ('cast_infinito_negativo_f32_dinamico', '''module t;
fn main() -> i32 {
    let uno = 1.0;
    let z = 0.0;
    let inf = -uno / z;
    let x = inf as i32;
    println("{}", x);
    return 0;
}
''', 1, 'PANIC: cast a i32 con infinito'),
    ('cast_infinito_f64_dinamico', '''module t;
fn main() -> i32 {
    let uno = 1.0f64;
    let z = 0.0f64;
    let inf = uno / z;
    let x = inf as i32;
    println("{}", x);
    return 0;
}
''', 1, 'PANIC: cast a i32 con infinito'),
    ('cast_fuera_rango_f32_dinamico', '''module t;
fn main() -> i32 {
    let big = 3000000000.0;
    let x = big as i32;
    println("{}", x);
    return 0;
}
''', 1, 'PANIC: cast a i32 fuera de rango'),
    ('cast_fuera_rango_negativo_f32_dinamico', '''module t;
fn main() -> i32 {
    let big = -3000000000.0;
    let x = big as i32;
    println("{}", x);
    return 0;
}
''', 1, 'PANIC: cast a i32 fuera de rango'),
    ('cast_fuera_rango_f64_dinamico', '''module t;
fn main() -> i32 {
    let big = 3000000000.0f64;
    let x = big as i32;
    println("{}", x);
    return 0;
}
''', 1, 'PANIC: cast a i32 fuera de rango'),
    ('cast_constantes_validas', '''module t;
fn main() -> i32 {
    println("{} {} {}", 3.9 as i32, (-3.9) as i32, 2147483520.0 as i32);
    return 0;
}
''', 0, '3 -3 2147483520'),
    ('cast_validos_dinamicos', '''module t;
fn main() -> i32 {
    let a = 3.9;
    let b = -3.9;
    let c = 2147483520.0;
    let d = 2147483647.0f64;
    let e = -2147483648.0;
    let f = 12.99f64;
    println("{} {} {} {} {} {}", a as i32, b as i32, c as i32, d as i32, e as i32, f as i32);
    return 0;
}
''', 0, '3 -3 2147483520 2147483647 -2147483648 12'),
    ('shift_izq_fuera_rango_dinamico', '''module t;
fn main() -> i32 {
    let a = 1;
    let b = 32;
    let x = a << b;
    println("{}", x);
    return 0;
}
''', 1, 'PANIC: desplazamiento fuera de rango'),
    ('shift_der_fuera_rango_dinamico', '''module t;
fn main() -> i32 {
    let a = 1;
    let b = 32;
    let x = a >> b;
    println("{}", x);
    return 0;
}
''', 1, 'PANIC: desplazamiento fuera de rango'),
    ('shift_izq_negativo_dinamico', '''module t;
fn main() -> i32 {
    let a = 1;
    let b = -1;
    let x = a << b;
    println("{}", x);
    return 0;
}
''', 1, 'PANIC: desplazamiento fuera de rango'),
    ('shift_der_negativo_dinamico', '''module t;
fn main() -> i32 {
    let a = 1;
    let b = -1;
    let x = a >> b;
    println("{}", x);
    return 0;
}
''', 1, 'PANIC: desplazamiento fuera de rango'),
    ('shift_limites_validos_dinamicos', '''module t;
fn main() -> i32 {
    let a = 7;
    let c = 0;
    let z = 0;
    let b = 31;
    let k = 2;
    println("{} {} {} {} {}", a << z, a >> z, a >> b, c << b, a << k);
    return 0;
}
''', 0, '7 7 0 0 28'),
    ('shift_bordes_0_31', '''module t;
fn main() -> i32 {
    let uno = 1;
    let neg = -1;
    let minv = -2147483647 - 1;
    let c0 = 0;
    let c31 = 31;
    println("{} {} {} {}", uno << c0, uno >> c0, uno << c31, uno >> c31);
    println("{} {} {} {}", neg << c0, neg >> c0, neg << c31, neg >> c31);
    println("{} {} {} {}", minv << c0, minv >> c0, minv << c31, minv >> c31);
    println("{} {} {} {}", 1 << 0, 1 >> 0, 1 << 31, 1 >> 31);
    return 0;
}
''', 0, '1 1 -2147483648 0\n-1 -1 -2147483648 -1\n-2147483648 -2147483648 0 -1\n1 1 -2147483648 0'),
    ('shift_constantes_validas', '''module t;
fn main() -> i32 {
    println("{} {} {} {}", 8 << 2, 64 >> 3, 1 >> 31, 5 << 0);
    return 0;
}
''', 0, '32 8 0 5'),
    ('shift_izq_desbordamiento_definido', '''module t;
fn main() -> i32 {
    let dos = 2;
    let treinta = 30;
    let tres = 3;
    let c31 = 31;
    let neg = -1;
    let minv = -2147483647 - 1;
    println("{} {} {} {} {}", dos << treinta, tres << treinta, neg << c31, minv << c31, 1 << 31);
    return 0;
}
''', 0, '-2147483648 -1073741824 -2147483648 0 -2147483648'),
    ('shift_der_negativos_aritmetico', '''module t;
fn main() -> i32 {
    let neg = -1;
    let menos_tres = -3;
    let minv = -2147483647 - 1;
    let uno = 1;
    let c31 = 31;
    println("{} {} {} {} {}", neg >> uno, menos_tres >> uno, minv >> uno, minv >> c31, neg >> c31);
    return 0;
}
''', 0, '-1 -2 -1073741824 -1 -1'),
    ('const_globales', '''module t;
const BASE: i32 = 2;
const DOBLE: i32 = BASE * 4;
const NEG: i32 = -3;
const OK: bool = BASE < DOBLE;
const MSG: str = "const" + "-ok";
const F: f64 = 1.5;
const ARR: [i32; 3] = [1, BASE, DOBLE];
fn main() -> i32 {
    println("{} {} {} {}", MSG, OK, F, ARR[BASE]);
    return DOBLE + NEG + ARR[0];
}
''', 6, 'const-ok 1 1.500000 8'),
    ('const_globales_avanzado', '''module t;
const A: i32 = B + 1;
const B: i32 = 4;
const NEG: i32 = -B;
const ARR: [i32; 3] = [A, B, 7];
const MAT: [[i32; 2]; 2] = [[1, 2], [3, B]];
const OK: bool = A == 5 && "ab" != "cd" && !(B < 0);
const S: str = "x" + "y";
fn usa(v: i32) -> i32 { return v + A; }
fn sombra() -> i32 { let B = 10; return B; }
fn main() -> i32 {
    let mut copia = ARR;
    copia[0] = 99;
    println("{} {} {} {} {} {} {}", A, B, NEG, ARR[0], MAT[1][1], S, OK);
    return usa(copia[0]) + sombra() - 10;
}
''', 104, '5 4 -4 5 4 xy 1'),
]


def _compila_y_ejecuta(compilador, fuente, ext, d, prefijo):
    src = os.path.join(d, prefijo + ext)
    exe = os.path.join(d, prefijo + '.exe')
    open(src, 'w', encoding='utf-8').write(fuente)
    r = subprocess.run([compilador, src, '-o', exe] + flags_libm(), capture_output=True, text=True, env=ENTORNO)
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
