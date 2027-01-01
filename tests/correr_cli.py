# -*- coding: utf-8 -*-
"""Regresion CLI: run debe respetar opciones antes o despues del archivo.

Comprueba el parseo de --via/--opt en ambos ordenes, que los argumentos del
programa tras `--` lleguen intactos y la ejecucion real de argv_usos.gen.
"""
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(RAIZ)
TOOLS = os.path.join(REPO, 'src', 'tools')
CLI = os.path.join(TOOLS, 'gen_cli.py')
sys.path.insert(0, os.path.abspath(TOOLS))
import gen_cli  # noqa: E402


def _captura(argv):
    visto = {}
    orig_run, orig_build = gen_cli.cmd_run, gen_cli.cmd_build

    def fake_run(args):
        visto.update(via=args.via, opt=args.opt, archivo=args.archivo,
                     programa_args=list(args.programa_args or []))
        return 0

    def fake_build(args):
        visto.update(via=args.via, opt=args.opt, archivo=args.archivo)
        return 0

    gen_cli.cmd_run = fake_run
    gen_cli.cmd_build = fake_build
    try:
        rc = gen_cli.main(list(argv))
    finally:
        gen_cli.cmd_run, gen_cli.cmd_build = orig_run, orig_build
    return rc, visto


def _cli(argv):
    env = dict(os.environ)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    return subprocess.run(
        [sys.executable, CLI] + list(argv), cwd=REPO, capture_output=True,
        text=True, encoding='utf-8', errors='replace', env=env, timeout=300)


def main():
    pruebas = []
    casos = [
        ('via tras archivo', ['run', 'prog.gen', '--via', 'c'],
         {'via': 'c', 'opt': 2, 'archivo': 'prog.gen', 'programa_args': []}),
        ('via y opt tras archivo',
         ['run', 'prog.gen', '--via', 'c', '--opt', '0'],
         {'via': 'c', 'opt': 0, 'archivo': 'prog.gen', 'programa_args': []}),
        ('via y opt antes del archivo',
         ['run', '--via', 'c', '--opt', '1', 'prog.gen'],
         {'via': 'c', 'opt': 1, 'archivo': 'prog.gen', 'programa_args': []}),
        ('argumentos de programa tras -- intactos',
         ['run', 'prog.gen', '--via', 'c', '--', '10', '--via', 'llvm'],
         {'via': 'c', 'opt': 2, 'archivo': 'prog.gen',
          'programa_args': ['10', '--via', 'llvm']}),
        ('opcion tras archivo y argumentos opcionales tras --',
         ['run', '--via', 'c', 'prog.gen', '--', '--opt', '7'],
         {'via': 'c', 'opt': 2, 'archivo': 'prog.gen',
          'programa_args': ['--opt', '7']}),
        ('build tambien respeta opciones tras archivo',
         ['build', 'prog.gen', '--via', 'c', '--opt', '3'],
         {'via': 'c', 'opt': 3, 'archivo': 'prog.gen'}),
    ]
    for nombre, argv, esperado in casos:
        rc, visto = _captura(argv)
        ok = rc == 0 and all(visto.get(k) == v for k, v in esperado.items())
        pruebas.append((nombre, ok, (rc, visto, esperado)))

    prog = os.path.join('tests', 'programas', 'argv_usos.gen')
    assert os.path.isfile(os.path.join(REPO, prog))
    for nombre, argv in [
        ('ejecucion real: opciones tras archivo y args tras --',
         ['run', prog, '--via', 'c', '--opt', '0', '--', '10', '20', '3']),
        ('ejecucion real: opciones antes del archivo y args tras --',
         ['run', '--via', 'c', prog, '--', '10', '20', '3']),
    ]:
        r = _cli(argv)
        ok = r.returncode == 76 and r.stdout == ''
        pruebas.append((nombre, ok, (r.returncode, r.stdout, r.stderr[:200])))

    fallos = 0
    for nombre, ok, detalle in pruebas:
        print(('OK     ' if ok else 'FALLO  ') + nombre)
        if not ok:
            print('       ' + str(detalle))
            fallos += 1
    print()
    print('CLI run: %d/%d pruebas · %d fallos' % (
        len(pruebas) - fallos, len(pruebas), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
