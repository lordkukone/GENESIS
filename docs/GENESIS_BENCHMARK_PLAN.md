# GENESIS_BENCHMARK_PLAN v0.1

Autor: Xoxete · 20/12/2026. Metodo antes que cifras.

## Comparativas
Comparar con C, C++, Rust, Python, CUDA C++, Mojo - codigo EQUIVALENTE,
misma precision y mismas condiciones.

## Que se mide
```
compilacion ... tiempo de build (frio y incremental)
ejecucion ..... monohilo, multihilo, SIMD, paralelo
memoria ....... RAM y VRAM pico
GPU ........... transferencias PCIe, latencia, throughput
Tensor ........ GFLOPS bf16/fp16/int8 (por GPU)
RT ............ rayos por segundo (por GPU)
grafico ....... fps a 1080p en la escena de prueba
escalabilidad . 1 GPU vs 2 vs 4 (y 2 nodos)
```

## Escenarios
```
1. hola mundo + aritmetica
2. bucles y ramas (sieve de primos)
3. memoria (copias, arena)
4. matmul 4096x4096 f16 (CPU vs CUDA vs Tensor)
5. atencion simple (transformer 1 capa)
6. trazado de rayos (esferas + plano)
7. juego de ejemplo (fps)
```

## Reglas de honestidad
- Cada cifra: hardware, fecha, version, comando para reproducir.
- Mediana de N ejecuciones (N>=5) + min/max.
- Nunca presentar estimaciones como benchmarks.
- Si GENESIS pierde, se publica igual.

## Salidas
CSV + JSON + informe HTML generado por `scripts/benchmark.ps1`.
