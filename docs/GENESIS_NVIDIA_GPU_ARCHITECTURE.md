# GENESIS_NVIDIA_GPU_ARCHITECTURE v0.1

Arquitectura NVIDIA de referencia: las 4 GPUs reales del laboratorio KUKIA.
Autor: Xoxete · 20/12/2026 · Lo medido se marca (medido); lo demas es documentacion.

## Las 4 GPUs
```
PC1 (i9-10900K)  RTX 5070 ....... 12.227 MiB  Blackwell (SM120)  driver 621.47
                 RTX 5060 Ti .... 16.311 MiB  Blackwell (SM120)
PC2 (i7-12700)   RTX 2080 Ti .... 22.528 MiB  Turing (SM75)
                 RTX 2080 Ti .... 11.264 MiB  Turing (SM75)
```
OJO: 2 nodos separados por LAN. Nunca tratarlas como 61 GB unificados.

## Capacidades por arquitectura (lo que el backend debe DETECTAR y respetar)
```
                        Turing SM75           Blackwell SM120
bf16 nativo ............ NO (se emula)         SI
fp8 ................... NO                    SI
nvfp4 ................. NO                    SI
Tensor Cores ........... SI (fp16, int8 ...)   SI (mas formatos)
RT Cores ............... SI                    SI
int8 .................. SI                    SI
observado ............. SAM bf16 a 54 s/frame  SAM bf16 fluido
                         (emulacion, medido)    (medido, mucho mas rapido)
```

## Reglas del backend
1. Consultar Compute Capability al arrancar; nunca asumir.
2. Elegir formatos por capacidad: bf16 solo donde exista; en Turing usar fp16/int8.
3. Detectar RT Cores antes de emitir `rt`.
4. Medir y anotar: cada selección guarda tiempo, memoria y resultado.
5. Un modelo que no funciona en una GPU NO bloquea las demás.

## Multi-GPU y multi-nodo
```
Intra-PC:  tensor-parallel / layer-split / RPC (llama.cpp) / Streams CUDA
Entre PCs: trabajos independientes, colas (HTCondor, Ray), RPC de llama.cpp
```

## Lo que NO se afirma
- Que los RT Cores aceleren compilación o código general: solo geometría.
- Que sumar GPUs siempre acelere: hay que medirlo (PCIe, LAN, sincronización).
