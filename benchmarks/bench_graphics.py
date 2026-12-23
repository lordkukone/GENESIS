# -*- coding: utf-8 -*-
"""GENESIS - medicion del backend grafico Vulkan (fase 2 inicial).

Compila benchmarks/omega_graphics.cpp y los shaders con src/backends/vulkan/build_vulkan.py,
ejecuta el backend con ventana y swapchain reales y guarda:
  benchmarks/resultados_omega/graphics_runs.csv
  benchmarks/resultados_omega/graphics_summary.json

No asume resultados: V-Sync, VRR, presente sin sincronizacion y latencia de
entrada se miden con VK_EXT_present_timing y SendInput. En una maquina sin
Vulkan/ventana falla con un mensaje claro.

Uso: PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_graphics.py [--quick]
"""
import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, 'src', 'backends', 'vulkan'))
import build_vulkan  # noqa: E402

SALIDA = os.path.join(RAIZ, 'benchmarks', 'resultados_omega')


def parse_json(salida):
    for linea in salida.splitlines():
        if linea.startswith('RESULT_JSON '):
            return json.loads(linea[len('RESULT_JSON '):])
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--quick', action='store_true')
    args = ap.parse_args()

    d = tempfile.mkdtemp(prefix='genesis_bench_graphics_')
    try:
        exe, shaders, log = build_vulkan.compila_backend(d)
        if args.quick:
            plan = [
                ('fifo_60', ['--present-mode', 'fifo', '--target-fps', '60', '--frames', '45', '--warmup', '5']),
                ('fifo_45', ['--present-mode', 'fifo', '--target-fps', '45', '--frames', '36', '--warmup', '5']),
                ('immediate', ['--present-mode', 'immediate', '--frames', '60', '--warmup', '5']),
                ('input_fifo_60', ['--present-mode', 'fifo', '--target-fps', '60', '--input-test', '--frames', '40', '--warmup', '5']),
            ]
        else:
            plan = [
                ('fifo_60', ['--present-mode', 'fifo', '--target-fps', '60', '--frames', '180', '--warmup', '30']),
                ('fifo_45', ['--present-mode', 'fifo', '--target-fps', '45', '--frames', '120', '--warmup', '20']),
                ('immediate', ['--present-mode', 'immediate', '--frames', '240', '--warmup', '30']),
                ('mailbox', ['--present-mode', 'mailbox', '--frames', '120', '--warmup', '20']),
                ('input_fifo_60', ['--present-mode', 'fifo', '--target-fps', '60', '--input-test', '--frames', '120', '--warmup', '10']),
            ]
        corridas = []
        for etiqueta, argv in plan:
            cmd = [exe, '--shaders', shaders] + argv
            r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8',
                               errors='replace', timeout=120)
            datos = parse_json(r.stdout)
            if r.returncode != 0 or datos is None:
                err = (r.stderr or '').strip()
                if 'no soportado' in err or 'no se pudo iniciar' in err:
                    print('%-18s OMITIDO: %s' % (etiqueta, err.splitlines()[0]))
                    corridas.append({'etiqueta': etiqueta, 'omitido': True, 'error': err, 'argv': ' '.join(argv)})
                    continue
                print(r.stdout[-1500:])
                print(r.stderr[-1500:])
                raise SystemExit('fallo %s (rc=%d)' % (etiqueta, r.returncode))
            datos['etiqueta'] = etiqueta
            datos['omitido'] = False
            datos['argv'] = ' '.join(argv)
            corridas.append(datos)
            vrr_info = 'VRR=%s' % datos.get('vrr_status', '?')
            if datos.get('input_test'):
                extra = ' input->present p50=%.2f ms (n=%d)' % (
                    datos.get('input_to_present_p50_ms', 0.0), datos.get('input_to_present_count', 0))
            else:
                extra = ' present_p50=%.3f ms (%d int, %d sin etapa)' % (
                    datos.get('present_interval_p50_ms', 0.0),
                    datos.get('present_intervals', 0), datos.get('present_stage_missing', 0))
            print('%-18s %-9s %8.2f FPS  %s%s' % (
                etiqueta, datos.get('present_mode', '?'), datos.get('host_fps', 0.0),
                vrr_info, extra))

        os.makedirs(SALIDA, exist_ok=True)
        csv_path = os.path.join(SALIDA, 'graphics_runs.csv')
        campos = ['etiqueta', 'omitido', 'device', 'present_mode', 'target_fps', 'frames',
                  'warmup', 'rendered_frames', 'host_fps', 'present_fps',
                  'refresh_duration_ns', 'refresh_interval_ns', 'refresh_hz', 'vrr_status',
                  'vrr_active', 'present_timing_supported', 'present_timing_active',
                  'display_stage', 'time_domain', 'present_timing_found',
                  'present_timing_complete', 'present_stage_missing', 'present_intervals',
                  'present_interval_mean_ms', 'present_interval_p50_ms',
                  'present_interval_p95_ms', 'present_interval_p99_ms',
                  'present_interval_min_ms', 'present_interval_max_ms',
                  'present_interval_ratio_to_refresh', 'present_intervals_below_refresh',
                  'present_intervals_below_half_refresh',
                  'present_intervals_near_refresh_5pct', 'submit_to_present_mean_ms',
                  'submit_to_present_p95_ms', 'vrr_paced_interval_median_ms',
                  'vrr_paced_abs_error_mean_ms', 'vrr_paced_within_2ms_ratio',
                  'input_test', 'input_sent', 'input_delivered', 'input_to_submit_mean_ms',
                  'input_to_submit_p95_ms', 'input_to_present_count',
                  'input_to_present_mean_ms', 'input_to_present_p50_ms',
                  'input_to_present_p95_ms', 'input_to_present_p99_ms', 'calibrated',
                  'calibration_max_deviation_ns', 'timing_queue_full', 'error', 'argv']
        with open(csv_path, 'w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=campos, extrasaction='ignore')
            w.writeheader()
            for c in corridas:
                w.writerow(c)

        resumen = {
            'backend': 'src/backends/vulkan/genesis_vulkan.hpp',
            'runner': 'benchmarks/omega_graphics.cpp',
            'compilador': 'g++ -std=c++17 -O2 + glslc (Vulkan SDK)',
            'notas': [
                'V-Sync/VRR: propiedades de VkSwapchainTimingPropertiesEXT y tiempos reales de primera salida de pixel.',
                'VRR activo solo si refreshInterval == UINT64_MAX; fixed_refresh si duration == interval.',
                'Tearing: IMMEDIATE se mide por intervalos no sincronizados; no se verifica visualmente con camara.',
                'Latencia de entrada: SendInput sintetico (tecla F13) hasta primera salida de pixel, no entrada humana real.',
                'En ventana con compositor (DWM) puede haber coalescencia o latencia extra; se reporta sin corregir.',
            ],
            'corridas': corridas,
        }
        json_path = os.path.join(SALIDA, 'graphics_summary.json')
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(resumen, f, indent=2, ensure_ascii=False)
            f.write('\n')
        print('escrito:', csv_path)
        print('escrito:', json_path)
    finally:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == '__main__':
    main()
