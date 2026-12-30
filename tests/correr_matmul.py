# -*- coding: utf-8 -*-
"""Pruebas de los kernels matmul frente a cuBLAS en la RTX 5070.

Comprueba:
  - matmul_doblebuffer.cu y matmul_regtile.cu existen y conservan su kernel;
  - ambos compilan con nvcc y verifican sus resultados en la GPU;
  - matmul_grande.cu compila con cuBLAS y sirve de referencia;
  - con N=4096 y 5 repeticiones, cada kernel rinde al menos el 25% de cuBLAS.

Cada archivo y cada compilacion se comprueba por separado: un fallo queda
aislado en su prueba y no aborta las demas.

Uso: PYTHONDONTWRITEBYTECODE=1 python tests/correr_matmul.py
Si no hay nvcc/GPU/RTX 5070, informa SKIP y termina con 0 salvo fallos de fuente.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.join(RAIZ, 'tests'))
from gen_entorno import nvcc_path, vcvars_path  # noqa: E402

NVCC = nvcc_path()
VCVARS = vcvars_path()
CUDA_DIR = os.path.join(RAIZ, 'src', 'backends', 'cuda')
TENSOR_DIR = os.path.join(RAIZ, 'src', 'backends', 'tensor')
MATMUL_DOBLEBUFFER = os.path.join(TENSOR_DIR, 'matmul_doblebuffer.cu')
MATMUL_REGTILE = os.path.join(TENSOR_DIR, 'matmul_regtile.cu')
MATMUL_CUBLAS = os.path.join(TENSOR_DIR, 'matmul_grande.cu')
MATMUL_PRUEBAS = (
    ('matmul_doblebuffer', MATMUL_DOBLEBUFFER),
    ('matmul_regtile', MATMUL_REGTILE),
)
MATMUL_REPETICIONES = 5
MIN_EFICACIA_CUBLAS = 0.25
GPU_OBJETIVO = 'RTX 5070'

fallos = []
pruebas = 0


def check(cond, nombre, detalle=''):
    global pruebas
    pruebas += 1
    if cond:
        print('OK     %s%s' % (nombre, (' - ' + detalle) if detalle else ''))
    else:
        fallos.append(nombre)
        print('FALLO  %s%s' % (nombre, (' - ' + detalle) if detalle else ''))


def lee_fuente(ruta):
    try:
        with open(ruta, encoding='utf-8') as f:
            return f.read()
    except Exception:
        return ''


def problema_fuente_matmul(texto, kernel):
    if not texto.strip():
        return 'archivo ausente o vacio'
    marcas = (
        '#include <mma.h>',
        '__global__ void %s(' % kernel,
        'wmma::mma_sync(',
        'wmma::store_matrix_sync(',
        '%s<<<' % kernel,
        'int main()',
        'comprobacion OK',
        'comprobacion FALLO',
        'return ok ? 0 : 1;',
        '#define N 4096',
    )
    faltan = [m for m in marcas if m not in texto]
    if faltan:
        return 'faltan marcas: ' + ', '.join(faltan)
    return ''


def problema_fuente_cublas(texto):
    if not texto.strip():
        return 'archivo ausente o vacio'
    marcas = ('#include <cublas_v2.h>', 'cublasGemmEx(', 'cuBLAS', '#define N 4096')
    faltan = [m for m in marcas if m not in texto]
    if faltan:
        return 'faltan marcas: ' + ', '.join(faltan)
    return ''


def prueba_fuentes():
    ok = {}
    for kernel, ruta in MATMUL_PRUEBAS:
        problema = problema_fuente_matmul(lee_fuente(ruta), kernel)
        check(not problema, '%s.cu es valido y conserva kernel y comprobacion' % kernel,
              problema or ruta)
        ok[kernel] = not problema
    problema = problema_fuente_cublas(lee_fuente(MATMUL_CUBLAS))
    check(not problema, 'matmul_grande.cu es valido y usa cuBLAS',
          problema or MATMUL_CUBLAS)
    ok['matmul_grande'] = not problema
    return ok


def compila_con_nvcc(d, fuente, nombre_exe, libs=''):
    exe = os.path.join(d, nombre_exe)
    if os.name == 'nt':
        bat = os.path.join(d, 'build.bat')
        with open(bat, 'w', encoding='utf-8') as f:
            f.write('@echo off\r\n')
            f.write('call "%s"\r\n' % VCVARS)
            f.write('"%s" -std=c++17 -O3 -arch=sm_120 -I "%s" "%s" -o "%s" %s\r\n' % (
                NVCC, CUDA_DIR, fuente, exe, libs))
            f.write('exit /b %errorlevel%\r\n')
        r = subprocess.run(['cmd', '/c', bat], capture_output=True, text=True,
                           encoding='utf-8', errors='replace', timeout=300)
    else:
        cmd = [NVCC, '-std=c++17', '-O3', '-arch=sm_120', '-I', CUDA_DIR, fuente, '-o', exe]
        if libs:
            cmd.extend(libs.split())
        r = subprocess.run(cmd, capture_output=True, text=True,
                           encoding='utf-8', errors='replace', timeout=300)
    return exe, r


def ejecuta(exe, env=None):
    try:
        r = subprocess.run([exe], capture_output=True, text=True, env=env,
                           encoding='utf-8', errors='replace', timeout=120)
        return r.returncode, (r.stdout or r.stderr or '').strip()
    except Exception as e:
        return -1, 'excepcion al ejecutar: %s' % str(e)[:300]


def compila(d, fuente, nombre_exe, nombre_prueba, libs=''):
    try:
        exe, r = compila_con_nvcc(d, fuente, nombre_exe, libs)
        ok = r.returncode == 0 and os.path.isfile(exe)
        detalle = 'rc=%d %s' % (r.returncode, (r.stderr or r.stdout or '')[:400])
    except Exception as e:
        exe, ok, detalle = None, False, 'excepcion al compilar: %s' % str(e)[:400]
    check(ok, nombre_prueba, detalle)
    return exe if ok else None


def hay_nvcc():
    nvcc_ok = bool(shutil.which(NVCC) or os.path.isfile(NVCC))
    return nvcc_ok and (os.name != 'nt' or bool(VCVARS))


def hay_gpu():
    if not hay_nvcc():
        return False
    try:
        r = subprocess.run(['nvidia-smi', '-L'], capture_output=True, text=True, timeout=20)
        return r.returncode == 0 and 'GPU' in r.stdout
    except Exception:
        return False


def entorno_rtx_5070():
    try:
        r = subprocess.run(['nvidia-smi', '--query-gpu=index,name', '--format=csv,noheader'],
                           capture_output=True, text=True, timeout=20)
    except Exception:
        return None
    if r.returncode != 0:
        return None
    for linea in r.stdout.splitlines():
        partes = linea.split(',', 1)
        if len(partes) == 2 and GPU_OBJETIVO.lower() in partes[1].lower():
            env = dict(os.environ)
            env['CUDA_VISIBLE_DEVICES'] = partes[0].strip()
            return env
    return None


def mediana(valores):
    orden = sorted(valores)
    if not orden:
        return 0.0
    mitad = len(orden) // 2
    if len(orden) % 2:
        return orden[mitad]
    return (orden[mitad - 1] + orden[mitad]) / 2.0


def parse_matmul_salida(salida):
    m_gpu = re.search(r'GPU:\s*(.+?)\s*\(SM\s+([0-9.]+)\)', salida)
    m_ms = re.search(r'([0-9]+(?:\.[0-9]+)?)\s*ms\s*->\s*([0-9]+(?:\.[0-9]+)?)\s*GFLOPS', salida)
    m_err = re.search(r'error_rel=([0-9.eE+-]+)', salida)
    if not (m_gpu and m_ms and m_err):
        return None
    return {'gpu': m_gpu.group(1).strip(), 'ms': float(m_ms.group(1)),
            'gflops': float(m_ms.group(2)), 'error_rel': float(m_err.group(1))}


def parse_cublas_salida(salida):
    m_gpu = re.search(r'GPU:\s*(.+?)\s*\(SM\s+([0-9.]+)\)', salida)
    m_ms = re.search(r'cuBLAS\s*\.+\s*([0-9]+(?:\.[0-9]+)?)\s*ms\s*->\s*([0-9]+(?:\.[0-9]+)?)\s*GFLOPS', salida)
    if not (m_gpu and m_ms):
        return None
    return {'gpu': m_gpu.group(1).strip(), 'ms': float(m_ms.group(1)),
            'gflops': float(m_ms.group(2))}


def prueba_kernel(kernel, ruta, env):
    d = tempfile.mkdtemp(prefix='genesis_%s_test_' % kernel)
    etiqueta = kernel.split('_', 1)[1]
    try:
        exe = compila(d, ruta, kernel + '.exe', '%s compila con nvcc' % kernel)
        if not exe:
            return []
        muestras = []
        errores_rc = []
        errores_ok = []
        ultima_salida = ''
        for _ in range(MATMUL_REPETICIONES):
            rc, salida = ejecuta(exe, env=env)
            ultima_salida = salida
            if rc != 0:
                errores_rc.append('rc=%d %s' % (rc, salida[:300]))
                continue
            datos = parse_matmul_salida(salida)
            ok = (datos is not None and datos['error_rel'] <= 1e-2
                  and 'comprobacion OK' in salida and 'comprobacion FALLO' not in salida
                  and (' %s ' % etiqueta) in salida and ' GFLOPS' in salida)
            if ok:
                muestras.append(datos)
            else:
                errores_ok.append(salida[:300])
        check(not errores_rc, '%s se ejecuta en GPU' % kernel,
              errores_rc[0] if errores_rc else 'x%d' % MATMUL_REPETICIONES)
        ok = not errores_ok and len(muestras) == MATMUL_REPETICIONES
        check(ok, '%s verificacion de resultados y rendimiento pasa' % kernel,
              (errores_ok[0] if errores_ok else ultima_salida)[:400])
        return muestras
    finally:
        shutil.rmtree(d, ignore_errors=True)


def prueba_cublas(env):
    d = tempfile.mkdtemp(prefix='genesis_matmul_cublas_test_')
    try:
        exe = compila(d, MATMUL_CUBLAS, 'matmul_grande.exe',
                      'matmul_grande compila con cuBLAS', '-lcublas')
        if not exe:
            return []
        refs = []
        errores = []
        for _ in range(MATMUL_REPETICIONES):
            rc, salida = ejecuta(exe, env=env)
            datos = parse_cublas_salida(salida) if rc == 0 else None
            if datos:
                refs.append(datos)
            else:
                errores.append('rc=%d %s' % (rc, salida[:300]))
        check(len(refs) == MATMUL_REPETICIONES, 'cuBLAS se ejecuta en la %s' % GPU_OBJETIVO,
              errores[0] if errores else 'muestras=%d' % len(refs))
        return refs
    finally:
        shutil.rmtree(d, ignore_errors=True)


def compara_con_cublas(muestras, refs):
    if not refs:
        check(False, 'cuBLAS de referencia disponible en la %s' % GPU_OBJETIVO,
              'sin muestras de cuBLAS')
        return
    med_ms_ref = mediana([x['ms'] for x in refs])
    med_gf_ref = mediana([x['gflops'] for x in refs])
    for kernel, _ in MATMUL_PRUEBAS:
        datos_k = muestras.get(kernel) or []
        if not datos_k:
            check(False, '%s rinde cerca de cuBLAS en la %s (N=4096, %d reps)' % (
                kernel, GPU_OBJETIVO, MATMUL_REPETICIONES),
                'sin muestras validas del kernel')
            continue
        en_gpu = (GPU_OBJETIVO.lower() in datos_k[0]['gpu'].lower() and
                  GPU_OBJETIVO.lower() in refs[0]['gpu'].lower())
        med_ms = mediana([x['ms'] for x in datos_k])
        med_gf = mediana([x['gflops'] for x in datos_k])
        eficacia = (med_ms_ref / med_ms) if med_ms > 0 else 0.0
        check(en_gpu and eficacia >= MIN_EFICACIA_CUBLAS,
              '%s rinde cerca de cuBLAS en la %s (N=4096, %d reps)' % (
                  kernel, GPU_OBJETIVO, MATMUL_REPETICIONES),
              'kernel=%.2f ms (%.0f GFLOPS) cuBLAS=%.2f ms (%.0f GFLOPS) '
              'eficiencia=%.1f%% minimo=%.0f%% gpu=%s' % (
                  med_ms, med_gf, med_ms_ref, med_gf_ref, eficacia * 100.0,
                  MIN_EFICACIA_CUBLAS * 100.0, datos_k[0]['gpu']))


def main():
    if os.environ.get('GENESIS_SIN_GPU') == '1':
        print('SKIP: matmul GPU omitida explicitamente por GENESIS_SIN_GPU=1')
        print('\nMatmul GPU: 0 pruebas · 0 fallos')
        return 0
    fuentes_ok = prueba_fuentes()
    if not hay_gpu():
        print('SKIP: no hay nvcc/GPU disponible en esta maquina')
        print('\nMatmul GPU: %d pruebas · %d fallos' % (pruebas, len(fallos)))
        if fallos:
            print('Fallos: ' + ', '.join(fallos))
        return 1 if fallos else 0
    env = entorno_rtx_5070()
    if env is None:
        print('SKIP: no hay %s para comparar matmul con cuBLAS' % GPU_OBJETIVO)
        print('\nMatmul GPU: %d pruebas · %d fallos' % (pruebas, len(fallos)))
        if fallos:
            print('Fallos: ' + ', '.join(fallos))
        return 1 if fallos else 0
    muestras = {}
    for kernel, ruta in MATMUL_PRUEBAS:
        if fuentes_ok.get(kernel):
            muestras[kernel] = prueba_kernel(kernel, ruta, env)
    refs = prueba_cublas(env) if fuentes_ok.get('matmul_grande') else []
    compara_con_cublas(muestras, refs)
    print('\nMatmul GPU: %d pruebas · %d fallos' % (pruebas, len(fallos)))
    if fallos:
        print('Fallos: ' + ', '.join(fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
