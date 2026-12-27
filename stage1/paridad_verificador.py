# -*- coding: utf-8 -*-
"""Paridad del piloto stage1/gen_verificador.gen contra gen_verificador.py.

Corpus: tests/paridad_buffy/ir/*.ir y tests/paridad_buffy/ssa/*.ssa
Comando exacto: PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_verificador.py
"""
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(RAIZ, 'tests')
sys.path.insert(0, TESTS)

import paridad_buffy  # noqa: E402


def _diag(txt):
   #linea|columna|codigo|mensaje
    p = txt.split('|', 3)
    if len(p) < 4:
        return None
    return {
        'fase': 'verificador',
        'codigo': p[2],
        'mensaje': p[3],
        'linea': int(p[0]),
        'columna': int(p[1]),
    }


def parsear_salida(texto):
    res = {}
    archivo = None
    for linea in texto.splitlines():
        if not linea:
            continue
        if linea.startswith('FICHERO|'):
            archivo = linea[len('FICHERO|'):]
            res[archivo] = {'normal': [], 'ssa': []}
            continue
        if archivo is None:
            continue
        if linea.startswith('N|') or linea.startswith('S|'):
            d = _diag(linea[2:])
            if d is not None:
                clave = 'normal' if linea[0] == 'N' else 'ssa'
                res[archivo][clave].append(d)
    return res


def main():
    cli = os.path.join(RAIZ, 'src', 'tools', 'gen_cli.py')
    programa = os.path.join(RAIZ, 'stage1', 'gen_verificador.gen')
    r = subprocess.run([sys.executable, cli, 'run', programa, '--via', 'c'],
                       cwd=RAIZ, capture_output=True, text=True, encoding='utf-8')
    if r.returncode != 0:
        print('FALLA gen_verificador.gen rc=%d' % r.returncode)
        print(r.stderr.strip())
        return 1
    obtenido = parsear_salida(r.stdout)
    esperado = paridad_buffy.actual_verificador()
    fallos = 0
    for archivo in sorted(esperado):
        if archivo not in obtenido:
            print('FALLA %-28s falta en la salida del port' % archivo)
            fallos += 1
            continue
        d = paridad_buffy._diferencia(obtenido[archivo], esperado[archivo])
        if d:
            print('FALLA %-28s %s' % (archivo, d))
            fallos += 1
        else:
            print('OK    %-28s normal=%d ssa=%d' % (
                archivo, len(esperado[archivo]['normal']),
                len(esperado[archivo]['ssa'])))
    for archivo in sorted(obtenido):
        if archivo not in esperado:
            print('FALLA %-28s sobra en la salida del port' % archivo)
            fallos += 1
    print('TOTAL=%d FALLOS=%d' % (len(esperado), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
