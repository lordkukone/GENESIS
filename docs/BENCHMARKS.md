# GENESIS - BENCHMARKS MEDIDOS (23/12/2026)

Hardware: i9-10900K + 5070 12GB + 5060 Ti 16GB (driver 621.47) · i7-12700 + 2x 2080 Ti 22+11GB

## CPU (fib(30), mediana de 5)
| Lenguaje | Tiempo | Binario |
|---|---:|---:|
| GENESIS -> C | 10,7 ms | 31,6 KB |
| C (gcc -O3) | 8 ms | 31,6 KB |
| Rust (rustc -O) | 10 ms | 121 KB |

## CPU (bucle 50M, mediana de 5)
| Config | Tiempo |
|---|---:|
| GENESIS -O3 -march=native | 9 ms |
| Rust -O | 8 ms |
| Python | 3.970 ms |

## GPU (Tensor Cores, matmul fp16, N=4096)
| Config | GFLOPS |
|---|---:|
| wmma propio (simple) | 9.606 |
| + tiling shared | 10.869 |
| + register tiling | 14.918 |
| cuBLAS (referencia) | 37.793 |
| INT8 wmma propio | 11.200 (11,2 TOPS) |
| INT8 cuBLAS | 148.500 (148,5 TOPS) |

Por GPU (kernel pequeno): 5070 8.192 · 5060 Ti 6.390 · 2080 Ti 22GB 5.825 · 2080 Ti 11GB 4.443 GFLOPS

## GPU (CUDA Cores)
- suma de vectores: 54x sobre CPU
- reduccion con warp shuffle: 3,20 ms (31,6x mejor que atomicAdd)
- suma entre 4 GPUs de 2 PCs: exacta

## Nota
Todas las cifras son de ESTE laboratorio. Las que no se midieron no aparecen.

