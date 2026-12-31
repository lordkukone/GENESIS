# -*- coding: utf-8 -*-
"""GENESIS - pruebas de Option, Result y propagacion con `?`.

Cubre construccion (Some/None/Ok/Err), match con variantes y exhaustividad,
match sobre i32 con comodin obligatorio, rechazo de duplicados, ramas
posteriores al comodin y patrones o tipos no validos, propagacion temprana
con `?` en Option y Result, tipos
anidados, structs como payload, funciones y metodos genericos, y errores
semanticos explicitos.
Verifica IR normal, optimizada y SSA, y ejecuta en C, LLVM y SSA+LLVM.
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


PROG_BASICO = '''module t;
fn clasifica(n: i32) -> Option<i32> {
    if n > 0 {
        return Some(n);
    }
    return None;
}
fn main() -> i32 {
    let a: Option<i32> = Some(5);
    let b: Option<i32> = None;
    match a {
        Some(v) => println("some {}", v),
        None => println("none"),
    }
    match b {
        Some(v) => println("some {}", v),
        None => println("none"),
    }
    let ok: Result<i32, str> = Ok(9);
    let err: Result<i32, str> = Err("mal");
    match ok {
        Ok(v) => println("ok {}", v),
        Err(e) => println("err {}", e),
    }
    match err {
        Ok(v) => println("ok {}", v),
        Err(e) => println("err {}", e),
    }
    match clasifica(3) {
        Some(v) => println("clas {}", v),
        None => println("clas none"),
    }
    match clasifica(-2) {
        Some(v) => println("clas {}", v),
        None => println("clas none"),
    }
    let w: Option<i32> = Some(1);
    match w {
        Some(_) => println("wild some"),
        _ => println("wild other"),
    }
    let wn: Option<i32> = None;
    match wn {
        Some(_) => println("wild some"),
        _ => println("wild other"),
    }
    return 0;
}
'''

SALIDA_BASICO = (
    'some 5\nnone\nok 9\nerr mal\nclas 3\nclas none\n'
    'wild some\nwild other\n'
)


PROG_COMODIN = '''module t;
fn main() -> i32 {
    let a: Option<i32> = Some(12);
    match a {
        Some(v) => println("opt some {}", v),
        _ => println("opt otro"),
    }
    let b: Option<i32> = None;
    match b {
        Some(v) => println("opt some {}", v),
        _ => println("opt otro"),
    }
    let c: Option<i32> = Some(3);
    match c {
        _ => println("opt solo comodin"),
    }
    let ok: Result<i32, str> = Ok(8);
    match ok {
        Ok(v) => println("res ok {}", v),
        _ => println("res otro"),
    }
    let err: Result<i32, str> = Err("fallo");
    match err {
        Err(e) => println("res err {}", e),
        _ => println("res otro"),
    }
    let r: Result<i32, str> = Err("x");
    match r {
        _ => println("res solo comodin"),
    }
    return 0;
}
'''

SALIDA_COMODIN = (
    'opt some 12\nopt otro\nopt solo comodin\n'
    'res ok 8\nres err fallo\nres solo comodin\n'
)


PROG_PROPAGAR = '''module t;
fn mitad(n: i32) -> Option<i32> {
    if n % 2 == 0 {
        return Some(n / 2);
    }
    return None;
}
fn cuarto(n: i32) -> Option<i32> {
    let a = mitad(n)?;
    let b = mitad(a)?;
    return Some(b);
}
fn expr(n: i32) -> Option<i32> {
    return Some(mitad(n)? + 10);
}
fn busca(n: i32) -> Option<i32> {
    mut i = 0;
    while i < 5 {
        if i == n {
            return Some(i);
        }
        i += 1;
    }
    return None;
}
fn primer_cuarto(n: i32) -> Option<i32> {
    mut i = 0;
    while i < n {
        i += 1;
        if i % 4 == 0 {
            let v = mitad(i / 2)?;
            return Some(v);
        }
    }
    return None;
}
fn seguro(a: i32, b: i32) -> Result<i32, str> {
    if b == 0 {
        return Err("cero");
    }
    if a < 0 {
        return Err("negativo");
    }
    return Ok(a / b);
}
fn doble_seguro(a: i32, b: i32) -> Result<i32, str> {
    let x = seguro(a, b)?;
    let y = seguro(x, 2)?;
    return Ok(y);
}
fn main() -> i32 {
    match cuarto(8) {
        Some(v) => println("c {}", v),
        None => println("c none"),
    }
    match cuarto(6) {
        Some(v) => println("c {}", v),
        None => println("c none"),
    }
    match expr(4) {
        Some(v) => println("e {}", v),
        None => println("e none"),
    }
    match expr(3) {
        Some(v) => println("e {}", v),
        None => println("e none"),
    }
    match busca(3) {
        Some(v) => println("b {}", v),
        None => println("b none"),
    }
    match busca(9) {
        Some(v) => println("b {}", v),
        None => println("b none"),
    }
    match primer_cuarto(4) {
        Some(v) => println("p {}", v),
        None => println("p none"),
    }
    match primer_cuarto(2) {
        Some(v) => println("p {}", v),
        None => println("p none"),
    }
    match doble_seguro(12, 3) {
        Ok(v) => println("s {}", v),
        Err(e) => println("s err {}", e),
    }
    match doble_seguro(12, 0) {
        Ok(v) => println("s {}", v),
        Err(e) => println("s err {}", e),
    }
    match doble_seguro(-1, 2) {
        Ok(v) => println("s {}", v),
        Err(e) => println("s err {}", e),
    }
    return 0;
}
'''

SALIDA_PROPAGAR = (
    'c 2\nc none\ne 12\ne none\nb 3\nb none\np 1\np none\n'
    's 2\ns err cero\ns err negativo\n'
)


PROG_TIPOS = '''module t;
struct P { x: i32, y: i32 }
fn fallo() -> Result<i32, P> {
    return Err(P { x: 8, y: 1 });
}
fn propaga_fallo() -> Result<i32, P> {
    let v = fallo()?;
    return Ok(v + 1);
}
fn opt_p(o: Option<P>) -> i32 {
    match o {
        Some(v) => return v.x + v.y,
        None => return -1,
    }
}
fn usa_result(r: Result<i32, str>) -> i32 {
    match r {
        Ok(v) => return v,
        Err(e) => return 100,
    }
}
fn unwrap<T>(o: Option<T>, d: T) -> T {
    match o {
        Some(v) => return v,
        None => return d,
    }
}
fn encadena<T>(r: Result<T, str>) -> Result<T, str> {
    let v = r?;
    return Ok(v);
}
impl P {
    fn doble(self) -> Option<i32> = Some(self.x * 2)
    fn suma_opt(self, o: Option<i32>) -> i32 {
        match o {
            Some(v) => return self.x + v,
            None => return self.x,
        }
    }
    fn usa(self) -> Option<i32> {
        let v = self.doble()?;
        return Some(v + self.y);
    }
    fn seguro<T>(self, o: Option<T>, d: T) -> T {
        match o {
            Some(v) => return v,
            None => return d,
        }
    }
}
fn main() -> i32 {
    let p = P { x: 5, y: 2 };
    match propaga_fallo() {
        Ok(v) => println("ok {}", v),
        Err(e) => println("err {} {}", e.x, e.y),
    }
    println("{} {}", opt_p(Some(P { x: 3, y: 4 })), opt_p(None));
    println("{} {}", usa_result(Ok(12)), usa_result(Err("x")));
    let none: Option<i32> = None;
    println("{} {}", unwrap(Some(7), 0), unwrap(none, 9));
    let okr: Result<i32, str> = Ok(4);
    let errr: Result<i32, str> = Err("fallo");
    match encadena(okr) {
        Ok(v) => println("enc ok {}", v),
        Err(e) => println("enc err {}", e),
    }
    match encadena(errr) {
        Ok(v) => println("enc ok {}", v),
        Err(e) => println("enc err {}", e),
    }
    let n: Option<Result<i32, str>> = Some(Ok(4));
    match n {
        Some(inner) => {
            match inner {
                Ok(v) => println("nested {}", v),
                Err(e) => println("nested err {}", e),
            }
        }
        None => println("nested none"),
    }
    let n2: Option<Result<i32, str>> = Some(Err("dentro"));
    match n2 {
        Some(inner) => {
            match inner {
                Ok(v) => println("nested {}", v),
                Err(e) => println("nested err {}", e),
            }
        }
        None => println("nested none"),
    }
    match p.usa() {
        Some(v) => println("usa {}", v),
        None => println("usa none"),
    }
    println("{} {}", p.suma_opt(Some(10)), p.suma_opt(None));
    println("{} {}", p.seguro(Some(3), 0), p.seguro(none, 4));
    return 0;
}
'''

SALIDA_TIPOS = (
    'err 8 1\n7 -1\n12 100\n7 9\nenc ok 4\nenc err fallo\n'
    'nested 4\nnested err dentro\nusa 12\n15 5\n3 4\n'
)


PROG_RETORNO = '''module t;
fn val(x: i32) -> Option<i32> {
    if x > 0 {
        return Some(x);
    }
    return None;
}
fn total() -> Option<i32> {
    let a = val(2)?;
    let b = val(3)?;
    return Some(a + b);
}
fn main() -> i32 {
    match total() {
        Some(v) => return v,
        None => return 1,
    }
}
'''

PROG_FN_OPCION = '''module t;
fn crear(a: i32, ok: bool) -> Option<fn(i32) -> i32> {
    if ok {
        return Some(|x: i32| x + a);
    }
    return None;
}
fn main() -> i32 {
    match crear(10, true) {
        Some(f) => return f(5),
        None => return 0,
    }
}
'''

PROG_MATCH_I32 = '''module t;
fn clasifica(x: i32) -> i32 {
    match x {
        0 => return 10,
        1 => return 20,
        _ => return 30,
    }
}
fn main() -> i32 {
    println("{} {} {}", clasifica(0), clasifica(1), clasifica(7));
    let x = 5;
    match x {
        5 => println("cinco"),
        _ => println("otro"),
    }
    match x {
        4 => println("cuatro"),
        _ => return 0,
    }
    return 1;
}
'''

SALIDA_MATCH_I32 = '10 20 30\ncinco\n'


NEGATIVOS = [
    ('None sin tipo esperado',
     '''module t;
fn main() -> i32 {
    let x = None;
    return 0;
}
''', 'None necesita un tipo Option<T> esperado'),
    ('None con tipo incorrecto',
     '''module t;
fn main() -> i32 {
    let x: i32 = None;
    return 0;
}
''', 'None produce Option, pero se esperaba i32'),
    ('None como llamada',
     '''module t;
fn main() -> i32 {
    let x: Option<i32> = None();
    return 0;
}
''', 'None no es una funcion; usa None sin parentesis'),
    ('Some con payload incorrecto',
     '''module t;
fn main() -> i32 {
    let x: Option<i32> = Some(true);
    return 0;
}
''', 'Some: esperaba i32, das bool'),
    ('Some con aridad incorrecta',
     '''module t;
fn main() -> i32 {
    let x: Option<i32> = Some(1, 2);
    return 0;
}
''', 'Some espera 1 argumento, le das 2'),
    ('Ok sin tipo esperado',
     '''module t;
fn main() -> i32 {
    let x = Ok(1);
    return 0;
}
''', 'Ok necesita un tipo Result<T, E> esperado'),
    ('Err sin tipo esperado',
     '''module t;
fn main() -> i32 {
    let x = Err("x");
    return 0;
}
''', 'Err necesita un tipo Result<T, E> esperado'),
    ('Ok con payload incorrecto',
     '''module t;
fn main() -> i32 {
    let x: Result<i32, str> = Ok(true);
    return 0;
}
''', 'Ok: esperaba i32, das bool'),
    ('Err con payload incorrecto',
     '''module t;
fn main() -> i32 {
    let x: Result<i32, str> = Err(1);
    return 0;
}
''', 'Err: esperaba str, das i32'),
    ('Result en contexto i32',
     '''module t;
fn main() -> i32 {
    let x: i32 = Ok(1);
    return 0;
}
''', 'Ok produce Result, pero se esperaba i32'),
    ('Option de void',
     '''module t;
fn main() -> i32 {
    let x: Option<void> = None;
    return 0;
}
''', 'Option no admite void como tipo interno'),
    ('Option con aridad incorrecta',
     '''module t;
fn main() -> i32 {
    let x: Option<i32, i32> = None;
    return 0;
}
''', 'Option necesita 1 argumento de tipo'),
    ('Result con aridad incorrecta',
     '''module t;
fn main() -> i32 {
    let x: Result<i32> = Ok(1);
    return 0;
}
''', 'Result necesita 2 argumentos de tipo (Ok, Err)'),
    ('asignacion Option de otro tipo',
     '''module t;
fn main() -> i32 {
    let a: Option<bool> = Some(true);
    let b: Option<i32> = a;
    return 0;
}
''', 'let b: anotado Option<i32>, recibe Option<bool>'),
    ('? sobre i32',
     '''module t;
fn main() -> i32 {
    let x = 5?;
    return x;
}
''', '? necesita Option o Result, das i32'),
    ('? de Option en funcion i32',
     '''module t;
fn main() -> i32 {
    let x = Some(5)?;
    return x;
}
''', 'el operador ? sobre Option requiere una funcion que devuelva Option<...>'),
    ('? de Option en funcion Result',
     '''module t;
fn f() -> Result<i32, str> {
    let x = Some(5)?;
    return Ok(x);
}
fn main() -> i32 { return 0; }
''', 'el operador ? sobre Option requiere una funcion que devuelva Option<...>'),
    ('? de Result en funcion Option',
     '''module t;
fn f() -> Option<i32> {
    let x: Result<i32, str> = Ok(5);
    let y = x?;
    return Some(y);
}
fn main() -> i32 { return 0; }
''', 'el operador ? sobre Result requiere una funcion que devuelva Result<T, E>'),
    ('? de Result con error distinto',
     '''module t;
fn g() -> Result<i32, i32> { return Ok(1); }
fn f() -> Result<i32, str> {
    let x = g()?;
    return Ok(x);
}
fn main() -> i32 { return 0; }
''', '? sobre Result: el error i32 no coincide con el retorno str'),
    ('match Option no exhaustivo',
     '''module t;
fn main() -> i32 {
    let a: Option<i32> = Some(1);
    match a {
        Some(v) => println("{}", v),
    }
    return 0;
}
''', 'match no exhaustivo sobre Option<i32>: falta None'),
    ('match Result no exhaustivo Err',
     '''module t;
fn main() -> i32 {
    let r: Result<i32, str> = Ok(1);
    match r {
        Ok(v) => println("{}", v),
    }
    return 0;
}
''', 'match no exhaustivo sobre Result<i32, str>: falta Err'),
    ('match Result no exhaustivo Ok',
     '''module t;
fn main() -> i32 {
    let r: Result<i32, str> = Err("x");
    match r {
        Err(e) => println("{}", e),
    }
    return 0;
}
''', 'match no exhaustivo sobre Result<i32, str>: falta Ok'),
    ('match con variante duplicada',
     '''module t;
fn main() -> i32 {
    let a: Option<i32> = Some(1);
    match a {
        Some(v) => println("{}", v),
        Some(w) => println("{}", w),
        None => println("none"),
    }
    return 0;
}
''', 'patron Some duplicado en match'),
    ('match con variante de otro tipo',
     '''module t;
fn main() -> i32 {
    let a: Option<i32> = Some(1);
    match a {
        Ok(v) => println("{}", v),
        None => println("none"),
    }
    return 0;
}
''', 'patron Ok no corresponde a Option'),
    ('match con Some en Result',
     '''module t;
fn main() -> i32 {
    let r: Result<i32, str> = Ok(1);
    match r {
        Some(v) => println("{}", v),
        Err(e) => println("{}", e),
    }
    return 0;
}
''', 'patron Some no corresponde a Result'),
    ('match Option con rama tras comodin',
     '''module t;
fn main() -> i32 {
    let a: Option<i32> = Some(1);
    match a {
        _ => println("default"),
        Some(v) => println("{}", v),
    }
    return 0;
}
''', 'rama despues del comodin _ en match'),
    ('match Result con rama tras comodin',
     '''module t;
fn main() -> i32 {
    let r: Result<i32, str> = Ok(1);
    match r {
        _ => println("default"),
        Ok(v) => println("{}", v),
    }
    return 0;
}
''', 'rama despues del comodin _ en match'),
    ('match i32 sin comodin',
     '''module t;
fn main() -> i32 {
    let x = 1;
    match x {
        1 => println("uno"),
        2 => println("dos"),
    }
    return 0;
}
''', 'match sobre i32 requiere comodin _'),
    ('match i32 con patron duplicado',
     '''module t;
fn main() -> i32 {
    let x = 1;
    match x {
        1 => println("uno"),
        1 => println("otro"),
        _ => println("default"),
    }
    return 0;
}
''', 'patron 1 duplicado en match'),
    ('match i32 con rama tras comodin',
     '''module t;
fn main() -> i32 {
    let x = 1;
    match x {
        _ => println("default"),
        1 => println("uno"),
    }
    return 0;
}
''', 'rama despues del comodin _ en match'),
    ('match de variante en i32',
     '''module t;
fn main() -> i32 {
    let a = 1;
    match a {
        Some(v) => println("{}", v),
        _ => println("none"),
    }
    return 0;
}
''', 'patron de variante no corresponde a i32'),
    ('match i32 con patron identificador',
     '''module t;
fn main() -> i32 {
    let x = 1;
    match x {
        foo => println("foo"),
        _ => println("default"),
    }
    return 0;
}
''', "patron 'foo' no corresponde a i32"),
    ('match i32 con patron fuera de rango',
     '''module t;
fn main() -> i32 {
    let x = 1;
    match x {
        2147483648 => println("grande"),
        _ => println("default"),
    }
    return 0;
}
''', 'patron 2147483648 fuera de rango i32'),
    ('match sobre tipo no soportado',
     '''module t;
fn main() -> i32 {
    let b = true;
    match b {
        _ => println("bool"),
    }
    return 0;
}
''', 'match sobre bool no soportado'),
    ('argumento Option incorrecto',
     '''module t;
fn use(o: Option<i32>) -> i32 { return 0; }
fn main() -> i32 {
    return use(5);
}
''', 'use arg 1: esperaba Option<i32>, das i32'),
    ('argumento Result incorrecto',
     '''module t;
fn use(r: Result<i32, str>) -> i32 { return 0; }
fn main() -> i32 {
    return use(5);
}
''', 'use arg 1: esperaba Result<i32, str>, das i32'),
    ('retorno Option con payload incorrecto',
     '''module t;
fn f() -> Option<i32> {
    return Some("x");
}
fn main() -> i32 { return 0; }
''', 'Some: esperaba i32, das str'),
]


def prepara(texto):
    ast = parsear(texto)
    analiza(ast)
    ir = a_ir(ast)
    return ast, ir


def ejecuta(compilador, ruta_path, codigo, extension):
    d = tempfile.mkdtemp(prefix='genesis_optres_')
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
    ir_ssa = a_ssa(ir)
    for nombre, ds in (('IR', verificar_ir(ir)),
                       ('IR optimizada', verificar_ir(optimiza(ir))),
                       ('IR SSA', verificar_ir(ir_ssa, exigir_ssa=True))):
        if ds:
            fallos.append('%s invalida: %s' % (nombre, ds[0]))
    vias = [
        ('C', GCC, PATH_GCC, '.c', lambda: c_de_ir(ir)),
        ('LLVM', CLANG, PATH_CLANG, '.ll', lambda: llvm_de_ir(ir)),
        ('SSA+LLVM', CLANG, PATH_CLANG, '.ll', lambda: llvm_de_ir(ir_ssa)),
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
    _, ir_basico = prepara(PROG_BASICO)
    pruebas.append(('IR Option__i32', 'struct Option__i32 {' in ir_basico, 'struct en IR'))
    pruebas.append(('IR Result__i32__str', 'struct Result__i32__str {' in ir_basico, 'struct en IR'))
    pruebas.append(('ejecucion basica', not probar_triple(PROG_BASICO, 0, SALIDA_BASICO),
                    'C/LLVM/SSA match Some/None/Ok/Err'))
    pruebas.append(('ejecucion comodin Option/Result',
                    not probar_triple(PROG_COMODIN, 0, SALIDA_COMODIN),
                    'C/LLVM/SSA comodin _ en Option y Result'))

    pruebas.append(('ejecucion propagacion ?', not probar_triple(PROG_PROPAGAR, 0, SALIDA_PROPAGAR),
                    'C/LLVM/SSA Option y Result con ?'))

    _, ir_tipos = prepara(PROG_TIPOS)
    for nombre in ('Option__P', 'Result__i32__P', 'Option__Result__i32__str',
                   'unwrap__i32', 'encadena__i32', 'P_seguro__i32'):
        pruebas.append(('IR ' + nombre, nombre in ir_tipos, 'presente en IR'))
    pruebas.append(('sin marcadores genericos', '$T' not in ir_tipos, 'IR concreta'))
    pruebas.append(('ejecucion tipos y genericos',
                    not probar_triple(PROG_TIPOS, 0, SALIDA_TIPOS),
                    'C/LLVM/SSA structs, anidados, genericos y metodos'))

    pruebas.append(('retorno por match', not probar_triple(PROG_RETORNO, 5),
                    'C/LLVM/SSA codigo 5'))
    pruebas.append(('Option de fn', not probar_triple(PROG_FN_OPCION, 15),
                    'C/LLVM/SSA closure en Option'))
    pruebas.append(('ejecucion match i32 con comodin',
                    not probar_triple(PROG_MATCH_I32, 0, SALIDA_MATCH_I32),
                    'C/LLVM/SSA match i32 con comodin'))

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
    print('Option/Result: %d pruebas · %d fallos' % (len(pruebas), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
