# -*- coding: utf-8 -*-
"""Paridad de firmas: stage1/semantica.gen (FRS ...) contra el parser Python.
Uso: python paridad_firmas.py   (exit 0 si coinciden salvo lambdas hoisted)"""
import os, subprocess, sys
from collections import Counter
RAIZ = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(RAIZ, '..'))
sys.path.insert(0, os.path.join(REPO, 'src', 'parser'))
from gen_parser import parsear

def _rutas_corpus():
    indice = os.path.join(REPO, 'tests', 'programas', '_indice.txt')
    with open(indice, encoding='utf-8') as f:
        lineas = f.read().splitlines()
    return [os.path.join(REPO, 'tests', 'programas', nom.strip())
            for nom in lineas
            if nom.strip() and not nom.strip().startswith(';')]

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
    got = [l.split()[1] for l in (r.stdout or '').splitlines()
           if l.startswith('FRS ')]
    got = [g.split('.')[-1] for g in got]
    exp = []
    for p in _rutas_corpus():
        with open(p, encoding='utf-8') as f:
            decls = parsear(f.read()).attrs['decls']
        for d in decls:
            if d.kind == 'fn': exp.append(d.attrs['nombre'])
            elif d.kind == 'impl':
                for m in d.attrs['metodos']: exp.append(m.attrs['nombre'])
            elif d.kind == 'trait':
                for m in d.attrs['metodos']: exp.append(m.attrs['nombre'])
    ce, cg = Counter(exp), Counter(got)
    faltan = dict(ce - cg)
    sobran = dict(cg - ce)
    print('FRS=%d  esperadas=%d' % (len(got), len(exp)))
    # las lambdas en let las hoistea el parser Python a fn; el S-expr las lleva como lambda
    lambdas = {'doble': 1}
    if faltan == lambdas and not sobran:
        print('PARIDAD (solo difieren %s lambdas hoisted por Python)' % lambdas)
        return 0
    print('faltan:', faltan); print('sobran:', sobran)
    return 1

if __name__ == '__main__':
    sys.exit(main())
