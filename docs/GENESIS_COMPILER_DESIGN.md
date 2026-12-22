# GENESIS_COMPILER_DESIGN v0.1

Compilador de GENESIS. Autor: Xoxete · 20/12/2026.

> **Aviso de estado real:** documento de diseno objetivo. La implementacion
actual no usa MLIR, no verifica prestamos, no hace inlining ni vectorizacion,
y no tiene los modos debug/release/incremental/jit. Ver `docs/ESTADO_REAL.md`.

## Frontend
```
lexer .... tokens con posiciones exactas (span) para errores utiles
parser ... descendente recursivo, recupera de errores, produce AST canonico
semantica  resolucion de nombres, tipos con inferencia LOCAL, prestamos, efectos
AST ....... JSON canonico (segunda interfaz) con round-trip exacto
```

## Middle-end
- Baja el AST tipado a GENESIS IR (dialectos MLIR propios, ver GENESIS_IR_SPEC).
- Pases: canonicalización, inlining, SSA, elisión de copias, verificación de préstamos.
- Especialización por arquitectura: el mismo código se baja distinto en Turing y Blackwell.

## Backends
```
CPU ..... LLVM IR -> x86-64 (AVX2/AVX-512 detectado en tiempo de compilacion y ejecucion)
CUDA .... NVVM/PTX via NVRTC o clang-cuda -> cubin para SM120 / SM75
Tensor .... seleccion de mma / wmma / CUTLASS segun capacidad
RT ....... optix / DXR / VK_RT segun el objetivo
```

## Optimizaciones obligatorias (en orden)
1. Constantes y plegado.
2. Inlining guiado por tamaño.
3. SSA y eliminación de código muerto.
4. Vectorización automática (SIMD).
5. Fusión de kernels (tensor: matmul+bias+act).
6. Auto-tuning de tamaño de bloque/ocupación (medido).
7. LTO en release.

## Modos de compilación
```
debug ..... rapido de compilar, sin optimizar, con comprobaciones
release ... optimizado con LTO
incremental compila solo lo que cambio (cache por modulo y por hash)
jit ....... para el autopilot: compila y ejecuta en vivo
```

## Verificación
- Cada pase con sus tests unitarios y de ida/vuelta.
- Fuzzing del parser.
- Benchmarks reproducibles (ver GENESIS_BENCHMARK_PLAN).
- Ninguna optimización se acepta si cambia el resultado (comparación exhaustiva).

## Estado
Documento inicial. Pendiente: implementar el parser minimo y el primer pase (FASE 3-4 del roadmap).
