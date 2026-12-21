# -*- coding: utf-8 -*-
"""GENESIS - backend CUDA v0.1.
Reconoce:
   gpu(cuda) {
       for i in 0..N {
           c[i] = a[i] + b[i];
       }
   }
y genera un .cu con kernel + host (reserva, verificacion y tiempos CPU vs GPU).

Uso: python gen_cuda.py [archivo.gen]   -> imprime el .cu
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'parser'))
from gen_parser import parsear  # noqa: E402

OPS = {'+': '+', '-': '-', '*': '*'}

PLANTILLA = r'''// Generado por GENESIS (backend CUDA)
#include <cstdio>
#include <cuda_runtime.h>

#define N ({N})

__global__ void kernel(const float* a, const float* b, float* c, int n) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i < n) c[i] = a[i] {OP} b[i];
}

int main() {
    size_t bytes = N * sizeof(float);
    float *ha = (float*)malloc(bytes), *hb = (float*)malloc(bytes), *hc = (float*)malloc(bytes);
    for (int i = 0; i < N; i++) {{ ha[i] = i * 0.5f; hb[i] = i * 0.25f; }}

    cudaEvent_t e0, e1;
    cudaEventCreate(&e0); cudaEventCreate(&e1);
    cudaEventRecord(e0);
    for (int i = 0; i < N; i++) hc[i] = ha[i] {OP} hb[i];
    cudaEventRecord(e1); cudaEventSynchronize(e1);
    float ms_cpu = 0; cudaEventElapsedTime(&ms_cpu, e0, e1);

    float *da, *db, *dc;
    cudaMalloc(&da, bytes); cudaMalloc(&db, bytes); cudaMalloc(&dc, bytes);
    cudaMemcpy(da, ha, bytes, cudaMemcpyHostToDevice);
    cudaMemcpy(db, hb, bytes, cudaMemcpyHostToDevice);
    int hilos = 64, bloques = (N + hilos - 1) / hilos;  // 64 = medido como el mejor en la RTX 5070
    kernel<<<bloques, hilos>>>(da, db, dc, N);
    cudaDeviceSynchronize();
    cudaEventRecord(e0);
    for (int r = 0; r < 10; r++) kernel<<<bloques, hilos>>>(da, db, dc, N);
    cudaEventRecord(e1); cudaEventSynchronize(e1);
    float ms_gpu = 0; cudaEventElapsedTime(&ms_gpu, e0, e1);
    ms_gpu /= 10;
    cudaMemcpy(hc, dc, bytes, cudaMemcpyDeviceToHost);

    int malos = 0;
    for (int i = 0; i < N; i++) if (hc[i] != ha[i] {OP} hb[i]) malos++;

    int dev = 0; cudaGetDevice(&dev);
    cudaDeviceProp prop; cudaGetDeviceProperties(&prop, dev);
    printf("GPU: %s (SM %d.%d)\n", prop.name, prop.major, prop.minor);
    printf("N = %d\n", N);
    printf("CPU .... %.3f ms\n", ms_cpu);
    printf("GPU .... %.3f ms  (media de 10)\n", ms_gpu);
    printf("resultados incorrectos: %d\n", malos);
    return malos;
}
'''


class ErrorGen(Exception):
    pass


def busca_gpu(ast):
    for d in ast.attrs['decls']:
        if d.kind == 'fn':
            cuerpo = d.attrs['cuerpo']
            if cuerpo.kind == 'bloque':
                for s in cuerpo.attrs['sentencias']:
                    if s.kind == 'gpu':
                        return s
    raise ErrorGen('no encuentro ningun bloque gpu(cuda) { ... }')


def analiza_tensor(gpu):
    cuerpo = gpu.attrs['cuerpo']
    sents = cuerpo.attrs['sentencias'] if cuerpo.kind == 'bloque' else []
    if len(sents) != 1 or sents[0].kind != 'assign':
        raise ErrorGen('dentro de gpu(tensor) espero una asignacion: c = a @ b')
    asig = sents[0]
    destino = asig.attrs['target']
    valor = asig.attrs['valor']
    if destino.kind != 'id' or valor.kind != 'binop' or valor.attrs['op'] != '@':
        raise ErrorGen('la forma tiene que ser: c = a @ b')
    if valor.attrs['izq'].kind != 'id' or valor.attrs['der'].kind != 'id':
        raise ErrorGen('a y b deben ser identificadores')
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
        raise ErrorGen('de momento solo gpu(cuda)')
    cuerpo = gpu.attrs['cuerpo']
    if not cuerpo.attrs['sentencias'] or cuerpo.attrs['sentencias'][0].kind != 'for':
        raise ErrorGen('dentro de gpu(cuda) espero un for')
    bucle = cuerpo.attrs['sentencias'][0]
    n = bucle.attrs['fin']
    if n.kind != 'num':
        raise ErrorGen('el limite del for debe ser un numero')
    var = bucle.attrs['var']
    sents = bucle.attrs['cuerpo'].attrs['sentencias']
    if len(sents) != 1 or sents[0].kind != 'assign':
        raise ErrorGen('espero una sola asignacion dentro del for')
    asig = sents[0]
    destino = asig.attrs['target']
    valor = asig.attrs['valor']
    if destino.kind != 'index' or destino.attrs['indice'].kind != 'id':
        raise ErrorGen('el destino debe ser x[i]')
    if destino.attrs['indice'].attrs['nombre'] != var:
        raise ErrorGen('el indice debe ser la variable del for')
    if valor.kind != 'binop':
        raise ErrorGen('el valor debe ser a[i] + b[i]')
    izq, der = valor.attrs['izq'], valor.attrs['der']
    if izq.kind != 'index' or der.kind != 'index':
        raise ErrorGen('espero a[i] + b[i]')
    op = valor.attrs['op']
    if op not in OPS:
        raise ErrorGen('operador no soportado: ' + op)
    return {'N': n.attrs['valor'], 'op': OPS[op],
            'a': izq.attrs['base'].attrs['nombre'], 'b': der.attrs['base'].attrs['nombre'],
            'c': destino.attrs['base'].attrs['nombre']}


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
    if gpu.attrs['unidad'] == 'tensor':
        datos = analiza_tensor(gpu)
        print(PLANTILLA_TENSOR.replace('{C}', datos['c']).replace('{A}', datos['a']).replace('{B}', datos['b']))
    else:
        datos = analiza_gpu(gpu)
        cu = PLANTILLA.replace('{N}', str(datos['N'])).replace('{OP}', datos['op'])
        cu = cu.replace('{{', '{').replace('}}', '}')
        print(cu)
