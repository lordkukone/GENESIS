# -*- coding: utf-8 -*-
"""GENESIS - backend multi-GPU (v0): reparte N entre todas las GPUs visibles
(un hilo por GPU con cudaSetDevice) usando el desc del IR GPU comun (gpu_desc).
Soporta:
  - kind 'map'    con op + - * /  (c[i] = a[i] op b[i])
  - kind 'reduce' con op 'sum'   (total = suma de a[0..N) entre todas las GPUs;
    cada GPU reduce en shared-mem + atomicAdd y el host verifica contra la referencia)"""
import os
import subprocess
import sys
import tempfile

CU = r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.4"
VCV = r"C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"

CUERPO = r"""#include <cuda_runtime.h>
#include <cstdio>
#include <thread>
#include <vector>
#include <chrono>

__global__ void llena(float* x, int n, float v) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i < n) x[i] = v;
}
__global__ void suma(float* c, const float* a, const float* b, int n) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i < n) c[i] = @OPBODY@;
}

int main() {
    int ndev = 0;
    cudaGetDeviceCount(&ndev);
    if (ndev < 1) { printf("MULTIGPU: sin GPU\n"); return 2; }
    const int total = @N@;
    const int per = total / ndev;
    std::vector<int> okv(ndev, 0);
    std::vector<long> msv(ndev, 0);
    std::vector<std::thread> th;
    for (int d = 0; d < ndev; d++) {
        th.emplace_back([=, &okv, &msv]() {
            cudaSetDevice(d);
            size_t bytes = (size_t)per * sizeof(float);
            float *a = nullptr, *b = nullptr, *c = nullptr;
            cudaMalloc(&a, bytes); cudaMalloc(&b, bytes); cudaMalloc(&c, bytes);
            int bl = 256, gr = (per + bl - 1) / bl;
            llena<<<gr, bl>>>(a, per, 1.0f);
            llena<<<gr, bl>>>(b, per, 2.0f);
            cudaDeviceSynchronize();
            cudaEvent_t e0, e1; cudaEventCreate(&e0); cudaEventCreate(&e1);
            cudaEventRecord(e0);
            suma<<<gr, bl>>>(c, a, b, per);
            cudaEventRecord(e1); cudaEventSynchronize(e1);
            float ms = 0; cudaEventElapsedTime(&ms, e0, e1);
            float h0 = 0, h1 = 0;
            cudaMemcpy(&h0, c, sizeof(float), cudaMemcpyDeviceToHost);
            cudaMemcpy(&h1, c + (per - 1), sizeof(float), cudaMemcpyDeviceToHost);
            okv[d] = (h0 == @ESP@ && h1 == @ESP@) ? 1 : 0;
            msv[d] = (long)(ms * 1000.0f);
            cudaFree(a); cudaFree(b); cudaFree(c);
        });
    }
    for (auto& t : th) t.join();
    int ok = 1;
    for (int d = 0; d < ndev; d++) { ok &= okv[d]; printf("  GPU %d: %ld us, ok=%d\n", d, msv[d], okv[d]); }
    printf("MULTIGPU add N=%d en %d GPUs: correcto=%d\n", total, ndev, ok);
    return ok ? 0 : 1;
}
"""


_MG_OPS = {
    '+': ('a[i] + b[i]', '3.0f'),      # 1 + 2
    '-': ('a[i] - b[i]', '-1.0f'),     # 1 - 2
    '*': ('a[i] * b[i]', '2.0f'),      # 1 * 2
    '/': ('a[i] / b[i]', '0.5f'),      # 1 / 2
}

CUERPO_REDUCE = r"""#include <cuda_runtime.h>
#include <cstdio>
#include <thread>
#include <vector>
#include <cmath>
#include <chrono>

__global__ void llena(float* x, int n, float v) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i < n) x[i] = v;
}

// reduccion de suma: grid-stride + shared-mem por bloque + atomicAdd al parcial de la GPU
__global__ void reduce_suma(float* out, const float* a, int n) {
    __shared__ float s[256];
    int tid = threadIdx.x;
    float acc = 0.0f;
    for (int i = blockIdx.x * blockDim.x + tid; i < n; i += blockDim.x * gridDim.x) acc += a[i];
    s[tid] = acc;
    __syncthreads();
    for (int off = blockDim.x / 2; off > 0; off >>= 1) {
        if (tid < off) s[tid] += s[tid + off];
        __syncthreads();
    }
    if (tid == 0) atomicAdd(out, s[0]);
}

int main() {
    int ndev = 0;
    cudaGetDeviceCount(&ndev);
    if (ndev < 1) { printf("MULTIGPU: sin GPU\n"); return 2; }
    const int total = @N@;
    const int per = total / ndev;
    std::vector<int> okv(ndev, 0);
    std::vector<double> pv(ndev, 0.0);
    std::vector<long> msv(ndev, 0);
    std::vector<std::thread> th;
    for (int d = 0; d < ndev; d++) {
        th.emplace_back([=, &okv, &pv, &msv]() {
            cudaSetDevice(d);
            size_t bytes = (size_t)per * sizeof(float);
            float *a = nullptr, *acc = nullptr;
            cudaMalloc(&a, bytes);
            cudaMalloc(&acc, sizeof(float));
            int bl = 256;
            llena<<<(per + bl - 1) / bl, bl>>>(a, per, 1.0f);
            cudaMemset(acc, 0, sizeof(float));
            cudaDeviceSynchronize();
            cudaEvent_t e0, e1;
            cudaEventCreate(&e0); cudaEventCreate(&e1);
            cudaEventRecord(e0);
            reduce_suma<<<1024, bl>>>(acc, a, per);
            cudaEventRecord(e1);
            cudaEventSynchronize(e1);
            float ms = 0; cudaEventElapsedTime(&ms, e0, e1);
            float h = 0; cudaMemcpy(&h, acc, sizeof(float), cudaMemcpyDeviceToHost);
            pv[d] = (double)h;
            okv[d] = (fabs((double)h - (double)per) <= 0.5) ? 1 : 0;
            msv[d] = (long)(ms * 1000.0f);
            cudaFree(a); cudaFree(acc);
        });
    }
    for (auto& t : th) t.join();
    double suma = 0.0;
    int ok = 1;
    for (int d = 0; d < ndev; d++) {
        suma += pv[d];
        ok &= okv[d];
        printf("  GPU %d: parcial=%.0f (%ld us) ok=%d\n", d, pv[d], msv[d], okv[d]);
    }
    // referencia CPU: cada elemento vale 1.0f -> la suma exacta es 'total' (<= 2^24, exacto en float)
    int okf = (fabs(suma - (double)total) <= 0.5 && per * ndev == total) ? 1 : 0;
    ok &= okf;
    printf("MULTIGPU reduce suma N=%d en %d GPUs: total=%.0f esperado=%d correcto=%d\n",
           total, ndev, suma, total, ok);
    return ok ? 0 : 1;
}
"""


CUERPO_MATMUL = r"""#include <cuda_runtime.h>
#include <cstdio>
#include <thread>
#include <vector>
#include <cmath>
#include <chrono>

__global__ void llena(float* x, int n, float v) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i < n) x[i] = v;
}

// C = A * B (cuadradas n x n). Cada GPU calcula las filas [r0, r1): reparto por filas.
// Tiled 16x16 en shared-mem (sin wmma aqui: es la version multi-GPU de referencia).
__global__ void mul(const float* A, const float* B, float* C, int n, int r0, int r1) {
    __shared__ float As[16][16];
    __shared__ float Bs[16][16];
    int lrow = blockIdx.y * 16 + threadIdx.y;   // fila LOCAL dentro del bloque de filas de esta GPU
    int row = r0 + lrow;                        // fila GLOBAL en A
    int col = blockIdx.x * 16 + threadIdx.x;
    float acc = 0.0f;
    for (int t = 0; t < n; t += 16) {
        As[threadIdx.y][threadIdx.x] = (row < r1 && t + threadIdx.x < n) ? A[row * n + t + threadIdx.x] : 0.0f;
        Bs[threadIdx.y][threadIdx.x] = (t + threadIdx.y < n && col < n) ? B[(t + threadIdx.y) * n + col] : 0.0f;
        __syncthreads();
        for (int k = 0; k < 16; k++) acc += As[threadIdx.y][k] * Bs[k][threadIdx.x];
        __syncthreads();
    }
    if (row < r1 && col < n) C[(size_t)lrow * n + col] = acc;   // C = solo el bloque de filas de esta GPU
}

int main() {
    int ndev = 0;
    cudaGetDeviceCount(&ndev);
    if (ndev < 1) { printf("MULTIGPU: sin GPU\n"); return 2; }
    const int n = @N@;
    const int per = n / ndev;            // filas por GPU
    std::vector<int> okv(ndev, 0);
    std::vector<long> msv(ndev, 0);
    std::vector<std::thread> th;
    for (int d = 0; d < ndev; d++) {
        th.emplace_back([=, &okv, &msv]() {
            cudaSetDevice(d);
            int r0 = d * per;
            int r1 = (d == ndev - 1) ? n : r0 + per;
            size_t bA = (size_t)n * n * sizeof(float);
            size_t bC = (size_t)(r1 - r0) * n * sizeof(float);
            float *A = nullptr, *B = nullptr, *C = nullptr;
            cudaMalloc(&A, bA); cudaMalloc(&B, bA); cudaMalloc(&C, bC);
            int bl = 256, gr = (n * n + bl - 1) / bl;
            // A = 1.0f y B = 1.0f -> cada C[i][j] = n (exacto en float para n <= 2^24)
            llena<<<gr, bl>>>(A, n * n, 1.0f);
            llena<<<gr, bl>>>(B, n * n, 1.0f);
            cudaDeviceSynchronize();
            dim3 blo(16, 16);
            dim3 gri((n + 15) / 16, (r1 - r0 + 15) / 16);
            cudaEvent_t e0, e1;
            cudaEventCreate(&e0); cudaEventCreate(&e1);
            cudaEventRecord(e0);
            mul<<<gri, blo>>>(A, B, C, n, r0, r1);
            cudaEventRecord(e1);
            cudaEventSynchronize(e1);
            float ms = 0; cudaEventElapsedTime(&ms, e0, e1);
            // verificacion por op: 4 esquinas del bloque de esta GPU
            float v[4];
            cudaMemcpy(&v[0], C, sizeof(float), cudaMemcpyDeviceToHost);
            cudaMemcpy(&v[1], C + (n - 1), sizeof(float), cudaMemcpyDeviceToHost);
            cudaMemcpy(&v[2], C + (size_t)(r1 - r0 - 1) * n, sizeof(float), cudaMemcpyDeviceToHost);
            cudaMemcpy(&v[3], C + (size_t)(r1 - r0) * n - 1, sizeof(float), cudaMemcpyDeviceToHost);
            int ok = 1;
            for (int i = 0; i < 4; i++) ok &= (fabs(v[i] - (float)n) <= 0.5f) ? 1 : 0;
            okv[d] = ok;
            msv[d] = (long)(ms * 1000.0f);
            cudaFree(A); cudaFree(B); cudaFree(C);
        });
    }
    for (auto& t : th) t.join();
    int ok = 1;
    for (int d = 0; d < ndev; d++) { ok &= okv[d]; printf("  GPU %d: filas [%d, %d) %ld us, ok=%d\n", d, d * per, (d == ndev - 1) ? n : (d + 1) * per, msv[d], okv[d]); }
    int okf = (per * ndev <= n) ? 1 : 0;
    ok &= okf;
    printf("MULTIGPU matmul %dx%d en %d GPUs (filas por GPU=%d): correcto=%d\n", n, n, ndev, per, ok);
    return ok ? 0 : 1;
}
"""


def genera_multigpu(desc):
    kind = desc.get('kind')
    n = int(desc.get('n') or 16777216)
    if kind in ('matmul', 'reduce'):
        n = int(desc.get('n') or 2048 if kind == 'matmul' else 16777216)
    if kind == 'matmul':
        return CUERPO_MATMUL.replace("@N@", str(n))
    if kind == 'map':
        op = desc.get('op') or '+'
        if op not in _MG_OPS:
            raise ValueError('multigpu: gpu map con op + - * / (c[i] = a[i] op b[i])')
        cuerpo, esp = _MG_OPS[op]
        return (CUERPO.replace("@N@", str(n)).replace("@OPBODY@", cuerpo)
                .replace("@ESP@", esp))
    if kind == 'reduce':
        op = desc.get('op') or 'sum'
        if op != 'sum':
            raise ValueError('multigpu: gpu reduce solo op sum')
        return CUERPO_REDUCE.replace("@N@", str(n))
    raise ValueError('multigpu: kind map (op + - * /) o reduce (op sum)')


def main(argv):
    if len(argv) < 2:
        print("uso: gen_multigpu.py prog.gen"); return 2
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
    import gpu_desc
    try:
        desc = gpu_desc.desc_de_archivo(argv[1])
        cu = genera_multigpu(desc)
    except Exception as e:
        sys.stderr.write('multigpu: %s\n' % e); return 2
    d = tempfile.mkdtemp(prefix="genesis_mgpu_")
    f = os.path.join(d, "mg.cu"); exe = os.path.join(d, "mg.exe")
    open(f, "w", encoding="utf-8").write(cu)
    cmd = 'cmd /c ""%s" >nul 2>&1 && "%s\\bin\\nvcc.exe" -O3 -std=c++17 -arch=sm_120 "%s" -o "%s"' % (VCV, CU, f, exe)
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    if r.returncode != 0:
        sys.stderr.write(((r.stdout or "") + (r.stderr or ""))[-500:]); return 1
    env = dict(os.environ); env["PATH"] = os.path.join(CU, "bin", "x64") + ";" + env.get("PATH", "")
    return subprocess.run([exe], env=env).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv))
