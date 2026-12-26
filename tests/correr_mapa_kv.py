# -*- coding: utf-8 -*-
"""GENESIS - suite de Mapa<K, V> (hash map FNV, open addressing, crece x2).

Cubre:
  - Mapa<K, V> con K y V en {i32, str}; atajo Mapa<T> = Mapa<T, T> (Mapa<i32> = i32->i32)
  - nuevo, insertar/meter, obtener, contiene, quitar, len/longitud
  - claves str por CONTENIDO (hash FNV-1a + strcmp), claves construidas en runtime
  - crecimiento (rehash) con 100 claves; reemplazo de valor sin cambiar len
  - diferencial C vs LLVM vs SSA vs SSA-opt
Negativos: claves/valores no soportados, aridad de tipos, tipos de argumento.
Uso: python correr_mapa_kv.py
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
        d = tempfile.mkdtemp(prefix='genesis_mk_')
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
    ('i32_i32_clasico', r'''
module mk;
fn main() -> i32 {
    let m: Mapa<i32> = Mapa<i32>::nuevo();
    m.insertar(10, 5);
    m.insertar(20, 6);
    m.insertar(30, 7);
    mut ok = 0;
    if m.obtener(20) == 6 { ok = ok + 1; }
    if m.contiene(10) { ok = ok + 1; }
    if !m.contiene(99) { ok = ok + 1; }
    if m.len() == 3 { ok = ok + 1; }
    let q = m.quitar(20);
    if q == 6 { ok = ok + 1; }
    if m.len() == 2 { ok = ok + 1; }
    if !m.contiene(20) { ok = ok + 1; }
    println("{}", ok);
    return 0;
}
''', '7\n'),
    ('str_i32', r'''
module mk;
fn main() -> i32 {
    let m: Mapa<str, i32> = Mapa<str, i32>::nuevo();
    m.insertar("hola", 5);
    m.insertar("adios", 9);
    mut ok = 0;
    if m.obtener("hola") == 5 { ok = ok + 1; }
    if m.contiene("adios") { ok = ok + 1; }
    if !m.contiene("nada") { ok = ok + 1; }
    if m.len() == 2 { ok = ok + 1; }
    let q = m.quitar("hola");
    if q == 5 { ok = ok + 1; }
    if m.len() == 1 { ok = ok + 1; }
    println("{}", ok);
    return 0;
}
''', '6\n'),
    ('str_str', r'''
module mk;
fn main() -> i32 {
    let m: Mapa<str, str> = Mapa<str, str>::nuevo();
    m.insertar("uno", "hola");
    m.insertar("dos", "mundo");
    mut ok = 0;
    if m.obtener("uno") == "hola" { ok = ok + 1; }
    if m.obtener("dos") == "mundo" { ok = ok + 1; }
    if m.obtener("tres") == "" { ok = ok + 1; }
    if m.contiene("dos") { ok = ok + 1; }
    let q = m.quitar("uno");
    if q == "hola" { ok = ok + 1; }
    if m.len() == 1 { ok = ok + 1; }
    println("{}", ok);
    return 0;
}
''', '6\n'),
    ('i32_str', r'''
module mk;
fn main() -> i32 {
    let m = Mapa<i32, str>::nuevo();
    m.insertar(1, "a");
    m.insertar(2, "b");
    mut ok = 0;
    if m.obtener(1) == "a" { ok = ok + 1; }
    if m.obtener(2) == "b" { ok = ok + 1; }
    if m.obtener(9) == "" { ok = ok + 1; }
    let q = m.quitar(2);
    if q == "b" { ok = ok + 1; }
    if m.len() == 1 { ok = ok + 1; }
    println("{}", ok);
    return 0;
}
''', '5\n'),
    ('atajo_1_arg', r'''
module mk;
fn main() -> i32 {
    let mi: Mapa<i32> = Mapa<i32>::nuevo();
    mi.insertar(3, 4);
    let ms: Mapa<str> = Mapa<str>::nuevo();
    ms.insertar("clave", "valor");
    mut ok = 0;
    if mi.obtener(3) == 4 { ok = ok + 1; }
    if ms.obtener("clave") == "valor" { ok = ok + 1; }
    if mi.len() == 1 { ok = ok + 1; }
    if ms.len() == 1 { ok = ok + 1; }
    println("{}", ok);
    return 0;
}
''', '4\n'),
    ('reemplazo_valor', r'''
module mk;
fn main() -> i32 {
    let m = Mapa<str, i32>::nuevo();
    m.insertar("a", 1);
    m.insertar("a", 2);
    m.insertar("a", 3);
    println("{} {}", m.obtener("a"), m.len());
    return 0;
}
''', '3 1\n'),
    ('crece_100_claves', r'''
module mk;
fn main() -> i32 {
    let mut m: Mapa<str, i32> = Mapa<str, i32>::nuevo();
    mut i = 0;
    while i < 100 {
        let k = "k" + to_str(i);
        m.insertar(k, i * 2);
        i += 1;
    }
    mut ok = 0;
    if m.len() == 100 { ok += 1; }
    mut j = 0;
    while j < 100 {
        let k = "k" + to_str(j);
        if m.obtener(k) == j * 2 { ok += 1; }
        j += 1;
    }
    m.insertar("k5", 999);
    if m.obtener("k5") == 999 { ok += 1; }
    if m.len() == 100 { ok += 1; }
    let q = m.quitar("k7");
    if q == 14 { ok += 1; }
    if !m.contiene("k7") { ok += 1; }
    if m.contiene("k8") { ok += 1; }
    if m.len() == 99 { ok += 1; }
    println("{}", ok);
    return 0;
}
''', '107\n'),
    ('clave_contenido_no_puntero', r'''
module mk;
fn main() -> i32 {
    let m = Mapa<str, i32>::nuevo();
    let a = "ho" + "la";
    m.insertar("hola", 7);
    m.insertar("", 3);
    mut ok = 0;
    if m.obtener(a) == 7 { ok += 1; }
    if m.obtener("") == 3 { ok += 1; }
    if m.obtener("otro") == 0 { ok += 1; }
    if m.contiene(a) { ok += 1; }
    if !m.contiene("hola ") { ok += 1; }
    println("{}", ok);
    return 0;
}
''', '5\n'),
    ('varias_instancias', r'''
module mk;
fn main() -> i32 {
    let a = Mapa<str, i32>::nuevo();
    let b = Mapa<str, i32>::nuevo();
    a.insertar("x", 1);
    b.insertar("x", 2);
    mut ok = 0;
    if a.obtener("x") == 1 { ok += 1; }
    if b.obtener("x") == 2 { ok += 1; }
    if a.len() == 1 { ok += 1; }
    println("{}", ok);
    return 0;
}
''', '3\n'),
    ('paso_a_funcion', r'''
module mk;
struct Caja { m: Mapa<str, i32> }
fn cuenta(c: Caja, k: str) -> i32 {
    return c.m.obtener(k);
}
fn main() -> i32 {
    let m = Mapa<str, i32>::nuevo();
    m.insertar("cuenta", 42);
    let c = Caja { m: m };
    println("{}", cuenta(c, "cuenta"));
    return 0;
}
''', '42\n'),
]

NEGATIVOS = [
    ('clave_no_soportada', r'''
module mk;
fn main() -> i32 {
    let m = Mapa<f64, i32>::nuevo();
    return 0;
}
''', 'clave no soportada'),
    ('valor_no_soportado', r'''
module mk;
fn main() -> i32 {
    let m = Mapa<i32, bool>::nuevo();
    return 0;
}
''', 'valor no soportado'),
    ('aridad_tipos', r'''
module mk;
fn main() -> i32 {
    let m = Mapa<i32, i32, i32>::nuevo();
    return 0;
}
''', 'Mapa necesita 1 o 2 argumentos de tipo'),
    ('anotacion_no_coincide', r'''
module mk;
fn main() -> i32 {
    let m: Mapa<str, i32> = Mapa<i32, i32>::nuevo();
    return 0;
}
''', 'let m: anotado Mapa<str, i32>, recibe Mapa<i32, i32>'),
    ('clave_tipo_incorrecto', r'''
module mk;
fn main() -> i32 {
    let m = Mapa<str, i32>::nuevo();
    m.insertar(1, 2);
    return 0;
}
''', 'la clave es str, das i32'),
    ('valor_tipo_incorrecto', r'''
module mk;
fn main() -> i32 {
    let m = Mapa<str, i32>::nuevo();
    m.insertar("x", "y");
    return 0;
}
''', 'esperaba i32, das str'),
    ('obtener_clave_incorrecta', r'''
module mk;
fn main() -> i32 {
    let m = Mapa<str, i32>::nuevo();
    let v = m.obtener(7);
    return v;
}
''', 'la clave es str, das i32'),
    ('contiene_clave_incorrecta', r'''
module mk;
fn main() -> i32 {
    let m = Mapa<i32, i32>::nuevo();
    if m.contiene("x") { return 1; }
    return 0;
}
''', 'contiene: la clave es i32, das str'),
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
