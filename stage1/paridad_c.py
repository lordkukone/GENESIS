# -*- coding: utf-8 -*-
"""Paridad de la rebanada vertical Stage1 -> C -> ejecutable.

Compila cada programa objetivo del corpus con `stage1/compilador.gen`
(semantica.gen -> AST -> gen_ir.gen -> IR -> gen_c.gen -> C), compila el C con
gcc/clang y compara la salida y el codigo de retorno con Stage0.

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
OBJETIVOS = [
    'bucle_for.gen', 'bool_fn.gen', 'bucle_while.gen', 'bitops.gen',
    'condicional.gen', 'funcion.gen', 'logicos.gen', 'char_literal.gen',
    'cortocircuito.gen', 'else_if.gen', 'llamada_simple.gen', 'negativos.gen',
    'resta_asig.gen', 'suma_directa.gen', 'unario_not.gen', 'while_if.gen',
    'anidado.gen', 'break_gen.gen', 'continue_gen.gen', 'assert_ok.gen',
    'tipos_anotados.gen',
]


def _ejecuta(prog, args, timeout=600):
    return subprocess.run(
        [sys.executable, CLI, 'run', '--via', 'c', prog] + args,
        cwd=RAIZ, capture_output=True, text=True, encoding='utf-8',
        errors='replace', timeout=timeout)


def _indices():
    ruta = os.path.join(RAIZ, 'tests', 'programas', '_indice.txt')
    lineas = open(ruta, encoding='utf-8').read().splitlines()
    res = {}
    n = 0
    for l in lineas:
        s = l.strip()
        if s and not s.startswith(';'):
            n += 1
            res[s] = n
    return res


def _compara(nombre, indice, cc):
    ruta = os.path.join('tests', 'programas', nombre)
    if not os.path.isfile(os.path.join(RAIZ, ruta)):
        return 'FALLA programa inexistente: %s' % ruta
    stage0 = _ejecuta(ruta, [])
    stage1 = _ejecuta('stage1/compilador.gen', ['--', str(indice)])
    if stage1.returncode != 0:
        return 'FALLA compilador.gen %s rc=%d\n%s' % (
            nombre, stage1.returncode, (stage1.stderr or '').strip()[:1500])
    c = stage1.stdout
    if '#include <stdint.h>' not in c or 'int main(' not in c:
        return 'FALLA salida C inesperada para %s\n%s' % (nombre, c[:500])

    with tempfile.TemporaryDirectory(prefix='genesis_stage1_c_') as td:
        c_path = os.path.join(td, 'prog.c')
        exe = os.path.join(td, 'prog.exe')
        with open(c_path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(c)
        comp = subprocess.run([cc, '-std=c11', '-O0', '-o', exe, c_path],
                              capture_output=True, text=True,
                              encoding='utf-8', errors='replace')
        if comp.returncode != 0:
            return 'FALLA compilacion C %s rc=%d\n%s' % (
                nombre, comp.returncode, (comp.stderr or '')[:1500])
        run1 = subprocess.run([exe], capture_output=True, text=True,
                              encoding='utf-8', errors='replace')
        if run1.returncode != stage0.returncode or run1.stdout != stage0.stdout:
            return ('FALLA ejecucion %s stage1 rc=%d salida=%r; '
                    'stage0 rc=%d salida=%r' % (
                        nombre, run1.returncode, run1.stdout,
                        stage0.returncode, stage0.stdout))
        return 'OK    %-24s stage1_rc=%d stage0_rc=%d salida=%r' % (
            nombre, run1.returncode, stage0.returncode, run1.stdout)


def main():
    indices = _indices()
    cc = gcc_path()
    fallos = 0
    for nombre in OBJETIVOS:
        if nombre not in indices:
            print('FALLA %s no esta en tests/programas/_indice.txt' % nombre)
            fallos += 1
            continue
        r = _compara(nombre, indices[nombre], cc)
        print(r)
        if not r.startswith('OK'):
            fallos += 1
    total = len(OBJETIVOS)
    ok = total - fallos
    print('TOTAL=%d FALLOS=%d MARCADOR=%d/108' % (total, fallos, ok))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
