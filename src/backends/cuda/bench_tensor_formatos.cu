// GENESIS - banco de Tensor Cores por FORMATO (medido, no prometido)
// FP16 (wmma), BF16 (wmma), TF32 (wmma), INT8 (wmma). FP4/INT4 van aparte (tcgen05/PTX, Blackwell).
#include <cstdio>
#include <cuda_runtime.h>
#include <cuda_fp16.h>
#include <cuda_bf16.h>
#include <mma.h>
#include <thread>
#include <chrono>
using namespace nvcuda;

#define N 512
#define TAM (N * N)
#define ITERS 10

// ---- kernels ----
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

__global__ void mm_bf16(const __nv_bfloat16* a, const __nv_bfloat16* b, float* c, int n) {
    wmma::fragment<wmma::matrix_a, 16, 16, 16, __nv_bfloat16, wmma::row_major> fa;
    wmma::fragment<wmma::matrix_b, 16, 16, 16, __nv_bfloat16, wmma::row_major> fb;
    wmma::fragment<wmma::accumulator, 16, 16, 16, float> fc;
    wmma::fill_fragment(fc, 0.0f);
    for (int k = 0; k < n; k += 16) {
        wmma::load_matrix_sync(fa, a + (blockIdx.y * 16) * n + k, n);
        wmma::load_matrix_sync(fb, b + k * n + blockIdx.x * 16, n);
        wmma::mma_sync(fc, fa, fb, fc);
    }
    wmma::store_matrix_sync(c + (blockIdx.y * 16) * n + blockIdx.x * 16, fc, n, wmma::mem_row_major);
}

__global__ void mm_tf32(const float* a, const float* b, float* c, int n) {
    wmma::fragment<wmma::matrix_a, 16, 16, 8, wmma::precision::tf32, wmma::row_major> fa;
    wmma::fragment<wmma::matrix_b, 16, 16, 8, wmma::precision::tf32, wmma::row_major> fb;
    wmma::fragment<wmma::accumulator, 16, 16, 8, float> fc;
    wmma::fill_fragment(fc, 0.0f);
    for (int k = 0; k < n; k += 8) {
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


__global__ void conv_tf32(float* x, int n) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i < n) x[i] = nvcuda::wmma::__float_to_tf32(x[i]);
}

// ---- un device: mide FP16/BF16/TF32/INT8 con wmma ----
static void bench_dev(int dev) {
    cudaSetDevice(dev);
    cudaDeviceProp prop; cudaGetDeviceProperties(&prop, dev);
    printf("[GPU %d] %s\n", dev, prop.name);
    double flops = 2.0 * N * N * N;
    dim3 grd16(N / 16, N / 16);
    dim3 grd8(N / 16, N / 8);
    cudaEvent_t e0, e1; cudaEventCreate(&e0); cudaEventCreate(&e1);
    float *ha = (float*)malloc(TAM * 4), *hb = (float*)malloc(TAM * 4);
    for (int i = 0; i < TAM; i++) { ha[i] = (i % 7) * 0.1f; hb[i] = (i % 5) * 0.2f; }
    float *dc = nullptr; cudaMalloc(&dc, TAM * 4);
    half *dha = nullptr, *dhb = nullptr; cudaMalloc(&dha, TAM * 2); cudaMalloc(&dhb, TAM * 2);
    __nv_bfloat16 *dba = nullptr, *dbb = nullptr; cudaMalloc(&dba, TAM * 2); cudaMalloc(&dbb, TAM * 2);
    int8_t *dsa = nullptr, *dsb = nullptr; cudaMalloc(&dsa, TAM); cudaMalloc(&dsb, TAM);
    int *dic = nullptr; cudaMalloc(&dic, TAM * 4);
    half* th = (half*)malloc(TAM * 2); __nv_bfloat16* tb = (__nv_bfloat16*)malloc(TAM * 2);
    int8_t* ti = (int8_t*)malloc(TAM);
    float ms;

    for (int i = 0; i < TAM; i++) th[i] = __float2half(ha[i]);
    cudaMemcpy(dha, th, TAM * 2, cudaMemcpyHostToDevice);
    for (int i = 0; i < TAM; i++) th[i] = __float2half(hb[i]);
    cudaMemcpy(dhb, th, TAM * 2, cudaMemcpyHostToDevice);
    mm_fp16<<<grd16, 32>>>(dha, dhb, dc, N); cudaDeviceSynchronize();
    cudaEventRecord(e0); for (int r = 0; r < ITERS; r++) mm_fp16<<<grd16, 32>>>(dha, dhb, dc, N); cudaEventRecord(e1); cudaEventSynchronize(e1);
    cudaEventElapsedTime(&ms, e0, e1); ms /= ITERS;
    printf("[GPU %d] FP16  wmma  .... %7.3f ms  -> %8.0f GFLOPS\n", dev, ms, flops / (ms * 1e6));

    for (int i = 0; i < TAM; i++) tb[i] = __float2bfloat16(ha[i]);
    cudaMemcpy(dba, tb, TAM * 2, cudaMemcpyHostToDevice);
    for (int i = 0; i < TAM; i++) tb[i] = __float2bfloat16(hb[i]);
    cudaMemcpy(dbb, tb, TAM * 2, cudaMemcpyHostToDevice);
    mm_bf16<<<grd16, 32>>>(dba, dbb, dc, N); cudaDeviceSynchronize();
    cudaEventRecord(e0); for (int r = 0; r < ITERS; r++) mm_bf16<<<grd16, 32>>>(dba, dbb, dc, N); cudaEventRecord(e1); cudaEventSynchronize(e1);
    cudaEventElapsedTime(&ms, e0, e1); ms /= ITERS;
    printf("[GPU %d] BF16  wmma  .... %7.3f ms  -> %8.0f GFLOPS\n", dev, ms, flops / (ms * 1e6));

    float *dfa = nullptr, *dfb = nullptr; cudaMalloc(&dfa, TAM * 4); cudaMalloc(&dfb, TAM * 4);
    cudaMemcpy(dfa, ha, TAM * 4, cudaMemcpyHostToDevice);
    cudaMemcpy(dfb, hb, TAM * 4, cudaMemcpyHostToDevice);
    conv_tf32<<<(TAM + 255) / 256, 256>>>(dfa, TAM);
    conv_tf32<<<(TAM + 255) / 256, 256>>>(dfb, TAM);
    cudaDeviceSynchronize();
    mm_tf32<<<grd16, 32>>>(dfa, dfb, dc, N); cudaDeviceSynchronize();
    cudaEventRecord(e0); for (int r = 0; r < ITERS; r++) mm_tf32<<<grd16, 32>>>(dfa, dfb, dc, N); cudaEventRecord(e1); cudaEventSynchronize(e1);
    cudaEventElapsedTime(&ms, e0, e1); ms /= ITERS;
    printf("[GPU %d] TF32  wmma  .... %7.3f ms  -> %8.0f GFLOPS\n", dev, ms, flops / (ms * 1e6));

    for (int i = 0; i < TAM; i++) ti[i] = (int8_t)(i % 7);
    cudaMemcpy(dsa, ti, TAM, cudaMemcpyHostToDevice);
    for (int i = 0; i < TAM; i++) ti[i] = (int8_t)(i % 5);
    cudaMemcpy(dsb, ti, TAM, cudaMemcpyHostToDevice);
    mm_s8<<<grd16, 32>>>(dsa, dsb, dic, N); cudaDeviceSynchronize();
    cudaEventRecord(e0); for (int r = 0; r < ITERS; r++) mm_s8<<<grd16, 32>>>(dsa, dsb, dic, N); cudaEventRecord(e1); cudaEventSynchronize(e1);
    cudaEventElapsedTime(&ms, e0, e1); ms /= ITERS;
    printf("[GPU %d] INT8  wmma  .... %7.3f ms  -> %8.0f GFLOPS\n", dev, ms, flops / (ms * 1e6));

    free(ha); free(hb); free(th); free(tb); free(ti);
}

int main() {
    int nd = 0; cudaGetDeviceCount(&nd);
    printf("GENESIS - Tensor Cores por formato y por GPU (%d GPUs)\n", nd);
    for (int d = 0; d < nd; d++) bench_dev(d);
    if (nd >= 2) {
        auto t0 = std::chrono::steady_clock::now();
        std::thread a(bench_dev, 0), b(bench_dev, 1);
        a.join(); b.join();
        auto ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
        printf("MULTI-GPU: las %d GPUs a la vez, 4 formatos x %d iteraciones en %.1f ms de pared\n", nd, ITERS, ms);
    }
    return 0;
}
