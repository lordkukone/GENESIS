// wmma con register tiling y doble buffer en shared memory:
// bloque 64x64, 4 warps, cada warp acumula 2x2 fragmentos (32x32).
// Mientras se calcula el tile actual, se prefetchea el siguiente tile en
// el otro buffer de shared memory.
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

// Copia un tile (A: BM x BK, B: BK x BN) al buffer de shared indicado.
// Con SM >= 8.0 usa cp.async para solapar la carga global con los wmma.
__device__ __forceinline__ void carga_tile_async(
        half* As, half* Bs, const half* A, const half* B,
        int n, int filaBloque, int colBloque, int k0, int tid) {
    int fa = tid >> 1, ca = (tid & 1) << 3;
    int fb = tid >> 3, cb = (tid & 7) << 3;
#if defined(__CUDA_ARCH__) && __CUDA_ARCH__ >= 800
    unsigned int dir_a = static_cast<unsigned int>(
        __cvta_generic_to_shared(&As[fa * BK + ca]));
    unsigned int dir_b = static_cast<unsigned int>(
        __cvta_generic_to_shared(&Bs[fb * BN + cb]));
    const void* org_a = &A[(filaBloque + fa) * n + k0 + ca];
    const void* org_b = &B[(k0 + fb) * n + colBloque + cb];
    asm volatile("cp.async.cg.shared.global [%0], [%1], 16;\n"
                 :: "r"(dir_a), "l"(org_a) : "memory");
    asm volatile("cp.async.cg.shared.global [%0], [%1], 16;\n"
                 :: "r"(dir_b), "l"(org_b) : "memory");
    asm volatile("cp.async.commit_group;\n" ::: "memory");
#else
    *reinterpret_cast<int4*>(&As[fa * BK + ca]) =
        *reinterpret_cast<const int4*>(&A[(filaBloque + fa) * n + k0 + ca]);
    *reinterpret_cast<int4*>(&Bs[fb * BN + cb]) =
        *reinterpret_cast<const int4*>(&B[(k0 + fb) * n + colBloque + cb]);
#endif
}

__device__ __forceinline__ void espera_carga_async() {
#if defined(__CUDA_ARCH__) && __CUDA_ARCH__ >= 800
    asm volatile("cp.async.wait_group 0;\n" ::: "memory");
#endif
}

__global__ void matmul_doblebuffer(const half* A, const half* B, float* C, int n) {
    __shared__ __align__(16) half As[2][BM][BK];
    __shared__ __align__(16) half Bs[2][BK][BN];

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

    carga_tile_async(&As[0][0][0], &Bs[0][0][0], A, B,
                     n, filaBloque, colBloque, 0, tid);
    espera_carga_async();
    __syncthreads();

    int etapa = 0;
    for (int k0 = 0; k0 < n; k0 += BK) {
        int siguiente = etapa ^ 1;
        bool hay_siguiente = (k0 + BK < n);
        if (hay_siguiente) {
            carga_tile_async(&As[siguiente][0][0], &Bs[siguiente][0][0], A, B,
                             n, filaBloque, colBloque, k0 + BK, tid);
        }

        wmma::fragment<wmma::matrix_a, 16, 16, 16, half, wmma::row_major> fa[2];
        wmma::fragment<wmma::matrix_b, 16, 16, 16, half, wmma::row_major> fb[2];
        for (int i = 0; i < 2; i++)
            wmma::load_matrix_sync(fa[i], &As[etapa][filaWarp + i * 16][0], BK);
        for (int j = 0; j < 2; j++)
            wmma::load_matrix_sync(fb[j], &Bs[etapa][0][colWarp + j * 16], BN);
        for (int i = 0; i < 2; i++)
            for (int j = 0; j < 2; j++)
                wmma::mma_sync(acc[i][j], fa[i], fb[j], acc[i][j]);

        // Antes de reutilizar como entrada el buffer actual en la siguiente
        // iteracion, todos deben terminar de leerlo y el otro tile debe estar.
        if (hay_siguiente) {
            espera_carga_async();
            __syncthreads();
        }
        etapa = siguiente;
    }

    for (int i = 0; i < 2; i++)
        for (int j = 0; j < 2; j++)
            wmma::store_matrix_sync(
                C + (filaBloque + filaWarp + i * 16) * n + colBloque + colWarp + j * 16,
                acc[i][j], n, wmma::mem_row_major);
}

int main() {
    const size_t bytes_a = (size_t)TAM * sizeof(half);
    const size_t bytes_c = (size_t)TAM * sizeof(float);
    half* ha = (half*)malloc(bytes_a);
    half* hb = (half*)malloc(bytes_a);
    float* hc = (float*)malloc(bytes_c);
    if (!ha || !hb || !hc) {
        printf("sin memoria host\n");
        free(ha);
        free(hb);
        free(hc);
        return 1;
    }
    for (int i = 0; i < TAM; i++) {
        ha[i] = __float2half((i % 7) * 0.01f);
        hb[i] = __float2half((i % 5) * 0.02f);
    }

    half *da = nullptr, *db = nullptr;
    float* dc = nullptr;
    cudaError_t err = cudaMalloc(&da, bytes_a);
    if (err == cudaSuccess)
        err = cudaMalloc(&db, bytes_a);
    if (err == cudaSuccess)
        err = cudaMalloc(&dc, bytes_c);
    if (err == cudaSuccess)
        err = cudaMemcpy(da, ha, bytes_a, cudaMemcpyHostToDevice);
    if (err == cudaSuccess)
        err = cudaMemcpy(db, hb, bytes_a, cudaMemcpyHostToDevice);
    if (err != cudaSuccess) {
        printf("error de memoria o copia a GPU: %s\n", cudaGetErrorString(err));
        cudaFree(da);
        cudaFree(db);
        cudaFree(dc);
        free(ha);
        free(hb);
        free(hc);
        return 1;
    }

    dim3 bloques(N / BM, N / BN);
    const int hilos = 128;
    const int repeticiones = 3;
    cudaEvent_t e0, e1;
    cudaEventCreate(&e0);
    cudaEventCreate(&e1);

    matmul_doblebuffer<<<bloques, hilos>>>(da, db, dc, N);
    err = cudaGetLastError();
    if (err == cudaSuccess)
        err = cudaDeviceSynchronize();
    if (err != cudaSuccess) {
        printf("error al ejecutar matmul_doblebuffer: %s\n",
               cudaGetErrorString(err));
        return 1;
    }
    cudaEventRecord(e0);
    for (int r = 0; r < repeticiones; r++)
        matmul_doblebuffer<<<bloques, hilos>>>(da, db, dc, N);
    cudaEventRecord(e1);
    err = cudaGetLastError();
    if (err == cudaSuccess)
        err = cudaEventSynchronize(e1);
    if (err != cudaSuccess) {
        printf("error en la medicion: %s\n", cudaGetErrorString(err));
        return 1;
    }
    float ms = 0;
    cudaEventElapsedTime(&ms, e0, e1);
    ms /= repeticiones;

    if (cudaMemcpy(hc, dc, bytes_c, cudaMemcpyDeviceToHost) != cudaSuccess) {
        printf("error al copiar C a CPU\n");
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
    int dev = 0;
    cudaGetDevice(&dev);
    cudaDeviceProp prop;
    cudaGetDeviceProperties(&prop, dev);
    bool ok = error_max <= 1e-2f;
    printf("GPU: %s (SM %d.%d)  doblebuffer %.2f ms -> %.0f GFLOPS  error_rel=%.6f  %s\n",
           prop.name, prop.major, prop.minor, ms, flops / (ms * 1e6), error_max,
           ok ? "comprobacion OK" : "comprobacion FALLO");
    cudaEventDestroy(e0);
    cudaEventDestroy(e1);
    cudaFree(da);
    cudaFree(db);
    cudaFree(dc);
    free(ha);
    free(hb);
    free(hc);
    return ok ? 0 : 1;
}
