# -*- coding: utf-8 -*-
"""GENESIS BUILD - un solo comando para todo: detecta GPU y compila lo que toca.
   python genesis_build.py programa.gen [--run]
   - con bloque gpu(...): genera el kernel CUDA y lo compila con nvcc
   - sin bloque gpu:     genera C y lo compila con gcc
"""
import os
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(RAIZ, '..')
sys.path.insert(0, os.path.join(SRC, 'parser'))
sys.path.insert(0, os.path.join(SRC, 'semantica'))
sys.path.insert(0, os.path.join(SRC, 'ir'))
sys.path.insert(0, os.path.join(SRC, 'backends', 'cuda'))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from gen_parser import parsear  # noqa: E402
from gen_tipos import analiza  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_opt import optimiza  # noqa: E402

GCC = r'C:\msys64\mingw64\bin\gcc.exe'
VCVARS = r'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat'
NVCC = r'C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.4\bin\nvcc.exe'


def tiene_gpu(ast):
    for d in ast.attrs['decls']:
        if d.kind == 'fn' and d.attrs['cuerpo'].kind == 'bloque':
            for s in d.attrs['cuerpo'].attrs['sentencias']:
                if s.kind == 'gpu':
                    return True
    return False


def main():
    if len(sys.argv) < 2:
        print('uso: python genesis_build.py programa.gen [--run]')
        return 1
    ruta = sys.argv[1]
    texto = open(ruta, encoding='utf-8').read()
    ast = parsear(texto)
    analiza(ast)
    d = tempfile.mkdtemp(prefix='genesis_build_')

    if tiene_gpu(ast):
        print('== detectado bloque GPU: genero kernel CUDA ==')
        from gen_cuda import PLANTILLA, PLANTILLA_TENSOR, analiza_gpu, analiza_tensor, busca_gpu
        gpu = busca_gpu(ast)
        if gpu.attrs['unidad'] == 'tensor':
            datos = analiza_tensor(gpu)
            cu = PLANTILLA_TENSOR.replace('{C}', datos['c']).replace('{A}', datos['a']).replace('{B}', datos['b'])
        else:
            datos = analiza_gpu(gpu)
            cu = PLANTILLA.replace('{N}', str(datos['N'])).replace('{OP}', datos['op'])
            cu = cu.replace('{{', '{').replace('}}', '}')
        fuente = os.path.join(d, 'kernel.cu')
        exe = os.path.join(d, 'kernel.exe')
        open(fuente, 'w', encoding='utf-8').write(cu)
        cmd = 'call "%s" >nul 2>&1 && "%s" "%s" -o "%s" -arch=sm_120 -O3' % (VCVARS, NVCC, fuente, exe)
        r = subprocess.run(cmd, capture_output=True, text=True, shell=True)
        if r.returncode != 0:
            print('NVCC FALLO:', (r.stdout or '')[:500], (r.stderr or '')[:500])
            return 1
        print('COMPILADO:', exe)
        if '--run' in sys.argv:
            subprocess.run([exe])
    else:
        print('== sin GPU: genero C y compilo con gcc ==')
        from gen_c import c_de_ir
        from gen_verificador import exige_ir_valida
        ir = a_ir(ast)
        exige_ir_valida(ir)
        ir = optimiza(ir)
        exige_ir_valida(ir)
        c = c_de_ir(ir)
        fuente = os.path.join(d, 'prog.c')
        exe = os.path.join(d, 'prog.exe')
        open(fuente, 'w', encoding='utf-8').write(c)
        env = dict(os.environ)
        env['PATH'] = r'C:\msys64\mingw64\bin;' + env.get('PATH', '')
        r = subprocess.run([GCC, fuente, '-O3', '-march=native', '-o', exe], capture_output=True, text=True, env=env)
        if r.returncode != 0:
            print('GCC FALLO:', (r.stderr or '')[:500])
            return 1
        print('COMPILADO:', exe)
        if '--run' in sys.argv:
            r = subprocess.run([exe], capture_output=True, text=True)
            print('SALIDA:', r.stdout.strip())
            print('CODIGO:', r.returncode)
    return 0


if __name__ == '__main__':
    sys.exit(main())
