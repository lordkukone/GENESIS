# -*- coding: utf-8 -*-
"""Prueba explicita de biblioteca para tests/programas/lib.gen.

lib.gen no tiene main y no es ejecutable. Criterio de paridad de biblioteca:
- lib.gen esta en tests/programas/_indice.txt una sola vez y no en objetivo_c.txt.
- Stage0 valida semantica/IR con `gen_cli.py check` y emite C sin main.
- Stage1 compila lib.gen por su indice a C sin main con la firma triple.
- El C de Stage0 y el de Stage1 compilan como objeto y se enlazan con el mismo
  consumidor que llama triple(14) y espera 42.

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
GEN_C = os.path.join(SRC, 'compiler', 'gen_c.py')
OBJETIVO = os.path.join(RAIZ, 'stage1', 'objetivo_c.txt')
FIRMA = 'int32_t triple(int32_t x)'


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
    return [i for i, item in enumerate(lineas, 1) if item == nombre]


def _en_objetivo(nombre):
    with open(OBJETIVO, encoding='utf-8') as f:
        return any(l.strip() == nombre for l in f if l.strip())


def _prueba_c_biblioteca(td, etiqueta, c_texto, cc, env, harness):
    if FIRMA not in c_texto or 'int main(' in c_texto:
        print('FALLA C de biblioteca inesperado para lib.gen (%s)' % etiqueta)
        return False
    base = 'lib_%s' % etiqueta.lower()
    c_path = os.path.join(td, base + '.c')
    obj = os.path.join(td, base + '.o')
    exe = os.path.join(td, 'consumidor_%s.exe' % etiqueta.lower())
    with open(c_path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(c_texto)
    r_obj = subprocess.run(
        [cc, '-std=c11', '-O0', '-c', c_path, '-o', obj],
        cwd=RAIZ, capture_output=True, text=True, encoding='utf-8',
        errors='replace', env=env, timeout=120)
    if r_obj.returncode != 0:
        print('FALLA gcc -c lib.gen (%s) rc=%d %s' % (
            etiqueta, r_obj.returncode,
            ((r_obj.stderr or '') + (r_obj.stdout or '')).strip()[:600]))
        return False
    r_link = subprocess.run(
        [cc, '-std=c11', '-O0', '-o', exe, obj, harness],
        cwd=RAIZ, capture_output=True, text=True, encoding='utf-8',
        errors='replace', env=env, timeout=120)
    if r_link.returncode != 0:
        print('FALLA enlazar lib.gen (%s) rc=%d %s' % (
            etiqueta, r_link.returncode,
            ((r_link.stderr or '') + (r_link.stdout or '')).strip()[:600]))
        return False
    r_run = subprocess.run(
        [exe], cwd=RAIZ, capture_output=True, text=True, encoding='utf-8',
        errors='replace', env=env, timeout=120)
    if r_run.returncode != 0:
        print('FALLA ejecutar consumidor lib.gen (%s) rc=%d' % (etiqueta, r_run.returncode))
        return False
    print('LIB lib.gen %s->C bytes=%d objeto=enlazado=True triple(14)=42 rc=0 sin_main=True' % (
        etiqueta, len(c_texto)))
    return True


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
    indices = _indice_de('lib.gen')
    if len(indices) != 1:
        print('FALLA lib.gen debe estar una vez en _indice.txt (encontrado=%d)' % len(indices))
        return 1
    indice = indices[0]
    if _en_objetivo('lib.gen'):
        print('FALLA lib.gen no debe estar en objetivo_c.txt: es biblioteca sin main')
        return 1
    print('LIB lib.gen indice=%d objetivo_c=False' % indice)

    stage0 = subprocess.run(
        [sys.executable, CLI, 'check', LIB],
        cwd=RAIZ, capture_output=True, text=True, encoding='utf-8',
        errors='replace', env=env, timeout=120)
    if stage0.returncode != 0:
        print('FALLA Stage0 check lib.gen rc=%d %s' % (
            stage0.returncode, ((stage0.stderr or '') + (stage0.stdout or '')).strip()[:600]))
        return 1
    print('LIB lib.gen Stage0 check rc=0')

    stage0_c = subprocess.run(
        [sys.executable, GEN_C, LIB],
        cwd=RAIZ, capture_output=True, text=True, encoding='utf-8',
        errors='replace', env=env, timeout=600)
    if stage0_c.returncode != 0:
        print('FALLA Stage0->C lib.gen rc=%d %s' % (
            stage0_c.returncode,
            ((stage0_c.stderr or '') + (stage0_c.stdout or '')).strip()[:600]))
        return 1
    c_stage0 = stage0_c.stdout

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
        c_stage1 = r.stdout
        harness = os.path.join(td, 'consumidor.c')
        with open(harness, 'w', encoding='utf-8', newline='\n') as f:
            f.write(
                '#include <stdint.h>\n'
                'int32_t triple(int32_t x);\n'
                'int main(void) { return triple(14) == 42 ? 0 : 1; }\n')
        if not _prueba_c_biblioteca(td, 'Stage0', c_stage0, cc, env, harness):
            return 1
        if not _prueba_c_biblioteca(td, 'Stage1', c_stage1, cc, env, harness):
            return 1
        print('LIB lib.gen paridad_biblioteca=True')
        print('TOTAL=1 OK=1 FALLOS=0 MARCADOR_BIBLIOTECA=1/1')
        return 0


if __name__ == '__main__':
    sys.exit(main())
