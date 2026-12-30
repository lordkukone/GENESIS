# -*- coding: utf-8 -*-
"""Paridad de la primera rebanada vertical Stage1 -> C -> ejecutable.

Compila un programa del corpus con `stage1/compilador.gen` (semantica.gen ->
AST -> gen_ir.gen -> IR -> gen_c.gen -> C), compila el C con gcc/clang y
compara la salida y el codigo de retorno con Stage0.

Comando exacto: PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_c.py
"""
import os
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(RAIZ, 'src')
sys.path.insert(0, SRC)

from gen_entorno import gcc_path  # noqa: E402

CLI = os.path.join(SRC, 'tools', 'gen_cli.py')


def _ejecuta(prog, args, timeout=600):
    return subprocess.run(
        [sys.executable, CLI, 'run', '--via', 'c', prog] + args,
        cwd=RAIZ, capture_output=True, text=True, encoding='utf-8',
        errors='replace', timeout=timeout)


def main():
    lineas = open(os.path.join(RAIZ, 'stage1', 'objetivo_c.txt'),
                  encoding='utf-8').read().splitlines()
    nombre = lineas[0].strip() if lineas else ''
    if not nombre:
        print('FALLA objetivo_c.txt vacio')
        return 1
    ruta = os.path.join('tests', 'programas', nombre)
    if not os.path.isfile(os.path.join(RAIZ, ruta)):
        print('FALLA programa inexistente: %s' % ruta)
        return 1
    indice = open(os.path.join(RAIZ, 'tests', 'programas', '_indice.txt'),
                  encoding='utf-8').read().splitlines()
    if nombre not in [x.strip() for x in indice]:
        print('FALLA %s no esta en tests/programas/_indice.txt' % nombre)
        return 1

    stage0 = _ejecuta(ruta, [])
    if stage0.returncode not in (0, 1, 2):
        # gen_cli propaga el codigo de salida del programa compilado.
        pass
    stage1 = _ejecuta('stage1/compilador.gen', [])
    if stage1.returncode != 0:
        print('FALLA compilador.gen rc=%d' % stage1.returncode)
        print((stage1.stderr or '').strip()[:1500])
        return 1
    c = stage1.stdout
    if '#include <stdint.h>' not in c or 'int main(' not in c:
        print('FALLA salida C inesperada')
        print(c[:500])
        return 1

    fallos = 0
    with tempfile.TemporaryDirectory(prefix='genesis_stage1_c_') as td:
        c_path = os.path.join(td, 'prog.c')
        exe = os.path.join(td, 'prog.exe')
        with open(c_path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(c)
        cc = gcc_path()
        comp = subprocess.run([cc, '-std=c11', '-O0', '-o', exe, c_path],
                              capture_output=True, text=True,
                              encoding='utf-8', errors='replace')
        if comp.returncode != 0:
            print('FALLA compilacion C rc=%d' % comp.returncode)
            print((comp.stderr or '')[:1500])
            return 1
        run1 = subprocess.run([exe], capture_output=True, text=True,
                              encoding='utf-8', errors='replace')
        if run1.returncode != stage0.returncode or run1.stdout != stage0.stdout:
            print('FALLA ejecucion stage1 rc=%d salida=%r; stage0 rc=%d salida=%r' % (
                run1.returncode, run1.stdout, stage0.returncode, stage0.stdout))
            fallos += 1
        else:
            print('OK    %-24s stage1_rc=%d stage0_rc=%d salida=%r' % (
                nombre, run1.returncode, stage0.returncode, run1.stdout))
    print('TOTAL=1 FALLOS=%d MARCADOR=1/108' % fallos)
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
