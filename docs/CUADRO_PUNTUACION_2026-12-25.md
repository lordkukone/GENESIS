# GENESIS - CUADRO DE PUNTUACION (25/12/2026)

Valoracion (subjetiva) de Xoxete. Los HECHOS medidos van aparte, al final.

| # | Categoria | GENESIS | Blood | Rust |
|---|---|---:|---:|---:|
| 1 | Seguridad (prestamos NLL, move, &self) | 9,9 | 8 | 10 |
| 2 | Tipos | 9,5 | 8 | 9 |
| 3 | Efectos | 9 | 8 | 4 |
| 4 | Concurrencia (hilos, canal, atomico) | 9 | 8 | 9 |
| 5 | GPU (6 vias nativas) | 10 | 5 | 3 |
| 6 | Verificacion | 9 | 7 | 7 |
| 7 | IA | 10 | 7 | 7 |
| 8 | Std (Vec++, str, split, parse) | 9 | 8 | 9 |
| 9 | Compilador | 9,5 | 8 | 9 |
| 10 | Comunidad | 1 | 7 | 10 |
| | MEDIA | 8,59 | 7,4 | 7,7 |

## HECHOS MEDIDOS (25/12/2026)
- Suites: 107/107 tests, 15/15 carencias, 73/73 referencias.
- 4 vias de ejecucion: c, llvm, ssa, ssa-opt (misma salida).
- GPU: cuda 7965 GFLOPS wmma; opencl 570 GB/s; vulkan 25.6 ms 7.9 GB/s; webgl2 1M correcto=1;
  webgl1 16.7M correcto=1; directx (D3D11) 3.57 ms 56.3 GB/s correcto=1. (ver docs/GPU_NATIVO_2026-12-25.md)
- &&sha256("abc") vectores oficiales OK; firma post-cuantica Lamport OTS verificada (4 vias rc=2).
- bench grep 50 MB: GENESIS 28 ms vs C 27 ms vs ripgrep 32 ms (1,12x mas rapido que rg).
- Ribosoma: genesis repair arregla SEM001 (anade return 0) -> nueva_verificada=true.
- &self / &mut self en metodos: 4 vias rc=7/rc=8; conflictos de prestamo al llamar metodos OK.

PENDIENTE para el 10 formal: medir GPU en las 4 GPUs + cuBLAS; fuzzing verificador; lifetimes structs;
stage1 (GENESIS en GENESIS); PhysX/OptiX/HIP (sin SDK); Comunidad.
