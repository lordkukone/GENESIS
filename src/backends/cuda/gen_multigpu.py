# -*- coding: utf-8 -*-
"""GENESIS - backend multi-GPU (v0): reparte N entre todas las GPUs visibles
(un hilo por GPU con cudaSetDevice) usando el desc del IR GPU comun (gpu_desc).
Soporta map con op '+' (c = a + b)."""
import os
import subprocess
import sys
import tempfile

_SRC = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)
from gen_entorno import nvcc_path, vcvars_path, entorno_con  # noqa: E402

NVCC = nvcc_path()
VCV = vcvars_path()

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


def genera_multigpu(desc):
    op = desc.get('op') or '+'
    if desc.get('kind') != 'map' or op not in _MG_OPS:
        raise ValueError('multigpu: solo gpu map con op + - * / (c[i] = a[i] op b[i])')
    n = int(desc.get('n') or 16777216)
    cuerpo, esp = _MG_OPS[op]
    return (CUERPO.replace("@N@", str(n)).replace("@OPBODY@", cuerpo)
            .replace("@ESP@", esp))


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
    if os.name == 'nt':
        if not VCV:
            sys.stderr.write('multigpu: no se encontro vcvars64.bat (defina GENESIS_VCVARS)\n')
            return 1
        cmd = 'cmd /c ""%s" >nul 2>&1 && "%s" -O3 -std=c++17 -arch=sm_120 "%s" -o "%s"' % (VCV, NVCC, f, exe)
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    else:
        r = subprocess.run([NVCC, '-O3', '-std=c++17', '-arch=sm_120', f, '-o', exe],
                           capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=600)
    if r.returncode != 0:
        sys.stderr.write(((r.stdout or "") + (r.stderr or ""))[-500:]); return 1
    return subprocess.run([exe], env=entorno_con(NVCC)).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv))
