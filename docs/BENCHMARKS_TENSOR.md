# BENCHMARKS_TENSOR — Tensor Cores (medido, 24/12/2026)

Kernels WMMA escritos por GENESIS (banco en `src/backends/cuda/`):
- `bench_tensor_formatos.cu` -> compilado con `-arch=sm_120a` (Blackwell: i9)
  multi-GPU: 2 hilos, cada GPU a su lote; mide FP16, BF16, TF32, INT8.
- `bench_tensor_turing.cu` -> compilado con `-arch=sm_75` (Turing: i7)
  FP16 e INT8 (BF16/TF32 son sm_80+).
  El .exe se copia al i7 y se lanza por WinRM (no por RPC: ggml-rpc solo mueve tensores GGML).

Compilar (MSVC + CUDA 13.4):
```
call vcvars64.bat
nvcc -O3 -arch=sm_120a bench_tensor_formatos.cu -o bench_tensor_formatos.exe
nvcc -O3 -arch=sm_75   bench_tensor_turing.cu   -o bench_tensor_turing.exe
```

## Resultado: matmul 512x512, 10 iteraciones, mediana (ms por iteracion -> GFLOPS)

| GPU | FP16 | BF16 | TF32 | INT8 |
|---|---:|---:|---:|---:|
| RTX 5070 (i9) | 9.372 | 9.504 | 6.005 | 11.563 |
| RTX 5060 Ti (i9) | 5.946 | 5.988 | 3.762 | 8.208 |
| RTX 2080 Ti 22 GB (i7) | 4.783 | — | — | 6.521 |
| RTX 2080 Ti 11 GB (i7) | 4.471 | — | — | 6.012 |
| **SUMA 4 GPUs** | **24,6 TFLOPS** | — | — | **32,3 TFLOPS** |

Comparativa (mismo .cu, FP16): CUDA cores clasico 1.355 GFLOPS vs wmma 9.337 GFLOPS en la 5070
(6.9x) — ver `gpu_tensor_generado.cu` (plantilla de `gpu(tensor)`).

MULTI-GPU (i9): las 2 GPUs a la vez (FP16/BF16/TF32/INT8 x 10 iter) en 8.5 ms de pared.

Pendiente: FP4 / INT4 (Blackwell tcgen05/PTX: van aparte), y RT Cores.


## CUDA cores FP32 (mismo tamano 512x512, 10 iters; banco `bench_cuda_cores.cu`)

| GPU | FP32 naive | FP32 tiled (shared 16x16) |
|---|---:|---:|
| RTX 5070 (i9) | 1.435 | 1.915 GFLOPS |
| RTX 5060 Ti (i9) | 1.110 | 1.483 |
| RTX 2080 Ti 22 GB (i7) | 860 | 1.325 |
| RTX 2080 Ti 11 GB (i7) | 857 | 1.312 |
| **SUMA 4 GPUs** | ? | **~6,0 TFLOPS FP32** |

Tensor Cores (WMMA FP16, 24,6 TFLOPS) = ~4x los CUDA cores en este matmul.
Compilado sm_120a (i9, ejecutado local) y sm_75 (i7, copiado por W: y lanzado por WinRM).
