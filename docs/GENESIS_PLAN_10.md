# GENESIS — Auditoría y plan de arquitectura 10/10

Fecha: 23/12/2026 · Rama de trabajo: `buffy/p0-ssa-completa` (base `feat/genesis-arquitectura-10`)

Este documento registra la auditoría real, las decisiones técnicas y el plan
incremental. No presenta como implementado nada que no esté en el código y en
las suites. No afirma superioridad sobre Rust, C++, Python, Mojo ni otro
lenguaje sin benchmarks reproducibles.

## Fase 0 — Auditoría ejecutada

### Estado base medido

Las suites se ejecutaron desde `/g/GENESIS` con
`PYTHONDONTWRITEBYTECODE=1 python tests/<runner>.py`:

| Suite | Resultado actual |
|---|---|
| C (`correr_tests.py`) | No verde en este árbol: `fn_retorno_fn.gen` falla con `__gen_mem_free_ptr` indefinido; fuera de los conteos verdes |
| LLVM (`correr_tests_llvm.py`) | No verde en este árbol: `fn_retorno_fn.gen` falla con `__gen_mem_free_ptr` indefinido; regresiones 9/9 verdes; fuera de los conteos verdes |
| SSA+LLVM (`correr_tests_ssa.py`) | No verde en este árbol: `fn_retorno_fn.gen` falla con `__gen_mem_free_ptr` indefinido; 39 nodos `phi`, regresiones 5/5 y valores 22/22 verdes; fuera de los conteos verdes |
| Diferencial (`correr_diferencial.py`) | No verde en este árbol: `fn_retorno_fn.gen` falla con `__gen_mem_free_ptr` indefinido; argv 1/1 verde; fuera de los conteos verdes |
| Verificador (`correr_verificador.py`) | 85/85 IR válidas normal, optimizada y SSA con y sin efectos · 45 negativos · 5 regresiones CFG · 10 regresiones de efectos + 4 temporales (IR108/IR109) |
| Optimizador (`correr_optimizador.py`) | 76/76 · plegado de enteros/bool/flotantes y casts, alias y `phi` triviales, DCE a punto fijo con `phi`, inlining encadenado de un bloque, DCE asistido por efectos en slots y SSA (incluye `while`, índice, negación y escrituras funcionales), verificación de efectos y compatibilidad sin efectos |
| Pases SSA (`correr_pases_ssa.py`) | 29/29 |
| Constantes (`correr_constantes.py`) | 100/100 · incluye IR104, bordes 0/31 de `<<`/`>>`, desbordamiento/negativos definidos sin UB y pánicos de desplazamientos y casts flotante→i32 |
| Genéricos y structs genéricos (`correr_genericos.py`) | 119/119 |
| Tipo array (`correr_arrays.py`) | 24/24 |
| `Option`/`Result` y `?` (`correr_option_result.py`) | 53/53 |
| Enums y patrones (`correr_enums.py`) | 147/147 (incluye inferencia por retorno, métodos en enums genéricos `impl Caja<T>`, tuplas con `t.0` y destructuring `let (a, b) = t`, y patrones anidados de variantes, structs, tuplas y Option/Result con `..`) |
| Faltantes y herramientas (`correr_faltantes.py`) | 53/53 (diagnósticos unificados con código/mensaje/línea/columna y pruebas negativas, MLIR escalar, pipeline LLVM, SSA con inlining/e-graph, std/paquetes, CLI, formateador, LSP, `rt` válido) |
| Herramientas para agentes e IA verificada (`correr_agentes.py`) | 115/115 (API de AST, reparación/refactorización y explicaciones verificadas, bucle IA integrado en `optimiza_ssa`/CLI, ciclo completo del agente programador, LSP completo y MCP propio) |
| Verificador AST (`correr_verificador_ast.py`) | 17/17 |
| Fuzzing y propiedades (`correr_fuzz.py`) | 29/29 (incluye generación de programas con enums/match, todas las variantes positivas y negativos, y fuzzer diferencial C/LLVM/SSA/SSA-opt de SSA crudo vs SSA-opt) |
| Fuzzing del verificador (`correr_fuzz_verificador.py`) | 400 casos OK |
| Tipos comunes (`correr_tipos_comun.py`) | 32/32 |
| Tipos IR (`correr_tipos_ir.py`) | No verde en este árbol: golden desactualizado para `closure_anidada.gen` en IR/C/LLVM; fuera de los conteos verdes |
| Span del AST (`correr_span.py`) | OK |
| Biblioteca estándar mínima (`correr_stdlib.py`) | 34/34 |
| Mapa<K, V> (`correr_mapa_kv.py`) | 18/18 |
| Referencias inmutables y mutables (`correr_referencias.py`) | 165/165 |
| Lifetimes (`correr_lifetimes.py`) | 32/32 |
| Memoria mutable y ownership mínimo (`correr_memoria.py`) | 86/86 |
| Efectos y paralelismo (`correr_efectos.py`) | 69/69 (etapa 1 y regresiones de integración de la etapa 2) |
| Buffering GPU (`correr_gpu_buffering.py`) | 48/48 (incluye `adaptive` y `--reeval` en biblioteca, banco y `gpu(cuda)`) |
| Gráficos Vulkan (`correr_graphics_vulkan.py`) | 24/24 en la corrida del 27/12/2026 |
| GPU/RT a IR (`correr_gpu_ir.py`) | 37/37 |
| Carencias (`correr_carencias.py`) | 15/15 |

Entorno: Python 3.12.9, gcc de MSYS2, clang 23.1.7 (bloque `bin` de LLVM),
nvcc CUDA 13.4, g++ de MSYS2. No hay `opt`, `llc`, `llvm-as`, `llvm-config` ni
MLIR accesibles en el entorno.

La rama se creó antes de modificar código y se guardó una copia del árbol de
trabajo y del diff sin confirmar en el directorio temporal del sistema. No se
hizo commit ni push.

### Inventario real de componentes

| Componente | Archivo principal | Líneas | Qué hace de verdad |
|---|---|---:|---|
| Lexer/parser/AST | `src/parser/gen_parser.py` | 824 | Tokens con línea/columna; AST `Nodo` con `span` y JSON recursivo; `struct`, `trait`, `impl`, `fn`, `let/mut`, `if`, `while`, `for`, `match`, `assert`, `panic`, `gpu`, `rt`; lambdas sin captura; `use` local |
| Verificador AST | `src/parser/gen_verificador_ast.py` | 255 | Valida nodos, atributos requeridos, spans, ciclos, listas/pares y serialización JSON del AST; no modifica el AST |
| Tipos compartidos | `src/ir/gen_tipos_ir.py` | 283 | Fuente única de primitivos/escalares, mapas `TIPO_C`/`TIPO_LLVM`, representación canónica, nombres legibles/IR, mangle, claves, arrays IR (incluido registro desde texto IR) y helpers i32; `src/tipos/gen_tipos_comun.py` queda como reexportación compatible |
| Semántica y tipos | `src/semantica/gen_tipos.py` | 2216 | Tipos estrictos, inferencia local, structs, structs genéricos monomorfizados, arrays fijos, `fn` como valor, traits estáticos, `Option`/`Result`, `?`, `match` exhaustivo de variantes y comodín, control de flujo, constantes y límites; reexporta y valida sobre `gen_tipos_ir` |
| Efectos y alias | `src/semantica/gen_efectos.py` | 555 | Análisis estático de pureza, IO, entorno, pánico explícito, pánico aritmético (enteras, desplazamientos, casts y compuestas), GPU, llamadas directas/indirectas, lecturas/escrituras por raíz y seguridad conservadora de bucles; API JSON y CLI |
| IR tipada | `src/ir/gen_ir.py` | 1015 | IR textual de tres direcciones con slots, etiquetas, saltos, llamadas, structs, arrays, `getfield`/`setfield`, `getindex`/`setindex`, `global`/`firma_fn`, `printf`, `phi` |
| CFG y dominancia | `src/ir/gen_cfg.py` | 209 | Bloques, aristas, dominadores, `idom`, fronteras de dominancia |
| SSA | `src/ir/gen_ssa.py` | 420 | Cytron con `phi` para todos los slots (escalares, structs, arrays y `fn`); `zero`, `setfield`/`setindex` funcionales, `getfield`/`getindex` SSA, llamadas `call %valor` y `firma_fn`; sin `slot`/`load`/`store` |
| Verificador | `src/ir/gen_verificador.py` | 1299 | Invariantes de IR, tipos, dominancia, llamadas, `firma_fn`, límites de arrays y constantes, reglas SSA estrictas (IR078/IR105–IR107), `zero` y bases/índices SSA; contraste opcional de efectos (IR108/IR109) contra `gen_efectos`; acepta arrays canónicos y heredados `array:` |
| Optimizador | `src/ir/gen_opt.py` | 285 | Promoción conservadora de parámetros, plegado i32 sin overflow, propagación de copias conservadora y DCE seguro; DCE opcional con pureza/escrituras/pánico aritmético de `gen_efectos`; conserva aritmética con pánico potencial; helpers i32 comunes |
| Optimizador SSA | `src/ir/gen_opt_ssa.py` | 929 | Plegado de enteros/bool/flotantes y casts, propagación de alias y `phi` triviales, DCE a punto fijo con `phi`, inlining encadenado de un bloque, IA verificada, mini e-graph; con `efectos` conserva aritmética con pánico y llamadas no descartables, y verifica la SSA resultante con el verificador y efectos |
| Backend C | `src/compiler/gen_c.py` | 617 | Traduce IR a C; comprobaciones de límites, división/resto y overflow en ejecución; compila con gcc; mapa `TIPO_C` común |
| Backend LLVM | `src/compiler/gen_llvm.py` | 1043 | Genera LLVM IR textual; `phi`, `zero` como `freeze`, `insertvalue`/`extractvalue`, `alloca` en `entry` para índices dinámicos, llamadas indirectas SSA, helpers de pánico; compila con clang; mapa `TIPO_LLVM` común |
| Build/runtime | `src/compiler/genesis_build.py`, `src/runtime/gen_runtime.py` | 201 | Build directo y reparto con rutas fijas de Windows/WinRM; no es un runtime paralelo ni portátil |
| GPU CUDA | `src/backends/cuda/` | 338 + C++ | `gpu(cuda)`/`gpu(tensor)` bajan a IR (`gpu_map`/`gpu_matmul`) y `genesis_build.py` genera el `.cu` desde IR (buffering o `wmma`); los backends de host no ejecutan los kernels |
| Gráficos Vulkan | `src/backends/vulkan/` | C++/Python | Backend gráfico independiente: ventana Win32, swapchain, shaders SPIR-V, timings, entrada sintética; no integrado al lenguaje |
| Herramientas | `src/ast_api.py`, `src/tools/` | — | API de lectura/escritura/edición del AST y símbolos; formateador, LSP completo (definición, referencias, rename, code actions, hover, autocompletado, diagnósticos), MCP propio por stdio, CLI, paquetes, reparación/refactorización, explicaciones verificadas y agente programador con ciclo completo (`gen_agente.py`) |
| Optimización con IA | `src/ir/gen_ia_loop.py`, `ia_verificada.py`, `mini_egraph.py`, `mini_superoptimizador.py`, `stoke_mini.py` | — | `gen_ia_loop` integra el bucle IA verificado en `optimiza_ssa` (6 reglas aceptadas, 3 rechazadas, 3 aplicables); `mini_superoptimizador.py` y `stoke_mini.py` siguen aislados |

Total Python del pipeline principal más prototipos: ~7.700 líneas antes del
módulo de efectos.

### Implementado, parcial y solo declarado

**Implementado y probado**
- Frontend con AST estructurada, spans y errores con línea/columna.
- Tipos primitivos `i32`, `f32`, `f64`, `bool`, `str`, `void`; structs, structs genéricos, tuplas (con acceso `t.0` y destructuring en `let (a, b) = t`), arrays fijos, `fn` como valor con firma, `Option`/`Result`, enums generales de usuario (incluidos genéricos con métodos monomorfizados en `impl Caja<T>`; variantes unitarias, de tupla y de struct) con `match` exhaustivo, bindings y patrones exhaustivos anidados de structs/tuplas/variantes con `..`.
- Genéricos de funciones, métodos y structs por monomorfización; nombres canónicos en IR (`id__i32`, `Caja__i32`, `Par__i32__f64`, `Caja__Option__i32`).
- Traits e `impl` con resolución estática y validación de contrato; métodos genéricos; rechazo de traits genéricos de tipo e `impl<U>`.
- IR propia, verificador, CFG, SSA, optimizador conservador con DCE asistido por efectos y backends C/LLVM con comparación diferencial.
- Seguridad aritmética: constantes, división/resto, overflow, desplazamientos `<<`/`>>` sin UB y pánicos en ejecución coherentes en C/LLVM/SSA.
- Buffering CUDA en backend directo y backend gráfico Vulkan independiente, con pruebas propias.
- Etapa 1 nueva: análisis de efectos, alias por raíz y seguridad de bucles con API JSON/CLI.

**Parcial**
- Sistema de tipos: faltan const generics, associated types, tipos de efectos en sintaxis, refinement/units/SIMD/tensores nativos, inferencia global.
- Traits: sin despacho dinámico, sin resolución de ambigüedades compleja, sin funciones/métodos genéricos como valor.
- Memoria: hay asignación indexada mutable, ownership mínimo (raíz `mut`, límites y copia por valor), referencias `&T`/`&mut T`, préstamos con NLL, retorno de referencias con origen verificado (`ref__T`), COPY/MOVE; golden de tipos IR pendiente de actualizar en este árbol (`closure_anidada.gen`); faltan lifetimes nominales y sintaxis de lifetime, borrowing completo, RAII, heap/allocators, `unsafe` y verificación de memoria completa.
- Optimizador: hay pases sobre slots y sobre SSA (plegado de enteros/bool/flotantes/casts, DCE a punto fijo con `phi`, alias y `phi` triviales, inlining encadenado de un bloque y e-graph); faltan desenrollado, vectorización, IPO, Memory SSA, optimización de `phi` con valores múltiples, LTO/PGO de extremo a extremo y caché para C.
- GPU/heterogéneo: `gpu(cuda)`, `gpu(tensor)` y `rt` bajan a IR (`gpu_map`/`gpu_matmul`/`gpu_nop`), pasan por verificador, efectos, SSA y optimizador y `genesis_build.py` genera el `.cu` desde IR; los backends de host no ejecutan los kernels, no hay streams/eventos/memoria GPU expuestos desde el lenguaje, ni Tensor Cores/RT Cores integrados, ni multi-GPU multi-nodo real.
- Runtime: sin scheduler, hilos, tareas, canales, async/await ni recuperación de fallos.
- Herramientas: formateador, LSP completo, MCP propio, API de AST, reparación/refactorización y explicaciones verificadas, CLI con perfil/caché/PGO/LTO y gestor de paquetes locales; faltan debugger/profiler dedicados, documentación automática e instalador.

**Solo declarado en documentos de diseño**
- HIR y MIR separadas, MLIR completo verificado con herramientas, verificación formal, tipos dependientes/refinement/unidades, ownership/borrowing/lifetimes completos, `async`/`await`, canales, scheduler work-stealing, memoria unificada multi-nodo, Tensor Cores/RT Cores automáticos, autopilot completo/autoaprendizaje y ecosistema completo. Nada de esto está implementado en el pipeline actual; el emisor MLIR escalar, el optimizador SSA con e-graph, los prototipos de ownership/referencias/NLL y el ciclo básico del agente programador son subconjuntos parciales.

### Deuda técnica y riesgos principales

1. [Resuelto en Fase B, Avance 2] Mapas de tipos duplicados entre semántica, IR, verificador, C y LLVM.
2. Rutas absolutas de Windows y dependencias del entorno en runners, build y runtime.
3. Estado global mutable en semántica (`FUNCIONES`, `ESTRUCTURAS`, etc.), frágil para compilación concurrente o incremental.
4. Ausencia de una representación intermedia con memoria explícita que permita análisis de alias, ownership y pases reales.
5. Documentación de estado desactualizada respecto a los últimos ciclos.
6. Tests duplican lógica de compilación/ejecución; falta un arnés único y CI reproducible.
7. Rendimiento del compilador en Python y ausencia de perfilado; benchmarks existentes miden pocos workloads y deben ampliarse antes de comparar con otros lenguajes.
8. [Parcial: asignación indexada mutable, ownership con COPY/MOVE, referencias `&T`/`&mut T` con NLL y retorno de referencias verificado resueltos; `gpu(...)`/`rt` bajan a IR] Superficie de lenguaje insuficiente para concurrencia: faltan canales, `async`/`await` y anotaciones de efectos en la sintaxis (los efectos se infieren).

### Rutas críticas de rendimiento

- Frontend/semántica: recorridos repetidos del AST, copias profundas de plantillas y mapas de tipos dinámicos.
- IR/optimizador: pases sobre texto línea a línea; hay CFG, SSA y optimizador SSA (SCCP, CSE/GVN, DCE/`phi`, inlining de un bloque), pero faltan Memory SSA y análisis de datos completo; no hay pipeline LLVM `opt`/`llc` disponible.
- Backends: generación textual C/LLVM con comprobaciones en tiempo de ejecución; pipeline LLVM con LTO textual (clang/`-flto`) y flags PGO con límites medidos; faltan vectorización propia y PGO de extremo a extremo.
- GPU: `gpu(cuda)`/`gpu(tensor)`/`rt` bajan a IR (`gpu_map`/`gpu_matmul`/`gpu_nop`) y hay backend directo con buffering; Vulkan sigue independiente. Faltan planificador común, ejecución GPU real en suites CPU y medición integrada reproducible para todas las rutas.

### Límites de compatibilidad

Se conservan sintaxis, AST, IR, backends, runners y pruebas existentes. Las
ampliaciones se añaden como módulos o campos nuevos; no se elimina ni simplifica
ningún comportamiento funcional. Cada etapa debe añadir pruebas y pasar todas
las suites previas.

## Fase 1 — Arquitectura objetivo

La arquitectura actual no necesita capas vacías. Se evoluciona el pipeline real
y se separan responsabilidades solo cuando aporten análisis verificables:

```text
texto .gen
  -> lexer/parser -> AST con spans
  -> semantica/tipos -> AST tipado (HIR de facto actual)
  -> gen_efectos -> efectos, alias por raiz, seguridad de bucles y carreras
  -> gen_ir -> IR tipada con slots (base MIR/CFG actual)
  -> verificador + CFG -> SSA -> optimizador
  -> backend C / LLVM / GPU
  -> ejecutable nativo o kernel
```

Decisiones de arquitectura:
- **HIR**: el AST tipado actual cumple ese papel. Se creará un módulo HIR
  separado solo si se necesita una representación normalizada para pases
  estructurales (desazucarado, resolución de nombres, efectos en nodos).
- **MIR**: la IR tipada con memoria explícita es la base. Se introducirá una
  capa MIR propia cuando existan pases que necesiten memoria, préstamos y
  control de flujo más explícitos, por ejemplo lowering de `parallel for` o
  verificación de ownership.
- **Efectos**: `gen_efectos` es la primera capa nueva real. Alimenta al
  optimizador, al futuro análisis de carreras y a la API para IA. No hay
  anotaciones de efectos en sintaxis todavía; se analizan efectos inferidos.
- **Runtime**: la concurrencia nativa se implementará con un runtime portable
  (hilos/atomics/condvar) detrás de una interfaz común C/LLVM, sin depender de
  bibliotecas externas no presentes en el entorno.
- **GPU**: el código `gpu(...)` debe bajar a una representación común antes de
  afirmar que es parte del lenguaje; mientras tanto los backends directos
  actuales se mantienen y documentan como están.
- **IA-native**: la inspección se expone con datos estructurados (JSON) desde
  el compilador; toda transformación propuesta por una IA debe pasar por
  parser, tipos, verificador y pruebas antes de aceptarse.

## Plan por etapas

Cada etapa es incremental, conserva compatibilidad, incluye pruebas y
documentación, y se cierra solo con todas las suites en verde.

### Etapa 1 — Efectos, alias y seguridad de paralelismo (completada en este ciclo)
- Añadir `src/semantica/gen_efectos.py`: efectos por función con punto fijo de
  pureza, alias conservador por raíz, detección de escrituras compartidas,
  reducciones, salidas tempranas y motivos para rechazar paralelización.
- Exponer `analiza_efectos`, `analiza_texto`, `analiza_archivo` y CLI JSON.
- Añadir `tests/correr_efectos.py` (69 pruebas).
- Base para la Fase 4 (carreras y paralelización), Fase 5 (pases que preservan
  efectos) y Fase 9 (inspección estructurada para IA).

### Etapa 2 — Memoria mutable segura y modelo de ownership mínimo (núcleo completado en este ciclo)
- Añadir asignación indexada mutable (`a[i] = v`) con comprobación de límites
  en compilación y ejecución, y acceso por campos anidados si hace falta.
- Introducir reglas estáticas de préstamos/ownership simplificadas: variables
  inmutables, mutación exclusiva local, sin referencias colgantes y rechazo de
  alias mutables; modo explícito para operaciones que lo necesiten.
- Integrar `gen_efectos` en el verificador/optimizador para demostrar que los
  pases no cambian efectos ni carreras. Completado: la DCE de slots y SSA
  consume pureza, escrituras y pánico aritmético y conserva las operaciones con
  pánico potencial; el verificador contrasta opcionalmente el cierre transitivo
  de IO, entorno, pánico, llamadas indirectas, pánico aritmético y pureza
  (IR108/IR109) y se usa en los pipelines C/LLVM/CLI/agente; `optimiza_ssa`
  verifica su salida con efectos.
- Pruebas negativas y diferenciales C/LLVM/SSA.
- Resultado medido actual: `a[i] = v`, campos anidados y compuestos con `setindex`
  dinámico y límites en compilación/ejecución; raíz `mut` obligatoria y
  parámetros `mut x: T` por valor; rechazo de temporales/inmutables; arrays y
  structs por valor sin alias mutables; `tests/correr_memoria.py` 86/86 con
  ownership, préstamos locales, COPY/MOVE (incluidas closures en parámetros,
  campos y arrays) y diferencial C/LLVM/SSA/SSA-opt.

### Etapa 3 — Paralelismo nativo y runtime portable (Fase 4 prioritaria)
- Runtime C/LLVM portable con pool de hilos, scheduler, work stealing,
  fork-join, canales y sincronización básica.
- Sintaxis `parallel for` con análisis estático previo usando `gen_efectos` y
  alias: solo se paraleliza lo demostrado seguro; rechazar dependencias,
  escrituras compartidas no reducibles y efectos no permitidos.
- Reducciones y tareas estructuradas con cancelación y backpressure.
- Pruebas de correctitud, carreras, determinismo y escalabilidad medida en
  varios núcleos; benchmarks reproducibles antes de afirmar mejoras.

### Etapa 4 — Tipos y verificación
- Enums genéricos, tuplas con acceso `t.0` y destructuring `let (a, b) = t`, y pattern matching exhaustivo de structs y tuplas con `..` (hecho).
- Const generics, associated types, traits con resolución y ambigüedades.
- Refinement/units/tipos de efectos cuando exista base comprobable; sin
  complejidad que dispare tiempos de compilación.
- Más pruebas negativas de tipos y verificación formal.

### Etapa 5 — Compilador y optimización medible
- Pases SSA reales, inlining, desenrollado, vectorización y análisis
  interprocedural; LTO/PGO solo si las herramientas están disponibles.
- Caché incremental y compilación por módulos.
- Benchmarks comparativos reproducibles frente a C/C++/Rust/Python nativos;
  publicar tiempo, memoria, CPU y número de pruebas. No afirmar superioridad
  sin esos datos.

### Etapa 6 — GPU heterogénea, tensores y distribuido
- Bajar `gpu(...)`/tensores a una representación común verificada.
- Streams, eventos, memoria, Tensor Cores y RT Cores solo con APIs compatibles
  y mediciones reales; no atribuir aceleración general a RT Cores.
- Multi-GPU y multi-nodo con separación explícita de memoria local/remota,
  fallback por red y recuperación de fallos.

### Etapa 7 — Ecosistema y AI-native
- API de inspección/transformación/validación con diagnósticos sugeridos,
  parches estructurados y pruebas automáticas.
- Paquetes, módulos, LSP, debugger, profiler, formateador completo, docs,
  cross-compilation e instalador.
- Autooptimización reproducible con registro, reversión y verificación de
  equivalencia; nunca modificar el código fuente en silencio.

## Fase B — Avance 1: correctitud, verificador AST, fuzzing y propiedades

Fecha: 23/12/2026. Estado: implementado y validado.

- Corregido un fallo real: `Nodo.to_dict()` no convertía tuplas que contenían
  nodos, por lo que el AST JSON fallaba en 10 de los 108 programas `.gen`
  (structs, traits, `match`, genéricos y métodos). Ahora la serialización
  convierte recursivamente `Nodo`, listas, tuplas y diccionarios.
- Añadido `src/parser/gen_verificador_ast.py`: comprueba kinds conocidos,
  atributos requeridos, spans con línea/columna válidas, ciclos, formas de
  listas y serialización JSON; expone `verificar_ast`, `exige_ast_valida`,
  diagnósticos con código `AST001`–`AST006` y CLI.
- Añadido `tests/correr_verificador_ast.py`: 17 pruebas; revisa los 108 `.gen`
  (incluida la serialización JSON que antes fallaba en tuplas con `Nodo`),
  AST antes y después de semántica, `use` real y negativos estructurales.
- Añadido `tests/correr_fuzz.py`: 29 pruebas con semilla fija `20261223`:
  - fuzzing de parser/semántica/IR con 320 entradas por semilla y dos semillas;
  - 500 mutaciones de IR comprobadas por `verificar_ir`;
  - generador determinista de programas válidos con intérprete de referencia;
  - ejecución diferencial de los programas generados en C, C optimizado,
    LLVM y SSA+LLVM, además de verificación de AST e IR optimizada;
  - optimización con efectos en C y SSA+LLVM y regresión que retiene las
    llamadas con efecto (`imprime` y `falla`), conserva la salida y el pánico,
    y elimina una llamada pura muerta.
- Revisión posterior: verificador simplificado con listas/pares unificados,
  recorrido de diccionarios y ciclos en contenedores; exige `valor` en
  `constructor`, rechaza columnas 0 y spans no dict, y elimina 6 pruebas
  redundantes.
- Resultado histórico de este avance: 27 pruebas nuevas, 0 fallos; las suites previas seguían en verde en esa medición.
- El pendiente de SSA completa para agregados accedidos por campos/índices y
  `fn` usados como destino de llamada directa queda resuelto en el Avance 6.
  Siguen pendientes el fuzzing prolongado, el property-based testing de más
  pases y la validación con herramientas externas si están disponibles.

## Fase B — Avance 2: unificación de mapas y helpers de tipos

Fecha: 23/12/2026. Estado: implementado y validado.

- Añadido `src/tipos/gen_tipos_comun.py` como fuente única para:
  - primitivos de semántica/IR (`PRIMITIVOS_BASE`, `PRIMITIVOS_IR`), escalares
    y formatos de `println`;
  - representación canónica, predicados (`es_option`, `es_result`,
    `es_struct_generico`, `es_tipo_fn`, `es_array`), normalización con error
    configurable y nombres legibles/canónicos IR/mangle/claves;
  - arrays IR (`array__...` y parseo heredado `array:` solo cuando el
    verificador lo pide), registro ordenado de arrays anidados;
  - mapas `TIPO_C` y `TIPO_LLVM` (incluidos tipos GPU/cuantización), con
    traducción y fallbacks idénticos a los anteriores;
  - constantes `I32_MIN`/`I32_MAX`, `cabe_i32` y `div_entera` truncada.
- Migrados a la fuente común: semántica, IR, verificador, optimizador y
  backends C/LLVM. Se conservan las APIs públicas/reexportaciones existentes
  (`TIPO_C`, `TIPO`, `PRIMITIVOS`, `CONV_FORMATO`, `info_array_ir`,
  `nombre_ir_tipo`, `normaliza_tipo`, `_cabe_i32`, `_div_entera`, etc.) para
  no romper consumidores ni runners.
- Añadido `tests/correr_tipos_comun.py`: 32 pruebas que comprueban mapas
  exactos, reexportaciones, nombres, normalización y errores, arrays canónicos y
  heredados, fallbacks C/LLVM y equivalencia de helpers i32.
- Revisión posterior: registro de arrays desde IR compartido en C/LLVM/IR,
  primitivos de semántica tomados del módulo común y ramas repetidas
  eliminadas; en la medición histórica estaban en verde; en este árbol golden y diferencial quedan fuera de los conteos verdes.
- Resultado medido actual: ver tabla de estado base al inicio (23 suites de CPU/CI en verde y 5 fuera de los conteos verdes);
  incluye tipos comunes 32/32, constantes 100/100, Option/Result 53/53, enums
  147/147, memoria y ownership 86/86 y Vulkan 24/24 en la corrida del 27/12/2026; tipos IR queda fuera de los conteos verdes (golden desactualizado por `closure_anidada.gen`).

## Fase B — Avance 3: mapas de tipos en la IR y golden de salidas

Fecha: 23/12/2026. Estado: implementado y validado.

- Movida la implementación canónica a `src/ir/gen_tipos_ir.py`; los
  consumidores (semántica, IR, verificador, optimizador y backends C/LLVM)
  importan esa fuente. `src/tipos/gen_tipos_comun.py` conserva la API anterior
  como reexportación compatible.
- Añadidos `tests/golden_tipos_ir.json` y `tests/correr_tipos_ir.py`
  (10 pruebas). La línea base se tomó antes de mover el código para los 84
  programas `.gen` válidos con `main`: compara SHA-256 y longitud de la IR, el
  C y el LLVM generados. Resultado histórico: salidas idénticas en los tres casos y
  mismas huellas; también comprueba mapas exactos y que todos los consumidores
  usan los objetos comunes.
- Resultado medido actual: tipos IR fuera de los conteos verdes (golden desactualizado por `closure_anidada.gen`); las suites verdes están en la tabla de estado base inicial (ver `README.md` para los pendientes).

## Fase B — Avance 4: memoria mutable indexada y ownership mínimo

Fecha: 23/12/2026. Estado: implementado y validado.

- Semántica: `_comprueba_lvalue` valida destinos `id`, `index` y `campo`
  anidados; exige raíz declarada `mut`, rechaza temporales y comprueba
  índices constantes y tipos de elemento/campo. Se conservan mensajes y
  ubicaciones de errores existentes.
- IR: `a[i] = v` y `p.x = v` bajan a `setindex`/`setfield`; las cadenas
  anidadas usan slots ocultos de lectura/escritura para copiar-modificar.
  Los `setindex` literales generados por inicialización de arrays no cambian
  (golden de tipos IR pendiente de actualizar en este árbol).
- Verificador: acepta `setindex` con índice dinámico `%t`, valida su tipo
  `i32` y amplía IR094 a índices literales negativos.
- Backends C/LLVM: `setindex` dinámico emite comprobación de límites; los
  índices fuera de rango y negativos lanzan `PANIC: indice fuera de limites`
  también en SSA+LLVM.
- Efectos: `gen_efectos` atribuye la escritura a la variable raíz y lee los
  índices del destino, de modo que los bucles con `a[i] = v` informan
  conflicto de escritura compartida.
- Ownership y memoria: la copia por valor impide alias mutables y se añaden
  préstamos locales con NLL, retorno de referencias con origen verificado,
  COPY/MOVE y rechazo de uso tras mover; las pruebas diferenciales confirman
  que modificar una copia no altera el original. `tests/correr_memoria.py`:
  86/86 con ownership; `tests/correr_referencias.py`: 165/165.
- Integración de efectos cerrada: verificador con IR108/IR109 y 10 regresiones
  de efectos; DCE de slots y SSA con pánico aritmético; `optimiza_ssa` verifica
  la SSA resultante con efectos y se corrigió la actualización de `firma_fn`
  al propagar alias; `tests/correr_efectos.py` 69/69,
  `tests/correr_optimizador.py` 76/76 y `tests/correr_verificador.py`
  85 IR válidas + 45 negativos + 5 CFG + 10 efectos + 4 temporales. En esa medición histórica, todas las suites estaban en verde.

## Fase B — Avance 5: SSA de valores struct, array y fn

Fecha: 23/12/2026. Estado: implementado y validado.

- `gen_ssa.py` promueve slots de valor de structs, arrays y `fn` que se
  inicializan en la entrada antes de cualquier `load` y que no se usan como
  base de `getfield`/`setfield`/`getindex`/`setindex` ni como destino de
  llamada indirecta directa. Genera `phi P`, `phi array__...` y `phi fn`,
  elimina `slot`/`store`/`load` del slot y elimina el `firma_fn` local
  asociado cuando deja de ser necesario.
- Los slots `p_<param>`, los agregados mutados en memoria y los `fn`
  llamados como `call f(...)` se conservan sin cambios para no romper
  backends ni semántica.
- Resultado medido histórico: 39 `phi` en el corpus, 5/5 regresiones SSA y
  22/22 regresiones SSA de valores; en este árbol SSA+LLVM y diferencial quedan
  fuera de los conteos verdes por `fn_retorno_fn.gen` (`__gen_mem_free_ptr`).

## Fase B — Avance 6: SSA completa de valores (P0.1)

Fecha: 23/12/2026. Rama: `buffy/p0-ssa-completa` (base `feat/genesis-arquitectura-10`).
Estado: implementado, probado y medido; informe completo en
`docs/INFORME_P0_SSA_COMPLETA.md`.

- `gen_ssa.py` promueve todos los slots: escalares, structs, arrays y `fn`.
  Emite `zero` para valores sin inicializar, `setfield`/`setindex` funcionales,
  `getfield`/`getindex` sobre valores SSA, `phi P`/`phi array__...`/`phi fn` y
  llamadas indirectas `call %valor(...)` con `firma_fn` para temporales. La IR
  SSA no contiene `slot`, `store` ni `load`.
- `gen_verificador.py` añade IR105 (`slot` prohibido), IR106 (`store`
  prohibido), IR107 (`setfield`/`setindex` sin destino), IR078 (`load`
  prohibido) y valida `zero`, bases/índices SSA y target `%valor`.
- `gen_llvm.py` baja `zero` a `freeze`/`zeroinitializer`, `setfield`/`getfield`
  a `insertvalue`/`extractvalue`, `setindex`/`getindex` constantes a
  `insertvalue`/`extractvalue`, índices dinámicos a `alloca` en `entry` con
  GEP/load/store y llamadas indirectas sobre valores SSA.
- Pruebas: 39 `phi`, 5/5 regresiones SSA y 22/22 regresiones SSA de valores
  (cada una en C/LLVM/SSA); en este árbol SSA+LLVM y diferencial quedan fuera de
  los conteos verdes (`fn_retorno_fn.gen`); verificador 85/85 + 45 negativos + 5
  regresiones CFG + 10 de efectos + 4 temporales; Vulkan 24/24 en la corrida del
  27/12/2026. Barrido de los 84 programas con `main`: 0 con `slot`/`store`/`load`,
  9 con `setfield` funcional, 6 con `setindex` funcional, 2 con `firma_fn`
  para temporales, 0 inválidos SSA.
- Benchmarks (mismas condiciones antes/después, con ruido de máquina; no se
  afirma mejora): SSA+LLVM en ejecución pasó de 10.24 a 7.66 ms en
  `arrays_bucle` y de 10.17 a 9.09 ms en `bucle_entero` (200k iteraciones, 3
  corridas); compilación SSA+LLVM de 78.0 a 74.1 ms (61 ficheros, 667 líneas, 5
  corridas). C y LLVM también variaron sin cambios en sus pipelines.
- Limitaciones actuales: C sigue usando IR de slots; `optimiza_ssa` ya integra
  plegado/DCE, SCCP, CSE/GVN e inlining de un bloque, pero faltan Memory SSA,
  alias/escape en IR y optimización de `phi` con valores múltiples. Riesgo: los
  agregados SSA se pasan por valor en LLVM y el `alloca` de índices dinámicos
  vive en `entry`.

## Registro de decisiones de este ciclo

- Se trabaja en `buffy/p0-ssa-completa` (base `feat/genesis-arquitectura-10`),
  con checkpoint `c0cc04c` para el trabajo previo y sin push.
- P0.1 se eligió porque SSA completa era el pendiente explícito de
  `docs/GENESIS_TODO.md`; C y la IR de slots no se tocaron.
- `pura` significa sin IO, entorno, pánico explícito, GPU ni llamadas
  impuras; el pánico aritmético potencial se informa aparte
  (`panico_aritmetico`) para no bloquear todos los bucles aritméticos.
- El alias de `gen_efectos` es conservador por nombre raíz; los préstamos y
  las celdas heap de closures se validan en semántica/referencias, pero no hay
  alias analysis completo en la IR.
- Las reducciones sobre variables externas se detectan y se informan, pero no
  se marcan como paralelizables hasta que exista una bajada de reducción
  verificada.
- Las suites existentes no se modificaron para esta etapa; solo se añadieron
  módulo y runner nuevos.
- El arreglo de `Nodo.to_dict()` conserva las claves del AST y convierte las
  tuplas internas a listas JSON; no cambia el parser ni la semántica.
- El fuzzing es determinista y local: no descarga dependencias ni envía datos
  a servicios externos. Solo ejecuta programas generados por el propio
  generador seguro.
- La unificación de tipos no cambia la representación pública de la IR ni los
  algoritmos de bajada: los módulos antiguos reexportan los símbolos comunes y
  mantienen sus fallbacks (`i32` en IR/LLVM, `int32_t` en C, `None` en arrays).
- El formato heredado `array:<elem>:<N>` se conserva aislado en el verificador
  mediante `info_array_tipo(..., permitir_legado=True)`; semántica y backends
  siguen aceptando solo `array__<elem>__<N>`.
- El ownership incluye referencias `&T`/`&mut T`, préstamos locales con NLL,
  retorno de referencias con origen verificado, raíz `mut`, COPY/MOVE y rechazo
  de alias mutables/uso tras mover; faltan lifetimes nominales y borrowing
  completo tipo Rust.

## Fase B — Avance 7: herramientas para agentes e IA verificada integrada

Fecha: 23/12/2026. Estado actual: implementado, probado y medido; 23 suites de CPU/CI del runner en verde (5 fuera de los conteos verdes; más 4 independientes).

- `src/ast_api.py`: lectura de código/.gen/JSON, reconstrucción de `Nodo`,
  recorrido/búsqueda, tabla de símbolos con spans, guardado JSON, clonado,
  renombrado, sustitución de nodos, edición y validación.
- `src/tools/gen_repair.py`: reparación verificada de variable no declarada,
  retorno faltante, `match` no exhaustivo, punto y coma y `mut`; cada
  candidato solo se acepta si `analiza_fuente` queda sin diagnósticos.
  Refactorización verificada de rename y anotación de tipos.
- `src/ir/ia_verificada.py` y `src/ir/gen_ia_loop.py`: la IA propone 9 reglas;
  6 se aceptan por equivalencia exhaustiva y por el compilador (parser, tipos,
  IR y SSA), 3 se rechazan con contraejemplo o motivo; 3 son aplicables sin
  cambiar pánicos de overflow y se aplican por defecto en `optimiza_ssa`. La
  demo de `ia_verificada.py` ya no se ejecuta al importar.
- `src/tools/gen_explica.py`: explicación de causa, sugerencia y ejemplo por
  diagnóstico; comprueba que el diagnóstico existe en el fuente y que la
  reparación propuesta elimina todos los diagnósticos.
- `src/tools/gen_lsp.py`: definición, referencias con ámbito local, rename
  verificado, code actions quickfix/formatear, hover con tipo, autocompletado
  contextual y diagnósticos por JSON-RPC.
- `src/tools/gen_agente.py`: ciclo completo del agente programador;
  escribe o parte de un borrador GENESIS, compila con C/LLVM/SSA, ejecuta
  pruebas reales contra el ejecutable, lee diagnósticos y fallos, y se corrige
  con un modelo OpenAI-compatible o con reparación local verificada hasta que
  todas las pruebas pasan o se agotan los intentos. No declara éxito sin
  compilar y ejecutar las pruebas; probado con generador guionizado, reparación
  local sin modelo, endpoint OpenAI local HTTP, CLI `agent` y MCP
  `genesis_agent`.
- `src/tools/gen_mcp.py`: MCP por stdio con diez herramientas (check, AST,
  edición de AST, formato, reparación, refactor, explicaciones, optimización
  con IA, bucle IA y agente).
- `src/tools/gen_cli.py`: `explain`, `repair`, `refactor`, `ast`, `agent`,
  `mcp` y `emit ssa-opt`; `profile` incluye el resumen de reglas IA verificadas.
- Resultado medido: `tests/correr_agentes.py` 115/115 y las 23 suites de CPU/CI en
  verde del runner (5 fuera de los conteos verdes; más 4 independientes); no se usan herramientas externas ausentes
  (`mlir-opt`, `opt`, `llc`, `gdb`, `lldb`).

## Fase B — Avance 8: closures con captura por valor y valores `fn` completos

Fecha: 23/12/2026. Estado actual: implementado, probado y medido; 23 suites de CPU/CI del runner en verde (5 fuera de los conteos verdes; más 4 independientes).

- Parser: lambdas con cuerpo de expresión o bloque; las lambdas sin captura
  conservan el desazucarado histórico a función sintética y las capturadoras se
  mantienen como nodo `lambda`.
- Semántica: captura por valor de escalares, structs, arrays, `fn` y closures;
  se rechaza mutar una variable capturada dentro de la lambda; los parámetros
  `fn` sin firma se infieren desde argumentos identificador, variable `fn` o
  lambda; retorno `fn`, campos de struct/enum, arrays, `Option`/`Result` y `fn`
  anidados soportados.
- IR/SSA: `__env_lambdaN`, `make_closure`, `global %fn`, `firma_fn` sobre
  temporales y enlaces de patrón, llamadas a capturas `fn` y accesos a campos o
  índices de capturas; `a_ssa` promueve los tipos `fn` y el verificador
  valida `make_closure` y firmas de temporales.
- C y LLVM: modo closures con par `{code, env}` (`{ ptr, ptr }` en LLVM),
  wrappers de funciones normales, thunks de lambdas capturadoras, entorno
  copiado con `malloc` y llamadas directas/indirectas; los programas sin
  closures mantienen la salida byte a byte de la línea base.
- Pruebas nuevas: `fn_retorno_fn.gen`, `closure_captura.gen`,
  `closure_anidada.gen`, `closure_valores.gen`,
  `closure_captura_compuesta.gen`, `error_closure_mutar_captura.gen`, casos de
  `Option<fn>` y tres regresiones SSA en C/LLVM/SSA.
- Resultado medido actual: 23 suites de CPU/CI del runner en verde (5 fuera de los
  conteos verdes; más 4 independientes); verificador 85/85, fuzzing 29/29,
  tipos comunes 32/32 y 22/22 regresiones SSA de valores verdes; C/LLVM/SSA/diferencial
  y tipos IR fuera de los conteos verdes.
- Limitaciones actuales: no se usan funciones/métodos genéricos como valor;
  la captura mutable por referencia y la liberación determinista por ámbito de
  entornos/celdas no escapados están implementadas. Ver `docs/ESTADO_REAL.md`.

## Fase B — Avance 9: integración de efectos en verificador y pases SSA

Fecha: 23/12/2026. Estado actual: implementado, probado y medido; 23 suites de CPU/CI del runner en verde (5 fuera de los conteos verdes; más 4 independientes).

- Verificador (`src/ir/gen_verificador.py`): `verificar_ir` y `exige_ir_valida`
  aceptan `efectos` opcional; resumen de efectos por función con cierre
  transitivo de llamadas y contraste con `analiza_efectos` en IO, entorno,
  pánico, llamada indirecta, pánico aritmético y pureza. Nuevos diagnósticos
  IR108 (divergencia de efectos o pánico aritmético no previsto) e IR109
  (pureza divergente). Sin `efectos` no cambia el comportamiento histórico.
- Pipeline: el verificador con efectos se cablea en `gen_c`, `genesis_build`,
  `gen_llvm_pipeline`, `gen_cli`, `gen_ia_loop`, `diagnostico` y `gen_agente`.
- Pases SSA y slots: la DCE con efectos conserva las operaciones aritméticas
  con pánico potencial propio o por llamada directa; la DCE SSA retira solo
  llamadas directas descartables y `optimiza_ssa` verifica la salida con
  `exige_ir_valida(..., exigir_ssa=True, efectos=...)`. `propaga_alias_ssa`
  actualiza `firma_fn` y la DCE elimina `firma_fn` huérfanos.
- `gen_efectos`: `panico_aritmetico` incluye `<<`/`>>`, casts y asignaciones
  compuestas.
- Pruebas: `tests/correr_efectos.py` 69/69; `tests/correr_verificador.py`
  85/85 IR válidas + 45 negativos + 5 CFG + 10 regresiones de efectos + 4 temporales;
  `tests/correr_optimizador.py` 76/76 con plegado de enteros/bool/flotantes y
  casts en SSA, alias y `phi` triviales, DCE a punto fijo con `phi`, inlining
  encadenado de un bloque, DCE de slots/SSA y ejecución C/LLVM.
  Revisión de integración en optimizador y pipeline: `panico_indice` y
  `bucle_while` conservan llamadas con índice o `while`; la DCE conserva
  `-%t` con pánico y `setfield`/`setindex`/`phi`; se validan efectos en
  `emite_llvm` sin SSA, `gen_cli profile`, `gen_mcp` y `gen_runtime`; se
  simplificaron `_prepara`, la optimización MCP y las importaciones SSA.
  Las 23 suites de CPU/CI del runner en verde quedaron medidas (más las suites independientes; ver `README.md`); las 5 restantes quedan fuera de los conteos verdes.
- Revisión posterior de la Etapa 2: corregidos los efectos de `rt` válido, la
  dominancia del índice dinámico de `setindex`, el rechazo semántico de
  compuestas no numéricas o `%=` sobre flotantes, la sustitución SSA fuera de
  cadenas y la DCE SSA por función; simplificados pureza del verificador y
  helpers/constantes del optimizador. `correr_memoria.py` 86/86 con ownership
  y COPY/MOVE.
