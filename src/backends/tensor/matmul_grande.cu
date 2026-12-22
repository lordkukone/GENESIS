// Tensor FLOPS medido en serio: wmma propio vs cuBLAS (referencia oficial), N=4096
#include <cstdio>
#include <cuda_fp16.h>
#include <mma.h>
#include <cuda_runtime.h>
#include <cublas_v2.h>

using namespace nvcuda;

#define N 4096
#define TAM (N * N)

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
    half* ha = (half*)malloc((size_t)TAM * 2);
    half* hb = (half*)malloc((size_t)TAM * 2);
    float* hc = (float*)malloc((size_t)TAM * 4);
    for (int i = 0; i < TAM; i++) { ha[i] = __float2half((i % 7) * 0.01f); hb[i] = __float2half((i % 5) * 0.02f); }
    half *da, *db; float* dc;
    cudaMalloc(&da, (size_t)TAM * 2); cudaMalloc(&db, (size_t)TAM * 2); cudaMalloc(&dc, (size_t)TAM * 4);
    cudaMemcpy(da, ha, (size_t)TAM * 2, cudaMemcpyHostToDevice);
    cudaMemcpy(db, hb, (size_t)TAM * 2, cudaMemcpyHostToDevice);

    dim3 bloques(N / 16, N / 16);
    cudaEvent_t e0, e1; cudaEventCreate(&e0); cudaEventCreate(&e1);
    matmul_tensor<<<bloques, 32>>>(da, db, dc, N);
    cudaDeviceSynchronize();
    cudaEventRecord(e0);
    for (int r = 0; r < 3; r++) matmul_tensor<<<bloques, 32>>>(da, db, dc, N);
    cudaEventRecord(e1); cudaEventSynchronize(e1);
    float ms_wmma = 0; cudaEventElapsedTime(&ms_wmma, e0, e1); ms_wmma /= 3;

    cublasHandle_t h; cublasCreate(&h);
    float alpha = 1.0f, beta = 0.0f;
    cublasGemmEx(h, CUBLAS_OP_N, CUBLAS_OP_N, N, N, N, &alpha,
                 db, CUDA_R_16F, N, da, CUDA_R_16F, N, &beta,
                 dc, CUDA_R_32F, N, CUBLAS_COMPUTE_32F_FAST_16F, CUBLAS_GEMM_DEFAULT_TENSOR_OP);
    cudaDeviceSynchronize();
    cudaEventRecord(e0);
    for (int r = 0; r < 3; r++)
        cublasGemmEx(h, CUBLAS_OP_N, CUBLAS_OP_N, N, N, N, &alpha,
                     db, CUDA_R_16F, N, da, CUDA_R_16F, N, &beta,
                     dc, CUDA_R_32F, N, CUBLAS_COMPUTE_32F_FAST_16F, CUBLAS_GEMM_DEFAULT_TENSOR_OP);
    cudaEventRecord(e1); cudaEventSynchronize(e1);
    float ms_cublas = 0; cudaEventElapsedTime(&ms_cublas, e0, e1); ms_cublas /= 3;

    double flops = 2.0 * N * N * N;
    int dev = 0; cudaGetDevice(&dev); cudaDeviceProp prop; cudaGetDeviceProperties(&prop, dev);
    printf("GPU: %s (SM %d.%d)\n", prop.name, prop.major, prop.minor);
    printf("matmul %dx%d fp16 (acumulacion fp32)\n", N, N);
    printf("wmma propio ..... %8.2f ms  -> %8.0f GFLOPS\n", ms_wmma, flops / (ms_wmma * 1e6));
    printf("cuBLAS ........... %8.2f ms  -> %8.0f GFLOPS\n", ms_cublas, flops / (ms_cublas * 1e6));
    printf("nuestra eficiencia frente a cuBLAS: %.1f%%\n", 100.0 * ms_cublas / ms_wmma);
    return 0;
}
