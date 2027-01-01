#!/usr/bin/env python3
# Bootstrap GENESIS: Stage0 compila Stage1 -> Stage2; Stage2 compila Stage1 -> Stage3.
# Compara hashes del C generado por Stage2 y Stage3.
# Uso: python scripts/bootstrap_stage1.py
import hashlib, os, subprocess, sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable

def run(cmd, cwd=RAIZ, env=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding='utf-8', errors='replace', env=env)
    return r.returncode, r.stdout, r.stderr

def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest(), os.path.getsize(path)

def main():
    print('BOOTSTRAP GENESIS')
    print('raiz=', RAIZ)
    print('python=', PY)
    print('PENDIENTE: definir lista de fuentes Stage1 y comando de compilación')
    return 2

if __name__ == '__main__':
    sys.exit(main())