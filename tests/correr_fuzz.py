# -*- coding: utf-8 -*-
"""GENESIS - fuzzing determinista, propiedades y diferencial generado.

Semilla fija para reproducibilidad. Cubre:
- mutaciones aleatorias del parser/semantica/IR sin excepciones internas;
- programas generados al azar con resultado calculado por un interprete de
  referencia, comparados en C, LLVM, SSA+LLVM y C optimizado;
- validez de la IR optimizada y del AST JSON.
"""
import json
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
from gen_ir import a_ir  # noqa: E402
from gen_opt import optimiza  # noqa: E402
from gen_ssa import a_ssa  # noqa: E402
from gen_verificador import ErrorIR, verificar_ir  # noqa: E402
from gen_verificador_ast import verificar_ast  # noqa: E402
from gen_c import c_de_ir  # noqa: E402
from gen_llvm import llvm_de_ir  # noqa: E402

GCC = r'C:\msys64\mingw64\bin\gcc.exe'
CLANG = r'C:\Program Files\LLVM\bin\clang.exe'
PATH_GCC = r'C:\msys64\mingw64\bin'
PATH_CLANG = r'C:\Program Files\LLVM\bin'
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
    """Devuelve lista de fallos; solo SyntaxError/ErrorTipos son normales."""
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
            json.dumps(ast.to_dict(), ensure_ascii=False)
        except Exception as e:
            fallos.append(('json', type(e).__name__, str(e)[:120], src[:120]))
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
    return ast, a_ir(ast)


def fuzz_ir(rng, textos, casos=500):
    """Muta IR valida; verificar_ir solo puede devolver diagnosticos o ErrorIR."""
    bases = []
    for t in textos[:12]:
        try:
            _, ir = _ir_de_texto(t)
            if ir.strip():
                bases.append(ir)
        except Exception:
            pass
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
    if val < -1000000 or val > 1000000:
        # Los limites de i32 no se alcanzan con profundidad 3 y |val|<=4,
        # pero se mantiene una guarda defensiva.
        return ('(1)', 1)
    return ('(%s %s %s)' % (izq_s, op, der_s), val)


def genera_programas(seed=SEMILLA, n_expr=3, n_for=2):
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
    return casos


def ejecuta(compilador, ruta_path, codigo, ext, d, nombre):
    fuente = os.path.join(d, nombre + ext)
    exe = os.path.join(d, nombre + '.exe')
    with open(fuente, 'w', encoding='utf-8') as f:
        f.write(codigo)
    env = dict(os.environ)
    env['PATH'] = ruta_path + ';' + env.get('PATH', '')
    r = subprocess.run([compilador, fuente, '-o', exe],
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
        ir = a_ir(ast)
        ds_ir = verificar_ir(ir)
        if ds_ir:
            return ['IR: %s' % ds_ir[0]]
        opt = optimiza(ir)
        ds_opt = verificar_ir(opt)
        if ds_opt:
            return ['IR optimizada: %s' % ds_opt[0]]
    except Exception as e:
        return ['compilacion interna: %s: %s' % (type(e).__name__, e)]
    esperado_salida = str(esperado) + '\n'
    vias = [
        ('C', GCC, PATH_GCC, '.c', c_de_ir(ir)),
        ('C_opt', GCC, PATH_GCC, '.c', c_de_ir(opt)),
        ('LLVM', CLANG, PATH_CLANG, '.ll', llvm_de_ir(ir)),
        ('SSA', CLANG, PATH_CLANG, '.ll', llvm_de_ir(a_ssa(ir))),
    ]
    for via, comp, ruta, ext, codigo in vias:
        rc, salida = ejecuta(comp, ruta, codigo, ext, d, nombre + '_' + via)
        if rc is None:
            errores.append('%s %s' % (via, salida))
        elif rc != 0 or salida != esperado_salida:
            errores.append('%s devolvio %r/%r, esperaba %r' % (
                via, rc, salida, esperado_salida))
    return errores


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
    pruebas.append((c1 == c2 and len(c1) == 5,
                    'generador de programas determinista (%d casos)' % len(c1)))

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
                            'generado %s = %s en C/C-opt/LLVM/SSA %r' % (
                                nombre, esperado, errores[:2])))
        # Entrada degenerada segura: programa vacio no debe romper.
        try:
            ast = parsear('module t;')
            ds = verificar_ast(ast)
            analiza(ast)
            ir = a_ir(ast)
            ok = ds == [] and verificar_ir(ir) == []
        except Exception as e:
            ok = False
        pruebas.append((ok, 'programa solo modulo genera AST/IR valida'))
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
