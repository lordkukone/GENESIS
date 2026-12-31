# -*- coding: utf-8 -*-
"""Paridad de la rebanada vertical Stage1 -> C -> ejecutable.

Compila programas del corpus con `stage1/compilador.gen` (semantica.gen ->
AST -> gen_ir.gen -> IR -> gen_c.gen -> C), compila el C con gcc/clang y
compara la salida y el codigo de retorno con Stage0.

Lee la lista de programas desde `stage1/objetivo_c.txt` (un nombre por linea).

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
OBJ = os.path.join(RAIZ, 'stage1', 'objetivo_c.txt')


def _ejecuta(prog, args, timeout=600):
    return subprocess.run(
        [sys.executable, CLI, 'run', '--via', 'c', prog] + args,
        cwd=RAIZ, capture_output=True, text=True, encoding='utf-8',
        errors='replace', timeout=timeout)


def _lee_objetivos(ruta_obj):
    lineas = open(ruta_obj, encoding='utf-8').read().splitlines()
    return [l.strip() for l in lineas if l.strip() and not l.strip().startswith('#')]


def main():
    ruta_obj = OBJ
    args = sys.argv[1:]
    if '--objetivo' in args:
        i = args.index('--objetivo')
        if i + 1 < len(args):
            ruta_obj = args[i + 1]
            if not os.path.isabs(ruta_obj):
                ruta_obj = os.path.join(RAIZ, ruta_obj)
    nombres = _lee_objetivos(ruta_obj)
    if not nombres:
        print('FALLA objetivo_c.txt vacio')
        return 1
    indice = [x.strip() for x in open(os.path.join(RAIZ, 'tests', 'programas', '_indice.txt'),
                  encoding='utf-8').read().splitlines() if x.strip()]

    original = open(OBJ, encoding='utf-8').read()
    fallos = 0
    ok = []
    malos = []
    td_tmp = tempfile.mkdtemp(prefix='genesis_obj_')
    obj_tmp = os.path.join(td_tmp, 'objetivo_c.txt')
    try:
        for nombre in nombres:
            ruta = os.path.join('tests', 'programas', nombre)
            if not os.path.isfile(os.path.join(RAIZ, ruta)):
                print('FALLA %-24s programa inexistente' % nombre)
                fallos += 1; malos.append((nombre, 'inexistente')); continue
            if nombre not in indice:
                print('FALLA %-24s no esta en _indice.txt' % nombre)
                fallos += 1; malos.append((nombre, 'fuera de indice')); continue

            # compilador.gen lee objetivo_c.txt fijo; escribir y restaurar siempre.
            # --objetivo permite usar otro fichero como lista sin tocar el versionado.
            with open(OBJ, 'w', encoding='utf-8', newline='\n') as f:
                f.write(nombre + '\n')

            stage0 = _ejecuta(ruta, [])
            stage1 = _ejecuta('stage1/compilador.gen', [])
            if stage1.returncode != 0:
                msg = ((stage1.stderr or '') + (stage1.stdout or '')).strip()[:400]
                print('FALLA %-24s compilador.gen rc=%d %s' % (nombre, stage1.returncode, msg))
                fallos += 1; malos.append((nombre, 'compilador rc=%d' % stage1.returncode)); continue
            c = stage1.stdout
            if '#include <stdint.h>' not in c or 'int main(' not in c:
                print('FALLA %-24s salida C inesperada' % nombre)
                fallos += 1; malos.append((nombre, 'salida C inesperada')); continue

            with tempfile.TemporaryDirectory(prefix='genesis_stage1_c_') as td:
                c_path = os.path.join(td, 'prog.c')
                exe = os.path.join(td, 'prog.exe')
                with open(c_path, 'w', encoding='utf-8', newline='\n') as f:
                    f.write(c)
                cc = gcc_path()
                env = dict(os.environ)
                gcc_dir = os.path.dirname(cc)
                if gcc_dir:
                    env['PATH'] = gcc_dir + os.pathsep + env.get('PATH', '')
                comp = subprocess.run([cc, '-std=c11', '-O0', '-o', exe, c_path],
                                      capture_output=True, text=True,
                                      encoding='utf-8', errors='replace', env=env)
                if comp.returncode != 0:
                    msg = (comp.stderr or '')[:300]
                    print('FALLA %-24s gcc rc=%d %s' % (nombre, comp.returncode, msg))
                    fallos += 1; malos.append((nombre, 'gcc rc=%d' % comp.returncode)); continue
                run1 = subprocess.run([exe], capture_output=True, text=True,
                                      encoding='utf-8', errors='replace')
                if run1.returncode != stage0.returncode or run1.stdout != stage0.stdout:
                    print('FALLA %-24s stage1 rc=%d salida=%r; stage0 rc=%d salida=%r' % (
                        nombre, run1.returncode, run1.stdout, stage0.returncode, stage0.stdout))
                    fallos += 1; malos.append((nombre, 'paridad rc/out')); continue
                print('OK    %-24s stage1_rc=%d stage0_rc=%d salida=%r' % (
                    nombre, run1.returncode, stage0.returncode, run1.stdout))
                ok.append(nombre)
    finally:
        with open(OBJ, 'w', encoding='utf-8', newline='\n') as f:
            f.write(original)
        try:
            import shutil
            shutil.rmtree(td_tmp, ignore_errors=True)
        except Exception:
            pass

    total = len(nombres)
    print('TOTAL=%d OK=%d FALLOS=%d MARCADOR=%d/108' % (total, len(ok), fallos, len(ok)))
    if malos:
        print('NO_ENTRAN:')
        for n, m in malos:
            print('  - %s: %s' % (n, m))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())