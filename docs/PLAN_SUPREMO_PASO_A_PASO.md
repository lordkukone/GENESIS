# GENESIS SUPREMO - PLAN PASO A PASO

> El plan operativo del SUPREME, fase por fase, con estado real (26/12/2026).
> [x] hecho y probado en este estado (rama buffy/p0-ssa-completa, base feat/genesis-arquitectura-10) · [~] parcial o cifra
> historica no re-medida · [ ] pendiente
> Detalle de lo medido y de lo que falta: docs/ESTADO_REAL.md

## FASE 1 - GENESIS CORE
[x] Especificación (LANGUAGE_SPEC, ARCHITECTURE)
[x] Lexer, parser, AST canónico JSON
[x] Tipos: i32, f32, f64, bool, str, void, structs, arrays
[x] Funciones (bloque y forma corta), if/else-if, for, while, let/mut, println, lee
[x] Errores de tipos con mensaje claro
[x] 108 ficheros `.gen` en `tests/programas` (85 válidos, incl. `lib.gen` saltado, + 23 tests de error; 111 `.gen` en `tests/`) = 108/108 en C y LLVM (medido)
[x] Módulos locales: `use` carga `modulo.gen` del mismo directorio (con detección de ciclos)
[x] Lambdas sin captura y `argv(i)` integrados y medidos (LLVM, SSA y diferencial)
[x] Funciones como valor en parametros y variables locales `fn` (firma explicita o inferida)
[x] Limites de arrays: rechazo en compilacion de indices constantes fuera de rango y panico en ejecucion (C/LLVM/SSA)
[x] Validacion semantica de `break`/`continue` fuera de bucle y `return` incompatible con el retorno
[~] Paquetes, biblioteca estándar y enlazado general entre módulos: pendientes
[x] Monomorfización real de funciones, métodos y structs genéricos por llamada (impl/traits, IR/backends sin `$T`/`T`, `tests/correr_genericos.py` 119/119)
[x] `Option`/`Result` con `?` (`tests/correr_option_result.py` 53/53) y enums generales con `match` exhaustivo, patrones de structs y variantes con `..` (`tests/correr_enums.py` 147/147, con tuplas, acceso `t.0`, destructuring `let (a, b) = t`, patrones anidados exhaustivos con variantes anidadas y `..`, inferencia de genéricos por tipo de retorno y métodos en `impl Caja<T> { ... }`)
[x] Memoria mutable indexada segura y ownership mínimo: `a[i] = v`, campos anidados, límites en compilación/ejecución, raíz `mut` explícita, copia sin alias mutables y diferencial C/LLVM/SSA (`tests/correr_memoria.py` 48/48)
[x] Efectos, alias por raíz y seguridad de bucles (`tests/correr_efectos.py` 69/69); integración de pureza/escrituras/pánico aritmético en la DCE de slots y SSA, verificación de efectos en `optimiza_ssa`, verificación opcional en el verificador de IR (IR108/IR109) y cableado en el pipeline; verificador AST 17/17, fuzzing 29/29 (con enums/match generados, negativos, fuzzer diferencial C/LLVM/SSA/SSA-opt de SSA crudo vs SSA-opt y no regresión de optimización con efectos) y mapas/helpers de tipos 32/32
[x] Seguridad aritmética: IR104, pánicos `PANIC: desplazamiento fuera de rango`, `PANIC: cast a i32 con NaN`, `PANIC: cast a i32 con infinito` y `PANIC: cast a i32 fuera de rango` en C/LLVM/SSA (`tests/correr_constantes.py` 100/100)
[~] Traits/impl con resolución estática y métodos genéricos monomorfizados; faltan traits genéricos de tipo, despacho dinámico, associated types, const generics y genéricos como valor

## FASE 2 - GENESIS IR
[x] IR propia de tres direcciones
[x] Verificación básica (tipos antes de bajar)
[x] Optimizaciones sobre IR de slots y SSA: promoción de parámetros, plegado de constantes enteras/bool/flotantes y casts, propagación de alias y `phi` triviales, DCE a punto fijo con `phi`, inlining encadenado de un bloque; DCE opcional con pureza/escrituras/pánico aritmético de `gen_efectos`, conservando operaciones con pánico potencial, negación, escrituras funcionales, `while` e índice potencial (76/76 pruebas del optimizador; medición SSA en `BENCHMARKS_BASELINE.md` §7)
[x] Backend nativo 1: C (gcc)
[x] Backend nativo 2: LLVM IR (clang) - 108/108 tests (f32 y f64, 0 no soportados) + 9/9 regresiones LLVM
[x] IR tipada: i32/f32/f64/bool/str/struct/array + casts explicitos `as`
[x] Verificador de invariantes de la IR (85/85 IR validas normal/optimizada/SSA con y sin efectos, 45 casos invalidos rechazados, 5 regresiones CFG, 10 de efectos y 4 temporales, IR101–IR109)
[x] CFG, dominadores, fronteras de dominancia (gen_cfg.py)
[x] SSA completa con nodos phi (gen_ssa.py) - 108/108 por SSA+LLVM, 39 phis, 5/5 regresiones SSA y 22/22 regresiones SSA de valores (structs, arrays, closures y fn; sin `slot`/`load`/`store`)
[x] Suite diferencial C vs LLVM vs SSA+LLVM - 108/108 con mismo codigo y salida
[~] E-graphs, superoptimizador, STOKE e IA verificada: prototipos aislados, no integrados ni medidos
[ ] MLIR de verdad (necesita LLVM dev; aparcado)
[ ] Polyhedral (Polly)

## FASE 3 - GENESIS GPU
[~] `gpu(cuda) { }` -> backend directo con biblioteca CUDA de buffering, incluido modo adaptativo y reeval con histeresis (`tests/correr_gpu_buffering.py` 56/56); no bajado a IR y benchmark de ejecución GPU no re-medido en este estado
[~] `gpu(tensor) { c = a @ b }` -> prototipo wmma; cifras historicas no re-medidas
[~] RT: demo optixTriangle separada; no integrada en el lenguaje
[~] Deteccion de capacidades GPU: prototipo; no verificado en este estado
[~] Benchmarks CPU vs GPU vs Tensor: cifras historicas, no re-medidas
[~] Backend gráfico Vulkan independiente (fase 2 inicial): ventana Win32, swapchain, shaders, timings y entrada sintética (`tests/correr_graphics_vulkan.py` 21/21 en la corrida del 26/12/2026); no integrado en el lenguaje ni es motor
[ ] Integrar rt { } en el lenguaje
[ ] Scheduler heterogéneo completo

## FASE 4 - AUTOPILOT
[~] Prototipo aislado del bucle propone-verifica; no es el optimizador del compilador
[ ] Análisis de paralelismo automático
[ ] Vectorización SIMD propia
[ ] Fusión de kernels
[ ] Planificación CPU/GPU automática

## FASE 5 - MULTI-GPU
[~] Deteccion de GPUs, suma entre 4 GPUs y reparto por LAN: cifras historicas del proyecto, no re-medidas en este estado
[ ] Memoria heterogénea y balanceo dinámico

## FASE 6 - AI-NATIVE
[x] AST JSON e IR textual propios
[~] Prompt maestro y dataset inicial: documentos/datos del proyecto; no medidos en este estado
[ ] APIs para agentes (LSP/MCP)
[ ] Generación y reparación automática de código

## FASE 7 - UNIVERSAL
[ ] Biblioteca estándar
[ ] Gestor de paquetes
[ ] Networking
[ ] Interfaces gráficas

## FASE 8 - AAA
[~] Demos gráficas: optixTriangle (RT hardware) y backend Vulkan independiente con ventana/swapchain (21/21 pruebas en la corrida actual); motor gráfico pendiente
[ ] Motor gráfico propio, física, animación, audio

## FASE 9 - SELF-EVOLVING
[ ] Autoanálisis del compilador, propuestas y parches con verificación

## Regla permanente
Cada paso: implementar -> probar -> medir -> documentar -> subir a GitHub.
