# -*- coding: utf-8 -*-
"""Paridad de la rebanada vertical Stage1 -> C -> ejecutable.

Lee la lista de objetivos de `stage1/objetivo_c.txt` (solo lectura) o de la
ruta/nombre indicado con `--objetivo`. Compila `stage1/compilador.gen` una
sola vez a un ejecutable temporal y lo reutiliza para todos los objetivos;
despues compila el C con gcc y compara salida y codigo de retorno con Stage0.

El fichero versionado `stage1/objetivo_c.txt` nunca se modifica.

Comando exacto: PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_c.py
Opciones: --objetivo RUTA_O_NOMBRE (repetible) --jobs N
"""
import argparse
import concurrent.futures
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


def _entorno():
    env = dict(os.environ)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    cc = gcc_path()
    gcc_dir = os.path.dirname(cc)
    if gcc_dir:
        env['PATH'] = gcc_dir + os.pathsep + env.get('PATH', '')
    return cc, env


def _lee_objetivos(ruta):
    with open(ruta, encoding='utf-8') as f:
        lineas = f.read().splitlines()
    return [l.strip() for l in lineas
            if l.strip() and not l.strip().startswith('#')]


def _resuelve_objetivos(valores):
    nombres = []
    for valor in valores:
        ruta = valor if os.path.isabs(valor) else os.path.join(RAIZ, valor)
        if os.path.isfile(ruta):
            nombres.extend(_lee_objetivos(ruta))
        else:
            nombres.append(valor)
    return nombres


def _indices():
    ruta = os.path.join(RAIZ, 'tests', 'programas', '_indice.txt')
    with open(ruta, encoding='utf-8') as f:
        lineas = f.read().splitlines()
    res = {}
    n = 0
    for l in lineas:
        s = l.strip()
        if s and not s.startswith(';'):
            n += 1
            res[s] = n
    return res


def _construye_compilador(td, env):
    exe = os.path.join(td, 'compilador.exe' if os.name == 'nt' else 'compilador')
    r = subprocess.run(
        [sys.executable, CLI, 'build', '--via', 'c', '-o', exe,
         'stage1/compilador.gen'],
        cwd=RAIZ, capture_output=True, text=True, encoding='utf-8',
        errors='replace', env=env, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(((r.stderr or '') + (r.stdout or '')).strip()[:1500])
    return exe


def _ejecuta(prog, args, env, timeout=600):
    return subprocess.run(
        [sys.executable, CLI, 'run', '--via', 'c', prog] + args,
        cwd=RAIZ, capture_output=True, text=True, encoding='utf-8',
        errors='replace', env=env, timeout=timeout)


def _compara(nombre, indice, cc, env, compilador):
    ruta = os.path.join('tests', 'programas', nombre)
    if indice is None:
        if not os.path.isfile(os.path.join(RAIZ, ruta)):
            return False, 'FALLA %-24s programa inexistente' % nombre
        return False, 'FALLA %-24s no esta en _indice.txt' % nombre

    stage0 = _ejecuta(ruta, [], env)
    stage1 = subprocess.run(
        [compilador, str(indice)], cwd=RAIZ, capture_output=True, text=True,
        encoding='utf-8', errors='replace', env=env, timeout=600)
    if stage1.returncode != 0:
        msg = ((stage1.stderr or '') + (stage1.stdout or '')).strip()[:400]
        return False, 'FALLA %-24s compilador.gen rc=%d %s' % (
            nombre, stage1.returncode, msg)
    c = stage1.stdout
    if '#include <stdint.h>' not in c or 'int main(' not in c:
        return False, 'FALLA %-24s salida C inesperada' % nombre

    with tempfile.TemporaryDirectory(prefix='genesis_stage1_c_') as td:
        c_path = os.path.join(td, 'prog.c')
        exe = os.path.join(td, 'prog.exe')
        with open(c_path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(c)
        comp = subprocess.run(
            [cc, '-std=c11', '-O0', '-o', exe, c_path],
            capture_output=True, text=True, encoding='utf-8',
            errors='replace', env=env, timeout=120)
        if comp.returncode != 0:
            return False, 'FALLA %-24s gcc rc=%d %s' % (
                nombre, comp.returncode, (comp.stderr or '')[:300])
        run1 = subprocess.run(
            [exe], capture_output=True, text=True, encoding='utf-8',
            errors='replace', timeout=120)
        if run1.returncode != stage0.returncode or run1.stdout != stage0.stdout:
            return False, ('FALLA %-24s stage1 rc=%d salida=%r; '
                           'stage0 rc=%d salida=%r' % (
                               nombre, run1.returncode, run1.stdout,
                               stage0.returncode, stage0.stdout))
        return True, ('OK    %-24s stage1_rc=%d stage0_rc=%d salida=%r' % (
            nombre, run1.returncode, stage0.returncode, run1.stdout))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--objetivo', action='append', default=[],
                        help='ruta de fichero lista o nombre .gen (repetible)')
    parser.add_argument('--jobs', type=int,
                        default=max(1, min(8, os.cpu_count() or 1)),
                        help='procesos paralelos (por defecto hasta 8)')
    args = parser.parse_args()

    nombres = _resuelve_objetivos(args.objetivo) if args.objetivo else _lee_objetivos(OBJ)
    if not nombres:
        print('FALLA objetivo_c.txt vacio')
        return 1
    if args.jobs < 1:
        print('FALLA --jobs debe ser >= 1')
        return 1

    indices = _indices()
    cc, env = _entorno()
    try:
        with tempfile.TemporaryDirectory(prefix='genesis_stage1_comp_') as td:
            compilador = _construye_compilador(td, env)
            with concurrent.futures.ThreadPoolExecutor(
                    max_workers=min(args.jobs, len(nombres))) as pool:
                resultados = list(pool.map(
                    lambda nombre: _compara(
                        nombre, indices.get(nombre), cc, env, compilador),
                    nombres))
    except RuntimeError as e:
        print('FALLA compilacion compilador.gen: %s' % e)
        return 1

    fallos = 0
    ok = []
    malos = []
    for nombre, (bien, linea) in zip(nombres, resultados):
        print(linea)
        if bien:
            ok.append(nombre)
        else:
            fallos += 1
            malos.append((nombre, linea))

    total = len(nombres)
    print('TOTAL=%d OK=%d FALLOS=%d MARCADOR=%d/108' % (
        total, len(ok), fallos, len(ok)))
    if malos:
        print('NO_ENTRAN:')
        for nombre, _linea in malos:
            print('  - %s' % nombre)
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
