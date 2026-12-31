# -*- coding: utf-8 -*-
"""GENESIS - fuzzing determinista, propiedades y diferencial generado.

Semilla fija para reproducibilidad. Cubre:
- mutaciones aleatorias del parser/semantica/IR sin excepciones internas;
- programas generados al azar con resultado calculado por un interprete de
  referencia, comparados en C, LLVM, SSA+LLVM y C optimizado;
- fuzzer diferencial de SSA crudo frente a SSA optimizado en C, LLVM, SSA y SSA-opt;
- validez de la IR optimizada y del AST JSON.
"""
import os
import random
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
from gen_tipos import ErrorTipos, analiza  # noqa: E402
from gen_efectos import analiza_efectos  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_opt import optimiza  # noqa: E402
from gen_opt_ssa import optimiza_ssa  # noqa: E402
from gen_ssa import a_ssa  # noqa: E402
from gen_verificador import ErrorIR, verificar_ir  # noqa: E402
from gen_verificador_ast import verificar_ast  # noqa: E402
from gen_c import c_de_ir  # noqa: E402
from gen_llvm import llvm_de_ir  # noqa: E402

from gen_entorno import gcc_path, clang_path, path_de, path_con, entorno_toolchain, flags_libm  # noqa: E402
GCC = gcc_path()
CLANG = clang_path()
PATH_GCC = path_de(GCC)
PATH_CLANG = path_de(CLANG)
SEMILLA = 20261223
CARPETA = os.path.join(RAIZ, 'programas')


def _textos_programas():
    textos = []
    for nombre in sorted(os.listdir(CARPETA)):
        if nombre.endswith('.gen'):
            textos.append(open(os.path.join(CARPETA, nombre),
                               encoding='utf-8').read())
    return textos


TOKENS = [
    'module', 'fn', 'main', '(', ')', '{', '}', 'let', 'mut', 'if', 'else',
    'while', 'for', 'in', '..', 'return', 'struct', 'trait', 'impl', ':',
    ';', ',', '=', '==', '+', '-', '*', '/', '%', '<', '>', '<=', '>=',
    '0', '1', '-1', 'i32', 'bool', 'true', 'false', '"x"', "'a'", 'Some',
    'None', '?', '|', '|x: i32|', 'gpu', 'cuda', '\n', '// c\n',
]


def _muta_texto(rng, texto, tokens):
    pos = rng.randrange(len(texto) + 1)
    op = rng.choice(['del', 'ins', 'rep', 'trunc'])
    if op == 'del':
        return texto[:pos] + texto[pos + rng.randint(1, 12):]
    if op == 'ins':
        return texto[:pos] + rng.choice(tokens) + texto[pos:]
    if op == 'rep':
        return texto[:pos] + rng.choice(tokens) + texto[pos + rng.randint(1, 10):]
    return texto[:pos]


def fuzz_frontend(rng, textos, casos=320):
    """Devuelve lista de fallos; solo SyntaxError/RecursionError/ErrorTipos son normales."""
    fallos = []
    for i in range(casos):
        if i % 2 == 0:
            src = ' '.join(rng.choice(TOKENS)
                           for _ in range(rng.randint(1, 35)))
        else:
            src = _muta_texto(rng, rng.choice(textos), TOKENS)
        try:
            ast = parsear(src)
        except (SyntaxError, RecursionError):
            continue
        except Exception as e:
            fallos.append(('parse', type(e).__name__, str(e)[:120], src[:120]))
            continue
        ds = verificar_ast(ast)
        if ds:
            fallos.append(('ast', ds[0].codigo, str(ds[0])[:120], src[:120]))
            continue
        try:
            analiza(ast)
        except ErrorTipos:
            continue
        except Exception as e:
            fallos.append(('semantica', type(e).__name__, str(e)[:120], src[:120]))
            continue
        ds2 = verificar_ast(ast)
        if ds2:
            fallos.append(('ast_tipado', ds2[0].codigo, str(ds2[0])[:120], src[:120]))
            continue
        try:
            ir = a_ir(ast)
        except Exception as e:
            fallos.append(('ir', type(e).__name__, str(e)[:120], src[:120]))
            continue
        try:
            ds_ir = verificar_ir(ir)
        except ErrorIR as e:
            fallos.append(('verify_errorir', type(e).__name__, str(e)[:120], src[:120]))
            continue
        except Exception as e:
            fallos.append(('verify', type(e).__name__, str(e)[:120], src[:120]))
            continue
        if ds_ir:
            fallos.append(('verify_diag', ds_ir[0].codigo,
                           str(ds_ir[0])[:120], src[:120]))
    return fallos


def _ir_de_texto(texto):
    ast = parsear(texto)
    analiza(ast)
    return a_ir(ast)


def fuzz_ir(rng, textos, casos=500):
    """Muta IR valida; verificar_ir solo puede devolver diagnosticos o ErrorIR."""
    bases = []
    for t in textos[:12]:
        try:
            ir = _ir_de_texto(t)
            if ir.strip():
                bases.append(ir)
        except Exception:
            pass
    if not bases:
        return [('sin_bases', 'no se pudo generar IR base', '', '')]
    fallos = []
    fragmentos = [
        '%t1 = const 1', '%t2 = + %t1, %t1', 'ret %t1', 'jump .L1',
        '.L1:', 'slot i32 %x', 'store %x, %t1', '%t3 = load %x',
        'fn malo() -> i32 {', '}', 'unknown', '%t9 = / %t1, %t1',
        '%t4 = phi i32 .L1: %t1, .L2: %t2', 'struct X { a: i32 }',
    ]
    for i in range(casos):
        ir = rng.choice(bases)
        lineas = ir.splitlines()
        if not lineas:
            continue
        idx = rng.randrange(len(lineas))
        op = rng.choice(['del', 'ins', 'rep', 'trunc'])
        if op == 'del':
            lineas.pop(idx)
        elif op == 'ins':
            lineas.insert(idx, '    ' + rng.choice(fragmentos))
        elif op == 'rep':
            lineas[idx] = '    ' + rng.choice(fragmentos)
        else:
            lineas = lineas[:idx]
        mut = '\n'.join(lineas)
        try:
            ds = verificar_ir(mut)
            if not isinstance(ds, list):
                fallos.append(('tipo_retorno', type(ds).__name__, mut[:120]))
        except ErrorIR:
            pass
        except Exception as e:
            fallos.append(('ir_verifier', type(e).__name__, str(e)[:120],
                           mut[:120]))
    return fallos


def _div_entera(a, b):
    q = abs(a) // abs(b)
    return -q if (a < 0) != (b < 0) else q


def _mod_entera(a, b):
    return a - _div_entera(a, b) * b


def _gen_expr(rng, x, y, profundidad=3):
    """Devuelve (fuente, valor) que cabe en i32 y solo divide por constantes."""
    if profundidad <= 0 or rng.random() < 0.3:
        if rng.random() < 0.55:
            return ('x', x) if rng.random() < 0.5 else ('y', y)
        v = rng.randint(-4, 4)
        return ('(%d)' % v, v)
    op = rng.choice(['+', '-', '*', '/', '%'])
    izq_s, izq_v = _gen_expr(rng, x, y, profundidad - 1)
    if op in ('/', '%'):
        c = rng.choice([-4, -3, -2, -1, 1, 2, 3, 4])
        der_s, der_v = '(%d)' % c, c
    else:
        der_s, der_v = _gen_expr(rng, x, y, profundidad - 1)
    if op == '+':
        val = izq_v + der_v
    elif op == '-':
        val = izq_v - der_v
    elif op == '*':
        val = izq_v * der_v
    elif op == '/':
        val = _div_entera(izq_v, der_v)
    else:
        val = _mod_entera(izq_v, der_v)
    return ('(%s %s %s)' % (izq_s, op, der_s), val)


def _programa_enum_simple(rng, idx):
    x = rng.randint(-9, 9)
    y = rng.randint(-9, 9)
    uval = rng.randint(-9, 9)
    activo = ('U', 'T', 'S')[idx % 3]
    patron_t = rng.choice(('a, b', 'a, _', '_, b'))
    if patron_t == 'a, b':
        val_t, cuerpo_t = x - y, 'println("{}", a - b)'
    elif patron_t == 'a, _':
        val_t, cuerpo_t = x, 'println("{}", a)'
    else:
        val_t, cuerpo_t = y, 'println("{}", b)'
    patron_s = rng.choice(('a, b', 'a, ..', 'b, ..', 'a: p, b: q'))
    if patron_s == 'a, b':
        val_s, cuerpo_s = x * 2 + y, 'println("{}", a * 2 + b)'
    elif patron_s == 'a, ..':
        val_s, cuerpo_s = x, 'println("{}", a)'
    elif patron_s == 'b, ..':
        val_s, cuerpo_s = y, 'println("{}", b)'
    else:
        val_s, cuerpo_s = x + y, 'println("{}", p + q)'
    if activo == 'U':
        let_e = 'let e = E::U;'
        esperado = uval
    elif activo == 'T':
        let_e = 'let e = E::T(%d, %d);' % (x, y)
        esperado = val_t
    else:
        let_e = 'let e = E::S { a: %d, b: %d };' % (x, y)
        esperado = val_s
    brazos = [
        '        E::U => println("{}", %d),' % uval,
        '        E::T(%s) => %s,' % (patron_t, cuerpo_t),
        '        E::S { %s } => %s,' % (patron_s, cuerpo_s),
    ]
    rng.shuffle(brazos)
    fuente = '''module t;
enum E { U, T(i32, i32), S { a: i32, b: i32 } }
fn main() -> i32 {
    %s
    match e {
%s
    }
    return 0;
}
''' % (let_e, '\n'.join(brazos))
    return ('enum_%d' % idx, fuente, esperado)


def _programa_enum_anidado(rng, idx):
    x = rng.randint(-9, 9)
    y = rng.randint(-9, 9)
    z = rng.randint(-9, 9)
    uval = rng.randint(-9, 9)
    activo = ('U', 'Par', 'ConNada', 'ConCon', 'ConPar')[idx % 5]
    patron_par = rng.choice(('E::Par((a, b), c)', 'E::Par((a, b), _)'))
    if patron_par == 'E::Par((a, b), c)':
        val_par = x * 10 + y + z
        cuerpo_par = 'println("{}", a * 10 + b + c)'
    else:
        val_par = x * 10 + y
        cuerpo_par = 'println("{}", a * 10 + b)'
    if activo == 'U':
        let_e, esperado = 'let e = E::U;', uval
    elif activo == 'Par':
        let_e = 'let e = E::Par((%d, %d), %d);' % (x, y, z)
        esperado = val_par
    elif activo == 'ConNada':
        let_e = 'let e = E::Con { c: Caja::Nada, t: (%d, "k") };' % z
        esperado = z
    elif activo == 'ConCon':
        let_e = 'let e = E::Con { c: Caja::Con(%d), t: (%d, "k") };' % (x, z)
        esperado = x * 10 + z
    else:
        let_e = 'let e = E::Con { c: Caja::Par(%d, %d), t: (%d, "k") };' % (
            x, y, z)
        esperado = x - y
    brazos = [
        '        E::U => println("{}", %d),' % uval,
        '        %s => %s,' % (patron_par, cuerpo_par),
        '        E::Con { c: Caja::Nada, t: (n, s) } => println("{}", n),',
        '        E::Con { c: Caja::Con(v), t: (n, s) } => println("{}", v * 10 + n),',
        '        E::Con { c: Caja::Par(v, w), .. } => println("{}", v - w),',
    ]
    rng.shuffle(brazos)
    fuente = '''module t;
enum Caja { Nada, Con(i32), Par(i32, i32) }
enum E { U, Par((i32, i32), i32), Con { c: Caja, t: (i32, str) } }
fn main() -> i32 {
    %s
    match e {
%s
    }
    return 0;
}
''' % (let_e, '\n'.join(brazos))
    return ('enum_anidado_%d' % idx, fuente, esperado)


def genera_programas(seed=SEMILLA, n_expr=3, n_for=2, n_enum=3, n_anidado=5):
    rng = random.Random(seed)
    casos = []
    operadores_cmp = ['<', '>', '<=', '>=', '==', '!=']
    for i in range(n_expr):
        x = rng.randint(-4, 4)
        y = rng.randint(-4, 4)
        expr_s, expr_v = _gen_expr(rng, x, y)
        cmp_op = rng.choice(operadores_cmp)
        cond = {'<': x < y, '>': x > y, '<=': x <= y, '>=': x >= y,
                '==': x == y, '!=': x != y}[cmp_op]
        d = rng.randint(1, 9)
        esperado = expr_v + d if cond else expr_v - d
        fuente = '''module t;
fn main() -> i32 {
    let x = %d;
    let y = %d;
    mut r = %s;
    if x %s y {
        r += %d;
    } else {
        r -= %d;
    }
    println("{}", r);
    return 0;
}
''' % (x, y, expr_s, cmp_op, d, d)
        casos.append(('expr_%d' % i, fuente, esperado))
    for i in range(n_for):
        n = rng.randint(1, 7)
        c = rng.randint(-3, 3)
        d = rng.randint(-5, 5)
        esperado = sum(k * c + d for k in range(n))
        fuente = '''module t;
fn main() -> i32 {
    mut s = 0;
    for i in 0..%d {
        s += i * %d + %d;
    }
    println("{}", s);
    return 0;
}
''' % (n, c, d)
        casos.append(('for_%d' % i, fuente, esperado))
    for i in range(n_enum):
        casos.append(_programa_enum_simple(rng, i))
    for i in range(n_anidado):
        casos.append(_programa_enum_anidado(rng, i))
    return casos


def genera_diferencial_ssa(seed, n=8):
    """Genera programas validos para el fuzzer diferencial crudo vs SSA-opt."""
    rng = random.Random(seed)
    casos = []
    for i in range(n):
        x = rng.randint(-9, 9)
        y = rng.randint(-9, 9)
        if i % 2 == 0:
            expr_s, _ = _gen_expr(rng, x, y, profundidad=4)
            n_for = rng.randint(1, 6)
            c = rng.randint(-3, 3)
            d = rng.randint(-5, 5)
            k = rng.randint(1, 9)
            fuente = '''module t;
fn calc(x: i32, y: i32) -> i32 {
    mut r = %s;
    for i in 0..%d {
        r += i * %d + %d;
    }
    if r %% 2 == 0 {
        r += %d;
    } else {
        r -= %d;
    }
    return r;
}
fn main() -> i32 {
    let x = %d;
    let y = %d;
    let r = calc(x, y);
    println("{}", r);
    return 0;
}
''' % (expr_s, n_for, c, d, k, k, x, y)
        else:
            n_for = rng.randint(1, 6)
            c = rng.randint(-3, 3)
            k = rng.randint(1, 9)
            fuente = '''module t;
fn calc(n: i32) -> i32 {
    let mut a = [%d, %d, %d];
    mut r = 0;
    for i in 0..n {
        a[1] = a[0] + i * %d;
        r += a[1] - a[2];
    }
    return r;
}
fn main() -> i32 {
    let r = calc(%d);
    println("{}", r);
    return 0;
}
''' % (x, y, k, c, n_for)
        casos.append(('dif_%d' % i, fuente))
    return casos


def genera_negativos_enums(seed=SEMILLA + 7):
    rng = random.Random(seed)
    a = rng.randint(-9, 9)
    b = rng.randint(-9, 9)
    casos = [
        ('variante_inexistente',
         '''module t;
enum Color { Rojo, Verde }
fn main() -> i32 {
    let v = %d;
    let c = Color::Rojo;
    match c {
        Color::Azul => println("{}", v),
        _ => println("otro"),
    }
    return 0;
}
''' % a, 'Color no tiene la variante Azul'),
        ('match_no_exhaustivo',
         '''module t;
enum Color { Rojo, Verde, Azul }
fn main() -> i32 {
    let c = Color::Rojo;
    match c {
        Color::Rojo => println("{}", %d),
        Color::Azul => println("azul"),
    }
    return 0;
}
''' % a, 'match no exhaustivo sobre Color: falta Verde'),
        ('variante_duplicada',
         '''module t;
enum Color { Rojo, Verde }
fn main() -> i32 {
    let c = Color::Rojo;
    match c {
        Color::Rojo => println("{}", %d),
        Color::Rojo => println("otro"),
        _ => println("x"),
    }
    return 0;
}
''' % a, 'patron Rojo duplicado en match'),
        ('aridad_incorrecta',
         '''module t;
enum E { Par(i32, i32) }
fn main() -> i32 {
    let e = E::Par(%d, %d);
    match e {
        E::Par(p) => println("{}", p),
        _ => println("x"),
    }
    return 0;
}
''' % (a, b), 'patron E::Par espera 2 variables, le das 1'),
        ('campo_desconocido',
         '''module t;
enum E { Con { a: i32 } }
fn main() -> i32 {
    let e = E::Con { a: %d };
    match e {
        E::Con { a, z } => println("{} {}", a, z),
        _ => println("x"),
    }
    return 0;
}
''' % a, 'E::Con no tiene el campo z'),
        ('anidado_no_exhaustivo',
         '''module t;
enum A { X, Y }
enum E { Par(A), Otro }
fn main() -> i32 {
    let n = %d;
    match E::Par(A::X) {
        E::Par(A::X) => println("{}", n),
        E::Otro => println("o"),
    }
    return 0;
}
''' % a, 'match no exhaustivo sobre E'),
        ('variante_anidada_inexistente',
         '''module t;
enum Caja { Nada, Con(i32) }
enum E { Par(Caja), Otro }
fn main() -> i32 {
    let e = E::Par(Caja::Con(%d));
    match e {
        E::Par(Caja::Fantasma(x)) => println("{}", x),
        _ => println("x"),
    }
    return 0;
}
''' % a, 'Caja no tiene la variante Fantasma'),
        ('refutable_en_let',
         '''module t;
enum E { A(i32), B }
fn main() -> i32 {
    let (E::A(x), y) = (E::A(%d), %d);
    return x + y;
}
''' % (a, b), 'patron refutable no permitido en let'),
    ]
    return casos


def ejecuta(compilador, ruta_path, codigo, ext, d, nombre):
    fuente = os.path.join(d, nombre + ext)
    exe = os.path.join(d, nombre + '.exe')
    with open(fuente, 'w', encoding='utf-8') as f:
        f.write(codigo)
    env = dict(os.environ)
    env['PATH'] = ruta_path + os.pathsep + env.get('PATH', '')
    r = subprocess.run([compilador, fuente, '-o', exe] + flags_libm(),
                       capture_output=True, text=True, env=env)
    if r.returncode != 0:
        return None, 'compilacion: ' + ((r.stderr or r.stdout or '')[:200])
    r = subprocess.run([exe], capture_output=True, text=True, timeout=30)
    return r.returncode, r.stdout


def verifica_caso(nombre, fuente, esperado, d):
    errores = []
    try:
        ast = parsear(fuente)
        ds_ast = verificar_ast(ast)
        if ds_ast:
            return ['AST: %s' % ds_ast[0]]
        analiza(ast)
        efectos = analiza_efectos(ast)
        ir = a_ir(ast)
        ds_ir = verificar_ir(ir, efectos=efectos)
        if ds_ir:
            return ['IR: %s' % ds_ir[0]]
        opt = optimiza(ir)
        ds_opt = verificar_ir(opt)
        if ds_opt:
            return ['IR optimizada: %s' % ds_opt[0]]
        opt_ef = optimiza(ir, efectos=efectos)
        ds_opt_ef = verificar_ir(opt_ef, efectos=efectos)
        if ds_opt_ef:
            return ['IR optimizada con efectos: %s' % ds_opt_ef[0]]
        ssa = a_ssa(ir)
        ssa_opt_ef = optimiza_ssa(ssa, efectos=efectos)
        ds_ssa_ef = verificar_ir(ssa_opt_ef, exigir_ssa=True, efectos=efectos)
        if ds_ssa_ef:
            return ['SSA optimizada con efectos: %s' % ds_ssa_ef[0]]
    except Exception as e:
        return ['compilacion interna: %s: %s' % (type(e).__name__, e)]
    esperado_salida = str(esperado) + '\n'
    vias = [
        ('C', GCC, PATH_GCC, '.c', c_de_ir(ir)),
        ('C_opt', GCC, PATH_GCC, '.c', c_de_ir(opt)),
        ('C_opt_efe', GCC, PATH_GCC, '.c', c_de_ir(opt_ef)),
        ('LLVM', CLANG, PATH_CLANG, '.ll', llvm_de_ir(ir)),
        ('SSA', CLANG, PATH_CLANG, '.ll', llvm_de_ir(ssa)),
        ('SSA_opt_efe', CLANG, PATH_CLANG, '.ll', llvm_de_ir(ssa_opt_ef)),
    ]
    for via, comp, ruta, ext, codigo in vias:
        rc, salida = ejecuta(comp, ruta, codigo, ext, d, nombre + '_' + via)
        if rc is None:
            errores.append('%s %s' % (via, salida))
        elif rc != 0 or salida != esperado_salida:
            errores.append('%s devolvio %r/%r, esperaba %r' % (
                via, rc, salida, esperado_salida))
    return errores


def verifica_diferencial_ssa(nombre, fuente, d):
    """Compara C, LLVM, SSA crudo y SSA-opt para un programa generado."""
    try:
        ast = parsear(fuente)
        analiza(ast)
        efectos = analiza_efectos(ast)
        ir = a_ir(ast)
        ssa = a_ssa(ir)
        ssa_opt = optimiza_ssa(ssa, efectos=efectos)
        for etiqueta, texto, exigir in (
                ('IR', ir, False), ('SSA', ssa, True),
                ('SSA-opt', ssa_opt, True)):
            ds = verificar_ir(texto, exigir_ssa=exigir, efectos=efectos)
            if ds:
                return ['%s invalida: %s' % (etiqueta, ds[0])]
    except Exception as e:  # noqa: BLE001
        return ['compilacion interna: %s: %s' % (type(e).__name__, e)]
    vias = [
        ('C', GCC, PATH_GCC, '.c', c_de_ir(ir)),
        ('LLVM', CLANG, PATH_CLANG, '.ll', llvm_de_ir(ir)),
        ('SSA', CLANG, PATH_CLANG, '.ll', llvm_de_ir(ssa)),
        ('SSA-opt', CLANG, PATH_CLANG, '.ll', llvm_de_ir(ssa_opt)),
    ]
    resultados = {}
    errores = []
    for via, comp, ruta, ext, codigo in vias:
        rc, salida = ejecuta(
            comp, ruta, codigo, ext, d,
            nombre + '_' + via.lower().replace('-', ''))
        if rc is None:
            errores.append('%s %s' % (via, salida))
        else:
            resultados[via] = (rc, salida)
    if errores:
        return errores
    base = resultados['C']
    if any(resultados[v] != base for v in ('LLVM', 'SSA', 'SSA-opt')):
        return ['salidas distintas: %r' % resultados]
    return []


def verifica_negativo_enum(fuente, fragmento):
    try:
        ast = parsear(fuente)
    except Exception as e:
        return ['parse: %s: %s' % (type(e).__name__, e)]
    try:
        analiza(ast)
    except ErrorTipos as e:
        if fragmento not in str(e):
            return ['mensaje %r no contiene %r' % (str(e), fragmento)]
        if e.linea is None or e.columna is None:
            return ['error sin linea/columna: %s' % e]
        return []
    except Exception as e:
        return ['excepcion inesperada: %s: %s' % (type(e).__name__, e)]
    return ['debia fallar (%s) y no fallo' % fragmento]


def regresion_optimizacion_efectos(d):
    """Optimizar con efectos retiene llamadas y conserva la salida y el pánico."""
    # `pura` tiene ramas para que el inlining SSA no oculte la DCE: su llamada
    # muerta debe desaparecer. `imprime` y `falla` son observables y se quedan.
    fuente = '''module t;
fn pura(x: i32) -> i32 {
    if x <= 0 { return x; }
    return x;
}
fn imprime(x: i32) -> i32 { println("{}", x); return x; }
fn falla() -> i32 { panic("boom"); }
fn main() -> i32 {
    pura(9);
    imprime(5);
    falla();
    return 0;
}
'''
    try:
        ast = parsear(fuente)
        analiza(ast)
        efectos = analiza_efectos(ast)
        ir = a_ir(ast)
        opt = optimiza(ir, efectos=efectos)
        ssa_opt = optimiza_ssa(a_ssa(ir), efectos=efectos)
        if verificar_ir(opt, efectos=efectos) or verificar_ir(
                ssa_opt, exigir_ssa=True, efectos=efectos):
            return False, 'IR/SSA optimizada con efectos invalida'
        if any(re.search(r'\bcall\s+pura\(', t) for t in (opt, ssa_opt)):
            return False, 'la llamada pura no se elimino'
        faltan = [fn for fn in ('imprime', 'falla')
                  if not re.search(r'\bcall\s+%s\(' % fn, opt)
                  or not re.search(r'\bcall\s+%s\(' % fn, ssa_opt)]
        if faltan:
            return False, 'se eliminaron llamadas: %r' % faltan
        base = ejecuta(GCC, PATH_GCC, c_de_ir(ir), '.c', d, 'ef_base')
        copt = ejecuta(GCC, PATH_GCC, c_de_ir(opt), '.c', d, 'ef_copt')
        sopt = ejecuta(CLANG, PATH_CLANG, llvm_de_ir(ssa_opt), '.ll', d, 'ef_sopt')
        esperado = (1, '5\nPANIC: boom\n')
        if not (base == copt == sopt == esperado):
            return False, 'salida C=%r C-opt=%r SSA-opt=%r' % (base, copt, sopt)
        return True, 'C/SSA-opt con efectos retienen imprime/falla y conservan salida y panico'
    except Exception as e:
        return False, '%s: %s' % (type(e).__name__, str(e)[:160])


def main():
    pruebas = []
    textos = _textos_programas()

    # Fuzzing del frontend: determinista, mismo seed = mismos fallos.
    rng1 = random.Random(SEMILLA)
    f1 = fuzz_frontend(rng1, textos)
    pruebas.append((not f1, 'fuzz frontend 320 entradas sin fallos %r' % (f1[:2],)))

    rng2 = random.Random(SEMILLA + 1)
    f2 = fuzz_frontend(rng2, textos)
    pruebas.append((not f2, 'fuzz frontend segunda semilla sin fallos %r' % (f2[:2],)))

    # Determinismo del generador de programas.
    c1 = genera_programas(SEMILLA)
    c2 = genera_programas(SEMILLA)
    fuentes_enum = [fuente for nombre, fuente, _ in c1
                    if nombre.startswith('enum_')]
    texto_enums = '\n'.join(fuentes_enum)
    variantes_ok = all(
        marca in texto_enums for marca in (
            'let e = E::U;', 'let e = E::T(', 'let e = E::S {',
            'let e = E::Par((', 'Caja::Nada, t:', 'Caja::Con(',
            'Caja::Par('))
    pruebas.append((c1 == c2 and len(c1) == 13 and variantes_ok,
                    'generador de programas determinista (%d casos) y variantes positivas completas' % len(c1)))
    neg1 = genera_negativos_enums(SEMILLA + 7)
    neg2 = genera_negativos_enums(SEMILLA + 7)
    pruebas.append((neg1 == neg2 and len(neg1) == 8,
                    'generador de negativos enum determinista (%d casos)' % len(neg1)))

    # Fuzzing de la IR.
    rng3 = random.Random(SEMILLA + 2)
    f3 = fuzz_ir(rng3, textos)
    pruebas.append((not f3, 'fuzz verificador IR 500 mutaciones %r' % (f3[:2],)))

    # Propiedades diferenciales sobre programas generados.
    d = tempfile.mkdtemp(prefix='genesis_fuzz_')
    try:
        for nombre, fuente, esperado in c1:
            errores = verifica_caso(nombre, fuente, esperado, d)
            pruebas.append((not errores,
                            'generado %s = %s en C/C-opt/efectos/LLVM/SSA/SSA-efectos %r' % (
                                nombre, esperado, errores[:2])))
        # Fuzzer diferencial: SSA crudo y SSA-opt frente a C y LLVM.
        dif_casos = []
        for seed in (SEMILLA + 100, SEMILLA + 101):
            for nombre, fuente in genera_diferencial_ssa(seed, 8):
                dif_casos.append((seed, nombre, fuente))
        dif_errores = []
        for seed, nombre, fuente in dif_casos:
            errores = verifica_diferencial_ssa(
                '%s_%d' % (nombre, seed), fuente, d)
            if errores:
                dif_errores.append('%s: %r' % (nombre, errores[:2]))
        pruebas.append((not dif_errores,
                        'fuzz diferencial C/LLVM/SSA/SSA-opt en %d programas (SSA crudo vs SSA-opt) %r' % (
                            len(dif_casos), dif_errores[:2])))
        # Entrada degenerada segura: programa vacio no debe romper.
        try:
            ast = parsear('module t;')
            ds = verificar_ast(ast)
            analiza(ast)
            ir = a_ir(ast)
            ok = ds == [] and verificar_ir(ir) == []
        except Exception:
            ok = False
        pruebas.append((ok, 'programa solo modulo genera AST/IR valida'))
        for nombre, fuente, fragmento in neg1:
            errores = verifica_negativo_enum(fuente, fragmento)
            pruebas.append((not errores,
                            'negativo enum generado %s rechazado por %r %r' % (
                                nombre, fragmento, errores[:2])))
        pruebas.append(regresion_optimizacion_efectos(d))
    finally:
        shutil.rmtree(d, ignore_errors=True)

    fallos = 0
    for ok, detalle in pruebas:
        if ok:
            print('OK     %s' % detalle)
        else:
            fallos += 1
            print('FALLO  %s' % detalle)
    print()
    print('Fuzz y propiedades: %d pruebas · %d fallos' % (len(pruebas), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
