# GENESIS SUPREMO - PLAN PASO A PASO

> El plan operativo del SUPREME, fase por fase, con estado real (21/12/2026).
> [x] hecho y probado · [~] parcial · [ ] pendiente

## FASE 1 - GENESIS CORE
[x] Especificación (LANGUAGE_SPEC, ARCHITECTURE)
[x] Lexer, parser, AST canónico JSON
[x] Tipos: i32, str, bool, void, structs, arrays
[x] Funciones (bloque y forma corta), if/else-if, for, while, let/mut, println, lee
[x] Errores de tipos con mensaje claro
[x] 24 tests · 0 fallos
[x] Módulos: `use ruta;` parseado
[ ] Inferencia de tipos global, genéricos, traits

## FASE 2 - GENESIS IR
[x] IR propia de tres direcciones
[x] Verificación básica (tipos antes de bajar)
[x] Optimizaciones: SSA de parámetros, plegado de constantes, propagación de copias, DCE
[x] Backend nativo 1: C (gcc)
[x] Backend nativo 2: LLVM IR (clang) - 46/46 tests (f32 y f64, 0 no soportados)
[x] IR tipada: i32/f32/f64/bool/str/struct/array + casts explicitos `as`
[x] Verificador de invariantes de la IR (41/41 IR validas, 10 casos invalidos rechazados)
[x] CFG, dominadores, fronteras de dominancia (gen_cfg.py)
[x] SSA con nodos phi (gen_ssa.py) - 46/46 por SSA+LLVM, 28 phis
[x] Suite diferencial C vs LLVM vs SSA+LLVM - 46/46 con mismo codigo y salida
[x] E-graphs, superoptimizador exhaustivo, optimizador estocástico (STOKE)
[x] Bucle de IA verificada (propone -> verifica)
[ ] MLIR de verdad (necesita LLVM dev; aparcado)
[ ] Polyhedral (Polly)

## FASE 3 - GENESIS GPU
[x] `gpu(cuda) { }` -> kernel CUDA generado (54x sobre CPU, medido)
[x] `gpu(tensor) { c = a @ b }` -> wmma (11.282 GFLOPS, 7,3x, medido)
[x] RT Cores via OptiX (optixTriangle compilado y ejecutado)
[x] Gestión de VRAM por capacidad (detecta SM120/SM75)
[x] Benchmark CPU vs GPU vs Tensor
[ ] Integrar rt { } en el lenguaje
[ ] Scheduler heterogéneo completo

## FASE 4 - AUTOPILOT
[x] Prototipo del bucle propone-verifica
[ ] Análisis de paralelismo automático
[ ] Vectorización SIMD propia
[ ] Fusión de kernels
[ ] Planificación CPU/GPU automática

## FASE 5 - MULTI-GPU
[x] Detección de GPUs y capacidades
[x] Suma entre 4 GPUs de 2 PCs (resultado exacto, medido)
[x] Reparto de trabajos por LAN
[ ] Memoria heterogénea y balanceo dinámico

## FASE 6 - AI-NATIVE
[x] AST/IR estructuradas
[x] Prompt maestro para enseñar GENESIS a cualquier IA
[x] Dataset inicial (42 ejemplos) para LoRA
[ ] APIs para agentes (LSP/MCP)
[ ] Generación y reparación automática de código

## FASE 7 - UNIVERSAL
[ ] Biblioteca estándar
[ ] Gestor de paquetes
[ ] Networking
[ ] Interfaces gráficas

## FASE 8 - AAA
[~] Demos gráficas: optixTriangle (RT hardware), motor pendiente
[ ] Motor gráfico propio, física, animación, audio

## FASE 9 - SELF-EVOLVING
[ ] Autoanálisis del compilador, propuestas y parches con verificación

## Regla permanente
Cada paso: implementar -> probar -> medir -> documentar -> subir a GitHub.
