// GENESIS - potencia CUDA cores (FP32) en las GPUs: matmul naive vs tiled (shared memory)
#include <cstdio>
#include <cuda_runtime.h>

#define N 512
#define TAM (N * N)
#define ITERS 10
#define TS 16

__global__ void mm_naive(const float* a, const float* b, float* c, int n) {
    int fila = blockIdx.y * blockDim.y + threadIdx.y;
    int col = blockIdx.x * blockDim.x + threadIdx.x;
    if (fila < n && col < n) {
        float s = 0.0f;
        for (int k = 0; k < n; k++) s += a[fila * n + k] * b[k * n + col];
        c[fila * n + col] = s;
    }
}

__global__ void mm_tiled(const float* a, const float* b, float* c, int n) {
    __shared__ float As[TS][TS];
    __shared__ float Bs[TS][TS];
    int fila = blockIdx.y * TS + threadIdx.y;
    int col = blockIdx.x * TS + threadIdx.x;
    float acc = 0.0f;
    for (int t = 0; t < n / TS; ++t) {
        As[threadIdx.y][threadIdx.x] = a[fila * n + t * TS + threadIdx.x];
        Bs[threadIdx.y][threadIdx.x] = b[(t * TS + threadIdx.y) * n + col];
        __syncthreads();
        for (int k = 0; k < TS; ++k) acc += As[threadIdx.y][k] * Bs[k][threadIdx.x];
        __syncthreads();
    }
    c[fila * n + col] = acc;
}

static void bench_dev(int dev) {
    cudaSetDevice(dev);
    cudaDeviceProp p; cudaGetDeviceProperties(&p, dev);
    double flops = 2.0 * N * N * N;
    dim3 hilos(TS, TS), blq(N / TS, N / TS);
    cudaEvent_t e0, e1; cudaEventCreate(&e0); cudaEventCreate(&e1);
    float *ha = (float*)malloc(TAM * 4), *hb = (float*)malloc(TAM * 4);
    for (int i = 0; i < TAM; i++) { ha[i] = (i % 7) * 0.1f; hb[i] = (i % 5) * 0.2f; }
    float *da = nullptr, *db = nullptr, *dc = nullptr;
    cudaMalloc(&da, TAM * 4); cudaMalloc(&db, TAM * 4); cudaMalloc(&dc, TAM * 4);
    cudaMemcpy(da, ha, TAM * 4, cudaMemcpyHostToDevice);
    cudaMemcpy(db, hb, TAM * 4, cudaMemcpyHostToDevice);
    float ms;
    printf("[GPU %d] %s\n", dev, p.name);

    mm_naive<<<blq, hilos>>>(da, db, dc, N); cudaDeviceSynchronize();
    cudaEventRecord(e0); for (int r = 0; r < ITERS; r++) mm_naive<<<blq, hilos>>>(da, db, dc, N); cudaEventRecord(e1); cudaEventSynchronize(e1);
    cudaEventElapsedTime(&ms, e0, e1); ms /= ITERS;
    printf("[GPU %d] FP32 naive .... %7.3f ms -> %8.0f GFLOPS\n", dev, ms, flops / (ms * 1e6));

    mm_tiled<<<blq, hilos>>>(da, db, dc, N); cudaDeviceSynchronize();
    cudaEventRecord(e0); for (int r = 0; r < ITERS; r++) mm_tiled<<<blq, hilos>>>(da, db, dc, N); cudaEventRecord(e1); cudaEventSynchronize(e1);
    cudaEventElapsedTime(&ms, e0, e1); ms /= ITERS;
    printf("[GPU %d] FP32 tiled .... %7.3f ms -> %8.0f GFLOPS\n", dev, ms, flops / (ms * 1e6));

    free(ha); free(hb);
    cudaFree(da); cudaFree(db); cudaFree(dc);
}

int main() {
    int nd = 0; cudaGetDeviceCount(&nd);
    printf("GENESIS - CUDA cores FP32: %d GPUs\n", nd);
    for (int d = 0; d < nd; d++) bench_dev(d);
    return 0;
}
