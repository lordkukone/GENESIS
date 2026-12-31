
## Compilador
[x] lexer parser AST canonico tipos IR 3 direcciones optimizaciones
[x] backend C (gcc) · backend LLVM (clang) · CUDA (nvcc)
[x] plegado const · copias · DCE · e-graphs · superopt · STOKE · IA verificada · auto-tuning
[x] SSA completa de valores (todos los slots promovidos; struct/array/fn con `zero`, `setfield`/`setindex` funcionales, `phi P`/`phi array__...`/`phi fn`, `make_closure` y `call %valor`; sin `slot`/`load`/`store`; verificador IR105–IR107 y 22/22 regresiones SSA de valores)
[x] closures con captura por valor, captura mutable por referencia compartida (celda heap) y valores `fn` completos (retorno, struct/enum, arrays, Option/Result, `fn` anidados y lambdas como argumento) en C, LLVM y SSA; rechazo de mutar capturas no mutables
[x] optimizador SSA: plegado de enteros/bool/flotantes y casts, DCE a punto fijo con `phi` y con efectos (conserva pánico aritmético y retira solo llamadas descartables), alias y `phi` triviales, inlining encadenado de un bloque, mini e-graph y bucle IA verificado integrado en `optimiza_ssa`; verifica la SSA con efectos (IR108/IR109) (tests/correr_faltantes.py, tests/correr_agentes.py, tests/correr_optimizador.py 76/76; medido en `BENCHMARKS_BASELINE.md` §7)
[ ] verificador formal de IR · alias analysis · memory SSA
[x] captura mutable por referencia con celdas heap y gestion de memoria de entornos/celdas (registro, liberacion al volver de main y atexit, y liberacion determinista por ambito de entornos/celdas no escapados, tambien en return/break/continue; pruebas en C, LLVM y SSA); falta GC
[~] PGO por flags y perfilado de fases en CLI · vectorizacion propia y polyhedral pendientes
[x] optimizador SSA con plegado/DCE/SCCP/CSE-GVN, inlining/e-graph integrado en `optimiza_ssa` (`correr_pases_ssa.py` 29/29, `correr_optimizador.py` 76/76) · [~] emisor MLIR escalar (`func`/`arith`/`cf`); MLIR completo necesita LLVM dev/mlir-opt
[x] diagnosticos unificados con codigo, mensaje y linea/columna en parser, semantica, verificadores AST/IR y backends C/LLVM/MLIR/CUDA (pruebas negativas por fase, 53/53 en `correr_faltantes.py`) · CLI y LSP · explicaciones de causa y sugerencia comprobadas contra el fuente · verificador de IR con contraste opcional de efectos IR108/IR109 (85 IR validas + 45 negativos + 5 CFG + 10 efectos + 4 temporales)
[x] bucle IA verificado integrado en el optimizador SSA y en el CLI (aceptadas, rechazadas y aplicables; tests/correr_agentes.py 115/115)
[x] ciclo completo del agente programador: escribe o parte de un borrador GENESIS, compila C/LLVM/SSA, ejecuta pruebas reales, lee errores y se corrige con modelo OpenAI-compatible o reparacion local verificada hasta pasar (tests/correr_agentes.py 115/115; CLI `agent` y MCP `genesis_agent`)

## GPU
[x] gpu(cuda) -> kernel CUDA · gpu(tensor) -> wmma · rt { } parseado
[x] Tensor medido: 9.606 -> 14.918 GFLOPS (regtile) · cuBLAS 37.793
[x] int8: 11,2 TOPS propios · cuBLAS 148,5 · RT OptiX optixTriangle OK
[x] doble/triple buffer adaptable en biblioteca CUDA y `gpu(cuda)` (single/double/triple/adaptive; politicas throughput/latency/stability; reeval con histeresis; 48/48 pruebas)
[x] `gpu(cuda)`/`gpu(tensor)`/`rt` bajan a IR (`gpu_map`/`gpu_matmul`/`gpu_nop`) y `genesis_build.py` genera el `.cu` desde IR con buffering o `wmma`; [ ] tiles 128 · CUTLASS
[ ] rt { } con codegen OptiX dentro del pipeline
[ ] thread index / grid / block / shared / barreras expuestos al lenguaje
[ ] planificador heterogeneo CPU/GPU/Tensor/RT

## Runtime
[ ] runtime propio · planificador multi-nodo · errores recuperables
[x] suma entre 4 GPUs de 2 PCs (manual)

## Herramientas
[x] LSP completo (diagnosticos, hover, autocompletado, ir a definicion, referencias, rename y code actions) · formatter · CLI con profile/cache/PGO/LTO · paquetes locales (`genesis.json`) · `std::math`/`std::io`; faltan debugger/profiler dedicados y stdlib amplia
[x] API de lectura/escritura/edicion del AST (`src/ast_api.py`) · reparacion y refactorizacion automatica verificada (`gen_repair.py`) · explicaciones de errores generadas y comprobadas (`gen_explica.py`)
[x] MCP propio de GENESIS con herramientas para agentes (check, AST, formato, reparacion, refactor, explicaciones, optimizacion, bucle IA y agente) por stdio
[ ] documentacion automatica · autopilot completo (multiarchivo/empaquetado) · self-evolving

## Ecosistema
[ ] biblioteca estandar · red · ficheros · JSON · base de datos · graficos
[ ] motor AAA · editor visual · assets pipeline
[ ] LoRA de GENESIS entrenada para Qwen4
