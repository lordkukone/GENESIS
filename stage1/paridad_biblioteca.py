# -*- coding: utf-8 -*-
"""Prueba explicita de biblioteca para tests/programas/lib.gen.

lib.gen no tiene main y no es ejecutable. Esta prueba define el criterio de
biblioteca: Stage0 valida semantica/IR con `gen_cli.py check`, Stage1 compila
lib.gen por su indice de tests/programas/_indice.txt a C, el C compila como
objeto y se enlaza con un consumidor que llama triple(14) y espera 42.

Uso:
    PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_biblioteca.py
"""
import os
import shutil
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(RAIZ, 'src')
sys.path.insert(0, SRC)

from gen_entorno import gcc_path  # noqa: E402

CLI = os.path.join(SRC, 'tools', 'gen_cli.py')
COMPILADOR = os.path.join(RAIZ, 'stage1', 'compilador.gen')
INDICE = os.path.join(RAIZ, 'tests', 'programas', '_indice.txt')
LIB = os.path.join('tests', 'programas', 'lib.gen')


def _entorno():
    env = dict(os.environ)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    env['PYTHONIOENCODING'] = 'utf-8'
    cc = gcc_path()
    gcc_dir = os.path.dirname(cc)
    if gcc_dir:
        env['PATH'] = gcc_dir + os.pathsep + env.get('PATH', '')
    return cc, env


def _indice_de(nombre):
    with open(INDICE, encoding='utf-8') as f:
        lineas = [l.strip() for l in f if l.strip() and not l.strip().startswith(';')]
    for i, item in enumerate(lineas, 1):
        if item == nombre:
            return i
    return None


def _construye_compilador(td, env):
    exe = os.path.join(td, 'compilador.exe' if os.name == 'nt' else 'compilador')
    r = subprocess.run(
        [sys.executable, CLI, 'build', '--via', 'c', '-o', exe, COMPILADOR],
        cwd=RAIZ, capture_output=True, text=True, encoding='utf-8',
        errors='replace', env=env, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(((r.stderr or '') + (r.stdout or '')).strip()[:1500])
    return exe


def main():
    cc, env = _entorno()
    indice = _indice_de('lib.gen')
    if indice is None:
        print('FALLA lib.gen no esta en _indice.txt')
        return 1

    stage0 = subprocess.run(
        [sys.executable, CLI, 'check', LIB],
        cwd=RAIZ, capture_output=True, text=True, encoding='utf-8',
        errors='replace', env=env, timeout=120)
    if stage0.returncode != 0:
        print('FALLA Stage0 check lib.gen rc=%d %s' % (
            stage0.returncode, ((stage0.stderr or '') + (stage0.stdout or '')).strip()[:600]))
        return 1
    print('LIB lib.gen Stage0 check rc=0')

    with tempfile.TemporaryDirectory(prefix='genesis_lib_') as td:
        try:
            compilador = _construye_compilador(td, env)
        except RuntimeError as e:
            print('FALLA compilacion compilador.gen: %s' % e)
            return 1
        r = subprocess.run(
            [compilador, str(indice)], cwd=RAIZ, capture_output=True, text=True,
            encoding='utf-8', errors='replace', env=env, timeout=600)
        if r.returncode != 0:
            print('FALLA Stage1->C lib.gen rc=%d %s' % (
                r.returncode, ((r.stderr or '') + (r.stdout or '')).strip()[:600]))
            return 1
        c_texto = r.stdout
        if 'int32_t triple(int32_t x)' not in c_texto or 'int main(' in c_texto:
            print('FALLA C de biblioteca inesperado para lib.gen')
            return 1
        c_path = os.path.join(td, 'lib.c')
        obj = os.path.join(td, 'lib.o')
        harness = os.path.join(td, 'consumidor.c')
        exe = os.path.join(td, 'consumidor.exe')
        with open(c_path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(c_texto)
        with open(harness, 'w', encoding='utf-8', newline='\n') as f:
            f.write(
                '#include <stdint.h>\n'
                'int32_t triple(int32_t x);\n'
                'int main(void) { return triple(14) == 42 ? 0 : 1; }\n')
        r_obj = subprocess.run(
            [cc, '-std=c11', '-O0', '-c', c_path, '-o', obj],
            cwd=RAIZ, capture_output=True, text=True, encoding='utf-8',
            errors='replace', env=env, timeout=120)
        if r_obj.returncode != 0:
            print('FALLA gcc -c lib.gen rc=%d %s' % (
                r_obj.returncode, ((r_obj.stderr or '') + (r_obj.stdout or '')).strip()[:600]))
            return 1
        r_link = subprocess.run(
            [cc, '-std=c11', '-O0', '-o', exe, obj, harness],
            cwd=RAIZ, capture_output=True, text=True, encoding='utf-8',
            errors='replace', env=env, timeout=120)
        if r_link.returncode != 0:
            print('FALLA enlazar lib.gen rc=%d %s' % (
                r_link.returncode, ((r_link.stderr or '') + (r_link.stdout or '')).strip()[:600]))
            return 1
        r_run = subprocess.run(
            [exe], cwd=RAIZ, capture_output=True, text=True, encoding='utf-8',
            errors='replace', env=env, timeout=120)
        if r_run.returncode != 0:
            print('FALLA ejecutar consumidor lib.gen rc=%d' % r_run.returncode)
            return 1
        print('LIB lib.gen Stage1->C bytes=%d objeto=enlazado=True triple(14)=42 rc=0' % len(c_texto))
        print('TOTAL=1 OK=1 FALLOS=0 MARCADOR_BIBLIOTECA=1/1')
        return 0


if __name__ == '__main__':
    sys.exit(main())
