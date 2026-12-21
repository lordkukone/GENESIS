import os
import sys
import time

RAIZ = r'G:\GENESIS'
sys.path.insert(0, os.path.join(RAIZ, 'src', 'parser'))
sys.path.insert(0, os.path.join(RAIZ, 'src', 'semantica'))
sys.path.insert(0, os.path.join(RAIZ, 'src', 'ir'))
sys.path.insert(0, os.path.join(RAIZ, 'src', 'compiler'))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from gen_parser import parsear  # noqa: E402
from gen_tipos import analiza  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_opt import optimiza  # noqa: E402
from gen_c import c_de_ir  # noqa: E402

carpeta = os.path.join(RAIZ, 'tests', 'programas')
lineas = 0
programas = 0
t0 = time.time()
for n in sorted(os.listdir(carpeta)):
    if not n.endswith('.gen'):
        continue
    texto = open(os.path.join(carpeta, n), encoding='utf-8').read()
    ast = parsear(texto)
    try:
        analiza(ast)
    except Exception:
        pass  # los tests de error son parte del conjunto
    c = c_de_ir(optimiza(a_ir(ast)))
    lineas += len(texto.splitlines())
    programas += 1
dt = time.time() - t0
print('programas: %d · lineas GENESIS: %d · tiempo: %.1f ms' % (programas, lineas, dt * 1000))
print('velocidad: %.0f programas/s · %.0f lineas/s' % (programas / dt, lineas / dt))
