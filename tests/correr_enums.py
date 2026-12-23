# -*- coding: utf-8 -*-
"""GENESIS - pruebas de enums generales definidos por el usuario y match exhaustivo.

Cubre declaracion de variantes unitarias, de tupla y de struct, construccion
cualificada `Enum::Variante`, bindings en patrones, match exhaustivo con y sin
comodin, enums anidados en structs/Option/genericos, retorno de enums y errores
semanticos explicitos (variante/campo desconocido, aridad, duplicados, patrones
de otro enum, no exhaustivo, recursividad, etc.).
Verifica AST, IR normal, optimizada y SSA, y ejecuta en C, LLVM y SSA+LLVM.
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
from gen_verificador_ast import verificar_ast  # noqa: E402
from gen_tipos import ErrorTipos, analiza  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_opt import optimiza  # noqa: E402
from gen_ssa import a_ssa  # noqa: E402
from gen_verificador import verificar_ir  # noqa: E402
from gen_c import c_de_ir  # noqa: E402
from gen_llvm import llvm_de_ir  # noqa: E402

GCC = r'C:\msys64\mingw64\bin\gcc.exe'
CLANG = r'C:\Program Files\LLVM\bin\clang.exe'
PATH_GCC = r'C:\msys64\mingw64\bin'
PATH_CLANG = r'C:\Program Files\LLVM\bin'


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
        env['PATH'] = ruta_path + ';' + env.get('PATH', '')
        r = subprocess.run([compilador, fuente, '-o', exe],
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
    pruebas.append(('ejecucion patrones struct y ..',
                    not probar_triple(PROG_PATRONES_STRUCT, 0, SALIDA_PATRONES_STRUCT),
                    'C/LLVM/SSA patrones struct y ..'))

    for nombre, texto, fragmento in NEGATIVOS:
        pruebas.append(('error ' + nombre, not espera_error(texto, fragmento), fragmento))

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
