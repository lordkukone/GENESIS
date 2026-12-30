# -*- coding: utf-8 -*-
"""GENESIS runtime distribuido (v0.1).
Ejecuta un programa GENESIS repartido entre los nodos del laboratorio
(i9 local + i7 por WinRM) y junta los resultados.

Uso:
   python gen_runtime.py programa.gen [--nodos 2] [--total 1000000]
El programa debe imprimir lineas "PARCIAL <numero>".
"""
import os
import re
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(RAIZ, '..')
sys.path.insert(0, os.path.join(SRC, 'parser'))
sys.path.insert(0, os.path.join(SRC, 'semantica'))
sys.path.insert(0, os.path.join(SRC, 'ir'))
sys.path.insert(0, os.path.join(SRC, 'compiler'))
sys.path.insert(0, SRC)
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from gen_parser import parsear_archivo  # noqa: E402
from gen_tipos import analiza  # noqa: E402
from gen_efectos import analiza_efectos  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_opt import optimiza  # noqa: E402
from gen_c import c_de_ir  # noqa: E402
from gen_entorno import gcc_path, entorno_con, flags_libm  # noqa: E402

GCC = gcc_path()
# El nodo remoto y su carpeta compartida se configuran por entorno; no hay
# direcciones ni rutas internas fijas en el codigo.
NODO_REMOTO = os.environ.get('GENESIS_RUNTIME_NODO', '')
CARPETA_REMOTA = os.environ.get('GENESIS_RUNTIME_CARPETA', '')


def compila(ruta_gen):
    ast = parsear_archivo(ruta_gen)
    analiza(ast)
    efectos = analiza_efectos(ast)
    from gen_verificador import exige_ir_valida
    ir = a_ir(ast)
    exige_ir_valida(ir, efectos=efectos)
    ir = optimiza(ir, efectos=efectos)
    exige_ir_valida(ir, efectos=efectos)
    c = c_de_ir(ir)
    d = tempfile.mkdtemp(prefix='genesis_rt_')
    fuente = os.path.join(d, 'prog.c')
    exe = os.path.join(d, 'prog.exe')
    open(fuente, 'w', encoding='utf-8').write(c)
    env = entorno_con(GCC)
    r = subprocess.run([GCC, fuente, '-O2', '-o', exe] + flags_libm(), capture_output=True, text=True, env=env)
    if r.returncode != 0:
        raise SystemExit('gcc fallo: ' + (r.stderr or '')[:300])
    return exe


def parcial(texto):
    m = re.search(r'PARCIAL\s+(-?\d+)', texto or '')
    return int(m.group(1)) if m else None


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    ruta = sys.argv[1]
    nodos = 2
    if '--nodos' in sys.argv:
        nodos = int(sys.argv[sys.argv.index('--nodos') + 1])
    total = 1000000
    if '--total' in sys.argv:
        total = int(sys.argv[sys.argv.index('--total') + 1])

    exe = compila(ruta)
    print('compilado:', exe)
    trozo = total // nodos

    t0 = subprocess.run([exe, '0', str(trozo)], capture_output=True, text=True)
    p0 = parcial(t0.stdout)
    print('i9 local  0..%d -> PARCIAL %s' % (trozo, p0))
    suma = p0 or 0

    nodos_efectivos = 1
    if nodos >= 2 and NODO_REMOTO and CARPETA_REMOTA:
        import shutil
        destino = os.path.join(CARPETA_REMOTA, 'reparto.exe')
        shutil.copy(exe, destino)
        remoto = os.path.join(CARPETA_REMOTA, 'reparto.exe')
        cmd = ("Invoke-Command -ComputerName %s -ScriptBlock { & '%s' %d %d }"
               % (NODO_REMOTO, remoto, trozo, trozo))
        r = subprocess.run(['powershell', '-NoProfile', '-Command', cmd], capture_output=True, text=True)
        p1 = parcial(r.stdout)
        print('nodo remoto %d..%d -> PARCIAL %s' % (trozo, 2 * trozo, p1))
        suma += p1 or 0
        nodos_efectivos = 2
    elif nodos >= 2:
        print('aviso: nodo remoto no configurado (GENESIS_RUNTIME_NODO/GENESIS_RUNTIME_CARPETA); solo local')

    esperado = sum(range(0, trozo * nodos_efectivos))
    if nodos_efectivos == 2:
        esperado = sum(range(0, trozo)) + sum(range(trozo, 2 * trozo))
    print()
    print('SUMA DE NODOS:', suma)
    print('ESPERADO .....:', esperado)
    print('CORRECTO .....:', suma == esperado)
    return 0 if suma == esperado else 2


if __name__ == '__main__':
    sys.exit(main())
