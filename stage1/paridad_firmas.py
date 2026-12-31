# -*- coding: utf-8 -*-
"""Paridad de firmas: stage1/semantica.gen (FRS ...) contra el parser Python.
Uso: python paridad_firmas.py   (exit 0 si coinciden salvo lambdas hoisted)
"""
import os
import subprocess
import sys
from collections import Counter

RAIZ = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(RAIZ, '..'))
sys.path.insert(0, os.path.join(REPO, 'src', 'parser'))
from gen_parser import parsear  # noqa: E402


INDICE_CORPUS = 'tests/programas/_indice.txt'
PREFIJO_CORPUS = 'tests/programas/'
LAMBDAS_HOISTED = {'doble': 1}


def _rutas_corpus():
    # Misma construccion que main() en stage1/semantica.gen.
    with open(os.path.join(REPO, INDICE_CORPUS), encoding='utf-8') as f:
        lineas = f.read().split('\n')
    return [PREFIJO_CORPUS + nom for nom in lineas
            if nom != '' and not nom.startswith(';')]


def _frs_python(ruta):
    with open(os.path.join(REPO, ruta), encoding='utf-8') as f:
        decls = parsear(f.read()).attrs['decls']
    nombres = []
    for d in decls:
        if d.kind == 'fn':
            nombres.append(d.attrs['nombre'])
        elif d.kind == 'impl':
            for m in d.attrs['metodos']:
                nombres.append(m.attrs['nombre'])
        elif d.kind == 'trait':
            for m in d.attrs['metodos']:
                nombres.append(m.attrs['nombre'])
    return nombres


def _bloques_salida(texto):
    bloques = []
    actual = None
    for linea in texto.splitlines():
        if linea.startswith('@@@'):
            actual = {'idx': int(linea[3:]), 'frs': []}
            bloques.append(actual)
        elif linea.startswith('FRS '):
            if actual is None:
                return None
            actual['frs'].append(linea.split()[1].split('.')[-1])
    return bloques


def main():
    sem = os.path.join(RAIZ, 'semantica.gen')
    cli = os.path.join(REPO, 'src', 'tools', 'gen_cli.py')
    r = subprocess.run([sys.executable, cli, 'run', '--via', 'c', sem],
                       cwd=REPO, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=600)
    if r.returncode != 0:
        print('FALLA semantica.gen rc=%d' % r.returncode)
        print((r.stderr or '').strip())
        return 1
    try:
        rutas = _rutas_corpus()
    except Exception as e:  # noqa: BLE001
        print('FALLA rutas corpus: %s' % e)
        return 1
    bloques = _bloques_salida(r.stdout or '')
    if bloques is None:
        print('FALLA salida de semantica.gen sin marca @@@ antes de FRS')
        return 1
    fallos = 0
    if len(bloques) != len(rutas):
        print('FALLA rutas: bloques=%d rutas=%d' % (len(bloques), len(rutas)))
        fallos += 1
    got = []
    exp = []
    for i, ruta in enumerate(rutas):
        esperadas = _frs_python(ruta)
        exp.extend(esperadas)
        if i >= len(bloques):
            print('FALLA ruta %d %s: falta bloque @@@%d' % (i, ruta, i))
            fallos += 1
            continue
        b = bloques[i]
        if b['idx'] != i:
            print('FALLA ruta %d %s: bloque @@@%d fuera de orden'
                  % (i, ruta, b['idx']))
            fallos += 1
        got.extend(b['frs'])
        faltan = dict(Counter(esperadas) - Counter(b['frs']))
        sobran = dict(Counter(b['frs']) - Counter(esperadas))
        permitido = (os.path.basename(ruta) == 'lambda.gen'
                     and faltan == LAMBDAS_HOISTED and not sobran)
        if (faltan or sobran) and not permitido:
            print('FALLA %s faltan=%s sobran=%s' % (ruta, faltan, sobran))
            fallos += 1
    faltan = dict(Counter(exp) - Counter(got))
    sobran = dict(Counter(got) - Counter(exp))
    print('FRS=%d  esperadas=%d' % (len(got), len(exp)))
    # las lambdas en let las hoistea el parser Python a fn; el S-expr las lleva como lambda
    if fallos == 0 and faltan == LAMBDAS_HOISTED and not sobran:
        print('PARIDAD (solo difieren %s lambdas hoisted por Python)' % LAMBDAS_HOISTED)
        return 0
    if fallos == 0:
        print('faltan:', faltan)
        print('sobran:', sobran)
    return 1


if __name__ == '__main__':
    sys.exit(main())
