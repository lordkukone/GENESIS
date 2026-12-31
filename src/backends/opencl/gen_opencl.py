# -*- coding: utf-8 -*-
"""GENESIS - backend OpenCL (v0): gpu(cuda) simple con for -> kernel OpenCL + host C."""
import re

HOST = r"""
#include <CL/cl.h>
#include <stdio.h>
#include <stdlib.h>
#include <windows.h>

static const char* SRC =
"__kernel void mapa(__global const float* a, __global const float* b, __global float* c, int n) {"
" int i = (int)get_global_id(0);"
" if (i < n) c[i] = a[i] @OP@ b[i];"
"}\n";

int main(void) {
    cl_platform_id plat; cl_device_id dev; cl_uint np = 0, nd = 0; cl_int e;
    e = clGetPlatformIDs(1, &plat, &np);
    if (e != CL_SUCCESS) { printf("OPENCL: sin plataforma (%d)\n", (int)e); return 1; }
    e = clGetDeviceIDs(plat, CL_DEVICE_TYPE_GPU, 1, &dev, &nd);
    if (e != CL_SUCCESS) { printf("OPENCL: sin GPU (%d)\n", (int)e); return 1; }
    cl_context ctx = clCreateContext(0, 1, &dev, 0, 0, &e);
    cl_command_queue q = clCreateCommandQueueWithProperties(ctx, dev, 0, &e);
    cl_program pr = clCreateProgramWithSource(ctx, 1, &SRC, 0, &e);
    e = clBuildProgram(pr, 1, &dev, "", 0, 0);
    if (e != CL_SUCCESS) {
        char log[8192]; clGetProgramBuildInfo(pr, dev, CL_PROGRAM_BUILD_LOG, sizeof(log), log, 0);
        printf("OPENCL BUILD ERROR %d: %s\n", (int)e, log); return 1;
    }
    cl_kernel k = clCreateKernel(pr, "mapa", &e);
    int N = @N@;
    size_t bytes = (size_t)N * sizeof(float);
    float *a = (float*)malloc(bytes), *b = (float*)malloc(bytes), *c = (float*)malloc(bytes);
    int i;
    for (i = 0; i < N; i++) { a[i] = 1.0f; b[i] = 2.0f; }
    cl_mem ba = clCreateBuffer(ctx, CL_MEM_READ_ONLY | CL_MEM_COPY_HOST_PTR, bytes, a, &e);
    cl_mem bb = clCreateBuffer(ctx, CL_MEM_READ_ONLY | CL_MEM_COPY_HOST_PTR, bytes, b, &e);
    cl_mem bc = clCreateBuffer(ctx, CL_MEM_WRITE_ONLY, bytes, 0, &e);
    cl_uint nn = (cl_uint)N;
    clSetKernelArg(k, 0, sizeof(cl_mem), &ba);
    clSetKernelArg(k, 1, sizeof(cl_mem), &bb);
    clSetKernelArg(k, 2, sizeof(cl_mem), &bc);
    clSetKernelArg(k, 3, sizeof(cl_uint), &nn);
    size_t global = (size_t)N;
    clEnqueueNDRangeKernel(q, k, 1, 0, &global, 0, 0, 0, 0); clFinish(q);
    LARGE_INTEGER f, t0, t1; QueryPerformanceFrequency(&f);
    QueryPerformanceCounter(&t0);
    clEnqueueNDRangeKernel(q, k, 1, 0, &global, 0, 0, 0, 0);
    clFinish(q);
    QueryPerformanceCounter(&t1);
    clEnqueueReadBuffer(q, bc, CL_TRUE, 0, bytes, c, 0, 0, 0);
    double ms = (double)(t1.QuadPart - t0.QuadPart) * 1000.0 / (double)f.QuadPart;
    double gbs = (3.0 * (double)bytes) / (ms / 1000.0) / 1e9;
    int ok = 1;
    for (i = 0; i < N; i++) if (c[i] != 3.0f) { ok = 0; break; }
    printf("OpenCL mapa add N=%d: %.3f ms, %.1f GB/s, correcto=%d\n", N, ms, gbs, ok);
    return ok ? 0 : 2;
}
"""

def genera_opencl_de_fuente(texto, desc=None):
    n = 16777216
    op = '+'
    if desc:
        n = int(desc.get('n') or n)
        op = desc.get('op') or op
    else:
        m = re.search(r"for\s+\w+\s+in\s+0\.\.(\d+)", texto)
        n = int(m.group(1)) if m else 16777216
        mo = re.search(r"=\s*\w+\[i\]\s*([+\-*])\s*\w+\[i\]", texto)
        if mo: op = mo.group(1)
    return HOST.replace("@N@", str(n)).replace("@OP@", op)


def _main(argv):
    import subprocess, tempfile, os, sys
    if len(argv) < 2:
        print("uso: gen_opencl.py prog.gen"); return 2
    fuente = open(argv[1], encoding="utf-8").read()
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
        import gpu_desc
        desc = gpu_desc.desc_de_archivo(argv[1])
    except Exception:
        desc = None
    c = genera_opencl_de_fuente(fuente, desc)
    d = tempfile.mkdtemp(prefix="genesis_ocl_")
    cf = os.path.join(d, "host.c"); exe = os.path.join(d, "ocl.exe")
    open(cf, "w", encoding="utf-8").write(c)
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
    from gen_entorno import gcc_path, entorno_con
    gcc = gcc_path()
    cuda = os.environ.get('CUDA_PATH', '')
    inc = os.path.join(cuda, 'include') if cuda else ''
    lib = os.path.join(cuda, 'lib', 'x64') if cuda else ''
    extra = []
    if inc:
        extra.append("-I" + inc)
    if lib:
        extra.extend(["-L" + lib])
    env = entorno_con(gcc)
    r = subprocess.run([gcc, "-O2"] + extra + [cf, "-o", exe, "-lOpenCL"],
                       env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        sys.stderr.write(r.stderr[-600:]); return 1
    return subprocess.run([exe]).returncode

if __name__ == "__main__":
    import sys
    sys.exit(_main(sys.argv))
