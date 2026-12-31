// GENESIS - Tensor Cores en Turing (RTX 2080 Ti, SM75): FP16 e INT8 (BF16/TF32 son sm_80+)
#include <cstdio>
#include <cuda_runtime.h>
#include <cuda_fp16.h>
#include <mma.h>
using namespace nvcuda;

#define N 512
#define TAM (N * N)
#define ITERS 10

__global__ void mm_fp16(const half* a, const half* b, float* c, int n) {
    wmma::fragment<wmma::matrix_a, 16, 16, 16, half, wmma::row_major> fa;
    wmma::fragment<wmma::matrix_b, 16, 16, 16, half, wmma::row_major> fb;
    wmma::fragment<wmma::accumulator, 16, 16, 16, float> fc;
    wmma::fill_fragment(fc, 0.0f);
    for (int k = 0; k < n; k += 16) {
        wmma::load_matrix_sync(fa, a + (blockIdx.y * 16) * n + k, n);
        wmma::load_matrix_sync(fb, b + k * n + blockIdx.x * 16, n);
        wmma::mma_sync(fc, fa, fb, fc);
    }
    wmma::store_matrix_sync(c + (blockIdx.y * 16) * n + blockIdx.x * 16, fc, n, wmma::mem_row_major);
}

__global__ void mm_s8(const int8_t* a, const int8_t* b, int* c, int n) {
    wmma::fragment<wmma::matrix_a, 16, 16, 16, int8_t, wmma::row_major> fa;
    wmma::fragment<wmma::matrix_b, 16, 16, 16, int8_t, wmma::row_major> fb;
    wmma::fragment<wmma::accumulator, 16, 16, 16, int> fc;
    wmma::fill_fragment(fc, 0);
    for (int k = 0; k < n; k += 16) {
        wmma::load_matrix_sync(fa, a + (blockIdx.y * 16) * n + k, n);
        wmma::load_matrix_sync(fb, b + k * n + blockIdx.x * 16, n);
        wmma::mma_sync(fc, fa, fb, fc);
    }
    wmma::store_matrix_sync(c + (blockIdx.y * 16) * n + blockIdx.x * 16, fc, n, wmma::mem_row_major);
}

static void bench_dev(int dev) {
    cudaSetDevice(dev);
    cudaDeviceProp prop; cudaGetDeviceProperties(&prop, dev);
    printf("[GPU %d] %s\n", dev, prop.name);
    double flops = 2.0 * N * N * N;
    dim3 grd16(N / 16, N / 16);
    cudaEvent_t e0, e1; cudaEventCreate(&e0); cudaEventCreate(&e1);
    float *ha = (float*)malloc(TAM * 4), *hb = (float*)malloc(TAM * 4);
    for (int i = 0; i < TAM; i++) { ha[i] = (i % 7) * 0.1f; hb[i] = (i % 5) * 0.2f; }
    float *dc = nullptr; cudaMalloc(&dc, TAM * 4);
    half *dha = nullptr, *dhb = nullptr; cudaMalloc(&dha, TAM * 2); cudaMalloc(&dhb, TAM * 2);
    half* th = (half*)malloc(TAM * 2);
    float ms;

    for (int i = 0; i < TAM; i++) th[i] = __float2half(ha[i]);
    cudaMemcpy(dha, th, TAM * 2, cudaMemcpyHostToDevice);
    for (int i = 0; i < TAM; i++) th[i] = __float2half(hb[i]);
    cudaMemcpy(dhb, th, TAM * 2, cudaMemcpyHostToDevice);
    mm_fp16<<<grd16, 32>>>(dha, dhb, dc, N); cudaDeviceSynchronize();
    cudaEventRecord(e0); for (int r = 0; r < ITERS; r++) mm_fp16<<<grd16, 32>>>(dha, dhb, dc, N); cudaEventRecord(e1); cudaEventSynchronize(e1);
    cudaEventElapsedTime(&ms, e0, e1); ms /= ITERS;
    printf("[GPU %d] FP16  wmma  .... %7.3f ms  -> %8.0f GFLOPS\n", dev, ms, flops / (ms * 1e6));

    int8_t* dsa = nullptr; int8_t* dsb = nullptr; int* dic = nullptr;
    cudaMalloc(&dsa, TAM); cudaMalloc(&dsb, TAM); cudaMalloc(&dic, TAM * 4);
    int8_t* ti = (int8_t*)malloc(TAM);
    for (int i = 0; i < TAM; i++) ti[i] = (int8_t)(i % 7);
    cudaMemcpy(dsa, ti, TAM, cudaMemcpyHostToDevice);
    for (int i = 0; i < TAM; i++) ti[i] = (int8_t)(i % 5);
    cudaMemcpy(dsb, ti, TAM, cudaMemcpyHostToDevice);
    mm_s8<<<grd16, 32>>>(dsa, dsb, dic, N); cudaDeviceSynchronize();
    cudaEventRecord(e0); for (int r = 0; r < ITERS; r++) mm_s8<<<grd16, 32>>>(dsa, dsb, dic, N); cudaEventRecord(e1); cudaEventSynchronize(e1);
    cudaEventElapsedTime(&ms, e0, e1); ms /= ITERS;
    printf("[GPU %d] INT8  wmma  .... %7.3f ms  -> %8.0f GFLOPS\n", dev, ms, flops / (ms * 1e6));

    free(ha); free(hb); free(th); free(ti);
}

int main() {
    int nd = 0; cudaGetDeviceCount(&nd);
    printf("GENESIS - Tensor Cores Turing (SM75): %d GPUs\n", nd);
    for (int d = 0; d < nd; d++) bench_dev(d);
    return 0;
}
