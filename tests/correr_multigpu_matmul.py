# -*- coding: utf-8 -*-
"""Suite multi-GPU matmul: kind 'matmul' reparte FILAS de A entre todas las GPUs.

- genera_multigpu({'kind':'matmul','n':2048}) -> CUDA (tiled 16x16 shared-mem) + nvcc sm_120
- A = 1.0f, B = 1.0f -> C[i][j] = n; cada GPU verifica 4 esquinas de SU bloque de filas
- el host comprueba que el reparto de filas cubre n (per * ndev <= n)
Uso: python correr_multigpu_matmul.py
"""
import os
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(RAIZ, '..', 'src')
sys.path.insert(0, os.path.join(SRC, 'backends', 'cuda'))
import gen_multigpu as mg  # noqa: E402


def main():
    d = tempfile.mkdtemp(prefix="genesis_mgpu_mm_")
    cu = mg.genera_multigpu({'kind': 'matmul', 'n': 2048})
    f = os.path.join(d, "mm.cu")
    exe = os.path.join(d, "mm.exe")
    open(f, "w", encoding="utf-8").write(cu)
    cmd = ('cmd /c ""%s" >nul 2>&1 && "%s\\bin\\nvcc.exe" -O3 -std=c++17 -arch=sm_120 "%s" -o "%s"'
           % (mg.VCV, mg.CU, f, exe))
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=600)
    if r.returncode != 0:
        print("[FALLA] nvcc:", ((r.stdout or "") + (r.stderr or ""))[-400:])
        print("TOTAL=1 OK=0 FALLA=1")
        return 1
    env = dict(os.environ)
    env["PATH"] = os.path.join(mg.CU, "bin", "x64") + ";" + env.get("PATH", "")
    rr = subprocess.run([exe], env=env, capture_output=True, text=True,
                        encoding="utf-8", errors="replace", timeout=300)
    for l in (rr.stdout or "").strip().splitlines()[-6:]:
        print("  " + l)
    ok = (rr.returncode == 0 and 'correcto=1' in (rr.stdout or ''))
    print(("[OK]" if ok else "[FALLA]") + " multigpu matmul 2048x2048 (verificacion por op)")
    if not ok and rr.stderr:
        print("  stderr:", rr.stderr.strip()[-300:])
    print("TOTAL=1 OK=%d FALLA=%d" % (1 if ok else 0, 0 if ok else 1))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
