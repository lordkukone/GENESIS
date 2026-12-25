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
from correr_diferencial import compara_vias  # noqa: E402
from arnes import panico_correcto  # noqa: E402

ENV = dict(os.environ)
ENV['PATH'] = (r'C:\msys64\mingw64\bin;C:\Program Files\LLVM\bin;'
               + ENV.get('PATH', ''))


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
        ir, _ = prepara(fuente)
        d = tempfile.mkdtemp(prefix='genesis_mem_')
        try:
            r_c, r_ll, r_ssa = compara_vias(ir, d, ENV, prefijo)
        finally:
            shutil.rmtree(d, ignore_errors=True)
        esperado = (codigo, salida) if salida is not None else None
        ok = r_c == r_ll == r_ssa and r_c[0] == codigo
        if esperado is not None:
            ok = ok and r_c == esperado
        detalle = 'C=%r LLVM=%r SSA=%r' % (r_c, r_ll, r_ssa)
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


NEG_PRESTAMO_MUT_DENTRO = '''module t;
fn main() -> i32 {
    mut x = 1;
    if true {
        let m = &mut x;
        x = 2;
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

PROG_SOMBRA = '''module t;
fn f(x: i32) -> i32 {
    let x = x + 1;
    return x;
}
fn main() -> i32 {
    let x = 1;
    if true {
        let x = 2;
        println("{}", x);
    }
    for x in 0..2 {
        println("{}", x);
    }
    println("{} {}", x, f(1));
    return 0;
}
'''


def main():
    pruebas = []

    for nombre, fuente, codigo, prefijo, salida in (
        ('asignacion indexada y compuesta', PROG_ARRAY_MUT, 21, 'arr', '9\n'),
        ('indice dinamico en bucle', PROG_DINAMICO, 15, 'din', None),
        ('campos e indices anidados', PROG_ANIDADO, 73, 'ani', None),
        ('copia de array sin alias', PROG_COPIA_ARRAY, 109, 'cpa', None),
        ('copia de struct sin alias', PROG_COPIA_STRUCT, 19, 'cps', None),
        ('sombra de variables en bloques y for', PROG_SOMBRA, 0, 'som',
         '2\n0\n1\n1 2\n'),
    ):
        ok, nombre, detalle = probar_ejecucion(nombre, fuente, codigo, prefijo, salida)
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

    ef2 = analiza_efectos(parsear(NEG_PRESTAMO_MUT_DENTRO))
    # El prestamo mut vivo dentro de un bloque se resuelve a la raiz `x`: las
    # escrituras quedan en el ambito del prestamo y no hay bucles compartidos.
    loop2 = ef2['bucles'][0] if ef2['bucles'] else {}
    pruebas.append((
        'x' in ef2['funciones']['main']['escrituras'] and not ef2['bucles'],
        'prestamo mut en bloque: escrituras sin bucles',
        'escrituras=%r bucles=%r' % (
            ef2['funciones']['main']['escrituras'], ef2['bucles'])))

    ef2 = analiza_efectos(parsear(NEG_EFECTOS_LOOP))
    loop2 = ef2['bucles'][0] if ef2['bucles'] else {}
    pruebas.append((
        'a' in ef2['funciones']['main']['escrituras']
        and 'a' in loop2.get('escrituras_compartidas', []),
        'efectos registran escritura indexada',
        'escrituras=%r conflictos=%r' % (
            ef2['funciones']['main']['escrituras'],
            loop2.get('escrituras_compartidas'))))


    fallos = 0
    for ok, nombre, detalle in pruebas:
        if ok:
            print('OK     %-44s %s' % (nombre, detalle))
        else:
            fallos += 1
            print('FALLO  %-44s %s' % (nombre, detalle))
    print()
    print('Memoria y ownership: %d pruebas · %d fallos' % (len(pruebas), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
