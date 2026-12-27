# -*- coding: utf-8 -*-
"""Paridad del piloto stage1/gen_cfg.gen contra gen_cfg.py.

Corpus: tests/paridad_buffy/ir/cfg_*.ir
Comando exacto: PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_cfg.py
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


def parsear_salida(texto):
    res = {}
    archivo = None
    fn = None
    bloque = None
    con_error = False
    for linea in texto.splitlines():
        if not linea:
            continue
        if linea.startswith('FICHERO|'):
            archivo = linea[len('FICHERO|'):]
            res[archivo] = {}
            fn = None
            bloque = None
            con_error = False
        elif con_error:
            continue
        elif linea.startswith('ERROR|'):
            res[archivo] = {'error': linea[len('ERROR|'):]}
            fn = None
            bloque = None
            con_error = True
        elif linea.startswith('FN|'):
            fn = {
                'bloques': [],
                'entrada': None,
                'alcanzables': [],
                'dom': {},
                'idom': {},
                'fronteras': {},
                'arbol': {},
            }
            res[archivo][linea[len('FN|'):]] = fn
            bloque = None
        elif fn is None:
            continue
        elif linea.startswith('NB|'):
            continue
        elif linea.startswith('ENTRADA|'):
            fn['entrada'] = linea[len('ENTRADA|'):]
        elif linea.startswith('B|'):
            bloque = {'nombre': linea[len('B|'):], 'lineas': [],
                      'succ': [], 'pred': []}
            fn['bloques'].append(bloque)
        elif linea.startswith('L|'):
            bloque['lineas'].append(linea[len('L|'):])
        elif linea.startswith('S|'):
            bloque['succ'] = _lista(linea[len('S|'):])
        elif linea.startswith('P|'):
            bloque['pred'] = _lista(linea[len('P|'):])
        elif linea.startswith('A|'):
            fn['alcanzables'] = _lista(linea[len('A|'):])
        elif linea.startswith(('D|', 'I|', 'F|', 'T|')):
            clave = linea[0]
            resto = linea[2:]
            nombre, _, valor = resto.partition('|')
            if clave == 'D':
                fn['dom'][nombre] = sorted(_lista(valor))
            elif clave == 'I':
                fn['idom'][nombre] = None if valor == '-' else valor
            elif clave == 'F':
                fn['fronteras'][nombre] = sorted(_lista(valor))
            else:
                fn['arbol'][nombre] = sorted(_lista(valor))
    return res


def main():
    cli = os.path.join(RAIZ, 'src', 'tools', 'gen_cli.py')
    programa = os.path.join(RAIZ, 'stage1', 'gen_cfg.gen')
    r = subprocess.run([sys.executable, cli, 'run', programa, '--via', 'c'],
                       cwd=RAIZ, capture_output=True, text=True, encoding='utf-8')
    if r.returncode != 0:
        print('FALLA gen_cfg.gen rc=%d' % r.returncode)
        print(r.stderr.strip())
        return 1
    obtenido = parsear_salida(r.stdout)
    esperado = paridad_buffy.actual_cfg()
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
            print('OK    %-16s %d funciones' % (archivo, len(esperado[archivo])))
    for archivo in sorted(obtenido):
        if archivo not in esperado:
            print('FALLA %-16s sobra en la salida del port' % archivo)
            fallos += 1
    print('TOTAL=%d FALLOS=%d' % (len(esperado), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
