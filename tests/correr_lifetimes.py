# -*- coding: utf-8 -*-
"""GENESIS - suite de lifetimes en structs: campos &T y &mut T.

Reglas verificadas:
  - struct R { r: &i32 } / { r: &mut i32 }: el campo guarda un prestamo.
  - let q = R { r: &x }: el prestamo de x queda ligado a q (NLL: dura hasta
    el ultimo uso de q).
  - q.r se auto-desreferencia (lectura); q.r = v / q.r += v escribe a traves
    del campo &mut T.
  - mover un struct con referencias (let q2 = q) pasa los prestamos a q2.
  - q.r en expresiones, printf/println, aritmetica y paso por valor.
Negativos:
  - mutar/prestar x mientras q vive; leer x con &mut activo
  - uso tras mover; devolver un struct con referencias
  - prestar q (&q) o un campo que ya es referencia (&q.r)
  - escribir por un campo &T; &mut de variable inmutable
  - anidar (struct/array/Vec/enum), &R, parametro &R, literal fuera de let/assign
Uso: python correr_lifetimes.py
"""
import os
import shutil
import sys
import tempfile

RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(RAIZ, '..', 'src')
sys.path.insert(0, os.path.join(SRC, 'parser'))
sys.path.insert(0, os.path.join(SRC, 'semantica'))
sys.path.insert(0, os.path.join(SRC, 'ir'))
sys.path.insert(0, os.path.join(SRC, 'compiler'))
sys.path.insert(0, RAIZ)
from gen_parser import parsear  # noqa: E402
from gen_tipos import ErrorTipos, analiza  # noqa: E402
from gen_efectos import analiza_efectos  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_ssa import a_ssa  # noqa: E402
from gen_verificador import exige_ir_valida  # noqa: E402
from gen_c import c_de_ir  # noqa: E402
from gen_llvm import llvm_de_ir  # noqa: E402
from correr_diferencial import compara_vias  # noqa: E402

ENV = dict(os.environ)
ENV['PATH'] = (r'C:\msys64\mingw64\bin;C:\Program Files\LLVM\bin;'
               + ENV.get('PATH', ''))


def prepara(fuente):
    ast = parsear(fuente)
    analiza(ast, pruebas_internas=True)
    ir = a_ir(ast)
    exige_ir_valida(ir)
    ir_ssa = a_ssa(ir)
    exige_ir_valida(ir_ssa, exigir_ssa=True)
    analiza_efectos(ast)
    return ir


def proba(nombre, fuente, salida):
    try:
        ir = prepara(fuente)
        d = tempfile.mkdtemp(prefix='genesis_lt_')
        try:
            r_c, r_ll, r_ssa = compara_vias(ir, d, ENV, nombre)
        finally:
            shutil.rmtree(d, ignore_errors=True)
        ok = r_c == r_ll == r_ssa == (0, salida)
        detalle = 'C=%r LLVM=%r SSA=%r' % (r_c, r_ll, r_ssa)
        return ok, nombre, detalle
    except Exception as e:  # noqa: BLE001
        return False, nombre, str(e)[:220]


def proba_error(nombre, fuente, esperado):
    try:
        ast = parsear(fuente)
        analiza(ast)
    except ErrorTipos as e:
        ok = esperado in str(e)
        return ok, nombre, str(e)
    except Exception as e:  # noqa: BLE001
        return False, nombre, 'error inesperado: %s' % str(e)[:160]
    return False, nombre, 'se esperaba error con %r' % esperado


POSITIVOS = [
    ('lectura_campo', r'''
module lt;
struct R { r: &i32 }
fn main() -> i32 {
    let x = 42;
    let q = R { r: &x };
    println("{}", q.r);
    return 0;
}
''', '42\n'),
    ('escribe_campo_mut', r'''
module lt;
struct M { r: &mut i32 }
fn main() -> i32 {
    let mut x = 5;
    let q = M { r: &mut x };
    q.r = 99;
    let v = q.r;
    println("{}", v);
    return 0;
}
''', '99\n'),
    ('compuesto_mut', r'''
module lt;
struct M { r: &mut i32 }
fn main() -> i32 {
    let mut x = 5;
    let q = M { r: &mut x };
    q.r += 37;
    let v = q.r;
    let w = x;
    println("{} {}", v, w);
    return 0;
}
''', '42 42\n'),
    ('nll_libera_tras_ultimo_uso', r'''
module lt;
struct R { r: &i32 }
fn main() -> i32 {
    let mut x = 5;
    let q = R { r: &x };
    let v = q.r;
    x = 7;
    println("{} {}", v, x);
    return 0;
}
''', '5 7\n'),
    ('nll_mut_libera', r'''
module lt;
struct M { r: &mut i32 }
fn main() -> i32 {
    let mut x = 1;
    let q = M { r: &mut x };
    q.r += 10;
    let v = q.r;
    x = 100;
    println("{} {}", v, x);
    return 0;
}
''', '11 100\n'),
    ('mover_struct', r'''
module lt;
struct R { r: &i32 }
fn main() -> i32 {
    let x = 11;
    let q = R { r: &x };
    let q2 = q;
    let v = q2.r;
    println("{}", v);
    return 0;
}
''', '11\n'),
    ('campo_de_struct', r'''
module lt;
struct P { x: i32, y: i32 }
struct R { r: &i32 }
fn main() -> i32 {
    let p = P { x: 3, y: 34 };
    let q = R { r: &p.y };
    println("{} {}", q.r, p.x);
    return 0;
}
''', '34 3\n'),
    ('indice_array', r'''
module lt;
struct M { r: &mut i32 }
fn main() -> i32 {
    let mut a = [10, 20, 30];
    let q = M { r: &mut a[1] };
    q.r = 7;
    let v = q.r;
    let w = a[1];
    println("{} {}", v, w);
    return 0;
}
''', '7 7\n'),
    ('desde_var_ref', r'''
module lt;
struct R { r: &i32 }
fn main() -> i32 {
    let x = 8;
    let r = &x;
    let q = R { r: r };
    println("{}", q.r);
    return 0;
}
''', '8\n'),
    ('dos_lectores', r'''
module lt;
struct R { r: &i32 }
fn main() -> i32 {
    let x = 6;
    let a = R { r: &x };
    let b = R { r: &x };
    println("{}", a.r + b.r);
    return 0;
}
''', '12\n'),
    ('reasignar_struct', r'''
module lt;
struct R { r: &i32 }
fn main() -> i32 {
    let x = 4;
    let y = 9;
    let mut q = R { r: &x };
    let a = q.r;
    q = R { r: &y };
    let b = q.r;
    println("{} {}", a, b);
    return 0;
}
''', '4 9\n'),
    ('paso_por_valor', r'''
module lt;
struct R { r: &i32 }
fn dobla(q: R) -> i32 { return q.r * 2; }
fn main() -> i32 {
    let x = 21;
    let q = R { r: &x };
    let v = dobla(q);
    println("{}", v);
    return 0;
}
''', '42\n'),
    ('aritmetica_y_bucle', r'''
module lt;
struct R { r: &i32 }
fn main() -> i32 {
    let x = 7;
    let q = R { r: &x };
    let mut s = 0;
    for i in 0..3 {
        s += q.r;
    }
    println("{}", s);
    return 0;
}
''', '21\n'),
    ('if_y_uso', r'''
module lt;
struct R { r: &i32 }
fn main() -> i32 {
    let x = 15;
    let q = R { r: &x };
    if q.r > 10 {
        println("grande {}", q.r);
    }
    return 0;
}
''', 'grande 15\n'),
]

NEGATIVOS = [
    ('mutar_con_prestamo_vivo', r'''
module lt;
struct R { r: &i32 }
fn main() -> i32 {
    let mut x = 5;
    let q = R { r: &x };
    x = 7;
    println("{}", q.r);
    return 0;
}
''', 'no se puede modificar una variable prestada: x'),
    ('prestamo_mut_conflicta', r'''
module lt;
struct R { r: &i32 }
fn main() -> i32 {
    let mut x = 5;
    let q = R { r: &x };
    let y = &mut x;
    println("{} {}", q.r, y);
    return 0;
}
''', 'prestamo mutable conflictivo: x'),
    ('leer_con_mut_activo', r'''
module lt;
struct M { r: &mut i32 }
fn main() -> i32 {
    let mut x = 5;
    let q = M { r: &mut x };
    let v = x;
    println("{} {}", v, q.r);
    return 0;
}
''', 'no se puede leer una variable con prestamo mutable activo: x'),
    ('uso_tras_mover', r'''
module lt;
struct R { r: &i32 }
fn main() -> i32 {
    let x = 5;
    let q = R { r: &x };
    let q2 = q;
    println("{} {}", q2.r, q.r);
    return 0;
}
''', 'uso despues de mover: q'),
    ('devolver_struct_ref', r'''
module lt;
struct R { r: &i32 }
fn mal(x: &i32) -> R {
    return R { r: x };
}
fn main() -> i32 { return 0; }
''', 'no se puede devolver un struct con referencias'),
    ('devolver_var_ref', r'''
module lt;
struct R { r: &i32 }
fn mal() -> R {
    let x = 1;
    let q = R { r: &x };
    return q;
}
fn main() -> i32 { return 0; }
''', 'no se puede devolver un struct con referencias'),
    ('prestar_q', r'''
module lt;
struct R { r: &i32 }
fn main() -> i32 {
    let x = 5;
    let q = R { r: &x };
    let g = &q;
    println("{}", g.r);
    return 0;
}
''', 'no se puede prestar una variable que guarda referencias'),
    ('prestar_campo_ref', r'''
module lt;
struct R { r: &i32 }
fn main() -> i32 {
    let x = 5;
    let q = R { r: &x };
    let g = &q.r;
    println("{}", g);
    return 0;
}
''', 'no se puede prestar ni tomar direccion de un campo que ya es una referencia'),
    ('escribir_en_inmutable', r'''
module lt;
struct R { r: &i32 }
fn main() -> i32 {
    let x = 5;
    let q = R { r: &x };
    q.r = 9;
    return 0;
}
''', 'no se puede escribir a traves de un campo de referencia inmutable'),
    ('mut_de_inmutable', r'''
module lt;
struct M { r: &mut i32 }
fn main() -> i32 {
    let x = 5;
    let q = M { r: &mut x };
    return 0;
}
''', 'prestamo mutable de variable inmutable: x'),
    ('inm_con_mut_dado', r'''
module lt;
struct R { r: &i32 }
fn main() -> i32 {
    let mut x = 5;
    let q = R { r: &mut x };
    return 0;
}
''', 'campo r: esperaba &, das &mut'),
    ('anidar_struct_con_ref', r'''
module lt;
struct R { r: &i32 }
struct S { r: R }
fn main() -> i32 { return 0; }
''', 'contiene referencias y no puede anidarse'),
    ('array_de_struct_ref', r'''
module lt;
struct R { r: &i32 }
fn main() -> i32 {
    let x = 1;
    let a: [R; 2] = [R { r: &x }, R { r: &x }];
    return 0;
}
''', 'no se puede guardar en un tipo compuesto'),
    ('vec_de_struct_ref', r'''
module lt;
struct R { r: &i32 }
fn main() -> i32 {
    let v: Vec<R> = Vec::nuevo();
    return 0;
}
''', 'contiene referencias y no puede ir dentro de'),
    ('enum_con_struct_ref', r'''
module lt;
struct R { r: &i32 }
enum E { A(R), B }
fn main() -> i32 { return 0; }
''', 'no puede guardarse en un enum'),
    ('ref_a_struct_ref', r'''
module lt;
struct R { r: &i32 }
struct W { r: &R }
fn main() -> i32 { return 0; }
''', 'no se puede guardar una referencia a un tipo con referencias'),
    ('param_ref_a_struct_ref', r'''
module lt;
struct R { r: &i32 }
fn f(q: &R) -> i32 { return 0; }
fn main() -> i32 { return 0; }
''', 'referencia a un struct con referencias no soportada'),
    ('literal_en_llamada', r'''
module lt;
struct R { r: &i32 }
fn usa(q: R) -> i32 { return q.r; }
fn main() -> i32 {
    let x = 5;
    let v = usa(R { r: &x });
    println("{}", v);
    return 0;
}
''', 'un struct con referencias solo puede inicializarse en let o asignacion'),
]


def main():
    fallos = []
    for nombre, fuente, salida in POSITIVOS:
        ok, nombre, detalle = proba(nombre, fuente, salida)
        estado = 'OK' if ok else 'FALLA'
        print('[%s] %s: %s' % (estado, nombre, detalle))
        if not ok:
            fallos.append(nombre)
    for nombre, fuente, esperado in NEGATIVOS:
        ok, nombre, detalle = proba_error(nombre, fuente, esperado)
        estado = 'OK' if ok else 'FALLA'
        print('[%s] %s: %s' % (estado, nombre, detalle))
        if not ok:
            fallos.append(nombre)
    total = len(POSITIVOS) + len(NEGATIVOS)
    print('TOTAL=%d OK=%d FALLA=%d' % (total, total - len(fallos), len(fallos)))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
