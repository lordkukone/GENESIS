# -*- coding: utf-8 -*-
"""Paridad del piloto stage1/gen_efectos.gen contra gen_efectos.py.

Corpus: tests/paridad_buffy/efectos/*.gen
Comando exacto: PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_efectos.py
"""
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(RAIZ, 'tests')
sys.path.insert(0, TESTS)

import paridad_buffy  # noqa: E402


def _lista(csv):
    if not csv:
        return []
    return [x for x in csv.split(',') if x != '']


def _bool(txt):
    return txt == '1'


def _reducciones(campo):
    res = []
    if not campo:
        return res
    for tok in campo.split(';'):
        if not tok:
            continue
        var, op, asoc, linea, col = tok.split(':')
        res.append({
            'variable': var,
            'op': op,
            'asociativa': asoc == '1',
            'linea': int(linea),
            'columna': int(col),
        })
    return res


def parsear_salida(texto):
    res = {}
    archivo = None
    for linea in texto.splitlines():
        if not linea:
            continue
        if linea.startswith('FICHERO|'):
            archivo = linea[len('FICHERO|'):]
            res[archivo] = {'funciones': {}, 'bucles': [], 'resumen': {}}
            continue
        if archivo is None:
            continue
        p = linea.split('|')
        if p[0] == 'F':
            res[archivo]['funciones'][p[1]] = {
                'pura': _bool(p[2]),
                'io': _bool(p[3]),
                'entorno': _bool(p[4]),
                'panico': _bool(p[5]),
                'panico_aritmetico': _bool(p[6]),
                'panico_indice': _bool(p[7]),
                'gpu': _bool(p[8]),
                'memoria': _bool(p[9]),
                'retorno_temprano': _bool(p[10]),
                'bucle_while': _bool(p[11]),
                'llamada_indirecta': _bool(p[12]),
                'llamadas': _lista(p[13]),
                'llamadas_indirectas': _lista(p[14]),
                'lecturas': _lista(p[15]),
                'escrituras': _lista(p[16]),
            }
        elif p[0] == 'B':
            res[archivo]['bucles'].append({
                'id': int(p[1]),
                'tipo': p[2],
                'funcion': p[3],
                'linea': int(p[4]),
                'columna': int(p[5]),
                'variable': None if p[6] == '-' else p[6],
                'paralelizable': _bool(p[7]),
                'motivos': _lista(p[8]),
                'escrituras_compartidas': _lista(p[9]),
                'reducciones': _reducciones(p[10]),
                'llamadas': _lista(p[11]),
                'lecturas': _lista(p[12]),
                'io': _bool(p[13]),
                'panico': _bool(p[14]),
                'gpu': _bool(p[15]),
            })
        elif p[0] == 'R':
            res[archivo]['resumen'] = {
                'funciones': int(p[1]),
                'funciones_puras': int(p[2]),
                'bucles': int(p[3]),
                'bucles_paralelizables': int(p[4]),
            }
    return res


def main():
    cli = os.path.join(RAIZ, 'src', 'tools', 'gen_cli.py')
    programa = os.path.join(RAIZ, 'stage1', 'gen_efectos.gen')
    r = subprocess.run([sys.executable, cli, 'run', programa, '--via', 'c'],
                       cwd=RAIZ, capture_output=True, text=True, encoding='utf-8')
    if r.returncode != 0:
        print('FALLA gen_efectos.gen rc=%d' % r.returncode)
        print(r.stderr.strip())
        return 1
    obtenido = parsear_salida(r.stdout)
    esperado = paridad_buffy.actual_efectos()
    fallos = 0
    for archivo in sorted(esperado):
        if archivo not in obtenido:
            print('FALLA %-16s falta en la salida del port' % archivo)
            fallos += 1
            continue
        d = paridad_buffy._diferencia(obtenido[archivo], esperado[archivo])
        if d:
            print('FALLA %-16s %s' % (archivo, d))
            fallos += 1
        else:
            print('OK    %-16s %d funciones' % (
                archivo, len(esperado[archivo]['funciones'])))
    for archivo in sorted(obtenido):
        if archivo not in esperado:
            print('FALLA %-16s sobra en la salida del port' % archivo)
            fallos += 1
    print('TOTAL=%d FALLOS=%d' % (len(esperado), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
