# GENESIS — Roadmap técnico priorizado

Fecha: 23/12/2026 · Rama: `buffy/p0-ssa-completa` (base `feat/genesis-arquitectura-10`).

Criterio: cada punto se considera hecho solo después de implementarlo, probarlo,
medirlo si aplica y documentar el resultado real. Lo que no esté en el código y
en las suites se queda como pendiente.

## Estado actual medido (23/12/2026, 21 suites)

- C/LLVM/SSA+LLVM/diferencial: 88/88 (66 válidos, incl. `lib.gen` saltado, +
  22 tests de error); 30 nodos `phi`; 8/8 regresiones LLVM, 5/5 SSA y 14/14
  regresiones SSA de valores (sin `slot`/`load`/`store`).
- Verificador 66/66 IR válidas + 41 negativos + 4 regresiones CFG + 9
  regresiones de efectos (IR108/IR109); optimizador 73/73 (plegado entero,
  bool, flotante y casts en SSA, alias y `phi` triviales, DCE a punto fijo con
  `phi`, inlining encadenado de un bloque, DCE con efectos en slots y SSA,
  verificación de efectos y compatibilidad sin efectos); constantes
  y seguridad aritmética 85/85.
- Genéricos y structs genéricos 111/111; `Option`/`Result` y `?` 53/53; enums
  y `match` exhaustivo 127/127 (incluye métodos en `impl` de enums genéricos, acceso `t.0`, destructuring de tuplas y variantes anidadas en variantes/structs/tuplas/Option/Result); efectos y paralelismo 59/59; memoria mutable y
  ownership mínimo 24/24.
- Faltantes y herramientas 54/54: diagnosticos unificados con codigo/mensaje/linea/columna en parser, semantica, verificadores y backends C/LLVM/MLIR/CUDA con pruebas negativas, emisor MLIR escalar, pipeline LLVM textual, optimizador SSA con inlining/e-graph, `std::math`/`std::io`, paquetes locales, CLI con cache/perfil/PGO/LTO, formateador y LSP con diagnosticos, `rt { }` valido.
- Herramientas para agentes e IA verificada 96/96: API de lectura/escritura/edicion del AST, reparacion y refactorizacion verificadas, explicaciones de errores generadas y comprobadas, bucle IA verificado integrado en `optimiza_ssa`/CLI, ciclo completo de agente programador (escribe, compila, ejecuta pruebas, lee errores y se corrige hasta pasar; `gen_agente.py`, CLI `agent` y MCP `genesis_agent`), LSP completo (definicion, referencias, rename, code actions, hover, autocompletado, diagnosticos) y MCP propio por stdio.
- Buffering GPU 48/48 (incluye adaptativo en biblioteca, banco y `gpu(cuda)`); Vulkan 20/20 en la corrida del 23/12/2026; verificador AST 17/17; fuzzing 24/24 (incluye programas generados con enums/match y negativos);
  tipos comunes 32/32; tipos IR 9/9 (golden 65/65); span OK.
- Closures con captura por valor, captura mutable por referencia compartida (celda heap) y valores `fn` completos (retorno, structs, enums, arrays, Option/Result, lambdas como argumento y `fn` anidados) en C, LLVM y SSA; mutar una captura no mutable se rechaza.

## Estado de partida (auditoría histórica, 22/12/2026)

- Base inicial: 67 tests en C/LLVM/SSA/diferencial, 54/54 IR válidas, 24
  negativos, 30 `phi`; todo verde.
- Benchmark de compilación reparado (antes fallaba por los tests de error).
- Cinco ciclos implementados: límites de arrays (compilación, runtime y
  verificador), validación semántica de `break`/`continue`/`return`,
  optimizador seguro, benchmark de ejecución y comprobaciones de constantes,
  división/resto por cero y desbordamiento.
- Resultado de esa auditoría histórica: 74 tests C/LLVM/SSA, 56/56 IR válidas,
  33 negativos, 30 `phi`, 7/7 regresiones LLVM, 4/4 SSA, diferencial 74/74,
  argv 1/1, optimizador 33/33, constantes 45/45, span OK.

## Fase A — Estabilización y seguridad básica (base completada)

- [x] Comprobación de límites de arrays en C y LLVM/SSA para `getindex`.
- [x] Rechazo de índices constantes fuera de rango en semántica y en el
      verificador (`IR094`/`IR095`).
- [x] `break`/`continue` fuera de bucle y `return` incompatible con el retorno
      rechazados en semántica con pruebas negativas.
- [x] Arreglo del benchmark de compilación y baseline documentado.
- [x] Completar verificador de `firma_fn`: duplicados, tipos válidos y
      consistencia con `global`/`store`/`phi`.
- [x] Añadir línea/columna a diagnósticos semánticos y `span` por nodo en el AST.
- [x] Endurecer verificación de `getindex`/`setindex` para más constantes y
      comprobar desbordamiento/división por cero donde corresponda: semántica
      evalúa constantes i32; verificador añade IR101–IR104 e IR095 derivado;
      C y LLVM/SSA añaden pánico runtime para `/`/`%` por cero, `INT_MIN/-1`,
      overflow de `+`/`-`/`*`, negación, desplazamientos fuera de `0..31` y
      casts flotante→i32; en C `<<`/`>>` usan helpers definidos sin UB.
- [x] Corregir plegado de división entera negativa y cubrirlo con tests;
      pases actuales revisados y endurecidos (DCE, copias y promoción).

## Fase B — Correctitud, verificación y fuzzing (avance 1)

- [x] AST JSON canónico recursivo y verificador estructural de AST
      (`src/parser/gen_verificador_ast.py`, 17 pruebas).
- [x] Fuzzing determinista de parser/semántica/IR y programas generados con
      comparación diferencial C/C-opt/LLVM/SSA y optimización con efectos,
      incluida una regresión que conserva llamadas impuras, con escrituras,
      con pánico o recursivas (`tests/correr_fuzz.py`, 24 pruebas, incluidos enums/match generados y negativos).
- [x] SSA completa para structs, arrays y valores `fn`: todos los slots se promueven con `zero`, `setfield`/`setindex` funcionales, `phi P`/`phi array__...`/`phi fn` y `call %valor`; sin `slot`/`load`/`store`; 14/14 regresiones SSA de valores y verificador IR105–IR107. Informe: `docs/INFORME_P0_SSA_COMPLETA.md`.
- [x] Closures con captura por valor y valores `fn` completos: lambdas con expresión o bloque, entorno copiado, wrappers/thunks en C y LLVM, `make_closure` en IR/SSA, retorno `fn`, `fn` en campos/arrays/enums/`Option`/`Result`, `fn` anidados y lambdas como argumento; pruebas en C/LLVM/SSA y rechazo de mutación de capturas. Captura mutable por referencia añadida con celdas heap (`alloc`/`deref`/`deref_store`/`ref_field`/`ref_index`), compartida entre closures y con escape, con pruebas positivas y negativas en C/LLVM/SSA (`correr_referencias.py`). Entornos y celdas usan un registro común que se libera antes de volver de `main` y con `atexit` ante pánicos o salidas tempranas, y liberación determinista por ámbito de los entornos y celdas no escapados (con `liberar` en IR/SSA y `__gen_mem_free_ptr` en C/LLVM), también antes de `return`, `break` y `continue`, con resumen interprocedural conservador para parámetros `fn` que solo se invocan y fijación de celdas al devolver closures anidadas; pruebas de contadores, bucles largos, retornos tempranos, paso a funciones y liberación en C/LLVM/SSA.
- [ ] Fuzzing prolongado, más propiedades del optimizador y herramientas
      externas (Alive2, sanitizers, etc.) cuando estén disponibles.

## Fase B2 — Núcleo de tipos (siguiente prioridad alta)

- [x] Mapas y helpers de tipos unificados en `src/ir/gen_tipos_ir.py`
      (primitivos, `TIPO_C`, `TIPO_LLVM`, arrays, nombres canónicos y helpers
      i32), con reexportaciones compatibles, `tests/correr_tipos_comun.py`
      (32 pruebas) y golden de IR/C/LLVM para 65 programas en
      `tests/correr_tipos_ir.py` (9 pruebas).
- [x] Genéricos reales con monomorfización por llamada, incluidos structs genéricos; resolver `$T` en IR y backends (`tests/correr_genericos.py`, 111/111).
- [~] Funciones, métodos y traits genéricos monomorfizados; faltan usar funciones/métodos genéricos como valor, traits genéricos de tipo, associated types y const generics.
- [~] Traits/impl con resolución estática y validación de contrato; faltan detección de ambigüedades complejas.
- [ ] Associated types y const generics cuando la base anterior esté estable.
- [x] `Option`/`Result` y propagación de errores `?` con pruebas positivas y
      negativas (`tests/correr_option_result.py`, 53/53).
- [x] Pattern matching exhaustivo de variantes (`Option`/`Result` y enums de
      usuario) con patrones anidados de structs, tuplas y variantes con `..`
      (incluidas variantes anidadas refutables con cobertura recursiva); tuplas
      `(T1, T2)` como tipo y literales, acceso a elementos `t.0` y destructuring
      `let (a, b) = t`, bajadas a structs internos `__tuplaN`.
- [ ] Inferencia local más robusta sin comprometer mensajes precisos.

## Fase C — Memoria y seguridad verificable

- [ ] Ownership/borrowing/lifetimes con reglas simples y comprobables.
- [ ] Alias analysis y análisis de escape.
- [ ] Prevención de use-after-free y data races a nivel de tipos.
- [ ] Comprobación de límites de arrays completa (ya hay base runtime y
      aritmética segura); añadir tests de estrés y análisis de memoria más amplio.
- [ ] Eliminar el tratamiento actual de `str` como puntero anulable sin control
      (`Option`/`Result` ya existen y no usan `null`).

## Fase D — Compilador y optimización

- [ ] Pases de optimización sobre SSA (no solo slots): folding, DCE, copy
      propagation, promoción de memoria.
- [ ] Inlining, especialización, loop unrolling y vectorización medidos.
- [ ] Análisis interprocedural y LTO; evaluar `opt`/`llc` si el entorno los
      instala (hoy faltan; MLIR/LLVM dev no están disponibles).
- [ ] Compilación incremental y caché reproducible con mediciones.
- [x] Benchmark reproducible de ejecución y memoria C vs LLVM vs SSA+LLVM
      (`benchmarks/bench_ejecucion.py`), medido y documentado; no afirma mejoras.
- [ ] Comparación de ejecución y memoria frente a C/C++/Rust/Zig nativos, con
      comandos reproducibles; no afirmar mejoras sin medirlas.
- [ ] SIMD/intrinsics y AVX2/AVX-512/NEON/SVE solo cuando haya backend y
      medición real; PGO/FDO con harness reproducible.

## Fase E — GPU y ejecución heterogénea

- [~] Fase 1 de buffering GPU: biblioteca CUDA
      (`src/backends/cuda/genesis_pipeline.hpp`) con single/double/triple y
      modo adaptativo, streams/eventos, pinned y pool fijo; integrada en el
      backend directo de `gpu(cuda)` por `gen_cuda.py`/`genesis_build.py` con
      pruebas (`tests/correr_gpu_buffering.py`, 48/48) y medicion
      (`benchmarks/bench_gpu_buffering.py`); 25 corridas medidas en RTX 5070 y
      RTX 5060 Ti en `benchmarks/bench_buffering.py` (matriz simplificada y
      revisión de cierre con drift cronológico e histéresis corregidos); 0
      errores y fuga 0 bytes (`docs/OMEGA_BUFFERING.md`). Faltan Tensor/RT, multi-GPU y bajada a
      IR/lenguaje.
- [~] Fase 2 inicial: backend grafico Vulkan real con ventana Win32 y swapchain
      (`src/backends/vulkan/genesis_vulkan.hpp`, `benchmarks/omega_graphics.cpp`),
      pruebas (`tests/correr_graphics_vulkan.py`, 20/20 en la corrida actual) y medicion
      (`benchmarks/bench_graphics.py`, CSV/JSON en
      `benchmarks/resultados_omega/`). Medido en RTX 5070: FIFO 60 Hz fijo con
      171/174 intervalos cerca del refresco; VRR no activo en la salida actual
      (`fixed_refresh`; a 45 FPS se cuantiza a 16,67/33,33 ms); `immediate`/
      `mailbox` sin bloqueo de host (3.672/4.176 FPS) pero sin verificacion
      visual de tearing; entrada sintetica `SendInput` ~49 ms entrada->presentacion
      (FIFO 60, 120/120 eventos). Faltan pantalla completa exclusiva, DX12, VRR
      real, verificacion visual de tearing, entrada de hardware y uso desde el
      lenguaje (`docs/OMEGA_GRAPHICS.md`).
- [ ] Definir IR/bajada real para `gpu(...)` y `gpu(tensor)`, o mantener los
      prototipos aislados sin presentarlos como pipeline del lenguaje.
- [ ] Gestión de memoria GPU, streams, eventos, sincronización y transferencias
      asíncronas desde el lenguaje.
- [ ] Tensor Cores con formatos probados y comparados (FP16/BF16/TF32/INT8;
      FP8 solo si el hardware/entorno lo permite).
- [ ] Multi-GPU: detección de capacidades, VRAM heterogénea, P2P con fallback
      PCIe, scheduling y sincronización; no asumir GPUs idénticas.
- [ ] RT: integrar o documentar como API externa; no afirmar control directo
      de RT Cores si solo se usa una API.

## Fase F — IA nativa, concurrencia y ecosistema

- [x] Etapa 1 de fundamentos (23/12/2026): análisis estático de efectos,
      alias por raíz y seguridad de bucles en `src/semantica/gen_efectos.py`,
      API JSON/CLI y 59 pruebas (`tests/correr_efectos.py`). Ver
      `docs/GENESIS_PLAN_10.md`.
- [x] Integración de efectos en el pipeline (23/12/2026): el optimizador
      consume pureza, escrituras y pánico aritmético en la DCE de slots y SSA,
      conserva las operaciones con pánico potencial y retira solo llamadas
      descartables; el verificador contrasta opcionalmente IO, entorno, pánico,
      llamadas indirectas, pánico aritmético y pureza (IR108/IR109) y se usa en
      `gen_c`, `genesis_build`, `gen_llvm_pipeline`, `gen_cli`, `diagnostico`
      y el agente; `optimiza_ssa` verifica la SSA resultante con efectos.
      59 pruebas de efectos, 49 del optimizador y 66 IR válidas + 41 negativos
      + 4 regresiones CFG + 9 regresiones de efectos. La revisión de la etapa
      corrigió `rt` válido, dominancia de `setindex` dinámico, asignaciones
      compuestas no numéricas, cadenas SSA y alcance de la DCE SSA por función.
- [x] Etapa 2: memoria mutable indexada segura (`a[i] = v`, campos anidados,
      límites en compilación y ejecución) y reglas mínimas de ownership (raíz
      `mut` explícita, sin destinos temporales, copia por valor sin alias
      mutables); diferencial C/LLVM/SSA y 24 pruebas en
      `tests/correr_memoria.py`. Sin referencias/préstamos/lifetimes completos.
- [ ] Etapa 3: runtime portable de hilos/tareas y `parallel for` con análisis
      de carreras; solo se paraleliza lo demostrado seguro.
- [ ] Tensores nativos, autodiferenciación forward/reverse, operaciones,
      cuantización/precisión mixta, KV cache y atención eficiente.
- [ ] Concurrencia segura: async/await, tareas, hilos, canales, atomics,
      work stealing y runtime escalable; integrarla con ownership.
- [~] Ecosistema: paquetes locales con `genesis.json`, `std::math`/`std::io`, LSP completo, MCP propio con diez herramientas, API de AST, reparación/refactorización y explicaciones verificadas, formateador y CLI con `profile`/caché/PGO/LTO. Faltan debugger real, profiler dedicado, documentación automática, resolución de paquetes por red y biblioteca estándar amplia.
- [~] Bucle IA verificado integrado en el pipeline: `gen_ia_loop.py` valida equivalencia y compilador de las propuestas de `ia_verificada.py`, aplica las reglas seguras en `optimiza_ssa` y la CLI informa las reglas aceptadas/rechazadas.
- [~] IA programadora autónoma con verificación obligatoria: ciclo completo integrado en `gen_agente.py` (escribe o parte de un borrador, compila C/LLVM/SSA, ejecuta pruebas reales, lee errores y se corrige con modelo OpenAI-compatible o reparación local verificada hasta pasar; CLI `agent` y MCP `genesis_agent`); sin declarar éxito sin tests. Faltan agentes especializados, planificación de proyectos multiarchivo y empaquetado.
- [ ] Autooptimización con búsqueda, benchmarking estadístico y verificación de
      equivalencia; conservar la mejor variante solo si es correcta.

## Reglas de ejecución

- Un ciclo = una mejora concreta, con diseño, código, pruebas, regresiones,
  posible medición y documentación.
- No romper las suites existentes ni borrar tests para pasar.
- No inventar resultados ni declarar implementado lo que solo está diseñado.
- No hacer cambios destructivos ni alterar instalaciones externas.


## Compilador autocomoilado IA (decision de Kuki, 24/12/2026)

La migracion a GENESIS no se hace a teclado: la hace el bucle IA verificado (gen_agente /
gen_ia_loop + modelo local), por piezas y con paridad obligatoria contra el compilador Python:

- [ ] Por piezas: lexer -> parser/AST -> semantica/tipos -> IR/verificador -> backends.
      Cada pieza la escribe el bucle IA EN GENESIS.
- [ ] Paridad obligatoria con el Python de referencia: mismos .gen -> misma IR, mismo rc y
      misma salida, en las 4 vias.
- [ ] Nada entra sin check + 4 vias + diferencial + suites; la IA propone, la verificacion dispone.
- [ ] Autoanalisis: el compilador ya en GENESIS detecta el fallo, propone parche, se verifica y
      se aplica; si no pasa, REVERSION.
- [ ] Catraca: cada pieza que pasa queda y sostiene la siguiente.
- [ ] Prohibido el cheque en blanco: no valen "soluciones" que encojan el programa (287->5 lineas)
      ni que no pasen la prueba de paridad.
- [ ] Cierre: stage1 (GENESIS compila el compilador GENESIS) + identidad de salida al recompilarse.
- [ ] Condicion de disparo: cuando TODO este 10/10 (carencias 10/10 + P0-P6 en verde y medidos).


## Fisica, precision y computo heterogeneo (pedido de Kuki, 24/12/2026)

- [ ] f32 en Vec<T> (hoy Vec solo admite i32, str, f64): "Vec<f32>: tipo de elemento no soportado".
- [ ] Fisica en GENESIS en f32 y f64: particulas/SPH propios (base: examples/sangre_sph.gen,
      rejilla 4x4 con next; y la sangre 2048 con gpu(cuda) a ~11.000 fps en la RTX 5070).
- [ ] Multihilo en CPU: async/await, tareas, hilos, atomics, parallel for, runtime (P1).
- [ ] gpu(cuda) general: hoy solo c[i] = a[i] OP b[i] con arrays fijos; anadir bucles, mas
      operaciones y Vec (hoy con Vec: ErrorIR [IR040] gpu_map invalido).
- [ ] FFI C (extern "C"/bind) para librerias C; con eso, PhysX SDK (NVIDIA, BSD-3) si se quiere:
      contactos, ragdolls, vehiculos. Hasta entonces, fisica escrita en GENESIS.
- [ ] (bug abierto) IR041 slot duplicado: dos 'for i' o dos 'let c' en la misma funcion.
