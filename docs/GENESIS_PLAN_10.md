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
| C (`correr_tests.py`) | 83 tests · 0 fallos |
| LLVM (`correr_tests_llvm.py`) | 83 OK · 0 fallos · 0 no soportados · regresiones 7/7 |
| SSA+LLVM (`correr_tests_ssa.py`) | 83 OK · 0 fallos · 30 `phi` · regresiones 4/4 · valores 11/11 |
| Diferencial (`correr_diferencial.py`) | 83/83 C vs LLVM vs SSA+LLVM · argv 1/1 |
| Verificador (`correr_verificador.py`) | 61/61 IR válidas normal y optimizada · 38 negativos · 4 regresiones CFG |
| Optimizador (`correr_optimizador.py`) | 39/39 · DCE asistido por efectos y compatibilidad sin efectos |
| Constantes (`correr_constantes.py`) | 85/85 · incluye IR104, bordes 0/31 de `<<`/`>>`, desbordamiento/negativos definidos sin UB y pánicos de desplazamientos y casts flotante→i32 |
| Genéricos y structs genéricos (`correr_genericos.py`) | 111/111 |
| `Option`/`Result` y `?` (`correr_option_result.py`) | 53/53 |
| Enums (`correr_enums.py`) | 65/65 |
| Verificador AST (`correr_verificador_ast.py`) | 17/17 |
| Fuzzing y propiedades (`correr_fuzz.py`) | 10/10 |
| Tipos comunes (`correr_tipos_comun.py`) | 31/31 |
| Tipos IR (`correr_tipos_ir.py`) | 9/9 · golden 60/60 |
| Span del AST (`correr_span.py`) | OK |
| Buffering GPU (`correr_gpu_buffering.py`) | 47/47 (incluye `adaptive` y `--reeval` en biblioteca y `gpu(cuda)`) |
| Gráficos Vulkan (`correr_graphics_vulkan.py`) | 20/20 en la corrida del 23/12/2026 |
| Efectos y paralelismo (`correr_efectos.py`) | 56/56 (etapa 1 de este plan) |
| Memoria mutable y ownership mínimo (`correr_memoria.py`) | 22/22 (etapa 2 de este plan) |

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
| Efectos y alias | `src/semantica/gen_efectos.py` | 551 | Análisis estático de pureza, IO, entorno, pánico explícito, pánico aritmético, GPU, llamadas directas/indirectas, lecturas/escrituras por raíz y seguridad conservadora de bucles; API JSON y CLI |
| IR tipada | `src/ir/gen_ir.py` | 1015 | IR textual de tres direcciones con slots, etiquetas, saltos, llamadas, structs, arrays, `getfield`/`setfield`, `getindex`/`setindex`, `global`/`firma_fn`, `printf`, `phi` |
| CFG y dominancia | `src/ir/gen_cfg.py` | 209 | Bloques, aristas, dominadores, `idom`, fronteras de dominancia |
| SSA | `src/ir/gen_ssa.py` | 420 | Cytron con `phi` para todos los slots (escalares, structs, arrays y `fn`); `zero`, `setfield`/`setindex` funcionales, `getfield`/`getindex` SSA, llamadas `call %valor` y `firma_fn`; sin `slot`/`load`/`store` |
| Verificador | `src/ir/gen_verificador.py` | 1100 | Invariantes de IR, tipos, dominancia, llamadas, `firma_fn`, límites de arrays y constantes, reglas SSA estrictas (IR078/IR105–IR107), `zero` y bases/índices SSA; acepta arrays canónicos y heredados `array:` |
| Optimizador | `src/ir/gen_opt.py` | 261 | Promoción conservadora de parámetros, plegado i32 sin overflow, propagación de copias conservadora y DCE seguro; DCE opcional con pureza/escrituras de `gen_efectos`; helpers i32 comunes |
| Backend C | `src/compiler/gen_c.py` | 617 | Traduce IR a C; comprobaciones de límites, división/resto y overflow en ejecución; compila con gcc; mapa `TIPO_C` común |
| Backend LLVM | `src/compiler/gen_llvm.py` | 1043 | Genera LLVM IR textual; `phi`, `zero` como `freeze`, `insertvalue`/`extractvalue`, `alloca` en `entry` para índices dinámicos, llamadas indirectas SSA, helpers de pánico; compila con clang; mapa `TIPO_LLVM` común |
| Build/runtime | `src/compiler/genesis_build.py`, `src/runtime/gen_runtime.py` | 201 | Build directo y reparto con rutas fijas de Windows/WinRM; no es un runtime paralelo ni portátil |
| GPU CUDA | `src/backends/cuda/` | 338 + C++ | `gpu(cuda)` directo con biblioteca de buffering; `gpu(tensor)` con plantilla `wmma` separada; no baja a la IR principal |
| Gráficos Vulkan | `src/backends/vulkan/` | C++/Python | Backend gráfico independiente: ventana Win32, swapchain, shaders SPIR-V, timings, entrada sintética; no integrado al lenguaje |
| Herramientas | `src/tools/` | 118 | Formateador mínimo y LSP básico (hover/completado); no tocan el pipeline de compilación |
| Prototipos de optimización | `src/ir/mini_egraph.py`, `mini_superoptimizador.py`, `stoke_mini.py`, `ia_verificada.py` | 378 | Prototipos aislados, no integrados ni usados por el compilador |

Total Python del pipeline principal más prototipos: ~7.700 líneas antes del
módulo de efectos.

### Implementado, parcial y solo declarado

**Implementado y probado**
- Frontend con AST estructurada, spans y errores con línea/columna.
- Tipos primitivos `i32`, `f32`, `f64`, `bool`, `str`, `void`; structs, structs genéricos, arrays fijos, `fn` como valor con firma, `Option`/`Result`, enums generales de usuario (incluidos genéricos; variantes unitarias, de tupla y de struct) con `match` exhaustivo, bindings y patrones de structs/variantes con `..`.
- Genéricos de funciones, métodos y structs por monomorfización; nombres canónicos en IR (`id__i32`, `Caja__i32`, `Par__i32__f64`, `Caja__Option__i32`).
- Traits e `impl` con resolución estática y validación de contrato; métodos genéricos; rechazo de traits genéricos de tipo e `impl<U>`.
- IR propia, verificador, CFG, SSA, optimizador conservador con DCE asistido por efectos y backends C/LLVM con comparación diferencial.
- Seguridad aritmética: constantes, división/resto, overflow, desplazamientos `<<`/`>>` sin UB y pánicos en ejecución coherentes en C/LLVM/SSA.
- Buffering CUDA en backend directo y backend gráfico Vulkan independiente, con pruebas propias.
- Etapa 1 nueva: análisis de efectos, alias por raíz y seguridad de bucles con API JSON/CLI.

**Parcial**
- Sistema de tipos: faltan tuplas como tipo, const generics, associated types, tipos de efectos en sintaxis, refinement/units/SIMD/tensores nativos, inferencia global.
- Traits: sin despacho dinámico, sin resolución de ambigüedades compleja, sin funciones/métodos genéricos como valor.
- Memoria: hay asignación indexada mutable y reglas mínimas de ownership (raíz `mut`, límites y copia por valor); faltan referencias, borrowing, lifetimes, RAII, heap/allocators, `unsafe` y verificación de memoria completa.
- Optimizador: solo sobre IR de slots; falta optimización SSA real, inlining, desenrollado, vectorización, IPO, LTO, PGO y caché incremental.
- GPU/heterogéneo: prototipos separados; `gpu(...)` no baja a la IR; no hay streams/eventos/memoria GPU desde el lenguaje, ni Tensor Cores/RT Cores integrados, ni multi-GPU multi-nodo real.
- Runtime: sin scheduler, hilos, tareas, canales, async/await ni recuperación de fallos.
- Herramientas: formateador y LSP mínimos; faltan debugger, profiler, gestor de paquetes, documentación automática e instalador.

**Solo declarado en documentos de diseño**
- HIR y MIR separadas, MLIR, verificación formal, tipos dependientes/refinement/unidades, ownership/borrowing/lifetimes, `async`/`await`, canales, scheduler work-stealing, memoria unificada multi-nodo, Tensor Cores/RT Cores automáticos, autopilot/autoaprendizaje y ecosistema completo. Nada de esto está implementado en el pipeline actual.

### Deuda técnica y riesgos principales

1. [Resuelto en Fase B, Avance 2] Mapas de tipos duplicados entre semántica, IR, verificador, C y LLVM.
2. Rutas absolutas de Windows y dependencias del entorno en runners, build y runtime.
3. Estado global mutable en semántica (`FUNCIONES`, `ESTRUCTURAS`, etc.), frágil para compilación concurrente o incremental.
4. Ausencia de una representación intermedia con memoria explícita que permita análisis de alias, ownership y pases reales.
5. Documentación de estado desactualizada respecto a los últimos ciclos.
6. Tests duplican lógica de compilación/ejecución; falta un arnés único y CI reproducible.
7. Rendimiento del compilador en Python y ausencia de perfilado; benchmarks existentes miden pocos workloads y deben ampliarse antes de comparar con otros lenguajes.
8. [Parcial: asignación indexada mutable resuelta en Etapa 2] Superficie de lenguaje insuficiente para concurrencia: no hay referencias, canales ni modelos de efectos en la sintaxis.

### Rutas críticas de rendimiento

- Frontend/semántica: recorridos repetidos del AST, copias profundas de plantillas y mapas de tipos dinámicos.
- IR/optimizador: pases sobre texto línea a línea, sin análisis de datos ni SSA; no hay pipeline LLVM `opt`/`llc` disponible.
- Backends: generación textual C/LLVM con comprobaciones en tiempo de ejecución; sin LTO/PGO/vectorización propia.
- GPU: caminos directos separados (`gpu(cuda)` con buffering, Vulkan independiente), sin planificador común ni medición integrada reproducible para todas las rutas.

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
- Añadir `tests/correr_efectos.py` (56 pruebas).
- Base para la Fase 4 (carreras y paralelización), Fase 5 (pases que preservan
  efectos) y Fase 9 (inspección estructurada para IA).

### Etapa 2 — Memoria mutable segura y modelo de ownership mínimo (núcleo completado en este ciclo)
- Añadir asignación indexada mutable (`a[i] = v`) con comprobación de límites
  en compilación y ejecución, y acceso por campos anidados si hace falta.
- Introducir reglas estáticas de préstamos/ownership simplificadas: variables
  inmutables, mutación exclusiva local, sin referencias colgantes y rechazo de
  alias mutables; modo explícito para operaciones que lo necesiten.
- Integrar `gen_efectos` en el verificador/optimizador para demostrar que los
  pases no cambian efectos ni carreras. (Parcial: el optimizador ya consume
  pureza y escrituras en la DCE desde `gen_c`, `genesis_build` y `gen_runtime`;
  falta llevar la información al verificador y a pases SSA.)
- Pruebas negativas y diferenciales C/LLVM/SSA.
- Resultado medido: `a[i] = v`, campos anidados y compuestos con `setindex`
  dinámico y límites en compilación/ejecución; raíz `mut` obligatoria y
  rechazo de temporales/inmutables; arrays y structs por valor sin alias
  mutables; `tests/correr_memoria.py` 22/22 y diferencial C/LLVM/SSA verde.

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
- Enums genéricos y pattern matching exhaustivo de structs con `..` (hecho); faltan tuplas.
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
  nodos, por lo que el AST JSON fallaba en 10 de los 83 programas `.gen`
  (structs, traits, `match`, genéricos y métodos). Ahora la serialización
  convierte recursivamente `Nodo`, listas, tuplas y diccionarios.
- Añadido `src/parser/gen_verificador_ast.py`: comprueba kinds conocidos,
  atributos requeridos, spans con línea/columna válidas, ciclos, formas de
  listas y serialización JSON; expone `verificar_ast`, `exige_ast_valida`,
  diagnósticos con código `AST001`–`AST006` y CLI.
- Añadido `tests/correr_verificador_ast.py`: 17 pruebas; revisa los 83 `.gen`
  (incluida la serialización JSON que antes fallaba en tuplas con `Nodo`),
  AST antes y después de semántica, `use` real y negativos estructurales.
- Añadido `tests/correr_fuzz.py`: 10 pruebas con semilla fija `20261223`:
  - fuzzing de parser/semántica/IR con 320 entradas por semilla y dos semillas;
  - 500 mutaciones de IR comprobadas por `verificar_ir`;
  - generador determinista de programas válidos con intérprete de referencia;
  - ejecución diferencial de los programas generados en C, C optimizado,
    LLVM y SSA+LLVM, además de verificación de AST e IR optimizada.
- Revisión posterior: verificador simplificado con listas/pares unificados,
  recorrido de diccionarios y ciclos en contenedores; exige `valor` en
  `constructor`, rechaza columnas 0 y spans no dict, y elimina 6 pruebas
  redundantes.
- Resultado: 27 pruebas nuevas, 0 fallos; las suites previas siguen en verde.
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
- Añadido `tests/correr_tipos_comun.py`: 31 pruebas que comprueban mapas
  exactos, reexportaciones, nombres, normalización y errores, arrays canónicos y
  heredados, fallbacks C/LLVM y equivalencia de helpers i32.
- Revisión posterior: registro de arrays desde IR compartido en C/LLVM/IR,
  primitivos de semántica tomados del módulo común y ramas repetidas
  eliminadas; golden 60/60 y diferencial 83/83 sin cambios.
- Resultado medido actual (19 suites): ver tabla de estado base al inicio;
  incluye tipos comunes 31/31, constantes 85/85, Option/Result 53/53, enums
  65/65, memoria y ownership 22/22, Vulkan 20/20 en la corrida del 23/12/2026 y tipos IR 9/9 (golden 60/60).

## Fase B — Avance 3: mapas de tipos en la IR y golden de salidas

Fecha: 23/12/2026. Estado: implementado y validado.

- Movida la implementación canónica a `src/ir/gen_tipos_ir.py`; los
  consumidores (semántica, IR, verificador, optimizador y backends C/LLVM)
  importan esa fuente. `src/tipos/gen_tipos_comun.py` conserva la API anterior
  como reexportación compatible.
- Añadidos `tests/golden_tipos_ir.json` y `tests/correr_tipos_ir.py`
  (9 pruebas). La línea base se tomó antes de mover el código para los 60
  programas `.gen` válidos con `main`: compara SHA-256 y longitud de la IR, el
  C y el LLVM generados. Resultado: 60/60 idénticos en las tres salidas y
  mismas huellas; también comprueba mapas exactos y que todos los consumidores
  usan los objetos comunes.
- Resultado medido actual: 9/9 en tipos IR (golden 60/60) y las 18 suites
  restantes sin fallos; ver tabla de estado base al inicio.

## Fase B — Avance 4: memoria mutable indexada y ownership mínimo

Fecha: 23/12/2026. Estado: implementado y validado.

- Semántica: `_comprueba_lvalue` valida destinos `id`, `index` y `campo`
  anidados; exige raíz declarada `mut`, rechaza temporales y comprueba
  índices constantes y tipos de elemento/campo. Se conservan mensajes y
  ubicaciones de errores existentes.
- IR: `a[i] = v` y `p.x = v` bajan a `setindex`/`setfield`; las cadenas
  anidadas usan slots ocultos de lectura/escritura para copiar-modificar.
  Los `setindex` literales generados por inicialización de arrays no cambian
  (golden 60/60 intacto).
- Verificador: acepta `setindex` con índice dinámico `%t`, valida su tipo
  `i32` y amplía IR094 a índices literales negativos.
- Backends C/LLVM: `setindex` dinámico emite comprobación de límites; los
  índices fuera de rango y negativos lanzan `PANIC: indice fuera de limites`
  también en SSA+LLVM.
- Efectos: `gen_efectos` atribuye la escritura a la variable raíz y lee los
  índices del destino, de modo que los bucles con `a[i] = v` informan
  conflicto de escritura compartida.
- Ownership mínimo: sin referencias ni punteros, la copia por valor impide
  alias mutables; las pruebas diferenciales confirman que modificar una copia
  no altera el original. `tests/correr_memoria.py`: 22 pruebas, 0 fallos.
- Pendiente de la etapa: integración de efectos en el verificador y en pases
  SSA (la DCE ya consume efectos desde el ciclo anterior).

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
- Resultado medido: `correr_tests_ssa.py` 83/83, 30 `phi` en el corpus,
  4/4 regresiones SSA y 7/7 regresiones SSA de valores; diferencial
  C/LLVM/SSA y resto de suites en verde.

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
- Pruebas: SSA+LLVM 83/83, 30 `phi`, 4/4 regresiones SSA, 11/11 regresiones SSA
  de valores (cada una en C/LLVM/SSA); verificador 61/61 + 38 negativos + 4
  regresiones CFG; todas las suites no-Vulkan en verde y Vulkan 20/20 en la
  corrida. Barrido de los 60 programas con `main`: 0 con `slot`/`store`/`load`,
  9 con `setfield` funcional, 6 con `setindex` funcional, 2 con `firma_fn`
  para temporales, 0 inválidos SSA.
- Benchmarks (mismas condiciones antes/después, con ruido de máquina; no se
  afirma mejora): SSA+LLVM en ejecución pasó de 10.24 a 7.66 ms en
  `arrays_bucle` y de 10.17 a 9.09 ms en `bucle_entero` (200k iteraciones, 3
  corridas); compilación SSA+LLVM de 78.0 a 74.1 ms (61 ficheros, 667 líneas, 5
  corridas). C y LLVM también variaron sin cambios en sus pipelines.
- Limitaciones: C sigue usando IR de slots; no hay optimizador SSA, Memory SSA,
  alias/escape ni fuzzing específico de SSA. Riesgo: los agregados SSA se pasan
  por valor en LLVM y el `alloca` de índices dinámicos vive en `entry`.

## Registro de decisiones de este ciclo

- Se trabaja en `buffy/p0-ssa-completa` (base `feat/genesis-arquitectura-10`),
  con checkpoint `c0cc04c` para el trabajo previo y sin push.
- P0.1 se eligió porque SSA completa era el pendiente explícito de
  `docs/GENESIS_TODO.md`; C y la IR de slots no se tocaron.
- `pura` significa sin IO, entorno, pánico explícito, GPU ni llamadas
  impuras; el pánico aritmético potencial se informa aparte
  (`panico_aritmetico`) para no bloquear todos los bucles aritméticos.
- El alias actual es conservador por nombre raíz porque el lenguaje no tiene
  aún punteros, referencias ni heap.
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
- El ownership mínimo no añade sintaxis de préstamos: mutación solo sobre
  variable raíz `mut`, sin destinos temporales, límites en compilación y
  ejecución, y copia por valor para impedir alias mutables.
