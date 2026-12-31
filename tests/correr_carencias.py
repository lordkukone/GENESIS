# -*- coding: utf-8 -*-
"""GENESIS - suite de CARENCIAS (lo que al lenguaje le falta; hoy falla; verde cuando se implemente).

Cada programa tests/programas/carencia_*.gen lleva su "// esperado: N".
Se corre por las cuatro vias (c, llvm, ssa, ssa-opt):
  - se compila con `gen_cli.py build` a un ejecutable temporal;
  - si la compilacion falla, es PENDIENTE (carencia aun no implementada);
  - si compila, se ejecuta y se compara su codigo de salida con el esperado.

Un error de compilacion nunca cuenta como OK, aunque devuelva rc=1 y el
resultado esperado sea 1: solo se da OK cuando la compilacion termina bien en
las cuatro vias y los cuatro ejecutables devuelven exactamente lo esperado.

Uso: python correr_carencias.py
Sale con 0 si todo OK; 2 si solo hay PENDIENTES; 1 si hay FALLA.
"""
import glob
import os
import re
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.abspath(__file__))
CLI = os.path.join(RAIZ, '..', 'src', 'tools', 'gen_cli.py')
VIAS = ('c', 'llvm', 'ssa', 'ssa-opt')
ESPERADO = re.compile(r'//\s*esperado:\s*(-?\d+)')
ERROR = re.compile(
    r'\[(SYN|SEM|IR|TIPO|BKD|LLVM|GPU)[0-9A-Za-z]*\]'
    r'|Traceback'
    r'|Error\w*'
    r'|funcion no declarada'
    r'|operacion \+ entre str y str')


def corre(archivo, via):
    """Devuelve (rc, salida, error_compilacion)."""
    with tempfile.TemporaryDirectory(prefix='genesis_carencias_') as d:
        exe = os.path.join(d, 'prog.exe')
        try:
            r = subprocess.run(
                [sys.executable, CLI, 'build', archivo, '-o', exe, '--via', via],
                capture_output=True, text=True, encoding='utf-8', errors='replace',
                timeout=300)
        except Exception as e:
            return 1, str(e), True
        salida = (r.stdout + r.stderr).strip()
        if r.returncode != 0 or not os.path.isfile(exe):
            return 1, salida, True
        try:
            rp = subprocess.run([exe], capture_output=True, text=True,
                                encoding='utf-8', errors='replace', timeout=300)
        except Exception as e:
            return 1, str(e), False
        return rp.returncode, (rp.stdout + rp.stderr).strip(), False


def resumen(salida):
    lineas = [x.strip() for x in salida.splitlines() if x.strip()]
    for linea in reversed(lineas):
        if re.search(r'Error\w*:|funcion no declarada|operacion \+ entre|SE[MN]\d|SYN\d|IR\d', linea):
            return linea[-130:]
    for linea in lineas:
        if ERROR.search(linea):
            return linea[:120]
    return lineas[-1][:120] if lineas else ''


def main():
    archivos = sorted(glob.glob(os.path.join(RAIZ, 'programas', 'carencia_*.gen')))
    ok = pend = fallo = 0
    for f in archivos:
        nombre = os.path.basename(f)
        texto = open(f, encoding='utf-8').read()
        m = ESPERADO.search(texto)
        esperado = int(m.group(1)) if m else 0
        res = {v: corre(f, v) for v in VIAS}
        codes = [res[v][0] for v in VIAS]
        con_error = [res[v][2] for v in VIAS]
        if not any(con_error) and all(c == esperado for c in codes):
            ok += 1
            print(f'OK        {nombre}  (esperado {esperado})')
            continue
        if all(con_error):
            pend += 1
            print(f'PENDIENTE {nombre}  (carencia: {resumen(res["c"][1])})')
            continue
        fallo += 1
        print(f'FALLA     {nombre}  esperado {esperado}  codes={codes}')
        for v in VIAS:
            if res[v][2] or res[v][0] != esperado:
                print(f'          via {v}: rc={res[v][0]}  {resumen(res[v][1])}')
    print()
    print(f'carencias: {len(archivos)}  OK={ok}  PENDIENTES={pend}  FALLA={fallo}')
    if fallo:
        return 1
    if pend:
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
