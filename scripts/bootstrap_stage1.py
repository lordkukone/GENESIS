#!/usr/bin/env python3
"""Bootstrap parcial de GENESIS por indice de tests/programas/_indice.txt.

Stage0 (Python) construye el compilador nativo Stage1 desde stage1/compilador.gen.
Stage1 compila el objetivo indicado por su indice 1-based de _indice.txt y emite C.
gcc compila ese C y se compara la ejecucion con Stage0.
No modifica stage1/objetivo_c.txt.

Uso:
    PYTHONDONTWRITEBYTECODE=1 python scripts/bootstrap_stage1.py [objetivo.gen]
"""
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(RAIZ, 'src', 'tools', 'gen_cli.py')
COMPILADOR = os.path.join(RAIZ, 'stage1', 'compilador.gen')
INDICE = os.path.join(RAIZ, 'tests', 'programas', '_indice.txt')


def _entorno():
    env = dict(os.environ)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    env['PYTHONIOENCODING'] = 'utf-8'
    cc = shutil.which('gcc') or shutil.which('cc')
    if cc:
        gcc_dir = os.path.dirname(cc)
        if gcc_dir:
            env['PATH'] = gcc_dir + os.pathsep + env.get('PATH', '')
    return cc, env


def _sin_python(env, td):
    out = dict(env)
    partes = out.get('PATH', '').split(os.pathsep)
    limpias = []
    for p in partes:
        if not p:
            continue
        if 'python' in p.lower():
            continue
        if any(os.path.isfile(os.path.join(p, n)) for n in ('python.exe', 'python3.exe', 'python', 'python3')):
            continue
        limpias.append(p)
    out['PATH'] = os.pathsep.join(limpias)
    if os.name != 'nt':
        shim = os.path.join(td, 'sin_python_bin')
        os.makedirs(shim, exist_ok=True)
        for nombre in ('gcc', 'cc', 'as', 'ld', 'ld.bfd', 'ld.gold', 'ar', 'ranlib', 'nm', 'strip', 'objdump', 'readelf'):
            origen = shutil.which(nombre, path=env.get('PATH', ''))
            destino = os.path.join(shim, nombre)
            if origen and not os.path.exists(destino):
                os.symlink(origen, destino)
        out['PATH'] = shim
    return out


def _sha256_bytes(data):
    return hashlib.sha256(data).hexdigest(), len(data)


def _sha256_archivo(ruta):
    h = hashlib.sha256()
    with open(ruta, 'rb') as f:
        for bloque in iter(lambda: f.read(1024 * 1024), b''):
            h.update(bloque)
    return h.hexdigest(), os.path.getsize(ruta)


def _lee_indice():
    with open(INDICE, encoding='utf-8') as f:
        return [l.strip() for l in f if l.strip() and not l.strip().startswith(';')]


def _indice_de(nombre):
    for i, item in enumerate(_lee_indice(), 1):
        if item == nombre:
            return i
    return None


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


def _construye_stage1(td, env):
    exe = os.path.join(td, 'stage1_compilador.exe' if os.name == 'nt' else 'stage1_compilador')
    r = subprocess.run(
        [sys.executable, CLI, 'build', '--via', 'c', '-o', exe, COMPILADOR],
        cwd=RAIZ, capture_output=True, text=True, encoding='utf-8',
        errors='replace', env=env, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(((r.stderr or '') + (r.stdout or '')).strip()[:1500])
    return exe


def _compila_c_a_exe(cc, env, c_path, exe):
    bdir = os.path.join(os.path.dirname(exe), 'build_' + os.path.basename(exe).replace('.', '_'))
    os.makedirs(bdir, exist_ok=True)
    src_local = os.path.join(bdir, 'construccion.c')
    exe_local = os.path.join(bdir, 'construccion.exe' if os.name == 'nt' else 'construccion')
    shutil.copyfile(c_path, src_local)
    cmd = [cc, '-std=c11', '-O2', '-o', os.path.basename(exe_local), os.path.basename(src_local)]
    if os.name == 'nt':
        cmd.append('-Wl,--no-insert-timestamp')
    r = subprocess.run(
        cmd, cwd=bdir, capture_output=True, text=True, encoding='utf-8',
        errors='replace', env=env, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(((r.stderr or '') + (r.stdout or '')).strip()[:1500])
    os.replace(exe_local, exe)
    return exe


def _prepara_auto(td):
    auto = os.path.join(td, 'auto')
    os.makedirs(os.path.join(auto, 'tests', 'programas'))
    shutil.copytree(os.path.join(RAIZ, 'stage1'), os.path.join(auto, 'stage1'))
    with open(os.path.join(auto, 'tests', 'programas', '_indice.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('../../stage1/compilador.gen\n')
    return auto


def _auto_compila(compilador, auto, env, etiqueta):
    r = subprocess.run(
        [compilador, '1'], cwd=auto, capture_output=True, text=True,
        encoding='utf-8', errors='replace', env=env, timeout=1800)
    c_texto = r.stdout or ''
    print('%s_rc=%d' % (etiqueta, r.returncode))
    if r.returncode != 0 or '#include <stdint.h>' not in c_texto:
        raise RuntimeError('%s rc=%d %s' % (
            etiqueta, r.returncode, ((r.stderr or '') + c_texto).strip()[:1000]))
    return c_texto


def _bootstrap_stage2_stage3(td, compilador, cc, env):
    env_np = _sin_python(env, td)
    ruta_np = env_np.get('PATH', '')
    py = shutil.which('python', path=ruta_np) or shutil.which('python3', path=ruta_np)
    print('sin_python_path=%s' % ruta_np)
    print('sin_python_disponible=%s' % bool(py))
    if py:
        raise RuntimeError('python sigue en PATH: %s' % py)
    auto = _prepara_auto(td)
    c2 = _auto_compila(compilador, auto, env_np, 'stage1_self')
    p_c2 = os.path.join(td, 'stage2_auto.c')
    with open(p_c2, 'w', encoding='utf-8', newline='\n') as f:
        f.write(c2)
    h2c, s2c = _sha256_bytes(c2.encode('utf-8'))
    print('stage2_compilador_c sha256=%s bytes=%d' % (h2c, s2c))
    exe2 = _compila_c_a_exe(cc, env_np, p_c2, os.path.join(td, 'stage2_auto.exe'))
    print('stage2_gcc_rc=0')
    h2e, s2e = _sha256_archivo(exe2)
    print('stage2_compilador_exe sha256=%s bytes=%d' % (h2e, s2e))
    c3 = _auto_compila(exe2, auto, env_np, 'stage2_self')
    p_c3 = os.path.join(td, 'stage3_auto.c')
    with open(p_c3, 'w', encoding='utf-8', newline='\n') as f:
        f.write(c3)
    h3c, s3c = _sha256_bytes(c3.encode('utf-8'))
    print('stage3_compilador_c sha256=%s bytes=%d' % (h3c, s3c))
    exe3 = _compila_c_a_exe(cc, env_np, p_c3, os.path.join(td, 'stage3_auto.exe'))
    print('stage3_gcc_rc=0')
    h3e, s3e = _sha256_archivo(exe3)
    print('stage3_compilador_exe sha256=%s bytes=%d' % (h3e, s3e))
    print('stage2_stage3_c_iguales=%s' % (h2c == h3c))
    print('stage2_stage3_exe_iguales=%s' % (h2e == h3e))
    return h2c == h3c and h2e == h3e


def main():
    nombre = os.path.basename(sys.argv[1]) if len(sys.argv) > 1 else 'bucle_for.gen'
    indice = _indice_de(nombre)
    if indice is None:
        print('FALLA objetivo fuera de _indice.txt: %s' % nombre)
        return 1
    cc, env = _entorno()
    if not cc:
        print('FALLA no hay gcc ni cc disponible')
        return 1
    print('BOOTSTRAP GENESIS (Stage0 -> Stage1 -> C -> ejecutable)')
    print('raiz=', RAIZ)
    print('objetivo=', nombre, 'indice=', indice)
    with tempfile.TemporaryDirectory(prefix='gen_bootstrap_') as td:
        try:
            compilador = _construye_stage1(td, env)
        except RuntimeError as e:
            print('FALLA construir Stage1:', e)
            return 1
        h_src, s_src = _sha256_archivo(COMPILADOR)
        h_exe, s_exe = _sha256_archivo(compilador)
        print('stage1_fuente sha256=%s bytes=%d' % (h_src, s_src))
        print('stage1_compilador sha256=%s bytes=%d' % (h_exe, s_exe))

        r = subprocess.run(
            [compilador, str(indice)], cwd=RAIZ, capture_output=True, text=True,
            encoding='utf-8', errors='replace', env=env, timeout=600)
        if r.returncode != 0:
            print('FALLA Stage1->C rc=%d %s' % (
                r.returncode, ((r.stderr or '') + (r.stdout or '')).strip()[:1000]))
            return 1
        c_texto = r.stdout
        if '#include <stdint.h>' not in c_texto:
            print('FALLA Stage1->C salida C inesperada')
            return 1
        c_path = os.path.join(td, 'stage2.c')
        with open(c_path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(c_texto)
        h_c, s_c = _sha256_bytes(c_texto.encode('utf-8'))
        print('stage2_c sha256=%s bytes=%d' % (h_c, s_c))

        r2 = subprocess.run(
            [compilador, str(indice)], cwd=RAIZ, capture_output=True, text=True,
            encoding='utf-8', errors='replace', env=env, timeout=600)
        h_c2, _ = _sha256_bytes((r2.stdout or '').encode('utf-8'))
        determinista = r2.returncode == 0 and h_c2 == h_c
        print('recompilacion_c sha256=%s IGUALES=%s' % (h_c2, determinista))
        if not determinista:
            return 1

        r3 = subprocess.run(
            [compilador, str(indice)], cwd=os.path.join(RAIZ, 'stage1'),
            capture_output=True, text=True, encoding='utf-8', errors='replace',
            env=env, timeout=600)
        cwd_igual = r3.returncode == 0 and r3.stdout == c_texto
        print('cwd_stage1_igual=%s' % cwd_igual)
        if not cwd_igual:
            print('FALLA Stage1->C desde cwd stage1 rc=%d bytes=%d' % (
                r3.returncode, len(r3.stdout or '')))
            return 1

        exe = os.path.join(td, 'stage2.exe')
        rc = subprocess.run(
            [cc, '-std=c11', '-O0', '-o', exe, c_path],
            cwd=RAIZ, capture_output=True, text=True, encoding='utf-8',
            errors='replace', env=env, timeout=120)
        if rc.returncode != 0:
            print('FALLA gcc stage2 rc=%d %s' % (
                rc.returncode, ((rc.stderr or '') + (rc.stdout or '')).strip()[:1000]))
            return 1
        h_exe2, s_exe2 = _sha256_archivo(exe)
        print('stage2_exe sha256=%s bytes=%d' % (h_exe2, s_exe2))

        argv = _argv_de_caso(nombre)
        r_stage0 = subprocess.run(
            [sys.executable, CLI, 'run', '--via', 'c',
             os.path.join('tests', 'programas', nombre)] + (['--'] + argv if argv else []),
            cwd=RAIZ, capture_output=True, text=True, encoding='utf-8',
            errors='replace', env=env, timeout=600)
        r_stage2 = subprocess.run(
            [exe] + argv, cwd=RAIZ, capture_output=True, text=True,
            encoding='utf-8', errors='replace', env=env, timeout=120)
        igual = (r_stage0.returncode == r_stage2.returncode and
                 r_stage0.stdout == r_stage2.stdout)
        print('stage0_rc=%d stage2_rc=%d stdout=%r IGUALES=%s' % (
            r_stage0.returncode, r_stage2.returncode, r_stage2.stdout, igual))
        if not igual:
            return 1
        try:
            fijo = _bootstrap_stage2_stage3(td, compilador, cc, env)
        except RuntimeError as e:
            print('FALLA bootstrap Stage2/Stage3:', e)
            return 1
        return 0 if fijo else 1


if __name__ == '__main__':
    sys.exit(main())
