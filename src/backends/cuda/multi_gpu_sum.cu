// GENESIS - suma total usando VARIAS GPUs del i9 (2 GPUs: 5070 + 5060 Ti)
// Cada GPU reduce su mitad y el host suma los parciales.
#include <cstdio>
#include <cuda_runtime.h>

#define N (1 << 26)
#define GPUS 2

__global__ void reduce_bloque(const float* x, float* out, int n) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    float v = (i < n) ? x[i] : 0.0f;
    for (int o = 16; o > 0; o >>= 1) v += __shfl_down_sync(0xffffffffu, v, o);
    if ((threadIdx.x & 31) == 0) atomicAdd(out, v);
}

int main() {
    size_t bytes = (size_t)N * sizeof(float);
    float* h = (float*)malloc(bytes);
    for (int i = 0; i < N; i++) h[i] = 1.0f;

    int trozo = N / GPUS;
    float* parcial[GPUS];
    cudaEvent_t e0, e1; cudaEventCreate(&e0); cudaEventCreate(&e1);

    // preparar cada GPU
    for (int g = 0; g < GPUS; g++) {
        cudaSetDevice(g);
        float* d;
        cudaMalloc(&d, (size_t)trozo * 4);
        cudaMemcpy(d, h + g * trozo, (size_t)trozo * 4, cudaMemcpyHostToDevice);
        cudaMalloc(&parcial[g], 4);
        cudaMemset(parcial[g], 0, 4);
    }

    // medir las 2 a la vez (lanzadas desde su propio contexto)
    float total = 0;
    cudaEventRecord(e0);
    for (int g = 0; g < GPUS; g++) {
        cudaSetDevice(g);
        static float* bufs[GPUS];
        if (!bufs[g]) cudaMalloc(&bufs[g], (size_t)trozo * 4);
        cudaMemcpy(bufs[g], h + g * trozo, (size_t)trozo * 4, cudaMemcpyHostToDevice);
        int hilos = 256, bloques = (trozo + hilos - 1) / hilos;
        reduce_bloque<<<bloques, hilos>>>(bufs[g], parcial[g], trozo);
    }
    for (int g = 0; g < GPUS; g++) {
        cudaSetDevice(g);
        cudaDeviceSynchronize();
        float p = 0;
        cudaMemcpy(&p, parcial[g], 4, cudaMemcpyDeviceToHost);
        total += p;
        cudaDeviceProp prop; cudaGetDeviceProperties(&prop, g);
        printf("GPU %d (%s): parcial %.0f\n", g, prop.name, p);
    }
    cudaEventRecord(e1);
    for (int g = 0; g < GPUS; g++) { cudaSetDevice(g); cudaEventSynchronize(e1); }
    float ms = 0; cudaEventElapsedTime(&ms, e0, e1);

    printf("TOTAL multi-GPU .. %.0f  (esperado %d)\n", total, N);
    printf("tiempo ........... %.2f ms\n", ms);
    return (int)(total != (float)N);
}
