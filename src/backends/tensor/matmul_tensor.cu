// Prueba de Tensor Cores: matmul clasico vs wmma (Tensor Cores), en la 5070
#include <cstdio>
#include <cuda_fp16.h>
#include <mma.h>
#include <cuda_runtime.h>

using namespace nvcuda;

#define N 1024
#define TAM (N * N)

// --- kernel clasico (CUDA Cores) ---
__global__ void matmul_clasico(const float* a, const float* b, float* c, int n) {
    int fila = blockIdx.y * blockDim.y + threadIdx.y;
    int col = blockIdx.x * blockDim.x + threadIdx.x;
    if (fila < n && col < n) {
        float suma = 0;
        for (int k = 0; k < n; k++) suma += a[fila * n + k] * b[k * n + col];
        c[fila * n + col] = suma;
    }
}

// --- kernel con Tensor Cores (wmma fp16) ---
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

    matmul_clasico<<<bloques, hilos>>>(da, db, dc, N);
    cudaDeviceSynchronize();
    cudaEventRecord(e0);
    matmul_clasico<<<bloques, hilos>>>(da, db, dc, N);
    cudaEventRecord(e1); cudaEventSynchronize(e1);
    float ms1 = 0; cudaEventElapsedTime(&ms1, e0, e1);

    matmul_tensor<<<bloques, 32>>>(dha, dhb, dc, N);
    cudaDeviceSynchronize();
    cudaEventRecord(e0);
    for (int r = 0; r < 5; r++) matmul_tensor<<<bloques, 32>>>(dha, dhb, dc, N);
    cudaEventRecord(e1); cudaEventSynchronize(e1);
    float ms2 = 0; cudaEventElapsedTime(&ms2, e0, e1);
    ms2 /= 5;

    double flops = 2.0 * N * N * N;
    printf("matmul %dx%d\n", N, N);
    printf("clasico (CUDA Cores) .... %.2f ms  -> %.0f GFLOPS\n", ms1, flops / (ms1 * 1e6));
    printf("wmma    (Tensor Cores) .. %.2f ms  -> %.0f GFLOPS\n", ms2, flops / (ms2 * 1e6));
    printf("aceleracion: %.1fx\n", ms1 / ms2);
    return 0;
}
