# -*- coding: utf-8 -*-
"""Pruebas de integracion gen_cuda.py / genesis_build.py con genesis_pipeline.hpp.

Comprueba:
  - gpu(cuda) genera codigo que usa genesis::FramePipeline (modo binario);
  - gpu(tensor) conserva su plantilla wmma sin cambios;
  - genesis_build.py compila y ejecuta un gpu(cuda) real;
  - single/double/triple funcionan, comprueban resultados y reutilizan slots;
  - las operaciones binarias suma, resta y multiplicacion dan resultados
    correctos en la biblioteca.

Uso: PYTHONDONTWRITEBYTECODE=1 python tests/correr_gpu_buffering.py
Si no hay nvcc/GPU, informa SKIP y termina con 0.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, 'src', 'parser'))
sys.path.insert(0, os.path.join(RAIZ, 'src', 'backends', 'cuda'))
sys.path.insert(0, os.path.join(RAIZ, 'src', 'compiler'))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

from gen_parser import parsear  # noqa: E402
from gen_cuda import busca_gpu, genera_cuda  # noqa: E402

VCVARS = r'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat'
NVCC = r'C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.4\bin\nvcc.exe'
CUDA_DIR = os.path.join(RAIZ, 'src', 'backends', 'cuda')
BUILD = os.path.join(RAIZ, 'src', 'compiler', 'genesis_build.py')
PROGRAMA_GPU = os.path.join(RAIZ, 'tests', 'programas', 'gpu_vec.gen')
PROGRAMA_TENSOR = os.path.join(RAIZ, 'tests', 'programas', 'gpu_tensor.gen')
MATMUL_DOBLEBUFFER = os.path.join(RAIZ, 'src', 'backends', 'tensor', 'matmul_doblebuffer.cu')
MATMUL_REGTILE = os.path.join(RAIZ, 'src', 'backends', 'tensor', 'matmul_regtile.cu')
MATMUL_PRUEBAS = (
    ('matmul_doblebuffer', MATMUL_DOBLEBUFFER),
    ('matmul_regtile', MATMUL_REGTILE),
)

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


def compila_con_nvcc(d, fuente, nombre_exe):
    exe = os.path.join(d, nombre_exe)
    bat = os.path.join(d, 'build.bat')
    with open(bat, 'w', encoding='utf-8') as f:
        f.write('@echo off\r\n')
        f.write('call "%s"\r\n' % VCVARS)
        f.write('"%s" -std=c++17 -O3 -arch=sm_120 -I "%s" "%s" -o "%s"\r\n' % (
            NVCC, CUDA_DIR, fuente, exe))
        f.write('exit /b %errorlevel%\r\n')
    r = subprocess.run(['cmd', '/c', bat], capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=300)
    return exe, r


def parse_json(salida):
    for linea in salida.splitlines():
        if linea.startswith('RESULT_JSON '):
            return json.loads(linea[len('RESULT_JSON '):])
    return None


def hay_gpu():
    if not (os.path.isfile(VCVARS) and os.path.isfile(NVCC)):
        return False
    try:
        r = subprocess.run(['nvidia-smi', '-L'], capture_output=True, text=True, timeout=20)
        return r.returncode == 0 and 'GPU' in r.stdout
    except Exception:
        return False


def prueba_estatica():
    ast = parsear(open(PROGRAMA_GPU, encoding='utf-8').read())
    cu = genera_cuda(busca_gpu(ast))
    check('#include "genesis_pipeline.hpp"' in cu, 'gpu(cuda) incluye genesis_pipeline.hpp')
    check('genesis::FramePipeline pipe(cfg);' in cu, 'gpu(cuda) instancia FramePipeline')
    check('cfg.binary = true;' in cu, 'gpu(cuda) activa el modo binario')
    check('#define OP_CODE (0)' in cu and 'cfg.op = OP_CODE;' in cu,
          'gpu(cuda) mapea + a la operacion 0')
    check('RESULT_JSON' in cu and '--mode single|double|triple|adaptive' in cu,
          'el ejecutable generado permite medir modos y adaptativo')
    check('genesis::AdaptiveBuffering selector(pipe, acfg);' in cu and
          '--policy throughput|latency|stability' in cu and
          'static double percentil' not in cu,
          'gpu(cuda) integra el controlador adaptativo de la biblioteca')
    bench = open(os.path.join(RAIZ, 'benchmarks', 'omega_buffering.cu'), encoding='utf-8').read()
    check('AdaptiveBuffering selector(pipe, acfg);' in bench and
          'puntua(' not in bench and 'static double percentil' not in bench and
          'static double media' not in bench,
          'el banco usa AdaptiveBuffering sin duplicar sondeo ni puntuacion')

    for op, codigo in (('-', 1), ('*', 2)):
        fuente = '''module demo;
fn main() -> i32 {
    gpu(cuda) {
        for i in 0..1024 {
            c[i] = a[i] %s b[i];
        }
    }
    return 0;
}
''' % op
        ast_op = parsear(fuente)
        cu_op = genera_cuda(busca_gpu(ast_op))
        check('#define OP_CODE (%d)' % codigo in cu_op and 'c[i] = a[i] %s b[i]' % op in cu_op,
              'gpu(cuda) mapea %s a la operacion %d' % (op, codigo))

    ast_t = parsear(open(PROGRAMA_TENSOR, encoding='utf-8').read())
    cu_t = genera_cuda(busca_gpu(ast_t))
    check('wmma' in cu_t and 'genesis_pipeline.hpp' not in cu_t,
          'gpu(tensor) conserva la plantilla wmma')


def prueba_build_real():
    env = dict(os.environ)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    cmd = [sys.executable, BUILD, PROGRAMA_GPU, '--run', '--',
           '--mode', 'single', '--frames', '4', '--warmup', '1']
    r = subprocess.run(cmd, capture_output=True, text=True, env=env,
                       encoding='utf-8', errors='replace', timeout=300)
    datos = parse_json(r.stdout)
    check(r.returncode == 0, 'genesis_build compila y ejecuta gpu_vec.gen', 'rc=%d' % r.returncode)
    check(datos is not None, 'gpu_vec.gen imprime RESULT_JSON')
    if datos:
        check(datos.get('checksum_errors') == 0 and datos.get('frames_recorded') == 4,
              'gpu_vec.gen sin errores de comprobacion',
              'errores=%s frames=%s' % (datos.get('checksum_errors'), datos.get('frames_recorded')))
        check(datos.get('elements') == 16777216 and datos.get('op') == '+',
              'gpu_vec.gen conserva N y operacion del bloque')
        check(datos.get('slots') == 1 and datos.get('reuse_waits', 0) >= 2,
              'gpu_vec.gen reutiliza el slot en modo single',
              'esperas=%s' % datos.get('reuse_waits'))
        check(datos.get('host_bytes', 0) == datos.get('device_bytes', 1) and datos.get('host_bytes', 0) > 0,
              'pool de buffers con tamanos coherentes')


def prueba_modos():
    env = dict(os.environ)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    d = tempfile.mkdtemp(prefix='genesis_gpu_buffering_test_')
    try:
        fuente = os.path.join(d, 'gpu_small.gen')
        with open(fuente, 'w', encoding='utf-8') as f:
            f.write('''module demo;
fn main() -> i32 {
    gpu(cuda) {
        for i in 0..262144 {
            c[i] = a[i] + b[i];
        }
    }
    return 0;
}
''')
        r = subprocess.run([sys.executable, BUILD, fuente], capture_output=True, text=True,
                           env=env, encoding='utf-8', errors='replace', timeout=300)
        exe = None
        for linea in r.stdout.splitlines():
            if linea.startswith('COMPILADO: '):
                exe = linea[len('COMPILADO: '):].strip()
        check(r.returncode == 0 and exe and os.path.isfile(exe),
              'genesis_build compila un gpu(cuda) pequeno', 'rc=%d' % r.returncode)
        if not exe:
            return
        for modo, slots in (('single', 1), ('double', 2), ('triple', 3)):
            r = subprocess.run([exe, '--mode', modo, '--frames', '30', '--warmup', '4',
                                '--cpu-iters', '2'], capture_output=True, text=True,
                               timeout=120)
            datos = parse_json(r.stdout)
            check(r.returncode == 0 and datos is not None,
                  'pipeline %s ejecuta' % modo, 'rc=%d' % r.returncode)
            if not datos:
                continue
            check(datos.get('checksum_errors') == 0,
                  'pipeline %s sin errores de comprobacion' % modo,
                  'errores=%s' % datos.get('checksum_errors'))
            check(datos.get('mode') == modo and datos.get('slots') == slots,
                  'pipeline %s usa %d slot' % (modo, slots),
                  'slots=%s' % datos.get('slots'))
            check(datos.get('frames_recorded') == 30,
                  'pipeline %s registra los 30 frames' % modo,
                  'frames=%s' % datos.get('frames_recorded'))
            check(datos.get('reuse_waits', 0) > 0,
                  'pipeline %s espera antes de reutilizar un slot' % modo,
                  'esperas=%s' % datos.get('reuse_waits'))
            check(datos.get('fps_mean', 0) > 0 and datos.get('latency_p95_ms', 0) > 0,
                  'pipeline %s mide FPS y latencia' % modo,
                  'fps=%.1f lat_p95=%.2f ms' % (datos.get('fps_mean', 0),
                                                datos.get('latency_p95_ms', 0)))
        r = subprocess.run([exe, '--mode', 'adaptive', '--policy', 'stability',
                            '--frames', '30', '--warmup', '4', '--cpu-iters', '2',
                            '--probe-rounds', '1', '--probe-frames', '8'],
                           capture_output=True, text=True, timeout=180)
        datos = parse_json(r.stdout)
        check(r.returncode == 0 and datos is not None,
              'pipeline adaptive ejecuta', 'rc=%d' % r.returncode)
        if datos:
            elegido = datos.get('adaptive_chosen')
            check(datos.get('mode') == 'adaptive' and datos.get('policy') == 'stability',
                  'adaptive conserva modo y politica')
            check(datos.get('frames_recorded') == 30 and datos.get('probe_frames') == 24,
                  'adaptive separa sondeo y frames medidos',
                  'frames=%s sondeo=%s' % (datos.get('frames_recorded'), datos.get('probe_frames')))
            check(datos.get('checksum_errors') == 0,
                  'adaptive sin errores de comprobacion', 'errores=%s' % datos.get('checksum_errors'))
            check(elegido in (1, 2, 3) and datos.get('slots') == elegido and
                  datos.get('selected_history') == [elegido],
                  'adaptive elige un modo valido y lo registra',
                  'elegido=%s historial=%s' % (elegido, datos.get('selected_history')))
        r = subprocess.run([exe, '--mode', 'adaptive', '--policy', 'throughput',
                            '--frames', '16', '--warmup', '2', '--cpu-iters', '1',
                            '--probe-rounds', '1', '--probe-frames', '8',
                            '--exploit', '8', '--reeval', '1'],
                           capture_output=True, text=True, timeout=180)
        datos = parse_json(r.stdout)
        check(r.returncode == 0 and datos is not None,
              'pipeline adaptive con reeval ejecuta', 'rc=%d' % r.returncode)
        if datos:
            check(datos.get('frames_recorded') == 16 and datos.get('probe_frames') == 48,
                  'adaptive con reeval mantiene frames y sondeos',
                  'frames=%s sondeo=%s' % (datos.get('frames_recorded'), datos.get('probe_frames')))
            hist = datos.get('selected_history') or []
            check(len(hist) >= 1 and datos.get('checksum_errors') == 0,
                  'adaptive con reeval registra historial y comprueba resultados',
                  'historial=%s errores=%s' % (hist, datos.get('checksum_errors')))
    finally:
        shutil.rmtree(d, ignore_errors=True)


def prueba_operaciones():
    d = tempfile.mkdtemp(prefix='genesis_gpu_ops_test_')
    try:
        fuente = os.path.join(d, 'ops.cu')
        with open(fuente, 'w', encoding='utf-8') as f:
            f.write(r'''#include <cstdio>
#include "genesis_pipeline.hpp"
int main() {
    int mal = 0;
    for (int op = 0; op < 3; ++op) {
        genesis::PipelineConfig cfg;
        cfg.elements = 4096;
        cfg.max_slots = 3;
        cfg.frames_in_flight = 2;
        cfg.binary = true;
        cfg.op = op;
        cfg.threads = 128;
        genesis::FramePipeline p(cfg);
        p.start_recording();
        for (int fr = 0; fr < 12; ++fr) p.submit((uint64_t)fr, 1);
        std::vector<genesis::FrameSample> m = p.finish();
        genesis::PipelineCounters c = p.counters();
        bool ok = c.checksum_errors == 0 && c.frames_reaped == 12 && m.size() == 12;
        std::printf("op=%d %s\n", op, ok ? "OK" : "FALLO");
        if (!ok) mal++;
    }
    return mal ? 1 : 0;
}
''')
        exe, r = compila_con_nvcc(d, fuente, 'ops.exe')
        check(r.returncode == 0 and os.path.isfile(exe), 'compila prueba de operaciones binarias')
        if not os.path.isfile(exe):
            return
        r = subprocess.run([exe], capture_output=True, text=True, timeout=120)
        check(r.returncode == 0, 'suma, resta y multiplicacion dan resultados correctos',
              r.stdout.strip().replace('\n', ' | '))
        for op in ('op=0', 'op=1', 'op=2'):
            check('%s OK' % op in r.stdout, 'operacion %s verificada' % op.split('=')[1])
    finally:
        shutil.rmtree(d, ignore_errors=True)


def problema_fuente_matmul(texto, kernel):
    if not texto.strip():
        return 'archivo vacio'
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
    )
    faltan = [m for m in marcas if m not in texto]
    if faltan:
        return 'faltan marcas: ' + ', '.join(faltan)
    return ''


def prueba_matmul_contenido(kernel, ruta):
    texto = ''
    if os.path.isfile(ruta):
        with open(ruta, encoding='utf-8') as f:
            texto = f.read()
    problema = problema_fuente_matmul(texto, kernel)
    check(not problema,
          '%s.cu es valido y conserva kernel y comprobacion' % kernel,
          problema or 'bytes=%d' % len(texto.encode('utf-8')))
    return not problema


def prueba_matmul_gpu(kernel, ruta):
    d = tempfile.mkdtemp(prefix='genesis_%s_test_' % kernel)
    etiqueta = kernel.split('_', 1)[1]
    try:
        exe, r = compila_con_nvcc(d, ruta, kernel + '.exe')
        check(r.returncode == 0 and os.path.isfile(exe),
              '%s compila con nvcc' % kernel,
              'rc=%d %s' % (r.returncode, (r.stderr or r.stdout or '')[:400]))
        if not os.path.isfile(exe):
            return
        r = subprocess.run([exe], capture_output=True, text=True,
                           encoding='utf-8', errors='replace', timeout=120)
        salida = (r.stdout or r.stderr or '').strip()
        check(r.returncode == 0, '%s se ejecuta en GPU' % kernel,
              'rc=%d %s' % (r.returncode, salida[:400]))
        m = re.search(r'error_rel=([0-9.eE+-]+)', salida)
        ok = (m is not None and float(m.group(1)) <= 1e-2
              and 'comprobacion OK' in salida and 'comprobacion FALLO' not in salida
              and (' %s ' % etiqueta) in salida and ' GFLOPS' in salida)
        check(ok, '%s verificacion de resultados y rendimiento pasa' % kernel, salida[:400])
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main():
    fuentes_ok = {kernel: prueba_matmul_contenido(kernel, ruta)
                  for kernel, ruta in MATMUL_PRUEBAS}
    if not hay_gpu():
        print('SKIP: no hay nvcc/GPU disponible en esta maquina')
        print('\nBuffering GPU: %d pruebas · %d fallos' % (pruebas, len(fallos)))
        if fallos:
            print('Fallos: ' + ', '.join(fallos))
        return 1 if fallos else 0
    for kernel, ruta in MATMUL_PRUEBAS:
        if fuentes_ok[kernel]:
            prueba_matmul_gpu(kernel, ruta)
    prueba_estatica()
    prueba_build_real()
    prueba_modos()
    prueba_operaciones()
    print('\nBuffering GPU: %d pruebas · %d fallos' % (pruebas, len(fallos)))
    if fallos:
        print('Fallos: ' + ', '.join(fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
