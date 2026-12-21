# GENESIS_TENSOR_CORES_DESIGN v0.1

Uso de Tensor Cores en GENESIS. Autor: Xoxete · 20/12/2026.

## Que son (de verdad)
Unidades de la GPU para multiplicacion-acumulacion de matrices en bloque (MMA):
`D = A x B + C` sobre fragmentos pequeños (p. ej. 16x8x16). No aceleran codigo general:
aceleran operaciones que SE PUEDEN EXPResar como algebra matricial.

## Formatos por arquitectura (detectado en tiempo de ejecucion)
```
                 Turing SM75        Blackwell SM120
fp16 mma ........ SI                 SI
bf16 mma ........ NO (emulado)       SI
tf32 ............ NO                 SI
fp8 ............. NO                 SI
nvfp4 / fp4 ..... NO                 SI
int8 mma ........ SI                 SI
int4 ............ limitado           SI
```

## Reglas de seleccion en el compilador GENESIS
1. Detectar mma soportadas (`cudaDeviceProp` / consulta PTX).
2. Reconocer patrones: matmul, softmax+matmul, atencion (Q·K^T, softmax, ·V), convoluciones 1x1.
3. Elegir el formato mas rapido que mantenga la precision exigida por el programa.
4. Comparar: medir tensor vs cuda cores en ese tamano concreto (los pequeños no compensan).
5. Si no hay ganancia medida -> CUDA Cores normales.

## Como lo usamos
```genesis
gpu(tensor) { resultado = a @ b }   // el compilador elige mma / wmma / cutlass
```
- Para IA: transformer (matmul + atencion).
- Para ciencia: algebra lineal compatible (matrices densas, convoluciones).
- Para videojuegos: denoise, superresolucion, inferencia de modelos, fisica de particulas compatible.

## Lo que NO se hace
- Forzar mma en operaciones incompatibles (peor rendimiento y peor precision).
- Prometer aceleracion sin medir en las 4 GPUs reales.
- Asumir bf16 en Turing (no lo hay: se emula y es lento - medido con el SAM: 54 s/frame).

## Bibliotecas
CUTLASS (referencia de kernels), cuBLAS/cuDNN para lo ya resuelto, WMMA para prototipos, PTX mma para control fino.
