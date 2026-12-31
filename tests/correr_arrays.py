# -*- coding: utf-8 -*-
"""GENESIS - suite del tipo array real ([T; N] y [T]).

Cubre:
  - anotaciones let con longitud fija y con longitud inferida
  - parametros y retorno de array por valor
  - bucles, indice dinamico y asignacion de elementos
  - arrays dentro de structs (incluido paso por valor) y arrays anidados
  - errores de tipo y de longitud
  - diferencial C vs LLVM vs SSA+LLVM para todos los programas validos
Uso: python correr_arrays.py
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
from correr_diferencial import compara_vias  # noqa: E402
from arnes import panico_correcto  # noqa: E402

from gen_entorno import entorno_toolchain  # noqa: E402
ENV = entorno_toolchain()


def prepara(fuente):
    ast = parsear(fuente)
    analiza(ast)
    ir = a_ir(ast)
    exige_ir_valida(ir)
    ir_ssa = a_ssa(ir)
    exige_ir_valida(ir_ssa, exigir_ssa=True)
    analiza_efectos(ast)
    return ast, ir, ir_ssa


def probar_ejecucion(nombre, fuente, codigo, prefijo):
    try:
        _, ir, _ = prepara(fuente)
        d = tempfile.mkdtemp(prefix='genesis_arr_')
        try:
            r_c, r_ll, r_ssa = compara_vias(ir, d, ENV, prefijo)
        finally:
            shutil.rmtree(d, ignore_errors=True)
        # En POSIX el codigo de salida observable es modulo 256.
        esperado = codigo % 256 if os.name != 'nt' else codigo
        ok = r_c == r_ll == r_ssa and r_c[0] == esperado
        return (ok, nombre, 'C=%r LLVM=%r SSA=%r' % (r_c, r_ll, r_ssa))
    except Exception as e:
        return (False, nombre, str(e)[:180])


def probar_panico(nombre, fuente, prefijo):
    try:
        _, ir, _ = prepara(fuente)
        d = tempfile.mkdtemp(prefix='genesis_arr_')
        try:
            r_c, r_ll, r_ssa = compara_vias(ir, d, ENV, prefijo)
        finally:
            shutil.rmtree(d, ignore_errors=True)
        ok = (r_c == r_ll == r_ssa
              and panico_correcto(r_c[0], r_c[1], 'indice fuera de limites'))
        return (ok, nombre, 'C=%r LLVM=%r SSA=%r' % (r_c, r_ll, r_ssa))
    except Exception as e:
        return (False, nombre, str(e)[:180])


def espera_error(fuente, fragmento, linea=None, columna=None):
    try:
        analiza(parsear(fuente))
    except ErrorTipos as e:
        if fragmento not in str(e):
            return False, 'mensaje distinto: %s' % str(e)[:120]
        if linea is not None and (e.linea != linea or e.columna != columna):
            return False, 'ubicacion %s:%s, esperaba %s:%s' % (
                e.linea, e.columna, linea, columna)
        return True, str(e)[:120]
    except Exception as e:
        return False, 'error inesperado: %s' % str(e)[:120]
    return False, 'no fallo'


PROG_PARAM_RETORNO = '''module t;
fn ident(a: [i32]) -> [i32] { return a; }
fn suma(a: [i32]) -> i32 {
    mut s = 0;
    for i in 0..3 {
        s += a[i];
    }
    return s;
}
fn main() -> i32 {
    let a: [i32] = [10, 20, 30];
    let b: [i32; 3] = ident(a);
    let c = suma(b);
    return c;
}
'''

PROG_ANOTACION_BUCLE = '''module t;
fn dobles(a: [i32; 4]) -> [i32; 4] {
    mut r = [0, 0, 0, 0];
    for i in 0..4 {
        r[i] = a[i] * 2;
    }
    return r;
}
fn main() -> i32 {
    mut v: [i32; 4] = [1, 2, 3, 4];
    let w: [i32; 4] = dobles(v);
    v[2] = 99;
    return w[0] + w[1] + w[2] + w[3];
}
'''

PROG_INDICE_DINAMICO = '''module t;
fn busca(a: [i32], k: i32) -> i32 {
    mut r = 0;
    for i in 0..4 {
        if i == k {
            r = a[i];
        }
    }
    return r;
}
fn main() -> i32 {
    let a: [i32; 4] = [5, 6, 7, 8];
    let k = 2;
    return busca(a, k);
}
'''

PROG_RETORNO_LITERAL = '''module t;
fn tres() -> [i32] = [3, 4, 5]
fn main() -> i32 {
    let a = tres();
    return a[0] * 100 + a[1] * 10 + a[2];
}
'''

PROG_STRUCT_ARRAY = '''module t;
struct Caja { v: [i32; 3], k: i32 }
struct Par { c: Caja, d: i32 }
fn total(c: Caja) -> i32 {
    mut s = c.k;
    for i in 0..3 {
        s += c.v[i];
    }
    return s;
}
fn main() -> i32 {
    mut c = Caja { v: [2, 4, 6], k: 1 };
    c.v[1] = 10;
    let p = Par { c: c, d: 5 };
    c.v[0] = 100;
    return total(p.c) + p.d + c.v[0];
}
'''

PROG_MATRIZ = '''module t;
fn fila(m: [[i32; 2]; 3], k: i32) -> [i32; 2] {
    return m[k];
}
fn main() -> i32 {
    let m: [[i32; 2]; 3] = [[1, 2], [3, 4], [5, 6]];
    let f = fila(m, 1);
    return f[0] * 10 + f[1];
}
'''

PROG_PANICO = '''module t;
fn lee(a: [i32], i: i32) -> i32 = a[i]
fn main() -> i32 {
    let a = [1, 2, 3];
    return lee(a, 3);
}
'''

NEG_ANOTACION_LONGITUD = '''module t;
fn main() -> i32 {
    let v: [i32; 3] = [1, 2];
    return v[0];
}
'''

NEG_ANOTACION_TIPO = '''module t;
fn main() -> i32 {
    let v: [f32; 2] = [1, 2];
    return 0;
}
'''

NEG_ARGUMENTO_LONGITUD = '''module t;
fn f(a: [i32; 3]) -> i32 = a[0]
fn main() -> i32 {
    return f([1, 2]);
}
'''

NEG_ARGUMENTO_TIPO = '''module t;
fn f(a: [i32; 2]) -> i32 = a[0]
fn main() -> i32 {
    return f([1.0f32, 2.0f32]);
}
'''

NEG_RETORNO_LONGITUD = '''module t;
fn f() -> [i32; 3] {
    return [1, 2];
}
fn main() -> i32 = f()[0]
'''

NEG_RETORNO_TIPO = '''module t;
fn f() -> [i32; 2] {
    return [true, false];
}
fn main() -> i32 = f()[0]
'''

NEG_INDICE_FIJO = '''module t;
fn f(a: [i32; 3]) -> i32 = a[3]
fn main() -> i32 = f([1, 2, 3])
'''

NEG_INDICE_ABIERTO = '''module t;
fn f(a: [i32]) -> i32 = a[3]
fn main() -> i32 = f([1, 2])
'''

NEG_CAMPO_ABIERTO = '''module t;
struct S { a: [i32] }
fn main() -> i32 = 0
'''

PROG_METODO_ABIERTO = '''module t;
struct C { k: i32 }
impl C {
    fn ident(self, a: [i32]) -> [i32] { return a; }
    fn suma(self, a: [i32]) -> i32 {
        mut s = self.k;
        for i in 0..3 { s += a[i]; }
        return s;
    }
}
fn main() -> i32 {
    let c = C { k: 1 };
    let a = [10, 20, 30];
    let b = c.ident(a);
    return c.suma(b);
}
'''

PROG_RETORNO_ANIDADO = '''module t;
fn first(m: [[i32]; 2]) -> [i32] { return m[0]; }
fn main() -> i32 {
    let m: [[i32; 2]; 2] = [[1, 2], [3, 4]];
    let f = first(m);
    return f[0] * 10 + f[1];
}
'''

PROG_CALLBACK_ABIERTO = '''module t;
fn aplica(f: fn([i32]) -> [i32], a: [i32]) -> [i32] { return f(a); }
fn doble(a: [i32]) -> [i32] { return [a[0] * 2, a[1] * 2]; }
fn main() -> i32 {
    let b = aplica(doble, [3, 4]);
    return b[0] + b[1];
}
'''

PROG_CALLBACK_LOCAL = '''module t;
fn aplica(f: fn([i32]) -> [i32]) -> i32 {
    let a = [3, 4];
    let b = f(a);
    return b[0] + b[1];
}
fn doble(a: [i32]) -> [i32] { return [a[0] * 2, a[1] * 2]; }
fn main() -> i32 = aplica(doble)
'''

PROG_METODO_GENERICO_ABIERTO = '''module t;
struct Caja<T> { k: T }
impl Caja<T> {
    fn ident(self, a: [i32]) -> [i32] { return a; }
    fn suma(self, a: [i32]) -> i32 {
        mut s = self.k;
        for i in 0..3 { s += a[i]; }
        return s;
    }
}
fn main() -> i32 {
    let c = Caja { k: 1 };
    let a = [10, 20, 30];
    let b = c.ident(a);
    return c.suma(b);
}
'''

PROG_COMPUESTOS_ARRAY = '''module t;
enum Bolsa { Lleno([i32; 2]), Vacio }
fn envuelve(a: [i32; 2]) -> Option<[i32; 2]> { return Some(a); }
fn usa(o: Option<[i32; 2]>) -> i32 {
    mut r = 0;
    match o {
        Some(a) => { r = a[0] + a[1]; },
        None => { r = 0; },
    }
    return r;
}
fn intenta(a: [i32; 2]) -> Result<[i32; 2], i32> { return Ok(a); }
fn usa_res(r: Result<[i32; 2], i32>) -> i32 {
    mut v = 0;
    match r {
        Ok(a) => { v = a[0] + a[1]; },
        Err(e) => { v = e; },
    }
    return v;
}
fn valor(b: Bolsa) -> i32 {
    mut r = 0;
    match b {
        Bolsa::Lleno(a) => { r = a[0] + a[1]; },
        Bolsa::Vacio => { r = 0; },
    }
    return r;
}
fn inc(a: &mut [i32; 3]) -> void { a[1] = 9; }
fn total(a: &[i32; 3]) -> i32 = a[0] + a[1] + a[2]
fn main() -> i32 {
    let a = envuelve([3, 4]);
    let r = intenta([1, 2]);
    let b = Bolsa::Lleno([5, 6]);
    mut v = [1, 2, 3];
    inc(&mut v);
    return usa(a) + usa_res(r) + valor(b) + total(&v);
}
'''

NEG_RETORNO_ABIERTO_MIXTO = '''module t;
fn f(k: i32) -> [i32] {
    if k == 1 { return [1, 2]; }
    return [1, 2, 3];
}
fn main() -> i32 = 0
'''

NEG_MAIN_ARRAY = '''module t;
fn main() -> [i32] { return [1, 2]; }
'''


def main():
    pruebas = []

    for nombre, fuente, codigo, prefijo in (
        ('parametro y retorno [i32]', PROG_PARAM_RETORNO, 60, 'pr'),
        ('anotacion fija, bucle y copia', PROG_ANOTACION_BUCLE, 20, 'ab'),
        ('indice dinamico en funcion', PROG_INDICE_DINAMICO, 7, 'id'),
        ('retorno [i32] inferido de literal', PROG_RETORNO_LITERAL, 345, 'rl'),
        ('array dentro de struct por valor', PROG_STRUCT_ARRAY, 124, 'sa'),
        ('matriz [[i32; 2]; 3]', PROG_MATRIZ, 34, 'mz'),
        ('metodo con array abierto en parametro y retorno',
         PROG_METODO_ABIERTO, 61, 'ma'),
        ('metodo de impl generico con array abierto',
         PROG_METODO_GENERICO_ABIERTO, 61, 'mg'),
        ('retorno anidado inferido desde indice',
         PROG_RETORNO_ANIDADO, 12, 'ra'),
        ('callback con array abierto', PROG_CALLBACK_ABIERTO, 14, 'ca'),
        ('callback abierto con array local', PROG_CALLBACK_LOCAL, 14, 'cl'),
        ('array en Option, Result, enum y referencias',
         PROG_COMPUESTOS_ARRAY, 34, 'co'),
    ):
        ok, nombre, detalle = probar_ejecucion(nombre, fuente, codigo, prefijo)
        pruebas.append((ok, nombre, detalle))

    for nombre, fuente, prefijo in (
        ('panico indice dinamico en parametro', PROG_PANICO, 'pa'),
    ):
        ok, nombre, detalle = probar_panico(nombre, fuente, prefijo)
        pruebas.append((ok, nombre, detalle))

    for nombre, fuente, fragmento, linea, columna in (
        ('rechaza anotacion con longitud mala', NEG_ANOTACION_LONGITUD,
         'let v: anotado [i32; 3], recibe [i32; 2]', 3, 5),
        ('rechaza anotacion con tipo malo', NEG_ANOTACION_TIPO,
         'let v: anotado [f32; 2], recibe [i32; 2]', 3, 5),
        ('rechaza argumento con longitud mala', NEG_ARGUMENTO_LONGITUD,
         'f arg 1: esperaba [i32; 3], das [i32; 2]', 4, 12),
        ('rechaza argumento con tipo malo', NEG_ARGUMENTO_TIPO,
         'f arg 1: esperaba [i32; 2], das [f32; 2]', 4, 12),
        ('rechaza retorno con longitud mala', NEG_RETORNO_LONGITUD,
         'return [i32; 2] en funcion [i32; 3]', 3, 5),
        ('rechaza retorno con tipo malo', NEG_RETORNO_TIPO,
         'return [bool; 2] en funcion [i32; 2]', 3, 5),
        ('rechaza indice fijo fuera de rango', NEG_INDICE_FIJO,
         'indice 3 fuera de limites para array[3]', 2, 28),
        ('rechaza indice fuera de rango tras especializar', NEG_INDICE_ABIERTO,
         'indice 3 fuera de limites para array[2]', 2, 25),
        ('rechaza campo struct con array abierto', NEG_CAMPO_ABIERTO,
         'struct S.a: los arrays necesitan longitud fija ([T; N])', 2, 1),
        ('rechaza retorno abierto con longitudes mixtas',
         NEG_RETORNO_ABIERTO_MIXTO,
         'f: retorno array inconsistente: [i32; 2] vs [i32; 3]', 2, 1),
        ('rechaza main devolviendo array', NEG_MAIN_ARRAY,
         'main no puede devolver un array ([T; N])', 2, 1),
    ):
        ok, detalle = espera_error(fuente, fragmento, linea, columna)
        pruebas.append((ok, nombre, detalle))

    fallos = 0
    for ok, nombre, detalle in pruebas:
        if ok:
            print('OK     %-44s %s' % (nombre, detalle))
        else:
            fallos += 1
            print('FALLO  %-44s %s' % (nombre, detalle))
    print()
    print('Tipo array: %d pruebas · %d fallos' % (len(pruebas), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
