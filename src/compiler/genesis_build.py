# -*- coding: utf-8 -*-
"""GENESIS BUILD - un solo comando para todo: detecta GPU y compila lo que toca.
   python genesis_build.py programa.gen [--run] [-- args_del_programa_gpu]
   - con bloque gpu(...): genera el kernel CUDA con el pipeline de buffering y
     lo compila con nvcc (incluye src/backends/cuda/genesis_pipeline.hpp)
   - sin bloque gpu:     genera C y lo compila con gcc
"""
import os
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(RAIZ, '..')
CUDA_DIR = os.path.join(SRC, 'backends', 'cuda')
sys.path.insert(0, os.path.join(SRC, 'parser'))
sys.path.insert(0, os.path.join(SRC, 'semantica'))
sys.path.insert(0, os.path.join(SRC, 'ir'))
sys.path.insert(0, os.path.join(SRC, 'backends', 'cuda'))
sys.path.insert(0, SRC)
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from gen_parser import parsear_archivo  # noqa: E402
from gen_tipos import analiza  # noqa: E402
from gen_efectos import analiza_efectos  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_opt import optimiza  # noqa: E402
from gen_verificador import exige_ir_valida  # noqa: E402
from gen_gpu_ir import hay_kernels_gpu  # noqa: E402
from gen_entorno import gcc_path, nvcc_path, vcvars_path, entorno_con, flags_libm  # noqa: E402

GCC = gcc_path()
VCVARS = vcvars_path()
NVCC = nvcc_path()

def _cu_arch():
    import subprocess as _sp
    env = os.environ.get('GENESIS_CUDA_ARCH')
    if env:
        env = str(env)
        return env if env.startswith('sm_') else ('sm_' + env.replace('.', ''))
    try:
        r = _sp.run(['nvidia-smi', '--query-gpu=compute_cap', '--format=csv,noheader'],
                    capture_output=True, text=True, timeout=10)
        cc = (r.stdout or '').strip().split('\n')[0].strip()
        if '.' in cc:
            return 'sm_' + cc.replace('.', '')
    except Exception:
        pass
    return 'sm_120'


def tiene_gpu(ast):
    for d in ast.attrs['decls']:
        if d.kind == 'fn' and d.attrs['cuerpo'].kind == 'bloque':
            for s in d.attrs['cuerpo'].attrs['sentencias']:
                if s.kind == 'gpu':
                    return True
    return False


def main():
    if len(sys.argv) < 2:
        print('uso: python genesis_build.py programa.gen [--run] [-- args_gpu]')
        return 1
    ruta = sys.argv[1]
    ast = parsear_archivo(ruta)
    analiza(ast)
    efectos = analiza_efectos(ast)
    ir = a_ir(ast)
    exige_ir_valida(ir, efectos=efectos)
    ir = optimiza(ir, efectos=efectos)
    exige_ir_valida(ir, efectos=efectos)
    d = tempfile.mkdtemp(prefix='genesis_build_')
    args_gpu = []
    propios = sys.argv[1:]
    if '--' in sys.argv:
        corte = sys.argv.index('--')
        propios = sys.argv[1:corte]
        args_gpu = sys.argv[corte + 1:]
    correr = '--run' in propios

    if hay_kernels_gpu(ir):
        print('== detectado kernel GPU en IR: genero CUDA con pipeline de buffering ==')
        from gen_cuda import genera_cuda_desde_ir
        cu = genera_cuda_desde_ir(ir)
        fuente = os.path.join(d, 'kernel.cu')
        exe = os.path.join(d, 'kernel.exe')
        with open(fuente, 'w', encoding='utf-8') as f:
            f.write(cu)
        if os.name == 'nt':
            if not VCVARS:
                print('NVCC FALLO: no se encontro vcvars64.bat (defina GENESIS_VCVARS)')
                return 1
            cmd = ('call "%s" >nul 2>&1 && "%s" -std=c++17 -O3 -arch=%s '
                   '-I "%s" "%s" -o "%s"' % (VCVARS, NVCC, _cu_arch(), CUDA_DIR, fuente, exe))
            r = subprocess.run(cmd, capture_output=True, text=True, shell=True)
        else:
            cmd = [NVCC, '-std=c++17', '-O3', '-arch=' + _cu_arch(),
                   '-I', CUDA_DIR, fuente, '-o', exe]
            r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print('NVCC FALLO:', (r.stdout or '')[:1000], (r.stderr or '')[:1000])
            return 1
        print('COMPILADO:', exe)
        if correr:
            res = subprocess.run([exe] + args_gpu)
            return res.returncode
        return 0

    print('== sin kernel GPU en IR: genero C y compilo con gcc ==')
    from gen_c import c_de_ir
    c = c_de_ir(ir)
    fuente = os.path.join(d, 'prog.c')
    exe = os.path.join(d, 'prog.exe')
    with open(fuente, 'w', encoding='utf-8') as f:
        f.write(c)
    env = entorno_con(GCC)
    r = subprocess.run([GCC, fuente, '-O3', '-march=native', '-o', exe] + flags_libm(),
                       capture_output=True, text=True, env=env)
    if r.returncode != 0:
        print('GCC FALLO:', (r.stderr or '')[:500])
        return 1
    print('COMPILADO:', exe)
    if correr:
        res = subprocess.run([exe], capture_output=True, text=True)
        print('SALIDA:', res.stdout.strip())
        print('CODIGO:', res.returncode)
    return 0


if __name__ == '__main__':
    sys.exit(main())
