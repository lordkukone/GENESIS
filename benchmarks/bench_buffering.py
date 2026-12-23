# -*- coding: utf-8 -*-
"""GENESIS - benchmark reproducible del pipeline de buffering (fase 1).

Compila benchmarks/omega_buffering.cu con nvcc y ejecuta la matriz de pruebas:
  - cargas ligeras/medias/pesadas con single, double y triple;
  - cadencias objetivo 60/144/240 Hz (presupuesto de frame, no V-Sync real);
  - politicas adaptativas throughput/latency/stability y cambio seguro;
  - una pasada de portabilidad en la segunda GPU local si existe;
  - comprobacion de fugas con ciclos de crear/destruir pipeline.

Uso:
  PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_buffering.py [--quick] [--no-build]
Salidas: benchmarks/resultados_omega/buffering_runs.csv y buffering_summary.json
No instala nada ni modifica drivers ni CUDA.
"""
import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FUENTE = os.path.join(RAIZ, 'benchmarks', 'omega_buffering.cu')
SALIDA = os.path.join(RAIZ, 'benchmarks', 'resultados_omega')
EXE = os.path.join(RAIZ, 'benchmarks', 'omega_buffering.exe')
VCVARS_CANDIDATOS = [
    r'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat',
    r'C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat',
    r'C:\Program Files (x86)\Microsoft Visual Studio\2019\BuildTools\VC\Auxiliary\Build\vcvars64.bat',
]


def busca_nvcc():
    n = shutil.which('nvcc')
    if n:
        return n
    base = r'C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA'
    if os.path.isdir(base):
        for v in sorted(os.listdir(base), reverse=True):
            p = os.path.join(base, v, 'bin', 'nvcc.exe')
            if os.path.isfile(p):
                return p
    raise SystemExit('no encuentro nvcc')


def compila(arch='sm_120'):
    nvcc = busca_nvcc()
    vcvars = next((p for p in VCVARS_CANDIDATOS if os.path.isfile(p)), None)
    if not vcvars:
        raise SystemExit('no encuentro vcvars64.bat')
    bat = os.path.join(tempfile.gettempdir(), 'genesis_bench_buffering_build.bat')
    with open(bat, 'w', encoding='utf-8') as f:
        f.write('@echo off\r\n')
        f.write('call "%s"\r\n' % vcvars)
        f.write('"%s" -std=c++17 -O3 -arch=%s "%s" -o "%s"\r\n' % (nvcc, arch, FUENTE, EXE))
        f.write('exit /b %errorlevel%\r\n')
    try:
        r = subprocess.run(['cmd', '/c', bat], capture_output=True, text=True)
    finally:
        try:
            os.remove(bat)
        except OSError:
            pass
    if r.returncode != 0:
        print(r.stdout[-2000:])
        print(r.stderr[-2000:])
        raise SystemExit('nvcc fallo con codigo %d' % r.returncode)
    print('compilado:', EXE)


def ejecuta(args, timeout=240):
    r = subprocess.run([EXE] + [str(a) for a in args], capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=timeout)
    datos = None
    for linea in r.stdout.splitlines():
        if linea.startswith('RESULT_JSON '):
            datos = json.loads(linea[len('RESULT_JSON '):])
    if r.returncode != 0 or datos is None:
        print(r.stdout[-1500:])
        print(r.stderr[-1500:])
        raise SystemExit('fallo la ejecucion %r (rc=%d)' % (args, r.returncode))
    datos['device_free_delta'] = datos['device_free_after'] - datos['device_free_before']
    return datos


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--quick', action='store_true')
    ap.add_argument('--no-build', action='store_true')
    ap.add_argument('--arch', default='sm_120')
    args = ap.parse_args()

    os.makedirs(SALIDA, exist_ok=True)
    if not args.no_build or not os.path.isfile(EXE):
        compila(args.arch)

    corridas = []

    def corre(etiqueta, args_cli):
        d = ejecuta(args_cli)
        d['etiqueta'] = etiqueta
        corridas.append(d)
        print('%-34s %-8s %5.1f fps  1%%=%5.1f  lat_p95=%6.2f ms  err=%d' % (
            etiqueta, d['mode'], d['fps_mean'], d['fps_1pct_low'],
            d['latency_p95_ms'], d['checksum_errors']))
        return d

    # 1) Cargas x modos fijos en la GPU principal.
    cargas = [
        ('ligera', 262144, 4, 800),
        ('media', 1048576, 8, 700),
        ('pesada', 4194304, 8, 240),
    ]
    if args.quick:
        cargas = [('media', 1048576, 8, 300)]
    for nombre, elems, iters, frames in cargas:
        for modo in ('single', 'double', 'triple'):
            corre('%s/%s' % (nombre, modo), [
                '--device', 0, '--mode', modo, '--frames', frames, '--warmup', 60,
                '--elements', elems, '--cpu-iters', iters])

    # 2) Cadencias objetivo (presupuesto de frame; no es V-Sync real).
    if not args.quick:
        for hz, frames in ((60, 180), (144, 240), (240, 300)):
            for modo in ('single', 'double', 'triple'):
                corre('hz%d/%s' % (hz, modo), [
                    '--device', 0, '--mode', modo, '--hz', hz, '--frames', frames,
                    '--warmup', 60, '--elements', 1048576, '--cpu-iters', 8])

    # 3) Politicas adaptativas y cambio seguro con reevaluacion.
    if not args.quick:
        for pol in ('throughput', 'latency', 'stability'):
            corre('adapt/%s' % pol, [
                '--device', 0, '--mode', 'adaptive', '--policy', pol, '--frames', 400,
                '--warmup', 60, '--elements', 1048576, '--cpu-iters', 8,
                '--window', 80, '--probe-rounds', 2, '--exploit', 200])
        corre('adapt/reeval-throughput', [
            '--device', 0, '--mode', 'adaptive', '--policy', 'throughput',
            '--frames', 500, '--warmup', 60, '--elements', 1048576, '--cpu-iters', 8,
            '--window', 60, '--probe-rounds', 1, '--exploit', 150, '--reeval', 1])

    # 4) Segunda GPU local (portabilidad dentro del mismo nodo).
    if not args.quick:
        try:
            for modo in ('single', 'double', 'triple'):
                corre('gpu1/%s' % modo, [
                    '--device', 1, '--mode', modo, '--frames', 500, '--warmup', 60,
                    '--elements', 1048576, '--cpu-iters', 8])
        except SystemExit as e:
            print('segunda GPU omitida:', e)

    # 5) Comprobacion de fugas: crear/destruir pipeline 20 veces.
    r = subprocess.run([EXE, '--device', '0', '--leak-iters', '20', '--frames', '30',
                        '--warmup', '10', '--elements', '262144', '--mode', 'double'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace',
                       timeout=120)
    linea_leak = next((l for l in r.stdout.splitlines() if l.startswith('leak-check:')), '')
    m_leak = re.search(r'delta=(-?\d+) bytes errores=(\d+)', linea_leak)
    if r.returncode != 0 or not m_leak or int(m_leak.group(1)) != 0 or int(m_leak.group(2)) != 0:
        print(r.stdout[-1500:])
        print(r.stderr[-1500:])
        raise SystemExit('leak-check fallo (rc=%d, linea=%r)' % (r.returncode, linea_leak))
    leak_delta = int(m_leak.group(1))

    campos = ['etiqueta', 'gpu', 'sm', 'device', 'mode', 'policy', 'hz', 'elements',
              'cpu_iters', 'frames', 'warmup', 'pinned', 'slots', 'host_bytes',
              'device_bytes', 'frames_recorded', 'fps_mean', 'fps_1pct_low',
              'fps_01pct_low', 'frametime_mean_ms', 'frametime_p50_ms',
              'frametime_p95_ms', 'frametime_p99_ms', 'frametime_max_ms',
              'frametime_std_ms', 'drift_pct', 'latency_mean_ms', 'latency_p50_ms',
              'latency_p95_ms', 'latency_p99_ms', 'gpu_mean_ms', 'h2d_mean_ms',
              'kernel_mean_ms', 'd2h_mean_ms', 'checksum_errors', 'reuse_waits',
              'probe_frames', 'adaptive_chosen', 'selected_history',
              'device_free_delta']
    csv_path = os.path.join(SALIDA, 'buffering_runs.csv')
    with open(csv_path, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=campos, extrasaction='ignore')
        w.writeheader()
        for d in corridas:
            fila = dict(d)
            fila['selected_history'] = ' '.join(str(x) for x in d.get('selected_history', []))
            w.writerow(fila)

    resumen = {'corridas': len(corridas), 'leak_check': linea_leak,
               'leak_delta_bytes': leak_delta, 'resultados': corridas}
    with open(os.path.join(SALIDA, 'buffering_summary.json'), 'w', encoding='utf-8') as f:
        json.dump(resumen, f, indent=2, ensure_ascii=False)

    print('\nleak:', linea_leak or '(sin linea leak-check)')
    print('escrito:', csv_path)
    return 0


if __name__ == '__main__':
    sys.exit(main())
