// wmma con register tiling: bloque 64x64, 4 warps, cada warp acumula 2x2 fragmentos (32x32)
#include <cstdio>
#include <cstdlib>
#include <math.h>
#include <cuda_fp16.h>
#include <mma.h>
#include <cuda_runtime.h>

using namespace nvcuda;

#define N 4096
#define TAM (N * N)
#define BM 64
#define BN 64
#define BK 16

__global__ void matmul_regtile(const half* A, const half* B, float* C, int n) {
    __shared__ half As[BM][BK];
    __shared__ half Bs[BK][BN];

    int tid = threadIdx.x;
    int warp = tid / 32;
    int filaBloque = blockIdx.y * BM;
    int colBloque = blockIdx.x * BN;
    int filaWarp = (warp / 2) * 32;
    int colWarp = (warp % 2) * 32;

    wmma::fragment<wmma::accumulator, 16, 16, 16, float> acc[2][2];
    for (int i = 0; i < 2; i++)
        for (int j = 0; j < 2; j++)
            wmma::fill_fragment(acc[i][j], 0.0f);

    for (int k0 = 0; k0 < n; k0 += BK) {
        for (int idx = tid; idx < BM * BK; idx += blockDim.x) {
            int f = idx / BK, c = idx % BK;
            As[f][c] = A[(filaBloque + f) * n + k0 + c];
        }
        for (int idx = tid; idx < BK * BN; idx += blockDim.x) {
            int f = idx / BN, c = idx % BN;
            Bs[f][c] = B[(k0 + f) * n + colBloque + c];
        }
        __syncthreads();

        wmma::fragment<wmma::matrix_a, 16, 16, 16, half, wmma::row_major> fa[2];
        wmma::fragment<wmma::matrix_b, 16, 16, 16, half, wmma::row_major> fb[2];
        for (int i = 0; i < 2; i++)
            wmma::load_matrix_sync(fa[i], &As[filaWarp + i * 16][0], BK);
        for (int j = 0; j < 2; j++)
            wmma::load_matrix_sync(fb[j], &Bs[0][colWarp + j * 16], BN);
        for (int i = 0; i < 2; i++)
            for (int j = 0; j < 2; j++)
                wmma::mma_sync(acc[i][j], fa[i], fb[j], acc[i][j]);
        __syncthreads();
    }
    for (int i = 0; i < 2; i++)
        for (int j = 0; j < 2; j++)
            wmma::store_matrix_sync(C + (filaBloque + filaWarp + i * 16) * n + colBloque + colWarp + j * 16, acc[i][j], n, wmma::mem_row_major);
}

int main() {
    half* ha = (half*)malloc((size_t)TAM * 2);
    half* hb = (half*)malloc((size_t)TAM * 2);
    for (int i = 0; i < TAM; i++) { ha[i] = __float2half((i % 7) * 0.01f); hb[i] = __float2half((i % 5) * 0.02f); }
    half *da, *db; float* dc;
    cudaMalloc(&da, (size_t)TAM * 2); cudaMalloc(&db, (size_t)TAM * 2); cudaMalloc(&dc, (size_t)TAM * 4);
    cudaMemcpy(da, ha, (size_t)TAM * 2, cudaMemcpyHostToDevice);
    cudaMemcpy(db, hb, (size_t)TAM * 2, cudaMemcpyHostToDevice);
    dim3 bloques(N / BM, N / BM);
    cudaEvent_t e0, e1; cudaEventCreate(&e0); cudaEventCreate(&e1);
    matmul_regtile<<<bloques, 128>>>(da, db, dc, N);
    cudaDeviceSynchronize();
    cudaEventRecord(e0);
    for (int r = 0; r < 3; r++) matmul_regtile<<<bloques, 128>>>(da, db, dc, N);
    cudaEventRecord(e1); cudaEventSynchronize(e1);
    float ms = 0; cudaEventElapsedTime(&ms, e0, e1); ms /= 3;
    float* hc = (float*)malloc((size_t)TAM * sizeof(float));
    if (!hc || cudaMemcpy(hc, dc, (size_t)TAM * sizeof(float), cudaMemcpyDeviceToHost) != cudaSuccess) {
        printf("error al copiar C a CPU\n");
        free(hc);
        return 1;
    }
    float error_max = 0.0f;
    for (int sr = 0; sr < 8; sr++) {
        for (int sc = 0; sc < 8; sc++) {
            int fila = sr * (N / 8) + 17;
            int col = sc * (N / 8) + 29;
            double suma = 0.0;
            for (int k = 0; k < N; k++) {
                suma += (double)__half2float(ha[fila * N + k]) *
                        (double)__half2float(hb[k * N + col]);
            }
            float esperado = (float)suma;
            float rel = fabsf(hc[fila * N + col] - esperado) /
                        (fabsf(esperado) + 1e-3f);
            if (rel > error_max)
                error_max = rel;
        }
    }
    double flops = 2.0 * N * N * N;
    int dev = 0; cudaGetDevice(&dev); cudaDeviceProp prop; cudaGetDeviceProperties(&prop, dev);
    bool ok = error_max <= 1e-2f;
    printf("GPU: %s (SM %d.%d)  regtile %.2f ms -> %.0f GFLOPS  error_rel=%.6f  %s\n",
           prop.name, prop.major, prop.minor, ms, flops / (ms * 1e6), error_max,
           ok ? "comprobacion OK" : "comprobacion FALLO");
    free(hc);
    return ok ? 0 : 1;
}
