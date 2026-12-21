// GENESIS - auto-tuning: prueba tamanos de bloque y elige el mas rapido
#include <cstdio>
#include <cuda_runtime.h>

#define N (1 << 26)

__global__ void reduce(const float* x, double* out, long n) {
    long i = (long)blockIdx.x * blockDim.x + threadIdx.x;
    float v = (i < n) ? x[i] : 0.0f;
    for (int o = 16; o > 0; o >>= 1) v += __shfl_down_sync(0xffffffffu, v, o);
    if ((threadIdx.x & 31) == 0) atomicAdd(out, (double)v);
}

int main() {
    float* h = (float*)malloc((size_t)N * 4);
    for (int i = 0; i < N; i++) h[i] = 1.0f;
    float* d; cudaMalloc(&d, (size_t)N * 4);
    cudaMemcpy(d, h, (size_t)N * 4, cudaMemcpyHostToDevice);
    double* dp; cudaMalloc(&dp, sizeof(double));

    cudaEvent_t e0, e1; cudaEventCreate(&e0); cudaEventCreate(&e1);
    int tamanos[] = {64, 128, 256, 512, 1024};
    double mejor = 1e9; int mejorT = 0;
    printf("auto-tuning (N=%d):\n", N);
    for (int k = 0; k < 5; k++) {
        int hilos = tamanos[k];
        int bloques = (N + hilos - 1) / hilos;
        cudaMemset(dp, 0, sizeof(double));
        reduce<<<bloques, hilos>>>(d, dp, N);
        cudaDeviceSynchronize();
        cudaEventRecord(e0);
        for (int r = 0; r < 10; r++) { cudaMemset(dp, 0, sizeof(double)); reduce<<<bloques, hilos>>>(d, dp, N); }
        cudaEventRecord(e1); cudaEventSynchronize(e1);
        float ms = 0; cudaEventElapsedTime(&ms, e0, e1); ms /= 10;
        double parcial = 0; cudaMemcpy(&parcial, dp, sizeof(double), cudaMemcpyDeviceToHost);
        printf("   %4d hilos -> %7.3f ms  (suma %.0f)\n", hilos, ms, parcial);
        if (ms < mejor) { mejor = ms; mejorT = hilos; }
    }
    printf("MEJOR EN ESTA GPU: %d hilos (%.3f ms)\n", mejorT, mejor);
    return 0;
}
