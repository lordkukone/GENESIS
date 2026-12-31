# -*- coding: utf-8 -*-
"""GENESIS - fuzzing del verificador con los constructos nuevos (prestamos, NLL,
&self/&mut self, move, spawn/await, Vec). Determinista (semilla fija).
Solo son normales: ErrorSintaxis, ErrorTipos, ErrorIR. Cualquier otra excepcion = fallo.
"""
import os
import random
import sys

RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(RAIZ, '..', 'src')
sys.path.insert(0, os.path.join(SRC, 'parser'))
sys.path.insert(0, os.path.join(SRC, 'semantica'))
sys.path.insert(0, os.path.join(SRC, 'ir'))
sys.path.insert(0, os.path.join(SRC, 'compiler'))

from gen_parser import parsear, ErrorSintaxis  # noqa: E402
from gen_tipos import ErrorTipos, analiza  # noqa: E402
from gen_verificador_ast import verificar_ast  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_verificador import ErrorIR, verificar_ir  # noqa: E402

CABEZA = """module fz;
struct C { v: i32 }
impl C {
    fn lee(&self) -> i32 { return self.v; }
    fn inc(&mut self) -> i32 { self.v += 1; return self.v; }
}
fn trabajo() -> i32 { return 7; }
fn main() -> i32 {
"""
COLA = """    return 0;
}
"""
SENTENCIAS = [
    "    mut c = C { v: 1 };",
    "    let c = C { v: 1 };",
    "    let _r = c.lee();",
    "    let _r = c.inc();",
    "    c.inc();",
    "    let _b = &c;",
    "    let _m = &mut c;",
    "    let _b2 = c.v;",
    "    c.v = 5;",
    "    let _t = spawn trabajo();",
    "    let _a = await _t;",
    "    await _t;",
    "    mut v: Vec<i32> = Vec<i32>::nuevo();",
    "    v.push(1);",
    "    v.len();",
    "    let _z = v;",
    "    let _q = trabajo();",
    "    v = Vec<i32>::nuevo();",
    "    if _r > 0 { c.v = 2; }",
    "    if _b2 == 0 { let _x = v.len(); }",
]


def genera(rng):
    n = rng.randint(2, 10)
    cuerpo = "\n".join(rng.choice(SENTENCIAS) for _ in range(n))
    return CABEZA + cuerpo + "\n" + COLA


def prueba(src):
    try:
        ast = parsear(src)
    except ErrorSintaxis:
        return None
    except Exception as e:
        return ('parse', type(e).__name__, str(e)[:120])
    ds = verificar_ast(ast)
    if ds:
        return ('ast', ds[0].codigo, str(ds[0])[:120])
    try:
        analiza(ast)
    except ErrorTipos:
        return None
    except Exception as e:
        return ('semantica', type(e).__name__, str(e)[:120])
    try:
        ir = a_ir(ast)
    except Exception as e:
        return ('ir', type(e).__name__, str(e)[:120])
    try:
        verificar_ir(ir)
    except ErrorIR:
        return None
    except Exception as e:
        return ('verificador', type(e).__name__, str(e)[:120])
    return None


def main():
    rng = random.Random(20261225)
    casos = int(sys.argv[1]) if len(sys.argv) > 1 else 400
    fallos = []
    for i in range(casos):
        src = genera(rng)
        f = prueba(src)
        if f:
            fallos.append((i, f, src))
            if len(fallos) >= 8:
                break
    if fallos:
        for i, f, src in fallos[:8]:
            print("FALLO caso %d %s: %s" % (i, f[0], f[1]))
            print(src[:400])
        print("FUZZ VERIFICADOR: %d/%d fallos" % (len(fallos), casos))
        return 1
    print("FUZZ VERIFICADOR: %d casos OK" % casos)
    return 0


if __name__ == '__main__':
    sys.exit(main())
