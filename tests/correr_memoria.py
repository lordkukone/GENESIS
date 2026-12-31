# -*- coding: utf-8 -*-
"""GENESIS - suite de memoria mutable indexada segura y ownership minimo.

Cubre:
  - asignacion indexada y de campos anidados (a[i] = v, p.x = v, a[i].x = v)
  - limites en compilacion (indice constante) y en ejecucion (indice dinamico)
  - mutabilidad explicita de la raiz y rejection de destinos temporales
  - ausencia de alias mutables por copia de valor
  - diferencial C vs LLVM vs SSA+LLVM para todos los programas validos
Uso: python correr_memoria.py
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
from correr_diferencial import compara_vias, compara_vias_opt  # noqa: E402
from arnes import panico_correcto  # noqa: E402

from gen_entorno import entorno_toolchain  # noqa: E402
ENV = entorno_toolchain()
PRUEBAS_ESPERADAS = 86


def prepara(fuente):
    ast = parsear(fuente)
    analiza(ast)
    ir = a_ir(ast)
    exige_ir_valida(ir)
    ir_ssa = a_ssa(ir)
    exige_ir_valida(ir_ssa, exigir_ssa=True)
    analiza_efectos(ast)
    return ir, ir_ssa


def probar_ejecucion(nombre, fuente, codigo, prefijo, salida=None):
    try:
        ast = parsear(fuente)
        analiza(ast)
        ef = analiza_efectos(ast)
        ir = a_ir(ast)
        exige_ir_valida(ir)
        ir_ssa = a_ssa(ir)
        exige_ir_valida(ir_ssa, exigir_ssa=True)
        d = tempfile.mkdtemp(prefix='genesis_mem_')
        try:
            r_c, r_ll, r_ssa, r_opt = compara_vias_opt(ir, ef, d, ENV, prefijo)
        finally:
            shutil.rmtree(d, ignore_errors=True)
        esperado = (codigo, salida) if salida is not None else None
        ok = r_c == r_ll == r_ssa == r_opt and r_c[0] == codigo
        if esperado is not None:
            ok = ok and r_c == esperado
        detalle = 'C=%r LLVM=%r SSA=%r SSA-opt=%r' % (r_c, r_ll, r_ssa, r_opt)
        return (ok, nombre, detalle)
    except Exception as e:
        return (False, nombre, str(e)[:180])


def probar_slots_reservados(nombre, fuente, prefijo):
    try:
        ir, _ = prepara(fuente)
        slots = []
        for linea in ir.splitlines():
            s = linea.strip()
            if s.startswith('slot '):
                slots.append(s.rsplit('%', 1)[1].strip())
        ok_slots = (
            '__tmp1' in slots and slots.count('__tmp1') == 1
            and '__arr1' in slots and slots.count('__arr1') == 1
            and '__arr2' in slots
            and len(slots) == len(set(slots))
        )
        d = tempfile.mkdtemp(prefix='genesis_mem_')
        try:
            r_c, r_ll, r_ssa = compara_vias(ir, d, ENV, prefijo)
        finally:
            shutil.rmtree(d, ignore_errors=True)
        ok = ok_slots and r_c == r_ll == r_ssa == (0, '60 5\n')
        detalle = 'slots_ok=%s C=%r LLVM=%r SSA=%r' % (
            ok_slots, r_c, r_ll, r_ssa)
        return (ok, nombre, detalle)
    except Exception as e:
        return (False, nombre, str(e)[:180])


def probar_panico(nombre, fuente, prefijo):
    try:
        ir, _ = prepara(fuente)
        d = tempfile.mkdtemp(prefix='genesis_mem_')
        try:
            r_c, r_ll, r_ssa = compara_vias(ir, d, ENV, prefijo)
        finally:
            shutil.rmtree(d, ignore_errors=True)
        ok = (r_c == r_ll == r_ssa
              and panico_correcto(r_c[0], r_c[1], 'indice fuera de limites'))
        return (ok, nombre, 'C=%r LLVM=%r SSA=%r' % (r_c, r_ll, r_ssa))
    except Exception as e:
        return (False, nombre, str(e)[:180])


PROG_FN_SIN_CLOSURE = '''module t;
fn doble(x: i32) -> i32 { return x * 2; }
fn main() -> i32 {
    let f: fn(i32) -> i32 = doble;
    return f(21);
}
'''

PROG_CLOSURE = '''module t;
fn main() -> i32 {
    let x = 5;
    let f = |y: i32| y + x;
    return f(1);
}
'''


def _senales_gestor(ir, ssa):
    return (
        any(m in ir for m in ('make_closure ', ' = alloc ', '__rt_memoria_')),
        '__gen_mem_' in c_de_ir(ir),
        '__gen_mem_' in llvm_de_ir(ir),
        '__gen_mem_' in llvm_de_ir(ssa),
    )


def probar_gestor_memoria_condicional():
    try:
        sin = _senales_gestor(*prepara(PROG_FN_SIN_CLOSURE))
        con = _senales_gestor(*prepara(PROG_CLOSURE))
        ok = (sin == (False, False, False, False)
              and con == (True, True, True, True))
        return (ok, 'gestor memoria solo con closures',
                'sin_closure=%s closure=%s' % (sin, con))
    except Exception as e:
        return (False, 'gestor memoria solo con closures', str(e)[:180])


NEG_PRESTAMO_MUT_DENTRO = '''module t;
fn main() -> i32 {
    mut x = 1;
    if true {
        let m = &mut x;
        m = 2;
    }
    return 0;
}
'''


NEG_PRESTAMO_MUT_INMUTABLE = '''module t;
fn main() -> i32 {
    let x = 1;
    let m = &mut x;
    return 0;
}
'''

NEG_PRESTAMO_INMUTABLE = '''module t;
fn main() -> i32 {
    let x = 1;
    let r = &x;
    r = 2;
    return 0;
}
'''

NEG_ESCRITURA_PRESTADA = '''module t;
fn main() -> i32 {
    mut x = 1;
    let r = &x;
    x = 2;
    let y = r;
    return 0;
}
'''


def espera_error(fuente, fragmento, linea=None, columna=None):
    try:
        analiza(parsear(fuente))
    except ErrorTipos as e:
        if fragmento not in str(e):
            return False, 'mensaje distinto: %s' % str(e)[:100]
        if linea is not None and (e.linea != linea or e.columna != columna):
            return False, 'ubicacion %s:%s, esperaba %s:%s' % (
                e.linea, e.columna, linea, columna)
        return True, str(e)[:100]
    except Exception as e:
        return False, 'error inesperado: %s' % str(e)[:100]
    return False, 'no fallo'


PROG_ARRAY_MUT = '''module t;
fn main() -> i32 {
    mut a = [1, 2, 3];
    a[1] = 9;
    a[0] = a[2] + 1;
    a[2] += 5;
    println("{}", a[1]);
    return a[0] + a[1] + a[2];
}
'''

PROG_DINAMICO = '''module t;
fn main() -> i32 {
    mut a = [10, 20, 30, 40];
    for i in 0..4 {
        a[i] = i * 3;
    }
    let k = 2;
    return a[k] + a[0] + a[3];
}
'''

PROG_ANIDADO = '''module t;
struct Caja<T> { valor: T }
struct P { x: i32, y: i32 }
fn main() -> i32 {
    mut c = Caja { valor: [1, 2, 3] };
    c.valor[1] = 8;
    mut a = [P { x: 1, y: 0 }, P { x: 2, y: 0 }];
    a[1].x = 9;
    let i = 0;
    a[i].x += 4;
    mut b = a;
    b[0].x = 50;
    return c.valor[0] + c.valor[1] + a[0].x + a[1].x + b[0].x;
}
'''

PROG_COPIA_ARRAY = '''module t;
fn main() -> i32 {
    mut a = [1, 2, 3];
    mut b = a;
    b[0] = 99;
    return a[0] * 10 + b[0];
}
'''

PROG_COPIA_STRUCT = '''module t;
struct P { x: i32 }
fn main() -> i32 {
    mut p = P { x: 1 };
    mut q = p;
    q.x = 9;
    return p.x * 10 + q.x;
}
'''

PROG_MUT_PARAM = '''module t;
struct P { x: i32, y: i32 }
fn suma(mut x: i32, y: i32) -> i32 {
    x += y;
    return x;
}
fn mueve(mut p: P) -> i32 {
    p.x += 10;
    p.y += 20;
    return p.x + p.y;
}
fn cambia(mut a: [i32; 3]) -> i32 {
    a[0] = 7;
    a[2] += 5;
    return a[0] + a[1] + a[2];
}
fn main() -> i32 {
    let x = 2;
    let p = P { x: 1, y: 2 };
    let a = [1, 2, 3];
    let r = suma(x, 5) + mueve(p) + cambia(a);
    println("{} {} {} {}", x, p.x, a[0], r);
    return 0;
}
'''

PROG_PANICO_DINAMICO = '''module t;
fn main() -> i32 {
    mut a = [1, 2, 3];
    let i = 3;
    a[i] = 7;
    return 0;
}
'''

PROG_PANICO_NEGATIVO = '''module t;
fn main() -> i32 {
    mut a = [1, 2, 3];
    let i = -1;
    a[i] = 7;
    return 0;
}
'''

NEG_INMUTABLE_ARRAY = '''module t;
fn main() -> i32 {
    let a = [1, 2, 3];
    a[0] = 9;
    return 0;
}
'''

NEG_INMUTABLE_CAMPO = '''module t;
struct P { x: i32 }
fn main() -> i32 {
    let p = P { x: 1 };
    p.x = 2;
    return 0;
}
'''

NEG_INMUTABLE_PARAM = '''module t;
fn cambia<T>(a: T) -> i32 {
    a[0] = 7;
    return a[0];
}
fn main() -> i32 = cambia([1, 2])
'''

NEG_INMUTABLE_PARAM_SCALAR = '''module t;
fn cambia(x: i32) -> i32 {
    x += 1;
    return x;
}
fn main() -> i32 {
    return cambia(1);
}
'''

NEG_INMUTABLE_PARAM_STRUCT = '''module t;
struct P { x: i32 }
fn cambia(p: P) -> i32 {
    p.x = 9;
    return p.x;
}
fn main() -> i32 {
    let p = P { x: 1 };
    return cambia(p);
}
'''

NEG_INMUTABLE_LOOP = '''module t;
fn main() -> i32 {
    for i in 0..3 {
        i = 1;
    }
    return 0;
}
'''

NEG_TEMPORAL = '''module t;
struct P { x: i32 }
fn nuevo() -> P = P { x: 1 }
fn main() -> i32 {
    nuevo().x = 2;
    return 0;
}
'''

NEG_INDICE_FUERA = '''module t;
fn main() -> i32 {
    mut a = [1, 2, 3];
    a[3] = 9;
    return 0;
}
'''

NEG_INDICE_NEGATIVO = '''module t;
fn main() -> i32 {
    mut a = [1, 2, 3];
    a[-1] = 9;
    return 0;
}
'''

NEG_TIPO_ELEMENTO = '''module t;
fn main() -> i32 {
    mut a = [1, 2];
    a[0] = true;
    return 0;
}
'''

NEG_TIPO_CAMPO = '''module t;
struct P { x: i32 }
fn main() -> i32 {
    mut p = P { x: 1 };
    p.x = 2.5f64;
    return 0;
}
'''

NEG_CAMPO_INEXISTENTE = '''module t;
struct P { x: i32 }
fn main() -> i32 {
    mut p = P { x: 1 };
    p.z = 2;
    return 0;
}
'''

NEG_CAMPO_NO_STRUCT = '''module t;
fn main() -> i32 {
    mut x = 1;
    x.y = 2;
    return 0;
}
'''

NEG_INDEX_NO_ARRAY = '''module t;
fn main() -> i32 {
    mut x = 1;
    x[0] = 2;
    return 0;
}
'''

NEG_INDEX_TIPO = '''module t;
fn main() -> i32 {
    mut a = [1, 2];
    a[true] = 3;
    return 0;
}
'''

NEG_DIV_CERO_INDEX = '''module t;
fn main() -> i32 {
    mut a = [6, 2];
    a[0] /= 0;
    return 0;
}
'''

NEG_EFECTOS_LOOP = '''module t;
fn main() -> i32 {
    mut a = [10, 20, 30, 40];
    for i in 0..4 {
        a[i] = i * 3;
    }
    return a[0];
}
'''

PROG_VEC_PROPIEDAD = '''module t;
use std::vec;
fn consume(v: Vec<i32>) -> i32 { return v.len(); }
fn main() -> i32 {
    let mut v = Vec<i32>::nuevo();
    v.push(7);
    let mut c = v.clonar();
    c.push(9);
    let n = consume(c);
    v.liberar();
    if n != 2 { return 1; }
    let mut vs = Vec<str>::nuevo();
    vs.push("a");
    let cs = vs.clonar();
    vs.free();
    if cs.get(0) != "a" { return 2; }
    return 0;
}
'''

PROG_STRING_BUFFER_PROPIEDAD = '''module t;
use std::string;
use std::buffer;
fn consume(s: String) -> i32 { return s.len(); }
fn devuelve() -> String {
    let s = String::desde("x");
    return s;
}
fn main() -> i32 {
    let s = String::desde("hola");
    let s2 = s.clonar();
    s.liberar();
    if s2.to_str() != "hola" { return 1; }
    if consume(s2) != 4 { return 2; }
    let d = devuelve();
    if d.to_str() != "x" { return 3; }
    d.liberar();
    let b = Buffer::desde("ab");
    let b2 = b.clone();
    b.free();
    b2.push_str("c");
    if b2.to_str() != "abc" { return 4; }
    b2.libre();
    let mut r = Vec<i32>::nuevo();
    r.liberar();
    r = Vec<i32>::nuevo();
    r.push(5);
    if r.len() != 1 { return 5; }
    r.liberar();
    return 0;
}
'''

PROG_SLOTS_RESERVADOS = '''module t;
struct P { x: i32, y: i32 }
fn main() -> i32 {
    let __tmp1 = 10;
    let __arr1 = [1, 2, 3];
    let mut __ix1 = 7;
    let __m1 = 20;
    let __g1 = P { x: 3, y: 4 };
    let __lt1 = 5;
    let __lr1 = 6;
    let mut s = __tmp1 + __arr1[1] + __ix1 + __m1 + __g1.x + __lt1 + __lr1;
    let v = [4, 5, 6][1];
    match Some(7) { Some(z) => { s += z; }, None => { s += 0; } }
    println("{} {}", s, v);
    return 0;
}
'''

NEG_PROPIEDAD = [
    ('Buffer se mueve por defecto', '''module t;
use std::buffer;
fn main() -> i32 {
    let b = Buffer::desde("x");
    let b2 = b;
    return b.len();
}
''', 'uso despues de mover: b'),
    ('Vec liberar consume y rechaza uso posterior', '''module t;
use std::vec;
fn main() -> i32 {
    let v = Vec<i32>::nuevo();
    v.liberar();
    return v.len();
}
''', 'uso despues de mover: v'),
    ('Vec doble liberar rechazado', '''module t;
use std::vec;
fn main() -> i32 {
    let v = Vec<i32>::nuevo();
    v.liberar();
    v.liberar();
    return 0;
}
''', 'uso despues de mover: v'),
    ('String liberar consume y rechaza uso posterior', '''module t;
use std::string;
fn main() -> i32 {
    let s = String::desde("x");
    s.liberar();
    return s.len();
}
''', 'uso despues de mover: s'),
    ('String doble liberar rechazado', '''module t;
use std::string;
fn main() -> i32 {
    let s = String::desde("x");
    s.liberar();
    s.liberar();
    return 0;
}
''', 'uso despues de mover: s'),
    ('Buffer liberar consume y rechaza uso posterior', '''module t;
use std::buffer;
fn main() -> i32 {
    let b = Buffer::desde("x");
    b.liberar();
    return b.len();
}
''', 'uso despues de mover: b'),
    ('Buffer doble liberar rechazado', '''module t;
use std::buffer;
fn main() -> i32 {
    let b = Buffer::desde("x");
    b.free();
    b.liberar();
    return 0;
}
''', 'uso despues de mover: b'),
    ('Vec por valor se mueve al pasar a funcion', '''module t;
use std::vec;
fn consume(v: Vec<i32>) -> i32 { return v.len(); }
fn main() -> i32 {
    let v = Vec<i32>::nuevo();
    let n = consume(v);
    return v.len();
}
''', 'uso despues de mover: v'),
    ('String por valor se mueve al pasar a funcion', '''module t;
use std::string;
fn consume(s: String) -> i32 { return s.len(); }
fn main() -> i32 {
    let s = String::desde("x");
    let n = consume(s);
    return s.len();
}
''', 'uso despues de mover: s'),
    ('Buffer por valor se mueve al pasar a funcion', '''module t;
use std::buffer;
fn consume(b: Buffer) -> i32 { return b.len(); }
fn main() -> i32 {
    let b = Buffer::desde("x");
    let n = consume(b);
    return b.len();
}
''', 'uso despues de mover: b'),
    ('campo String se mueve y rechaza uso del struct', '''module t;
struct C { s: String }
fn main() -> i32 {
    let c = C { s: String::desde("x") };
    let s = c.s;
    return c.s.len();
}
''', 'uso despues de mover: c'),
    ('liberar con prestamo activo rechazado', '''module t;
use std::buffer;
fn main() -> i32 {
    let b = Buffer::desde("x");
    let r = &b;
    b.liberar();
    return r.len();
}
''', 'prestamo conflictivo: b'),
    ('clonar no consume el original', '''module t;
use std::vec;
fn main() -> i32 {
    let v = Vec<i32>::nuevo();
    let c = v.clonar();
    return v.len() + c.len();
}
''', None),
    ('liberar a traves de prestamo rechazado', '''module t;
use std::vec;
fn main() -> i32 {
    let mut v = Vec<i32>::nuevo();
    let r = &mut v;
    r.liberar();
    return v.len();
}
''', 'no se puede liberar a traves de un prestamo: r'),
    ('closure con captura se mueve en let', '''module t;
fn main() -> i32 {
    let x = 5;
    let f = |y: i32| y + x;
    let g = f;
    return f(1);
}
''', 'uso despues de mover: f'),
    ('closure con captura se mueve al pasar a funcion', '''module t;
fn aplica(cb: fn(i32) -> i32, y: i32) -> i32 { return cb(y); }
fn main() -> i32 {
    let x = 5;
    let f = |y: i32| y + x;
    let n = aplica(f, 3);
    return f(1);
}
''', 'uso despues de mover: f'),
    ('closure con captura se mueve en asignacion', '''module t;
fn main() -> i32 {
    let x = 5;
    let f = |y: i32| y + x;
    mut g = |y: i32| y + x;
    g = f;
    return f(1);
}
''', 'uso despues de mover: f'),
    ('closure movida en rama rechaza uso posterior', '''module t;
fn main() -> i32 {
    let x = 5;
    let f = |y: i32| y + x;
    if true {
        let g = f;
    }
    return f(1);
}
''', 'uso despues de mover: f'),
    ('closure movida en bucle rechaza uso posterior', '''module t;
fn main() -> i32 {
    let x = 5;
    let f = |y: i32| y + x;
    for i in 0..2 {
        let g = f;
    }
    return f(1);
}
''', 'uso despues de mover: f'),
    ('closure prestada no se puede mover', '''module t;
fn main() -> i32 {
    let x = 5;
    let f = |y: i32| y + x;
    let r = &f;
    let g = f;
    return r(1);
}
''', 'no se puede mover una variable prestada: f'),
    ('parametro fn movido en let y uso posterior', '''module t;
fn malo(cb: fn(i32) -> i32, y: i32) -> i32 {
    let g = cb;
    return cb(y) + g(y);
}
fn main() -> i32 {
    let x = 2;
    let f = |y: i32| y + x;
    return malo(f, 3);
}
''', 'uso despues de mover: cb'),
    ('campo de struct con closure movido y uso de struct', '''module t;
struct Caja { f: fn(i32) -> i32 }
fn main() -> i32 {
    let x = 2;
    let f = |y: i32| y + x;
    let c = Caja { f: f };
    let g = c.f;
    return c.f(1) + g(2);
}
''', 'uso despues de mover: c'),
    ('struct con closure movido y uso de origen', '''module t;
struct Caja { f: fn(i32) -> i32 }
fn main() -> i32 {
    let x = 2;
    let f = |y: i32| y + x;
    let c = Caja { f: f };
    let d = c;
    return c.f(1) + d.f(2);
}
''', 'uso despues de mover: c'),
    ('elemento de array con closure movido y uso de array', '''module t;
fn main() -> i32 {
    let x = 2;
    let f = |y: i32| y + x;
    let a = [f];
    let g = a[0];
    return a[0](1) + g(2);
}
''', 'uso despues de mover: a'),
    ('array con closure movido y uso de origen', '''module t;
fn main() -> i32 {
    let x = 2;
    let f = |y: i32| y + x;
    let a = [f];
    let b = a;
    return b[0](1) + a[0](1);
}
''', 'uso despues de mover: a'),
    ('closure en campo se mueve al construir struct', '''module t;
struct Caja { f: fn(i32) -> i32 }
fn main() -> i32 {
    let x = 2;
    let f = |y: i32| y + x;
    let c = Caja { f: f };
    return c.f(1) + f(2);
}
''', 'uso despues de mover: f'),
    ('closure en array se mueve al construir array', '''module t;
fn main() -> i32 {
    let x = 2;
    let f = |y: i32| y + x;
    let a = [f];
    return a[0](1) + f(2);
}
''', 'uso despues de mover: f'),
    ('option con closure movido en let', '''module t;
fn main() -> i32 {
    let x = 2;
    let f = |y: i32| y + x;
    let o: Option<fn(i32) -> i32> = Some(f);
    let p = o;
    match o {
        Some(g) => { return g(1); },
        None => { return 0; }
    }
}
''', 'uso despues de mover: o'),
    ('result con closure movido en let', '''module t;
fn main() -> i32 {
    let x = 2;
    let f = |y: i32| y + x;
    let o: Result<fn(i32) -> i32, i32> = Ok(f);
    let p = o;
    match o {
        Ok(g) => { return g(1); },
        Err(e) => { return e; }
    }
}
''', 'uso despues de mover: o'),
    ('tupla con closure movido en let', '''module t;
fn main() -> i32 {
    let x = 2;
    let f = |y: i32| y + x;
    let t = (f, 1);
    let u = t;
    return t.0(1);
}
''', 'uso despues de mover: t'),
    ('closure devuelta por llamada movida en let', '''module t;
fn fabrica(x: i32) -> fn(i32) -> i32 {
    let f = |y: i32| y + x;
    return f;
}
fn main() -> i32 {
    let g = fabrica(10);
    let h = g;
    return g(4);
}
''', 'uso despues de mover: g'),
]


def main():
    pruebas = []

    for nombre, fuente, codigo, prefijo, salida in (
        ('asignacion indexada y compuesta', PROG_ARRAY_MUT, 21, 'arr', '9\n'),
        ('indice dinamico en bucle', PROG_DINAMICO, 15, 'din', None),
        ('campos e indices anidados', PROG_ANIDADO, 73, 'ani', None),
        ('copia de array sin alias', PROG_COPIA_ARRAY, 109, 'cpa', None),
        ('copia de struct sin alias', PROG_COPIA_STRUCT, 19, 'cps', None),
        ('parametros mut por valor', PROG_MUT_PARAM, 0, 'mutp', '2 1 1 57\n'),
        ('propiedad Vec: clonar y liberar', PROG_VEC_PROPIEDAD, 0, 'vecp', None),
        ('propiedad String/Buffer: clonar, mover y liberar', PROG_STRING_BUFFER_PROPIEDAD, 0, 'sbp', None),
        ('copia fn sin captura (Copy)', '''module t;
fn doble(x: i32) -> i32 { return x * 2; }
fn main() -> i32 {
    let f: fn(i32) -> i32 = doble;
    let g = f;
    return f(3) + g(4);
}
''', 14, 'fncopy', None),
        ('fn sin entorno devuelta por lambda corta', '''module t;
fn elegir() -> fn(i32) -> i32 = |x: i32| x * 2
fn main() -> i32 { let f = elegir(); return f(5); }
''', 10, 'fnlam1', None),
        ('fn sin entorno devuelta por lambda en bloque', '''module t;
fn elegir() -> fn(i32) -> i32 { return |x: i32| x * 2; }
fn main() -> i32 { let f = elegir(); return f(5); }
''', 10, 'fnlam2', None),
        ('fn sin entorno devuelta por ifexpresion', '''module t;
fn doble(x: i32) -> i32 = x * 2
fn triple(x: i32) -> i32 = x * 3
fn elegir(c: bool) -> fn(i32) -> i32 = if c { doble } else { triple }
fn main() -> i32 { let f = elegir(true); return f(5); }
''', 10, 'fnifex', None),
        ('fn sin entorno devuelta por metodo', '''module t;
struct Caja { v: i32 }
fn doble(x: i32) -> i32 = x * 2
impl Caja { fn elegir(self) -> fn(i32) -> i32 = doble }
fn main() -> i32 { let c = Caja { v: 1 }; let f = c.elegir(); return f(5); }
''', 10, 'fnmet', None),
        ('fn sin entorno devuelta desde alias local', '''module t;
fn doble(x: i32) -> i32 = x * 2
fn elegir() -> fn(i32) -> i32 { let f = doble; return f; }
fn main() -> i32 { let f = elegir(); return f(5); }
''', 10, 'fnalias', None),
        ('closure en ifexpresion rama verdadera', '''module t;
fn main() -> i32 {
    let a = 10;
    let b = 20;
    let f = if true { |x: i32| x + a } else { |x: i32| x + b };
    return f(5);
}
''', 15, 'cifex1', None),
        ('closure en ifexpresion rama falsa', '''module t;
fn main() -> i32 {
    let a = 10;
    let b = 20;
    let f = if false { |x: i32| x + a } else { |x: i32| x + b };
    return f(5);
}
''', 25, 'cifex2', None),
        ('move closure con captura en let', '''module t;
fn main() -> i32 {
    let x = 5;
    let f = |y: i32| y + x;
    let g = f;
    return g(2);
}
''', 7, 'clmove1', None),
        ('move closure con captura a funcion', '''module t;
fn aplica(cb: fn(i32) -> i32, y: i32) -> i32 { return cb(y); }
fn main() -> i32 {
    let x = 5;
    let f = |y: i32| y + x;
    return aplica(f, 3);
}
''', 8, 'clmove2', None),
        ('move closure con captura en retorno', '''module t;
fn fabrica(x: i32) -> fn(i32) -> i32 {
    let f = |y: i32| y + x;
    return f;
}
fn main() -> i32 {
    let g = fabrica(10);
    return g(4);
}
''', 14, 'clmove3', None),
        ('move closure y reasignar variable', '''module t;
fn main() -> i32 {
    let x = 5;
    mut f = |y: i32| y + x;
    let g = f;
    f = |y: i32| y + 10;
    return g(2) + f(3);
}
''', 20, 'clmove4', None),
        ('move closure por parametro en let y reenvio', '''module t;
fn aplica(cb: fn(i32) -> i32, y: i32) -> i32 { return cb(y); }
fn pasa(cb: fn(i32) -> i32, y: i32) -> i32 {
    let g = cb;
    let a = g(y);
    return a + aplica(g, y);
}
fn main() -> i32 {
    let x = 5;
    let f = |y: i32| y + x;
    return pasa(f, 3);
}
''', 16, 'clparam', None),
        ('move closure en campo de struct a parametro', '''module t;
struct Caja { f: fn(i32) -> i32 }
fn consume(c: Caja) -> i32 {
    let g = c.f;
    return g(2);
}
fn main() -> i32 {
    let x = 5;
    let f = |y: i32| y + x;
    let c = Caja { f: f };
    let d = c;
    return consume(d);
}
''', 7, 'clcampo1', None),
        ('move closure de campo a parametro', '''module t;
struct Caja { f: fn(i32) -> i32 }
fn aplica(cb: fn(i32) -> i32, y: i32) -> i32 { return cb(y); }
fn main() -> i32 {
    let x = 5;
    let f = |y: i32| y + x;
    let c = Caja { f: f };
    return aplica(c.f, 3);
}
''', 8, 'clcampo2', None),
        ('move array con closure a parametro', '''module t;
fn consume(a: [fn(i32) -> i32; 1]) -> i32 {
    let g = a[0];
    return g(2);
}
fn main() -> i32 {
    let x = 5;
    let f = |y: i32| y + x;
    let a = [f];
    let b = a;
    return consume(b);
}
''', 7, 'clarray', None),
        ('copia fn sin captura al pasar parametro (Copy)', '''module t;
fn doble(x: i32) -> i32 { return x * 2; }
fn aplica(cb: fn(i32) -> i32, y: i32) -> i32 { return cb(y); }
fn main() -> i32 {
    let f: fn(i32) -> i32 = doble;
    let n = aplica(f, 3);
    return f(2) + n;
}
''', 10, 'fncopy2', None),
        ('move closure de campo y array a variable', '''module t;
struct Caja { f: fn(i32) -> i32 }
fn main() -> i32 {
    let x = 5;
    let f = |y: i32| y + x;
    let c = Caja { f: f };
    let g = c.f;
    let k = 6;
    let h = |y: i32| y + k;
    let a = [h];
    let i = a[0];
    return g(2) + i(2);
}
''', 15, 'clfvar', None),
        ('move struct y array con closure en let', '''module t;
struct Caja { f: fn(i32) -> i32 }
fn main() -> i32 {
    let x = 5;
    let f = |y: i32| y + x;
    let c = Caja { f: f };
    let d = c;
    let k = 6;
    let h = |y: i32| y + k;
    let a = [h];
    let b = a;
    return d.f(2) + b[0](3);
}
''', 16, 'claglet', None),
        ('move closure en Option', '''module t;
fn main() -> i32 {
    let x = 5;
    let f = |y: i32| y + x;
    let o: Option<fn(i32) -> i32> = Some(f);
    match o {
        Some(g) => { return g(2); },
        None => { return 0; }
    }
}
''', 7, 'clopt', None),
        ('move closure devuelta por llamada en let', '''module t;
fn fabrica(x: i32) -> fn(i32) -> i32 {
    let f = |y: i32| y + x;
    return f;
}
fn main() -> i32 {
    let g = fabrica(10);
    let h = g;
    return h(4);
}
''', 14, 'clretmove', None),
    ):
        ok, nombre, detalle = probar_ejecucion(nombre, fuente, codigo, prefijo, salida)
        pruebas.append((ok, nombre, detalle))

    ok, nombre, detalle = probar_slots_reservados(
        'variables __tmp1/__arr1 frente a slots ocultos',
        PROG_SLOTS_RESERVADOS, 'slots')
    pruebas.append((ok, nombre, detalle))

    ok, nombre, detalle = probar_gestor_memoria_condicional()
    pruebas.append((ok, nombre, detalle))

    for nombre, fuente, prefijo in (
        ('panico indice dinamico fuera de rango', PROG_PANICO_DINAMICO, 'pd'),
        ('panico indice dinamico negativo', PROG_PANICO_NEGATIVO, 'pn'),
    ):
        ok, nombre, detalle = probar_panico(nombre, fuente, prefijo)
        pruebas.append((ok, nombre, detalle))

    for nombre, fuente, fragmento, linea, columna in (
        ('rechaza array inmutable', NEG_INMUTABLE_ARRAY,
         'variable inmutable: a (usa mut)', 4, 5),
        ('rechaza campo de struct inmutable', NEG_INMUTABLE_CAMPO,
         'variable inmutable: p (usa mut)', 5, 5),
        ('rechaza parametro inmutable', NEG_INMUTABLE_PARAM,
         'variable inmutable: a (usa mut)', 3, 5),
        ('rechaza parametro escalar inmutable', NEG_INMUTABLE_PARAM_SCALAR,
         'variable inmutable: x (usa mut)', 3, 5),
        ('rechaza parametro struct inmutable', NEG_INMUTABLE_PARAM_STRUCT,
         'variable inmutable: p (usa mut)', 4, 5),
        ('rechaza variable de bucle inmutable', NEG_INMUTABLE_LOOP,
         'variable inmutable: i (usa mut)', 4, 9),
        ('rechaza lvalue temporal', NEG_TEMPORAL,
         'destino de asignacion no valido', 5, 5),
        ('rechaza indice constante fuera de rango', NEG_INDICE_FUERA,
         'indice 3 fuera de limites para array[3]', 4, 5),
        ('rechaza indice constante negativo', NEG_INDICE_NEGATIVO,
         'indice -1 fuera de limites para array[3]', 4, 5),
        ('rechaza tipo incorrecto en elemento', NEG_TIPO_ELEMENTO,
         'asigno bool a i32', 4, 5),
        ('rechaza tipo incorrecto en campo', NEG_TIPO_CAMPO,
         'asigno f64 a i32', 5, 5),
        ('rechaza campo inexistente', NEG_CAMPO_INEXISTENTE,
         'P no tiene el campo z', 5, 5),
        ('rechaza campo sobre no struct', NEG_CAMPO_NO_STRUCT,
         'no es struct', 4, 5),
        ('rechaza indice sobre no array', NEG_INDEX_NO_ARRAY,
         'indexar algo que no es array', 4, 5),
        ('rechaza indice no i32', NEG_INDEX_TIPO,
         'el indice debe ser i32', 4, 5),
        ('rechaza division por cero en asignacion indexada', NEG_DIV_CERO_INDEX,
         'division por cero', 4, 13),
        ('rechaza mut de un prestamo (no soportado)',
         '''module t;
fn main() -> i32 {
    mut x = 1;
    let mut r = &x;
    return 0;
}
''',
         'un prestamo se declara con let, no mut', 4, 5),
        ('rechaza prestamo mutable de variable inmutable', NEG_PRESTAMO_MUT_INMUTABLE,
         'prestamo mutable de variable inmutable: x (usa mut)', 4, 13),
        ('rechaza escribir por prestamo inmutable', NEG_PRESTAMO_INMUTABLE,
         'no se puede modificar a traves de un prestamo inmutable: r', 5, 5),
        ('rechaza escribir variable prestada', NEG_ESCRITURA_PRESTADA,
         'no se puede modificar una variable prestada: x', 5, 5),
    ):
        ok, detalle = espera_error(fuente, fragmento, linea, columna)
        pruebas.append((ok, nombre, detalle))

    for nombre, fuente, fragmento in NEG_PROPIEDAD:
        if fragmento is None:
            try:
                analiza(parsear(fuente))
                ok, detalle = True, 'sin error'
            except Exception as e:
                ok, detalle = False, str(e)[:100]
        else:
            ok, detalle = espera_error(fuente, fragmento)
        pruebas.append((ok, nombre, detalle))

    ast_mut = parsear(NEG_PRESTAMO_MUT_DENTRO)
    analiza(ast_mut)
    ef = analiza_efectos(ast_mut)
    escrituras = ef['funciones']['main']['escrituras']
    pruebas.append((
        escrituras == ['x'],
        'prestamo mut en bloque: escritura en efectos',
        'escrituras=%r' % escrituras))

    ast_loop = parsear(NEG_EFECTOS_LOOP)
    analiza(ast_loop)
    ef = analiza_efectos(ast_loop)
    loop = ef['bucles'][0] if ef['bucles'] else {}
    pruebas.append((
        'a' in ef['funciones']['main']['escrituras']
        and 'a' in loop.get('escrituras_compartidas', []),
        'efectos registran escritura indexada',
        'escrituras=%r conflictos=%r' % (
            ef['funciones']['main']['escrituras'],
            loop.get('escrituras_compartidas'))))


    fallos = 0
    for ok, nombre, detalle in pruebas:
        if ok:
            print('OK     %-44s %s' % (nombre, detalle))
        else:
            fallos += 1
            print('FALLO  %-44s %s' % (nombre, detalle))
    if len(pruebas) != PRUEBAS_ESPERADAS:
        print('ERROR: se esperaban %d pruebas y hay %d' % (
            PRUEBAS_ESPERADAS, len(pruebas)))
        fallos += 1
    print()
    print('Memoria y ownership: %d pruebas · %d fallos' % (len(pruebas), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
