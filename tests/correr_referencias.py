# -*- coding: utf-8 -*-
"""GENESIS - suite de referencias inmutables (&T) y mutables (&mut T).

Cubre:
  - tipos &T y &mut T en parametros, anotaciones let y argumentos
  - copia de entrada/salida para &mut con ABI oculta __refret_<fn>
  - reglas minimas de prestamo: & exclusivo, multiples & permitidos,
    conflictos entre argumentos, prestamos temporales liberados tras la llamada
  - lifetimes verificables: retorno de referencias con origen verificado,
    sin campos ni tipos compuestos con referencias, sin captura ni parametros
    ref en closures, sin prestar un prestamo, sin ocultar una variable prestada
  - diferencial C/LLVM/SSA+LLVM/SSA-opt+LLVM para todos los programas validos
Uso: python correr_referencias.py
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
from correr_diferencial import compara_vias_opt  # noqa: E402

from gen_entorno import entorno_toolchain  # noqa: E402
ENV = entorno_toolchain()


def prepara(fuente):
    ast = parsear(fuente)
    internas = '__rt_memoria_' in fuente
    analiza(ast, pruebas_internas=internas)
    ir = a_ir(ast)
    exige_ir_valida(ir, pruebas_internas=internas)
    ir_ssa = a_ssa(ir)
    exige_ir_valida(ir_ssa, exigir_ssa=True, pruebas_internas=internas)
    analiza_efectos(ast, pruebas_internas=internas)
    return ir


def proba(nombre, fuente, salida):
    try:
        ast = parsear(fuente)
        internas = '__rt_memoria_' in fuente
        analiza(ast, pruebas_internas=internas)
        ef = analiza_efectos(ast, pruebas_internas=internas)
        ir = a_ir(ast)
        exige_ir_valida(ir, pruebas_internas=internas)
        ir_ssa = a_ssa(ir)
        exige_ir_valida(ir_ssa, exigir_ssa=True, pruebas_internas=internas)
        d = tempfile.mkdtemp(prefix='genesis_ref_')
        try:
            r_c, r_ll, r_ssa, r_opt = compara_vias_opt(
                ir, ef, d, ENV, nombre, pruebas_internas=internas)
        finally:
            shutil.rmtree(d, ignore_errors=True)
        ok = r_c == r_ll == r_ssa == r_opt == (0, salida)
        detalle = 'C=%r LLVM=%r SSA=%r SSA-opt=%r' % (r_c, r_ll, r_ssa, r_opt)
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
    ('basico_mut', r'''
module refs;
fn inc(m: &mut i32) -> i32 {
    m += 1;
    return m;
}
fn suma(a: &i32, b: &i32) -> i32 {
    return a + b;
}
fn main() -> i32 {
    mut x = 5;
    let y = inc(&mut x);
    let z = inc(&mut x);
    let r1: &i32 = &x;
    let r2: &i32 = &x;
    let s = suma(r1, r2);
    println("x={} y={} z={} s={}", x, y, z, s);
    return 0;
}
''', 'x=7 y=6 z=7 s=14\n'),
    ('void_multi_mut', r'''
module refs;
fn intercambia(a: &mut i32, b: &mut i32) {
    let t = a;
    a = b;
    b = t;
}
fn main() -> i32 {
    mut x = 3;
    mut y = 9;
    intercambia(&mut x, &mut y);
    println("x={} y={}", x, y);
    return 0;
}
''', 'x=9 y=3\n'),
    ('struct_campo', r'''
module refs;
struct P { x: i32, y: i32 }
fn mover(p: &mut P, dx: i32, dy: i32) -> i32 {
    p.x += dx;
    p.y += dy;
    return p.x + p.y;
}
fn leer_p(p: &P) -> i32 {
    return p.x * 10 + p.y;
}
fn main() -> i32 {
    mut p = P { x: 1, y: 2 };
    let r = mover(&mut p, 3, 4);
    let q: &P = &p;
    let t = leer_p(q);
    println("{} {} {} {} {}", p.x, p.y, r, t, q.y);
    return 0;
}
''', '4 6 10 46 6\n'),
    ('ref_campo_arg', r'''
module refs;
struct P { x: i32, y: i32 }
fn inc(v: &mut i32) {
    v += 1;
}
fn main() -> i32 {
    mut p = P { x: 10, y: 20 };
    inc(&mut p.x);
    inc(&mut p.y);
    println("{} {}", p.x, p.y);
    return 0;
}
''', '11 21\n'),
    ('ref_array_arg', r'''
module refs;
fn dobla(v: &mut i32) {
    v = v * 2;
}
fn main() -> i32 {
    mut a = [1, 2, 3];
    dobla(&mut a[1]);
    println("{} {} {}", a[0], a[1], a[2]);
    return 0;
}
''', '1 4 3\n'),
    ('ref_param_passthrough', r'''
module refs;
fn inc2(m: &mut i32) {
    m += 2;
}
fn via(m: &mut i32) -> i32 {
    inc2(m);
    return m;
}
fn main() -> i32 {
    mut x = 1;
    let r = via(&mut x);
    println("x={} r={}", x, r);
    return 0;
}
''', 'x=3 r=3\n'),
    ('metodo_ref_arg', r'''
module refs;
struct C { n: i32 }
impl C {
    fn acumula(self, m: &mut i32) -> i32 {
        m += self.n;
        return m;
    }
    fn suma(self, v: &i32) -> i32 {
        return self.n + v;
    }
}
fn main() -> i32 {
    let c = C { n: 5 };
    mut x = 7;
    let s1 = c.acumula(&mut x);
    let r: &i32 = &x;
    let s2 = c.suma(r);
    println("x={} s1={} s2={}", x, s1, s2);
    return 0;
}
''', 'x=12 s1=12 s2=17\n'),
    ('local_mut_ref_anotada', r'''
module refs;
struct P { x: i32, y: i32 }
fn main() -> i32 {
    mut p = P { x: 4, y: 5 };
    let m: &mut P = &mut p;
    m.x = 40;
    m.y += 5;
    println("{} {}", m.x, m.y);
    return 0;
}
''', '40 10\n'),
    ('prestamo_temporal_liberado', r'''
module refs;
fn inc(m: &mut i32) {
    m += 1;
}
fn main() -> i32 {
    mut x = 1;
    inc(&mut x);
    x = x + 10;
    let r: &i32 = &x;
    println("{} {}", x, r);
    return 0;
}
''', '12 12\n'),
    ('prestamo_en_bloque', r'''
module refs;
fn main() -> i32 {
    mut x = 1;
    if 1 == 1 {
        let r: &i32 = &x;
        println("{}", r);
    }
    x = 9;
    println("{}", x);
    return 0;
}
''', '1\n9\n'),
    ('generico_ref_inmutable', r'''
module refs;
fn ident<T>(x: &T) -> T {
    return x;
}
fn main() -> i32 {
    let n = 41;
    let r: &i32 = &n;
    let m = ident(r);
    println("{}", m);
    return 0;
}
''', '41\n'),
    ('retorno_temprano_mut', r'''
module refs;
fn ajusta(m: &mut i32, c: i32) -> i32 {
    if c > 0 {
        m += 10;
        return m;
    }
    m += 1;
    return m;
}
fn main() -> i32 {
    mut x = 5;
    let a = ajusta(&mut x, 0);
    let b = ajusta(&mut x, 1);
    println("{} {} {}", x, a, b);
    return 0;
}
''', '16 6 16\n'),
    ('vec_ref_arg', r'''
module refs;
fn inc(v: &mut i32) {
    v += 1;
}
fn main() -> i32 {
    mut v = Vec<i32>::nuevo();
    v.push(5);
    v.push(7);
    inc(&mut v[1]);
    let a = v[0];
    let b = v[1];
    println("{} {}", a, b);
    return 0;
}
''', '5 8\n'),
    ('mut_ref_campo_y_copyback', r'''
module refs;
struct P { x: i32, y: i32 }
fn f(p: &mut P) -> i32 {
    p.x = 7;
    return p.y;
}
fn inc(m: &mut i32) -> i32 {
    m += 1;
    return m;
}
fn main() -> i32 {
    mut p = P { x: 1, y: 2 };
    let r = f(&mut p);
    let a = inc(&mut p.x);
    mut v = [5, 6];
    let b = inc(&mut v[1]);
    println("{} {} {} {} {}", p.x, p.y, r, a, v[1]);
    return 0;
}
''', '8 2 2 8 7\n'),
    ('prestamo_mut_en_bucle', r'''
module refs;
fn main() -> i32 {
    mut x = 0;
    for i in 0..3 {
        let m = &mut x;
        m += 1;
    }
    println("{}", x);
    x = 10;
    println("{}", x);
    return 0;
}
''', '3\n10\n'),
    ('vec_mut_param', r'''
module refs;
fn ops(v: &mut Vec<i32>) -> i32 {
    v[0] = v[0] + 1;
    v.push(7);
    v.set(1, v.get(1) + 1);
    return v.len();
}
fn main() -> i32 {
    mut v = Vec<i32>::nuevo();
    v.push(4);
    let n = ops(&mut v);
    println("{} {} {}", n, v[0], v[1]);
    return 0;
}
''', '2 5 8\n'),
    ('closure_mut_contador', r'''
module refs;
fn main() -> i32 {
    mut x = 0;
    let inc = || { x += 1; };
    let get = || { return x; };
    inc();
    inc();
    println("{} {}", x, get());
    return 0;
}
''', '2 2\n'),
    ('closure_mut_escape', r'''
module refs;
fn crear() -> fn() -> i32 {
    let mut n = 0;
    return || { n += 1; return n; };
}
fn main() -> i32 {
    let c = crear();
    let d = crear();
    println("{} {} {}", c(), c(), d());
    return 0;
}
''', '1 2 1\n'),
    ('closure_mut_compuestos', r'''
module refs;
struct P { a: i32, b: i32 }
fn doble(x: i32) -> i32 = x * 2
fn triple(x: i32) -> i32 = x * 3
fn main() -> i32 {
    mut p = P { a: 1, b: 2 };
    let bump = || { p.a += 10; p.b += 100; };
    mut arr = [1, 2, 3];
    let set = |i: i32, v: i32| { arr[i] = v; };
    mut fnv = doble;
    let setf = || { fnv = triple; };
    bump();
    set(2, 7);
    setf();
    println("{} {} {} {}", p.a, p.b, arr[2], fnv(5));
    return 0;
}
''', '11 102 7 15\n'),
    ('closure_mut_anidada_bucle', r'''
module refs;
fn main() -> i32 {
    mut z = 1;
    let outer = || {
        let inner = || { z += 2; };
        inner();
        return 0;
    };
    outer();
    outer();
    mut x = 0;
    let f = || { x += 1; };
    for i in 0..3 { f(); }
    println("{} {}", z, x);
    return 0;
}
''', '5 3\n'),
    ('closure_mut_tipos', r'''
module refs;
fn main() -> i32 {
    mut b = false;
    let tb = || { b = true; };
    mut fl = 1.5;
    let tf = || { fl += 2.0; };
    mut s = "uno";
    let ts = || { s = "dos"; };
    tb();
    tf();
    ts();
    if !b || fl < 3.0 || s != "dos" { return 1; }
    println("ok");
    return 0;
}
''', 'ok\n'),
    ('closure_mut_contador_orden_inverso', r'''
module refs;
fn main() -> i32 {
    mut x = 0;
    let get = || { return x; };
    let inc = || { x += 1; };
    inc();
    println("{} {}", get(), x);
    return 0;
}
''', '1 1\n'),
    ('closure_mut_metodo_self', r'''
module refs;
struct C { v: i32 }
impl C {
    fn inc(&mut self) -> i32 { self.v += 1; return self.v; }
}
fn main() -> i32 {
    mut c = C { v: 1 };
    let f = || { c.inc(); };
    f();
    f();
    println("{}", c.v);
    return 0;
}
''', '3\n'),
    ('closure_mut_metodo_nll', r'''
module refs;
struct C { v: i32 }
impl C {
    fn inc(&mut self) -> i32 { self.v += 1; return self.v; }
}
fn main() -> i32 {
    mut c = C { v: 1 };
    let f = || { c.inc(); };
    f();
    let r = &mut c;
    r.v += 10;
    println("{}", c.v);
    return 0;
}
''', '12\n'),
    ('closure_metodo_inmutable_nombre_mutante_prestamo', r'''
module refs;
struct C { v: i32 }
impl C {
    fn set(&self) -> i32 { return self.v; }
}
fn main() -> i32 {
    mut c = C { v: 1 };
    let f = || { return c.set(); };
    let r = &mut c;
    r.v += 10;
    let a = f();
    r.v += 1;
    let b = c.set();
    println("{} {} {}", a, b, c.v);
    return 0;
}
''', '1 12 12\n'),
    ('closure_mut_vec_metodo', r'''
module refs;
fn main() -> i32 {
    mut v: Vec<i32> = Vec<i32>::nuevo();
    let f = || { v.push(7); };
    f();
    f();
    println("{} {}", v.len(), v[0]);
    return 0;
}
''', '2 7\n'),
    ('closure_memoria_entorno', r'''
module refs;
fn main() -> i32 {
    let a = __rt_memoria_viva();
    let x = 5;
    let f = |y: i32| y + x;
    let b = __rt_memoria_viva();
    println("{} {} {}", a, b, f(2));
    return 0;
}
''', '0 1 7\n'),
    ('closure_memoria_celdas', r'''
module refs;
fn main() -> i32 {
    let a = __rt_memoria_viva();
    mut x = 0;
    let inc = || { x += 1; };
    let get = || { return x; };
    let b = __rt_memoria_viva();
    inc();
    inc();
    let r = get();
    let xv = x;
    __rt_memoria_liberar();
    let z = __rt_memoria_viva();
    println("{} {} {} {} {}", a, b, r, z, xv);
    return 0;
}
''', '0 3 2 0 2\n'),
    ('closure_memoria_escape', r'''
module refs;
fn crear() -> fn() -> i32 {
    let mut n = 0;
    return || { n += 1; return n; };
}
fn main() -> i32 {
    let a = __rt_memoria_viva();
    let c = crear();
    let d = crear();
    let b = __rt_memoria_viva();
    let r1 = c();
    let r2 = c();
    let r3 = d();
    __rt_memoria_liberar();
    let z = __rt_memoria_viva();
    println("{} {} {} {} {} {}", a, b, r1, r2, r3, z);
    return 0;
}
''', '0 4 1 2 1 0\n'),
    ('closure_memoria_bucle_libera', r'''
module refs;
fn main() -> i32 {
    let a = __rt_memoria_viva();
    mut total = 0;
    for i in 0..50 {
        let f = |x: i32| x + i;
        let v = __rt_memoria_viva();
        total += f(1) * v;
        __rt_memoria_liberar();
    }
    let z = __rt_memoria_viva();
    println("{} {} {}", a, total, z);
    return 0;
}
''', '0 1275 0\n'),
    ('closure_memoria_auto', r'''
module refs;
fn main() -> i32 {
    mut total = 0;
    for i in 0..5000 {
        let f = |x: i32| x + i;
        total += f(1);
    }
    println("{} {}", total, __rt_memoria_viva());
    return 0;
}
''', '12502500 0\n'),
    ('closure_memoria_bucle_celdas', r'''
module refs;
fn main() -> i32 {
    let a = __rt_memoria_viva();
    mut total = 0;
    for i in 0..2000 {
        let mut x = i;
        let inc = || { x += 1; };
        inc();
        total += x;
    }
    let z = __rt_memoria_viva();
    println("{} {} {}", a, total, z);
    return 0;
}
''', '0 2001000 0\n'),
    ('closure_mut_bucle_escapa_var', r'''
module refs;
fn base() -> i32 { return 0; }
fn main() -> i32 {
    let a = __rt_memoria_viva();
    mut f = base;
    for i in 0..3 {
        let mut x = i * 10;
        f = || { x += 1; return x; };
    }
    let b = __rt_memoria_viva();
    let r1 = f();
    let r2 = f();
    __rt_memoria_liberar();
    let z = __rt_memoria_viva();
    println("{} {} {} {} {}", a, b, r1, r2, z);
    return 0;
}
''', '0 2 21 22 0\n'),
    ('closure_mut_bucle_escapa_break', r'''
module refs;
fn base() -> i32 { return 0; }
fn main() -> i32 {
    let a = __rt_memoria_viva();
    mut f = base;
    for i in 0..5 {
        let mut x = i;
        f = || { x += 100; return x; };
        if i == 1 { break; }
    }
    let b = __rt_memoria_viva();
    let r1 = f();
    let r2 = f();
    __rt_memoria_liberar();
    let z = __rt_memoria_viva();
    println("{} {} {} {} {}", a, b, r1, r2, z);
    return 0;
}
''', '0 2 101 201 0\n'),
    ('closure_mut_bucle_escapa_array', r'''
module refs;
fn base() -> i32 { return 0; }
fn main() -> i32 {
    let a = __rt_memoria_viva();
    let mut fs = [base];
    for i in 0..3 {
        let mut x = i;
        fs[0] = || { x += 10; return x; };
    }
    let b = __rt_memoria_viva();
    let r1 = fs[0]();
    let r2 = fs[0]();
    __rt_memoria_liberar();
    let z = __rt_memoria_viva();
    println("{} {} {} {} {}", a, b, r1, r2, z);
    return 0;
}
''', '0 2 12 22 0\n'),
    ('closure_mut_bucle_escapa_celdacompartida', r'''
module refs;
fn base() -> i32 { return 0; }
fn main() -> i32 {
    let a = __rt_memoria_viva();
    mut f = base;
    mut total = 0;
    for i in 0..3 {
        let mut x = i * 10;
        let g = || { x += 1; return x; };
        f = || { x += 100; return x; };
        total += g();
    }
    let b = __rt_memoria_viva();
    let r1 = f();
    let r2 = f();
    __rt_memoria_liberar();
    let z = __rt_memoria_viva();
    println("{} {} {} {} {} {}", a, b, total, r1, r2, z);
    return 0;
}
''', '0 6 33 121 221 0\n'),
    ('closure_mut_retorno_bucle', r'''
module refs;
fn crear() -> fn() -> i32 {
    for i in 0..3 {
        let mut x = i;
        let f = || { x += 1; return x; };
        if i == 2 { return f; }
    }
    return || { return 0; };
}
fn main() -> i32 {
    let c = crear();
    println("{} {}", c(), c());
    return 0;
}
''', '3 4\n'),
    ('closure_mut_bucle_local', r'''
module refs;
fn main() -> i32 {
    mut x = 0;
    for i in 0..3 {
        let mut y = i;
        let g = || { y += 1; x += y; };
        g();
        let r = y;
        println("{} {}", r, x);
    }
    return 0;
}
''', '1 1\n2 3\n3 6\n'),
    ('closure_memoria_retorno_temprano', r'''
module refs;
fn helper(n: i32) -> i32 {
    let f = |x: i32| x + n;
    return f(1);
}
fn main() -> i32 {
    let a = __rt_memoria_viva();
    mut total = 0;
    for i in 0..100 { total += helper(i); }
    let z = __rt_memoria_viva();
    println("{} {} {}", a, total, z);
    return 0;
}
''', '0 5050 0\n'),
    ('closure_memoria_control_bucle', r'''
module refs;
fn main() -> i32 {
    let a = __rt_memoria_viva();
    mut t = 0;
    for i in 0..100 {
        let f = |x: i32| x + i;
        if i % 2 == 0 { t += f(1); continue; }
        let g = |x: i32| x + i + 1;
        t += g(1);
    }
    mut u = 0;
    for i in 0..100 {
        let f = |x: i32| x + i;
        u += f(1);
        if i == 10 { break; }
    }
    let z = __rt_memoria_viva();
    println("{} {} {} {}", a, t, u, z);
    return 0;
}
''', '0 5100 66 0\n'),
    ('closure_memoria_while', r'''
module refs;
fn main() -> i32 {
    let a = __rt_memoria_viva();
    mut i = 0;
    mut total = 0;
    while i < 1000 {
        let f = |x: i32| x + i;
        total += f(1);
        i += 1;
    }
    let z = __rt_memoria_viva();
    println("{} {} {}", a, total, z);
    return 0;
}
''', '0 500500 0\n'),
    ('closure_memoria_control_largo', r'''
module refs;
fn main() -> i32 {
    let a = __rt_memoria_viva();
    mut t = 0;
    for i in 0..20000 {
        let f = |x: i32| x + i;
        if i % 2 == 0 { t += f(1); continue; }
        let g = |x: i32| x + i + 1;
        t += g(1);
    }
    mut u = 0;
    for i in 0..20000 {
        let f = |x: i32| x + i;
        u += f(1);
        if i == 15000 { break; }
    }
    mut w = 0;
    mut k = 0;
    while k < 20000 {
        let f = |x: i32| x + k;
        k += 1;
        w += f(1);
        if k % 2 == 0 { continue; }
        if k == 15001 { break; }
    }
    let z = __rt_memoria_viva();
    println("{} {} {} {} {}", a, t, u, w, z);
    return 0;
}
''', '0 200020000 112522501 112522501 0\n'),
    ('closure_memoria_celdas_control_largo', r'''
module refs;
fn main() -> i32 {
    let a = __rt_memoria_viva();
    mut total = 0;
    for i in 0..10000 {
        let mut x = i;
        let inc = || { x += 1; };
        inc();
        if i % 3 == 0 { total += x; continue; }
        let y = i * 2;
        let get = || { return y + 1; };
        total += get();
        if i == 9998 { break; }
    }
    let z = __rt_memoria_viva();
    println("{} {} {}", a, total, z);
    return 0;
}
''', '0 83321667 0\n'),
    ('closure_memoria_anidado_control_largo', r'''
module refs;
fn main() -> i32 {
    let a = __rt_memoria_viva();
    mut total = 0;
    for i in 0..200 {
        let f = |x: i32| x + i;
        for j in 0..1000 {
            let g = |x: i32| x + j;
            total += g(1);
            if j == 500 { break; }
            if j % 2 == 0 { continue; }
            total += g(2);
        }
        total += f(1);
    }
    let z = __rt_memoria_viva();
    println("{} {} {}", a, total, z);
    return 0;
}
''', '0 37770300 0\n'),
    ('closure_memoria_helper', r'''
module refs;
fn aplicar(f: fn(i32) -> i32, x: i32) -> i32 { return f(x); }
fn main() -> i32 {
    let a = __rt_memoria_viva();
    mut total = 0;
    for i in 0..1000 {
        let f = |x: i32| x + i;
        total += aplicar(f, 1);
    }
    let z = __rt_memoria_viva();
    println("{} {} {}", a, total, z);
    return 0;
}
''', '0 500500 0\n'),
    ('closure_memoria_helper_escape', r'''
module refs;
fn guardar(f: fn(i32) -> i32) -> fn(i32) -> i32 { return f; }
fn main() -> i32 {
    let a = __rt_memoria_viva();
    mut total = 0;
    for i in 0..100 {
        let f = |x: i32| x + i;
        let g = guardar(f);
        total += g(1);
    }
    let z = __rt_memoria_viva();
    println("{} {} {}", a, total, z);
    return 0;
}
''', '0 5050 0\n'),
    ('closure_memoria_move_param_struct_array', r'''
module refs;
struct Caja { f: fn(i32) -> i32, x: i32 }
fn aplica(cb: fn(i32) -> i32, y: i32) -> i32 { let g = cb; return g(y); }
fn pasa(cb: fn(i32) -> i32, y: i32) -> i32 { let g = aplica(cb, y); return g; }
fn consumeC(c: Caja) -> i32 { let n = c.x; let g = c.f; return g(n); }
fn consumeA(a: [fn(i32) -> i32; 1]) -> i32 { let g = a[0]; return g(1); }
fn main() -> i32 {
    let a = __rt_memoria_viva();
    mut t = 0;
    for i in 0..100 {
        let f = |x: i32| x + i;
        t += aplica(f, 1);
        let f2 = |x: i32| x + i;
        t += pasa(f2, 2);
        let f3 = |x: i32| x + i;
        let c = Caja { f: f3, x: 3 };
        let d = c;
        t += consumeC(d);
        let f4 = |x: i32| x + i;
        let arr = [f4];
        let b = arr;
        t += consumeA(b);
    }
    let z = __rt_memoria_viva();
    println("{} {} {}", a, t, z);
    return 0;
}
''', '0 20500 0\n'),
    ('closure_memoria_retorna_param_escape', r'''
module refs;
fn guardar(f: fn(i32) -> i32) -> fn(i32) -> i32 { return f; }
fn crear() -> fn(i32) -> i32 {
    let n = 5;
    let f = |x: i32| x + n;
    return guardar(f);
}
fn main() -> i32 {
    let a = __rt_memoria_viva();
    let c = crear();
    let b = __rt_memoria_viva();
    let r = c(1);
    __rt_memoria_liberar();
    let z = __rt_memoria_viva();
    println("{} {} {} {}", a, b, r, z);
    return 0;
}
''', '0 1 6 0\n'),
    ('closure_memoria_anidada_valor_celda', r'''
module refs;
fn crear() -> fn() -> i32 {
    let mut n = 0;
    let f = || { n += 1; return n; };
    let outer = || { return f(); };
    return outer;
}
fn main() -> i32 {
    let a = __rt_memoria_viva();
    let c = crear();
    let b = __rt_memoria_viva();
    let r1 = c();
    let r2 = c();
    __rt_memoria_liberar();
    let z = __rt_memoria_viva();
    println("{} {} {} {} {}", a, b, r1, r2, z);
    return 0;
}
''', '0 3 1 2 0\n'),
    ('closure_memoria_anidada_escape', r'''
module refs;
fn crear() -> fn() -> i32 {
    let mut n = 0;
    let outer = || { return || { n += 1; return n; }; };
    return outer();
}
fn main() -> i32 {
    let a = __rt_memoria_viva();
    let c = crear();
    let b = __rt_memoria_viva();
    let r1 = c();
    let r2 = c();
    __rt_memoria_liberar();
    let z = __rt_memoria_viva();
    println("{} {} {} {} {}", a, b, r1, r2, z);
    return 0;
}
''', '0 2 1 2 0\n'),
    ('closure_memoria_struct_bucle', r'''
module refs;
struct Caja { f: fn(i32) -> i32 }
fn main() -> i32 {
    let a = __rt_memoria_viva();
    mut t = 0;
    for i in 0..1000 {
        let c = Caja { f: |x: i32| x + i };
        let g = c.f;
        t += g(1);
    }
    let z = __rt_memoria_viva();
    println("{} {} {}", a, t, z);
    return 0;
}
''', '0 500500 0\n'),
    ('closure_memoria_array_bucle', r'''
module refs;
fn main() -> i32 {
    let a = __rt_memoria_viva();
    mut t = 0;
    for i in 0..1000 {
        let arr = [|x: i32| x + i];
        let g = arr[0];
        t += g(1);
    }
    let z = __rt_memoria_viva();
    println("{} {} {}", a, t, z);
    return 0;
}
''', '0 500500 0\n'),
    ('closure_memoria_struct_escape', r'''
module refs;
struct Caja { f: fn(i32) -> i32 }
fn crear(n: i32) -> Caja {
    return Caja { f: |x: i32| x + n };
}
fn main() -> i32 {
    let a = __rt_memoria_viva();
    let c = crear(10);
    let r1 = c.f(5);
    let r2 = c.f(8);
    let b = __rt_memoria_viva();
    __rt_memoria_liberar();
    let z = __rt_memoria_viva();
    println("{} {} {} {} {}", a, r1, r2, b, z);
    return 0;
}
''', '0 15 18 1 0\n'),
    ('closure_memoria_campo_escape', r'''
module refs;
struct Caja { f: fn(i32) -> i32 }
fn main() -> i32 {
    let a = __rt_memoria_viva();
    mut c = Caja { f: |x: i32| x + 1 };
    if true {
        let n = 10;
        let g = |x: i32| x + n;
        c.f = g;
    }
    let r = c.f(5);
    let b = __rt_memoria_viva();
    __rt_memoria_liberar();
    let z = __rt_memoria_viva();
    println("{} {} {} {}", a, r, b, z);
    return 0;
}
''', '0 15 1 0\n'),
    ('nll_prestamo_caduca', r'''
module refs;
fn main() -> i32 {
    mut v: Vec<i32> = Vec<i32>::nuevo();
    v.push(1);
    let r = &v;
    let n = r;
    v.push(2);
    println("len={}", v.len());
    return 0;
}
''', 'len=2\n'),
    ('nll_doble_mut_sin_uso', r'''
module refs;
fn main() -> i32 {
    mut x = 1;
    let a = &mut x;
    let b = &mut x;
    b += 1;
    println("x={}", x);
    return 0;
}
''', 'x=2\n'),
    ('nll_ultimo_uso_en_bloque_anidado', r'''
module refs;
fn main() -> i32 {
    mut x = 1;
    let r = &mut x;
    if 1 == 1 {
        r += 1;
        x += 10;
    }
    println("x={}", x);
    return 0;
}
''', 'x=12\n'),
    ('nll_compartido_caduca_en_rama', r'''
module refs;
fn main() -> i32 {
    mut x = 1;
    let r = &x;
    if 1 == 1 {
        println("r={}", r);
        x = 5;
    }
    println("x={}", x);
    return 0;
}
''', 'r=1\nx=5\n'),
    ('mut_param_con_referencia', r'''
module refs;
fn ajusta(mut x: i32, m: &mut i32) -> i32 {
    x += 1;
    m += 10;
    return x + m;
}
fn main() -> i32 {
    let a = 5;
    mut b = 1;
    let r = ajusta(a, &mut b);
    println("{} {} {}", a, b, r);
    return 0;
}
''', '5 11 17\n'),
    ('twophase_push_len', r'''
module refs;
fn main() -> i32 {
    mut v: Vec<i32> = Vec<i32>::nuevo();
    v.push(1);
    v.push(v.len());
    println("{}", v.len());
    return 0;
}
''', '2\n'),
    ('ref_local_campo', r'''
module refs;
struct P { x: i32, y: i32 }
fn main() -> i32 {
    mut p = P { x: 1, y: 2 };
    let r = &mut p.x;
    let s = &mut p.y;
    r += 5;
    s += 10;
    let t = r + s;
    let x = p.x;
    let y = p.y;
    println("{} {} {}", x, y, t);
    return 0;
}
''', '6 12 18\n'),
    ('ref_local_indice', r'''
module refs;
fn main() -> i32 {
    mut a = [1, 2, 3];
    let r = &mut a[1];
    r = r * 2;
    let s = &mut a[2];
    s += 20;
    let z = r + s;
    let b = a[1];
    let c = a[2];
    println("{} {} {} {}", a[0], b, c, z);
    return 0;
}
''', '1 4 23 27\n'),
    ('ref_local_indice_dinamico', r'''
module refs;
fn main() -> i32 {
    mut a = [1, 2, 3];
    mut i = 1;
    let r = &mut a[i];
    i = 2;
    r = 9;
    let b = a[1];
    let c = a[2];
    println("{} {} {}", a[0], b, c);
    return 0;
}
''', '1 9 3\n'),
    ('ref_local_proyeccion_anidada', r'''
module refs;
struct Q { x: i32, y: i32 }
struct P { v: [i32; 3], q: Q }
fn main() -> i32 {
    mut p = P { v: [1, 2, 3], q: Q { x: 1, y: 2 } };
    let r = &mut p.v[2];
    let s = &mut p.q.x;
    r += 10;
    s += 20;
    let t = r + s;
    let v = p.v[2];
    let q = p.q.x;
    println("{} {} {}", v, q, t);
    return 0;
}
''', '13 21 34\n'),
    ('ref_local_pasar_arg', r'''
module refs;
struct P { x: i32, y: i32 }
fn inc(v: &mut i32) { v += 1; }
fn main() -> i32 {
    mut p = P { x: 1, y: 2 };
    let r = &mut p.x;
    inc(r);
    inc(r);
    let s = &mut p.y;
    inc(s);
    let x = p.x;
    let y = p.y;
    println("{} {}", x, y);
    return 0;
}
''', '3 3\n'),
    ('args_campos_disjuntos', r'''
module refs;
struct P { x: i32, y: i32 }
fn f(a: &mut i32, b: &mut i32) -> i32 {
    a += b;
    return a;
}
fn main() -> i32 {
    mut p = P { x: 1, y: 2 };
    let z = f(&mut p.x, &mut p.y);
    println("{} {} {}", p.x, p.y, z);
    return 0;
}
''', '3 2 3\n'),
    ('mover_en_brazos_match', r'''
module refs;
use std::vec;
enum E { A, B }
fn main() -> i32 {
    let v = Vec<i32>::nuevo();
    let mut w = Vec<i32>::nuevo();
    match E::A {
        E::A => { let x = v; w.push(x.len()); },
        E::B => { let y = v; w.push(y.len()); },
    }
    w.push(7);
    println("{} {}", w.len(), w[0]);
    return 0;
}
''', '2 0\n'),
    ('mover_y_reasignar_en_bucle', r'''
module refs;
use std::vec;
fn main() -> i32 {
    let mut v = Vec<i32>::nuevo();
    mut i = 0;
    while i < 3 {
        v = Vec<i32>::nuevo();
        v.push(i + 1);
        let w = v;
        i += 1;
    }
    for j in 0..2 {
        v = Vec<i32>::nuevo();
        v.push(j + 1);
        let w = v;
    }
    println("{}", i);
    return 0;
}
''', '3\n'),
    ('ret_ref_fn', r'''
module refs;
fn id(x: &i32) -> &i32 {
    return x;
}
fn main() -> i32 {
    let a = 7;
    let r = id(&a);
    println("{}", r);
    return 0;
}
''', '7\n'),
    ('ret_ref_mut', r'''
module refs;
fn inc_id(x: &mut i32) -> &mut i32 {
    x += 1;
    return x;
}
fn main() -> i32 {
    mut a = 7;
    let r = inc_id(&mut a);
    r += 1;
    println("{}", r);
    return 0;
}
''', '9\n'),
    ('ret_ref_metodo', r'''
module refs;
struct P { x: i32 }
impl P {
    fn get(&self) -> &i32 { return &self.x; }
    fn setv(&mut self) -> &mut i32 { return &mut self.x; }
}
fn main() -> i32 {
    mut p = P { x: 5 };
    let r = p.get();
    println("{}", r);
    let s = p.setv();
    s += 2;
    println("{}", s);
    return 0;
}
''', '5\n7\n'),
    ('ret_ref_metodo_campo', r'''
module refs;
struct P { x: i32, y: i32 }
impl P {
    fn campo(&self) -> &i32 { return &self.x; }
}
fn main() -> i32 {
    let p = P { x: 8, y: 3 };
    let r = p.campo();
    println("{}", r);
    return 0;
}
''', '8\n'),
    ('ret_ref_campo_fn', r'''
module refs;
struct P { x: i32, y: i32 }
fn primero(p: &P) -> &i32 {
    return &p.x;
}
fn main() -> i32 {
    let p = P { x: 3, y: 4 };
    let r = primero(&p);
    println("{}", r);
    return 0;
}
''', '3\n'),
    ('ret_ref_let_anotada', r'''
module refs;
fn id(x: &i32) -> &i32 { return x; }
fn main() -> i32 {
    let a = 11;
    let r: &i32 = id(&a);
    println("{}", r);
    return 0;
}
''', '11\n'),
    ('ret_call_arg_inm', r'''
module refs;
fn id(x: &i32) -> &i32 { return x; }
fn suma(a: &i32, b: &i32) -> i32 { return a + b; }
fn main() -> i32 {
    let a = 3;
    println("{}", suma(id(&a), id(id(&a))));
    return 0;
}
''', '6\n'),
    ('ret_call_arg_mut', r'''
module refs;
fn inc_id(x: &mut i32) -> &mut i32 { x += 1; return x; }
fn inc(m: &mut i32) { m += 1; }
fn main() -> i32 {
    mut a = 1;
    let r = inc_id(inc_id(&mut a));
    r += 1;
    inc(inc_id(&mut a));
    println("{}", a);
    return 0;
}
''', '6\n'),
    ('ret_call_arg_metodo', r'''
module refs;
struct P { x: i32 }
impl P {
    fn get(&self) -> &i32 { return &self.x; }
    fn setv(&mut self) -> &mut i32 { return &mut self.x; }
}
fn suma(a: &i32, b: &i32) -> i32 { return a + b; }
fn inc(m: &mut i32) { m += 1; }
fn main() -> i32 {
    mut p = P { x: 5 };
    inc(p.setv());
    println("{} {}", p.x, suma(p.get(), p.get()));
    return 0;
}
''', '6 12\n'),
    ('ret_call_reenvia', r'''
module refs;
fn id(x: &i32) -> &i32 { return x; }
fn inc_id(x: &mut i32) -> &mut i32 { x += 1; return x; }
fn wrap(x: &i32) -> &i32 { return id(x); }
fn wrap_mut(x: &mut i32) -> &mut i32 { return inc_id(x); }
struct P { x: i32 }
impl P { fn get(&self) -> &i32 { return &self.x; } }
fn wrap_met(p: &P) -> &i32 { return p.get(); }
fn main() -> i32 {
    let a = 9;
    let r = wrap(&a);
    let p = P { x: 12 };
    let q = wrap_met(&p);
    mut b = 1;
    let m = wrap_mut(&mut b);
    m += 1;
    println("{} {} {}", r, q, b);
    return 0;
}
''', '9 12 3\n'),
    ('ret_ref_generico', r'''
module refs;
fn id<T>(x: &T) -> &T { return x; }
fn inc_id<T>(x: &mut T) -> &mut T { return x; }
fn main() -> i32 {
    let a = 7;
    let r = id(&a);
    mut b = 2;
    let m = inc_id(&mut b);
    m += 3;
    println("{} {}", r, b);
    return 0;
}
''', '7 5\n'),
    ('ret_ref_generico_reenvia', r'''
module refs;
fn id<T>(x: &T) -> &T { return x; }
fn wrap<T>(x: &T) -> &T { return id(x); }
fn main() -> i32 {
    let a = 9;
    let r = wrap(&a);
    println("{}", r);
    return 0;
}
''', '9\n'),
    ('ret_ref_generico_mut_reenvia', r'''
module refs;
fn inc<T>(x: &mut T) -> &mut T { x += 1; return x; }
fn wrap<T>(x: &mut T) -> &mut T { return inc(x); }
fn main() -> i32 {
    mut b = 2;
    let m = wrap(&mut b);
    m += 3;
    println("{}", b);
    return 0;
}
''', '6\n'),
]

NEGATIVOS = [
    ('retorno_ref', r'''
module refs;
fn mal(x: &i32, y: &i32) -> &i32 {
    return x;
}
fn main() -> i32 { return 0; }
''', 'no se puede devolver una referencia'),
    ('struct_anidar_ref', r'''
module refs;
struct R { r: &i32 }
struct S { r: R }
fn main() -> i32 { return 0; }
''', 'contiene referencias y no puede anidarse'),
    ('enum_campo_ref', r'''
module refs;
enum E { A(&i32), B }
fn main() -> i32 { return 0; }
''', 'una referencia no puede ser campo'),
    ('closure_mutar_captura_inmutable', r'''
module refs;
fn main() -> i32 {
    let a = 10;
    let f = |x: i32| { a = x; return a; };
    return f(5);
}
''', 'no se puede mutar una variable capturada inmutable'),
    ('closure_mutar_captura_campo_inmutable', r'''
module refs;
struct P { x: i32 }
fn main() -> i32 {
    let p = P { x: 1 };
    let f = || { p.x += 1; };
    f();
    return 0;
}
''', 'no se puede mutar una variable capturada inmutable'),
    ('closure_mut_prestamo_vivo', r'''
module refs;
fn main() -> i32 {
    mut x = 1;
    let inc = || { x += 1; };
    let r = &mut x;
    r += 1;
    inc();
    return 0;
}
''', 'prestamo mutable conflictivo: x'),
    ('closure_tras_prestamo_mut_vivo', r'''
module refs;
fn main() -> i32 {
    mut x = 1;
    let r = &mut x;
    let inc = || { x += 1; };
    inc();
    return r;
}
''', 'prestamo mutable conflictivo: x'),
    ('closure_metodo_mut_prestamo_vivo', r'''
module refs;
struct C { v: i32 }
impl C {
    fn inc(&mut self) -> i32 { self.v += 1; return self.v; }
}
fn main() -> i32 {
    mut c = C { v: 1 };
    let f = || { c.inc(); };
    let r = &mut c;
    r.v += 10;
    f();
    return 0;
}
''', 'prestamo mutable conflictivo: c'),
    ('closure_metodo_mut_inmutable', r'''
module refs;
struct C { v: i32 }
impl C {
    fn inc(&mut self) -> i32 { self.v += 1; return self.v; }
}
fn main() -> i32 {
    let c = C { v: 1 };
    let f = || { c.inc(); };
    f();
    return c.v;
}
''', 'no se puede mutar una variable capturada inmutable: c'),
    ('closure_vec_mut_prestamo_vivo', r'''
module refs;
fn main() -> i32 {
    mut v: Vec<i32> = Vec<i32>::nuevo();
    let f = || { v.push(1); };
    let r = &mut v;
    f();
    return 0;
}
''', 'prestamo mutable conflictivo: v'),
    ('closure_prestar_capturada', r'''
module refs;
fn main() -> i32 {
    mut x = 1;
    let f = || { let r = &mut x; r += 1; };
    f();
    return x;
}
''', 'no se puede prestar una variable capturada en una closure: x'),
    ('closure_arg_ref_capturada', r'''
module refs;
fn inc(m: &mut i32) { m += 1; }
fn main() -> i32 {
    mut x = 1;
    let f = || { inc(&mut x); };
    f();
    return x;
}
''', 'no se puede prestar una variable capturada en una closure: x'),
    ('bucle_closure_prestamo_vivo', r'''
module refs;
fn main() -> i32 {
    mut total = 0;
    for i in 0..3 {
        let f = || { total += i; };
        let r = &mut total;
        r += 1;
        f();
    }
    return total;
}
''', 'prestamo mutable conflictivo: total'),
    ('closure_captura_ref', r'''
module refs;
fn crear(x: &i32) -> fn(i32) -> i32 {
    return |y: i32| y + x;
}
fn main() -> i32 { return 0; }
''', 'no se puede capturar un prestamo en una closure'),
    ('closure_param_ref', r'''
module refs;
fn main() -> i32 {
    let k = 1;
    let f = |x: &i32| x + k;
    return f(1);
}
''', 'una referencia no puede guardarse'),
    ('fn_ref_como_valor', r'''
module refs;
fn inc(m: &mut i32) { m += 1; }
fn main() -> i32 {
    let f = inc;
    return 0;
}
''', 'funcion con referencias no se puede usar como valor'),
    ('mut_inmutable', r'''
module refs;
fn inc(m: &mut i32) { m += 1; }
fn main() -> i32 {
    let x = 1;
    inc(&mut x);
    return 0;
}
''', 'prestamo mutable de variable inmutable'),
    ('imm_a_mut', r'''
module refs;
fn inc(m: &mut i32) { m += 1; }
fn main() -> i32 {
    mut x = 1;
    let r: &i32 = &x;
    inc(r);
    return 0;
}
''', 'esperaba &mut i32, das &i32'),
    ('valor_a_ref', r'''
module refs;
fn inc(m: &mut i32) { m += 1; }
fn main() -> i32 {
    mut x = 1;
    inc(x);
    return 0;
}
''', 'esperaba &mut i32, das i32'),
    ('modificar_ref_inmutable', r'''
module refs;
fn mal(r: &i32) {
    r = 5;
}
fn main() -> i32 { return 0; }
''', 'no se puede modificar a traves de un prestamo inmutable: r'),
    ('anotacion_mutabilidad_mal', r'''
module refs;
fn main() -> i32 {
    mut x = 1;
    let r: &i32 = &mut x;
    return r;
}
''', 'tipo de prestamo no coincide'),
    ('anotacion_tipo_mal', r'''
module refs;
struct P { x: i32 }
fn main() -> i32 {
    mut p = P { x: 1 };
    let m: &mut i32 = &mut p;
    return 0;
}
''', 'let m: anotado &mut i32, recibe &P'),
    ('anotacion_ref_sin_ampersand', r'''
module refs;
fn main() -> i32 {
    let x = 1;
    let r: &i32 = x;
    return 0;
}
''', 'un prestamo se inicializa con &variable'),
    ('prestar_prestamo', r'''
module refs;
fn main() -> i32 {
    let x = 1;
    let r = &x;
    let q = &r;
    return 0;
}
''', 'no se puede prestar un prestamo: r'),
    ('prestamo_temporal', r'''
module refs;
fn main() -> i32 {
    let r = &42;
    return 0;
}
''', 'prestamo solo de una variable local'),
    ('doble_mut_conflicto', r'''
module refs;
fn main() -> i32 {
    mut x = 1;
    let a = &mut x;
    let b = &mut x;
    let y = a;
    return 0;
}
''', 'prestamo mutable conflictivo: x ya esta prestada'),
    ('nll_prestamo_vivo_en_rama', r'''
module refs;
fn main() -> i32 {
    mut x = 1;
    let r = &x;
    if 1 == 1 {
        x = 2;
        println("r={}", r);
    }
    return 0;
}
''', 'no se puede modificar una variable prestada: x'),
    ('nll_mut_vivo_hasta_ultimo_uso', r'''
module refs;
fn main() -> i32 {
    mut x = 1;
    let m = &mut x;
    x = 2;
    let y = m;
    return y;
}
''', 'no se puede modificar una variable prestada: x'),
    ('param_inmutable_no_muta', r'''
module refs;
fn cambia(x: i32) -> i32 {
    x += 1;
    return x;
}
fn main() -> i32 {
    return cambia(1);
}
''', 'variable inmutable: x (usa mut)'),
    ('shared_con_mut_activo', r'''
module refs;
fn main() -> i32 {
    mut x = 1;
    let a = &mut x;
    let b: &i32 = &x;
    let y = a;
    return 0;
}
''', 'prestamo inmutable conflictivo: x tiene prestamo mutable activo'),
    ('conflicto_en_args', r'''
module refs;
fn f(a: &mut i32, b: &i32) -> i32 {
    return b;
}
fn main() -> i32 {
    mut x = 1;
    let y = f(&mut x, &x);
    return y;
}
''', 'prestamo inmutable conflictivo: x tiene prestamo mutable activo'),
    ('conflicto_dos_mut_args', r'''
module refs;
fn f(a: &mut i32, b: &mut i32) -> i32 {
    a += b;
    return a;
}
fn main() -> i32 {
    mut x = 1;
    let y = f(&mut x, &mut x);
    return y;
}
''', 'prestamo mutable conflictivo: x ya esta prestada'),
    ('leer_con_mut_temp_en_args', r'''
module refs;
fn f(a: &mut i32, b: i32) -> i32 {
    a += b;
    return a;
}
fn main() -> i32 {
    mut x = 1;
    let y = f(&mut x, x);
    return y;
}
''', 'no se puede leer una variable con prestamo mutable activo: x'),
    ('ocultar_prestada', r'''
module refs;
fn main() -> i32 {
    let x = 1;
    let r: &i32 = &x;
    if 1 == 1 {
        let x = 2;
        println("{}", x);
    }
    return r;
}
''', 'no se puede ocultar una variable prestada: x'),
    ('ocultar_ref_param', r'''
module refs;
fn f(m: &mut i32) -> i32 {
    if 1 == 1 {
        let m = 5;
        println("{}", m);
    }
    return 0;
}
fn main() -> i32 { return 0; }
''', 'no se puede ocultar una variable prestada: m'),
    ('ocultar_prestada_for', r'''
module refs;
fn main() -> i32 {
    let x = 7;
    let r = &x;
    let mut s = 0;
    for x in 0..3 {
        s += x;
    }
    return r;
}
''', 'no se puede ocultar una variable prestada: x'),
    ('ocultar_prestada_match', r'''
module refs;
fn main() -> i32 {
    let x = 7;
    let r = &x;
    let p = (1, 2);
    match p {
        (x, y) => { println("{} {}", x, y); }
    }
    return r;
}
''', 'no se puede ocultar una variable prestada: x'),
    ('ref_a_void', r'''
module refs;
fn f(x: &void) -> i32 { return 0; }
fn main() -> i32 { return 0; }
''', 'referencia a void no permitida'),
    ('doble_referencia_tipo', r'''
module refs;
fn f(x: & &i32) -> i32 { return 0; }
fn main() -> i32 { return 0; }
''', 'referencia a referencia no soportada'),
    ('linea_retorno_ref', r'''
module refs;
fn mal(x: &i32) -> &i32 {
    let y = 1; return &y;
}
fn main() -> i32 { return 0; }
''', 'linea 4'),
    ('ret_ref_mut_inmutable', r'''
module refs;
fn mal(x: &i32) -> &mut i32 { return x; }
fn main() -> i32 { return 0; }
''', 'devuelve &mut pero el origen x no es &mut'),
    ('ret_ref_prestamo_mut_vivo', r'''
module refs;
fn inc_id(x: &mut i32) -> &mut i32 { x += 1; return x; }
fn main() -> i32 {
    mut a = 7;
    let r = inc_id(&mut a);
    let v = a;
    return v + r;
}
''', 'no se puede leer una variable con prestamo mutable activo: a'),
    ('ret_ref_prestamo_inmutable_conflicto', r'''
module refs;
fn id(x: &i32) -> &i32 { return x; }
fn main() -> i32 {
    mut a = 7;
    let r = id(&a);
    a = 9;
    return r;
}
''', 'no se puede modificar una variable prestada: a'),
    ('ret_call_origen_ajeno', r'''
module refs;
fn id(x: &i32) -> &i32 { return x; }
fn mal(x: &i32) -> &i32 {
    let y = 1;
    let z = &y;
    return id(z);
}
fn main() -> i32 { return 0; }
''', 'no viene de x'),
    ('ret_call_mut_conflicto', r'''
module refs;
fn inc_id(x: &mut i32) -> &mut i32 { x += 1; return x; }
fn f(a: &mut i32, b: &mut i32) -> i32 { a += b; return a; }
fn main() -> i32 {
    mut x = 1;
    return f(inc_id(&mut x), inc_id(&mut x));
}
''', 'prestamo mutable conflictivo: x'),
    ('ret_call_inm_a_mut', r'''
module refs;
fn id(x: &i32) -> &i32 { return x; }
fn inc(m: &mut i32) { m += 1; }
fn main() -> i32 {
    mut x = 1;
    inc(id(&x));
    return x;
}
''', 'esperaba &mut i32, das &i32'),
    ('ret_ref_generico_mut_origen', r'''
module refs;
fn mal<T>(x: &T) -> &mut T { return x; }
fn main() -> i32 {
    let a = 1;
    let r = mal(&a);
    return 0;
}
''', 'devuelve &mut pero el origen x no es &mut'),
]


def probar_gestion_memoria():
    fuente = r'''
module refs;
fn main() -> i32 {
    mut n = 0;
    let f = || { n += 1; };
    f();
    return n;
}
'''
    resultados = []
    try:
        ir = prepara(fuente)
        ssa = a_ssa(ir)
        c_txt = c_de_ir(ir)
        llvm_txt = llvm_de_ir(ir)
        ssa_llvm = llvm_de_ir(ssa)
        comprobaciones = [
            ('C_registro', ('__gen_mem_alloc(sizeof' in c_txt),
             'sin registro de entorno/celda en C'),
            ('C_free', ('free(__gen_mem_ptrs[i]);' in c_txt and 'free(__gen_mem_ptrs);' in c_txt),
             'sin free de asignaciones en C'),
            ('C_free_ptr', ('static void __gen_mem_free_ptr(void* p)' in c_txt
                            and '__gen_mem_free_ptr(' in c_txt),
             'sin liberacion por ambito en C'),
            ('C_atexit', ('atexit(__gen_mem_liberar_todo)' in c_txt),
             'sin limpieza atexit en C'),
            ('C_limpieza_ret', ('__gen_mem_liberar_todo();\n    return' in c_txt),
             'sin liberacion antes de ret de main en C'),
            ('LLVM_registro', ('call ptr @__gen_mem_alloc' in llvm_txt),
             'sin registro de entorno/celda en LLVM'),
            ('LLVM_free', ('call void @free(ptr' in llvm_txt),
             'sin free de asignaciones en LLVM'),
            ('LLVM_free_ptr', ('call void @__gen_mem_free_ptr(ptr' in llvm_txt),
             'sin liberacion por ambito en LLVM'),
            ('LLVM_atexit', ('@atexit(ptr @__gen_mem_liberar_todo)' in llvm_txt),
             'sin limpieza atexit en LLVM'),
            ('LLVM_limpieza_ret', ('call void @__gen_mem_liberar_todo()\n  ret' in llvm_txt),
             'sin liberacion antes de ret de main en LLVM'),
            ('SSA_registro', ('call ptr @__gen_mem_alloc' in ssa_llvm),
             'sin registro de entorno/celda en SSA'),
            ('SSA_free', ('call void @free(ptr' in ssa_llvm),
             'sin free de asignaciones en SSA'),
            ('SSA_free_ptr', ('call void @__gen_mem_free_ptr(ptr' in ssa_llvm),
             'sin liberacion por ambito en SSA'),
            ('SSA_atexit', ('@atexit(ptr @__gen_mem_liberar_todo)' in ssa_llvm),
             'sin limpieza atexit en SSA'),
            ('SSA_limpieza_ret', ('call void @__gen_mem_liberar_todo()\n  ret' in ssa_llvm),
             'sin liberacion antes de ret de main en SSA'),
        ]
        for nombre, ok, detalle in comprobaciones:
            resultados.append((ok, 'memoria_' + nombre, detalle))
    except Exception as e:  # noqa: BLE001
        resultados.append((False, 'memoria_gestion', str(e)[:220]))
    return resultados


NEGATIVOS += [
    ('metodo_mut_sin_mut', r"""
module refs;
struct C { v: i32 }
impl C {
    fn inc(&mut self) -> i32 { self.v += 1; return self.v; }
}
fn main() -> i32 {
    let c = C { v: 7 };
    let r = c.inc();
    return r;
}
""", 'prestamo mutable de variable inmutable: c (usa mut)'),
    ('metodo_mut_con_prestamo', r"""
module refs;
struct C { v: i32 }
impl C {
    fn inc(&mut self) -> i32 { self.v += 1; return self.v; }
}
fn main() -> i32 {
    mut c = C { v: 1 };
    let r = &c;
    c.inc();
    return r.v;
}
""", 'prestamo mutable conflictivo: c'),
    ('metodo_lee_con_mut', r"""
module refs;
struct C { v: i32 }
impl C {
    fn lee(&self) -> i32 { return self.v; }
}
fn main() -> i32 {
    mut c = C { v: 1 };
    let m = &mut c;
    let x = c.lee();
    return m.v + x;
}
""", 'prestamo mutable activo'),
]


NEGATIVOS += [
    ('metodo_alias_self', r"""
module refs;
struct C { v: i32 }
impl C {
    fn f(&mut self, x: &mut i32) -> i32 {
        x += 1;
        self.v += 1;
        return x + self.v;
    }
}
fn main() -> i32 {
    mut c = C { v: 1 };
    return c.f(&mut c.v);
}
""", 'prestamo mutable conflictivo: c'),
    ('move_entre_ramas', r"""
module refs;
fn main() -> i32 {
    mut v: Vec<i32> = Vec<i32>::nuevo();
    v.push(1);
    let moved = v;
    if argv(1) > 0 {
        v = Vec<i32>::nuevo();
    }
    v.push(2);
    return moved.len();
}
""", 'uso despues de mover: v'),
    ('move_match_otra_rama_reasigna', r"""
module refs;
use std::vec;
enum E { A, B }
fn main() -> i32 {
    let mut v = Vec<i32>::nuevo();
    v.push(1);
    match E::A {
        E::A => { let w = v; },
        E::B => { v = Vec<i32>::nuevo(); },
    }
    return v.len();
}
""", 'uso despues de mover: v'),
    ('move_while_siguiente_iteracion', r"""
module refs;
use std::vec;
fn main() -> i32 {
    let v = Vec<i32>::nuevo();
    mut i = 0;
    while i < 2 {
        let w = v;
        i += 1;
    }
    return 0;
}
""", 'uso despues de mover: v'),
    ('move_for_siguiente_iteracion', r"""
module refs;
use std::vec;
fn main() -> i32 {
    let v = Vec<i32>::nuevo();
    for i in 0..2 {
        let w = v;
    }
    return 0;
}
""", 'uso despues de mover: v'),
    ('move_antes_de_bucle_reasigna_en_cuerpo', r"""
module refs;
use std::vec;
fn main() -> i32 {
    let mut v = Vec<i32>::nuevo();
    let w = v;
    while argv(1) > 0 {
        v = Vec<i32>::nuevo();
    }
    return v.len();
}
""", 'uso despues de mover: v'),
    ('move_en_bucle_uso_en_condicion', r"""
module refs;
use std::vec;
fn main() -> i32 {
    let v = Vec<i32>::nuevo();
    while v.len() < 2 {
        let w = v;
    }
    return 0;
}
""", 'uso despues de mover: v'),
    ('doble_await', r"""
module refs;
fn trabajo() -> i32 { return 42; }
fn main() -> i32 {
    let t = spawn trabajo();
    let t2 = t;
    let a = await t;
    let b = await t2;
    return a + b;
}
""", 'uso despues de mover: t'),
    ('memoria_liberar_no_expuesto', r"""
module refs;
fn main() -> i32 {
    __rt_memoria_liberar();
    return 0;
}
""", 'funcion no declarada: __rt_memoria_liberar'),
    ('memoria_viva_no_expuesto', r"""
module refs;
fn main() -> i32 {
    return __rt_memoria_viva();
}
""", 'funcion no declarada: __rt_memoria_viva'),
]


NEGATIVOS += [
    ('campo_mut_inmutable', r"""
module refs;
struct P { x: i32, y: i32 }
fn main() -> i32 {
    let p = P { x: 1, y: 2 };
    let r = &mut p.x;
    r += 1;
    return r;
}
""", 'prestamo mutable de variable inmutable'),
    ('campo_dos_prestamos', r"""
module refs;
struct P { x: i32, y: i32 }
fn main() -> i32 {
    mut p = P { x: 1, y: 2 };
    let r = &mut p.x;
    let s = &p.x;
    return r + s;
}
""", 'conflictivo'),
    ('campo_assign_prestado', r"""
module refs;
struct P { x: i32, y: i32 }
fn main() -> i32 {
    mut p = P { x: 1, y: 2 };
    let r = &p.x;
    p.x = 9;
    return r;
}
""", 'no se puede modificar una variable prestada'),
    ('campo_raiz_conflicto', r"""
module refs;
struct P { x: i32, y: i32 }
fn main() -> i32 {
    mut p = P { x: 1, y: 2 };
    let r = &mut p.x;
    let s = &mut p;
    let z = r + s.x;
    return z;
}
""", 'conflictivo'),
    ('raiz_campo_conflicto', r"""
module refs;
struct P { x: i32, y: i32 }
fn main() -> i32 {
    mut p = P { x: 1, y: 2 };
    let r = &mut p;
    let s = &mut p.x;
    let z = r.x + s;
    return z;
}
""", 'conflictivo'),
    ('indice_dinamico_conflicto', r"""
module refs;
fn main() -> i32 {
    mut a = [1, 2, 3];
    mut i = 1;
    let r = &mut a[i];
    let s = &mut a[1];
    let z = r + s;
    return z;
}
""", 'conflictivo'),
    ('indices_dinamicos_conflicto', r"""
module refs;
fn main() -> i32 {
    mut a = [1, 2, 3];
    mut i = 0;
    mut j = 1;
    let r = &mut a[i];
    let s = &mut a[j];
    let z = r + s;
    return z;
}
""", 'conflictivo'),
    ('indice_raiz_conflicto', r"""
module refs;
fn main() -> i32 {
    mut a = [1, 2, 3];
    let r = &mut a[0];
    let s = &mut a;
    let z = r + s[1];
    return z;
}
""", 'conflictivo'),
    ('indice_assign_prestado', r"""
module refs;
fn main() -> i32 {
    mut a = [1, 2, 3];
    let r = &a[0];
    a[0] = 9;
    return r;
}
""", 'no se puede modificar una variable prestada'),
    ('indice_mut_inmutable', r"""
module refs;
fn main() -> i32 {
    let a = [1, 2, 3];
    let r = &mut a[1];
    r += 1;
    return r;
}
""", 'prestamo mutable de variable inmutable'),
    ('leer_campo_mut_prestado', r"""
module refs;
struct P { x: i32, y: i32 }
fn main() -> i32 {
    mut p = P { x: 1, y: 2 };
    let r = &mut p.x;
    let y = p.x;
    return y + r;
}
""", 'no se puede leer una variable con prestamo mutable activo: p'),
    ('leer_indice_mut_prestado', r"""
module refs;
fn main() -> i32 {
    mut a = [1, 2, 3];
    let r = &mut a[0];
    let y = a[0];
    return y + r;
}
""", 'no se puede leer una variable con prestamo mutable activo: a'),
    ('ref_local_inmutable_campo', r"""
module refs;
struct P { x: i32 }
fn main() -> i32 {
    mut p = P { x: 1 };
    let r = &p.x;
    r = 5;
    return r;
}
""", 'no se puede modificar a traves de un prestamo inmutable: r'),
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
    memoria = probar_gestion_memoria()
    for ok, nombre, detalle in memoria:
        estado = 'OK' if ok else 'FALLA'
        print('[%s] %s: %s' % (estado, nombre, 'gestion verificada' if ok else detalle))
        if not ok:
            fallos.append(nombre)
    total = len(POSITIVOS) + len(NEGATIVOS) + len(memoria)
    print('TOTAL=%d OK=%d FALLA=%d' % (total, total - len(fallos), len(fallos)))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
