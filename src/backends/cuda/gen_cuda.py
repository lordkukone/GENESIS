# -*- coding: utf-8 -*-
"""GENESIS - backend CUDA v0.2 con pipeline de buffering de fase 1.
Reconoce:
   gpu(cuda) {
       for i in 0..N {
           c[i] = a[i] + b[i];
       }
   }
y genera un .cu que usa genesis::FramePipeline (single/double/triple/adaptive,
streams, eventos, memoria pinned y comprobacion de resultados).

Uso: python gen_cuda.py [archivo.gen]   -> imprime el .cu
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'parser'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'ir'))
from diagnostico import ErrorBackend  # noqa: E402
from gen_parser import parsear  # noqa: E402
from gen_gpu_ir import lineas_gpu_ir  # noqa: E402

OPS = {'+': '+', '-': '-', '*': '*', '/': '/'}
OP_IDS = {'+': 0, '-': 1, '*': 2, '/': 3}

PLANTILLA = r'''// Generado por GENESIS (backend CUDA + pipeline de buffering fase 1)
// Bloque gpu(cuda) traducido: @@C@@[i] = @@A@@[i] @@OP@@ @@B@@[i]
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include <algorithm>
#include <cuda_runtime.h>
#include "genesis_pipeline.hpp"

#define N (@@N@@)
#define OP_CODE (@@OP_ID@@)

static void uso(const char* prog) {
    std::printf("uso: %s [--mode single|double|triple|adaptive] [--frames N] [--warmup N]\n"
                "          [--policy throughput|latency|stability] [--probe-rounds N]\n"
                "          [--probe-frames N] [--exploit N] [--reeval 0|1]\n"
                "          [--hysteresis X] [--cpu-iters N] [--threads N] [--no-pinned]\n", prog);
}

int main(int argc, char** argv) {
    const char* modo = "double";
    const char* politica_txt = "throughput";
    int frames = 60;
    int warmup = 10;
    int cpu_iters = 0;
    int threads = 256;
    int probe_rounds = 2;
    int probe_ventana = 30;
    int exploit = 60;
    int reeval = 0;
    double hysteresis = 0.03;
    bool use_pinned = true;
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--mode") == 0 && i + 1 < argc) modo = argv[++i];
        else if (std::strcmp(argv[i], "--frames") == 0 && i + 1 < argc) frames = std::atoi(argv[++i]);
        else if (std::strcmp(argv[i], "--warmup") == 0 && i + 1 < argc) warmup = std::atoi(argv[++i]);
        else if (std::strcmp(argv[i], "--policy") == 0 && i + 1 < argc) politica_txt = argv[++i];
        else if (std::strcmp(argv[i], "--probe-rounds") == 0 && i + 1 < argc) probe_rounds = std::atoi(argv[++i]);
        else if (std::strcmp(argv[i], "--probe-frames") == 0 && i + 1 < argc) probe_ventana = std::atoi(argv[++i]);
        else if (std::strcmp(argv[i], "--exploit") == 0 && i + 1 < argc) exploit = std::atoi(argv[++i]);
        else if (std::strcmp(argv[i], "--reeval") == 0 && i + 1 < argc) reeval = std::atoi(argv[++i]);
        else if (std::strcmp(argv[i], "--hysteresis") == 0 && i + 1 < argc) hysteresis = std::atof(argv[++i]);
        else if (std::strcmp(argv[i], "--cpu-iters") == 0 && i + 1 < argc) cpu_iters = std::atoi(argv[++i]);
        else if (std::strcmp(argv[i], "--threads") == 0 && i + 1 < argc) threads = std::atoi(argv[++i]);
        else if (std::strcmp(argv[i], "--no-pinned") == 0) use_pinned = false;
        else if (std::strcmp(argv[i], "--help") == 0 || std::strcmp(argv[i], "-h") == 0) { uso(argv[0]); return 0; }
        else { std::fprintf(stderr, "argumento desconocido: %s\n", argv[i]); uso(argv[0]); return 2; }
    }
    bool adaptativo = (std::strcmp(modo, "adaptive") == 0);
    int slots = 0;
    if (std::strcmp(modo, "single") == 0) slots = 1;
    else if (std::strcmp(modo, "double") == 0) slots = 2;
    else if (std::strcmp(modo, "triple") == 0) slots = 3;
    else if (adaptativo) slots = 2;
    else { std::fprintf(stderr, "modo invalido: %s\n", modo); return 2; }
    genesis::BufferingPolicy policy;
    if (!genesis::politica_desde_texto(politica_txt, policy)) {
        std::fprintf(stderr, "politica invalida: %s\n", politica_txt);
        return 2;
    }
    if (frames < 1 || warmup < 0) { std::fprintf(stderr, "frames debe ser >= 1 y warmup >= 0\n"); return 2; }
    if (cpu_iters < 0 || threads < 1 || threads > 1024) {
        std::fprintf(stderr, "cpu-iters/threads fuera de rango\n");
        return 2;
    }
    if (probe_rounds < 1 || probe_ventana < 8 || exploit < 1 || hysteresis < 0.0 ||
        (reeval != 0 && reeval != 1)) {
        std::fprintf(stderr, "parametros adaptativos fuera de rango\n");
        return 2;
    }

    int dev = 0;
    cudaGetDevice(&dev);
    cudaDeviceProp prop;
    cudaGetDeviceProperties(&prop, dev);

    int errores = 0;
    int frames_registrados = 0;
    double fps = 0.0, ft_mean = 0.0, ft_p95 = 0.0;
    double lat_mean = 0.0, lat_p95 = 0.0;
    double gpu_mean = 0.0, h2d_mean = 0.0, ker_mean = 0.0, d2h_mean = 0.0;
    unsigned long long reuse_waits = 0;
    unsigned long long probe_total = 0;
    int adapt_elegido = 0;
    std::vector<int> historial;
    size_t host_bytes = 0, dev_bytes = 0;
    size_t libre_antes = 0, libre_despues = 0;
    bool pinned_real = false;
    try {
        genesis::PipelineConfig cfg;
        cfg.elements = N;
        cfg.max_slots = 3;
        cfg.frames_in_flight = slots;
        cfg.use_pinned = use_pinned;
        cfg.threads = threads;
        cfg.binary = true;
        cfg.op = OP_CODE;
        genesis::FramePipeline pipe(cfg);
        uint64_t siguiente_frame = 0;
        for (int f = 0; f < warmup; ++f) pipe.submit(siguiente_frame++, cpu_iters);
        pipe.drain();
        std::vector<genesis::FrameSample> muestras;
        if (!adaptativo) {
            pipe.start_recording();
            for (int f = 0; f < frames; ++f) pipe.submit(siguiente_frame++, cpu_iters);
            muestras = pipe.finish();
        } else {
            genesis::AdaptiveConfig acfg;
            acfg.policy = policy;
            acfg.probe_rounds = probe_rounds;
            acfg.probe_window = probe_ventana;
            acfg.exploit_frames = exploit;
            acfg.reeval = (reeval != 0);
            acfg.hysteresis = hysteresis;
            genesis::AdaptiveBuffering selector(pipe, acfg);
            selector.choose(siguiente_frame, cpu_iters);
            muestras = selector.measure(siguiente_frame, cpu_iters, frames);
            slots = selector.active_slots();
            adapt_elegido = slots;
            probe_total = (unsigned long long)selector.probe_frames();
            historial = selector.history();
        }

        std::vector<double> ft, lat, gpu, h2d, ker, d2h;
        for (const auto& m : muestras) {
            if (m.frame_time_ms > 0.0) ft.push_back(m.frame_time_ms);
            lat.push_back(m.latency_ms);
            gpu.push_back(m.gpu_ms);
            h2d.push_back(m.h2d_ms);
            ker.push_back(m.kernel_ms);
            d2h.push_back(m.d2h_ms);
        }
        frames_registrados = (int)muestras.size();
        ft_mean = genesis::media(ft);
        ft_p95 = genesis::percentil(ft, 0.95);
        fps = ft_mean > 0.0 ? 1000.0 / ft_mean : 0.0;
        lat_mean = genesis::media(lat);
        lat_p95 = genesis::percentil(lat, 0.95);
        gpu_mean = genesis::media(gpu);
        h2d_mean = genesis::media(h2d);
        ker_mean = genesis::media(ker);
        d2h_mean = genesis::media(d2h);
        const genesis::PipelineCounters& c = pipe.counters();
        errores = (int)c.checksum_errors;
        reuse_waits = c.slots_reused_waits;
        host_bytes = pipe.mem_host_bytes();
        dev_bytes = pipe.mem_device_bytes();
        libre_antes = pipe.device_free_before();
        pinned_real = pipe.host_pinned();
    } catch (const std::exception& e) {
        std::fprintf(stderr, "error del pipeline: %s\n", e.what());
        return 3;
    }
    {
        size_t total = 0;
        cudaMemGetInfo(&libre_despues, &total);
    }
    long long libre_delta = (long long)libre_despues - (long long)libre_antes;

    std::printf("GPU: %s (SM %d.%d)\n", prop.name, prop.major, prop.minor);
    std::printf("GENESIS gpu(cuda): N=%d op=%s modo=%s slots=%d pinned=%s hilos=%d\n",
                N, "@@OP@@", modo, slots, pinned_real ? "si" : "no", threads);
    std::printf("frames medidos=%d FPS medio=%.1f frametime p95=%.3f ms latencia p95=%.3f ms\n",
                frames_registrados, fps, ft_p95, lat_p95);
    std::printf("GPU: H2D=%.3f ms kernel=%.3f ms D2H=%.3f ms total=%.3f ms\n",
                h2d_mean, ker_mean, d2h_mean, gpu_mean);
    std::printf("comprobacion: errores=%d esperas_reuso=%llu\n", errores, reuse_waits);
    std::printf("memoria: host=%zu device=%zu libre_antes=%zu libre_despues=%zu delta=%lld bytes\n",
                host_bytes, dev_bytes, libre_antes, libre_despues, libre_delta);
    if (adaptativo) {
        std::printf("adaptive: elegido=%d politica=%s sondeo_frames=%llu seleccion_historial =",
                    adapt_elegido, genesis::nombre_politica(policy), probe_total);
        for (int m : historial) std::printf(" %d", m);
        std::printf("\n");
    }
    std::printf("RESULT_JSON {\"mode\":\"%s\",\"slots\":%d,\"pinned\":%s,\"elements\":%d,"
                "\"op\":\"@@OP@@\",\"frames\":%d,\"warmup\":%d,\"cpu_iters\":%d,\"threads\":%d,"
                "\"frames_recorded\":%d,\"fps_mean\":%.3f,\"frametime_mean_ms\":%.4f,"
                "\"frametime_p95_ms\":%.4f,\"latency_mean_ms\":%.4f,\"latency_p95_ms\":%.4f,"
                "\"gpu_mean_ms\":%.4f,\"h2d_mean_ms\":%.4f,\"kernel_mean_ms\":%.4f,"
                "\"d2h_mean_ms\":%.4f,\"checksum_errors\":%d,\"reuse_waits\":%llu,"
                "\"host_bytes\":%zu,\"device_bytes\":%zu,\"device_free_before\":%zu,"
                "\"device_free_after\":%zu,\"device_free_delta\":%lld,"
                "\"policy\":\"%s\",\"probe_frames\":%llu,\"adaptive_chosen\":%d,"
                "\"selected_history\":[",
                modo, slots, pinned_real ? "true" : "false", N, frames, warmup, cpu_iters,
                threads, frames_registrados, fps, ft_mean, ft_p95, lat_mean, lat_p95,
                gpu_mean, h2d_mean, ker_mean, d2h_mean, errores, reuse_waits,
                host_bytes, dev_bytes, libre_antes, libre_despues, libre_delta,
                genesis::nombre_politica(policy), probe_total, adapt_elegido);
    for (size_t i = 0; i < historial.size(); ++i) {
        if (i) std::printf(",");
        std::printf("%d", historial[i]);
    }
    std::printf("]}\n");
    return errores == 0 ? 0 : 4;
}
'''


class ErrorGen(ErrorBackend):
    fase = 'backend_cuda'
    codigo_defecto = 'CUDA001'


def _falla(mensaje, nodo=None, codigo='CUDA001'):
    span = getattr(nodo, 'span', None) or {}
    linea = span.get('linea', 1) if isinstance(span, dict) else 1
    columna = span.get('columna', 1) if isinstance(span, dict) else 1
    raise ErrorGen(mensaje, linea=linea, columna=columna, codigo=codigo)


def busca_gpu(ast):
    for d in ast.attrs['decls']:
        if d.kind == 'fn':
            cuerpo = d.attrs['cuerpo']
            if cuerpo.kind == 'bloque':
                for s in cuerpo.attrs['sentencias']:
                    if s.kind == 'gpu':
                        return s
    _falla('no encuentro ningun bloque gpu(cuda) { ... }', ast)


def analiza_tensor(gpu):
    cuerpo = gpu.attrs['cuerpo']
    sents = cuerpo.attrs['sentencias'] if cuerpo.kind == 'bloque' else []
    if len(sents) != 1 or sents[0].kind != 'assign':
        _falla('dentro de gpu(tensor) espero una asignacion: c = a @ b', gpu)
    asig = sents[0]
    destino = asig.attrs['target']
    valor = asig.attrs['valor']
    if destino.kind != 'id' or valor.kind != 'binop' or valor.attrs['op'] != '@':
        _falla('la forma tiene que ser: c = a @ b', asig)
    if valor.attrs['izq'].kind != 'id' or valor.attrs['der'].kind != 'id':
        _falla('a y b deben ser identificadores', valor)
    return {'a': valor.attrs['izq'].attrs['nombre'], 'b': valor.attrs['der'].attrs['nombre'],
            'c': destino.attrs['nombre']}


PLANTILLA_TENSOR = r'''// Generado por GENESIS (backend Tensor Cores / wmma)
#include <cstdio>
#include <cuda_fp16.h>
#include <mma.h>
#include <cuda_runtime.h>

using namespace nvcuda;
#define N 512
#define TAM (N * N)

__global__ void matmul_clasico(const float* a, const float* b, float* c, int n) {
    int fila = blockIdx.y * blockDim.y + threadIdx.y;
    int col = blockIdx.x * blockDim.x + threadIdx.x;
    if (fila < n && col < n) {
        float suma = 0;
        for (int k = 0; k < n; k++) suma += a[fila * n + k] * b[k * n + col];
        c[fila * n + col] = suma;
    }
}

__global__ void matmul_tensor(const half* a, const half* b, float* c, int n) {
    wmma::fragment<wmma::matrix_a, 16, 16, 16, half, wmma::row_major> fa;
    wmma::fragment<wmma::matrix_b, 16, 16, 16, half, wmma::row_major> fb;
    wmma::fragment<wmma::accumulator, 16, 16, 16, float> fc;
    wmma::fill_fragment(fc, 0.0f);
    int fila = blockIdx.y * 16;
    int col = blockIdx.x * 16;
    for (int k = 0; k < n; k += 16) {
        wmma::load_matrix_sync(fa, a + fila * n + k, n);
        wmma::load_matrix_sync(fb, b + k * n + col, n);
        wmma::mma_sync(fc, fa, fb, fc);
    }
    wmma::store_matrix_sync(c + fila * n + col, fc, n, wmma::mem_row_major);
}

int main() {
    float* ha = (float*)malloc(TAM * 4); float* hb = (float*)malloc(TAM * 4); float* hc = (float*)malloc(TAM * 4);
    half* hha = (half*)malloc(TAM * 2); half* hhb = (half*)malloc(TAM * 2);
    for (int i = 0; i < TAM; i++) { ha[i] = (i % 7) * 0.1f; hb[i] = (i % 5) * 0.2f; hha[i] = __float2half(ha[i]); hhb[i] = __float2half(hb[i]); }
    float *da, *db, *dc; half *dha, *dhb;
    cudaMalloc(&da, TAM * 4); cudaMalloc(&db, TAM * 4); cudaMalloc(&dc, TAM * 4);
    cudaMalloc(&dha, TAM * 2); cudaMalloc(&dhb, TAM * 2);
    cudaMemcpy(da, ha, TAM * 4, cudaMemcpyHostToDevice);
    cudaMemcpy(db, hb, TAM * 4, cudaMemcpyHostToDevice);
    cudaMemcpy(dha, hha, TAM * 2, cudaMemcpyHostToDevice);
    cudaMemcpy(dhb, hhb, TAM * 2, cudaMemcpyHostToDevice);
    cudaEvent_t e0, e1; cudaEventCreate(&e0); cudaEventCreate(&e1);
    dim3 hilos(16, 16); dim3 bloques(N / 16, N / 16);
    matmul_clasico<<<bloques, hilos>>>(da, db, dc, N); cudaDeviceSynchronize();
    cudaEventRecord(e0); matmul_clasico<<<bloques, hilos>>>(da, db, dc, N); cudaEventRecord(e1); cudaEventSynchronize(e1);
    float ms1 = 0; cudaEventElapsedTime(&ms1, e0, e1);
    matmul_tensor<<<bloques, 32>>>(dha, dhb, dc, N); cudaDeviceSynchronize();
    cudaEventRecord(e0); for (int r = 0; r < 10; r++) matmul_tensor<<<bloques, 32>>>(dha, dhb, dc, N); cudaEventRecord(e1); cudaEventSynchronize(e1);
    float ms2 = 0; cudaEventElapsedTime(&ms2, e0, e1); ms2 /= 10;
    double flops = 2.0 * N * N * N;
    printf("matmul %dx%d (kernel generado por GENESIS: %s = %s @ %s)\n", N, N, "{C}", "{A}", "{B}");
    printf("clasico (CUDA Cores) .... %.2f ms  -> %.0f GFLOPS\n", ms1, flops / (ms1 * 1e6));
    printf("wmma    (Tensor Cores) .. %.2f ms  -> %.0f GFLOPS\n", ms2, flops / (ms2 * 1e6));
    printf("aceleracion: %.1fx\n", ms1 / ms2);
    return 0;
}
'''


def analiza_gpu(gpu):
    if gpu.attrs['unidad'] != 'cuda':
        _falla('de momento solo gpu(cuda)', gpu)
    cuerpo = gpu.attrs['cuerpo']
    if not cuerpo.attrs['sentencias'] or cuerpo.attrs['sentencias'][0].kind != 'for':
        _falla('dentro de gpu(cuda) espero un for', cuerpo)
    bucle = cuerpo.attrs['sentencias'][0]
    n = bucle.attrs['fin']
    if n.kind != 'num':
        _falla('el limite del for debe ser un numero', bucle)
    var = bucle.attrs['var']
    sents = bucle.attrs['cuerpo'].attrs['sentencias']
    if len(sents) != 1 or sents[0].kind != 'assign':
        _falla('espero una sola asignacion dentro del for', bucle)
    asig = sents[0]
    destino = asig.attrs['target']
    valor = asig.attrs['valor']
    if destino.kind != 'index' or destino.attrs['indice'].kind != 'id':
        _falla('el destino debe ser x[i]', destino)
    if destino.attrs['indice'].attrs['nombre'] != var:
        _falla('el indice debe ser la variable del for', destino.attrs['indice'])
    if valor.kind != 'binop':
        _falla('el valor debe ser a[i] + b[i]', valor)
    izq, der = valor.attrs['izq'], valor.attrs['der']
    if izq.kind != 'index' or der.kind != 'index':
        _falla('espero a[i] + b[i]', valor)
    op = valor.attrs['op']
    if op not in OPS:
        _falla('operador no soportado: ' + op, valor)
    return {'N': n.attrs['valor'], 'op': OPS[op], 'op_id': OP_IDS[op],
            'a': izq.attrs['base'].attrs['nombre'], 'b': der.attrs['base'].attrs['nombre'],
            'c': destino.attrs['base'].attrs['nombre']}


def genera_cuda(gpu):
    """Devuelve el .cu completo para un bloque gpu(...)."""
    if gpu.attrs['unidad'] == 'tensor':
        datos = analiza_tensor(gpu)
        return (PLANTILLA_TENSOR.replace('{C}', datos['c'])
                .replace('{A}', datos['a']).replace('{B}', datos['b']))
    datos = analiza_gpu(gpu)
    return (PLANTILLA.replace('@@N@@', str(datos['N']))
            .replace('@@OP@@', datos['op'])
            .replace('@@OP_ID@@', str(datos['op_id']))
            .replace('@@A@@', datos['a']).replace('@@B@@', datos['b'])
            .replace('@@C@@', datos['c']))


def genera_cuda_desde_ir(ir_texto):
    """Devuelve el .cu completo a partir de las ops GPU de la IR."""
    ops = [d for d in lineas_gpu_ir(ir_texto) if d.get('kind') != 'nop']
    if not ops:
        _falla('la IR no contiene ningun kernel GPU (gpu_map o gpu_matmul)')
    if len(ops) > 1:
        _falla('solo se soporta un kernel GPU por programa por ahora')
    d = ops[0]
    if d['kind'] == 'matmul':
        n = d.get('n', 512)
        cu = PLANTILLA_TENSOR.replace('#define N 512', '#define N %d' % n)
        return (cu.replace('{C}', d['c']).replace('{A}', d['a'])
                .replace('{B}', d['b']))
    if d['kind'] == 'map':
        op = d['op']
        if op not in OP_IDS:
            _falla('operador GPU no soportado: %s' % op)
        return (PLANTILLA.replace('@@N@@', str(d['n']))
                .replace('@@OP@@', op)
                .replace('@@OP_ID@@', str(OP_IDS[op]))
                .replace('@@A@@', d['a']).replace('@@B@@', d['b'])
                .replace('@@C@@', d['c']))
    _falla('instruccion GPU no soportada por el backend CUDA: %s' % d['kind'])


PROGRAMA = '''
module demo;
fn main() -> i32 {
    gpu(cuda) {
        for i in 0..16777216 {
            c[i] = a[i] + b[i];
        }
    }
    return 0;
}
'''

if __name__ == '__main__':
    texto = open(sys.argv[1], encoding='utf-8').read() if len(sys.argv) > 1 else PROGRAMA
    ast = parsear(texto)
    gpu = busca_gpu(ast)
    print(genera_cuda(gpu))
