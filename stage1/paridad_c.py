# -*- coding: utf-8 -*-
"""Paridad de la rebanada vertical Stage1 -> C -> ejecutable.

Lee la lista de objetivos de `stage1/objetivo_c.txt` (solo lectura) o de la
ruta/nombre indicado con `--objetivo`. Compila `stage1/compilador.gen` una
sola vez a un ejecutable temporal y lo reutiliza para todos los objetivos;
despues compila el C con gcc y compara salida y codigo de retorno con Stage0.
Los argumentos de `// argv:` de cada programa se pasan igual a Stage0 y Stage1.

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


def _argv_de_caso(nombre):
    ruta = os.path.join(RAIZ, 'tests', 'programas', nombre)
    try:
        with open(ruta, encoding='utf-8') as f:
            for linea in f:
                s = linea.strip()
                if s.startswith('// argv:'):
                    return s[len('// argv:'):].strip().split()
    except OSError:
        pass
    return []


def _ejecuta(prog, env, timeout=600, argv=None):
    cmd = [sys.executable, CLI, 'run', '--via', 'c', prog]
    if argv:
        cmd = cmd + ['--'] + list(argv)
    return subprocess.run(
        cmd, cwd=RAIZ, capture_output=True, text=True, encoding='utf-8',
        errors='replace', env=env, timeout=timeout)


CASO_EXTRA = os.path.join('stage1', 'casos_ir', 'pos_struct_nested_return.gen')
CASO_EXTRA_NOMBRE = 'pos_struct_nested_return.gen'


def _compara_c(nombre, stage0, stage1, cc, env, argv=None):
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
            [exe] + list(argv or []), capture_output=True, text=True,
            encoding='utf-8', errors='replace', timeout=120)
        if run1.returncode != stage0.returncode or run1.stdout != stage0.stdout:
            return False, ('FALLA %-24s stage1 rc=%d salida=%r; '
                           'stage0 rc=%d salida=%r' % (
                               nombre, run1.returncode, run1.stdout,
                               stage0.returncode, stage0.stdout))
        return True, ('OK    %-24s stage1_rc=%d stage0_rc=%d salida=%r' % (
            nombre, run1.returncode, stage0.returncode, run1.stdout))


def _compara(nombre, indice, cc, env, compilador):
    ruta = os.path.join('tests', 'programas', nombre)
    if indice is None:
        if not os.path.isfile(os.path.join(RAIZ, ruta)):
            return False, 'FALLA %-24s programa inexistente' % nombre
        return False, 'FALLA %-24s no esta en _indice.txt' % nombre

    argv = _argv_de_caso(nombre)
    stage0 = _ejecuta(ruta, env, argv=argv)
    stage1 = subprocess.run(
        [compilador, str(indice)], cwd=RAIZ, capture_output=True, text=True,
        encoding='utf-8', errors='replace', env=env, timeout=600)
    return _compara_c(nombre, stage0, stage1, cc, env, argv)


def _compara_extra(cc, env, compilador):
    stage0 = _ejecuta(CASO_EXTRA, env)
    with tempfile.TemporaryDirectory(prefix='genesis_stage1_extra_') as td:
        prog_dir = os.path.join(td, 'tests', 'programas')
        os.makedirs(prog_dir)
        with open(os.path.join(prog_dir, '_indice.txt'), 'w',
                  encoding='utf-8', newline='\n') as f:
            f.write(CASO_EXTRA_NOMBRE + '\n')
        with open(os.path.join(RAIZ, CASO_EXTRA), encoding='utf-8') as f:
            fuente = f.read()
        with open(os.path.join(prog_dir, CASO_EXTRA_NOMBRE), 'w',
                  encoding='utf-8', newline='\n') as f:
            f.write(fuente)
        stage1 = subprocess.run(
            [compilador, '1'], cwd=td, capture_output=True, text=True,
            encoding='utf-8', errors='replace', env=env, timeout=600)
    return _compara_c('extra:' + CASO_EXTRA_NOMBRE, stage0, stage1, cc, env)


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
    extra_bien = False
    extra_linea = ''
    try:
        with tempfile.TemporaryDirectory(prefix='genesis_stage1_comp_') as td:
            compilador = _construye_compilador(td, env)
            with concurrent.futures.ThreadPoolExecutor(
                    max_workers=min(args.jobs, len(nombres))) as pool:
                resultados = list(pool.map(
                    lambda nombre: _compara(
                        nombre, indices.get(nombre), cc, env, compilador),
                    nombres))
            extra_bien, extra_linea = _compara_extra(cc, env, compilador)
    except RuntimeError as e:
        print('FALLA compilacion compilador.gen: %s' % e)
        return 1

    ok = 0
    malos = []
    for nombre, (bien, linea) in zip(nombres, resultados):
        print(linea)
        if bien:
            ok = ok + 1
        else:
            malos.append(nombre)

    print(extra_linea)
    total = len(nombres)
    fallos = len(malos)
    print('TOTAL=%d OK=%d FALLOS=%d MARCADOR=%d/108' % (
        total, ok, fallos, ok))
    if malos:
        print('NO_ENTRAN:')
        for nombre in malos:
            print('  - %s' % nombre)
    if not extra_bien:
        print('FALLA caso extra: %s' % CASO_EXTRA)
    return 1 if fallos or not extra_bien else 0


if __name__ == '__main__':
    sys.exit(main())
