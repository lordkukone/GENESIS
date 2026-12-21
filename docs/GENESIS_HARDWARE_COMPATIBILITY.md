# GENESIS_HARDWARE_COMPATIBILITY v0.1

Compatibilidad real de GENESIS con el hardware del laboratorio KUKIA.
Autor: Xoxete · 20/12/2026 · Lo medido se marca.

## Equipos (medido)
```
PC1 i9-10900K · 64 GB RAM · Win11 Pro · driver NVIDIA 621.47
    RTX 5070 ...... 12.227 MiB  Blackwell SM120
    RTX 5060 Ti ... 16.311 MiB  Blackwell SM120
PC2 i7-12700 · ~32 GB RAM · Win11
    RTX 2080 Ti ... 22.528 MiB  Turing SM75
    RTX 2080 Ti ... 11.264 MiB  Turing SM75
```
2 nodos por LAN. Nunca VRAM unificada.

## CPUs
```
x86-64 con AVX2 seguro · AVX-512 depende del modelo (i9-10900K NO tiene AVX-512)
-> el compilador detecta en ejecucion y elige variante del kernel.
```

## Sistemas
```
Windows 11 Pro en los dos PCs · CUDA toolkit presente (i7: CUDA 13.5 UMD, driver 621.47)
Linux como objetivo futuro, no instalado.
```

## Matriz de capacidades
```
                        Turing (2080 Ti)   Blackwell (5070/5060 Ti)
bf16 ................. emulado (lento)     nativo
fp8 / nvfp4 .......... no                 si
Tensor Cores ......... si                 si (mas formatos)
RT Cores ............. si                 si
int8 ................. si                 si
Flash/Sage attn ...... limitado           soportado por el ecosistema
```
Dato medido: SAM 3.1 bf16 en la 2080 Ti = 54 s/frame. En las Blackwell, fluido.

## Regla de oro del backend
Detectar -> elegir -> medir -> aprender. Un fallo en una GPU no bloquea a las otras.

## Lo que falta verificar
- Meteorologia exacta de cada GPU con los benchmarks de GENESIS.
- Latencia real LAN i9<->i7 con trabajos distribuidos.
