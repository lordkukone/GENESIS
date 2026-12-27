# -*- coding: utf-8 -*-
"""Paridad del piloto stage1/gen_ssa.gen contra gen_ssa.py.

Corpus: tests/paridad_buffy/ir/cfg_*.ir y tests/paridad_buffy/ssa/*.ssa
Comando exacto: PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_ssa.py
"""
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(RAIZ, 'tests')
sys.path.insert(0, TESTS)

import paridad_buffy  # noqa: E402


def parsear_salida(texto):
    res = {}
    archivo = None
    lineas = []
    for linea in texto.splitlines():
        if not linea:
            continue
        if linea.startswith('FICHERO|'):
            archivo = linea[len('FICHERO|'):]
            res[archivo] = None
            lineas = []
        elif archivo is None:
            continue
        elif linea.startswith('ERROR|'):
            res[archivo] = {'error': linea[len('ERROR|'):]}
        elif linea.startswith('L|'):
            lineas.append(linea[len('L|'):])
            if res[archivo] is None:
                res[archivo] = lineas
    for archivo in list(res):
        if res[archivo] is None:
            res[archivo] = ''
        elif isinstance(res[archivo], list):
            res[archivo] = '\n'.join(res[archivo])
    return res


def main():
    cli = os.path.join(RAIZ, 'src', 'tools', 'gen_cli.py')
    programa = os.path.join(RAIZ, 'stage1', 'gen_ssa.gen')
    r = subprocess.run([sys.executable, cli, 'run', programa, '--via', 'c'],
                       cwd=RAIZ, capture_output=True, text=True, encoding='utf-8')
    if r.returncode != 0:
        print('FALLA gen_ssa.gen rc=%d' % r.returncode)
        print(r.stderr.strip())
        return 1
    obtenido = parsear_salida(r.stdout)
    esperado = paridad_buffy.actual_ssa()
    fallos = 0
    for archivo in sorted(esperado):
        if archivo not in obtenido:
            print('FALLA %-24s falta en la salida del port' % archivo)
            fallos += 1
            continue
        d = paridad_buffy._diferencia(obtenido[archivo], esperado[archivo])
        if d:
            print('FALLA %-24s %s' % (archivo, d))
            fallos += 1
        else:
            if isinstance(esperado[archivo], dict):
                print('OK    %-24s error' % archivo)
            else:
                print('OK    %-24s %d lineas' % (
                    archivo, len(esperado[archivo].split('\n'))))
    for archivo in sorted(obtenido):
        if archivo not in esperado:
            print('FALLA %-24s sobra en la salida del port' % archivo)
            fallos += 1
    print('TOTAL=%d FALLOS=%d' % (len(esperado), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
