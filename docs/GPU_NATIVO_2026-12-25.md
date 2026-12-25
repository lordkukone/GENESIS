# GENESIS - GPU NATIVO (25/12/2026) - medido

Cada via: `genesis run --via <via> prog.gen`. Programas: tests/programas/gpu_tensor.gen (512x512 matmul) y gpu_vec.gen (N=16777216, c[i]=a[i]+b[i]).

| via | tecnologia | fichero backend | resultado medido |
|---|---|---|---|
| cuda | CUDA + Tensor Cores (wmma) | src/compiler/genesis_build.py + src/backends/cuda/gen_cuda.py | matmul 512: CUDA Cores 0.23 ms 1161 GFLOPS; wmma 0.03 ms 7965 GFLOPS; 6.9x |
| opencl | OpenCL (cl.h + OpenCL.lib) | src/backends/opencl/gen_opencl.py | 16.7M add: 0.353 ms 570 GB/s correcto=1 |
| vulkan | Vulkan compute (GLSL->SPIR-V via glslc) | src/backends/vulkan/gen_vulkan.py | 16.7M add: 25.6 ms 7.9 GB/s correcto=1 |
| webgl2 | WebGL 2.0 (GLSL ES 3.00, transform feedback) | src/backends/webgl/gen_webgl.py | 1M add: 0.10 ms correcto=1 (Chrome headless) |
| webgl1 | WebGL 1.0 (GLSL ES 1.00, render a textura float) | src/backends/webgl/gen_webgl1.py | 16.7M add: correcto=1 (Chrome headless) |
| directx | DirectX 11 compute (HLSL cs_5_0, D3DCompile) | src/backends/dx11/gen_dx11.py | 16.7M add: 3.57 ms 56.3 GB/s correcto=1 (feature level 11_0) |

Herramientas en el PC: nvcc 13.4 (CUDA 13.4); OpenCL (cl.h/OpenCL.lib en CUDA 13.4 + OpenCL.dll); VulkanSDK 1.4.363 (glslc, vulkan-1.lib); Chrome (headless con --enable-unsafe-swiftshader); MSYS64 g++ (d3d11.h, d3d12.h, libd3d11.a, libd3dcompiler.a, libd3d12.a).

PENDIENTE (sin toolchain o sin SDK): PhysX (solo DLLs viejas 2.7-2.8; falta SDK), OptiX (sin optix.h), HIP (sin hipcc).
NOTA: los backends v0 leen el N y el operador del bloque gpu(...) por patron (for i in 0..N; c[i] = a[i] OP b[i]).
