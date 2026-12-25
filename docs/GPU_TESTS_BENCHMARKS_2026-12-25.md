# GENESIS - GPU: TESTS Y BENCHMARKS (25/12/2026)

## TESTS (todos OK)
- Suites: 107/107 tests - 15/15 carencias - 73/73 referencias (0 fallos)
- Cada via GPU verifica el resultado (campo correcto=1) antes de dar OK.

## BENCHMARKS CUDA (matmul 512x512, kernel generado por GENESIS c = a @ b)
| GPU | CUDA Cores | Tensor Cores (wmma) | Aceleracion |
|---|---:|---:|---:|
| RTX 5070 (i9) | 0.23 ms 1177 GFLOPS | 0.03 ms 8188 GFLOPS | 7.0x |
| RTX 5060 Ti (i9) | 0.25 ms 1058 GFLOPS | 0.04 ms 6400 GFLOPS | 6.0x |
| RTX 2080 Ti (i7, WinRM, build sm_75+cudart static) | 0.28 ms 956 GFLOPS | 0.05 ms 5597 GFLOPS | 5.9x |

(pendiente: 2a 2080 Ti con CUDA_VISIBLE_DEVICES=1; comparativa cuBLAS)

## POR VIA (gpu_vec: c[i]=a[i]+b[i], N=16777216)
| via | test | benchmark | tecnologia |
|---|---|---|---|
| cuda | correcto 512x512 | 8188 GFLOPS wmma (5070) | CUDA/Tensor (genesis_build + gen_cuda.py) |
| opencl | correcto=1 | 0.353 ms 570 GB/s | OpenCL (gen_opencl.py) |
| vulkan | correcto=1 | 25.6 ms 7.9 GB/s | Vulkan compute GLSL->SPIR-V (gen_vulkan.py) |
| webgl2 | correcto=1 | 0.10 ms (N=1048576) | WebGL2 transform feedback (gen_webgl.py) |
| webgl1 | correcto=1 | (N=16777216) | WebGL1 render a textura float (gen_webgl1.py) |
| directx | correcto=1 | 3.57 ms 56.3 GB/s | DirectX 11 compute HLSL cs_5_0 (gen_dx11.py) |

## COMANDOS
- genesis run --via cuda tests/programas/gpu_tensor.gen
- genesis run --via <opencl|vulkan|webgl2|webgl1|directx> tests/programas/gpu_vec.gen
- suites: python tests/correr_tests.py ; correr_carencias.py ; correr_referencias.py

## EN MARCHA
- PhysX SDK 5 (G:\descargas\PhysX): CMake OK (arch 75), parches de compat CUDA 13.4
  (compute_70->75 en cmakegpu/CMakeLists.txt; cuCtxCreate_v4 con NULL) y build en curso.
