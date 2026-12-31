# -*- coding: utf-8 -*-
"""Paridad del piloto stage1/gen_pases_ssa.gen contra gen_pases_ssa.py.

Corpus: tests/paridad_buffy/ssa/pass_*.ssa
Comando exacto: PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_pases.py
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
    seccion = None
    lineas = []
    for linea in texto.splitlines():
        if not linea:
            continue
        if linea.startswith('FICHERO|'):
            archivo = linea[len('FICHERO|'):]
            res[archivo] = {
                'sccp': {'texto': '', 'cambios': 0},
                'cse': {'texto': '', 'cambios': 0},
                'resumen': {},
            }
            seccion = None
            continue
        if archivo is None:
            continue
        if linea.startswith('SCCP|'):
            res[archivo]['sccp']['cambios'] = int(linea[len('SCCP|'):])
            seccion = 'sccp'
            lineas = []
        elif linea.startswith('CSE|'):
            res[archivo]['sccp']['texto'] = '\n'.join(lineas)
            res[archivo]['cse']['cambios'] = int(linea[len('CSE|'):])
            seccion = 'cse'
            lineas = []
        elif linea.startswith('R|'):
            res[archivo]['cse']['texto'] = '\n'.join(lineas)
            p = linea.split('|')
            claves = ['lineas', 'bloques', 'phis', 'alias',
                      'ramas', 'saltos', 'funciones', 'llamadas']
            res[archivo]['resumen'] = {
                k: int(p[i + 1]) for i, k in enumerate(claves)
            }
            seccion = None
        elif linea.startswith('L|') and seccion is not None:
            lineas.append(linea[len('L|'):])
    return res


def main():
    cli = os.path.join(RAIZ, 'src', 'tools', 'gen_cli.py')
    programa = os.path.join(RAIZ, 'stage1', 'gen_pases_ssa.gen')
    r = subprocess.run([sys.executable, cli, 'run', programa, '--via', 'c'],
                       cwd=RAIZ, capture_output=True, text=True, encoding='utf-8')
    if r.returncode != 0:
        print('FALLA gen_pases_ssa.gen rc=%d' % r.returncode)
        print(r.stderr.strip())
        return 1
    obtenido = parsear_salida(r.stdout)
    esperado = paridad_buffy.actual_pases_ssa()
    fallos = 0
    for archivo in sorted(esperado):
        if archivo not in obtenido:
            print('FALLA %-20s falta en la salida del port' % archivo)
            fallos += 1
            continue
        d = paridad_buffy._diferencia(obtenido[archivo], esperado[archivo])
        if d:
            print('FALLA %-20s %s' % (archivo, d))
            fallos += 1
        else:
            print('OK    %-20s sccp=%d cse=%d' % (
                archivo, esperado[archivo]['sccp']['cambios'],
                esperado[archivo]['cse']['cambios']))
    for archivo in sorted(obtenido):
        if archivo not in esperado:
            print('FALLA %-20s sobra en la salida del port' % archivo)
            fallos += 1
    print('TOTAL=%d FALLOS=%d' % (len(esperado), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
