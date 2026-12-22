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

carpeta = os.path.join(RAIZ, 'tests', 'programas')
ficheros = [n for n in sorted(os.listdir(carpeta)) if n.endswith('.gen')]
intentos = int(sys.argv[1]) if len(sys.argv) > 1 else 5
tiempos = []
programas = 0
lineas = 0
for intento in range(intentos):
    t0 = time.perf_counter()
    programas = 0
    lineas = 0
    for n in ficheros:
        ruta = os.path.join(carpeta, n)
        texto = open(ruta, encoding='utf-8').read()
        ast = parsear_archivo(ruta)
        try:
            analiza(ast)
        except Exception:
            pass  # los tests de error son parte del conjunto
        c = c_de_ir(optimiza(a_ir(ast)))
        lineas += len(texto.splitlines())
        programas += 1
    tiempos.append(time.perf_counter() - t0)

mediana = statistics.median(tiempos)
minimo = min(tiempos)
maximo = max(tiempos)
print('programas: %d · lineas GENESIS: %d · ejecuciones: %d' % (programas, lineas, intentos))
print('tiempo mediana: %.1f ms (min %.1f ms · max %.1f ms)' % (mediana * 1000, minimo * 1000, maximo * 1000))
print('velocidad mediana: %.0f programas/s · %.0f lineas/s' % (programas / mediana, lineas / mediana))
print('rango programas/s: min %.0f · max %.0f · rango lineas/s: min %.0f · max %.0f' % (
    programas / maximo, programas / minimo, lineas / maximo, lineas / minimo))
