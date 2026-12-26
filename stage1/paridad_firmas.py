# -*- coding: utf-8 -*-
"""Paridad de firmas: stage1/semantica.gen (FRS ...) contra el parser Python.
Uso: python paridad_firmas.py   (exit 0 si coinciden salvo lambdas hoisted)"""
import os, re, subprocess, sys
from collections import Counter
RAIZ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(RAIZ, '..', 'src', 'parser'))
from gen_parser import parsear

def main():
    sem = os.path.join(RAIZ, 'semantica.gen')
    cli = os.path.join(RAIZ, '..', 'src', 'tools', 'gen_cli.py')
    r = subprocess.run([sys.executable, cli, 'run', '--via', 'c', sem],
                       capture_output=True, text=True, encoding='utf-8',
                       errors='replace', timeout=600)
    got = [l.split()[1].replace('.', '_') for l in (r.stdout or '').splitlines()
           if l.startswith('FRS ')]
    got = [g.split('_')[-1] if '_' in g else g for g in got]
    rutas = re.findall(r'rutas\.push\("([^"]+)"\)', open(sem, encoding='utf-8').read())
    exp = []
    for p in rutas:
        for d in parsear(open(p, encoding='utf-8').read()).attrs['decls']:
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
