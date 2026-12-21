// GENESIS/RTCores-lab: reduccion (suma total) con CUDA Cores
#include <cstdio>
#include <cuda_runtime.h>

#define N (1 << 26)  // 67.108.864 floats

__global__ void suma_total(const float* x, float* out, int n) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i < n) atomicAdd(out, x[i]);
}

__global__ void suma_total_shfl(const float* x, float* out, int n) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    float v = (i < n) ? x[i] : 0.0f;
    for (int o = 16; o > 0; o >>= 1) v += __shfl_down_sync(0xffffffffu, v, o);
    if ((threadIdx.x & 31) == 0) atomicAdd(out, v);
}

int main() {
    size_t bytes = (size_t)N * sizeof(float);
    float* h = (float*)malloc(bytes);
    for (int i = 0; i < N; i++) h[i] = 1.0f;
    float *d, *do1, *do2;
    cudaMalloc(&d, bytes); cudaMalloc(&do1, 4); cudaMalloc(&do2, 4);
    cudaMemcpy(d, h, bytes, cudaMemcpyHostToDevice);
    int hilos = 256, bloques = (N + hilos - 1) / hilos;

    cudaEvent_t e0, e1; cudaEventCreate(&e0); cudaEventCreate(&e1);
    cudaEventRecord(e0);
    for (int r = 0; r < 10; r++) { cudaMemset(do1, 0, 4); suma_total<<<bloques, hilos>>>(d, do1, N); }
    cudaEventRecord(e1); cudaEventSynchronize(e1);
    float ms1 = 0; cudaEventElapsedTime(&ms1, e0, e1); ms1 /= 10;
    float r1 = 0; cudaMemcpy(&r1, do1, 4, cudaMemcpyDeviceToHost);

    cudaEventRecord(e0);
    for (int r = 0; r < 10; r++) { cudaMemset(do2, 0, 4); suma_total_shfl<<<bloques, hilos>>>(d, do2, N); }
    cudaEventRecord(e1); cudaEventSynchronize(e1);
    float ms2 = 0; cudaEventElapsedTime(&ms2, e0, e1); ms2 /= 10;
    float r2 = 0; cudaMemcpy(&r2, do2, 4, cudaMemcpyDeviceToHost);

    double esperado = (double)N;
    printf("reduccion de %d floats\n", N);
    printf("atomicAdd simple ... %.2f ms  suma=%.0f  (err %.0f%%)\n", ms1, r1, 100.0 * (r1 - esperado) / esperado);
    printf("warp shuffle ...... %.2f ms  suma=%.0f  (err %.0f%%)\n", ms2, r2, 100.0 * (r2 - esperado) / esperado);
    printf("aceleracion shuffle/atomic: %.2fx\n", ms1 / ms2);
    return 0;
}
