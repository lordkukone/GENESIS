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

GCC = r'C:\msys64\mingw64\bin\gcc.exe'
CLANG = r'C:\Program Files\LLVM\bin\clang.exe'
PATH_GCC = r'C:\msys64\mingw64\bin'
PATH_CLANG = r'C:\Program Files\LLVM\bin'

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

PROG_GENERIC_METHOD = '''module t;
struct P { x: i32 }
impl P {
    fn id<T>(self, x: T) -> T = x
}
fn main() -> i32 {
    let p = P { x: 1 };
    return p.id(2);
}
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
        env['PATH'] = ruta_path + ';' + env.get('PATH', '')
        r = subprocess.run([compilador, fuente, '-o', exe],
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
    pruebas.append(('error metodo generico', not espera_error(
        PROG_GENERIC_METHOD, 'metodo generico no soportado aun'), 'rechaza metodo generico'))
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
