// Prueba CUDA de GENESIS: suma de vectores en CPU y GPU, con tiempos
#include <cstdio>
#include <cuda_runtime.h>

#define N (1 << 24)  // 16.777.216 elementos

__global__ void suma_vec(const float* a, const float* b, float* c, int n) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i < n) c[i] = a[i] + b[i];
}

int main() {
    size_t bytes = N * sizeof(float);
    float *ha = (float*)malloc(bytes), *hb = (float*)malloc(bytes), *hc = (float*)malloc(bytes);
    for (int i = 0; i < N; i++) { ha[i] = i * 0.5f; hb[i] = i * 0.25f; }

    // CPU
    cudaEvent_t e0, e1;
    cudaEventCreate(&e0); cudaEventCreate(&e1);
    cudaEventRecord(e0);
    for (int i = 0; i < N; i++) hc[i] = ha[i] + hb[i];
    cudaEventRecord(e1); cudaEventSynchronize(e1);
    float ms_cpu = 0; cudaEventElapsedTime(&ms_cpu, e0, e1);

    // GPU
    float *da, *db, *dc;
    cudaMalloc(&da, bytes); cudaMalloc(&db, bytes); cudaMalloc(&dc, bytes);
    cudaMemcpy(da, ha, bytes, cudaMemcpyHostToDevice);
    cudaMemcpy(db, hb, bytes, cudaMemcpyHostToDevice);
    int hilos = 256, bloques = (N + hilos - 1) / hilos;
    suma_vec<<<bloques, hilos>>>(da, db, dc, N);
    cudaDeviceSynchronize();
    cudaEventRecord(e0);
    for (int r = 0; r < 10; r++) suma_vec<<<bloques, hilos>>>(da, db, dc, N);
    cudaEventRecord(e1); cudaEventSynchronize(e1);
    float ms_gpu = 0; cudaEventElapsedTime(&ms_gpu, e0, e1);
    ms_gpu /= 10;
    cudaMemcpy(hc, dc, bytes, cudaMemcpyDeviceToHost);

    int malos = 0;
    for (int i = 0; i < N; i++) if (hc[i] != ha[i] + hb[i]) malos++;

    int dev = 0; cudaGetDevice(&dev);
    cudaDeviceProp prop; cudaGetDeviceProperties(&prop, dev);
    printf("GPU: %s (SM %d.%d)\n", prop.name, prop.major, prop.minor);
    printf("N = %d\n", N);
    printf("CPU .... %.3f ms\n", ms_cpu);
    printf("GPU .... %.3f ms  (media de 10)\n", ms_gpu);
    printf("resultados incorrectos: %d\n", malos);
    return malos;
}
