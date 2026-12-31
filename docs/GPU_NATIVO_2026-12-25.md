# GENESIS - GPU NATIVO (25/12/2026) - medido

Cada via: `genesis run --via <via> prog.gen`. Programas: tests/programas/gpu_tensor.gen (512x512 matmul), gpu_vec.gen (N=16777216, c[i]=a[i]+b[i]), fisica_demo.gen (PhysX).

| via | tecnologia | fichero backend | resultado medido |
|---|---|---|---|
| cuda | CUDA + Tensor Cores (wmma) | src/compiler/genesis_build.py + src/backends/cuda/gen_cuda.py | matmul 512: 5070 8188 GFLOPS wmma; 5060 Ti 6400; 2080 Ti (i7) 5597 |
| opencl | OpenCL (cl.h + OpenCL.lib) | src/backends/opencl/gen_opencl.py | 16.7M add: 570 GB/s correcto=1 |
| vulkan | Vulkan compute (GLSL->SPIR-V via glslc) | src/backends/vulkan/gen_vulkan.py | 16.7M add: 25.6 ms 7.9 GB/s correcto=1 |
| webgl2 | WebGL 2.0 (GLSL ES 3.00, transform feedback) | src/backends/webgl/gen_webgl.py | 1M add: 0.10 ms correcto=1 (Chrome headless) |
| webgl1 | WebGL 1.0 (GLSL ES 1.00, render a textura float) | src/backends/webgl/gen_webgl1.py | 16.7M add: correcto=1 (Chrome headless) |
| directx | DirectX 11 compute (HLSL cs_5_0, D3DCompile) | src/backends/dx11/gen_dx11.py | 16.7M add: 3.57 ms 56.3 GB/s correcto=1 (FL 11_0) |
| directx12 | DirectX 12 compute (HLSL cs_6_0 -> DXIL con dxc; FL 12_1) | src/backends/dx12/gen_dx12.py | 16.7M add: 11.6 ms 17.3 GB/s correcto=1 |
| physx | PhysX 5 (SDK compilado aqui) CPU o GPU(CUDA) | src/backends/physx/gen_physx.py | CPU: PxDefaultCpuDispatcherCreate(hardware_concurrency())=20 hilos, cae OK; GPU: cudaContextManager valid=1, cae OK |

Notas:
- physx CPU usa TODOS los hilos reales (std::thread::hardware_concurrency(): 20 en i9 y en i7).
- physx modo GPU si el .gen contiene physx_gpu; por defecto CPU. CPU+GPU verificados rc=0.
- DirectX 12 verificado con D3D_FEATURE_LEVEL_12_1.

Herramientas en el PC: nvcc 13.4; OpenCL (cl.h/OpenCL.lib); VulkanSDK 1.4.363 (glslc); Chrome headless (--enable-unsafe-swiftshader); MSYS64 g++ (d3d11.h, d3d12.h, libd3d11.a, libd3d12.a, libdxgi.a, libd3dcompiler.a); dxc 10.0.26100; PhysX 5 SDK compilado en G:\descargas\PhysX (25 libs; parches CUDA 13.4: compute_70->75, cuCtxCreate_v4 NULL, /FORCE:MULTIPLE en PhysXGpu).

PENDIENTE: 2a 2080 Ti (CUDA_VISIBLE_DEVICES=1); benchmarks 5 reps + mediana + cuBLAS; OptiX (sin SDK), HIP (sin hipcc).
