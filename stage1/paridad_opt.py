# -*- coding: utf-8 -*-
"""Paridad del port stage1/gen_opt_ssa.gen contra gen_opt_ssa.py.

Corpus: tests/paridad_buffy/ssa/opt_*.ssa
Comando exacto: PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_opt.py
"""
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(RAIZ, 'tests')
sys.path.insert(0, TESTS)

import paridad_buffy  # noqa: E402


def _texto(lineas, flag):
    t = '\n'.join(lineas)
    if flag:
        t += '\n'
    return t


def parsear_salida(texto):
    res = {}
    archivo = None
    seccion = None
    lineas = []

    def cierra():
        if archivo is None or seccion is None:
            return
        tipo, nombre, cambios, flag = seccion
        t = _texto(lineas, flag)
        if tipo == 'sec':
            res[archivo][nombre] = {'texto': t, 'cambios': cambios}
        else:
            res[archivo][nombre] = t

    for linea in texto.splitlines():
        if linea.startswith('FICHERO|'):
            cierra()
            archivo = linea[len('FICHERO|'):]
            res[archivo] = {}
            seccion = None
            lineas = []
            continue
        if archivo is None:
            continue
        if linea.startswith('SEC|'):
            cierra()
            p = linea.split('|')
            seccion = ('sec', p[1], int(p[2]), int(p[3]))
            lineas = []
        elif linea.startswith('OPT|'):
            cierra()
            p = linea.split('|')
            seccion = ('opt', p[1], 0, int(p[2]))
            lineas = []
        elif linea.startswith('L|') and seccion is not None:
            lineas.append(linea[len('L|'):])
    cierra()
    return res


def main():
    cli = os.path.join(RAIZ, 'src', 'tools', 'gen_cli.py')
    programa = os.path.join(RAIZ, 'stage1', 'gen_opt_ssa.gen')
    r = subprocess.run([sys.executable, cli, 'run', programa, '--via', 'c'],
                       cwd=RAIZ, capture_output=True, text=True, encoding='utf-8')
    if r.returncode != 0:
        print('FALLA gen_opt_ssa.gen rc=%d' % r.returncode)
        print(r.stderr.strip())
        return 1
    obtenido = parsear_salida(r.stdout)
    esperado = paridad_buffy.actual_optimizador()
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
            print('OK    %-20s pliega=%d alias=%d muertos=%d inline=%d egraph=%d' % (
                archivo,
                esperado[archivo]['pliega']['cambios'],
                esperado[archivo]['alias']['cambios'],
                esperado[archivo]['muertos']['cambios'],
                esperado[archivo]['inline']['cambios'],
                esperado[archivo]['egraph']['cambios']))
    for archivo in sorted(obtenido):
        if archivo not in esperado:
            print('FALLA %-20s sobra en la salida del port' % archivo)
            fallos += 1
    print('TOTAL=%d FALLOS=%d' % (len(esperado), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
