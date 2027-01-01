# -*- coding: utf-8 -*-
"""Regresion CLI nativo Stage1: uso, orden de argumentos y salida de --emit.

Construye stage1/cli.gen con Stage0 y comprueba:
- --help rc=0 y uso estable;
- sin argumentos rc=2;
- --check ruta y ruta --check equivalentes;
- --emit c ruta, --emit c ruta -o out, -o out --emit c ruta y
  ruta --emit c -o out producen el mismo C (paridad de orden);
- argumento desconocido rc=2.
"""
import os
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI_PY = os.path.join(RAIZ, 'src', 'tools', 'gen_cli.py')
CLI_GEN = os.path.join(RAIZ, 'stage1', 'cli.gen')
FUENTE = os.path.join(RAIZ, 'tests', 'programas', 'bucle_for.gen')


def main():
    env = dict(os.environ)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    env['PYTHONIOENCODING'] = 'utf-8'
    fallos = 0
    with tempfile.TemporaryDirectory(prefix='gen_cli_nat_') as td:
        exe = os.path.join(td, 'stage1.exe' if os.name == 'nt' else 'stage1')
        r = subprocess.run([sys.executable, CLI_PY, 'build', '--via', 'c',
                            '-o', exe, CLI_GEN], cwd=RAIZ, env=env,
                           capture_output=True, text=True, encoding='utf-8',
                           errors='replace', timeout=600)
        if r.returncode != 0:
            print('FALLA construir CLI nativo:', ((r.stderr or '') + (r.stdout or ''))[:1000])
            return 1

        def run(argv, cwd=RAIZ, timeout=60):
            return subprocess.run([exe] + argv, cwd=cwd, env=env,
                                  capture_output=True, text=True,
                                  encoding='utf-8', errors='replace',
                                  timeout=timeout)

        r = run(['--help'])
        ok = r.returncode == 0 and '--emit' in r.stdout and '--check' in r.stdout
        print(('OK     ' if ok else 'FALLO  ') + '--help')
        fallos += 0 if ok else 1

        r = run([])
        ok = r.returncode == 2 and 'Uso:' in r.stdout
        print(('OK     ' if ok else 'FALLO  ') + 'sin argumentos rc=2')
        fallos += 0 if ok else 1

        r1 = run(['--check', FUENTE])
        r2 = run([FUENTE, '--check'])
        ok = (r1.returncode == 0 and r2.returncode == 0 and
              r1.stdout == r2.stdout and r1.stdout.startswith('OK:'))
        print(('OK     ' if ok else 'FALLO  ') + '--check antes/despues de ruta')
        fallos += 0 if ok else 1

        c1 = run(['--emit', 'c', FUENTE])
        c2 = run(['--emit', 'c', FUENTE, '-o', os.path.join(td, 'a.c')])
        c3 = run(['-o', os.path.join(td, 'b.c'), '--emit', 'c', FUENTE])
        c4 = run([FUENTE, '--emit', 'c', '-o', os.path.join(td, 'c.c')])
        ok = (c1.returncode == 0 and c2.returncode == 0 and c3.returncode == 0
              and c4.returncode == 0)
        if ok:
            with open(os.path.join(td, 'a.c'), encoding='utf-8', newline='') as f:
                a = f.read()
            with open(os.path.join(td, 'b.c'), encoding='utf-8', newline='') as f:
                b = f.read()
            with open(os.path.join(td, 'c.c'), encoding='utf-8', newline='') as f:
                cc = f.read()
            ok = (c1.stdout.rstrip('\n') == a.rstrip('\n') ==
                  b.rstrip('\n') == cc.rstrip('\n'))
        print(('OK     ' if ok else 'FALLO  ') + 'orden de --emit/-o/ruta y C identico')
        fallos += 0 if ok else 1

        r = run(['--desconocido'])
        ok = r.returncode == 2 and 'error:' in r.stdout
        print(('OK     ' if ok else 'FALLO  ') + 'argumento desconocido rc=2')
        fallos += 0 if ok else 1

    print('CLI NATIVO: %d fallos' % fallos)
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
