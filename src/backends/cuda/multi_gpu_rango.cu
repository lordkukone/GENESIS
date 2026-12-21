// GENESIS - parcial de suma en las GPUs de UN PC (2 GPUs), rango configurable.
// Uso: multi_gpu_rango.exe <inicio> <cantidad>
// Imprime: PARCIAL <valor exacto como double>
#include <cstdio>
#include <cstdlib>
#include <cuda_runtime.h>

__global__ void reduce_bloque(const float* x, double* out, long n) {
    long i = (long)blockIdx.x * blockDim.x + threadIdx.x;
    float v = (i < n) ? x[i] : 0.0f;
    for (int o = 16; o > 0; o >>= 1) v += __shfl_down_sync(0xffffffffu, v, o);
    if ((threadIdx.x & 31) == 0) atomicAdd(out, (double)v);
}

int main(int argc, char** argv) {
    long inicio = (argc > 1) ? atol(argv[1]) : 0;
    long cantidad = (argc > 2) ? atol(argv[2]) : (1L << 26);
    int ngpus = 0;
    cudaGetDeviceCount(&ngpus);
    if (ngpus < 1) { printf("PARCIAL 0\n"); return 1; }
    int usar = (ngpus >= 2) ? 2 : 1;

    size_t bytes = (size_t)cantidad * sizeof(float);
    float* h = (float*)malloc(bytes);
    for (long i = 0; i < cantidad; i++) h[i] = 1.0f;

    double total = 0;
    long trozo = cantidad / usar;
    for (int g = 0; g < usar; g++) {
        cudaSetDevice(g);
        long n = (g == usar - 1) ? (cantidad - g * trozo) : trozo;
        float* d; cudaMalloc(&d, (size_t)n * 4);
        cudaMemcpy(d, h + g * trozo, (size_t)n * 4, cudaMemcpyHostToDevice);
        double* dp; cudaMalloc(&dp, sizeof(double));
        cudaMemset(dp, 0, sizeof(double));
        int hilos = 256; long bloques = (n + hilos - 1) / hilos;
        reduce_bloque<<<(unsigned)bloques, hilos>>>(d, dp, n);
        cudaDeviceSynchronize();
        double p = 0; cudaMemcpy(&p, dp, sizeof(double), cudaMemcpyDeviceToHost);
        cudaFree(d); cudaFree(dp);
        total += p;
    }
    printf("PARCIAL %.0f\n", total);
    return 0;
}
