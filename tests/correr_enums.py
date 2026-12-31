# -*- coding: utf-8 -*-
"""GENESIS - pruebas de enums generales definidos por el usuario y match exhaustivo.

Cubre declaracion de variantes unitarias, de tupla y de struct, construccion
cualificada `Enum::Variante`, bindings en patrones, match exhaustivo con y sin
comodin, enums anidados en structs/Option/genericos, retorno de enums, acceso a
elementos de tupla `t.0`, destructuring `let (a, b) = t` y en parametros `fn f((a, b): (i32, i32))`, y errores semanticos
explicitos (variante/campo desconocido, aridad, duplicados, patrones de otro
enum, no exhaustivo, recursividad, etc.).
Verifica AST, IR normal, optimizada y SSA, y ejecuta en C, LLVM y SSA+LLVM.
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
from gen_parser import parsear  # noqa: E402
from gen_verificador_ast import verificar_ast  # noqa: E402
from gen_tipos import ErrorTipos, analiza  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_opt import optimiza  # noqa: E402
from gen_ssa import a_ssa  # noqa: E402
from gen_verificador import verificar_ir  # noqa: E402
from gen_c import c_de_ir  # noqa: E402
from gen_llvm import llvm_de_ir  # noqa: E402

from gen_entorno import gcc_path, clang_path, path_de, path_con, entorno_toolchain, flags_libm  # noqa: E402
GCC = gcc_path()
CLANG = clang_path()
PATH_GCC = path_de(GCC)
PATH_CLANG = path_de(CLANG)


PROG_UNITARIOS = '''module t;
enum Color {
    Rojo,
    Verde,
    Azul,
}
fn nombre(c: Color) -> str {
    match c {
        Color::Rojo => return "rojo",
        Color::Verde => return "verde",
        Color::Azul => return "azul",
    }
}
fn main() -> i32 {
    let a = Color::Rojo;
    let b: Color = Color::Verde;
    println("{} {} {}", nombre(a), nombre(b), nombre(Color::Azul));
    match a {
        Color::Rojo => println("r"),
        _ => println("otro"),
    }
    return 0;
}
'''

SALIDA_UNITARIOS = 'rojo verde azul\nr\n'


PROG_DATOS = '''module t;
enum Luz {
    Sol { intensidad: f32 },
    Punto { pos: i32, radio: f32 },
    Apagada,
    Par(i32, str),
}
fn describe(l: Luz) -> i32 {
    match l {
        Luz::Sol { intensidad: i } => { println("sol {}", i); return 1; }
        Luz::Punto { pos: p, radio: r } => { println("punto {} {}", p, r); return 2; }
        Luz::Apagada => return 3,
        Luz::Par(a, b) => { println("par {} {}", a, b); return 4; }
    }
}
fn main() -> i32 {
    println("{}", describe(Luz::Sol { intensidad: 2.5 }));
    println("{}", describe(Luz::Punto { pos: 7, radio: 1.5 }));
    println("{}", describe(Luz::Apagada));
    println("{}", describe(Luz::Par(9, "x")));
    let l: Luz = Luz::Sol { intensidad: 4.0 };
    match l {
        Luz::Sol { intensidad: v } => println("v {}", v),
        _ => println("otro"),
    }
    return 0;
}
'''

SALIDA_DATOS = (
    'sol 2.500000\n1\npunto 7 1.500000\n2\n3\npar 9 x\n4\nv 4.000000\n'
)


PROG_ANIDADO = '''module t;
struct P { x: i32, y: i32 }
enum Evento {
    Nada,
    Mover { p: P },
    Valor(Option<i32>),
    Color(Color),
}
enum Color { Rojo, Verde }
fn identidad<T>(x: T) -> T {
    return x;
}
fn procesa(e: Evento) -> i32 {
    match e {
        Evento::Nada => return 0,
        Evento::Mover { p: q } => return q.x + q.y,
        Evento::Valor(o) => {
            match o {
                Some(v) => return v,
                None => return -1,
            }
        }
        Evento::Color(c) => {
            match c {
                Color::Rojo => return 10,
                Color::Verde => return 20,
            }
        }
    }
}
fn unwrap_luz(o: Option<Evento>) -> i32 {
    match o {
        Some(e) => return procesa(e),
        None => return -2,
    }
}
fn main() -> i32 {
    println("{}", procesa(Evento::Nada));
    println("{}", procesa(Evento::Mover { p: P { x: 3, y: 4 } }));
    println("{}", procesa(Evento::Valor(Some(8))));
    println("{}", procesa(Evento::Valor(None)));
    println("{}", procesa(Evento::Color(Color::Verde)));
    println("{}", procesa(identidad(Evento::Mover { p: P { x: 1, y: 2 } })));
    let oe: Option<Evento> = Some(Evento::Color(Color::Rojo));
    println("{}", unwrap_luz(oe));
    println("{}", unwrap_luz(None));
    return 0;
}
'''

SALIDA_ANIDADO = '0\n7\n8\n-1\n20\n3\n10\n-2\n'


PROG_RETORNO = '''module t;
enum Estado { Listo, Espera(i32) }
fn inicial() -> Estado = Estado::Listo
fn codigo(e: Estado) -> i32 {
    match e {
        Estado::Listo => return 5,
        Estado::Espera(n) => return n,
    }
}
fn main() -> i32 {
    return codigo(inicial());
}
'''


PROG_NIDO = '''module t;
enum Color { Rojo, Verde }
fn clasifica(n: i32) -> Color {
    if n > 0 {
        return Color::Rojo;
    }
    return Color::Verde;
}
fn main() -> i32 {
    let c = clasifica(3);
    match c {
        Color::Rojo => println("pos"),
        Color::Verde => println("neg"),
    }
    let d = clasifica(-1);
    match d {
        Color::Rojo => println("pos"),
        Color::Verde => println("neg"),
    }
    return 0;
}
'''

SALIDA_NIDO = 'pos\nneg\n'


PROG_ENUMS_GENERICOS = '''module t;
enum Resultado<T, E> { Algo(T), Falla(E), Nada }
enum Caja<T> { Vacia, Con { valor: T } }
struct Par<T> { r: Resultado<T, str>, c: Caja<T> }
fn describe<T>(r: Resultado<T, str>) -> i32 {
    match r {
        Resultado::Algo(x) => return 1,
        Resultado::Falla(e) => return 2,
        Resultado::Nada => return 3,
    }
}
fn main() -> i32 {
    let a: Resultado<i32, str> = Resultado::Algo(7);
    let b: Resultado<i32, str> = Resultado::Falla("mal");
    let c: Resultado<f32, str> = Resultado::Nada;
    let d = Resultado<i32, str>::Algo(9);
    let e: Resultado<f64, str> = Resultado::Algo(1.5f64);
    let f: Resultado<str, str> = Resultado::Algo("hola");
    let g = Caja::Con { valor: 4 };
    let h = Caja<i32>::Con { valor: 5 };
    let i = Caja::Con { valor: "x" };
    let p: Par<i32> = Par { r: Resultado::Algo(6), c: Caja::Con { valor: 2 } };
    match a { Resultado::Algo(x) => { println("a {} {}", x, describe(b)); } _ => println("a otro") }
    match c { Resultado::Nada => println("c nada"), _ => println("c otro") }
    match h { Caja::Con { valor: v } => println("h {}", v), _ => println("h vacia") }
    match g { Caja::Con { valor: v } => println("g {}", v), _ => println("g vacia") }
    match i { Caja::Vacia => println("i vacia"), Caja::Con { valor: v } => println("i {}", v) }
    match p.r { Resultado::Algo(v) => println("p.r {}", v), _ => println("p.r otro") }
    match p.c { Caja::Con { valor: v } => println("p.c {}", v), _ => println("p.c vacia") }
    println("{} {} {}", describe(d), describe(e), describe(f));
    return 0;
}
'''

SALIDA_ENUMS_GENERICOS = (
    'a 7 2\nc nada\nh 5\ng 4\ni x\np.r 6\np.c 2\n1 1 1\n'
)


PROG_ENUMS_GENERICOS_RETORNO = '''module t;
enum Caja<T> { V(T), Nada }
enum Resultado<T, E> { Algo(T), Falla(E), Nada }
fn vacia<T>() -> Caja<T> { return Caja::Nada; }
fn vacia_corta<T>(x: T) -> Caja<T> = Caja::Nada
fn fallo<T, E>(e: E) -> Resultado<T, E> { return Resultado::Falla(e); }
fn crear<T>(x: T) -> Caja<T> { return Caja::V(x); }
fn main() -> i32 {
    let a: Caja<i32> = vacia();
    let b: Caja<str> = vacia();
    let c: Caja<f64> = vacia_corta(1.5f64);
    let d = crear("hola");
    let n: Caja<Caja<i32>> = Caja::V(Caja::V(3));
    let r: Resultado<i32, str> = fallo("err");
    match a { Caja::Nada => println("a nada"), Caja::V(v) => println("a {}", v) }
    match b { Caja::Nada => println("b nada"), Caja::V(v) => println("b {}", v) }
    match c { Caja::Nada => println("c nada"), Caja::V(v) => println("c {}", v) }
    match d { Caja::V(v) => println("d {}", v), Caja::Nada => println("d nada") }
    match n {
        Caja::V(inner) => {
            match inner {
                Caja::V(v) => println("n {}", v),
                Caja::Nada => println("n vacia"),
            }
        },
        Caja::Nada => println("n nada"),
    }
    match r {
        Resultado::Algo(v) => println("r {}", v),
        Resultado::Falla(e) => println("r {}", e),
        Resultado::Nada => println("r nada"),
    }
    return 0;
}
'''

SALIDA_ENUMS_GENERICOS_RETORNO = 'a nada\nb nada\nc nada\nd hola\nn 3\nr err\n'


PROG_METODOS_ENUMS_GENERICOS = '''module t;
enum Caja<T> { Vacia, Con(T) }
impl Caja<T> {
    fn valor_o(self, def: T) -> T {
        match self {
            Caja::Vacia => return def,
            Caja::Con(v) => return v,
        }
    }
    fn con(self, x: T) -> Caja<T> {
        return Caja::Con(x);
    }
    fn encadena(self, x: T) -> T {
        return self.con(x).valor_o(self.valor_o(x));
    }
}
enum Resultado<T, E> { Algo(T), Falla(E) }
impl Resultado<T, E> {
    fn es_algo(self) -> bool {
        match self {
            Resultado::Algo(v) => return true,
            Resultado::Falla(e) => return false,
        }
    }
    fn valor_o(self, def: T) -> T {
        match self {
            Resultado::Algo(v) => return v,
            Resultado::Falla(e) => return def,
        }
    }
    fn identidad<U>(self, v: U) -> U = v
    fn aplicar<U>(self, v: U) -> U = self.identidad(v)
}
fn main() -> i32 {
    let a: Caja<i32> = Caja::Con(5);
    let b: Caja<i32> = Caja::Vacia;
    let c: Caja<str> = Caja::Con("hola");
    let d: Caja<str> = Caja::Vacia;
    let g: Caja<f64> = Caja::Con(2.5f64);
    let r: Resultado<i32, str> = Resultado::Algo(4);
    let f: Resultado<i32, str> = Resultado::Falla("x");
    let z = a.encadena(9);
    let w = r.aplicar("ok");
    println("{} {} {} {} {}", a.valor_o(0), b.valor_o(7), z, c.valor_o("v"), d.valor_o("v"));
    println("{} {} {} {} {}", r.es_algo(), f.es_algo(), f.valor_o(6), r.valor_o(0), w);
    match c { Caja::Con(s) => println("{}", s), Caja::Vacia => println("vacia") }
    println("{}", g.valor_o(1.0f64));
    return 0;
}
'''

SALIDA_METODOS_ENUMS_GENERICOS = (
    '5 7 9 hola v\n1 0 6 4 ok\nhola\n2.500000\n'
)


PROG_PATRONES_STRUCT = '''module t;
struct P { x: i32, y: i32, z: str }
struct Caja<T> { a: T, b: i32 }
enum E { Par { x: i32, y: i32 }, U }
fn main() -> i32 {
    let p = P { x: 3, y: 4, z: "k" };
    match p {
        P { x: a, z: s, .. } => println("p {} {}", a, s),
    }
    let q = P { x: 7, y: 8, z: "m" };
    match q {
        P { x, y: b, z } => println("q {} {} {}", x, b, z),
    }
    let c = Caja { a: 9, b: 2 };
    match c {
        Caja { b, .. } => println("c {}", b),
    }
    let e = E::Par { x: 5, y: 6 };
    match e {
        E::Par { x, .. } => println("e {}", x),
        _ => println("e u"),
    }
    let e2 = E::U;
    match e2 {
        E::Par { x, .. } => println("e2 {}", x),
        _ => println("e2 u"),
    }
    return 0;
}
'''

SALIDA_PATRONES_STRUCT = 'p 3 k\nq 7 8 m\nc 2\ne 5\ne2 u\n'


PROG_PATRONES_TUPLAS = '''module t;
struct P { x: i32, y: i32, z: str }
enum E { Par(i32, str, bool), Doble(i32, i32), U }
fn pareja(a: i32, b: str) -> (i32, str) { let t = (a, b); return t; }
fn suma_tupla(p: (i32, i32)) -> i32 { match p { (a, b) => return a + b } }
fn id<T>(x: T) -> T = x
fn main() -> i32 {
    let t = (7, "hola");
    match t { (a, b) => println("t {} {}", a, b) }
    let u = (1, 2, 3);
    match u { (a, ..) => println("u {}", a) }
    let v: (str, i32) = ("z", 10);
    match v { (_, n) => println("v {}", n) }
    let w = pareja(5, "q");
    match w { (n, s) => println("w {} {}", n, s) }
    let anid = ((1, 2), "x");
    match anid { (par, s) => { match par { (a, b) => println("anid {} {} {}", a, b, s) } } }
    let g: (i32, str) = id((8, "g"));
    match g { (a, s) => println("g {} {}", a, s) }
    println("{}", suma_tupla((3, 4)));
    let p = P { x: 3, y: 4, z: "k" };
    match p { P { x, .. } => println("p {}", x) }
    let p2 = P { x: 5, y: 6, z: "m" };
    match p2 { P { y, z, .. } => println("p2 {} {}", y, z) }
    let e = E::Par(4, "x", true);
    match e { E::Par(a, ..) => println("e {}", a), _ => println("e otro") }
    let e2 = E::Doble(9, 8);
    match e2 { E::Doble(a, b) => println("e2 {} {}", a, b), _ => println("e2 otro") }
    let e3 = E::U;
    match e3 { E::Par(a, ..) => println("e3 {}", a), _ => println("e3 otro") }
    return 0;
}
'''

SALIDA_PATRONES_TUPLAS = (
    't 7 hola\nu 1\nv 10\nw 5 q\nanid 1 2 x\ng 8 g\n7\n'
    'p 3\np2 6 m\ne 4\ne2 9 8\ne3 otro\n'
)


PROG_PATRONES_BORDES = '''module t;
struct P { x: i32, y: i32 }
struct S { t: (i32, str) }
enum E { Par(i32, str, bool), S { x: i32, y: i32 }, U }
fn par(a: i32, b: str) -> (i32, str) = (a, b)
fn main() -> i32 {
    let x = 100;
    let p = P { x: 7, y: 8 };
    match p { P { .. } => println("p vacio") }
    match P { x: 1, y: 2 } { P { y, .. } => println("p tmp {}", y) }
    match p { P { x, .. } => println("p shadow {}", x) }
    println("x {}", x);
    let t = (1, "a", true);
    match t { (..) => println("t cualquiera") }
    let tupla17 = (1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17);
    match tupla17 { (a, ..) => println("t17 {}", a) }
    match par(5, "q") { (n, s) => println("par {} {}", n, s) }
    let e = E::Par(2, "y", false);
    match e { E::Par(..) => println("epar"), _ => println("e otro") }
    let e2 = E::S { x: 3, y: 4 };
    match e2 { E::S { .. } => println("es"), _ => println("e otro") }
    let s = S { t: (7, "z") };
    match s { S { t, .. } => { match t { (a, b) => println("s {} {}", a, b) } } }
    let o: Option<(i32, str)> = Some((9, "o"));
    match o {
        Some(v) => { match v { (a, b) => println("o {} {}", a, b) } },
        None => println("o none"),
    }
    return 0;
}
'''

SALIDA_PATRONES_BORDES = (
    'p vacio\np tmp 2\np shadow 7\nx 100\nt cualquiera\nt17 1\n'
    'par 5 q\nepar\nes\ns 7 z\no 9 o\n'
)


PROG_PATRONES_ANIDADOS = '''module t;
struct P { x: i32, y: (str, bool) }
struct Q { z: i32, t: P }
enum E { Par(P, (i32, i32)), Con { p: P, t: (i32, str) }, U }
fn main() -> i32 {
    let p = P { x: 3, y: ("k", true) };
    match p { P { x, y: (s, b), .. } => println("p {} {} {}", x, s, b) }
    let t = ((1, 2), Q { z: 9, t: P { x: 4, y: ("z", false) } });
    match t {
        ((a, b), Q { z, t: P { x, y: (s, _) }, .. }) => println("t {} {} {} {} {}", a, b, z, x, s),
    }
    let o: Option<(i32, str)> = Some((6, "o"));
    match o { Some((a, b)) => println("o {} {}", a, b), None => println("o n") }
    let r: Result<(i32, i32), str> = Ok((7, 8));
    match r { Ok((a, b)) => println("r {} {}", a, b), Err(e) => println("r {}", e) }
    let e = E::Par(P { x: 5, y: ("q", true) }, (10, 11));
    match e {
        E::Par(P { x, y: (s, _), .. }, (a, b)) => println("e {} {} {} {}", x, s, a, b),
        _ => println("e u"),
    }
    let ec = E::Con { p: P { x: 12, y: ("w", false) }, t: (13, "v") };
    match ec {
        E::Con { p: P { x, .. }, t: (n, s) } => println("ec {} {} {}", x, n, s),
        _ => println("ec u"),
    }
    let su = E::U;
    match su {
        E::Par(P { x, .. }, _) => println("su {}", x),
        E::Con { p: P { .. }, .. } => println("su con"),
        E::U => println("su u"),
    }
    return 0;
}
'''

SALIDA_PATRONES_ANIDADOS = (
    'p 3 k 1\nt 1 2 9 4 z\no 6 o\nr 7 8\ne 5 q 10 11\nec 12 13 v\nsu u\n'
)

PROG_PATRONES_ANIDADOS_MIXTOS = '''module t;
enum I { U, V(i32), W { x: i32, y: i32 } }
enum A { P(I), Q { i: I, t: (i32, I) } }
enum G<T> { C(T), N }
fn f(a: A) -> i32 {
    match a {
        A::P(I::U) => return 0,
        A::P(I::V(v)) => return v,
        A::P(I::W { x, .. }) => return x,
        A::Q { i: I::U, t: (n, I::U) } => return n,
        A::Q { i: I::U, t: (n, I::V(v)) } => return n + v,
        A::Q { i: I::U, t: (n, I::W { x, .. }) } => return n + x,
        A::Q { i: I::V(v), .. } => return v,
        A::Q { i: I::W { x, .. }, .. } => return x,
    }
}
fn main() -> i32 {
    println("{} {} {} {}", f(A::P(I::U)), f(A::P(I::W { x: 1, y: 2 })),
            f(A::Q { i: I::U, t: (3, I::V(4)) }),
            f(A::Q { i: I::W { x: 5, y: 6 }, t: (7, I::U) }));
    let g: G<A> = G::C(A::Q { i: I::U, t: (8, I::V(9)) });
    match g {
        G::C(A::Q { i: I::U, t: (n, I::V(v)) }) => println("g {} {}", n, v),
        G::C(_) => println("g otro"),
        G::N => println("g n"),
    }
    match g {
        G::C(A::Q { i: I::U, .. }) => println("g2 u"),
        G::C(A::Q { i: I::V(v), .. }) => println("g2 v {}", v),
        G::C(A::P(I::W { y, .. })) => println("g2 w {}", y),
        G::C(_) => println("g2 otro"),
        G::N => println("g2 n"),
    }
    return 0;
}
'''

SALIDA_PATRONES_ANIDADOS_MIXTOS = '0 1 7 5\ng 8 9\ng2 u\n'

PROG_PATRONES_VARIANTES_CONTENEDORES = '''module t;
enum E { A(i32), B { x: i32, y: i32 }, U }
struct S { e: E, n: i32 }
struct C { o: Option<E>, r: Result<E, i32> }
fn main() -> i32 {
    let s = S { e: E::B { x: 1, y: 2 }, n: 3 };
    match s {
        S { e: E::B { x, .. }, n } => println("s {} {}", x, n),
        _ => println("s otro"),
    }
    let t: (E, Option<E>) = (E::A(4), Some(E::U));
    match t {
        (E::A(v), Some(E::U)) => println("t {} u", v),
        _ => println("t otro"),
    }
    let o: Option<E> = Some(E::A(5));
    match o {
        Some(E::A(v)) => println("o {}", v),
        Some(E::B { x, .. }) => println("o b {}", x),
        Some(E::U) => println("o u"),
        None => println("o none"),
    }
    let r: Result<E, E> = Ok(E::B { x: 6, y: 7 });
    match r {
        Ok(E::B { y, .. }) => println("r ok {}", y),
        Ok(E::A(v)) => println("r a {}", v),
        Ok(E::U) => println("r u"),
        Err(E::A(v)) => println("r err a {}", v),
        Err(E::B { .. }) => println("r err b"),
        Err(E::U) => println("r err u"),
    }
    let r2: Result<E, E> = Err(E::A(8));
    match r2 {
        Ok(_) => println("r2 ok"),
        Err(E::A(v)) => println("r2 err {}", v),
        Err(_) => println("r2 err otro"),
    }
    let c = C { o: Some(E::B { x: 9, y: 10 }), r: Err(11) };
    match c {
        C { o: Some(E::B { y, .. }), r: Err(v) } => println("c {} {}", y, v),
        _ => println("c otro"),
    }
    return 0;
}
'''

SALIDA_PATRONES_VARIANTES_CONTENEDORES = (
    's 1 3\nt 4 u\no 5\nr ok 7\nr2 err 8\nc 10 11\n'
)


PROG_PATRONES_VARIANTES_ANIDADAS = '''module t;
struct Q { y: i32, z: i32 }
struct P { q: Q, n: i32 }
struct Cont { nombre: str, opt: Option<i32> }
enum Caja { Nada, Con(i32), Par(i32, str) }
enum E {
    Uno,
    Par((i32, i32), i32),
    Con { c: Caja, t: (i32, str) },
}
enum Res<T> { OkT(T), ErrT }
fn main() -> i32 {
    let e = E::Par((1, 2), 3);
    match e {
        E::Par((a, b), c) => println("par {} {} {}", a, b, c),
        _ => println("par otro"),
    }
    let p = P { q: Q { y: 8, z: 9 }, n: 1 };
    match p { P { q: Q { y, .. }, .. } => println("p {}", y) }
    let e2 = E::Con { c: Caja::Con(7), t: (4, "x") };
    match e2 {
        E::Con { c: Caja::Con(v), t: (n, s) } => println("con {} {} {}", v, n, s),
        E::Con { c: Caja::Nada, t: (n, _) } => println("con nada {}", n),
        E::Con { c: Caja::Par(x, s), .. } => println("con par {} {}", x, s),
        E::Par(_, _) => println("par2"),
        E::Uno => println("uno"),
    }
    let e3 = E::Con { c: Caja::Par(11, "k"), t: (12, "m") };
    match e3 {
        E::Con { c: Caja::Con(v), .. } => println("mal {}", v),
        E::Con { c: Caja::Par(x, s), .. } => println("bien {} {}", x, s),
        _ => println("otro"),
    }
    let o: Option<Caja> = Some(Caja::Con(9));
    match o {
        Some(Caja::Con(x)) => println("some con {}", x),
        Some(Caja::Nada) => println("some nada"),
        Some(Caja::Par(a, s)) => println("some par {} {}", a, s),
        None => println("none"),
    }
    let o2: Option<Caja> = Some(Caja::Par(5, "q"));
    match o2 {
        Some(Caja::Con(x)) => println("o2 mal {}", x),
        Some(Caja::Par(a, s)) => println("o2 par {} {}", a, s),
        _ => println("o2 otro"),
    }
    let oo: Option<Option<i32>> = Some(None);
    match oo {
        Some(None) => println("oo none"),
        Some(Some(v)) => println("oo some {}", v),
        None => println("oo outer none"),
    }
    let r: Result<i32, Caja> = Err(Caja::Par(3, "e"));
    match r {
        Err(Caja::Con(x)) => println("r mal {}", x),
        Err(Caja::Par(a, s)) => println("r par {} {}", a, s),
        Err(Caja::Nada) => println("r nada"),
        Ok(v) => println("r ok {}", v),
    }
    let cont = Cont { nombre: "n", opt: Some(4) };
    match cont {
        Cont { opt: Some(v), .. } => println("cont {}", v),
        Cont { opt: None, .. } => println("cont none"),
    }
    let t: (Caja, i32) = (Caja::Con(3), 4);
    match t {
        (Caja::Con(x), y) => println("t {} {}", x, y),
        (Caja::Par(a, s), y) => println("t par {} {} {}", a, s, y),
        _ => println("t otro"),
    }
    let tpar: (Caja, i32) = (Caja::Par(6, "w"), 7);
    match tpar {
        (Caja::Con(x), y) => println("t2 mal {}", x),
        (Caja::Par(a, s), y) => println("t2 par {} {} {}", a, s, y),
        _ => println("t2 otro"),
    }
    let g: Res<Caja> = Res::OkT(Caja::Con(5));
    match g {
        Res::OkT(Caja::Con(x)) => println("g con {}", x),
        Res::OkT(Caja::Par(x, s)) => println("g par {} {}", x, s),
        Res::OkT(Caja::Nada) => println("g nada"),
        Res::ErrT => println("g err"),
    }
    return 0;
}
'''

SALIDA_PATRONES_VARIANTES_ANIDADAS = (
    'par 1 2 3\np 8\ncon 7 4 x\nbien 11 k\nsome con 9\n'
    'o2 par 5 q\noo none\nr par 3 e\ncont 4\nt 3 4\n'
    't2 par 6 w 7\ng con 5\n'
)

PROG_PATRONES_COMODIN_VARIANTE = '''module t;
struct S { o: Option<i32>, n: i32 }
enum E { Par(Option<i32>, Result<i32, str>) }
fn main() -> i32 {
    let s1 = S { o: Some(3), n: 1 };
    match s1 {
        S { o: Some(_), n } => println("s some {}", n),
        S { o: None, n } => println("s none {}", n),
    }
    let s2 = S { o: None, n: 2 };
    match s2 {
        S { o: Some(_), n } => println("s2 mal {}", n),
        S { o: None, n } => println("s2 none {}", n),
    }
    let e1 = E::Par(Some(4), Err("x"));
    match e1 {
        E::Par(Some(_), Err(_)) => println("e some err"),
        E::Par(Some(_), Ok(v)) => println("e some ok {}", v),
        E::Par(None, Err(_)) => println("e none err"),
        E::Par(None, Ok(v)) => println("e none ok {}", v),
    }
    let e2 = E::Par(None, Ok(5));
    match e2 {
        E::Par(Some(_), Err(_)) => println("e2 mal"),
        E::Par(Some(_), Ok(v)) => println("e2 mal2 {}", v),
        E::Par(None, Err(_)) => println("e2 mal3"),
        E::Par(None, Ok(v)) => println("e2 none ok {}", v),
    }
    let t1: (Option<i32>, Option<i32>) = (Some(6), None);
    match t1 {
        (Some(_), None) => println("t some none"),
        (Some(_), Some(v)) => println("t some some {}", v),
        (None, _) => println("t none"),
    }
    let t2: (Option<i32>, Option<i32>) = (None, Some(7));
    match t2 {
        (Some(_), None) => println("t2 mal"),
        (Some(_), Some(v)) => println("t2 mal2 {}", v),
        (None, _) => println("t2 none"),
    }
    return 0;
}
'''

SALIDA_PATRONES_COMODIN_VARIANTE = (
    's some 1\ns2 none 2\ne some err\ne2 none ok 5\n'
    't some none\nt2 none\n'
)


PROG_TEMPORALES_TN = '''module t;
fn suma(t17: i32, t2: i32) -> i32 {
    let t1 = t17 + t2;
    let t16 = t1 * 2;
    return t16 + t17;
}
fn main() -> i32 {
    let t17 = 5;
    let t2 = 3;
    let t16 = 1;
    let t1 = suma(t17, t2);
    let a = t1 + 1;
    let b = a + 2;
    let c = b + 3;
    let d = c + 4;
    let e = d + 5;
    let f = e + 6;
    let g = f + 7;
    let h = g + 8;
    let i = h + 9;
    let j = i + 10;
    let k = j + 11;
    let l = k + 12;
    let m = l + 13;
    let n = m + 14;
    let o = n + 15;
    let p = o + 16;
    println("{} {} {} {} {} {}", t17, t2, t16, t1, p, t16);
    return p + t16;
}
'''

SALIDA_TEMPORALES_TN = '5 3 1 21 157 1\n'


PROG_TEMPORALES_BACKEND = '''module t;
fn doble(x: i32) -> i32 = x * 2
fn main() -> i32 {
    let t2 = 3;
    let g1 = 4;
    let fc1 = 3.5f32;
    let __gen_call1 = 5;
    let a = [10, 20, 30];
    mut i = 1;
    let g = |x: i32| x + t2;
    let y: i32 = fc1 as i32;
    let z = g(g1);
    println("{} {} {} {} {}", t2, g1, y, z, a[i] + __gen_call1);
    return 0;
}
'''

SALIDA_TEMPORALES_BACKEND = '3 4 3 7 25\n'


PROG_TUPLAS_ACCESO_DESTRUCT = '''module t;
fn par(a: i32, b: str) -> (i32, str) { return (a, b); }
fn main() -> i32 {
    let t = (3, "hola");
    println("{} {}", t.0, t.1);
    let (a, b) = t;
    println("{} {}", a, b);
    let (x, _) = par(7, "z");
    println("{}", x);
    let ((p, q), s) = ((1, 2), "n");
    println("{} {} {}", p, q, s);
    let (primero, ..) = (4, 5, 6);
    println("{}", primero);
    let u: (i32, str) = par(8, "k");
    let (m, n): (i32, str) = u;
    println("{} {}", m, n);
    let mut v = (10, 20);
    v.0 = 11;
    let (v0, v1) = v;
    println("{} {}", v0, v1);
    let mut (ma, mb) = (1, 2);
    ma = ma + 10;
    mb += 1;
    println("{} {}", ma, mb);
    println("{}", (9, "tmp").0);
    println("{}", ((1, 2), "x").0.1);
    return 0;
}
'''

SALIDA_TUPLAS_ACCESO_DESTRUCT = (
    '3 hola\n3 hola\n7\n1 2 n\n4\n8 k\n11 20\n11 3\n9\n2\n'
)


PROG_PARAMETROS_TUPLA = '''module t;
enum Caja<T> { V(T) }
impl Caja<T> {
    fn suma(self, (a, b): (i32, i32)) -> i32 = a + b
}
fn suma((a, b): (i32, i32)) -> i32 = a + b
fn anidado(((a, b), c): ((i32, i32), i32)) -> i32 { return a + b + c; }
fn ignora((_, x): (i32, i32)) -> i32 = x
fn intercambia((a, b): (str, i32)) -> (i32, str) { return (b, a); }
fn primero<T>((a, _): (T, T)) -> T = a
fn main() -> i32 {
    println("{}", suma((3, 4)));
    println("{}", anidado(((1, 2), 5)));
    println("{}", ignora((9, 7)));
    let (n, s) = intercambia(("k", 8));
    println("{} {}", n, s);
    let c: Caja<i32> = Caja::V(1);
    println("{}", c.suma((10, 20)));
    println("{}", primero((6, 7)));
    return 0;
}
'''

SALIDA_PARAMETROS_TUPLA = '7\n8\n7\n8 k\n30\n6\n'


NEGATIVOS = [
    ('enum vacio',
     '''module t;
enum Vacio {}
fn main() -> i32 { return 0; }
''', 'enum Vacio no tiene variantes'),
    ('variante duplicada en declaracion',
     '''module t;
enum Color { Rojo, Rojo }
fn main() -> i32 { return 0; }
''', 'enum Color: variante duplicada Rojo'),
    ('campo duplicado en declaracion',
     '''module t;
enum Luz { Sol { intensidad: f32, intensidad: i32 } }
fn main() -> i32 { return 0; }
''', 'enum Luz::Sol: campo duplicado intensidad'),
    ('enum con struct mismo nombre',
     '''module t;
enum Color { Rojo }
struct Color { x: i32 }
fn main() -> i32 { return 0; }
''', 'struct duplicado: Color'),
    ('enum con enum mismo nombre',
     '''module t;
enum Color { Rojo }
enum Color { Verde }
fn main() -> i32 { return 0; }
''', 'enum duplicado: Color'),
    ('campo void en enum',
     '''module t;
enum Mal { X(void) }
fn main() -> i32 { return 0; }
''', 'enum Mal::X no admite void como campo'),
    ('tipo desconocido en campo de enum',
     '''module t;
enum Mal { X(Nope) }
fn main() -> i32 { return 0; }
''', 'enum Mal::X: tipo desconocido Nope'),
    ('enum recursivo directo',
     '''module t;
enum Nodo { Hoja, Rama(Nodo) }
fn main() -> i32 { return 0; }
''', 'enum recursivo sin indireccion: Nodo'),
    ('enum recursivo mutuo con struct',
     '''module t;
struct Caja { n: Nodo }
enum Nodo { Hoja, Rama(Caja) }
fn main() -> i32 { return 0; }
''', 'recursivo sin indireccion'),
    ('constructor enum desconocido',
     '''module t;
fn main() -> i32 {
    let x = Otra::Sol { intensidad: 1.0 };
    return 0;
}
''', 'enum desconocido: Otra'),
    ('constructor variante inexistente',
     '''module t;
enum Luz { Sol { intensidad: f32 }, Punto }
fn main() -> i32 {
    let x = Luz::Inexistente;
    return 0;
}
''', 'Luz no tiene la variante Inexistente'),
    ('constructor campo desconocido',
     '''module t;
enum Luz { Sol { intensidad: f32 } }
fn main() -> i32 {
    let x = Luz::Sol { otra: 1.0 };
    return 0;
}
''', 'Luz::Sol no tiene el campo otra'),
    ('constructor campo faltante',
     '''module t;
enum Luz { Punto { pos: i32, radio: f32 } }
fn main() -> i32 {
    let x = Luz::Punto { pos: 1 };
    return 0;
}
''', 'falta el campo radio en Luz::Punto'),
    ('constructor campo repetido',
     '''module t;
enum Luz { Sol { intensidad: f32 } }
fn main() -> i32 {
    let x = Luz::Sol { intensidad: 1.0, intensidad: 2.0 };
    return 0;
}
''', 'campo intensidad repetido en Luz::Sol'),
    ('constructor campo tipo incorrecto',
     '''module t;
enum Luz { Sol { intensidad: f32 } }
fn main() -> i32 {
    let x = Luz::Sol { intensidad: 3 };
    return 0;
}
''', 'Luz::Sol.intensidad es f32, das i32'),
    ('constructor tupla aridad incorrecta',
     '''module t;
enum Luz { Par(i32, i32) }
fn main() -> i32 {
    let x = Luz::Par(1);
    return 0;
}
''', 'Luz::Par espera 2 argumentos, le das 1'),
    ('constructor struct con parentesis',
     '''module t;
enum Luz { Sol { intensidad: f32 } }
fn main() -> i32 {
    let x = Luz::Sol(1.0);
    return 0;
}
''', 'Luz::Sol se construye con { campo: valor }'),
    ('constructor tupla con llaves',
     '''module t;
enum Luz { Par(i32, i32) }
fn main() -> i32 {
    let x = Luz::Par { a: 1, b: 2 };
    return 0;
}
''', 'Luz::Par usa argumentos posicionales, no campos con nombre'),
    ('constructor unitario con argumentos',
     '''module t;
enum Luz { Apagada }
fn main() -> i32 {
    let x = Luz::Apagada(1);
    return 0;
}
''', 'Luz::Apagada espera 0 argumentos, le das 1'),
    ('let con enum incorrecto',
     '''module t;
enum Luz { Sol }
enum Color { Rojo }
fn main() -> i32 {
    let x: Color = Luz::Sol;
    return 0;
}
''', 'let x: anotado Color, recibe Luz'),
    ('argumento enum incorrecto',
     '''module t;
enum Luz { Sol }
enum Color { Rojo }
fn usa(l: Luz) -> i32 { return 0; }
fn main() -> i32 {
    return usa(Color::Rojo);
}
''', 'usa arg 1: esperaba Luz, das Color'),
    ('operacion con enum',
     '''module t;
enum Luz { Sol }
fn main() -> i32 {
    let l = Luz::Sol;
    let x = l + 1;
    return 0;
}
''', 'operacion + entre Luz y i32'),
    ('match enum no exhaustivo',
     '''module t;
enum Luz { Sol, Punto }
fn main() -> i32 {
    let l = Luz::Sol;
    match l {
        Luz::Sol => println("sol"),
    }
    return 0;
}
''', 'match no exhaustivo sobre Luz: falta Punto'),
    ('match enum vacio no exhaustivo',
     '''module t;
enum Luz { Sol, Punto }
fn main() -> i32 {
    let l = Luz::Sol;
    match l {
    }
    return 0;
}
''', 'match no exhaustivo sobre Luz: falta Sol, Punto'),
    ('match variante duplicada',
     '''module t;
enum Luz { Sol, Punto }
fn main() -> i32 {
    let l = Luz::Sol;
    match l {
        Luz::Sol => println("a"),
        Luz::Sol => println("b"),
        Luz::Punto => println("c"),
    }
    return 0;
}
''', 'patron Sol duplicado en match'),
    ('match variante inexistente',
     '''module t;
enum Luz { Sol }
fn main() -> i32 {
    let l = Luz::Sol;
    match l {
        Luz::Fantasma => println("x"),
        Luz::Sol => println("sol"),
    }
    return 0;
}
''', 'Luz no tiene la variante Fantasma'),
    ('match patron de otro enum',
     '''module t;
enum Luz { Sol }
enum Color { Rojo }
fn main() -> i32 {
    let l = Luz::Sol;
    match l {
        Color::Rojo => println("r"),
        Luz::Sol => println("sol"),
    }
    return 0;
}
''', 'patron Color::Rojo no corresponde a Luz'),
    ('match patron de enum desconocido',
     '''module t;
enum Luz { Sol }
fn main() -> i32 {
    let l = Luz::Sol;
    match l {
        Otro::X => println("r"),
        Luz::Sol => println("sol"),
    }
    return 0;
}
''', 'enum desconocido en patron: Otro'),
    ('match tupla aridad incorrecta',
     '''module t;
enum Luz { Par(i32, i32) }
fn main() -> i32 {
    let l = Luz::Par(1, 2);
    match l {
        Luz::Par(a) => println("{}", a),
    }
    return 0;
}
''', 'patron Luz::Par espera 2 variables, le das 1'),
    ('match tupla usa llaves',
     '''module t;
enum Luz { Par(i32, i32) }
fn main() -> i32 {
    let l = Luz::Par(1, 2);
    match l {
        Luz::Par { a: x } => println("{}", x),
    }
    return 0;
}
''', 'el patron Luz::Par usa argumentos posicionales'),
    ('match struct usa parentesis',
     '''module t;
enum Luz { Sol { intensidad: f32 } }
fn main() -> i32 {
    let l = Luz::Sol { intensidad: 1.0 };
    match l {
        Luz::Sol(x) => println("{}", x),
    }
    return 0;
}
''', 'el patron Luz::Sol usa { campo: variable }'),
    ('match campo desconocido en patron',
     '''module t;
enum Luz { Sol { intensidad: f32 } }
fn main() -> i32 {
    let l = Luz::Sol { intensidad: 1.0 };
    match l {
        Luz::Sol { otra: x } => println("{}", x),
    }
    return 0;
}
''', 'Luz::Sol no tiene el campo otra'),
    ('match campo faltante en patron',
     '''module t;
enum Luz { Punto { pos: i32, radio: f32 } }
fn main() -> i32 {
    let l = Luz::Punto { pos: 1, radio: 2.0 };
    match l {
        Luz::Punto { pos: p } => println("{}", p),
    }
    return 0;
}
''', 'falta el campo radio en patron Luz::Punto'),
    ('match campo duplicado en patron',
     '''module t;
enum Luz { Sol { intensidad: f32 } }
fn main() -> i32 {
    let l = Luz::Sol { intensidad: 1.0 };
    match l {
        Luz::Sol { intensidad: x, intensidad: y } => println("{}", x),
    }
    return 0;
}
''', 'campo intensidad duplicado en patron Luz::Sol'),
    ('match unitario con variables',
     '''module t;
enum Luz { Apagada }
fn main() -> i32 {
    let l = Luz::Apagada;
    match l {
        Luz::Apagada(x) => println("{}", x),
    }
    return 0;
}
''', 'el patron Luz::Apagada no liga variables'),
    ('match unitario con parentesis vacios',
     '''module t;
enum Luz { Apagada }
fn main() -> i32 {
    let l = Luz::Apagada;
    match l {
        Luz::Apagada() => println("apagada"),
    }
    return 0;
}
''', 'el patron Luz::Apagada no usa argumentos posicionales'),
    ('match unitario con ..',
     '''module t;
enum Luz { Apagada }
fn main() -> i32 {
    let l = Luz::Apagada;
    match l {
        Luz::Apagada(..) => println("apagada"),
    }
    return 0;
}
''', 'el patron Luz::Apagada no usa argumentos posicionales'),
    ('match rama tras comodin',
     '''module t;
enum Luz { Sol, Punto }
fn main() -> i32 {
    let l = Luz::Sol;
    match l {
        _ => println("otro"),
        Luz::Sol => println("sol"),
    }
    return 0;
}
''', 'rama despues del comodin _ en match'),
    ('match enum con patron literal',
     '''module t;
enum Luz { Sol }
fn main() -> i32 {
    let l = Luz::Sol;
    match l {
        Sol => println("sol"),
    }
    return 0;
}
''', 'no corresponde a Luz'),
    ('match patron de variante en i32',
     '''module t;
enum Luz { Sol }
fn main() -> i32 {
    let x = 1;
    match x {
        Luz::Sol => println("sol"),
        _ => println("otro"),
    }
    return 0;
}
''', 'patron de variante no corresponde a i32'),
    ('match Option con patron de enum',
     '''module t;
enum Luz { Sol }
fn main() -> i32 {
    let o: Option<i32> = Some(1);
    match o {
        Luz::Sol => println("sol"),
        None => println("none"),
    }
    return 0;
}
''', 'no corresponde a Option<i32>'),
    ('enum generico sin argumentos',
     '''module t;
enum Caja<T> { V(T) }
fn main() -> i32 {
    let x: Caja = 1;
    return 0;
}
''', 'Caja necesita argumentos de tipo'),
    ('enum generico aridad incorrecta',
     '''module t;
enum Caja<T> { V(T) }
fn main() -> i32 {
    let x: Caja<i32, str> = Caja::V(1);
    return 0;
}
''', 'Caja necesita 1 argumentos de tipo, le das 2'),
    ('enum generico parametro duplicado',
     '''module t;
enum Caja<T, T> { V(T) }
fn main() -> i32 { return 0; }
''', 'enum Caja: parametro de tipo duplicado'),
    ('enum generico sin inferir unit',
     '''module t;
enum Caja<T> { V(T), Nada }
fn main() -> i32 {
    let x = Caja::Nada;
    return 0;
}
''', 'Caja::Nada: no se puede inferir el generico T'),
    ('enum generico inferencia incoherente',
     '''module t;
enum Caja<T> { V(T, T) }
fn main() -> i32 {
    let x = Caja::V(1, true);
    return 0;
}
''', 'no cuadra'),
    ('enum generico recursivo plantilla',
     '''module t;
enum Lista<T> { Hoja, Nodo(T, Lista<T>) }
fn main() -> i32 { return 0; }
''', 'enum recursivo sin indireccion: Lista'),
    ('enum generico recursivo instancia',
     '''module t;
enum R<T> { X(R<i32>) }
fn main() -> i32 { return 0; }
''', 'enum recursivo sin indireccion: R'),
    ('enum generico argumento incorrecto',
     '''module t;
enum Resultado<T, E> { Algo(T), Falla(E) }
fn main() -> i32 {
    let x = Resultado<i32, str>::Algo(true);
    return 0;
}
''', 'Resultado<i32, str>::Algo arg 1: esperaba i32, das bool'),
    ('enum generico campo incorrecto',
     '''module t;
enum Caja<T> { Con { valor: T } }
fn main() -> i32 {
    let x = Caja<i32>::Con { valor: true };
    return 0;
}
''', 'Caja<i32>::Con.valor es i32, das bool'),
    ('enum generico no exhaustivo',
     '''module t;
enum R<T> { A(T), B }
fn main() -> i32 {
    let x: R<i32> = R::A(1);
    match x { R::A(v) => return v, }
    return 0;
}
''', 'match no exhaustivo sobre R<i32>: falta B'),
    ('enum generico funcion sin contexto',
     '''module t;
enum Caja<T> { V(T), Nada }
fn vacia<T>() -> Caja<T> { return Caja::Nada; }
fn main() -> i32 {
    let a = vacia();
    return 0;
}
''', 'vacia: no se puede inferir el generico T'),
    ('enum generico conflicto retorno',
     '''module t;
enum Caja<T> { V(T), Nada }
fn crear<T>(x: T) -> Caja<T> { return Caja::V(x); }
fn main() -> i32 {
    let a: Caja<str> = crear(7);
    return 0;
}
''', 'no cuadra'),
    ('impl generico sobre tipo concreto',
     '''module t;
enum Color { Rojo }
impl Color<T> { fn x(self) -> i32 = 0 }
fn main() -> i32 { return 0; }
''', 'Color no es un enum o struct generico'),
    ('impl sin parametros en enum generico',
     '''module t;
enum Caja<T> { V(T) }
impl Caja { fn x(self) -> i32 = 0 }
fn main() -> i32 { return 0; }
''', 'impl Caja necesita 1 parametros de tipo, le das 0'),
    ('impl generico parametro duplicado',
     '''module t;
enum Caja<T> { V(T) }
impl Caja<T, T> { fn x(self) -> i32 = 0 }
fn main() -> i32 { return 0; }
''', 'impl Caja: parametro de tipo duplicado'),
    ('metodo generico duplica parametro impl',
     '''module t;
enum Caja<T> { V(T) }
impl Caja<T> { fn f<T>(self, x: T) -> T = x }
fn main() -> i32 { return 0; }
''', 'impl Caja.f: parametro de tipo duplicado T'),
    ('metodo generico parametro duplicado',
     '''module t;
enum Caja<T> { V(T) }
impl Caja<T> { fn f<U, U>(self, x: U) -> U = x }
fn main() -> i32 { return 0; }
''', 'impl Caja.f: parametro de tipo duplicado U'),
    ('metodo inexistente en enum generico',
     '''module t;
enum Caja<T> { V(T) }
impl Caja<T> { fn valor(self) -> i32 = 1 }
fn main() -> i32 {
    let c: Caja<i32> = Caja::V(1);
    return c.otro();
}
''', 'Caja<i32> no tiene el metodo otro'),
    ('metodo generico de enum como valor',
     '''module t;
enum Caja<T> { V(T) }
impl Caja<T> { fn valor(self) -> i32 = 1 }
fn main() -> i32 {
    let c: Caja<i32> = Caja::V(1);
    let f = c.valor;
    return f();
}
''', 'metodo generico como valor no soportado: Caja<i32>.valor'),
    ('parametro tupla no corresponde',
     '''module t;
fn f((a, b): i32) -> i32 = a
fn main() -> i32 { return 0; }
''', 'patron de tupla no corresponde a i32'),
    ('parametro tupla faltan variables',
     '''module t;
fn f((a, b): (i32, i32, i32)) -> i32 = a
fn main() -> i32 { return 0; }
''', 'falta el elemento 3 en patron de tupla'),
    ('parametro tupla sobran variables',
     '''module t;
fn f((a, b, c): (i32, i32)) -> i32 = a
fn main() -> i32 { return 0; }
''', 'patron de tupla espera 2 variables, le das 3'),
    ('parametro tupla variable duplicada',
     '''module t;
fn f((a, a): (i32, i32)) -> i32 = a
fn main() -> i32 { return 0; }
''', 'ya declarado: a'),
    ('parametro tupla choca con parametro',
     '''module t;
fn f(a: i32, (a, b): (i32, i32)) -> i32 = a
fn main() -> i32 { return 0; }
''', 'ya declarado: a'),
    ('parametro tupla refutable',
     '''module t;
enum E { V(i32), N }
fn f((E::V(x), b): (E, i32)) -> i32 = x
fn main() -> i32 { return 0; }
''', 'patron refutable no permitido en parametro'),
    ('patron struct incompleto sin ..',
     '''module t;
struct P { x: i32, y: i32 }
fn main() -> i32 {
    let p = P { x: 1, y: 2 };
    match p { P { x: a } => println("{}", a) }
    return 0;
}
''', 'falta el campo y en patron P'),
    ('patron struct campo desconocido',
     '''module t;
struct P { x: i32 }
fn main() -> i32 {
    let p = P { x: 1 };
    match p { P { x: a, z: b, .. } => println("{}", a) }
    return 0;
}
''', 'P no tiene el campo z'),
    ('patron struct de otro tipo',
     '''module t;
struct P { x: i32 }
struct Q { y: i32 }
fn main() -> i32 {
    let p = P { x: 1 };
    match p { Q { y: a, .. } => println("{}", a) }
    return 0;
}
''', 'patron de struct Q no corresponde a P'),
    ('patron struct campo duplicado',
     '''module t;
struct P { x: i32 }
fn main() -> i32 {
    let p = P { x: 1 };
    match p { P { x: a, x: b, .. } => println("{}", a) }
    return 0;
}
''', 'campo x duplicado en patron P'),
    ('patron struct rama extra',
     '''module t;
struct P { x: i32 }
fn main() -> i32 {
    let p = P { x: 1 };
    match p { P { x: a, .. } => println("{}", a), _ => println("x") }
    return 0;
}
''', 'rama despues de patron exhaustivo en match'),
    ('patron enum .. campo desconocido',
     '''module t;
enum E { A { x: i32 } }
fn main() -> i32 {
    let e = E::A { x: 1 };
    match e { E::A { z, .. } => println("{}", z) }
    return 0;
}
''', 'E::A no tiene el campo z'),
    ('patron tupla aridad excesiva',
     '''module t;
fn main() -> i32 {
    let t = (1, 2);
    match t { (a, b, c) => println("{}", a) }
    return 0;
}
''', 'patron de tupla espera 2 variables, le das 3'),
    ('patron tupla incompleto sin ..',
     '''module t;
fn main() -> i32 {
    let t = (1, 2);
    match t { (a) => println("{}", a) }
    return 0;
}
''', 'falta el elemento 2 en patron de tupla'),
    ('patron tupla sobre struct',
     '''module t;
struct P { x: i32 }
fn main() -> i32 {
    let p = P { x: 1 };
    match p { (a, b) => println("{}", a) }
    return 0;
}
''', 'patron de tupla no corresponde a P'),
    ('patron struct sobre tupla',
     '''module t;
struct P { x: i32 }
fn main() -> i32 {
    let t = (1, 2);
    match t { P { x, .. } => println("{}", x) }
    return 0;
}
''', 'patron de struct P no corresponde a (i32, i32)'),
    ('tupla elemento tipo incorrecto',
     '''module t;
fn main() -> i32 {
    let t: (i32, str) = (1, 2);
    return 0;
}
''', 'tupla elemento 2: esperaba str, das i32'),
    ('tupla aridad anotacion incorrecta',
     '''module t;
fn main() -> i32 {
    let t: (i32, str) = (1,);
    return 0;
}
''', 'tupla espera 2 elementos, das 1'),
    ('patron tupla variable duplicada',
     '''module t;
fn main() -> i32 {
    let t = (1, 2);
    match t { (a, a) => println("{}", a) }
    return 0;
}
''', 'ya declarado: a'),
    ('patron struct variable duplicada',
     '''module t;
struct P { x: i32, y: i32 }
fn main() -> i32 {
    let p = P { x: 1, y: 2 };
    match p { P { x: a, y: a } => println("{}", a) }
    return 0;
}
''', 'ya declarado: a'),
    ('patron tupla vacio',
     '''module t;
fn main() -> i32 {
    let t = (1, 2);
    match t { () => println("x") }
    return 0;
}
''', 'falta el elemento 1 en patron de tupla'),
    ('patron variante tupla .. exceso',
     '''module t;
enum E { Par(i32, str, bool), U }
fn main() -> i32 {
    let e = E::Par(1, "x", true);
    match e { E::Par(a, b, c, d, ..) => println("{}", a), _ => println("u") }
    return 0;
}
''', 'patron E::Par espera 3 variables, le das 4'),
    ('match tupla sin brazos',
     '''module t;
fn main() -> i32 {
    let t = (1, 2);
    match t { }
    return 0;
}
''', 'match sobre (i32, i32) requiere comodin _ o patron de tupla'),
    ('match struct sin brazos',
     '''module t;
struct P { x: i32 }
fn main() -> i32 {
    let p = P { x: 1 };
    match p { }
    return 0;
}
''', 'match sobre P requiere comodin _ o patron de struct'),
    ('subpatron struct tipo incorrecto',
     '''module t;
struct P { x: (i32, str) }
struct Q { y: i32 }
fn main() -> i32 {
    let p = P { x: (1, "a") };
    match p { P { x: Q { y, .. }, .. } => println("{}", y) }
    return 0;
}
''', 'patron de struct Q no corresponde a (i32, str)'),
    ('subpatron tupla incompleto',
     '''module t;
struct P { x: (i32, str) }
fn main() -> i32 {
    let p = P { x: (1, "a") };
    match p { P { x: (a), .. } => println("{}", a) }
    return 0;
}
''', 'falta el elemento 2 en patron de tupla'),
    ('subpatron struct campo faltante',
     '''module t;
struct P { x: i32, y: i32 }
struct Q { p: P, z: i32 }
fn main() -> i32 {
    let q = Q { p: P { x: 1, y: 2 }, z: 3 };
    match q { Q { p: P { x }, .. } => println("{}", x) }
    return 0;
}
''', 'falta el campo y en patron P'),
    ('subpatron tupla sobre i32',
     '''module t;
struct R { v: i32 }
fn main() -> i32 {
    let r = R { v: 1 };
    match r { R { v: (a, b), .. } => println("{}", a) }
    return 0;
}
''', 'patron de tupla no corresponde a i32'),
    ('subpatron struct sobre i32',
     '''module t;
struct P { x: i32 }
fn main() -> i32 {
    let t = (1, 2);
    match t { (P { x, .. }, b) => println("{}", x) }
    return 0;
}
''', 'patron de struct P no corresponde a i32'),
    ('subpatron variable duplicada',
     '''module t;
struct P { x: (i32, str) }
fn main() -> i32 {
    let p = P { x: (1, "a") };
    match p { P { x: (a, a), .. } => println("{}", a) }
    return 0;
}
''', 'ya declarado: a'),
    ('destructuring tupla demasiadas variables',
     '''module t;
fn main() -> i32 {
    let (a, b) = (1, 2, 3);
    return 0;
}
''', 'falta el elemento 3 en patron de tupla'),
    ('destructuring tupla faltan variables',
     '''module t;
fn main() -> i32 {
    let (a, b, c) = (1, 2);
    return 0;
}
''', 'patron de tupla espera 2 variables, le das 3'),
    ('destructuring tupla sobre no tupla',
     '''module t;
fn main() -> i32 {
    let (a, b) = 5;
    return 0;
}
''', 'patron de tupla no corresponde a i32'),
    ('destructuring tupla variable duplicada',
     '''module t;
fn main() -> i32 {
    let (a, a) = (1, 2);
    return 0;
}
''', 'ya declarado: a'),
    ('destructuring tupla anotacion incorrecta',
     '''module t;
fn main() -> i32 {
    let (a, b): (i32, str) = (1, 2);
    return 0;
}
''', 'tupla elemento 2: esperaba str, das i32'),
    ('destructuring tupla tipo de elemento',
     '''module t;
fn main() -> i32 {
    let (a, b) = (1, "x");
    return a + b;
}
''', 'operacion + entre i32 y str'),
    ('campo tupla fuera de rango',
     '''module t;
fn main() -> i32 {
    let t = (1, 2);
    return t.2;
}
''', 'no tiene el campo _2'),
    ('campo numerico sobre no tupla',
     '''module t;
fn main() -> i32 {
    let x = 5;
    return x.0;
}
''', 'no es struct'),
    ('patron variante anidada tipo incorrecto',
     '''module t;
enum F { A(i32) }
enum E { Par(Option<i32>, i32) }
fn main() -> i32 {
    let e = E::Par(Some(1), 2);
    match e { E::Par(F::A(x), c) => println("{} {}", x, c), _ => println("otro") }
    return 0;
}
''', 'patron F::A no corresponde a Option<i32>'),
    ('patron variante anidada inexistente',
     '''module t;
enum Caja { Nada, Con(i32) }
enum E { Par(Caja) }
fn main() -> i32 {
    let e = E::Par(Caja::Con(1));
    match e { E::Par(Caja::Fantasma(x)) => println("{}", x), _ => println("otro") }
    return 0;
}
''', 'Caja no tiene la variante Fantasma'),
    ('patron struct anidado campo desconocido',
     '''module t;
struct Q { y: i32 }
struct P { q: Q }
fn main() -> i32 {
    let p = P { q: Q { y: 1 } };
    match p { P { q: Q { y: a, w: b }, .. } => println("{} {}", a, b) }
    return 0;
}
''', 'Q no tiene el campo w'),
    ('patron tupla anidado aridad excesiva',
     '''module t;
enum E { Par((i32, i32), i32) }
fn main() -> i32 {
    let e = E::Par((1, 2), 3);
    match e { E::Par((a, b, c), d) => println("{} {} {}", a, b, c), _ => println("otro") }
    return 0;
}
''', 'patron de tupla espera 2 variables, le das 3'),
    ('patron Option anidado sobre i32',
     '''module t;
struct Q { y: i32 }
fn main() -> i32 {
    let q = Q { y: 1 };
    match q { Q { y: Some(x) } => println("{}", x) }
    return 0;
}
''', 'patron Some no corresponde a i32'),
    ('patron variante anidada variable duplicada',
     '''module t;
enum E { Par((i32, i32), i32) }
fn main() -> i32 {
    let e = E::Par((1, 2), 3);
    match e { E::Par((a, b), a) => println("{} {}", a, b), _ => println("otro") }
    return 0;
}
''', 'ya declarado: a'),
    ('patron refutable anidado en let',
     '''module t;
enum E { A(i32), B }
fn main() -> i32 {
    let (E::A(x), y) = (E::A(1), 2);
    return y + x;
}
''', 'patron refutable no permitido en let'),
    ('match variante anidada no exhaustivo',
     '''module t;
enum A { X, Y }
enum E { Par(A), Otro }
fn main() -> i32 {
    let e = E::Par(A::X);
    match e {
        E::Par(A::X) => println("x"),
        E::Otro => println("o"),
    }
    return 0;
}
''', 'match no exhaustivo sobre E'),
    ('match struct con Option anidada no exhaustivo',
     '''module t;
struct S { o: Option<i32> }
fn main() -> i32 {
    let s = S { o: Some(1) };
    match s { S { o: Some(x) } => println("{}", x) }
    return 0;
}
''', 'match no exhaustivo sobre S'),
    ('struct con variante anidada campo desconocido',
     '''module t;
enum E { B { x: i32, y: i32 } }
struct S { e: E }
fn main() -> i32 {
    let s = S { e: E::B { x: 1, y: 2 } };
    match s { S { e: E::B { x, z, .. } } => println("{} {}", x, z) }
    return 0;
}
''', 'E::B no tiene el campo z'),
    ('tupla con variante de otro enum',
     '''module t;
enum A { X(i32) }
enum B { Y(i32) }
fn main() -> i32 {
    let t = (A::X(1), 2);
    match t { (B::Y(x), n) => println("{} {}", x, n) }
    return 0;
}
''', 'patron B::Y no corresponde a A'),
    ('Option con variante de otro enum',
     '''module t;
enum A { X(i32) }
enum B { Y(i32) }
fn main() -> i32 {
    let o: Option<A> = Some(A::X(1));
    match o { Some(B::Y(x)) => println("{}", x), None => println("n") }
    return 0;
}
''', 'patron B::Y no corresponde a A'),
    ('match Result con variante anidada no exhaustivo',
     '''module t;
enum A { X, Y }
fn main() -> i32 {
    let r: Result<A, i32> = Ok(A::X);
    match r {
        Ok(A::X) => println("x"),
        Err(e) => println("e {}", e),
    }
    return 0;
}
''', 'match no exhaustivo sobre Result'),
    ('patron variante anidada posicion incorrecta',
     '''module t;
enum E { Par(i32, (i32, i32)) }
fn main() -> i32 {
    let e = E::Par(1, (2, 3));
    match e { E::Par((a, b), c) => println("{} {} {}", a, b, c), _ => println("otro") }
    return 0;
}
''', 'patron de tupla no corresponde a i32'),
    ('match tupla con comodin en Some no exhaustivo',
     '''module t;
fn main() -> i32 {
    let t: (Option<i32>, Option<i32>) = (Some(1), None);
    match t { (Some(_), None) => println("some none") }
    return 0;
}
''', 'match no exhaustivo sobre'),
    ('match struct con comodin en Some no exhaustivo',
     '''module t;
struct S { o: Option<i32>, n: i32 }
fn main() -> i32 {
    let s = S { o: Some(1), n: 2 };
    match s { S { o: Some(_), n } => println("{}", n) }
    return 0;
}
''', 'match no exhaustivo sobre S'),
]

NEGATIVOS_SINTAXIS = [
    ('patron tupla .. no ultimo',
     '''module t;
fn main() -> i32 {
    let t = (1, 2);
    match t { (.., a) => println("{}", a) }
    return 0;
}
''', '.. debe ser el ultimo elemento del patron'),
    ('patron variante tupla .. no ultimo',
     '''module t;
enum E { Par(i32, i32) }
fn main() -> i32 {
    let e = E::Par(1, 2);
    match e { E::Par(.., a) => println("{}", a), _ => println("x") }
    return 0;
}
''', '.. debe ser el ultimo campo del patron'),
    ('destructuring tupla .. no ultimo',
     '''module t;
fn main() -> i32 {
    let (a, .., b) = (1, 2, 3);
    return a + b;
}
''', '.. debe ser el ultimo elemento del patron'),
]


def prepara(texto):
    ast = parsear(texto)
    diags = verificar_ast(ast)
    if diags:
        raise RuntimeError('AST invalido: %s' % diags[0])
    analiza(ast)
    diags = verificar_ast(ast)
    if diags:
        raise RuntimeError('AST post-semantica invalido: %s' % diags[0])
    ir = a_ir(ast)
    return ast, ir


def ejecuta(compilador, ruta_path, codigo, extension):
    d = tempfile.mkdtemp(prefix='genesis_enums_')
    try:
        fuente = os.path.join(d, 'p' + extension)
        exe = os.path.join(d, 'p.exe')
        with open(fuente, 'w', encoding='utf-8') as f:
            f.write(codigo)
        env = dict(os.environ)
        env['PATH'] = ruta_path + os.pathsep + env.get('PATH', '')
        r = subprocess.run([compilador, fuente, '-o', exe] + flags_libm(),
                           capture_output=True, text=True, env=env)
        if r.returncode != 0:
            return None, 'compilacion: ' + ((r.stderr or r.stdout or '')[:300])
        r = subprocess.run([exe], capture_output=True, text=True)
        salida = ((r.stdout or '') + (r.stderr or '')).replace('\r\n', '\n')
        return r.returncode, salida
    finally:
        shutil.rmtree(d, ignore_errors=True)


def probar_triple(texto, rc_esperado, salida_esperada=''):
    fallos = []
    try:
        _, ir = prepara(texto)
    except Exception as e:
        return ['analisis/IR: %s' % e]
    for nombre, ds in (('IR', verificar_ir(ir)),
                       ('IR optimizada', verificar_ir(optimiza(ir))),
                       ('IR SSA', verificar_ir(a_ssa(ir), exigir_ssa=True))):
        if ds:
            fallos.append('%s invalida: %s' % (nombre, ds[0]))
    vias = [
        ('C', GCC, PATH_GCC, '.c', lambda: c_de_ir(ir)),
        ('LLVM', CLANG, PATH_CLANG, '.ll', lambda: llvm_de_ir(ir)),
        ('SSA+LLVM', CLANG, PATH_CLANG, '.ll', lambda: llvm_de_ir(a_ssa(ir))),
    ]
    for nombre, compilador, ruta_path, ext, genera in vias:
        try:
            codigo = genera()
        except Exception as e:
            fallos.append('%s generacion: %s' % (nombre, e))
            continue
        rc, salida = ejecuta(compilador, ruta_path, codigo, ext)
        if rc is None:
            fallos.append('%s %s' % (nombre, salida))
        elif rc != rc_esperado:
            fallos.append('%s devolvio %s, esperaba %s' % (nombre, rc, rc_esperado))
        elif salida != salida_esperada:
            fallos.append('%s salida %r, esperaba %r' % (nombre, salida, salida_esperada))
    return fallos


def espera_error(texto, fragmento):
    try:
        ast = parsear(texto)
        analiza(ast)
        a_ir(ast)
    except ErrorTipos as e:
        if fragmento not in str(e):
            return ['mensaje %r no contiene %r' % (str(e), fragmento)]
        if e.linea is None or e.columna is None:
            return ['error sin linea/columna: %s' % e]
        return []
    except Exception as e:
        return ['excepcion inesperada: %s' % e]
    return ['debia fallar (%s) y no fallo' % fragmento]


def espera_syntax_error(texto, fragmento):
    try:
        parsear(texto)
    except SyntaxError as e:
        if fragmento not in str(e):
            return ['mensaje %r no contiene %r' % (str(e), fragmento)]
        return []
    except Exception as e:
        return ['excepcion inesperada: %s' % e]
    return ['debia fallar al parsear (%s) y no fallo' % fragmento]


def main():
    pruebas = []

    _, ir_datos = prepara(PROG_DATOS)
    pruebas.append(('IR struct de enum', 'struct Luz {' in ir_datos and 'tag: i32' in ir_datos,
                    'struct Luz con tag en IR'))
    pruebas.append(('IR campos de variantes',
                    'v0_intensidad' in ir_datos and 'v1_pos' in ir_datos
                    and 'v1_radio' in ir_datos and 'v3_0' in ir_datos,
                    'campos IR por variante'))
    pruebas.append(('ejecucion unitarios',
                    not probar_triple(PROG_UNITARIOS, 0, SALIDA_UNITARIOS),
                    'C/LLVM/SSA enums unitarios y match'))
    pruebas.append(('ejecucion datos y bindings',
                    not probar_triple(PROG_DATOS, 0, SALIDA_DATOS),
                    'C/LLVM/SSA variantes struct/tupla/unit'))
    pruebas.append(('ejecucion anidados y genericos',
                    not probar_triple(PROG_ANIDADO, 0, SALIDA_ANIDADO),
                    'C/LLVM/SSA enums en struct/Option/genericos'))
    pruebas.append(('retorno de enum', not probar_triple(PROG_RETORNO, 5),
                    'C/LLVM/SSA codigo 5'))
    pruebas.append(('ejecucion enum por ramas',
                    not probar_triple(PROG_NIDO, 0, SALIDA_NIDO),
                    'C/LLVM/SSA retorno enum en if'))
    _, ir_gen = prepara(PROG_ENUMS_GENERICOS)
    pruebas.append(('IR enums genericos especializados',
                    'struct Resultado__i32__str {' in ir_gen
                    and 'struct Caja__i32 {' in ir_gen
                    and 'struct Par__i32 {' in ir_gen
                    and '$T' not in ir_gen,
                    'instancias genericas sin marcadores en IR'))
    pruebas.append(('ejecucion enums genericos',
                    not probar_triple(PROG_ENUMS_GENERICOS, 0, SALIDA_ENUMS_GENERICOS),
                    'C/LLVM/SSA enums genericos'))
    _, ir_ret = prepara(PROG_ENUMS_GENERICOS_RETORNO)
    pruebas.append(('IR enums genericos por retorno',
                    'struct Caja__f64 {' in ir_ret
                    and 'struct Resultado__i32__str {' in ir_ret
                    and 'struct Caja__Caja__i32 {' in ir_ret
                    and 'fn vacia__i32(' in ir_ret
                    and 'fn vacia__str(' in ir_ret
                    and '$T' not in ir_ret,
                    'monomorfiza vacia<T>, fallo<T,E>, crear<T> y Caja<Caja<i32>>'))
    pruebas.append(('ejecucion enums genericos por retorno',
                    not probar_triple(PROG_ENUMS_GENERICOS_RETORNO, 0,
                                      SALIDA_ENUMS_GENERICOS_RETORNO),
                    'C/LLVM/SSA devuelven Caja<T>/Resultado<T,E> sin argumentos'))
    _, ir_met = prepara(PROG_METODOS_ENUMS_GENERICOS)
    pruebas.append(('IR metodos de enums genericos especializados',
                    'fn Caja_valor_o__str(' in ir_met
                    and 'fn Caja_valor_o__f64(' in ir_met
                    and 'fn Caja_con__i32(' in ir_met
                    and 'fn Caja_encadena__i32(' in ir_met
                    and 'fn Resultado_es_algo__i32_str(' in ir_met
                    and 'fn Resultado_valor_o__i32_str(' in ir_met
                    and 'fn Resultado_identidad__i32_str_str(' in ir_met
                    and 'fn Resultado_aplicar__i32_str_str(' in ir_met
                    and ir_met.count('fn Caja_valor_o__i32(') == 1
                    and 'fn Caja_valor_o(' not in ir_met
                    and '$T' not in ir_met,
                    'monomorfiza metodos por tipo de enum sin plantilla ni marcadores'))
    pruebas.append(('ejecucion metodos de enums genericos',
                    not probar_triple(PROG_METODOS_ENUMS_GENERICOS, 0,
                                      SALIDA_METODOS_ENUMS_GENERICOS),
                    'C/LLVM/SSA metodos de enums genericos, encadenados y con genericos propios'))
    pruebas.append(('ejecucion patrones struct y ..',
                    not probar_triple(PROG_PATRONES_STRUCT, 0, SALIDA_PATRONES_STRUCT),
                    'C/LLVM/SSA patrones struct y ..'))
    _, ir_tup = prepara(PROG_PATRONES_TUPLAS)
    pruebas.append(('IR patrones tupla y struct',
                    'struct __tupla2__i32__str {' in ir_tup
                    and 'struct __tupla3__i32__i32__i32 {' in ir_tup
                    and 'struct __tupla2__str__i32 {' in ir_tup
                    and '$T' not in ir_tup,
                    'tuplas monomorfizadas como structs internos'))
    pruebas.append(('ejecucion patrones tupla, struct y ..',
                    not probar_triple(PROG_PATRONES_TUPLAS, 0, SALIDA_PATRONES_TUPLAS),
                    'C/LLVM/SSA tuplas, structs, .. y variantes de tupla con ..'))
    _, ir_bordes = prepara(PROG_PATRONES_BORDES)
    pruebas.append(('IR tuplas bajo demanda y anidadas',
                    'struct __tupla17__' in ir_bordes
                    and 'struct S { t: __tupla2__i32__str }' in ir_bordes
                    and '$T' not in ir_bordes,
                    'plantilla __tupla17 bajo demanda y tupla en struct'))
    pruebas.append(('ejecucion patrones bordes',
                    not probar_triple(PROG_PATRONES_BORDES, 0, SALIDA_PATRONES_BORDES),
                    'C/LLVM/SSA temporales, .. solo, `..`, tupla 17, campos tupla, Option<tupla> y shadowing'))
    _, ir_anid = prepara(PROG_PATRONES_ANIDADOS)
    pruebas.append(('IR patrones anidados exhaustivos',
                    'struct P {' in ir_anid and 'struct Q {' in ir_anid
                    and '__tupla2__str__bool' in ir_anid
                    and 'Option__' in ir_anid and 'Result__' in ir_anid
                    and '$T' not in ir_anid,
                    'subpatrones anidados sin marcadores en IR'))
    pruebas.append(('ejecucion patrones anidados exhaustivos',
                    not probar_triple(PROG_PATRONES_ANIDADOS, 0,
                                      SALIDA_PATRONES_ANIDADOS),
                    'C/LLVM/SSA structs y tuplas anidados exhaustivos'))
    pruebas.append(('ejecucion patrones anidados mixtos',
                    not probar_triple(PROG_PATRONES_ANIDADOS_MIXTOS, 0,
                                      SALIDA_PATRONES_ANIDADOS_MIXTOS),
                    'C/LLVM/SSA variantes tupla/struct y genericos anidados'))
    pruebas.append(('ejecucion variantes anidadas en contenedores',
                    not probar_triple(PROG_PATRONES_VARIANTES_CONTENEDORES, 0,
                                      SALIDA_PATRONES_VARIANTES_CONTENEDORES),
                    'C/LLVM/SSA variantes en struct, tupla, Option y Result'))

    _, ir_var = prepara(PROG_PATRONES_VARIANTES_ANIDADAS)
    pruebas.append(('IR patrones de variante anidados',
                    'struct Caja {' in ir_var and 'struct E {' in ir_var
                    and 'struct Res__Caja {' in ir_var and '$T' not in ir_var,
                    'variantes anidadas y enum generico especializado en IR'))
    pruebas.append(('ejecucion patrones de variante anidados',
                    not probar_triple(PROG_PATRONES_VARIANTES_ANIDADAS, 0,
                                      SALIDA_PATRONES_VARIANTES_ANIDADAS),
                    'C/LLVM/SSA variantes en structs, tuplas, Option/Result y fallthrough'))
    pruebas.append(('ejecucion comodin en variantes anidadas',
                    not probar_triple(PROG_PATRONES_COMODIN_VARIANTE, 0,
                                      SALIDA_PATRONES_COMODIN_VARIANTE),
                    'C/LLVM/SSA Some(_)/Ok(_)/Err(_) anidados y exhaustividad'))
    _, ir_tn = prepara(PROG_TEMPORALES_TN)
    fallos_tn = probar_triple(PROG_TEMPORALES_TN, 158, SALIDA_TEMPORALES_TN)
    pruebas.append(('regresion variables tN sin choque con temporales',
                    'slot i32 %t17' in ir_tn
                    and not re.search(r'^\s*%t17\s*=', ir_tn, re.M)
                    and not fallos_tn,
                    'C/LLVM/SSA con t1/t2/t16/t17: %s' % (fallos_tn[:2],)))
    fallos_tb = probar_triple(PROG_TEMPORALES_BACKEND, 0, SALIDA_TEMPORALES_BACKEND)
    pruebas.append(('regresion temporales IR/C/LLVM sin choque',
                    not fallos_tb,
                    'C/LLVM/SSA con t2/g1/fc1/__gen_call1: %s' % (fallos_tb[:2],)))
    _, ir_acc = prepara(PROG_TUPLAS_ACCESO_DESTRUCT)
    pruebas.append(('IR acceso y destructuring de tuplas',
                    'getfield %' in ir_acc and ', _0' in ir_acc
                    and ', _1' in ir_acc and 'struct __tupla3__i32__i32__i32 {' in ir_acc
                    and '$T' not in ir_acc,
                    'getfield de elementos y slots de destructuring'))
    pruebas.append(('ejecucion acceso y destructuring de tuplas',
                    not probar_triple(PROG_TUPLAS_ACCESO_DESTRUCT, 0,
                                      SALIDA_TUPLAS_ACCESO_DESTRUCT),
                    'C/LLVM/SSA t.0, t.1, cadenas, mutacion y let (a, b)'))
    pruebas.append(('ejecucion destructuring en parametros',
                    not probar_triple(PROG_PARAMETROS_TUPLA, 0,
                                      SALIDA_PARAMETROS_TUPLA),
                    'C/LLVM/SSA parametros (a, b), anidados, _ y genericos'))

    for nombre, texto, fragmento in NEGATIVOS:
        pruebas.append(('error ' + nombre, not espera_error(texto, fragmento), fragmento))
    for nombre, texto, fragmento in NEGATIVOS_SINTAXIS:
        pruebas.append(('sintaxis ' + nombre, not espera_syntax_error(texto, fragmento), fragmento))

    fallos = 0
    for nombre, ok, detalle in pruebas:
        if ok:
            print('OK     %-38s %s' % (nombre, detalle))
        else:
            fallos += 1
            print('FALLO  %-38s %s' % (nombre, detalle))
    print()
    print('Enums: %d pruebas · %d fallos' % (len(pruebas), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
