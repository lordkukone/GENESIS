# GENESIS - GPU: TESTS Y BENCHMARKS (25/12/2026)

## TESTS (todos OK)
- Suites: 107/107 tests - 15/15 carencias - 73/73 referencias
- Cada via GPU verifica su resultado (correcto=1) antes de devolver rc=0.
- physx: CPU (hardware_concurrency() hilos) y GPU (CUDA, valid=1) -> rc=0.

## BENCHMARKS CUDA (matmul 512x512, kernel de GENESIS c = a @ b)
| GPU | CUDA Cores | Tensor Cores (wmma) | Acel. |
|---|---:|---:|---:|
| RTX 5070 (i9) | 0.23 ms 1177 GFLOPS | 0.03 ms 8188 GFLOPS | 7.0x |
| RTX 5060 Ti (i9) | 0.25 ms 1058 GFLOPS | 0.04 ms 6400 GFLOPS | 6.0x |
| RTX 2080 Ti (i7, WinRM sm_75 static) | 0.28 ms 956 GFLOPS | 0.05 ms 5597 GFLOPS | 5.9x |

## POR VIA (gpu_vec N=16777216)
| via | test | benchmark |
|---|---|---|
| cuda | OK | 8188 GFLOPS wmma (5070) |
| opencl | correcto=1 | 570 GB/s |
| vulkan | correcto=1 | 7.9 GB/s |
| webgl2 | correcto=1 | 0.10 ms (N=1048576) |
| webgl1 | correcto=1 | N=16777216 |
| directx (D3D11) | correcto=1 | 56.3 GB/s |
| directx12 (D3D12 12_1) | correcto=1 | 17.3 GB/s |
| physx | CPU cae OK (20 hilos) / GPU valid=1 cae OK | - |
