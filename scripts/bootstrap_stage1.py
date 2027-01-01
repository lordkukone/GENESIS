#!/usr/bin/env python3
# Bootstrap GENESIS: Stage0 compila Stage1 -> Stage2; Stage2 compila Stage1 -> Stage3.
# Compara hashes del C generado por Stage2 y Stage3.
# Uso: python scripts/bootstrap_stage1.py
import hashlib, os, subprocess, sys, tempfile, shutil

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable
CLI = os.path.join(RAIZ, 'src', 'tools', 'gen_cli.py')
COMPILADOR = os.path.join('stage1', 'compilador.gen')
OBJ = os.path.join(RAIZ, 'stage1', 'objetivo_c.txt')


def run(cmd, cwd=RAIZ, env=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding='utf-8', errors='replace', env=env)
    return r


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest(), os.path.getsize(path)


def gcc_path():
    from shutil import which
    for n in ('gcc', 'cc'):
        p = which(n)
        if p: return p
    return 'gcc'


def compila_c_a_exe(c_path, exe_path):
    env = dict(os.environ)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    r = run([gcc_path(), '-std=c11', '-O0', '-o', exe_path, c_path], env=env)
    return r


def stage0_genera_c(objetivo, out_c):
    # usa Stage0 (python toolchain) para generar C del compilador Stage1
    env = dict(os.environ)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    # el compilador lee objetivo_c.txt
    original = open(OBJ, encoding='utf-8').read()
    try:
        with open(OBJ, 'w', encoding='utf-8', newline='\n') as f:
            f.write(objetivo + '\n')
        r = run([PY, CLI, 'run', '--via', 'c', COMPILADOR], env=env)
    finally:
        with open(OBJ, 'w', encoding='utf-8', newline='\n') as f:
            f.write(original)
    if r.returncode != 0:
        return r, None
    with open(out_c, 'w', encoding='utf-8', newline='\n') as f:
        f.write(r.stdout)
    return r, out_c


def main():
    objetivo = sys.argv[1] if len(sys.argv) > 1 else 'bucle_for.gen'
    print('BOOTSTRAP GENESIS')
    print('raiz=', RAIZ)
    print('objetivo=', objetivo)
    tmp = tempfile.mkdtemp(prefix='gen_bootstrap_')
    try:
        c2 = os.path.join(tmp, 'stage2_compiler.c')
        c3 = os.path.join(tmp, 'stage3_compiler.c')
        exe2 = os.path.join(tmp, 'stage2.exe')

        r, _ = stage0_genera_c(objetivo, c2)
        if r.returncode != 0:
            print('FALLO stage0->c rc=', r.returncode)
            print((r.stderr or r.stdout)[:1000])
            return 1
        h2, s2 = sha256(c2)
        print('stage2_c sha256=', h2, 'bytes=', s2)

        rc = compila_c_a_exe(c2, exe2)
        if rc.returncode != 0:
            print('FALLO compilar stage2 exe rc=', rc.returncode)
            print((rc.stderr or rc.stdout)[:1000])
            return 1

        # Ejecutar stage2 exe para producir C (stage3)
        env = dict(os.environ)
        env['PYTHONDONTWRITEBYTECODE'] = '1'
        original = open(OBJ, encoding='utf-8').read()
        try:
            with open(OBJ, 'w', encoding='utf-8', newline='\n') as f:
                f.write(objetivo + '\n')
            r2 = subprocess.run([exe2], cwd=RAIZ, capture_output=True, text=True, encoding='utf-8', errors='replace', env=env)
        finally:
            with open(OBJ, 'w', encoding='utf-8', newline='\n') as f:
                f.write(original)
        if r2.returncode != 0:
            print('FALLO stage2 exe rc=', r2.returncode)
            print((r2.stderr or r2.stdout)[:1000])
            return 1
        with open(c3, 'w', encoding='utf-8', newline='\n') as f:
            f.write(r2.stdout)
        h3, s3 = sha256(c3)
        print('stage3_c sha256=', h3, 'bytes=', s3)
        print('IGUALES=', h2 == h3)
        if h2 != h3:
            print('DIFERENCIA: hashes distintos')
            return 1
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

if __name__ == '__main__':
    sys.exit(main())