# -*- coding: utf-8 -*-
"""GENESIS - medicion del pipeline de buffering usado por un gpu(cuda) real.

Compila tests/programas/gpu_vec.gen con genesis_build.py (gen_cuda.py ->
genesis_pipeline.hpp) y ejecuta el binario generado en single/double/triple.
Guarda CSV y resumen JSON en benchmarks/resultados_omega/.

Uso:
  PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_gpu_buffering.py [--quick]
Salidas:
  benchmarks/resultados_omega/gpu_vec_buffering_runs.csv
  benchmarks/resultados_omega/gpu_vec_buffering_summary.json
"""
import argparse
import csv
import json
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(RAIZ, 'src', 'compiler', 'genesis_build.py')
FUENTE = os.path.join(RAIZ, 'tests', 'programas', 'gpu_vec.gen')
SALIDA = os.path.join(RAIZ, 'benchmarks', 'resultados_omega')


def parse_json(salida):
    datos = None
    gpu = ''
    for linea in salida.splitlines():
        if linea.startswith('GPU: ') and ' (SM ' in linea:
            gpu = linea[len('GPU: '):].strip()
        if linea.startswith('RESULT_JSON '):
            datos = json.loads(linea[len('RESULT_JSON '):])
    if datos is not None:
        datos['gpu'] = gpu
    return datos


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--quick', action='store_true')
    ap.add_argument('--frames', type=int, default=None)
    ap.add_argument('--warmup', type=int, default=None)
    ap.add_argument('--cpu-iters', type=int, default=0)
    args = ap.parse_args()
    frames = args.frames if args.frames is not None else (12 if args.quick else 40)
    warmup = args.warmup if args.warmup is not None else (3 if args.quick else 8)

    env = dict(os.environ)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    r = subprocess.run([sys.executable, BUILD, FUENTE], capture_output=True, text=True,
                       env=env, encoding='utf-8', errors='replace', timeout=300)
    exe = None
    for linea in r.stdout.splitlines():
        if linea.startswith('COMPILADO: '):
            exe = linea[len('COMPILADO: '):].strip()
    if r.returncode != 0 or not exe or not os.path.isfile(exe):
        print(r.stdout)
        print(r.stderr)
        raise SystemExit('no se pudo compilar el gpu(cuda) real con genesis_build.py')

    corridas = []
    for modo in ('single', 'double', 'triple'):
        cmd = [exe, '--mode', modo, '--frames', str(frames), '--warmup', str(warmup),
               '--cpu-iters', str(args.cpu_iters)]
        rr = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8',
                            errors='replace', timeout=300)
        datos = parse_json(rr.stdout)
        if rr.returncode != 0 or datos is None:
            print(rr.stdout)
            print(rr.stderr)
            raise SystemExit('fallo en modo %s (rc=%d)' % (modo, rr.returncode))
        datos['etiqueta'] = 'gpu_vec/%s' % modo
        corridas.append(datos)
        print('%-18s %-6s %6.1f FPS  ft_p95=%6.2f ms  lat_p95=%6.2f ms  '
              'err=%d  esperas=%d' % (
                  datos['etiqueta'], datos['mode'], datos['fps_mean'],
                  datos['frametime_p95_ms'], datos['latency_p95_ms'],
                  datos['checksum_errors'], datos['reuse_waits']))

    base = corridas[0]['fps_mean'] if corridas[0]['fps_mean'] > 0 else 1.0
    for d in corridas:
        d['fps_vs_single'] = d['fps_mean'] / base

    os.makedirs(SALIDA, exist_ok=True)
    csv_path = os.path.join(SALIDA, 'gpu_vec_buffering_runs.csv')
    campos = ['etiqueta', 'gpu', 'mode', 'slots', 'pinned', 'elements', 'op', 'frames',
              'warmup', 'cpu_iters', 'fps_mean', 'fps_vs_single', 'frametime_mean_ms',
              'frametime_p95_ms', 'latency_mean_ms', 'latency_p95_ms', 'gpu_mean_ms',
              'h2d_mean_ms', 'kernel_mean_ms', 'd2h_mean_ms', 'checksum_errors',
              'reuse_waits', 'host_bytes', 'device_bytes', 'device_free_delta']
    with open(csv_path, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=campos, extrasaction='ignore')
        w.writeheader()
        for d in corridas:
            w.writerow(d)

    resumen = {
        'fuente': os.path.relpath(FUENTE, RAIZ).replace('\\', '/'),
        'compilador': 'genesis_build.py -> nvcc -std=c++17 -O3 -arch=sm_120',
        'frame': {'frames': frames, 'warmup': warmup, 'cpu_iters': args.cpu_iters},
        'corridas': corridas,
    }
    json_path = os.path.join(SALIDA, 'gpu_vec_buffering_summary.json')
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(resumen, f, indent=2, ensure_ascii=False)
        f.write('\n')
    print('escrito:', csv_path)
    print('escrito:', json_path)


if __name__ == '__main__':
    main()
