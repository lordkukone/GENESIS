# -*- coding: utf-8 -*-
"""GENESIS - pruebas de monomorfizacion de funciones genericas.

Comprueba que cada llamada a una funcion generica crea una especializacion
concreta, que no quedan marcadores `$T`/`T` en la IR y que C, LLVM y SSA+LLVM
producen el mismo resultado. Tambien cubre errores de inferencia y limites.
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
from gen_parser import parsear, parsear_archivo  # noqa: E402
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
fn id<T>(x: T) -> T = x
fn suma<T>(a: T, b: T) -> T = a + b
fn primero<A, B>(a: A, b: B) -> A = a
fn main() -> i32 {
    let a = id(3);
    let b = suma(a, 4);
    let c = suma(1.5f32, 2.5f32);
    let d = suma(1.25f64, 2.75f64);
    let e = primero(7, true);
    if id(true) {
        return b + (c as i32) + (d as i32) + e;
    }
    return 0;
}
'''

PROG_AVANZADO = '''module t;
fn id<T>(x: T) -> T {
    let y: T = x;
    return y;
}
fn id2<T>(x: T) = x
fn suma<T>(a: T, b: T) -> T = a + b
fn doble<T>(x: T) -> T {
    return suma(x, x);
}
fn triple(x: i32) -> i32 = x * 3
fn aplicar<T>(f: fn(T) -> T, x: T) -> T = f(x)
fn main() -> i32 {
    let a = id(3);
    let b = id2(2.5f32);
    let c = doble(4.5f64);
    let d = aplicar(triple, 5);
    if id(true) {
        return a + (b as i32) + (c as i32) + d;
    }
    return 0;
}
'''

PROG_CACHE = '''module t;
fn id<T>(x: T) -> T = x
fn main() -> i32 {
    return id(3) + id(4);
}
'''

PROG_STR = '''module t;
fn id<T>(x: T) -> T = x
fn main() -> i32 {
    println(id("hola"));
    return 0;
}
'''

PROG_MISMATCH = '''module t;
fn suma<T>(a: T, b: T) -> T = a + b
fn main() -> i32 {
    return suma(1, 2.0f32) as i32;
}
'''

PROG_GENERIC_VALUE = '''module t;
fn id<T>(x: T) -> T = x
fn main() -> i32 {
    let f = id;
    return f(1);
}
'''

PROG_UNBOUND = '''module t;
fn f<T>() -> T = 1
fn main() -> i32 {
    return f();
}
'''

PROG_METODO_IMPL = '''module t;
struct P { x: i32 }
impl P {
    fn id<T>(self, x: T) -> T = x
    fn suma<T>(self, x: T, y: T) -> T = x + y
    fn con_self<T>(self, x: T) -> T = self.id(x)
    fn usa<A, B>(self, a: A, b: B) -> A = a
}
fn main() -> i32 {
    let p = P { x: 5 };
    let a = p.id(3);
    let b = p.id(true);
    let c = p.suma(2, 4);
    let d = p.suma(1.5f32, 2.5f32);
    let e = p.con_self(7);
    let f = p.usa(9, false);
    if b {
        return a + c + (d as i32) + e + f + p.x;
    }
    return 0;
}
'''

PROG_METODO_TRAIT = '''module t;
struct P { x: i32 }
struct Q { y: i32 }
trait Transforma {
    fn transforma<T>(self, v: T) -> T;
    fn duplica<T>(self, v: T) -> T {
        return self.transforma(v);
    }
}
impl Transforma for P {
    fn transforma<T>(self, v: T) -> T = v
}
impl Transforma for Q {
    fn transforma<T>(self, v: T) -> T {
        let w: T = v;
        return w;
    }
}
fn main() -> i32 {
    let p = P { x: 2 };
    let q = Q { y: 1 };
    let a = p.transforma(4);
    let b = q.transforma(true);
    let c = p.duplica(6);
    let d = q.duplica(2.5f32);
    if b {
        return a + c + (d as i32) + p.x + q.y;
    }
    return 0;
}
'''

PROG_METODO_TIPOS = '''module t;
struct P { x: i32 }
fn id<T>(x: T) -> T = x
impl P {
    fn aplica<T>(self, x: T) -> T = id(x)
    fn segundo<T>(self, x: T) -> i32 = x[1]
}
fn main() -> i32 {
    let p = P { x: 1 };
    let a = [10, 20, 30];
    let b = p.aplica(a);
    let c = p.aplica(p);
    return b[1] + p.segundo(b) + c.x;
}
'''

PROG_METODO_VALOR = '''module t;
struct P { x: i32 }
impl P {
    fn id<T>(self, x: T) -> T = x
}
fn main() -> i32 {
    let p = P { x: 1 };
    let f = p.id;
    return f(2);
}
'''

PROG_METODO_SIN_SELF = '''module t;
struct P { x: i32 }
impl P {
    fn crea<T>(x: T) -> T = x
}
fn main() -> i32 {
    let p = P { x: 1 };
    return p.crea(3);
}
'''

PROG_TRAIT_FALTA = '''module t;
struct P { x: i32 }
trait T { fn id<U>(self, x: U) -> U; }
impl T for P { }
fn main() -> i32 {
    let p = P { x: 1 };
    return p.id(2);
}
'''

PROG_TRAIT_EXTRA = '''module t;
struct P { x: i32 }
trait T { fn id<U>(self, x: U) -> U; }
impl T for P {
    fn id<U>(self, x: U) -> U = x
    fn otro(self) -> i32 = self.x
}
fn main() -> i32 {
    let p = P { x: 1 };
    return p.id(2);
}
'''

PROG_TRAIT_FIRMA = '''module t;
struct P { x: i32 }
trait T { fn id<U>(self, x: U) -> U; }
impl T for P {
    fn id<U>(self, x: U) -> i32 = 0
}
fn main() -> i32 {
    let p = P { x: 1 };
    return p.id(2);
}
'''

PROG_TRAIT_SIN_IMPL = '''module t;
struct P { x: i32 }
trait T { fn id<U>(self, x: U) -> U; }
fn main() -> i32 {
    let p = P { x: 1 };
    return p.id(2);
}
'''

PROG_TRAIT_GENERICO = '''module t;
trait T<U> { fn id(self) -> i32; }
fn main() -> i32 = 0;
'''

PROG_IMPL_GENERICO = '''module t;
struct P { x: i32 }
impl<U> P { fn id(self) -> i32 = self.x }
fn main() -> i32 = 0;
'''

PROG_METODO_ARIDAD = '''module t;
struct P { x: i32 }
impl P {
    fn id<T>(self, x: T) -> T = x
}
fn main() -> i32 {
    let p = P { x: 1 };
    return p.id(1, 2);
}
'''

PROG_STRUCT = '''module t;
struct P { x: i32, y: i32 }
fn id<T>(x: T) -> T = x
fn primero<A, B>(a: A, b: B) -> A = a
fn campo_x<T>(p: T) -> i32 = p.x
fn main() -> i32 {
    let p = P { x: 4, y: 7 };
    let q = id(p);
    let r = id(q);
    let s = primero(q, 9);
    let t = P { x: 3, y: 5 };
    let u = campo_x(t);
    let v = primero(q, r);
    return r.x + s.y + u + v.y;
}
'''

PROG_ARRAY = '''module t;
fn id<T>(x: T) -> T = x
fn segundo<T>(x: T) -> i32 = x[1]
fn suma_indices<T>(x: T) -> i32 = x[0] + x[2]
fn main() -> i32 {
    let a = [10, 20, 30];
    let b = id(a);
    let c = [1, 2];
    let d = [4, 5];
    let e = id(c);
    let f = segundo(b);
    let g = segundo([7, 8, 9]);
    let h = suma_indices(b);
    let fl = [1.5f32, 2.5f32];
    let fl2 = id(fl);
    let fl3 = fl2[0] + fl2[1];
    let bs = [true, false];
    let bs2 = id(bs);
    if bs2[1] {
        return 0;
    }
    return b[0] + e[1] + f + g + h + (fl3 as i32);
}
'''

PROG_ARRAY_ABIERTO = '''module t;
fn ident<T>(a: [T]) -> [T] { return a; }
fn suma<T>(a: [T]) -> T = a[0]
fn par<T>(x: T) -> [T] = [x, x]
fn primero<T>(a: &[T]) -> T = a[0]
fn pone<T>(a: &mut [T], v: T) -> void { a[0] = v; }
fn main() -> i32 {
    let a: [i32; 2] = [3, 4];
    let b: [i32; 3] = [5, 6, 7];
    mut c: [i32; 3] = [1, 2, 3];
    let x = ident(a);
    let y = ident(b);
    let p = par(2);
    let z = suma(y);
    let r = primero(&a);
    pone(&mut c, 9);
    return x[0] + y[2] + p[0] + p[1] + z + r + c[0];
}
'''

PROG_MIXTO = '''module t;
struct P { x: i32, y: i32 }
fn id<T>(x: T) -> T = x
fn primero<A, B>(a: A, b: B) -> A = a
fn suma<T>(a: T, b: T) -> T = a + b
fn main() -> i32 {
    let p = P { x: 5, y: 6 };
    let q = id(p);
    let a = [1, 2, 3];
    let b = id(a);
    let c = [10, 20];
    let d = primero(c, q);
    let e = primero(p, a);
    let f = suma(1.5f32, 2.5f32);
    if id(true) {
        return q.y + b[2] + d[0] + e.x + (f as i32);
    }
    return 0;
}
'''

PROG_MISMATCH_ARRAY = '''module t;
fn suma<T>(a: T, b: T) -> T = a + b
fn main() -> i32 {
    let a = [1, 2];
    return suma(1, a) as i32;
}
'''

PROG_LONGITUD_DISTINTA = '''module t;
fn junto<T>(a: T, b: T) -> T = a
fn main() -> i32 {
    let x = junto([1, 2], [1, 2, 3]);
    return x[0];
}
'''

PROG_ARRAY_FUERA = '''module t;
fn malo<T>(x: T) -> i32 = x[5]
fn main() -> i32 {
    return malo([1, 2, 3]);
}
'''

PROG_ARRAY_CAMPO = '''module t;
fn campo<T>(x: T) -> i32 = x.y
fn main() -> i32 {
    let a = [1, 2];
    return campo(a);
}
'''

PROG_STRUCT_INDEX = '''module t;
struct P { x: i32 }
fn idx<T>(x: T) -> i32 = x[0]
fn main() -> i32 {
    let p = P { x: 1 };
    return idx(p);
}
'''

PROG_STRUCT_CAMPO = '''module t;
struct P { x: i32 }
fn id<T>(x: T) -> T = x
fn main() -> i32 {
    let p = P { x: 1 };
    let q = id(p);
    return q.z;
}
'''


PROG_STRUCT_GEN = '''module t;
struct Caja<T> { valor: T }
fn nueva<T>(x: T) -> Caja<T> = Caja { valor: x }
fn main() -> i32 {
    let a: Caja<i32> = Caja { valor: 5 };
    let b: Caja<f64> = Caja<f64> { valor: 2.5f64 };
    let c = Caja { valor: 8 };
    let d: Caja<i32> = nueva(1);
    let e = nueva(2.0f64);
    return a.valor + c.valor + d.valor + (b.valor as i32) + (e.valor as i32);
}
'''

PROG_STRUCT_GEN_ANIDADO = '''module t;
struct Caja<T> { valor: T }
struct Par<A, B> { a: A, b: B }
fn main() -> i32 {
    let p: Par<i32, Caja<f64>> = Par { a: 3, b: Caja { valor: 4.5f64 } };
    let q = Par { a: true, b: Caja { valor: 6 } };
    let c: Caja<Caja<i32>> = Caja { valor: Caja { valor: 7 } };
    if q.a {
        return p.a + (p.b.valor as i32) + q.b.valor + c.valor.valor;
    }
    return 0;
}
'''

PROG_STRUCT_GEN_OPTION = '''module t;
struct Caja<T> { valor: T }
fn main() -> i32 {
    let c: Caja<Option<i32>> = Caja { valor: Some(6) };
    match c.valor {
        Some(x) => return x,
        None => return 0,
    }
}
'''

PROG_STRUCT_GEN_ARRAY = '''module t;
struct Caja<T> { valor: T }
fn main() -> i32 {
    let c = Caja { valor: [4, 5] };
    return c.valor[0] + c.valor[1];
}
'''

PROG_GEN_SIN_ARGUMENTOS = '''module t;
struct Caja<T> { valor: T }
fn main() -> i32 {
    let c: Caja = Caja { valor: 1 };
    return 0;
}
'''

PROG_GEN_ARIDAD = '''module t;
struct Caja<T> { valor: T }
fn main() -> i32 {
    let c: Caja<i32, f64> = Caja { valor: 1 };
    return 0;
}
'''

PROG_GEN_TIPO_DESCONOCIDO = '''module t;
struct Caja<T> { valor: T }
fn main() -> i32 {
    let c: Caja<Nope> = Caja { valor: 1 };
    return 0;
}
'''

PROG_GEN_CAMPO_INCORRECTO = '''module t;
struct Caja<T> { valor: T }
fn main() -> i32 {
    let c: Caja<i32> = Caja { valor: true };
    return 0;
}
'''

PROG_GEN_RECURSIVO_DIRECTO = '''module t;
struct Nodo<T> { sig: Nodo<T> }
fn main() -> i32 = 0
'''

PROG_GEN_RECURSIVO_OPTION = '''module t;
struct Nodo<T> { sig: Option<Nodo<T>> }
fn main() -> i32 = 0
'''

PROG_GEN_RECURSIVO_MUTUO = '''module t;
struct A<T> { b: B<T> }
struct B<T> { a: A<T> }
fn main() -> i32 = 0
'''

PROG_RECURSIVO_NORMAL = '''module t;
struct A { b: B }
struct B { a: A }
fn main() -> i32 = 0
'''


def prepara(texto):
    ast = parsear(texto)
    analiza(ast)
    ir = a_ir(ast)
    return ast, ir


def sin_marcadores(ir):
    return (not re.search(r'\$T\d*', ir)
            and not re.search(r'(?m)^fn .*\bT\b', ir)
            and not re.search(r'(?m)^\s*slot .*\bT\b', ir))


def ejecuta(compilador, ruta_path, codigo, extension, args=None):
    d = tempfile.mkdtemp(prefix='genesis_mono_')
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
        r = subprocess.run([exe] + (args or []), capture_output=True, text=True)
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
    if not sin_marcadores(ir):
        fallos.append('quedan marcadores genericos en la IR')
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


def espera_error(texto, fragmento, linea=None, columna=None):
    try:
        ast = parsear(texto)
        analiza(ast)
    except ErrorTipos as e:
        if fragmento not in str(e):
            return ['mensaje %r no contiene %r' % (str(e), fragmento)]
        if linea is not None and (e.linea != linea or e.columna != columna):
            return ['ubicacion %s:%s, esperaba %s:%s' % (e.linea, e.columna, linea, columna)]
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
    return ['debia fallar (%s) y no fallo' % fragmento]


def todos_sin_marcadores():
    carpeta = os.path.join(RAIZ, 'programas')
    fallos = []
    for n in sorted(os.listdir(carpeta)):
        if not n.endswith('.gen'):
            continue
        ruta = os.path.join(carpeta, n)
        texto = open(ruta, encoding='utf-8').read()
        if re.search(r'//\s*error:', texto):
            continue
        try:
            ast = parsear_archivo(ruta)
            analiza(ast)
            ir = a_ir(ast)
        except Exception as e:
            fallos.append('%s: %s' % (n, e))
            continue
        if not sin_marcadores(ir):
            fallos.append('%s emite marcadores genericos' % n)
    return fallos


def main():
    pruebas = []
    _, ir_base = prepara(PROG_BASICO)
    for nombre in ('id__i32', 'id__bool', 'suma__i32', 'suma__f32',
                   'suma__f64', 'primero__i32_bool'):
        pruebas.append(('especializa ' + nombre, nombre in ir_base, 'nombre en IR'))
    pruebas.append(('sin marcadores basicos', sin_marcadores(ir_base), 'IR sin $T/T'))
    pruebas.append(('ejecucion tipos basicos', not probar_triple(PROG_BASICO, 22), 'C/LLVM/SSA=22'))

    _, ir_avz = prepara(PROG_AVANZADO)
    for nombre in ('id__i32', 'id__bool', 'id2__f32', 'doble__f64',
                   'suma__f64', 'aplicar__i32'):
        pruebas.append(('especializa ' + nombre, nombre in ir_avz, 'nombre en IR'))
    pruebas.append(('sin marcadores avanzados', sin_marcadores(ir_avz), 'IR sin $T/T'))
    pruebas.append(('ejecucion avanzada', not probar_triple(PROG_AVANZADO, 29), 'C/LLVM/SSA=29'))

    _, ir_cache = prepara(PROG_CACHE)
    pruebas.append(('cache una sola instancia',
                    ir_cache.count('fn id__i32(') == 1, 'sin duplicar id__i32'))
    pruebas.append(('ejecucion cache', not probar_triple(PROG_CACHE, 7), 'C/LLVM/SSA=7'))
    pruebas.append(('ejecucion string', not probar_triple(PROG_STR, 0, 'hola\n'),
                    'C/LLVM/SSA imprimen hola'))

    pruebas.append(('error tipos genericos', not espera_error(
        PROG_MISMATCH, 'no cuadra', 4, 12), 'rechaza i32 vs f32'))
    pruebas.append(('error generica como valor', not espera_error(
        PROG_GENERIC_VALUE, 'funcion generica como valor no soportada', 4, 13),
        'rechaza id como valor'))
    pruebas.append(('error generico no inferido', not espera_error(
        PROG_UNBOUND, 'no se puede inferir', 4, 12), 'rechaza T sin enlace'))
    pruebas.append(('error metodo generico como valor', not espera_error(
        PROG_METODO_VALOR, 'metodo generico como valor no soportado', 8, 13), 'rechaza p.id sin llamar'))
    pruebas.append(('error metodo generico sin self', not espera_error(
        PROG_METODO_SIN_SELF, 'metodo generico sin self no soportado', 4, 5), 'rechaza metodo sin self'))
    pruebas.append(('error trait falta metodo', not espera_error(
        PROG_TRAIT_FALTA, 'falta el metodo id', 4, 1), 'rechaza impl incompleto'))
    pruebas.append(('error trait metodo extra', not espera_error(
        PROG_TRAIT_EXTRA, 'metodo otro no declarado en el trait', 6, 5), 'rechaza metodo ajeno al trait'))
    pruebas.append(('error trait firma distinta', not espera_error(
        PROG_TRAIT_FIRMA, 'no coincide con el trait', 5, 5), 'rechaza firma incompatible'))
    pruebas.append(('error trait sin impl', not espera_error(
        PROG_TRAIT_SIN_IMPL, 'no tiene el metodo id', 6, 12), 'rechaza llamada sin impl'))
    pruebas.append(('error trait generico', not espera_syntax_error(
        PROG_TRAIT_GENERICO, 'trait generico no soportado'), 'rechaza trait<U>'))
    pruebas.append(('error impl generico', not espera_syntax_error(
        PROG_IMPL_GENERICO, 'impl generico no soportado'), 'rechaza impl<U>'))
    pruebas.append(('error metodo aridad', not espera_error(
        PROG_METODO_ARIDAD, 'espera 1 argumentos, le das 2', 8, 12), 'rechaza args de metodo'))
    _, ir_struct = prepara(PROG_STRUCT)
    for nombre in ('id__P', 'primero__P_i32', 'primero__P_P', 'campo_x__P'):
        pruebas.append(('especializa ' + nombre, nombre in ir_struct, 'nombre en IR'))
    pruebas.append(('sin marcadores structs', sin_marcadores(ir_struct), 'IR sin $T/T'))
    pruebas.append(('ejecucion structs genericos', not probar_triple(PROG_STRUCT, 21), 'C/LLVM/SSA=21'))

    _, ir_arr = prepara(PROG_ARRAY)
    for nombre in ('id__array_i32_3', 'id__array_i32_2', 'id__array_f32_2',
                   'id__array_bool_2', 'segundo__array_i32_3', 'suma_indices__array_i32_3'):
        pruebas.append(('especializa ' + nombre, nombre in ir_arr, 'nombre en IR'))
    pruebas.append(('cache array misma longitud',
                    ir_arr.count('fn id__array_i32_3(') == 1, 'sin duplicar id__array_i32_3'))
    pruebas.append(('cache segundo array',
                    ir_arr.count('fn segundo__array_i32_3(') == 1, 'una instancia para b y literal'))
    pruebas.append(('sin marcadores arrays', sin_marcadores(ir_arr), 'IR sin $T/T'))
    pruebas.append(('ejecucion arrays genericos', not probar_triple(PROG_ARRAY, 84), 'C/LLVM/SSA=84'))

    _, ir_ab = prepara(PROG_ARRAY_ABIERTO)
    for nombre in ('ident__i32(', 'ident__i32_2(', 'suma__i32(',
                   'par__i32(', 'primero__i32(', 'pone__i32('):
        pruebas.append(('especializa array abierto ' + nombre,
                        nombre in ir_ab, 'nombre en IR'))
    pruebas.append(('sin __None en arrays abiertos',
                    '__None' not in ir_ab and '__array__' not in ir_ab and
                    sin_marcadores(ir_ab), 'IR con longitudes concretas'))
    pruebas.append(('ejecucion arrays abiertos genericos',
                    not probar_triple(PROG_ARRAY_ABIERTO, 31),
                    'C/LLVM/SSA=31'))

    _, ir_mixto = prepara(PROG_MIXTO)
    for nombre in ('id__P', 'id__array_i32_3', 'id__bool',
                   'primero__array_i32_2_P', 'primero__P_array_i32_3', 'suma__f32'):
        pruebas.append(('especializa mixto ' + nombre, nombre in ir_mixto, 'nombre en IR'))
    pruebas.append(('sin marcadores mixto', sin_marcadores(ir_mixto), 'IR sin $T/T'))
    pruebas.append(('ejecucion mixto', not probar_triple(PROG_MIXTO, 28), 'C/LLVM/SSA=28'))

    _, ir_mimpl = prepara(PROG_METODO_IMPL)
    for nombre in ('P_id__i32', 'P_id__bool', 'P_suma__i32', 'P_suma__f32',
                   'P_con_self__i32', 'P_usa__i32_bool'):
        pruebas.append(('especializa ' + nombre, nombre in ir_mimpl, 'nombre en IR'))
    pruebas.append(('cache metodo id__i32',
                    ir_mimpl.count('fn P_id__i32(') == 1, 'sin duplicar P_id__i32'))
    pruebas.append(('sin plantilla P_id', 'fn P_id(' not in ir_mimpl, 'no emite plantilla'))
    pruebas.append(('sin marcadores metodo impl', sin_marcadores(ir_mimpl), 'IR sin $T/T'))
    pruebas.append(('ejecucion metodo impl', not probar_triple(PROG_METODO_IMPL, 34), 'C/LLVM/SSA=34'))

    _, ir_mtr = prepara(PROG_METODO_TRAIT)
    for nombre in ('P_transforma__i32', 'Q_transforma__bool', 'P_duplica__i32', 'Q_duplica__f32'):
        pruebas.append(('especializa ' + nombre, nombre in ir_mtr, 'nombre en IR'))
    pruebas.append(('sin marcadores metodo trait', sin_marcadores(ir_mtr), 'IR sin $T/T'))
    pruebas.append(('ejecucion metodo trait', not probar_triple(PROG_METODO_TRAIT, 15), 'C/LLVM/SSA=15'))

    _, ir_mtip = prepara(PROG_METODO_TIPOS)
    for nombre in ('P_aplica__array_i32_3', 'P_aplica__P', 'P_segundo__array_i32_3',
                   'id__array_i32_3', 'id__P'):
        pruebas.append(('especializa ' + nombre, nombre in ir_mtip, 'nombre en IR'))
    pruebas.append(('sin marcadores metodo tipos', sin_marcadores(ir_mtip), 'IR sin $T/T'))
    pruebas.append(('ejecucion metodo tipos', not probar_triple(PROG_METODO_TIPOS, 41), 'C/LLVM/SSA=41'))

    pruebas.append(('error struct vs array', not espera_error(
        PROG_MISMATCH_ARRAY, 'no cuadra', 5, 12), 'rechaza i32 vs array'))
    pruebas.append(('error arrays distinta longitud', not espera_error(
        PROG_LONGITUD_DISTINTA, 'no cuadra', 4, 13), 'rechaza [i32; 2] vs [i32; 3]'))
    pruebas.append(('error indice fuera en generico', not espera_error(
        PROG_ARRAY_FUERA, 'fuera de limites', 2, 27), 'valida indice al especializar'))
    pruebas.append(('error campo sobre array generico', not espera_error(
        PROG_ARRAY_CAMPO, 'no es struct', 2, 28), 'rechaza x.y con T=array'))
    pruebas.append(('error index sobre struct generico', not espera_error(
        PROG_STRUCT_INDEX, 'no es array', 3, 26), 'rechaza x[0] con T=struct'))
    pruebas.append(('error campo inexistente tras generico', not espera_error(
        PROG_STRUCT_CAMPO, 'no tiene el campo z', 7, 12), 'rechaza q.z'))

    _, ir_sgen = prepara(PROG_STRUCT_GEN)
    for nombre in ('struct Caja__i32 { valor: i32 }',
                   'struct Caja__f64 { valor: f64 }',
                   'fn nueva__i32(', 'fn nueva__f64('):
        pruebas.append(('especializa struct gen ' + nombre,
                        nombre in ir_sgen, 'nombre canonico en IR'))
    pruebas.append(('sin plantilla struct generica',
                    'struct Caja {' not in ir_sgen and 'valor: T' not in ir_sgen,
                    'no emite plantilla ni T'))
    pruebas.append(('sin marcadores struct generico', sin_marcadores(ir_sgen),
                    'IR sin $T/T'))
    pruebas.append(('ejecucion struct generico', not probar_triple(PROG_STRUCT_GEN, 18),
                    'C/LLVM/SSA=18'))

    _, ir_sanid = prepara(PROG_STRUCT_GEN_ANIDADO)
    for nombre in ('struct Par__i32__Caja__f64 {',
                   'struct Par__bool__Caja__i32 {',
                   'struct Caja__Caja__i32 {',
                   'struct Caja__f64 {', 'struct Caja__i32 {'):
        pruebas.append(('especializa struct anidado ' + nombre, nombre in ir_sanid,
                        'nombre canonico en IR'))
    pruebas.append(('sin marcadores struct anidado', sin_marcadores(ir_sanid),
                    'IR sin $T/T'))
    pruebas.append(('ejecucion struct anidado', not probar_triple(PROG_STRUCT_GEN_ANIDADO, 20),
                    'C/LLVM/SSA=20'))

    _, ir_sopt = prepara(PROG_STRUCT_GEN_OPTION)
    pruebas.append(('especializa struct con Option',
                    'struct Caja__Option__i32 {' in ir_sopt, 'Caja__Option__i32 en IR'))
    pruebas.append(('ejecucion struct con Option', not probar_triple(PROG_STRUCT_GEN_OPTION, 6),
                    'C/LLVM/SSA=6'))

    _, ir_sarr = prepara(PROG_STRUCT_GEN_ARRAY)
    pruebas.append(('especializa struct con array',
                    'struct Caja__array__i32__2 {' in ir_sarr, 'Caja__array__i32__2 en IR'))
    pruebas.append(('ejecucion struct con array', not probar_triple(PROG_STRUCT_GEN_ARRAY, 9),
                    'C/LLVM/SSA=9'))

    pruebas.append(('error struct generico sin argumentos', not espera_error(
        PROG_GEN_SIN_ARGUMENTOS, 'necesita argumentos de tipo'), 'rechaza Caja sin <T>'))
    pruebas.append(('error aridad struct generico', not espera_error(
        PROG_GEN_ARIDAD, 'necesita 1 argumentos de tipo, le das 2'), 'rechaza Caja<i32, f64>'))
    pruebas.append(('error tipo desconocido en struct generico', not espera_error(
        PROG_GEN_TIPO_DESCONOCIDO, 'tipo desconocido Nope'), 'rechaza Caja<Nope>'))
    pruebas.append(('error campo incorrecto en struct generico', not espera_error(
        PROG_GEN_CAMPO_INCORRECTO, 'Caja<i32>.valor es i32, das bool'), 'rechaza bool en campo i32'))
    pruebas.append(('error recursion generica directa', not espera_error(
        PROG_GEN_RECURSIVO_DIRECTO, 'struct recursivo sin indireccion: Nodo'),
        'rechaza Nodo<T> con Nodo<T>'))
    pruebas.append(('error recursion generica con Option', not espera_error(
        PROG_GEN_RECURSIVO_OPTION, 'struct recursivo sin indireccion: Nodo'),
        'rechaza Nodo<T> con Option<Nodo<T>>'))
    pruebas.append(('error recursion generica mutua', not espera_error(
        PROG_GEN_RECURSIVO_MUTUO, 'struct recursivo sin indireccion'),
        'rechaza A<T>/B<T>'))
    pruebas.append(('error recursion normal mutua', not espera_error(
        PROG_RECURSIVO_NORMAL, 'struct recursivo sin indireccion: A'),
        'rechaza A/B'))
    pruebas.append(('todos los programas sin marcadores', not todos_sin_marcadores(),
                    'programas validos sin $T/T'))

    fallos = 0
    for nombre, ok, detalle in pruebas:
        if ok:
            print('OK     %-32s %s' % (nombre, detalle))
        else:
            fallos += 1
            print('FALLO  %-32s %s' % (nombre, detalle))
    print()
    print('Monomorfizacion: %d pruebas · %d fallos' % (len(pruebas), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
