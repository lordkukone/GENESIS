import os
import statistics
import sys
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, 'src', 'parser'))
sys.path.insert(0, os.path.join(RAIZ, 'src', 'semantica'))
sys.path.insert(0, os.path.join(RAIZ, 'src', 'ir'))
sys.path.insert(0, os.path.join(RAIZ, 'src', 'compiler'))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from gen_parser import parsear_archivo  # noqa: E402
from gen_tipos import analiza  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_opt import optimiza  # noqa: E402
from gen_c import c_de_ir  # noqa: E402
from gen_llvm import llvm_de_ir  # noqa: E402
from gen_ssa import a_ssa  # noqa: E402
from gen_opt_ssa import optimiza_ssa  # noqa: E402

carpeta = os.path.join(RAIZ, 'tests', 'programas')
ficheros = [n for n in sorted(os.listdir(carpeta)) if n.endswith('.gen')]
intentos = int(sys.argv[1]) if len(sys.argv) > 1 else 5

# Los tests de error no llegan a IR; se excluyen del benchmark de compilacion.
validos = []
for n in ficheros:
    ruta = os.path.join(carpeta, n)
    try:
        ast = parsear_archivo(ruta)
        analiza(ast)
        a_ir(ast)
        validos.append((n, ruta))
    except Exception:
        continue

lineas = sum(len(open(ruta, encoding='utf-8').read().splitlines()) for _, ruta in validos)
programas = len(validos)


def mide(generar):
    tiempos = []
    for _ in range(intentos):
        t0 = time.perf_counter()
        for _, ruta in validos:
            ast = parsear_archivo(ruta)
            analiza(ast)
            generar(ast)
        tiempos.append(time.perf_counter() - t0)
    return tiempos


vias = [
    ('C (parser, tipos, IR, optimizador y generacion de C)',
     lambda ast: c_de_ir(optimiza(a_ir(ast)))),
    ('LLVM (parser, tipos, IR y generacion de LLVM)',
     lambda ast: llvm_de_ir(a_ir(ast))),
    ('SSA+LLVM (parser, tipos, IR, SSA y generacion de LLVM)',
     lambda ast: llvm_de_ir(a_ssa(a_ir(ast)))),
    ('SSA+LLVM optimizada (parser, tipos, IR, SSA, opt SSA y LLVM)',
     lambda ast: llvm_de_ir(optimiza_ssa(a_ssa(a_ir(ast))))),
]

print('ficheros .gen totales: %d · validos compilados: %d · lineas GENESIS: %d · ejecuciones: %d' % (
    len(ficheros), programas, lineas, intentos))
for nombre, generar in vias:
    tiempos = mide(generar)
    mediana = statistics.median(tiempos)
    minimo = min(tiempos)
    maximo = max(tiempos)
    print()
    print(nombre + ':')
    print('  tiempo mediana: %.1f ms (min %.1f ms · max %.1f ms)' % (mediana * 1000, minimo * 1000, maximo * 1000))
    print('  velocidad mediana: %.0f programas/s · %.0f lineas/s' % (programas / mediana, lineas / mediana))
    print('  rango programas/s: min %.0f · max %.0f · rango lineas/s: min %.0f · max %.0f' % (
        programas / maximo, programas / minimo, lineas / maximo, lineas / minimo))
