# -*- coding: utf-8 -*-
"""GENESIS - bateria de tests por la via SSA + LLVM (clang).
Para cada programa .gen: AST -> tipos -> IR -> SSA con phi -> verificador (modo SSA)
-> LLVM -> clang -> ejecutar y comprobar el resultado esperado.
Uso: python correr_tests_ssa.py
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
from gen_parser import parsear, parsear_archivo, tiene_main  # noqa: E402
from gen_tipos import ErrorTipos, analiza  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_ssa import a_ssa  # noqa: E402
from gen_verificador import verificar_ir  # noqa: E402
from gen_c import c_de_ir  # noqa: E402
from gen_llvm import llvm_de_ir  # noqa: E402
from arnes import argumentos, esperado, panico_correcto, ubicacion_correcta  # noqa: E402

from gen_entorno import gcc_path, clang_path, path_de, path_con, entorno_toolchain, flags_libm  # noqa: E402
CLANG = clang_path()
GCC = gcc_path()
CARPETA = os.path.join(RAIZ, 'programas')

REGRESIONES = [
    {'nombre': 'ssa_token_en_cadena',
     'ir': '''fn main() -> i32 {
    slot i32 %i
    %t1 = const 0
    store %i, %t1
.L1:
    %t2 = load %i
    %t3 = const 3
    %t4 = < %t2, %t3
    brfalse %t4, .L2
    %t5 = load %i
    %t6 = const 1
    %t7 = + %t5, %t6
    store %i, %t7
    %t8 = const "%t999"
    println %t8
    jump .L1
.L2:
    %t9 = load %i
    ret %t9
}''',
     'rc': 3, 'contiene': ['const "%t999"', '= phi i32'], 'no_contiene': ['%t1000'],
     'salida': '%t999'},
    {'nombre': 'ssa_bool_cero_false',
     'ir': '''fn main() -> i32 {
    slot bool %b
    %t1 = boolconst 1
    brfalse %t1, .L2
.L1:
    %t2 = boolconst 1
    store %b, %t2
    jump .L3
.L2:
    jump .L3
.L3:
    %t3 = load %b
    brfalse %t3, .L4
    %t4 = const 1
    ret %t4
.L4:
    %t5 = const 0
    ret %t5
}''',
     'rc': 1, 'contiene': ['= phi bool', 'false'], 'no_contiene': []},
    {'nombre': 'ssa_preheader',
     'ir': '''fn main() -> i32 {
.L1:
    %t1 = const 5
    ret %t1
}''',
     'rc': 5, 'contiene': ['jump .L1', '.L1:'], 'no_contiene': []},
    {'nombre': 'ssa_entry_explicito',
     'ir': '''fn main() -> i32 {
entry:
    %t1 = const 6
    ret %t1
}''',
     'rc': 6, 'contiene': ['ret %t1'], 'no_contiene': ['jump entry']},
    {'nombre': 'ssa_assert_falla',
     'ir': '''fn main() -> i32 {
    %t1 = boolconst 0
    assert %t1
    %t2 = const 0
    ret %t2
}''',
     'rc': 1, 'salida': 'ASSERT FALLIDO'},
]


REGRESIONES_FUENTE = [
    {'nombre': 'ssa_struct_phi',
     'fuente': '''module t;
struct P { x: i32 }
fn crear(x: i32) -> P = P { x: x }
fn valor(p: P) -> i32 = p.x
fn main() -> i32 {
    mut p = crear(1);
    if valor(p) == 1 {
        p = crear(5);
    }
    return valor(p);
}
''',
     'rc': 5, 'contiene': ['phi P'], 'no_contiene': ['store %p,']},
    {'nombre': 'ssa_array_phi',
     'fuente': '''module t;
fn id<T>(x: T) -> T = x
fn segundo<T>(a: T) -> i32 = a[1]
fn main() -> i32 {
    mut a = id([1, 2]);
    if segundo(a) == 2 {
        a = id([7, 9]);
    }
    return segundo(a);
}
''',
     'rc': 9, 'contiene': ['phi array__i32__2'],
     'no_contiene': ['slot array__i32__2 %a']},
    {'nombre': 'ssa_fn_phi',
     'fuente': '''module t;
fn uno(x: i32) -> i32 = x + 1
fn diez(x: i32) -> i32 = x + 10
fn aplicar(f: fn, x: i32) -> i32 = f(x)
fn main() -> i32 {
    mut f = uno;
    if aplicar(f, 0) == 1 {
        f = diez;
    }
    return aplicar(f, 0);
}
''',
     'rc': 10, 'contiene': ['phi fn'],
     'no_contiene': ['store %f,']},
    {'nombre': 'ssa_fn_valor_sin_phi',
     'fuente': '''module t;
fn restar(a: i32, b: i32) -> i32 = a - b
fn aplicar2(f: fn, x: i32, y: i32) -> i32 = f(x, y)
fn main() -> i32 {
    let f = restar;
    return aplicar2(f, 10, 3);
}
''',
     'rc': 7, 'contiene': ['global %restar'],
     'no_contiene': ['store %f,']},
    {'nombre': 'ssa_aggregate_memoria',
     'fuente': '''module t;
struct P { x: i32 }
fn main() -> i32 {
    mut p = P { x: 1 };
    p.x = 7;
    return p.x;
}
''',
     'rc': 7, 'contiene': ['zero P', '= setfield ', '= getfield '],
     'no_contiene': ['slot ', 'load ', 'store ', 'setfield %p', 'getfield %p']},
    {'nombre': 'ssa_array_memoria',
     'fuente': '''module t;
fn main() -> i32 {
    mut a = [1, 2];
    a[0] = 7;
    return a[0];
}
''',
     'rc': 7, 'contiene': ['zero array__i32__2', '= setindex ', '= getindex '],
     'no_contiene': ['slot ', 'load ', 'store ', 'setindex %a', 'getindex %a']},
    {'nombre': 'ssa_fn_llamada_memoria',
     'fuente': '''module t;
fn doble(x: i32) -> i32 = x * 2
fn main() -> i32 {
    let f = doble;
    return f(5);
}
''',
     'rc': 10, 'contiene': ['firma_fn t', '= call %t'],
     'no_contiene': ['slot ', 'firma_fn f:', 'call f(']},
    {'nombre': 'ssa_struct_mutacion_phi',
     'fuente': '''module t;
struct P { x: i32, y: i32 }
fn main() -> i32 {
    mut p = P { x: 1, y: 2 };
    let q = p;
    if q.x == 1 {
        p.x = 7;
    }
    p.y = 9;
    return p.x + p.y;
}
''',
     'rc': 16, 'contiene': ['phi P', 'zero P', '= setfield ', '= getfield '],
     'no_contiene': ['slot ', 'load ', 'store ']},
    {'nombre': 'ssa_array_dinamico',
     'fuente': '''module t;
fn main() -> i32 {
    mut a = [1, 2, 3];
    for i in 0..3 {
        a[i] = i * 2;
    }
    let k = 2;
    return a[k] + a[0] + a[1];
}
''',
     'rc': 6, 'contiene': ['phi array__i32__3', 'zero array__i32__3',
                           '= setindex ', '= getindex '],
     'no_contiene': ['slot ', 'load ', 'store ']},
    {'nombre': 'ssa_fn_llamada_indirecta_phi',
     'fuente': '''module t;
fn uno(x: i32) -> i32 = x + 1
fn diez(x: i32) -> i32 = x + 10
fn main() -> i32 {
    mut f = uno;
    if f(0) == 1 {
        f = diez;
    }
    return f(5);
}
''',
     'rc': 15, 'contiene': ['phi fn', '= call %', 'firma_fn t'],
     'no_contiene': ['slot ', 'load ', 'store ', 'call f(']},
    {'nombre': 'ssa_fn_parametro_llamada',
     'fuente': '''module t;
fn doble(x: i32) -> i32 = x * 2
fn aplicar(f: fn, x: i32) -> i32 = f(x)
fn main() -> i32 = aplicar(doble, 6)
''',
     'rc': 12, 'contiene': ['call %f('],
     'no_contiene': ['slot ', 'load ', 'store ', 'firma_fn p_f']},
    {'nombre': 'closure_captura_escape',
     'fuente': '''module t;
fn sumador(a: i32) -> fn(i32) -> i32 {
    return |x: i32| x + a;
}
fn main() -> i32 {
    mut a = 10;
    let f = sumador(a);
    let g = |x: i32| x + a;
    a = 100;
    return f(g(5)) - 10;
}
''',
     'rc': 15, 'contiene': ['make_closure', 'call %'],
     'no_contiene': ['slot __env_lambda']},
    {'nombre': 'closure_argumento_phi',
     'fuente': '''module t;
fn doble(x: i32) -> i32 = x * 2
fn aplicar(f: fn, x: i32) -> i32 = f(x)
fn main() -> i32 {
    let k = 7;
    mut f = |x: i32| x + k;
    if f(0) == 7 {
        f = |x: i32| x + k + 1;
    }
    return aplicar(f, 5);
}
''',
     'rc': 13, 'contiene': ['phi fn', 'firma_fn t', 'make_closure'],
     'no_contiene': ['slot ', 'load ', 'store ']},
    {'nombre': 'closure_option_enum',
     'fuente': '''module t;
enum Op { Suma(fn(i32, i32) -> i32), Nada }
fn crear(a: i32, ok: bool) -> Option<fn(i32) -> i32> {
    if ok {
        return Some(|x: i32| x + a);
    }
    return None;
}
fn usar(o: Op, a: i32, b: i32) -> i32 {
    match o {
        Op::Suma(f) => return f(a, b),
        Op::Nada => return 0,
    }
}
fn main() -> i32 {
    let o = Op::Suma(|x: i32, y: i32| x + y);
    let base = usar(o, 4, 5);
    match crear(10, true) {
        Some(f) => return f(base),
        None => return 0,
    }
}
''',
     'rc': 19, 'contiene': ['make_closure', 'firma_fn'],
     'no_contiene': []},
    {'nombre': 'closure_param_sombra_ref',
     'fuente': '''module t;
fn main() -> i32 {
    let x = 1;
    let r = &x;
    let b = 2;
    let f = |r: i32| r + b;
    return f(5) + r;
}
''',
     'rc': 8, 'contiene': ['make_closure'], 'no_contiene': []},
    {'nombre': 'closure_match_sombra_ref',
     'fuente': '''module t;
fn main() -> i32 {
    let x = 1;
    let r = &x;
    let b = 2;
    let f = |p: (i32, i32)| {
        match p {
            (r, y) => { return r + y + b; }
        }
    };
    return f((1, 2)) + r;
}
''',
     'rc': 6, 'contiene': ['make_closure'], 'no_contiene': []},
    {'nombre': 'closure_anidada_captura',
     'fuente': '''module t;
fn main() -> i32 {
    let a = 10;
    let f = |x: i32| x + a;
    let g = |y: i32| f(y) + 1;
    return g(5);
}
''',
     'rc': 16, 'contiene': ['make_closure'], 'no_contiene': []},
    {'nombre': 'closure_cero_args',
     'fuente': '''module t;
fn main() -> i32 {
    let k = 3;
    let f = || k + 2;
    let g = || 5;
    return f() + g();
}
''',
     'rc': 10, 'contiene': [], 'no_contiene': []},
    {'nombre': 'closure_void_inferida',
     'fuente': '''module t;
fn ejecutar(f: fn, x: i32) { let y = x + 1; f(x); }
fn main() -> i32 {
    ejecutar(|x: i32| { let y = x + 1; }, 7);
    return 9;
}
''',
     'rc': 9, 'contiene': [], 'no_contiene': []},
    {'nombre': 'closure_retorno_anidado',
     'fuente': '''module t;
fn aplicar(f: fn, x: i32) -> i32 = f(x)
fn main() -> i32 {
    return aplicar(|x: i32| { if x > 0 { return x; } }, 5);
}
''',
     'rc': 5, 'contiene': [], 'no_contiene': []},
    {'nombre': 'closure_sombra_fn_global',
     'fuente': '''module t;
fn f(x: i32) -> i32 = x * 100
fn usar(f: fn, x: i32) -> i32 = f(x)
fn doble(x: i32) -> i32 = x * 2
fn main() -> i32 {
    let g = doble;
    return usar(g, 5) + usar(|x: i32| x + 1, 5);
}
''',
     'rc': 16, 'contiene': [], 'no_contiene': []},
    {'nombre': 'closure_desugar_sombra_param',
     'fuente': '''module t;
fn f(x: i32) -> i32 = x * 100
fn usar(f: fn(i32) -> i32, x: i32) -> i32 {
    let r = f(x);
    let f = |y: i32| y + 1;
    return r + f(x);
}
fn doble(x: i32) -> i32 = x * 2
fn main() -> i32 {
    let g = doble;
    return usar(g, 5);
}
''',
     'rc': 16, 'contiene': [], 'no_contiene': []},
]


def corre_fuente(caso):
    try:
        ast = parsear(caso['fuente'])
        analiza(ast)
        ir = a_ir(ast)
        ssa = a_ssa(ir)
        diags = verificar_ir(ssa, exigir_ssa=True)
        if diags:
            return 'FALLO', 'IR SSA invalida: ' + str(diags[0])[:120]
        for texto in caso.get('contiene', []):
            if texto not in ssa:
                return 'FALLO', 'falta en SSA: ' + texto
        for texto in caso.get('no_contiene', []):
            if texto in ssa:
                return 'FALLO', 'no deberia estar en SSA: ' + texto
        vias = [
            ('C', GCC, c_de_ir(ir), '.c', path_de(GCC) + os.pathsep),
            ('LLVM', CLANG, llvm_de_ir(ir), '.ll', path_de(CLANG) + os.pathsep),
            ('SSA+LLVM', CLANG, llvm_de_ir(ssa), '.ll', path_de(CLANG) + os.pathsep),
        ]
        d = tempfile.mkdtemp(prefix='genesis_ssa_val_')
        try:
            for nombre, compilador, codigo, ext, ruta_path in vias:
                src = os.path.join(d, 'p_' + nombre.replace('+', '_') + ext)
                exe = os.path.join(d, 'p_' + nombre.replace('+', '_') + '.exe')
                open(src, 'w', encoding='utf-8').write(codigo)
                env = dict(os.environ)
                env['PATH'] = ruta_path + env.get('PATH', '')
                r = subprocess.run([compilador, src, '-o', exe] + flags_libm(), capture_output=True, text=True, env=env)
                if r.returncode != 0:
                    motivo = [l for l in (r.stderr or '').splitlines() if 'error' in l]
                    return 'FALLO', nombre + ': ' + (motivo[0] if motivo else (r.stderr or 'fallo')[:100])
                r = subprocess.run([exe], capture_output=True, text=True)
                if r.returncode != caso['rc']:
                    return 'FALLO', '%s devolvio %s, esperaba %d' % (nombre, r.returncode, caso['rc'])
            return 'OK', 'C/LLVM/SSA devuelven %d' % caso['rc']
        finally:
            shutil.rmtree(d, ignore_errors=True)
    except Exception as e:
        return 'FALLO', 'generacion: ' + type(e).__name__ + ': ' + str(e)[:100]


def corre_uno(ruta):
    texto = open(ruta, encoding='utf-8').read()
    tipo, valor = esperado(texto)
    if tipo == 'error':
        codigo, linea, columna = valor
        try:
            analiza(parsear(texto))
            return 'FALLO', 'debia fallar y no fallo (%s)' % codigo, 0
        except ErrorTipos as e:
            if not ubicacion_correcta(e, valor):
                return 'FALLO', 'error en %s:%s, esperaba %s:%s (%s)' % (
                    e.linea, e.columna, linea, columna, str(e)[:80]), 0
            return 'OK', 'fallo correcto: ' + str(e)[:60], 0
    try:
        ast = parsear_archivo(ruta)
        if not tiene_main(ast):
            return 'OK', 'biblioteca (sin main): se salta', 0
        analiza(ast)
        ir = a_ir(ast)
        ssa = a_ssa(ir)
        diags = verificar_ir(ssa, exigir_ssa=True)
        if diags:
            return 'FALLO', 'IR SSA invalida: ' + str(diags[0])[:120], 0
        nphis = len(re.findall(r'= phi ', ssa))
        ll = llvm_de_ir(ssa)
    except Exception as e:
        return 'FALLO', 'generacion: ' + type(e).__name__ + ': ' + str(e)[:100], 0
    d = tempfile.mkdtemp(prefix='genesis_ssa_')
    src = os.path.join(d, 'p.ll')
    exe = os.path.join(d, 'p.exe')
    open(src, 'w', encoding='utf-8').write(ll)
    env = dict(os.environ)
    env['PATH'] = path_con(CLANG, base=env.get('PATH', ''))
    r = subprocess.run([CLANG, src, '-o', exe] + flags_libm(), capture_output=True, text=True, env=env)
    if r.returncode != 0:
        motivo = [l for l in (r.stderr or '').splitlines() if 'error' in l]
        return 'FALLO', 'clang: ' + (motivo[0] if motivo else (r.stderr or 'fallo')[:100]), nphis
    r = subprocess.run([exe] + argumentos(texto), capture_output=True, text=True)
    if tipo == 'panico':
        salida = (r.stdout or '') + (r.stderr or '')
        if not panico_correcto(r.returncode, salida, valor):
            return 'FALLO', 'no hubo panico esperado (rc=%s, salida=%r)' % (r.returncode, salida[:120]), nphis
        return 'OK', 'panico correcto: ' + valor, nphis
    if r.returncode != valor:
        return 'FALLO', 'devolvio %s, esperaba %d' % (r.returncode, valor), nphis
    return 'OK', 'devuelve %d' % r.returncode, nphis


def corre_regresion(caso):
    try:
        ssa = a_ssa(caso['ir'])
        diags = verificar_ir(ssa, exigir_ssa=True)
        if diags:
            return 'FALLO', 'IR SSA invalida: ' + str(diags[0])[:120]
        for texto in caso.get('contiene', []):
            if texto not in ssa:
                return 'FALLO', 'falta en SSA: ' + texto
        for texto in caso.get('no_contiene', []):
            if texto in ssa:
                return 'FALLO', 'no deberia estar en SSA: ' + texto
        ll = llvm_de_ir(ssa)
        d = tempfile.mkdtemp(prefix='genesis_ssa_reg_')
        try:
            src = os.path.join(d, 'p.ll')
            exe = os.path.join(d, 'p.exe')
            open(src, 'w', encoding='utf-8').write(ll)
            env = dict(os.environ)
            env['PATH'] = path_de(CLANG) + os.pathsep + env.get('PATH', '')
            r = subprocess.run([CLANG, src, '-o', exe] + flags_libm(), capture_output=True, text=True, env=env)
            if r.returncode != 0:
                motivo = [l for l in (r.stderr or '').splitlines() if 'error' in l]
                return 'FALLO', 'clang: ' + (motivo[0] if motivo else (r.stderr or 'fallo')[:100])
            r = subprocess.run([exe], capture_output=True, text=True)
            if r.returncode != caso['rc']:
                return 'FALLO', 'devolvio %s, esperaba %d' % (r.returncode, caso['rc'])
            salida = (r.stdout or '') + (r.stderr or '')
            if caso.get('salida') is not None and caso['salida'] not in salida:
                return 'FALLO', 'salida sin %r: %r' % (caso['salida'], salida[:80])
            if caso.get('salida') is not None:
                return 'OK', 'salida=%r rc=%d' % (caso['salida'], r.returncode)
            return 'OK', 'devuelve %d' % r.returncode
        finally:
            shutil.rmtree(d, ignore_errors=True)
    except Exception as e:
        return 'FALLO', 'generacion: ' + type(e).__name__ + ': ' + str(e)[:100]


def main():
    fallos = 0
    total = 0
    phis = 0
    for n in sorted(os.listdir(CARPETA)):
        if not n.endswith('.gen'):
            continue
        total += 1
        estado, detalle, nphi = corre_uno(os.path.join(CARPETA, n))
        phis += nphi
        if estado != 'OK':
            fallos += 1
        print('%-13s %-26s %s%s' % (estado, n, detalle, ('  [%d phi]' % nphi) if nphi else ''))
    fallos_reg = 0
    print()
    for caso in REGRESIONES:
        estado, detalle = corre_regresion(caso)
        if estado != 'OK':
            fallos_reg += 1
        print('%-13s regresion %-24s %s' % (estado, caso['nombre'], detalle))
    fallos_val = 0
    print()
    for caso in REGRESIONES_FUENTE:
        estado, detalle = corre_fuente(caso)
        if estado != 'OK':
            fallos_val += 1
        print('%-13s valor %-26s %s' % (estado, caso['nombre'], detalle))
    print()
    print('SSA+LLVM: %d OK · %d FALLO · %d nodos phi generados' % (total - fallos, fallos, phis))
    print('Regresiones SSA: %d/%d OK' % (len(REGRESIONES) - fallos_reg, len(REGRESIONES)))
    print('Regresiones SSA de valores: %d/%d OK' % (
        len(REGRESIONES_FUENTE) - fallos_val, len(REGRESIONES_FUENTE)))
    return 1 if (fallos or fallos_reg or fallos_val) else 0


if __name__ == '__main__':
    sys.exit(main())
