// wmma con tiling en shared memory: bloque 32x32 con 4 warps (cada warp un 16x16)
#include <cstdio>
#include <cuda_fp16.h>
#include <mma.h>
#include <cuda_runtime.h>

using namespace nvcuda;

#define N 4096
#define TAM (N * N)
#define TM 32
#define TK 16

__global__ void matmul_tiled(const half* A, const half* B, float* C, int n) {
    __shared__ half As[TM][TK];
    __shared__ half Bs[TK][TM];

    int tid = threadIdx.x;              // 0..127 (4 warps x 32)
    int filaBloque = blockIdx.y * TM;
    int colBloque = blockIdx.x * TM;

    wmma::fragment<wmma::accumulator, 16, 16, 16, float> fc;
    wmma::fill_fragment(fc, 0.0f);

    int filaWarp = (tid / 32) / 2;      // 0 o 1
    int colWarp = (tid / 32) % 2;       // 0 o 1

    for (int k0 = 0; k0 < n; k0 += TK) {
        for (int idx = tid; idx < TM * TK; idx += blockDim.x) {
            int f = idx / TK, c = idx % TK;
            As[f][c] = A[(filaBloque + f) * n + k0 + c];
        }
        for (int idx = tid; idx < TK * TM; idx += blockDim.x) {
            int f = idx / TM, c = idx % TM;
            Bs[f][c] = B[(k0 + f) * n + colBloque + c];
        }
        __syncthreads();

        wmma::fragment<wmma::matrix_a, 16, 16, 16, half, wmma::row_major> fa;
        wmma::fragment<wmma::matrix_b, 16, 16, 16, half, wmma::row_major> fb;
        wmma::load_matrix_sync(fa, &As[filaWarp * 16][0], TK);
        wmma::load_matrix_sync(fb, &Bs[0][colWarp * 16], TM);
        wmma::mma_sync(fc, fa, fb, fc);
        __syncthreads();
    }
    wmma::store_matrix_sync(C + (filaBloque + filaWarp * 16) * n + colBloque + colWarp * 16, fc, n, wmma::mem_row_major);
}

int main() {
    half* ha = (half*)malloc((size_t)TAM * 2);
    half* hb = (half*)malloc((size_t)TAM * 2);
    for (int i = 0; i < TAM; i++) { ha[i] = __float2half((i % 7) * 0.01f); hb[i] = __float2half((i % 5) * 0.02f); }
    half *da, *db; float* dc;
    cudaMalloc(&da, (size_t)TAM * 2); cudaMalloc(&db, (size_t)TAM * 2); cudaMalloc(&dc, (size_t)TAM * 4);
    cudaMemcpy(da, ha, (size_t)TAM * 2, cudaMemcpyHostToDevice);
    cudaMemcpy(db, hb, (size_t)TAM * 2, cudaMemcpyHostToDevice);
    dim3 bloques(N / TM, N / TM);
    cudaEvent_t e0, e1; cudaEventCreate(&e0); cudaEventCreate(&e1);
    matmul_tiled<<<bloques, 128>>>(da, db, dc, N);
    cudaDeviceSynchronize();
    cudaEventRecord(e0);
    for (int r = 0; r < 3; r++) matmul_tiled<<<bloques, 128>>>(da, db, dc, N);
    cudaEventRecord(e1); cudaEventSynchronize(e1);
    float ms = 0; cudaEventElapsedTime(&ms, e0, e1); ms /= 3;
    double flops = 2.0 * N * N * N;
    int dev = 0; cudaGetDevice(&dev); cudaDeviceProp prop; cudaGetDeviceProperties(&prop, dev);
    printf("GPU: %s (SM %d.%d)  tiled %.2f ms -> %.0f GFLOPS\n", prop.name, prop.major, prop.minor, ms, flops / (ms * 1e6));
    return 0;
}
