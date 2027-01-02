# GENESIS - ESTADO REAL (medido)

## Actualización 2027-01-02 (base `fc407ce`)

Arreglo de raíz del compilador nativo: en el zip limpio de `master`, `compilador.gen` construido y ejecutado desde `stage1/` o desde el directorio padre devolvía RC=1 y 0 bytes de C porque leía `tests/programas/_indice.txt` y los programas relativos al cwd. `stage1/compilador.gen` ahora descubre la raíz ascendiendo desde el cwd y desde la ruta de `argv_str(0)`, y `stage1/cargador_modulos.gen` conserva `..`, `/` inicial y rutas con unidad en `cm_norm`. Resultado en copia limpia: C de 904 bytes (RC=0) e idéntico desde `stage1/` y desde el directorio padre (antes RC=1 y 0 bytes). `scripts/bootstrap_stage1.py` añade la regresión `cwd_stage1_igual=True`. Evidencia 2027-01-02: `paridad_c.py --jobs 6` -> `TOTAL=84 OK=84 FALLOS=0 MARCADOR=84/108` (RC=0); `paridad_firmas.py` -> `FRS=181 esperadas=182` (RC=0); `paridad_biblioteca.py` -> `MARCADOR_BIBLIOTECA=1/1` (RC=0); `paridad_rechazos.py` -> `RECHAZOS=23/23` (RC=0); `paridad_modulos.py` -> `TOTAL=14 FALLOS=0` (RC=0); `paridad_enlazado.py` -> `TOTAL=7 FALLOS=0` (RC=0). Bootstrap 2027-01-02: `BOOT_RC=0`, Stage2/Stage3 C `sha256=efb22e58e7b41f64a9b1d71ca54246ecfc5224c4a1b97ad685f8c5ecf84a5415` (2.569.781 bytes), ejecutables `sha256=fe3ce9147120a9dd31a3fc18e4f327e9d4f480fcbf8fd9bdb9156a7dabe681fb` (498.272 bytes), `stage2_stage3_c_iguales=True`, `stage2_stage3_exe_iguales=True`, `cwd_stage1_igual=True`.

## Estado medido 2027-01-01 (orden suprema Stage1)

Medido el 2027-01-01 en Windows (árbol local, RTX 5070) y validado por CI Linux/Windows. Stage1 sellado en local: `paridad_c.py --jobs 8` -> `TOTAL=84 OK=84 FALLOS=0 MARCADOR=84/108`; `paridad_rechazos.py` -> `TOTAL=23 EXACTOS=23 DISTINTOS=0 ACEPTA=0 SIN_SALIDA=0 RECHAZOS=23/23`; `paridad_biblioteca.py` -> `lib.gen` Stage0 check rc=0, Stage1->C 570 bytes, objeto enlazado con consumidor `triple(14)=42`, `MARCADOR_BIBLIOTECA=1/1` (108/108 entradas del corpus cubiertas: 84 válidos + 23 rechazos + 1 biblioteca no ejecutable); `paridad_pipeline.py` -> `TOTAL=21 FALLOS=0 NEGATIVAS=12/12 RC=0`; `paridad_firmas.py` -> `FRS=181 esperadas=182` con `RC=0`; `tests/correr_cli_nativo.py` -> `CLI NATIVO: 0 fallos`; `tests/correr_reservadas_c.py` -> rc=4 OK; `tests/correr_escala.py` -> 1000 líneas 0.172 s / 32.7 MB (límite 6 s / 96 MB), 5000 líneas 1.062 s / 150.8 MB (límite 12 s / 256 MB). Memoria Stage1 antes/después (límite 1800 MB en antes): 100 líneas 12.97 MB/0.084 s -> 5.45 MB/0.025 s; 250 100.35/0.120 -> 11.25/0.036; 500 417.22/0.371 -> 17.72/0.057; 1000 1670.78/1.314 -> 30.41/0.120; 2000 tope 1800 MB/2.656 s -> 57.74/0.288; 5000 tope 1800 MB/12.591 s -> 146.70/1.053 (Stage0 5000: 6.0 s local; auditoría: 16.7 s). Buffers constructores explícitos `String` en `stage1/semantica.gen`, `stage1/gen_ir.gen` y `stage1/gen_c.gen`; palabras reservadas C renombradas al emitir en `stage1/gen_c.gen` y `src/compiler/gen_c.py`; bootstrap `Stage0 -> Stage1 -> C -> ejecutable` verificado con hashes SHA256 en `scripts/bootstrap_stage1.py` (`bucle_for.gen` rc=45 igual a Stage0); bootstrap `Stage1 -> Stage2 -> Stage3` verificado en local Windows: `PYTHONDONTWRITEBYTECODE=1 python -u scripts/bootstrap_stage1.py` -> `BOOT_RC=0` en 5m29.9s; `stage1_self_rc=0`, `stage2_gcc_rc=0`, `stage2_self_rc=0`, `stage3_gcc_rc=0`; C de Stage2 y Stage3 idéntico `sha256=fb713db9318aab1581761754b1c6332737059f31d933b9783473d5c9a81ab18f` (2.562.559 bytes); ejecutables Stage2 y Stage3 idénticos `sha256=4f6d0880f9c3ea1081989683c9f7a961dfe2ebd546b577d1f72eb8000da729de` (497.068 bytes); `stage2_stage3_c_iguales=True` y `stage2_stage3_exe_iguales=True`. Python fuera del PATH comprobado: `sin_python_disponible=False` con PATH saneado (sin entradas de Python/Python312; `shutil.which('python')` y `python3` ausentes) durante `stage1_self`, gcc de Stage2, `stage2_self` y gcc de Stage3; el paso está en `.github/workflows/ci.yml`. Tirada limpia local Windows 2027-01-01: `paridad_c.py --jobs 8` -> `TOTAL=84 OK=84 FALLOS=0 MARCADOR=84/108` (82 s, RC=0); `paridad_rechazos.py` -> `TOTAL=23 EXACTOS=23 DISTINTOS=0 ACEPTA=0 SIN_SALIDA=0 RECHAZOS=23/23` (38 s, RC=0); `paridad_biblioteca.py` -> `TOTAL=1 OK=1 FALLOS=0 MARCADOR_BIBLIOTECA=1/1` (54 s, RC=0); `tests/correr_suites.py` -> `Resumen: 32/32 suites en verde · 0 opcionales omitidas · 0 con fallos` (836 s, RC=0); `tests/correr_cli.py` 8/8, `correr_cli_nativo.py` 0 fallos, `correr_escala.py` 1000/5000 OK y `correr_reservadas_c.py` rc=4 OK (todos RC=0). CI [53180159508](https://github.com/lordkukone/GENESIS/actions/runs/53180159508) verde en Linux (10m53s, 18:24:32-18:35:25 UTC) y Windows (28m03s, 18:24:33-18:52:36 UTC) con commits `2f957a3` y `567a602`, incluye bootstrap Stage1 -> Stage2 -> Stage3 sin Python en PATH en ambos jobs. Los detalles históricos de abajo conservan sus fechas de medición.


Fecha de la última medición detallada Stage0: 28/12/2026 (histórica; ver nota de estado 31/12/2026)

> **Nota de estado (2027-01-01):** Stage1 está en **84/108 válidos + 23/23 rechazos = 107/108** (`MARCADOR_STAGE1.md`; evidencia sellada 2027-01-01: tirada limpia local Windows de `paridad_c.py --jobs 8`, `TOTAL=84 OK=84 FALLOS=0 MARCADOR=84/108`; `paridad_rechazos.py` `RECHAZOS=23/23`): 84 programas válidos del corpus (incluidos closures/lambdas con captura por valor) pasan por `semantica.gen` -> `gen_ir.gen` -> `gen_c.gen` -> C -> gcc con paridad Stage0 (`stage1/paridad_c.py`); `compilador.gen` enlaza módulos locales con `cargador_modulos.gen` y acepta cualquier programa del corpus por índice de `tests/programas/_indice.txt` (108 entradas); el backend C es mínimo y no es todavía un compilador completo y el bootstrap Stage2/Stage3 está verificado en local (C y ejecutables idénticos, Python fuera del PATH). El Bloque 0 dejó portabilidad POSIX en runtime C/LLVM, toolchain por PATH o variables de entorno, lista blanca del agente, `LICENSE` Apache-2.0 y CI Windows/Linux en el único workflow `.github/workflows/ci.yml` (jobs Linux y Windows con suites y compuertas de paridad; matmul GPU opcional). En local, con GPU (RTX 5070), la tirada limpia del 31/12/2026 en Windows dio **32/32 suites en verde, 0 fallos, 0 opcionales omitidas** (`correr_matmul.py` 13/13 con GPU). En GitHub Actions, sobre el commit `9b2d947` (marcador de ese commit: **39/108 válidos + 23/23 rechazos = 62/108**), los workflows `CI` ([run 53016984180](https://github.com/lordkukone/GENESIS/actions/runs/53016984180)) y `stage1-ci` ([run 53016984173](https://github.com/lordkukone/GENESIS/actions/runs/53016984173)) quedaron en verde en Linux y Windows con **31/32 suites en verde, 1 opcional omitida** (`correr_matmul.py` omitida por falta de GPU) y 0 fallos. Las menciones siguientes a "32/32 suites en verde" y "estado actual" son mediciones históricas de Stage0 del 28/12/2026, no el estado de Stage1.

**Trazabilidad de cifras y CI (no mezclar commits):** `9b2d947` = **39/108 válidos + 23/23 rechazos = 62/108**, con runs verdes `CI` [53016984180](https://github.com/lordkukone/GENESIS/actions/runs/53016984180) y `stage1-ci` [53016984173](https://github.com/lordkukone/GENESIS/actions/runs/53016984173). `dce4c4d` = **66/108 válidos + 23/23 rechazos = 89/108** (su `MARCADOR_STAGE1.md` ya decía 66/108, aunque su `README.md` y `docs/ESTADO_REAL.md` se quedaron en 39/108), con runs verdes `CI` [53048869477](https://github.com/lordkukone/GENESIS/actions/runs/53048869477) y `stage1-ci` [53048869503](https://github.com/lordkukone/GENESIS/actions/runs/53048869503). `45cc8f1` (estado actual) = **84/108 válidos + 23/23 rechazos = 107/108**, con tirada limpia local del 2027-01-01. Los runs de `9b2d947` no son evidencia de `dce4c4d` ni del marcador actual. Run del commit actual `aa5d14c`: [CI 53133184618](https://github.com/lordkukone/GENESIS/actions/runs/53133184618); `paridad_c` y `paridad_rechazos` en verde en Linux y Windows (`TOTAL=84 OK=84 FALLOS=0 MARCADOR=84/108` y `RECHAZOS=23/23` en ambos), pero el run global queda fallido por `paridad_pipeline` en Linux (error de gcc en `__gen_at_xchg_acq`) y `paridad_firmas` en Windows (`FRS=0 esperadas=182`).
Rama: `buffy/p0-ssa-completa` (base `feat/genesis-arquitectura-10`; incluye límites de arrays, control de flujo, optimizador seguro, constantes, división y desplazamientos seguros, genéricos, Option/Result, enums, efectos, memoria mutable y ownership mínimo, buffering GPU, tipos IR, tipos comunes y SSA completa de valores)

Este documento es la referencia de lo que existe y lo que falta. Los documentos
de diseño (`GENESIS_ARCHITECTURE.md`, `GENESIS_LANGUAGE_SPEC.md`,
`GENESIS_IR_SPEC.md`, etc.) describen objetivos; no son características
implementadas. La auditoría y el plan actualizados están en
`docs/GENESIS_PLAN_10.md`; el runner `tests/correr_suites.py` agrupa las 32 suites de `SUITES`: las 28 suites de CPU/CI (las 28 en verde y 0 fuera de los conteos verdes) y las 4 suites independientes: `correr_ia.py` 12/12, `correr_lifetimes.py` 32/32, `correr_mapa_kv.py` 18/18 y `correr_matmul.py` de GPU/hardware opcional (13/13 en la RTX 5070 el 28/12/2026; informa SKIP sin GPU); ver `README.md`. Estado medido el 28/12/2026:
C/LLVM/SSA+LLVM/diferencial en verde (108/108 programas); el corpus tiene 108 ficheros `.gen` en `tests/programas` y las regresiones verdes son 9/9 LLVM, 5/5 SSA y 22/22 SSA de valores.
verificador 85/85 IR válidas + 45 negativos + 5 regresiones CFG + 10 de efectos + 4 temporales,
optimizador 76/76, pases SSA 29/29, constantes 100/100, genéricos 119/119, Option/Result 53/53, enums 147/147,
efectos 69/69, memoria mutable y ownership 86/86 pruebas · 0 fallos, referencias inmutables y mutables 169/169, GPU/RT a IR 37/37,
buffering GPU 48/48 y Vulkan 24/24 (corrida del 27/12/2026); verificador AST 17/17, fuzzing/propiedades 29/29 (108 programas `.gen` de `tests/programas`
revisados; 2×320 entradas de fuzzing frontend, 500 mutaciones de IR, 13 casos generados y 8 negativos) y fuzzing del verificador 400 casos OK,
tipos comunes 32/32, span del AST OK (10 nodos)
y faltantes y herramientas 53/53 (diagnósticos unificados con código/mensaje/línea/columna y pruebas negativas en parser, semántica, verificadores y backends, MLIR escalar, pipeline LLVM
textual, optimizador SSA con inlining/e-graph, `std`/paquetes, CLI con caché y
perfilado, formateador, LSP con diagnósticos y `rt { }` válido), herramientas
para agentes e IA verificada 115/115 (API de AST, reparación y refactorización
verificadas, explicaciones comprobadas, bucle IA integrado, ciclo completo del
agente programador, LSP completo y MCP), biblioteca estándar mínima 52/52
(`String`/`Buffer` mutables, `Vec<T>`, mapas, ficheros, errores comunes y
runtime `__rt_*` en C/LLVM/SSA) y carencias 15/15. Tipos IR 10/10 y golden IR/C/LLVM 84/84 en verde.

## Lo medido

| Prueba | Resultado |
|---|---|
| Ficheros `.gen` | 111 en `tests/`: 108 en `tests/programas` (85 válidos: 84 con `main` compilados y `lib.gen`, que se salta; + 23 tests de error) + 3 `.gen` de soporte/benchmark (`tests/stdlib_basico.gen`, `tests/benchmark/bench.gen`, `tests/benchmark/bench_fib.gen`) |
| Ficheros de prueba en C (`tests/correr_tests.py`) | 108/108 pruebas · 0 fallos |
| Ficheros de prueba en LLVM (`tests/correr_tests_llvm.py`) | 108/108 OK · 0 fallos · 9/9 regresiones LLVM |
| SSA + LLVM (`tests/correr_tests_ssa.py`) | 108/108 OK · 39 nodos `phi` · 5/5 regresiones SSA · 22/22 valores |
| Diferencial C vs LLVM vs SSA+LLVM (`tests/correr_diferencial.py`) | 108/108 programas · 0 fallos · argv real 1/1 |
| Verificador de IR (`tests/correr_verificador.py`) | 85/85 IR válidas (normal, optimizada y SSA, con y sin efectos) + 45 casos inválidos rechazados + 5 regresiones CFG + 10 regresiones de efectos + 4 regresiones temporales |
| Optimizador (`tests/correr_optimizador.py`) | 76/76 pruebas · 0 fallos · plegado de enteros/bool/flotantes y casts en SSA, propagación de alias y `phi` triviales, DCE a punto fijo con `phi`, inlining encadenado de un bloque (incluidos parámetros llamados `tN`), DCE con efectos (pureza/escrituras/pánico aritmético/índice/`while`) en slots y SSA, verificación de efectos, compatibilidad sin efectos, promoción y C/LLVM optimizados |
| Constantes y seguridad aritmética (`tests/correr_constantes.py`) | 100/100 pruebas · 0 fallos · constantes globales `const` (escalares, `str` y arrays fijos; referencias adelantadas, shadowing y rechazo de duplicados, colisiones de nombre, tipos no soportados, ciclos, mutación y errores constantes), semántica, IR095/IR101–IR104, casts flotante→i32, desplazamientos definidos sin UB y pánico runtime C/LLVM/SSA |
| Monomorfización (`tests/correr_genericos.py`) | 119/119 pruebas · C/LLVM/SSA con funciones/métodos genéricos (impl/traits), i32/f32/f64/bool/str, structs, arrays y errores explícitos |
| Tipo array (`tests/correr_arrays.py`) | 24/24 pruebas · `[T; N]` fijo y `[T]` abierto en funciones, métodos, retornos anidados y callbacks; arrays en structs, `Option`/`Result`, enums y referencias; límites en compilación y pánico en ejecución; negativos de tipo, longitud y retorno |
| `Option`/`Result` y `?` (`tests/correr_option_result.py`) | 53/53 pruebas · constructores, `match` exhaustivo con rechazo de ramas tras `_`, propagación temprana, tipos anidados/structs y genéricos en C/LLVM/SSA |
| Enums generales y `match` exhaustivo (`tests/correr_enums.py`) | 147/147 pruebas · variantes unitarias/de tupla/struct, bindings, enums genéricos monomorfizados con inferencia desde retorno (`vacia<T>() -> Caja<T>`) y métodos en `impl Caja<T>`/`impl Resultado<T, E>` (encadenados y con genéricos propios), tuplas con acceso `t.0`, destructuring `let (a, b) = t` y parámetros con destructuring `fn f((a, b): (i32, i32))`, patrones exhaustivos anidados de structs/tuplas/variantes (incluidas variantes dentro de variantes, structs, tuplas y Option/Result, con fallthrough entre ramas) y `..`, enums anidados en structs/Option/genéricos, negativos en C/LLVM/SSA y regresión de temporales sin colisión con locales `t1`/`t2`/`t16`/`t17`/`g1`/`fc1`/`__gen_call1` |
| Faltantes y herramientas (`tests/correr_faltantes.py`) | 53/53 pruebas · diagnósticos unificados con código/mensaje/línea/columna en parser, semántica, verificadores AST/IR y backends C/LLVM/MLIR/CUDA con pruebas negativas, emisor MLIR escalar (17/85 programas válidos; `mlir-opt` ausente), pipeline LLVM con optimización textual, optimizador SSA con inlining/e-graph, `std::math`/`std::io`, paquetes locales, CLI con caché/perfil y flags PGO/LTO con límites medidos, formateador, LSP con diagnósticos y bajada de `rt { }` válido |
| Biblioteca estándar mínima (`tests/correr_stdlib.py`) | 52/52 pruebas · `String`/`Buffer` mutables, `Vec<T>` (`i32`/`str`/`f64`) con indexado, mapas `std::map`, ficheros `std::fs`, errores comunes `std::error`, `len(str)` en literales, variables, constantes, campos, funciones, arrays y `String::to_str`, runtime C/LLVM condicional, diferencial C/LLVM/SSA+LLVM/SSA-opt+LLVM, 23 negativos semánticos y 3 pánicos de runtime |
| Herramientas para agentes e IA verificada (`tests/correr_agentes.py`) | 115/115 pruebas · API de lectura/escritura/edición del AST, reparación y refactorización verificadas, explicaciones de errores generadas y comprobadas, bucle IA verificado integrado en `optimiza_ssa`/CLI, ciclo completo del agente programador (`gen_agente.py`: escribe, compila, ejecuta pruebas, lee errores y se corrige hasta pasar; exige prueba en modo borrador y rechaza soluciones que encogen el programa; CLI `agent` y MCP), LSP completo (definición, referencias, rename, code actions, hover, autocompletado, diagnósticos) y MCP propio por stdio |
| Efectos y paralelismo (`tests/correr_efectos.py`) | 69/69 pruebas · pureza, IO, entorno, pánico, GPU, alias por raíz, seguridad de bucles, pánico aritmético en desplazamientos/casts/asignaciones compuestas y motivos de rechazo conservadores |
| Memoria mutable y ownership mínimo (`tests/correr_memoria.py`) | 86/86 pruebas · 0 fallos · asignación indexada y campos anidados, límites en compilación/ejecución, raíz `mut` explícita y parámetros `mut x: T` por valor, asignaciones compuestas tipadas, préstamos locales (incluidos prestamos `mut` en bloque), sin alias mutables (copia por valor), COPY/MOVE (Copy para escalares, `fn` sin captura y agregados Copy sin `fn`; Move y `clonar`/`clone` explícito para `String`/`Buffer`/`Vec`/closures con captura a través de parámetros, campos de struct y arrays; structs/arrays con `fn` son Move; uso tras mover rechazado) y diferencial C/LLVM/SSA/SSA-opt |
| Referencias inmutables y mutables (`tests/correr_referencias.py`) | 169/169 pruebas · `&T`/`&mut T` en parámetros, anotaciones `let` y argumentos; ABI oculta `__refret_<fn>` con copia de entrada/salida para `&mut`; reglas mínimas de préstamo, NLL (préstamos no léxicos) por último uso incluido en bloques y ramas y parámetros `mut x: T`; retorno de referencias con origen verificado (un único parámetro ref o `self`; `&mut` exige origen `&mut`; también en genéricas monomorfizadas), préstamos locales y en retorno, límites de agregados/campos y captura/parámetros ref en closures; positivos con diferencial C/LLVM/SSA+LLVM/SSA-opt+LLVM (incluidos los casos internos con `__rt_memoria_*` mediante `pruebas_internas`) y negativos |
| GPU/RT a IR (`tests/correr_gpu_ir.py`) | 37/37 pruebas · `gpu(cuda)`/`gpu(tensor)` a `gpu_map`/`gpu_matmul`, `gpu_nop`, `rt` válido a host y simbólico a `gpu_map rt`; verificador (IR110–IR113), efectos, SSA, optimizador, diferencial C/LLVM/SSA+LLVM, `gen_cuda.genera_cuda_desde_ir` y negativos semánticos |
| Buffering GPU fase 1 (`tests/correr_gpu_buffering.py`) | 48/48 pruebas · biblioteca CUDA con single/double/triple/adaptive (throughput/latency/stability, reeval con histeresis) compartida por banco y backend directo `gpu(cuda)` |
| Medición de buffering (`benchmarks/bench_buffering.py`) | 25 corridas en RTX 5070 y RTX 5060 Ti (SM 12.0): single/double/triple, 3 políticas adaptive + reeval, 60/144/240 Hz simulados, 0 errores de comprobación, fuga 0 bytes; revisión de cierre corrigió drift cronológico e histéresis de reeval; detalle en `docs/OMEGA_BUFFERING.md` |
| Gráficos Vulkan fase 2 inicial (`tests/correr_graphics_vulkan.py`) | 24/24 pruebas en la corrida del 01/01/2027: compilación de shaders, ventana/swapchain real, FIFO 60, ritmo 45, IMMEDIATE, entrada sintética, pérdida de foco con ventana ajena (0 teclas en la ventana ajena) y modo inválido; detalle en `docs/OMEGA_GRAPHICS.md` |
| Verificador AST (`tests/correr_verificador_ast.py`) | 17/17 pruebas · nodos, atributos, spans, ciclos y JSON |
| Fuzzing y propiedades (`tests/correr_fuzz.py`) | 29/29 pruebas · 108 programas `.gen` de `tests/programas`, 2×320 entradas de frontend, 500 mutaciones de IR, 13 casos generados, 16 programas para el fuzzer diferencial C/LLVM/SSA/SSA-opt (SSA crudo vs SSA-opt) y 8 negativos con enums/match y no regresión de optimización con efectos en C/SSA |
| Fuzzing del verificador (`tests/correr_fuzz_verificador.py`) | 400 casos OK |
| Tipos comunes (`tests/correr_tipos_comun.py`) | 32/32 pruebas · mapas, helpers i32, payloads `fn` y reexportaciones |
| Tipos IR (`tests/correr_tipos_ir.py`) | 10/10 pruebas · golden IR/C/LLVM 84/84 |
| Span del AST (`tests/correr_span.py`) | OK · 10 nodos revisados, posiciones exactas |
| Carencias (`tests/correr_carencias.py`) | 15/15 OK · 0 pendientes |
| Medición gráfica (`benchmarks/bench_graphics.py`) | 5 corridas en RTX 5070: FIFO 60 Hz fijo (171/174 intervalos cerca del refresco), VRR no activo (`fixed_refresh`), IMMEDIATE/MAILBOX sin bloqueo de host (3.672/4.176 FPS) pero sin marcas por frame por coalescencia, entrada sintética FIFO 60 ~49 ms entrada->presentación (120/120 eventos); CSV/JSON en `benchmarks/resultados_omega/graphics_*` |
| Benchmark de ejecución (`benchmarks/bench_ejecucion.py`) | 25/12/2026: 2 workloads × 4 vías (C, LLVM, SSA+LLVM y SSA+LLVM optimizada): misma salida validada; 2M iteraciones, `-O2`, 3 ejecuciones cronometradas; medición en `BENCHMARKS_BASELINE.md` §7 |
| Optimización SSA medida (`benchmarks/bench_compilador.py`) | 25/12/2026: 85 válidos, 949 líneas; SSA+LLVM 179,3 ms vs SSA+LLVM optimizada 334,2 ms (mediana de 3); el pase añade ~154,9 ms; detalles en `BENCHMARKS_BASELINE.md` §7 |
| Pases SSA (`tests/correr_pases_ssa.py`) | 29/29 pruebas · 0 fallos · SCCP (lattice UNDEF/CONST/OVER, plegado de `brfalse` a `jump`, eliminación de bloques inalcanzables, `phi` constantes y limpieza de predecesores muertos también con literales), propagación de alias y `phi` con constantes equivalentes en temporales distintos, CSE/GVN con árbol dominador, conservación de llamadas/efectos en ramas constantes muertas, integración en `optimiza_ssa` y corpus real |
| Pases SSA medidos (`benchmarks/bench_optimizador_ssa.py`) | 25/12/2026: 84 programas · SSA 1387 → 1164 líneas (-16,1%), bloques 168 → 143 (-14,9%), `phi` 39 → 26 (-33,3%), `brfalse` 62 → 41 (-33,9%), llamadas 86 → 63 (-26,7%), LLVM 47.441 → 47.189 líneas (-0,5%), 56/84 programas con menos líneas SSA; SCCP 1387 → 1356 líneas y 62 → 50 `brfalse`, CSE 80 `alias`; `optimiza_ssa` mediana 363,73 ms, SCCP 28,07 ms, CSE 13,89 ms; detalles en `BENCHMARKS_BASELINE.md` §8 |

Los tests de error incluyen los casos de `fn` como valor (`error_fn_*`),
índices constantes fuera de rango (`error_array_indice_fuera.gen`), `break`/
`continue` fuera de bucle y `return` incompatible con el retorno. Los casos nuevos
de constantes, división/resto y pánico runtime están en el runner dedicado
`tests/correr_constantes.py` (sin cambiar el número de `.gen`).

Las regresiones cubren diagnósticos IR040, IR043, IR084, IR087 a IR104 y los
casos límite corregidos de CFG, SSA, LLVM y verificación de límites de arrays.
La reserva de temporales `tN` en el verificador es por función: un parámetro,
slot o función `tN` de otra función no bloquea un `%tN` local; IR043/IR044 se
comprueban dentro de cada función y hay regresiones para ambos lados.

## Implementado y probado

- Lexer, parser y AST JSON.
- Tipos: `i32`, `f32`, `f64`, `bool`, `str`, `void`, structs y arrays de tamaño fijo (`[T; N]`); arrays abiertos (`[T]`) en parámetros y retorno de funciones y métodos, especializados por longitud en cada llamada.
- Tipos estrictos: sin mezcla implícita entre tipos numéricos; casts explícitos `as`;
  literales `f64` con sufijo (`2.5f64`); anotaciones `let x: tipo = ...`.
- Variables `let`/`mut`, asignación y operadores compuestos.
- Funciones (bloque y forma corta), `if`/`else`, `while`, `for a..b`, `break`, `continue`,
  `return`, `assert`, `panic`, `match` sobre `i32` y `_`.
- Control de flujo validado: `break`/`continue` fuera de bucle y `return`
  incompatible con el tipo de retorno se rechazan en semántica.
- Structs, métodos con `impl`, campos, arrays, `println` con formato `{}`, `lee` y `argv(i)`.
- Arrays reales `[T; N]` y `[T]` abierto: literales con longitud inferida, anotaciones `let` fijas o abiertas (adoptan la longitud del valor), copia por valor, arrays anidados, campos de struct/enum, `Option`/`Result`, referencias `&T`/`&mut T`, métodos `impl` (incluidos `impl` genéricos), retornos inferidos desde índices/campos/llamadas y callbacks `fn([T]) -> [R]`. Se rechazan arrays abiertos en campos de struct/enum, parámetros de lambda, retornos con longitudes mixtas y `main` que devuelva array. Pruebas en `tests/correr_arrays.py` (24/24) y `tests/correr_genericos.py` (arrays abiertos genéricos).
- Módulos locales: `use modulo::nombre;` carga `modulo.gen` del mismo directorio (con detección de ciclos). En Stage1, Fase 1: `stage1/cargador_modulos.gen` resuelve el grafo (rutas locales, `rutas_extra`, `std::`, ciclos `SYN002` y diamantes únicos) con paridad 7/7 en `stage1/paridad_modulos.py`; faltan espacios de nombres, enlazado e integración con parser/semántica/IR/CLI.
- Lambdas sin captura (`|x: i32| ...`) desugarizadas a funciones.
- Funciones como valor en parámetros y variables locales: paso de funciones con
  nombre como argumento, `let`/`mut f = funcion`, llamadas indirectas `f(...)` y
  firmas explícitas `fn(args) -> ret`; las firmas sin anotar se infieren desde
  llamadas directas con argumento identificador.
- Seguridad de límites de arrays:
  - rechazo en compilación de índices constantes fuera de rango;
  - pánico en ejecución en C y LLVM/SSA para índices dinámicos, con salida
    `PANIC: indice fuera de limites` y código de salida 1;
  - verificador con IR094 (`setindex` literal fuera de rango) e IR095
    (`getindex` literal o constante derivada fuera de rango).
- Memoria mutable indexada y ownership mínimo:
  - asignación a elementos y campos anidados (`a[i] = v`, `p.x = v`,
    `a[i].x = v`, `c.valor[i] = v`) con operadores compuestos; la IR baja a
    `setindex`/`setfield` dinámicos y slots ocultos para cadenas anidadas;
  - la raíz debe ser una variable `mut`; se rechazan variables inmutables,
    parámetros sin `mut`, variables de bucle y destinos temporales (`f().x = 1`);
  - parámetros `mut x: T` (y `mut (a, b): (T1, T2)`) son mutables dentro de la
    función y se pasan por valor, sin cambiar la variable del llamador; se
    admiten en funciones, métodos y funciones genéricas;
  - índices constantes fuera de rango rechazados en semántica; índices
    dinámicos comprobados en C/LLVM/SSA con `PANIC: indice fuera de limites`;
  - arrays y structs se copian por valor: dos variables `mut` no comparten
    almacenamiento, por lo que no hay alias mutables; las referencias
    `&T`/`&mut T` tienen reglas propias en la sección siguiente;
  - COPY/MOVE: son Copy los escalares, las referencias, `fn` sin captura (fuera
    de parámetros) y los agregados solo de Copy sin `fn`; son Move `String`,
    `Buffer`, `Vec<T>`, closures con captura, structs con referencias, agregados
    con Move/referencias y agregados con `fn` (pueden guardar closures). Los
    parámetros `fn` se tratan como Move en el cuerpo de la función. Mover
    invalida el origen (`uso despues de mover`), también al mover un campo o
    elemento o al pasar el contenedor; `liberar`/`libre`/`free` consume, no se
    mueve una variable prestada, `clonar`/`clone` copia explícitamente y mover
    un struct con referencias transfiere sus préstamos; detalles y límites en
    la sección «Limitaciones actuales: préstamos en retorno, COPY/MOVE y golden
    de tipos IR».
- Referencias inmutables y mutables (`&T`/`&mut T`):
  - sintaxis de tipo `&T` y `&mut T` en parámetros, anotaciones `let` y
    argumentos `f(&x)`, `f(&mut x)`, `f(r)`/`f(m)` (también campos, índices y
    métodos); la mutabilidad es explícita y coincide con la anotación;
  - los parámetros ref sin retorno de referencia se bajan por valor; una
    función con parámetros `&mut` y retorno normal devuelve un struct oculto
    `__refret_<fn>` con el retorno original y el valor final de cada parámetro
    `&mut`, y cada llamada hace copia de entrada y copia de salida en el
    destino; si la función devuelve `&T`/`&mut T`, la IR usa `ref__T` (C `T*`,
    LLVM `ptr`);
  - prestamos locales y en llamadas: `&mut` es exclusivo, múltiples `&` sobre
    la misma variable están permitidos, se rechazan conflictos entre
    argumentos de una misma llamada (`f(&mut x, &x)`, `f(&mut x, x)`, dos
    `&mut x`) y los prestamos temporales de una llamada se liberan al terminar;
  - retorno de referencias: una función o método puede devolver `&T`/`&mut T`
    con origen verificado. En funciones libres el origen es el único parámetro
    ref; en métodos es `self` (`&self`/`&mut self`). Se prueban retorno del
    parámetro, campos del parámetro o de `self` (`&p.x`, `&self.x`),
    anotaciones `let r: &T` y métodos con `&mut self`; devolver una referencia
    local o de otro origen se rechaza, `&mut` exige origen `&mut` y, en el
    llamador, el préstamo devuelto sigue activo (no se puede leer ni mutar la
    variable prestada mientras la referencia se use);
  - lifetimes verificables: se rechazan referencias en campos de struct/enum,
    arrays/tipos compuestos y parámetros `fn`, retorno de structs con
    referencias, captura o parámetros ref en closures, préstamos de préstamos,
    referencias a referencias, modificación a través de `&T`, ocultar una
    variable prestada y prestar variables capturadas;
  - NLL (préstamos no léxicos) por último uso: un préstamo local caduca cuando su variable ya no se
    usa en las sentencias restantes del bloque ni en los bloques o ramas
    anidados que siguen; un préstamo usado después de una escritura o de otro
    préstamo sigue activo y provoca conflicto;
  - límites: sin lifetimes nominales ni sintaxis de parámetros de lifetime;
    en funciones libres no se puede elegir el origen entre varios parámetros
    ref (se rechaza como lifetime no verificable) y en métodos el origen es
    `self`; no hay borrow checker completo tipo Rust. Los préstamos locales
    `let` pueden apuntar a una variable local o a campos/índices suyos (no a
    temporales ni a otras referencias); `let mut r = &x` no se acepta (un
    préstamo no se declara `mut`), y las escrituras sobre el préstamo mutable
    (`m[i] = ...`) se resuelven a la raíz; los efectos registran esa escritura
    en la raíz y no crean una rama compartida falsa en bucles.
- Seguridad aritmética de constantes y división:
  - semántica: evaluador i32 (índices, `+ - * / %`, negación, desplazamientos
    y casts constantes) que rechaza división/resto por cero, `INT_MIN / -1`,
    `INT_MIN % -1`, overflow constante, desplazamientos fuera de `0..31`,
    casts constantes inválidos y `/=`/`%=` con divisor constante cero;
  - verificador: IR101 (división/resto por cero constante), IR102 (overflow de
    división/resto constante), IR103 (overflow aritmético constante) e IR104
    (desplazamiento constante fuera de 0..31) en IR normal;
  - ejecución C/LLVM/SSA: pánico con código 1 antes de `/`, `%`, `+`, `-`, `*` y
    la negación para divisor cero, `INT_MIN / -1`, overflow aritmético y
    negación de `INT_MIN`, con mensajes `PANIC: division por cero`, `PANIC:
    modulo por cero`, `PANIC: desbordamiento en division`, `PANIC: desbordamiento
    en modulo`, `PANIC: desbordamiento en suma`, `PANIC: desbordamiento en resta`,
    `PANIC: desbordamiento en multiplicacion` o `PANIC: desbordamiento en
    negacion`; y para `<<`/`>>`, pánico     `PANIC: desplazamiento fuera de rango`
    con contador fuera de 0..31 y resultados coherentes en los bordes 0 y 31;
    en C `<<` usa desplazamiento sobre `uint32_t` (envolvente, sin UB) y `>>`
    usa desplazamiento aritmético explícito, con pruebas de desbordamiento de
    `<<` y de `>>` con negativos idénticas en C, LLVM y SSA+LLVM;
  - casts flotante→i32: en constantes se rechazan NaN, infinito y fuera de
    rango (`cast constante NaN a i32`, `cast constante infinito a i32`,
    `cast constante fuera de rango i32`), y en ejecución C/LLVM/SSA se lanza
    `PANIC: cast a i32 con NaN`, `PANIC: cast a i32 con infinito` o
    `PANIC: cast a i32 fuera de rango`.
- Monomorfización real de funciones y métodos genéricos por llamada: `id<T>`, `suma<T>`, métodos en `impl`, `impl Trait for Tipo` y métodos en `impl` de enums genéricos (`impl Caja<T> { ... }`, `impl Resultado<T, E> { ... }`), métodos de trait con cuerpo por defecto, varios parámetros de tipo, retorno inferido en forma corta, cuerpos en bloque y parámetros `fn(T) -> T`; la IR y los backends reciben solo tipos concretos (sin `$T`/`T`). Se rechazan usar una función o método genérico como valor, métodos genéricos sin `self`, traits genéricos de tipo e impls con métodos faltantes, extra o de firma incompatible.
- `Option<T>` y `Result<T, E>` con constructores `Some`/`None`/`Ok`/`Err`; `match` con patrones de variante (`Some(v)`, `None`, `Ok(v)`, `Err(e)`), comodín `_`, rechazo de patrones duplicados, de otra variante o de ramas posteriores al comodín y comprobación de exhaustividad; y propagación temprana con `?` en Option y Result (incluida la expresión `Some(f()?)` y el interior de bucles). Las especializaciones de funciones, métodos y traits genéricos aceptan Option/Result como tipos concretos. La representación en IR son structs cerrados `Option__<T>` y `Result__<T>__<E>` con etiqueta `tag` y campos `valor`/`error`; no hay `null`.
- Enums generales definidos por el usuario (`enum Nombre { ... }`), incluidos enums genéricos monomorfizados (`enum Resultado<T, E> { ... }`), con variantes unitarias, de tupla y de struct; construcción cualificada `Enum::Variante`, `Enum::Variante(...)`, `Enum::Variante { campo: valor }` y `Enum<tipos>::Variante`; inferencia de argumentos de tipo desde el contexto o los valores; `match` exhaustivo con patrones `Enum::Variante`, bindings posicionales o por campo, comodín `_`, rechazo de variantes/campos desconocidos, duplicados, aridad incorrecta, patrones de otro enum y recursión sin indirección. Admiten métodos en `impl Caja<T> { ... }` y `impl Resultado<T, E> { ... }` monomorfizados por cada instancia concreta, con `self` del tipo genérico, métodos con genéricos propios y llamadas encadenadas `self.metodo().otro()`; se rechazan `impl` sin los argumentos de tipo requeridos y parámetros genéricos duplicados, incluidos los propios del método. El `match` admite patrones de struct (`P { x: a, .. }`, `Caja { b, .. }`) y patrones de variantes de struct con `..`, además de campos posicionales o por nombre. En IR se bajan a un struct con `tag: i32` y un campo por variante/campo; funcionan anidados en structs genéricos, arrays, `Option` y funciones genéricas. La llamada a una función genérica sin argumentos que devuelve un enum genérico infiere sus parámetros desde el tipo esperado (`let c: Caja<i32> = vacia()`), con rechazo si no hay contexto o si entra en conflicto con los argumentos. Los patrones admiten subpatrones anidados recursivos (`E::Par((a, b), c)`, `P { q: Q { y }, .. }`, `Some((a, b))`, `Some(Caja::Con(x))`, `Res::OkT(Caja::Par(a, s))`), incluidas variantes de enum/Option/Result dentro de otros patrones; en IR las variantes anidadas refutables emiten comparaciones de `tag` que saltan a la rama siguiente. La cobertura exhaustiva es recursiva sobre enums, Option/Result, structs, tuplas y escalares; las variantes anidadas refutables se rechazan en `let`. Pruebas en `tests/correr_enums.py` (147/147).
- Tuplas como tipo `(T1, T2)` y literales `(a, b)`, con aridad fija, inferencia desde el contexto, parámetros/retornos, acceso a elementos con `t.0`, `t.1` (también encadenado y sobre temporales), asignación a elementos con `mut`, destructuring en `let (a, b) = t` (anidado, con `_`, `..`, anotación opcional y `mut`), destructuring de tuplas en parámetros de funciones y métodos `fn f((a, b): (T1, T2))` (anidado, con `_`, en expresiones y genéricos; rechaza patrones refutables, tipos no tupla, aridad incorrecta, duplicados y referencias), y `match` exhaustivo con patrones `(a, b)`, `(a, _)` y `..` (`(a, ..)`); también `..` en variantes de tupla (`E::Par(a, ..)`). Se bajan a structs internos monomorfizados `__tuplaN__...` con campos `_0.._n`, con plantilla generada bajo demanda para cualquier aridad, y funcionan en IR, C, LLVM y SSA. Pruebas positivas y negativas, incluidos bordes de temporales, shadowing, `..` solo, patrones anidados de variantes y exhaustividad, destructuring en parámetros de funciones/métodos y temporales IR/C/LLVM sin colisión con locales `t1`/`t2`/`t16`/`t17` y `g1`/`fc1`/`__gen_call1`, en `tests/correr_enums.py` (147/147).
- Traits/impl con resolución estática y validación de contrato; faltan traits genéricos de tipo, despacho dinámico, associated types y const generics.
- Structs genéricos definidos por el usuario con monomorfización por argumentos
  de tipo y nombres canónicos en IR (`Caja__i32`, `Par__i32__f64`,
  `Caja__Option__i32`); layouts en C/LLVM y rechazo de recursión sin
  indirección. Pruebas en `tests/correr_genericos.py` (119/119).
- Análisis estático de efectos, alias por raíz y seguridad de bucles paralelos
  en `src/semantica/gen_efectos.py`: pureza, IO, entorno, pánico, GPU,
  llamadas directas/indirectas, lecturas/escrituras y motivos para rechazar
  paralelización; API JSON y CLI, con 69 pruebas. Los `while` se rechazan
  siempre; los `for` se rechazan por límites con efectos, IO, entorno, pánico
  explícito, GPU, salidas tempranas, escrituras compartidas, reducciones o
  llamadas impuras/desconocidas/indirectas. El pánico aritmético incluye las
  operaciones enteras, desplazamientos `<<`/`>>`, casts y asignaciones
  compuestas. El optimizador consume esta información en la DCE de slots y
  SSA para retirar llamadas directas no usadas a funciones puras, sin
  escrituras y sin pánico aritmético potencial, incluidas las llamadas
  encadenadas, conservando las operaciones aritméticas con pánico potencial.
  El verificador acepta `efectos` y contrasta el cierre transitivo de IO,
  entorno, pánico, llamada indirecta, GPU, memoria, pánico aritmético (solo
  no previsto) y pureza (IR108/IR109) en funciones presentes en ambos lados;
  `panico_indice`, `bucle_while`, `escrituras` y `retorno_temprano` no se
  contrastan y solo guían la DCE. El pipeline la calcula desde el AST en `gen_c`, `genesis_build`,
  `gen_llvm_pipeline`, `gen_cli`, `diagnostico` y el agente, y `optimiza_ssa`
  verifica la SSA resultante con efectos. No implementa hilos ni paralelismo
  todavía.
- Verificador estructural del AST y AST JSON recursivo en
  `src/parser/gen_verificador_ast.py`: kinds, atributos, spans, ciclos y JSON;
  corrige la serialización de tuplas con nodos (antes fallaba en 10 de los 83
  `.gen`). Pruebas en `tests/correr_verificador_ast.py` (17/17).
- Fuzzing determinista del frontend/IR y programas generados con intérprete
  de referencia y ejecución diferencial C/C-opt/LLVM/SSA en
  `tests/correr_fuzz.py` (29/29, semilla 20261223), con optimización con
efectos que conserva la salida y el pánico y retiene las llamadas con efecto.
- Mapas y helpers de tipos unificados en `src/ir/gen_tipos_ir.py`:
  primitivos/escalares, `TIPO_C`, `TIPO_LLVM` (con tipos GPU/cuantización),
  representación canónica, nombres IR, mangle/claves, arrays `array__...`
  (con formato heredado `array:` solo en el verificador) y helpers i32; los
  módulos previos conservan sus reexportaciones y fallbacks. Pruebas en
  `tests/correr_tipos_comun.py` (32/32) y golden de IR/C/LLVM para los 84
  programas válidos en `tests/correr_tipos_ir.py` (10 pruebas; golden IR/C/LLVM 84/84 actualizado).
  Procedimiento reproducible para comparar o regenerar `tests/golden_tipos_ir.json` y revisar el diff antes de actualizarlo:
  1. Comparar sin escribir: `PYTHONDONTWRITEBYTECODE=1 python tests/correr_tipos_ir.py --comparar-golden` (lista programa/artefacto con longitud y SHA-256 cambiados; sale con 1 si hay diferencias).
  2. Generar candidato y diff: `PYTHONDONTWRITEBYTECODE=1 python tests/correr_tipos_ir.py --regenerar-golden` (escribe `tests/golden_tipos_ir.nuevo.json` y muestra el diff unificado; no modifica el golden).
  3. Revisar el diff: salida impresa, `PYTHONDONTWRITEBYTECODE=1 python tests/correr_tipos_ir.py --revisar-golden` o `git diff --no-index -- tests/golden_tipos_ir.json tests/golden_tipos_ir.nuevo.json`.
  4. Aplicar lo revisado: `PYTHONDONTWRITEBYTECODE=1 python tests/correr_tipos_ir.py --aplicar-golden` (rechaza el candidato si no coincide con la generación actual; reemplaza el golden y borra el candidato). Si no se aplica, borrar `tests/golden_tipos_ir.nuevo.json`.
  5. Confirmar: `PYTHONDONTWRITEBYTECODE=1 python tests/correr_tipos_ir.py` (sin fallos y golden actualizado).

## Limitaciones actuales: préstamos en retorno, COPY/MOVE y golden de tipos IR

- **Préstamos en retorno**: una función o método puede devolver `&T` o `&mut T` con origen verificado. En funciones libres el origen es el único parámetro ref; en métodos es `self` (`&self` o `&mut self`). Se admiten retorno del parámetro, campos del parámetro o de `self` (`&p.x`, `&self.x`), anotaciones `let r: &T` y métodos con `&mut self`; devolver una referencia local o de otro origen se rechaza, `&mut` exige origen `&mut`, y en el llamador el préstamo devuelto sigue activo (no se puede leer ni mutar la variable prestada mientras la referencia se use). También se admite en funciones genéricas monomorfizadas (`fn id<T>(x: &T) -> &T`). La IR/C/LLVM usan `ref__T` para funciones que devuelven referencia y mantienen la ABI oculta `__refret_<fn>` para `&mut` sin retorno ref. Pruebas en `tests/correr_referencias.py` (169/169; positivos en C/LLVM/SSA+LLVM/SSA-opt+LLVM, incluidos los casos internos con `__rt_memoria_*` vía `pruebas_internas`).
  - Límites: sin lifetimes nominales ni sintaxis de parámetros de lifetime; en funciones libres no se puede elegir origen entre varios parámetros ref (se rechaza como lifetime no verificable); no se devuelven structs con referencias, referencias en campos/agregados/arrays/`fn` ni capturadas en closures; no hay borrow checker completo tipo Rust. Los préstamos locales `let` pueden apuntar a una variable local o a campos/índices suyos (no a temporales ni a otras referencias). La IR usa `ref__T` (C `T*`, LLVM `ptr`) en funciones que devuelven referencia; las funciones con `&mut` y retorno normal mantienen la ABI oculta `__refret_<fn>` con copia de entrada/salida.
- **COPY/MOVE**: son Copy los escalares (`i32`, `f32`, `f64`, `bool`, `str`, `void`), las referencias, `fn` sin captura (fuera de parámetros) y los structs/arrays/`Option`/`Result`/tuplas compuestos solo de Copy sin `fn`; se copian por valor. Son Move `String`, `Buffer`, `Vec<T>`, closures con captura, structs con referencias, agregados que contienen un tipo Move o referencias y agregados que contienen `fn` (pueden guardar closures). El MOVE de closures con captura cubre `let`, asignación, retorno, paso por parámetro, campos de struct y arrays: mover el campo/literal `fn`, el array o el struct contenedor invalida la variable raíz (`uso despues de mover`); un parámetro `fn` es Move en el cuerpo de la función y un `fn` sin captura sigue siendo Copy en el llamador. `liberar`/`libre`/`free` consume el valor y rechaza uso posterior o doble liberación; no se puede mover una variable con préstamo activo; `clonar`/`clone` es la copia explícita de `String`/`Buffer`/`Vec`; mover un struct con referencias transfiere sus préstamos al nuevo dueño.
  - Límites: el movimiento se registra por variable raíz (mover un campo o elemento afecta a toda la variable); el análisis de ramas y bucles es conservador (si una rama mueve, la variable queda movida tras el `if`/`match`; mover dentro de un bucle sin reinicializar antes de cada uso se rechaza); no hay RAII/destructores generales ni GC.
- **Golden de tipos IR**: `tests/correr_tipos_ir.py` compara SHA-256 y longitud de IR, C y LLVM de los 84 programas válidos con `main` (excluye `lib.gen` y los 23 programas de error) contra `tests/golden_tipos_ir.json`; el golden está actualizado y la comparación queda 84/84. Procedimiento reproducible: `--comparar-golden` (diff sin escribir y sale con 1 si hay diferencias), `--regenerar-golden` (escribe `tests/golden_tipos_ir.nuevo.json` y muestra el diff), `--revisar-golden`, `--aplicar-golden` (rechaza un candidato obsoleto) y ejecución normal para confirmar sin fallos.
  - Límites: el golden cubre solo la salida base IR/C/LLVM de programas válidos con `main`; no cubre SSA/SSA-opt, diagnósticos de error ni ejecución (los cubren otras suites), y guarda huellas y longitudes, no el texto completo.

## Limitaciones actuales de Option/Result y ?

- `None`, `Ok` y `Err` necesitan un tipo esperado (anotación `let`, retorno, parámetro o argumento); `Some` infiere el tipo de su payload.
- `?` exige que la función devuelva la misma familia (`Option` con `Option`; `Result` con `Result`) y, en `Result`, el mismo tipo de error. No hay conversión automática entre tipos de error ni entre Option y Result.
- No hay métodos `unwrap`/`expect` ni operador alternativo; el desempaquetado se hace con `match`.
- `None` usado directamente como argumento de una función o método genérico no infiere el parámetro de tipo; hay que pasar una variable anotada (`let x: Option<T> = None;`).
- `Option`/`Result` no admiten `void` como payload; los tipos `fn` sí están soportados (`Option<fn(i32) -> i32>` y `Result<fn(i32) -> i32, E>`). Los structs, los tipos anidados (`Option<Result<T, E>>`) y los genéricos con tipos inferibles están soportados.
- Los patrones de structs, tuplas, variantes de enum y payloads de `Option`/`Result` se pueden anidar de forma recursiva; las variantes anidadas refutables se validan y se comprueban en ejecución con salto a la rama siguiente del `match`.
- Los enums de usuario admiten genéricos y patrones exhaustivos de structs, variantes y tuplas con `..`, incluidos subpatrones anidados de structs, tuplas y variantes; sus variantes se construyen y se hacen coincidir con nombre cualificado (`Enum::Variante`). No hay acceso directo a campos de variante; los elementos de tupla sí se leen y escriben con `t.0` y se pueden desestructurar con `let (a, b) = t` o en parámetros con `fn f((a, b): (i32, i32))`.
- IR tipada de tres direcciones (`gen_ir.py`).
- Verificador de invariantes (`gen_verificador.py`): slots, definición única,
  tipos, dominancia, saltos, terminadores, llamadas, `firma_fn` en llamadas
  indirectas, reglas SSA estrictas (IR105 `slot` prohibido, IR106 `store`
  prohibido, IR107 `setfield`/`setindex` sin destino, IR078 `load` prohibido,
  `zero` y dominancia de bases/índices SSA) y contraste opcional de efectos
  (IR108/IR109) contra `gen_efectos`.
- CFG, dominadores, `idom`, fronteras de dominancia (`gen_cfg.py`).
- SSA completa de valores con nodos `phi` por renombrado en el árbol dominador (`gen_ssa.py`); promueve todos los slots: escalares, structs, arrays y `fn`. Usa `zero` para valores sin inicializar, `setfield`/`setindex` funcionales con destino, `getfield`/`getindex` sobre valores SSA, `phi P`/`phi array__...`/`phi fn`, y llamadas indirectas `call %valor(...)` con `firma_fn`. No quedan `slot`/`store`/`load` en la IR SSA.
- Optimizador (`gen_opt.py`): plegado de constantes enteras con división/resto
  truncados hacia cero (no pliega división por cero, `INT_MIN / -1` ni
  resultados fuera de i32); DCE conserva `lee`, `getindex`, `println`, `printf`
  y las llamadas con efectos; con el resultado opcional de `analiza_efectos`
  retira llamadas directas no usadas a funciones puras sin escrituras, sin
  pánico aritmético potencial y sin llamadas encadenadas con efectos, conserva
  llamadas impuras, con escrituras, con pánico o recursivas y mantiene las
  operaciones aritméticas muertas que pueden lanzar pánico; propagación de
  copias y promoción de parámetros conservadoras (corta en
  etiquetas/terminadores/llamadas, no toca slots `fn`).
- Optimizador SSA (`gen_opt_ssa.py`): SCCP con plegado de ramas/bloques
  muertos y CSE/GVN dominador (`gen_pases_ssa.py`), plegado, alias, IA
  verificada, mini e-graph, inlining y DCE; con `efectos` la DCE usa funciones descartables y
  conserva la aritmética con pánico potencial (propio o por llamada directa),
  actualiza `firma_fn` al propagar alias, elimina `firma_fn` huérfanos y
  verifica la SSA resultante con el verificador y efectos (IR108/IR109).
- Revisión de la Etapa 2 (23/12/2026): el análisis de efectos suma el cuerpo
  de un bloque `rt` válido (IO, pánico aritmético y llamadas del host) sin
  afectar los bloques `gpu` opacos; el verificador limita el `+ 1` sintético a
  funciones con `for` y comprueba la dominancia del índice dinámico de
  `setindex`; la semántica rechaza `%=` sobre flotantes y operadores compuestos
  sobre tipos no numéricos antes de bajar a IR; la propagación de alias e
  inlining SSA no sustituyen `%tN` dentro de cadenas y la DCE SSA analiza
  temporales por función. Se simplificaron la pureza del verificador y los
  helpers/constantes compartidos del optimizador. Pruebas actuales: memoria 86/86,
  optimizador 76/76, verificador 85/85 + 45 negativos + 5 regresiones CFG + 10 de efectos + 4 temporales.
  Revisión de integración en optimizador y pipeline: se conservan llamadas con
  `while` o índice potencial, la negación con pánico y las escrituras
  funcionales; se validan efectos en LLVM sin SSA, `gen_cli profile`,
  `gen_mcp` y `gen_runtime`; se simplificaron `_prepara`, la optimización MCP y
  las importaciones de `gen_opt_ssa`.
- Backend C y backend LLVM con f32/f64, casts, structs/arrays tipados, `printf`
  y nodos `phi`; ambos usan comprobación de límites en `getindex`. `assert`
  fallido imprime `ASSERT FALLIDO` y sale con código 1 en C, LLVM y SSA
  (regresión negativa en LLVM y SSA).
- Biblioteca CUDA de buffering CPU-GPU (`src/backends/cuda/genesis_pipeline.hpp`):
  1, 2 o 3 slots de buffers, un stream y eventos por slot, pinned memory,
  pool fijo, comprobación de resultados y cambio de modo en punto seguro.
  Se usa en el backend directo de `gpu(cuda)` a través de `gen_cuda.py` y
  `genesis_build.py` (modo binario `a op b`; opciones `--mode`, `--frames`,
  `--warmup`; con `--mode adaptive`, `--policy`, `--probe-rounds`,
  `--probe-frames`, `--exploit`, `--reeval` y `--hysteresis`),
  con pruebas en `tests/correr_gpu_buffering.py` (48/48) y medición en
  `benchmarks/bench_gpu_buffering.py`.
- Pipeline GPU/RT en IR (`src/ir/gen_gpu_ir.py`): `gpu(cuda)` y `gpu(tensor)`
  se validan en semántica y bajan a `gpu_map cuda, c, a, b, N, op`,
  `gpu_matmul tensor, c, a, b, 512` o `gpu_nop`; `rt { }` válido se baja a
  host y el `rt` simbólico histórico a `gpu_map rt`. El verificador valida
  sintaxis/campos (IR110–IR113), efectos marca `gpu`, y SSA/optimizador
  preservan las ops; C/LLVM las emiten como comentario no-op.
  `genesis_build.py` pasa por IR y `gen_cuda.genera_cuda_desde_ir` genera el
  `.cu` (plantilla de buffering o `wmma`). Pruebas en
  `tests/correr_gpu_ir.py` (37/37). No es todavía un motor de renderizado ni
  ejecuta kernels en las suites de CPU; ver `docs/OMEGA_BUFFERING.md`.
- Backend gráfico Vulkan independiente (fase 2 inicial,
  `src/backends/vulkan/genesis_vulkan.hpp`): ventana Win32 propia, swapchain con
  FIFO/MAILBOX/IMMEDIATE, dynamic rendering, shaders SPIR-V para un triángulo,
  `VK_EXT_present_timing`/`VK_KHR_present_id2`, timestamps calibrados a QPC y
  entrada sintética `SendInput`. Mide V-Sync FIFO, clasifica VRR
  (`fixed_refresh` en la salida actual; no activo), prueba IMMEDIATE/MAILBOX sin
  afirmar tearing visible y mide latencia de entrada sintética. No está integrado
  en el lenguaje ni es un motor; límites en `docs/OMEGA_GRAPHICS.md`.

## Closures y valores `fn` completos

- Lambdas con cuerpo de expresión o bloque, sin captura o con captura por valor de variables locales (escalares, structs, arrays, `fn` y otras closures); el entorno se copia al crear la closure y la mutación posterior de la variable original no le afecta.
- Captura mutable por referencia: si algún closure asigna a una variable local `mut` capturada, la declaración se marca como celda en heap y las closures que la capturan guardan el puntero a la celda; las mutaciones se comparten entre closures y con el ámbito original, y la celda sobrevive si el closure escapa. Ir usa `alloc`/`deref`/`deref_store`/`ref_field`/`ref_index` con tipo interno `ref__T`; C baja a `calloc` y punteros, LLVM a `calloc` y `ptr`, y SSA mantiene las operaciones sobre valores. Mutar una captura no mutable se rechaza en semántica (`no se puede mutar una variable capturada inmutable`). Capturar una variable `mut` y mutarla después fuera de la lambda es válido.
- Las closures se pueden pasar como argumento, devolver desde funciones, guardar en variables `let`/`mut`, campos de struct/enum, arrays, `Option`/`Result`, capturar por otra closure y encadenar llamadas (`f(1)(2)`).
- Con captura son Move: se mueven en `let`, asignación, retorno, argumentos/parámetros, campos de struct y arrays; mover un campo o elemento `fn` o pasar un struct/array con `fn` invalida la variable raíz. Los structs/arrays/`Option`/`Result`/tuplas con `fn` son Move; un parámetro `fn` es Move dentro de la función y un `fn` sin captura sigue siendo Copy en el llamador. Pruebas en `tests/correr_memoria.py` (86/86, con diferencial C/LLVM/SSA/SSA-opt).
- Sin anotación, un parámetro `fn` infiere su firma desde llamadas directas cuyo argumento sea una función, variable `fn`, lambda o closure; si no hay llamada o llegan firmas distintas, da error. La anotación `fn(...) -> ...` fija la firma exacta.
- Una variable `mut` de tipo `fn` solo se puede reasignar a otra función o closure con la misma firma.
- En C y LLVM las closures son `{code, env}` con wrappers para funciones normales, thunks para lambdas capturadoras y entorno copiado. Los entornos y las celdas mutables usan un registro de asignaciones (`__gen_mem_alloc`): se liberan con `free` antes de volver de `main` y mediante `atexit` en pánicos o salidas tempranas. En SSA se promueven los valores `fn`: `make_closure`, `phi fn`, `firma_fn` y `call %valor(...)`; la limpieza también se genera en la ruta SSA+LLVM.
- El verificador comprueba `firma_fn` en llamadas indirectas (presencia, aridad y tipos) y valida duplicados, tipos y consistencia de firma con `global`/`store`/`make_closure`/`phi` (IR096–IR100).
- Limitaciones: los entornos y celdas de closure se liberan al terminar `main` o con `atexit`, no de forma determinista al salir de cada ámbito; no hay destructores ni GC. Las funciones y métodos genéricos se monomorfizan por tipos concretos y usar una función o método genérico como valor no está soportado todavía.

## Implementado en este ciclo (biblioteca estándar mínima)

- **Runtime de stdlib** (`src/ir/gen_stdlib_rt.py`): helpers `__rt_*` para
  buffers/strings mutables, vectores dinámicos y ficheros, con implementación C y
  LLVM IR y firmas compartidas por semántica, IR, verificador y backends. Se
  emite solo si la IR contiene `__rt_`.
- **Tipos integrados**: `String` y `Buffer` (`{ _ptr: str }`) y `Vec<T>`
  (`i32`/`str`/`f64`) con constructores `String::nuevo/desde`, `Buffer::nuevo/desde`,
  `Vec<T>::nuevo`, métodos y acceso/escritura indexada `v[i]` con `mut`. Se pueden
  sombrear con structs/enums del usuario; los antiguos usos de `Vec` como struct
  propio siguen funcionando.
- **Comparación de cadenas**: instrucción IR `streq` (C `strcmp == 0`, LLVM
  `@strcmp` + `icmp eq 0`), usada por `str == str` y `str != str`.
- **Módulos**: `std/string.gen`, `std/buffer.gen`, `std/vec.gen`,
  `std/map.gen` (`Mapa<K, V>` sobre `Vec<T>` con búsqueda lineal),
  `std/error.gen` (`Error` y códigos comunes) y `std/fs.gen` (`Result<T, Error>`
  para leer/escribir/anexar/existe/borrar).
- **Pruebas**: `tests/correr_stdlib.py` 52/52 y `tests/stdlib_basico.gen`; el
  golden de IR/C/LLVM de los 84 programas existentes está actualizado en
  `tests/correr_tipos_ir.py` (84/84).

## Implementado en este ciclo (pases SSA reales SCCP y CSE/GVN)

Fecha: 25/12/2026. Medición histórica Stage0 del 28/12/2026: 28 suites de CPU/CI en verde y 0 fuera de los conteos verdes; 32/32 suites en verde (ver `README.md`).

- `src/ir/gen_pases_ssa.py` (nuevo):
  - `sccp_ssa`/`propaga_constantes_ssa`: SCCP con lattice UNDEF/CONST/OVER
    sobre el CFG, propagación por `phi` solo en aristas ejecutables, plegado de
    `brfalse` constante a `jump`, eliminación de bloques inalcanzables,
    limpieza de entradas `phi` de predecesores muertos y colapso de `phi`
    constantes. Conserva llamadas y efectos (pánico/IO/entorno/GPU) de ramas
    constantes muertas para no divergir del análisis de efectos (IR108).
  - `cse_ssa`: CSE/GVN con árbol dominador (`gen_cfg`), expresiones
    conmutativas normalizadas, constantes/float/casts/getfield/streq y
    exclusión de alias/phi/llamadas/escrituras/lecturas; emite `%t = alias %prev`.
  - `resumen_ssa`: cuenta líneas, bloques, `phi`, alias, ramas, saltos,
    funciones y llamadas.
- `src/ir/gen_opt_ssa.py`: integra en cada vuelta
  `pliega_ssa` → `sccp_ssa` → `propaga_alias_ssa` → `cse_ssa` →
  `propaga_alias_ssa` → IA → e-graph → inline → DCE, con verificación final y
  efectos. Se mantiene la conservación de funciones no `void` sin `ret`
  estructural (`while true`).
- `tests/correr_pases_ssa.py` (nuevo): 29/29 pruebas de SCCP, CSE, integración,
  corpus real, API y conservación de llamada con pánico en rama constante.
- `benchmarks/bench_optimizador_ssa.py` (nuevo) y medición: ver
  `BENCHMARKS_BASELINE.md` §8; SSA pasa de 1387 a 1164 líneas (-16,1%) en
  84 programas, y `optimiza_ssa` tarda 363,73 ms de mediana (4,33 ms/programa).
  SCCP pre calcula una vez por funcion las mascaras de categorias de efecto
  alcanzables y reutiliza el CFG cuando ninguna rama cambia. Medición sintética
  en `BENCHMARKS_BASELINE.md` §8.5: 300 ramas constantes y efectos anidados,
  fase de máscaras 2,33 ms frente a 864,71 ms sin precálculo (~371,8 veces).
- `tests/correr_stdlib.py`: mensajes esperados de `Vec` actualizados a
  `usa i32, str, f64 o f32`; `tests/correr_gpu_ir.py` ajustado para usar `%`
  como operador no soportado (la `/` ya está soportada en GPU).

## Implementado en el ciclo anterior (integración de efectos en verificador y pases SSA)

Fecha: 23/12/2026 (sección histórica; medición histórica Stage0 del 28/12/2026: 28 suites de CPU/CI en verde y 0 fuera de los conteos verdes; 32/32 suites en verde; ver `README.md`).

- `gen_verificador.py`: `verificar_ir` y `exige_ir_valida` aceptan `efectos`
  opcional; calculan un resumen de efectos de la IR/SSA por función con cierre
  transitivo de llamadas y lo contrastan con el análisis del AST (IO, entorno,
  pánico, llamada indirecta, pánico aritmético y pureza). Nuevos diagnósticos
  IR108 (divergencia de efectos o pánico aritmético no previsto) e IR109
  (pureza divergente); sin `efectos` se conserva el comportamiento histórico.
- Pipeline: el verificador con efectos se usa en `gen_c`, `genesis_build`,
  `gen_llvm_pipeline`, `gen_cli`, `gen_ia_loop`, `diagnostico`, `gen_mcp` y
  `gen_agente`; `gen_runtime` valida la IR y `gen_cli profile` la IR original y
  optimizada. `emite_llvm` valida efectos también cuando no usa SSA.
- DCE con efectos: `gen_opt.elimina_muertos` y
  `gen_opt_ssa.elimina_muertos_ssa` conservan las operaciones aritméticas con
  pánico potencial (incluida la negación `-%t`); la DCE SSA retira solo llamadas
  directas descartables (pureza, escrituras, pánico, índice potencial, `while`
  y llamadas encadenadas) y `optimiza_ssa` verifica su salida con
  `exige_ir_valida(..., exigir_ssa=True, efectos=...)`. La DCE de slots conserva
  también `setfield`/`setindex`/`phi` con destino.
- `gen_efectos`: `panico_aritmetico` cubre también `<<`/`>>`, casts y
  asignaciones compuestas; `panico_indice` marca accesos indexados y
  `bucle_while` marca funciones con `while`. Se añadieron regresiones en
  `correr_efectos.py` (69/69), `correr_verificador.py` (85/85 + 45 negativos +
  5 CFG + 10 efectos + 4 temporales) y `correr_optimizador.py` (76/76, incluida la ejecución
  C/LLVM optimizada).
- Corrección asociada en SSA: `propaga_alias_ssa` actualiza `firma_fn` al
  resolver aliases y la DCE elimina `firma_fn` huérfanos; así la SSA optimizada
  de closures y valores `fn` sigue pasando el verificador estricto.

## Implementado en el último ciclo (agente programador, herramientas para agentes e IA verificada)

- **Ciclo completo del agente programador** (`src/tools/gen_agente.py`): el
  agente escribe o parte de un borrador GENESIS, compila con el pipeline real
  (`analiza_fuente`, optimizador y backends C/LLVM/SSA), ejecuta las pruebas
  contra el ejecutable generado (argumentos, código de salida, stdout, stderr
  y stdin), lee los diagnósticos o fallos y se corrige hasta que todas pasan o
  se agotan los intentos. El generador puede ser un modelo compatible con
  OpenAI (`generador_openai`, `--url`/`--modelo` o `GENESIS_LLM_URL`,
  `GENESIS_LLM_MODEL`, `GENESIS_LLM_API_KEY`); sin modelo aplica reparación
  local verificada con `gen_repair.repara`. Nunca declara éxito sin compilar y
  pasar todas las pruebas. Integrado en CLI (`agent`, alias `agente`) y MCP
  (`genesis_agent`).
- **API de lectura/escritura del AST** (`src/ast_api.py`): `carga_ast`,
  `ast_desde_json`, `ast_a_json`, `guarda_ast`, `recorre`, `busca`, `simbolos`
  con spans, `clona_ast`, `renombra_ast`, `sustituye_nodo`, `edita_ast`,
  `valida_ast` y resumen del AST. No es solo una salida JSON: lee, reconstruye
  `Nodo`, edita y valida el AST.
- **Reparación y refactorización verificada** (`src/tools/gen_repair.py`):
  candidatos para variable no declarada, retorno faltante, `match` no
  exhaustivo, punto y coma faltante y `mut`; cada candidato se aplica a una
  copia y solo se acepta si `analiza_fuente` no devuelve diagnósticos.
  Refactorización verificada para renombrar identificadores y anotar tipos de
  `let` literales.
- **Explicaciones de errores generadas y comprobadas** (`src/tools/gen_explica.py`):
  causa, sugerencia y ejemplo por diagnóstico; se recomprueba que el
  diagnóstico existe en el fuente (fase, código, línea y mensaje) y, si hay
  reparación, que el texto reparado queda sin diagnósticos.
- **Bucle IA verificado integrado** (`src/ir/gen_ia_loop.py` y
  `src/ir/ia_verificada.py`): la IA propone reglas; equivalencia exhaustiva y
  compilador (parser, tipos, IR y SSA) aceptan 6 y rechazan 3 con
  contraejemplo o motivo; las 3 aplicables se aplican por defecto dentro de
  `optimiza_ssa` y se informan en `profile` y en el MCP. `ia_verificada.py`
  ya no ejecuta código al importarse (tiene `main()`).
- **LSP completo** (`src/tools/gen_lsp.py`): diagnóstico y `publishDiagnostics`,
  hover con símbolo/tipo, autocompletado contextual, ir a definición,
  referencias con ámbito local, rename verificado, code actions quickfix
  verificado y formatear, y `prepareRename`.
- **MCP propio** (`src/tools/gen_mcp.py`): JSON-RPC 2.0 por stdio con
  `initialize`, `ping`, `tools/list` y `tools/call`; diez herramientas:
  `genesis_check`, `genesis_ast`, `genesis_ast_edit`, `genesis_format`,
  `genesis_repair`, `genesis_refactor`, `genesis_explain`, `genesis_optimize`,
  `genesis_ai_loop` y `genesis_agent`.
- **CLI** (`src/tools/gen_cli.py`): añade `explain`, `repair --write`,
  `refactor rename|anotar --write`, `ast [--guardar] [--formato]`, `agent`
  (`--tarea`, `--borrador`, `--prueba`, `--via`, `--salida`, `--json`), `mcp`
  y `emit ssa-opt`; `profile` informa las reglas IA aceptadas, rechazadas y
  aplicables.
- Medición histórica (28/12/2026): `tests/correr_agentes.py` 115/115; 28 suites de CPU/CI
  en verde (0 fuera de los conteos verdes; 32/32 en total; ver `README.md`). Las pruebas nuevas cubren el ciclo con generador
  guionizado (error de compilación -> prueba fallida -> programa correcto),
  varias pruebas con `argv`/`stdout`, reparación local sin modelo, límite de
  intentos, endpoint OpenAI local HTTP, MCP y CLI.

## Implementado en el ciclo anterior

- **Diagnósticos uniformes** (`src/diagnostico.py`): `analiza_fuente` ejecuta
  parser, AST, semántica, efectos, IR y verificador sin lanzar excepciones y
  devuelve diagnósticos con fase, código, ruta, línea, columna y mensaje;
  `gen_cli.py check --json` y el LSP consumen este formato.
- **MLIR escalar** (`src/ir/gen_mlir.py`): emite `module`, `func.func`, `arith`,
  `cf` y `func.call` para funciones escalares; rechaza con `ErrorMLIR` y línea
  lo que queda fuera del subconjunto. Medido sobre los 85 programas válidos:
  17 emiten MLIR y 68 fallan (sobre todo por `phi`, `argv`, `assert`, arrays,
  strings y tipos agregados). No hay `mlir-opt` ni `mlir-translate` en `PATH`
  ni en el directorio de LLVM del entorno, así que la verificación externa no se
  ejecutó.
- **Pipeline LLVM** (`src/compiler/gen_llvm_pipeline.py`): plegado y DCE textual
  de LLVM IR; `clang` 23.1.7 con `-O0..-O3` y `-g` cubre `.ll`, `.s`, `.o` y
  ejecutable. `opt`, `llc`, `llvm-as`, `llvm-config` están ausentes (`None`),
  así que las ramas opcionales de `opt`/`llc` no se ejecutan (`opt_llvm=false`,
  `llc=false`). LTO pasa `-flto -fuse-ld=lld` a clang y añade el `lld` de LLVM al `PATH` de
  compilación, por lo que enlaza y ejecuta correctamente; PGO `generate` compila, pero `use` falla sin `default.profdata`
  y no hay integración con `llvm-profdata`. `debug` solo lanza `gdb`/`lldb` si
  están en `PATH` (no están; `lldb.exe` existe en LLVM sin usarse).
- **Optimizador SSA** (`src/ir/gen_opt_ssa.py`): plegado i32/bool seguro, alias,
  DCE, inlining de funciones de un bloque y mini e-graph integrado (`x+0`, `x*1`,
  `x*0`, `x-0`). Verifica la IR SSA estricta resultante.
- **Módulos, `std` y paquetes**: `use std::math;`, `use std::io;`,
  `use std::string;`, `use std::buffer;`, `use std::vec;`, `use std::map;`,
  `use std::fs;` y `use std::error;` cargan sus módulos de `std/`; `gen_pkg.py`
  gestiona `genesis.json` con dependencias locales por ruta y `parsear_archivo`
  busca módulos en esas rutas.
- **CLI y herramientas** (`src/tools/gen_cli.py`, `gen_format.py`, `gen_lsp.py`):
  `check/build/run/emit/profile/fmt/lsp/pkg/cache/debug`; caché incremental de
  ejecutables LLVM, perfilado de fases, formateador consciente de cadenas y
  comentarios, LSP con `publishDiagnostics` en `didOpen`/`didChange`/`didSave`.
  `debug` lanza `gdb`/`lldb` si están en `PATH` (no están en `PATH`; `lldb.exe` existe en LLVM sin usarse).
- **`rt { }`**: el cuerpo válido se comprueba y se baja al bloque host; el
  bloque simbólico histórico de `rt_bloque.gen` se valida como kernel GPU `rt`
  y se baja a `gpu_map rt, ...` (IR verificable y diferencial C/LLVM/SSA).

## Dónde pierde GENESIS (sin adornos)

GENESIS no sustituye hoy a Rust ni a C, y hay que decirlo claro:

- El borrow checker aún no es completo.
- El compilador está escrito en Python y no se auto-compila.
- El ecosistema es cero.
- 108 programas de prueba no son los millones de líneas que un lenguaje real aguanta.

La comparación justa es otra: Rust tiene décadas de trabajo y GENESIS tiene ideas que Rust no trae en el core, como efectos, GPU y verificación propia. GENESIS va un día a la vez. Cada suite que suma lo acerca un poco más, y eso hay que darlo a conocer sin vender humo.

## No implementado (pendiente)

- **MLIR completo y LLVM avanzado**: no hay `mlir-opt`, `mlir-translate`,
  `opt`, `llc`, `llvm-as`, `llvm-dis` ni `llvm-config` en `PATH` ni en
  el directorio de LLVM del entorno; el emisor MLIR es escalar (17/85 programas
  válidos) y no tiene dialectos propios. `clang` cubre generación y optimización
  `-O0..-O3` y LTO con `-flto -fuse-ld=lld`/`lld` de LLVM; PGO no es de
  extremo a extremo y faltan vectorización, IPO, pases LLVM (`opt`) y caché para C.
- **Préstamos / ownership / lifetimes completos**: hay referencias `&T`/`&mut T`
  con reglas mínimas de préstamo, NLL (préstamos no léxicos) por último uso en
  bloques y ramas, parámetros `mut x: T`, retorno de referencias con origen
  verificado (un único parámetro ref o `self`; ABI `ref__T` en IR/C/LLVM),
  ABI oculta `__refret_<fn>` para `&mut` sin retorno ref, ownership con raíz
  `mut` explícita y COPY/MOVE (Copy para escalares/`fn` sin captura fuera de
  parámetros/agregados Copy sin `fn`; Move para `String`/`Buffer`/`Vec`,
  closures con captura, agregados con `fn` y agregados con Move o referencias;
  uso tras mover rechazado, también en parámetros, campos y arrays;
  `clonar`/`clone` explícito), pero faltan lifetimes nominales y sintaxis de lifetimes para
  elegir origen entre varios parámetros ref, RAII/destructores generales y
  verificación de memoria completa tipo Rust. El golden de tipos IR de
  `tests/correr_tipos_ir.py` cubre la salida base de los 84 programas válidos
  con `main` (IR/C/LLVM) y está actualizado (84/84); no cubre SSA/SSA-opt ni errores.
- **`async` / `await`**: no existen. Tampoco hilos, tareas, canales ni runtime escalable.
- **Paquetes y biblioteca estándar amplia**: hay paquetes locales con
  `genesis.json` y la biblioteca estándar mínima (`std::math`, `std::io`,
  `std::string`, `std::buffer`, `std::vec`, `std::map`, `std::fs`,
  `std::error`); faltan resolución de versiones/red, enlazado general y
  biblioteca estándar completa (mapas hash, ordenación, red, fechas, etc.).
- **Destrucción de entornos y liberación**: las closures capturan por valor
  (entorno copiado, con copia profunda de structs y arrays) y las variables
  `mut` mutadas por closures usan celdas en heap compartidas; todas las
  asignaciones se registran, los entornos/celdas no escapados se liberan de
  forma determinista al salir del ámbito (incluidos `return`/`break`/`continue`)
  y el resto al terminar `main` o con `atexit`; falta GC.
- **Traits con despacho dinámico**: los traits son estáticos; no hay
  vtable ni despacho dinámico ni `dyn`.
- **Traits con despacho dinámico**, **associated types**, **const generics** y
  funciones/métodos genéricos como valor.
- **GPU / Tensor Cores / RT**: `gpu(cuda)`, `gpu(tensor)` y `rt` simbólico se
  bajan a IR (`gpu_map`/`gpu_matmul`/`gpu_nop`), verifican efectos y pasan por
  SSA/optimizador y diferencial C/LLVM/SSA+LLVM; `genesis_build.py` genera el
  `.cu` desde IR con `gen_cuda.genera_cuda_desde_ir` (buffering o `wmma`). Los
  backends de host no ejecutan los kernels (comentario no-op), solo se ejecuta
  un kernel real por `.cu` con `nvcc` fuera de las suites de CPU, y no hay
  multi-GPU ni motores de renderizado. El backend Vulkan sigue siendo independiente.
- **SIMD, intrinsics, información de depuración de líneas, ABI avanzada y enlazado entre módulos**.
- **Depurador y perfilador dedicado**: el CLI tiene `profile` y `debug` delega
  en `gdb`/`lldb` si existen; no hay integración propia ni herramientas instaladas.
- **Superoptimizador, STOKE e IA verificada**: el bucle IA verificado está
  integrado en `optimiza_ssa` y en el CLI; el mini e-graph sigue integrado. Los
  prototipos `mini_superoptimizador.py` y `stoke_mini.py` siguen aislados.
- **Optimizador**: los pases SSA cubren SCCP con plegado de ramas y bloques
  muertos, CSE/GVN dominador, plegado de enteros/bool/flotantes y casts,
  propagación de alias y `phi` triviales, DCE a punto fijo con `phi`, inlining
  encadenado de un bloque, mini e-graph y reglas del bucle IA verificado; faltan
  desenrollado, vectorización, IPO, Memory SSA, optimización de `phi` con
  valores múltiples y pases sobre agregados complejos.
- **Diagnósticos**: el frontend y el CLI/LSP usan el formato uniforme; quedan
  mensajes históricos de parser/backends que no pasan por ese formato.
- **Mensajes de error históricos**: algunos mensajes antiguos de parser y
  backends (por ejemplo los de la lista de "faltantes" de la revisión) no se
  han sustituido por el formato uniforme; el contenido del mensaje sigue siendo
  correcto.

## Benchmark del compilador (medido)

Medido el 25/12/2026 en `buffy/p0-ssa-completa` con
`PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_compilador.py 3` (3 ejecuciones;
mediana y rango). Entorno: Intel Core i9-10900K (10 núcleos, 20 hilos lógicos),
Windows 11 Pro 10.0.26300, Python 3.12.9, gcc de MSYS2 y clang 23.1.7.
Alcance: cuatro pipelines sobre los 108 `.gen` de `tests/programas`, 85 válidos compilados y
949 líneas GENESIS de `tests/programas`: C (parser, tipos, IR, optimizador y
generación C), LLVM (parser, tipos, IR y generación LLVM), SSA+LLVM (parser,
tipos, IR, SSA y generación LLVM) y SSA+LLVM optimizada (añade `optimiza_ssa`).
No incluye gcc, clang ni verificación de IR.

| Vía | Programas | Tiempo mediana (mín–máx) | Velocidad mediana |
|---|---:|---:|---:|
| C | 85 (949 líneas) | 163,9 ms (159,1–177,6 ms) | 519 prog/s · 5.789 líneas/s |
| LLVM | 85 (949 líneas) | 145,5 ms (144,1–154,2 ms) | 584 prog/s · 6.523 líneas/s |
| SSA+LLVM | 85 (949 líneas) | 179,3 ms (168,1–181,0 ms) | 474 prog/s · 5.292 líneas/s |
| SSA+LLVM optimizada | 85 (949 líneas) | 334,2 ms (324,7–394,8 ms) | 254 prog/s · 2.839 líneas/s |

Detalle histórico en `BENCHMARKS_BASELINE.md`.

## Benchmark de ejecución (medido)

Medido el 25/12/2026 con
`PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_ejecucion.py --runs 3 --warmup 1`
(2 workloads, 2.000.000 iteraciones, `-O2`, validación de salida, 1 calentamiento
y 3 ejecuciones cronometradas). Mide tiempo de pared y memoria pico del proceso
completo; C usa gcc y LLVM/SSA+LLVM usan clang. Salidas comunes validadas:
`249706` en `arrays_bucle` y `257117` en `bucle_entero`.

| Workload | C (gcc) | LLVM (clang) | SSA+LLVM (clang) | SSA+LLVM optimizada (clang) |
|---|---:|---:|---:|---:|
| `arrays_bucle` tiempo mediano | 15,77 ms | 16,91 ms | 14,88 ms | 16,05 ms |
| `bucle_entero` tiempo mediano | 22,58 ms | 22,12 ms | 22,53 ms | 22,79 ms |

Working set pico mediano: 3,59 MiB en C y 3,78 MiB en LLVM/SSA+LLVM (3,77–3,78 MiB con SSA optimizada); commit pico mediano: 0,58–0,63 MiB en todas las vías.

Las diferencias son pequeñas y están dominadas por arranque/runtime; las vías
no asignan memoria dinámica en estos workloads. No se concluye mejora ni
regresión. Rangos y método completo en `BENCHMARKS_BASELINE.md`.

## Benchmark de pases SSA (medido)

Medido el 25/12/2026 con `PYTHONDONTWRITEBYTECODE=1 python\
benchmarks/bench_optimizador_ssa.py --runs 3` (Windows 11, Python 3.12.9;
84 programas válidos con `main` en `tests/programas`; 3 ejecuciones):

| Magnitud | Antes | Después | Cambio |
|---|---:|---:|---:|
| Líneas SSA | 1387 | 1164 | -223 (-16,1%) |
| Bloques | 168 | 143 | -25 (-14,9%) |
| Nodos `phi` | 39 | 26 | -13 (-33,3%) |
| Ramas `brfalse` | 62 | 41 | -21 (-33,9%) |
| Llamadas | 86 | 63 | -23 (-26,7%) |
| Líneas LLVM | 47441 | 47189 | -252 (-0,5%) |

56/84 programas tienen menos líneas SSA. Aislados sobre la SSA sin optimizar:
SCCP reduce 1387 → 1356 líneas SSA y 62 → 50 `brfalse`; CSE crea 80 `alias`
(uno por expresión repetida eliminada). Tiempos: `optimiza_ssa` mediana
363,73 ms (rango 319,41-376,22 ms; 4,33 ms/programa), SCCP aislado 28,07 ms
(24,44-30,02 ms) y CSE aislado 13,89 ms (11,11-16,43 ms).

Coste de compilación actual (`benchmarks/bench_compilador.py 3`; 108 `.gen`
de `tests/programas`, 85 válidos compilados y 949 líneas): C 163,9 ms (159,1-177,6 ms),
LLVM 145,5 ms (144,1-154,2 ms), SSA+LLVM 179,3 ms (168,1-181,0 ms) y
SSA+LLVM optimizada 334,2 ms (324,7-394,8 ms), es decir el pase añade ~154,9 ms
de mediana.

Ejecución actual (`benchmarks/bench_ejecucion.py --runs 3 --warmup 1`):
`arrays_bucle` C 15,77 ms, LLVM 16,91 ms, SSA+LLVM 14,88 ms y SSA+LLVM optimizada
16,05 ms; `bucle_entero` C 22,58 ms, LLVM 22,12 ms, SSA+LLVM 22,53 ms y
SSA+LLVM optimizada 22,79 ms; working set pico ~3,59-3,78 MiB. Las diferencias
entre SSA+LLVM y SSA+LLVM optimizada están dentro del ruido; no se afirma
mejora de tiempo de ejecución.

## Cifras no medidas en este estado

Las demás cifras históricas de rendimiento (GFLOPS de Tensor Cores, aceleración
CUDA, suma multi-GPU y tamaño de binario) que aparecen en documentos antiguos
no se han re-medido aquí.

## Regresión

Para comprobar este estado:

```bash
PYTHONDONTWRITEBYTECODE=1 python tests/correr_suites.py  # 28 suites del runner CPU/CI; ver suites independientes en README
PYTHONDONTWRITEBYTECODE=1 python tests/correr_suites.py --actualizar-docs  # actualiza conteos medidos
PYTHONDONTWRITEBYTECODE=1 python tests/correr_tipos_ir.py
python tests/correr_tests.py
python tests/correr_tests_llvm.py
python tests/correr_tests_ssa.py
python tests/correr_verificador.py
python tests/correr_optimizador.py
python tests/correr_pases_ssa.py
python tests/correr_constantes.py
python tests/correr_genericos.py
python tests/correr_arrays.py
python tests/correr_option_result.py
python tests/correr_diferencial.py
python tests/correr_faltantes.py
python tests/correr_gpu_ir.py
python tests/correr_gpu_buffering.py
python tests/correr_graphics_vulkan.py
python benchmarks/bench_ejecucion.py
python benchmarks/bench_optimizador_ssa.py --runs 3
PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_buffering.py
PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_gpu_buffering.py
PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_graphics.py
```


Copyright 2026-2027 Ramon Manzanera Rodriguez