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


def genera_multigpu(desc):
    kind = desc.get('kind')
    n = int(desc.get('n') or 16777216)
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
