# -*- coding: utf-8 -*-
"""GENESIS - suite de la biblioteca estandar minima.

Cubre String/Buffer (cadenas y buffers mutables), Vec<T> (arrays dinamicos de
i32, str y f64), mapas (std::map sobre Vec), ficheros (std::fs), errores
comunes (std::error) y len(str) con positivos y negativos. Incluye:
  - pruebas positivas (wrappers de std::string/buffer/vec, metodos, indexado);
  - pruebas diferenciales C, LLVM, SSA+LLVM y SSA optimizado+LLVM;
  - pruebas de errores semanticos y panicos de runtime por limites;
  - comprobacion de que el runtime solo se emite si se usa.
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
from gen_parser import parsear_archivo  # noqa: E402
from gen_tipos import ErrorTipos, analiza  # noqa: E402
from gen_efectos import analiza_efectos  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_opt import optimiza  # noqa: E402
from gen_ssa import a_ssa  # noqa: E402
from gen_opt_ssa import optimiza_ssa  # noqa: E402
from gen_verificador import exige_ir_valida  # noqa: E402
from gen_c import c_de_ir  # noqa: E402
from gen_llvm import llvm_de_ir  # noqa: E402

from gen_entorno import gcc_path, clang_path, path_de, path_con, entorno_toolchain, flags_libm  # noqa: E402
GCC = gcc_path()
CLANG = clang_path()
PATH_GCC = path_de(GCC)
PATH_CLANG = path_de(CLANG)

SALIDA_BASICO = (
    'buffer ok\n'
    'string ok\n'
    'vec i32 ok\n'
    'vec str ok\n'
    'vec f64 ok\n'
    'map i32 ok\n'
    'map str i32 ok\n'
    'map i32 str ok\n'
    'map str str ok\n'
    'map i32 f64 ok\n'
    'map str f64 ok\n'
    'error ok\n'
)

PROG_FS = '''module t;
use std::fs;
use std::error;
fn main() -> i32 {
    let ruta = "%s";
    let ausente = "%s";
    if existe(ruta) { return 1; }
    match escribir(ruta, "") {
        Ok(n) => { if n != 0 { return 2; } },
        Err(e) => { return 3; }
    }
    match leer(ruta) {
        Ok(s) => { if s != "" { return 4; } },
        Err(e) => { return 5; }
    }
    match escribir(ruta, "hola") {
        Ok(n) => { if n != 4 { return 6; } },
        Err(e) => { return 7; }
    }
    if !existe(ruta) { return 8; }
    match anexar(ruta, " mundo") {
        Ok(n) => { if n != 6 { return 9; } },
        Err(e) => { return 10; }
    }
    match leer(ruta) {
        Ok(s) => { if s != "hola mundo" { return 11; } },
        Err(e) => { return 12; }
    }
    match leer_texto(ruta) {
        Ok(s) => { if s != "hola mundo" { return 13; } },
        Err(e) => { return 14; }
    }
    match leer(ausente) {
        Ok(s) => { return 15; },
        Err(e) => {
            if e.codigo != 1 { return 16; }
            if e.mensaje != "archivo no encontrado" { return 17; }
        }
    }
    let actual = error_actual();
    if actual.codigo != 1 || actual.mensaje != "archivo no encontrado" { return 18; }
    match anexar(ausente, "nuevo") {
        Ok(n) => { if n != 5 { return 19; } },
        Err(e) => { return 20; }
    }
    match leer(ausente) {
        Ok(s) => { if s != "nuevo" { return 31; } },
        Err(e) => { return 32; }
    }
    match borrar(ausente) {
        Ok(n) => { if n != 0 { return 33; } },
        Err(e) => { return 34; }
    }
    match escribir(ruta, "otra") {
        Ok(n) => { if n != 4 { return 21; } },
        Err(e) => { return 22; }
    }
    match leer(ruta) {
        Ok(s) => { if s != "otra" { return 23; } },
        Err(e) => { return 24; }
    }
    if error_es_ok(error_actual()) == false { return 25; }
    match borrar(ruta) {
        Ok(n) => { if n != 0 { return 26; } },
        Err(e) => { return 27; }
    }
    if existe(ruta) { return 28; }
    match borrar(ruta) {
        Ok(n) => { return 29; },
        Err(e) => { if e.codigo != 1 { return 30; } }
    }
    println("fs ok");
    return 0;
}
'''

PROG_LEN = '''module t;
const CADENA: str = "abc";
fn main() -> i32 {
    let vacia = "";
    let hola = "hola";
    let compuesta = "xo" + "xete";
    if len(vacia) != 0 { return 1; }
    if len(hola) != 4 { return 2; }
    if len(compuesta) != 6 { return 3; }
    if len("abcdef") != 6 { return 4; }
    if len(CADENA) != 3 { return 5; }
    println("{} {}", len(hola), len(compuesta));
    return 0;
}
'''

PROG_LEN_EXTRAS = '''module t;
use std::string;
struct S { nombre: str, otro: str }
fn mide(s: str) -> i32 { return len(s); }
fn devuelve(n: i32) -> str {
    if n == 0 { return ""; }
    return "abcde";
}
fn main() -> i32 {
    let s = S { nombre: "abcd", otro: "xy" };
    let mut b = String::desde("xyz");
    let t = b.to_str();
    println("{} {} {}", len(""), len(s.nombre), len(t));
    if len("") != 0 { return 1; }
    if len(s.nombre) != 4 { return 2; }
    if mide("hola mundo") != 10 { return 3; }
    if len(t) != 3 { return 4; }
    b.push_str("!");
    if len(b.to_str()) != 4 { return 5; }
    if len(devuelve(0)) != 0 { return 6; }
    if len(devuelve(1)) != 5 { return 7; }
    let arr: [str; 2] = ["a", "bcd"];
    if len(arr[1]) != 3 { return 8; }
    if len(s.nombre + s.otro) != 6 { return 9; }
    return mide(s.nombre) - 4;
}
'''

PROG_STRINGS = '''module t;
use std::string;
fn main() -> i32 {
    let a = "xo";
    let b = "xete";
    let c = a + b;
    if c != "xoxete" { return 1; }
    if a + b + "!" != "xoxete!" { return 2; }
    if to_str(42) != "42" { return 3; }
    if to_str(-7) != "-7" { return 4; }
    if to_str(0) != "0" { return 5; }
    mut s: String = String::nuevo();
    s.push_str("xoxetelandia");
    if s.substr(0, 6) != "xoxete" { return 6; }
    if s.substr(6, 4) != "land" { return 7; }
    if s.substr(12, 0) != "" { return 8; }
    mut t: String = String::nuevo();
    t.push_str("   hola   ");
    if t.trim() != "hola" { return 9; }
    mut v: String = String::nuevo();
    v.push_str("   ");
    if v.trim() != "" { return 10; }
    let u = String::desde("  mundo  ");
    if u.trim() != "mundo" { return 11; }
    println("strings ok");
    return 0;
}
'''

PROG_PANICO_SUBSTR = '''module t;
use std::string;
fn main() -> i32 {
    let s = String::nuevo();
    s.push_str("abc");
    let x = s.substr(2, 5);
    if x == "" { return 2; }
    return 0;
}
'''

PROG_PANICO_INDICE = '''module t;
use std::vec;
fn main() -> i32 {
    let v = Vec<i32>::nuevo();
    v.push(7);
    return v[5];
}
'''

PROG_PANICO_VACIO = '''module t;
use std::vec;
fn main() -> i32 {
    let v = Vec<i32>::nuevo();
    return v.pop();
}
'''

PROG_SORT_BY_I32 = '''module t;
use std::vec;
fn descendente(a: i32, b: i32) -> i32 = b - a
fn main() -> i32 {
    mut v: Vec<i32> = Vec<i32>::nuevo();
    v.push(3);
    v.push(1);
    v.push(4);
    v.push(2);
    v.sort_by(descendente);
    if v[0] != 4 { return 1; }
    if v[1] != 3 { return 2; }
    if v[2] != 2 { return 3; }
    if v[3] != 1 { return 4; }
    println("sort_by i32 ok");
    return 0;
}
'''

PROG_SORT_BY_STR = '''module t;
use std::vec;
fn por_longitud(a: str, b: str) -> i32 = len(b) - len(a)
fn main() -> i32 {
    mut v: Vec<str> = Vec<str>::nuevo();
    v.push("a");
    v.push("cccc");
    v.push("bb");
    v.ordenar_por(por_longitud);
    if v[0] != "cccc" { return 1; }
    if v[1] != "bb" { return 2; }
    if v[2] != "a" { return 3; }
    println("sort_by str ok");
    return 0;
}
'''

PROG_SORT_BY_F64 = '''module t;
use std::vec;
fn cmp_f64(a: f64, b: f64) -> i32 {
    if a > b { return 1; }
    if a < b { return -1; }
    return 0;
}
fn main() -> i32 {
    mut v: Vec<f64> = Vec<f64>::nuevo();
    v.push(3.5f64);
    v.push(1.25f64);
    v.push(2.75f64);
    v.sort_by(cmp_f64);
    if v[0] != 1.25f64 { return 1; }
    if v[1] != 2.75f64 { return 2; }
    if v[2] != 3.5f64 { return 3; }
    println("sort_by f64 ok");
    return 0;
}
'''

PROG_SORT_BY_CLOSURE = '''module t;
use std::vec;
fn main() -> i32 {
    let signo = -1;
    let cmp = |a: i32, b: i32| (a - b) * signo;
    mut v: Vec<i32> = Vec<i32>::nuevo();
    v.push(5);
    v.push(2);
    v.push(9);
    v.sort_by(cmp);
    if v[0] != 9 { return 1; }
    if v[1] != 5 { return 2; }
    if v[2] != 2 { return 3; }
    println("sort_by closure ok");
    return 0;
}
'''

PROG_SORT_BY_VACIO = '''module t;
use std::vec;
fn asc(a: i32, b: i32) -> i32 = a - b
fn main() -> i32 {
    mut v: Vec<i32> = Vec<i32>::nuevo();
    v.sort_by(asc);
    v.push(42);
    v.sort_by(asc);
    if v[0] != 42 { return 1; }
    if v.len() != 1 { return 2; }
    println("sort_by vacio ok");
    return 0;
}
'''

PROG_VEC_MAP_FILTER_SUM = '''module t;
use std::vec;
fn doble(x: i32) -> i32 = x * 2
fn texto(x: i32) -> str = to_str(x)
fn par(x: i32) -> bool = x % 2 == 0
fn mayor3(x: i32) -> bool = x > 3
fn main() -> i32 {
    mut v: Vec<i32> = Vec<i32>::nuevo();
    v.push(1);
    v.push(2);
    v.push(3);
    v.push(4);

    let d = v.map(doble);
    if d.len() != 4 { return 1; }
    if d[0] != 2 || d[1] != 4 || d[2] != 6 || d[3] != 8 { return 2; }

    let s = v.map(texto);
    if s[0] != "1" || s[3] != "4" { return 3; }

    let p = v.filter(par);
    if p.len() != 2 || p[0] != 2 || p[1] != 4 { return 4; }

    if v.sum() != 10 { return 5; }

    if !v.any(mayor3) { return 6; }
    if v.all(mayor3) { return 7; }
    if v.all(par) { return 8; }

    mut w: Vec<f64> = Vec<f64>::nuevo();
    w.push(1.5f64);
    w.push(2.5f64);
    if w.sum() != 4.0f64 { return 9; }

    println("iter ok");
    return 0;
}
'''

PROG_VEC_ITER_CLOSURE = '''module t;
use std::vec;
fn main() -> i32 {
    let k = 3;
    mut v: Vec<i32> = Vec<i32>::nuevo();
    v.push(1);
    v.push(3);
    v.push(5);
    let m = v.map(|x: i32| x + k);
    if m[0] != 4 || m[1] != 6 || m[2] != 8 { return 1; }
    let f = v.filter(|x: i32| x >= k);
    if f.len() != 2 || f[0] != 3 || f[1] != 5 { return 2; }
    if !v.any(|x: i32| x == k) { return 3; }
    if !v.all(|x: i32| x < 10) { return 4; }
    println("iter closure ok");
    return 0;
}
'''

PROG_VEC_COUNT = '''module t;
use std::vec;
fn par(x: i32) -> bool = x % 2 == 0
fn main() -> i32 {
    mut v: Vec<i32> = Vec<i32>::nuevo();
    v.push(1); v.push(2); v.push(3); v.push(4); v.push(5);
    if v.count(par) != 2 { return 1; }
    if v.contar(|x: i32| x > 3) != 2 { return 2; }
    if v.count(|x: i32| x > 10) != 0 { return 3; }
    mut w: Vec<str> = Vec<str>::nuevo();
    w.push("hola"); w.push("hi"); w.push("mundo");
    if w.count(|s: str| len(s) > 3) != 2 { return 4; }
    println("count ok");
    return 0;
}
'''
PROG_VEC_ITER_ALIAS = '''module t;
use std::vec;
fn doble(x: i32) -> i32 = x * 2
fn par(x: i32) -> bool = x % 2 == 0
fn main() -> i32 {
    mut v: Vec<i32> = Vec<i32>::nuevo();
    v.push(1);
    v.push(2);
    v.push(3);
    let m = v.mapear(doble);
    if m[2] != 6 { return 1; }
    let f = v.filtrar(par);
    if f.len() != 1 || f[0] != 2 { return 2; }
    if v.sumar() != 6 { return 3; }
    if !v.cualquiera(par) { return 4; }
    if !v.todos(|x: i32| x > 0) { return 5; }
    println("iter alias ok");
    return 0;
}
'''

NEGATIVOS = [
    ('Vec elemento no soportado',
     '''module t;
use std::vec;
fn main() -> i32 {
    let v = Vec<bool>::nuevo();
    return 0;
}
''', 'Vec<bool>: tipo de elemento no soportado (usa i32, str, f64 o f32)'),
    ('Vec push tipo incorrecto',
     '''module t;
use std::vec;
fn main() -> i32 {
    let v = Vec<i32>::nuevo();
    v.push("x");
    return 0;
}
''', 'Vec<i32>.push arg 1: esperaba i32, das str'),
    ('Vec index asignacion tipo incorrecto',
     '''module t;
use std::vec;
fn main() -> i32 {
    mut v = Vec<i32>::nuevo();
    v[0] = "x";
    return 0;
}
''', 'asigno str a i32'),
    ('Vec index en inmutable',
     '''module t;
use std::vec;
fn main() -> i32 {
    let v = Vec<i32>::nuevo();
    v[0] = 1;
    return 0;
}
''', 'variable inmutable: v (usa mut)'),
    ('Vec sin argumento de tipo',
     '''module t;
use std::vec;
fn main() -> i32 {
    let v = Vec::nuevo();
    return 0;
}
''', 'Vec necesita 1 argumento de tipo'),
    ('Vec tipo desconocido',
     '''module t;
use std::vec;
fn main() -> i32 {
    let v = Vec<Nope>::nuevo();
    return 0;
}
''', 'Vec<Nope>: tipo de elemento no soportado (usa i32, str, f64 o f32)'),
    ('String desde tipo incorrecto',
     '''module t;
use std::string;
fn main() -> i32 {
    let s = String::desde(1);
    return 0;
}
''', 'String::desde espera str, das i32'),
    ('String nuevo con argumentos',
     '''module t;
use std::string;
fn main() -> i32 {
    let s = String::nuevo(1);
    return 0;
}
''', 'String::nuevo no recibe argumentos'),
    ('Buffer push tipo incorrecto',
     '''module t;
use std::buffer;
fn main() -> i32 {
    let b = Buffer::nuevo();
    b.push("x");
    return 0;
}
''', 'Buffer.push arg 1: esperaba i32, das str'),
    ('String campo inexistente',
     '''module t;
use std::string;
fn main() -> i32 {
    let s = String::nuevo();
    return s.x;
}
''', 'String no tiene el campo x'),
    ('String substr indice no i32',
     '''module t;
use std::string;
fn main() -> i32 {
    let s = String::nuevo();
    return s.substr("x", 2);
}
''', 'String.substr arg 1: esperaba i32, das str'),
    ('String trim con argumentos',
     '''module t;
use std::string;
fn main() -> i32 {
    let s = String::nuevo();
    return s.trim(1);
}
''', 'String.trim espera 0 argumentos, le das 1'),
    ('to_str argumento no i32',
     '''module t;
use std::string;
fn main() -> i32 {
    if to_str("x") == "x" { return 1; }
    return 0;
}
''', 'to_str arg 1: esperaba i32, das str'),
    ('suma str con i32',
     '''module t;
fn main() -> i32 {
    let a = "x" + 1;
    return 0;
}
''', 'operacion + entre str y i32'),
    ('Mapa constructor inexistente',
     '''module t;
use std::map;
fn main() -> i32 {
    let m = mapa_f64_i32_nuevo();
    return 0;
}
''', 'funcion no declarada: mapa_f64_i32_nuevo'),
    ('len argumento no str',
     '''module t;
fn main() -> i32 {
    return len(42);
}
''', 'len arg 1: esperaba str, das i32'),
    ('len sin argumentos',
     '''module t;
fn main() -> i32 {
    return len();
}
''', 'len espera 1 argumentos, le das 0'),
    ('len con dos argumentos',
     '''module t;
fn main() -> i32 {
    return len("a", "b");
}
''', 'len espera 1 argumentos, le das 2'),
    ('len argumento String',
     '''module t;
use std::string;
fn main() -> i32 {
    let s = String::desde("x");
    return len(s);
}
''', 'len arg 1: esperaba str, das String'),
    ('len argumento bool',
     '''module t;
fn main() -> i32 {
    return len(true);
}
''', 'len arg 1: esperaba str, das bool'),
    ('len argumento f64',
     '''module t;
fn main() -> i32 {
    return len(1.5f64);
}
''', 'len arg 1: esperaba str, das f64'),
    ('len argumento array',
     '''module t;
fn main() -> i32 {
    let a = [1, 2];
    return len(a);
}
''', 'len arg 1: esperaba str, das [i32; 2]'),
    ('len como destino de asignacion',
     '''module t;
fn main() -> i32 {
    len("a") = 3;
    return 0;
}
''', 'destino de asignacion no valido'),
    ('Vec sort_by firma comparador incorrecta',
     '''module t;
use std::vec;
fn mal(a: bool, b: bool) -> i32 = 0
fn main() -> i32 {
    mut v: Vec<i32> = Vec<i32>::nuevo();
    v.sort_by(mal);
    return 0;
}
''', 'esperaba fn(i32, i32) -> i32'),
    ('Vec sort_by retorno comparador incorrecto',
     '''module t;
use std::vec;
fn mal(a: i32, b: i32) -> bool = a < b
fn main() -> i32 {
    mut v: Vec<i32> = Vec<i32>::nuevo();
    v.sort_by(mal);
    return 0;
}
''', 'esperaba fn(i32, i32) -> i32'),
    ('Vec sort_by sin argumento',
     '''module t;
use std::vec;
fn main() -> i32 {
    mut v: Vec<i32> = Vec<i32>::nuevo();
    v.sort_by();
    return 0;
}
''', 'espera 1 argumentos, le das 0'),
    ('Vec map resultado bool no soportado',
     '''module t;
use std::vec;
fn mal(x: i32) -> bool = x > 0
fn main() -> i32 {
    mut v: Vec<i32> = Vec<i32>::nuevo();
    let r = v.map(mal);
    return 0;
}
''', 'tipo de resultado no soportado bool'),
    ('Vec filter retorno incorrecto',
     '''module t;
use std::vec;
fn mal(x: i32) -> i32 = x
fn main() -> i32 {
    mut v: Vec<i32> = Vec<i32>::nuevo();
    let r = v.filter(mal);
    return 0;
}
''', 'esperaba fn(i32) -> bool'),
    ('Vec sum tipo no soportado',
     '''module t;
use std::vec;
fn main() -> i32 {
    mut v: Vec<str> = Vec<str>::nuevo();
    return v.sum();
}
''', 'suma solo para Vec<i32>'),
    ('Vec any argumento de tipo incorrecto',
     '''module t;
use std::vec;
fn mal(x: str) -> bool = x == "a"
fn main() -> i32 {
    mut v: Vec<i32> = Vec<i32>::nuevo();
    if v.any(mal) { return 1; }
    return 0;
}
''', 'esperaba fn(i32) -> bool'),
    ('Vec all sin argumento',
     '''module t;
use std::vec;
fn main() -> i32 {
    mut v: Vec<i32> = Vec<i32>::nuevo();
    if v.all() { return 1; }
    return 0;
}
''', 'espera 1 argumentos, le das 0'),
    ('Vec count predicado mal tipado',
     '''module t;
use std::vec;
fn mal(x: str) -> bool = x == "a"
fn main() -> i32 {
    mut v: Vec<i32> = Vec<i32>::nuevo();
    return v.count(mal);
}
''', 'esperaba fn(i32) -> bool'),
]


def prepara_ast(ast):
    analiza(ast)
    efectos = analiza_efectos(ast)
    ir = a_ir(ast)
    exige_ir_valida(ir, efectos=efectos)
    ir_opt = optimiza(ir, efectos=efectos)
    exige_ir_valida(ir_opt, efectos=efectos)
    ssa = a_ssa(ir)
    exige_ir_valida(ssa, exigir_ssa=True, efectos=efectos)
    ssa_opt = optimiza_ssa(ssa, efectos=efectos)
    exige_ir_valida(ssa_opt, exigir_ssa=True, efectos=efectos)
    return {'ir': ir, 'ir_opt': ir_opt, 'ssa': ssa, 'ssa_opt': ssa_opt}


def parsea_con_modulos(texto):
    d = tempfile.mkdtemp(prefix='genesis_stdlib_src_')
    try:
        ruta = os.path.join(d, 'prog.gen')
        with open(ruta, 'w', encoding='utf-8') as f:
            f.write(texto)
        return parsear_archivo(ruta)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def prepara(texto):
    ast = parsea_con_modulos(texto)
    return prepara_ast(ast)


def ejecuta(compilador, ruta_path, codigo, extension, d, nombre):
    fuente = os.path.join(d, nombre + extension)
    exe = os.path.join(d, nombre + '.exe')
    with open(fuente, 'w', encoding='utf-8') as f:
        f.write(codigo)
    env = dict(os.environ)
    env['PATH'] = ruta_path + os.pathsep + env.get('PATH', '')
    r = subprocess.run([compilador, fuente, '-O2', '-o', exe] + flags_libm(),
                       capture_output=True, text=True, env=env, timeout=120)
    if r.returncode != 0:
        return None, 'compilacion: ' + ((r.stderr or r.stdout or '')[:400])
    r = subprocess.run([exe], capture_output=True, text=True, timeout=60)
    salida = ((r.stdout or '') + (r.stderr or '')).replace('\r\n', '\n')
    return r.returncode, salida


def probar_vias(info, rc_esperado, salida_esperada='', solo=None):
    fallos = []
    d = tempfile.mkdtemp(prefix='genesis_stdlib_')
    try:
        vias = [
            ('C', GCC, PATH_GCC, '.c', c_de_ir(info['ir_opt'])),
            ('LLVM', CLANG, PATH_CLANG, '.ll', llvm_de_ir(info['ir'])),
            ('SSA+LLVM', CLANG, PATH_CLANG, '.ll', llvm_de_ir(info['ssa'])),
            ('SSA-opt+LLVM', CLANG, PATH_CLANG, '.ll', llvm_de_ir(info['ssa_opt'])),
        ]
        for i, (nombre, compilador, ruta_path, ext, codigo) in enumerate(vias):
            if solo is not None and nombre not in solo:
                continue
            rc, salida = ejecuta(compilador, ruta_path, codigo, ext, d,
                                 '%s_%d' % (nombre.replace('+', '_').replace('-', '_'), i))
            if rc is None:
                fallos.append('%s %s' % (nombre, salida))
            elif rc != rc_esperado:
                fallos.append('%s devolvio %s, esperaba %s (salida=%r)' % (
                    nombre, rc, rc_esperado, salida[:120]))
            elif salida != salida_esperada:
                fallos.append('%s salida %r, esperaba %r' % (
                    nombre, salida[:160], salida_esperada[:160]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return fallos


def probar_panico(texto, mensaje):
    fallos = []
    try:
        info = prepara(texto)
    except Exception as e:
        return ['analisis/IR: %s' % e]
    d = tempfile.mkdtemp(prefix='genesis_stdlib_panico_')
    try:
        vias = [
            ('C', GCC, PATH_GCC, '.c', c_de_ir(info['ir_opt'])),
            ('LLVM', CLANG, PATH_CLANG, '.ll', llvm_de_ir(info['ir'])),
            ('SSA+LLVM', CLANG, PATH_CLANG, '.ll', llvm_de_ir(info['ssa'])),
        ]
        for i, (nombre, compilador, ruta_path, ext, codigo) in enumerate(vias):
            rc, salida = ejecuta(compilador, ruta_path, codigo, ext, d, 'p%d' % i)
            if rc is None:
                fallos.append('%s %s' % (nombre, salida))
            elif rc == 0 or mensaje not in salida:
                fallos.append('%s rc=%s salida=%r, esperaba panico %r' % (
                    nombre, rc, salida[:120], mensaje))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return fallos


def espera_error(texto, fragmento):
    try:
        ast = parsea_con_modulos(texto)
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

    ruta_basico = os.path.join(RAIZ, 'stdlib_basico.gen')
    try:
        ast = parsear_archivo(ruta_basico)
        info = prepara_ast(ast)
        fallos = probar_vias(info, 0, SALIDA_BASICO)
        pruebas.append(('ejecucion basica String/Buffer/Vec/Mapa/Error',
                        not fallos, '; '.join(fallos) or 'C, LLVM, SSA+LLVM y SSA-opt+LLVM'))
        pruebas.append(('IR con runtime __rt_ y streq', '__rt_buf_nuevo' in info['ir'] and 'streq' in info['ir'],
                        'llamadas runtime y comparacion de cadenas'))
        pruebas.append(('runtime presente en SSA optimizado',
                        '__rt_buf_nuevo' in info['ssa_opt'] and '__rt_vec_push_i32' in info['ssa_opt'],
                        'helpers conservados'))
    except Exception as e:
        pruebas.append(('ejecucion basica String/Buffer/Vec/Mapa/Error', False, str(e)[:200]))

    d = tempfile.mkdtemp(prefix='genesis_stdlib_fs_')
    try:
        ruta = os.path.join(d, 'datos.txt').replace('\\', '/')
        ausente = os.path.join(d, 'no_existe.txt').replace('\\', '/')
        try:
            info_fs = prepara(PROG_FS % (ruta, ausente))
            fallos = probar_vias(info_fs, 0, 'fs ok\n')
            pruebas.append(('ficheros std::fs y Result<Error>', not fallos,
                            '; '.join(fallos) or 'C, LLVM, SSA+LLVM y SSA-opt+LLVM'))
        except Exception as e:
            pruebas.append(('ficheros std::fs y Result<Error>', False, str(e)[:200]))
    finally:
        shutil.rmtree(d, ignore_errors=True)

    fallos = probar_panico(PROG_PANICO_INDICE, 'PANIC: indice fuera de limites')
    pruebas.append(('panico indice Vec fuera de limites', not fallos,
                    '; '.join(fallos) or 'C, LLVM y SSA+LLVM'))
    fallos = probar_panico(PROG_PANICO_VACIO, 'PANIC: vector vacio')
    pruebas.append(('panico pop en Vec vacio', not fallos,
                    '; '.join(fallos) or 'C, LLVM y SSA+LLVM'))
    fallos = probar_panico(PROG_PANICO_SUBSTR, 'PANIC: indice fuera de limites')
    pruebas.append(('panico substr fuera de limites', not fallos,
                    '; '.join(fallos) or 'C, LLVM y SSA+LLVM'))

    try:
        info_len = prepara(PROG_LEN)
        fallos = probar_vias(info_len, 0, '4 6\n')
        pruebas.append(('len(str) en C, LLVM y SSA', not fallos,
                        '; '.join(fallos) or 'C, LLVM, SSA+LLVM y SSA-opt+LLVM'))
    except Exception as e:
        pruebas.append(('len(str) en C, LLVM y SSA', False, str(e)[:200]))

    try:
        info_len2 = prepara(PROG_LEN_EXTRAS)
        fallos = probar_vias(info_len2, 0, '0 4 3\n')
        pruebas.append(('len(str) en campos, funciones, arrays y String::to_str',
                        not fallos and 'call __rt_str_len' in info_len2['ir'],
                        '; '.join(fallos) or 'C, LLVM, SSA+LLVM y SSA-opt+LLVM; runtime __rt_str_len'))
    except Exception as e:
        pruebas.append(('len(str) en campos, funciones, arrays y String::to_str',
                        False, str(e)[:200]))

    try:
        info_str = prepara(PROG_STRINGS)
        fallos = probar_vias(info_str, 0, 'strings ok\n')
        pruebas.append(('String substr/trim, to_str(i32) y str + str', not fallos,
                        '; '.join(fallos) or 'C, LLVM, SSA+LLVM y SSA-opt+LLVM'))
    except Exception as e:
        pruebas.append(('String substr/trim, to_str(i32) y str + str', False, str(e)[:200]))

    for nombre, prog, salida in (
        ('Vec.sort_by i32 descendente', PROG_SORT_BY_I32, 'sort_by i32 ok\n'),
        ('Vec.ordenar_por str por longitud', PROG_SORT_BY_STR, 'sort_by str ok\n'),
        ('Vec.sort_by f64', PROG_SORT_BY_F64, 'sort_by f64 ok\n'),
        ('Vec.sort_by closure capturada', PROG_SORT_BY_CLOSURE, 'sort_by closure ok\n'),
        ('Vec.sort_by vector vacio y unitario', PROG_SORT_BY_VACIO, 'sort_by vacio ok\n'),
        ('Vec.map/filter/sum/any/all', PROG_VEC_MAP_FILTER_SUM, 'iter ok\n'),
        ('Vec.map/filter/any/all con closure capturada', PROG_VEC_ITER_CLOSURE, 'iter closure ok\n'),
        ('Vec.mapear/filtrar/sumar/cualquiera/todos alias', PROG_VEC_ITER_ALIAS, 'iter alias ok\n'),
        ('Vec.count/contar', PROG_VEC_COUNT, 'count ok\n'),
    ):
        try:
            info_sb = prepara(prog)
            fallos = probar_vias(info_sb, 0, salida)
            pruebas.append((nombre, not fallos,
                            '; '.join(fallos) or 'C, LLVM, SSA+LLVM y SSA-opt+LLVM'))
        except Exception as e:
            pruebas.append((nombre, False, str(e)[:200]))

    for nombre, texto, fragmento in NEGATIVOS:
        pruebas.append(('error ' + nombre, not espera_error(texto, fragmento), fragmento))

    try:
        simple = prepara('module t;\nfn main() -> i32 { return 7; }\n')
        c_simple = c_de_ir(simple['ir_opt'])
        ll_simple = llvm_de_ir(simple['ir'])
        ok = ('__rt_' not in simple['ir'] and '__gen_rt_buf' not in c_simple
              and '__rt_buf_nuevo' not in ll_simple and '@__rt_buf_nuevo' not in ll_simple)
        pruebas.append(('runtime no emitido sin uso', ok,
                        'programa sencillo sin helpers dinamicos'))
    except Exception as e:
        pruebas.append(('runtime no emitido sin uso', False, str(e)[:200]))

    fallos = 0
    for nombre, ok, detalle in pruebas:
        if ok:
            print('OK     %-44s %s' % (nombre, detalle))
        else:
            fallos += 1
            print('FALLO  %-44s %s' % (nombre, detalle))
    print()
    print('Stdlib: %d pruebas · %d fallos' % (len(pruebas), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
