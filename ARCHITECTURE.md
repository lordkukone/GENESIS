# GENESIS — Arquitectura actual

Fecha: 23/12/2026 · Rama: `feat/genesis-arquitectura-10`. Nota de estado (30/12/2026): Stage1 sigue en **21/108** (`MARCADOR_STAGE1.md`); el Bloque 0 dejó runtime portable POSIX/Win32, toolchain por PATH/env, lista blanca del agente, `LICENSE` Apache-2.0 y CI Windows/Linux (pendiente de ejecutar en GitHub Actions).

Este documento describe la arquitectura **real** del compilador en este estado.
No es la especificación futura; lo aspiracional está en `ROADMAP.md` y en
`docs/GENESIS_LANGUAGE_SPEC.md`. Medición histórica Stage0 del 28/12/2026: 28 suites de CPU/CI en
verde de 28 del runner (0 fuera de los conteos verdes; 32/32 suites en verde,
con las 4 suites independientes; ver `README.md`); estado actual y cifras en `README.md` y
`docs/ESTADO_REAL.md` (fecha 30/12/2026, Stage1 21/108).

## Pipeline real

```text
texto .gen
  -> lexer/parser (gen_parser.py)
       AST (Nodo con span y to_dict JSON recursivo), módulos locales
       fusionados, lambdas sin captura desazucaradas y lambdas con captura como nodo `lambda`
  -> verificador estructural (gen_verificador_ast.py)
       kinds, atributos, spans, ciclos y JSON del AST
  -> comprobación de tipos (gen_tipos.py)
       firmas, tipos estrictos, structs, arrays, fn completo y closures con captura por valor o mutable por referencia (celda heap)
  -> análisis de efectos y alias (gen_efectos.py)
       pureza, IO, pánico, GPU, escrituras y seguridad de bucles
  -> IR textual de tres direcciones (gen_ir.py)
       slots, temporales, etiquetas, saltos, llamadas, arrays, structs
  -> gen_verificador.py  (apoyado en gen_cfg.py)
       diagnósticos IR001..IR109, dominancia, CFG, SSA, llamadas indirectas y contraste de efectos
  -> gen_opt.py           (sobre IR de slots; DCE opcional con efectos)
       promoción de parámetros, plegado, copias, DCE
  -> gen_ssa.py <- gen_cfg.py
       SSA con phi por Cytron; escalares y slots de valor struct/array/fn promovidos; agregados en memoria
  -> gen_opt_ssa.py + gen_ia_loop.py
       optimizacion SSA (plegado, alias, DCE, inlining, e-graph) y bucle IA verificado
  -> gen_c.py  -> gcc
     gen_llvm.py (IR normal o SSA) / gen_llvm_pipeline.py -> clang
  -> ejecutable nativo
```

Hoy no existe una capa HIR ni MIR separada. El AST tipado hace de HIR
y la IR propia es el punto central de verificación, optimización y bajada. El
emisor MLIR escalar (`src/ir/gen_mlir.py`) existe pero no se ha verificado con
`mlir-opt` porque no está en el entorno. El
análisis de efectos (`gen_efectos.py`) es una capa separada que no modifica el
AST ni la IR; el optimizador consume su mapa de pureza y escrituras en la DCE
(calculado desde el AST en `gen_c`, `genesis_build` y `gen_runtime`). Los
tipos y mapas de tipos compartidos viven en
`src/ir/gen_tipos_ir.py`; semántica, IR, verificador y backends lo usan
directamente o a través de reexportaciones compatibles. El plan de evolución
está en `docs/GENESIS_PLAN_10.md`.

## Componentes y responsabilidades

### Lexer y parser (`src/parser/gen_parser.py`)

- Tokens con regex; guarda línea y columna.
- AST `Nodo(kind, span, attrs)`: cada nodo lleva `span` con `linea`, `columna`,
  `linea_fin` y `columna_fin`; `to_dict()` lo incluye en el JSON.
- Declaraciones: `module`, `use`, `fn`, `trait`, `impl`, `struct`.
- Sentencias: `let`/`mut`, `if`/`else`, `while`, `for a..b`, `match`,
  `break`, `continue`, `return`, `assert`, `panic`, bloques `gpu(...)`/`rt`.
- Expresiones con precedencia, llamadas, acceso a campos, indexación, casts,
  lambdas en `let` y argumentos (con expresión o bloque): sin captura se desazucaran a funciones sintéticas; con captura conservan nodo `lambda` y generan función sintética con `__env_lambdaN`; literales de array/struct.
- `parsear_archivo` resuelve `use` cargando `modulo.gen` del mismo directorio y
  detecta ciclos; no hay enlazado general.
- `gen_verificador_ast.py` valida el AST de forma independiente: nodos y
  atributos requeridos, spans válidos, ciclos, formas de listas y
  serialización JSON; `Nodo.to_dict()` convierte tuplas anidadas con nodos.
- `tests/correr_fuzz.py` aporta fuzzing determinista del frontend/IR y
  programas generados con comparación C/C-opt/LLVM/SSA contra un intérprete
  de referencia, además de optimización con efectos y una regresión que
  retiene las llamadas con efecto y conserva la salida y el pánico.

### Tipos compartidos (`src/ir/gen_tipos_ir.py`)

- Fuente única de `PRIMITIVOS_BASE`/`PRIMITIVOS_IR`, `TIPOS_ESCALARES`,
  `CONV_FORMATO`, `TIPO_C` y `TIPO_LLVM` (con tipos GPU/cuantización).
- Predicados y representación canónica (`es_option`, `es_result`,
  `es_struct_generico`, `es_tipo_fn`, `es_array`), normalización con
  `ErrorTipos` inyectable, nombres legibles/IR, mangle y claves hashables.
- Arrays IR canónicos `array__<elem>__<N>`: formateo, parseo y registro
  ordenado de anidados; el parseo del formato heredado `array:<elem>:<N>` se
  habilita solo en el verificador.
- Traducción segura a C/LLVM con los fallbacks históricos y helpers i32
  (`I32_MIN`, `I32_MAX`, `cabe_i32`, `div_entera`).
- Pruebas de equivalencia y API en `tests/correr_tipos_comun.py` (32 pruebas);
  `tests/correr_tipos_ir.py` (10 pruebas) compara hashes SHA-256 y longitudes de
  IR, C y LLVM para los 84 programas válidos con `main` contra
  `tests/golden_tipos_ir.json`; el golden está actualizado (84/84).
- `src/tipos/gen_tipos_comun.py` es solo una reexportación compatible de
  `gen_tipos_ir`.

### Semántica y tipos (`src/semantica/gen_tipos.py`)

- Estado global `FUNCIONES` y `ESTRUCTURAS` reiniciado en cada `analiza()`.
- Tipos estrictos: `i32`, `f32`, `f64`, `bool`, `str`, `void`, structs y arrays
  (`[T; N]` de tamaño fijo y `[T]` abierto en parámetros/retorno); `fn` como
  tipo de función (forma abreviada o `fn(args) -> ret` explícita).
- Comprobaciones actuales:
  - operadores y comparaciones con tipos estrictos;
  - `let`/asignación con `mut` y anotaciones; asignación indexada y de campos
    anidados sobre raíz `mut`, con rechazo de raíz inmutable y destinos temporales;
  - structs, campos, arrays, índices `i32` y límites de índices constantes;
  - evaluación de constantes i32 para índices, división/resto por cero,
    `INT_MIN / -1`, `INT_MIN % -1`, overflow de `+ - *`/unario, desplazamientos
    fuera de `0..31`, casts flotante→i32 y `/=`/`%=` con divisor constante cero;
  - valores `fn` completos: parámetros, variables locales, retorno, campos de
    struct/enum, arrays, `Option`/`Result` y `fn` anidados, con firma explícita o
    inferida desde funciones, variables o lambdas; closures con captura por
    valor (se rechaza mutar una captura dentro de la lambda);
  - control de flujo: `break`/`continue` solo dentro de bucle;
  - `return` coherente con el tipo de retorno (incluido `void`/sin retorno).
- Monomorfización de funciones y métodos genéricos: cada llamada infiere los
  tipos concretos, registra/crea una especialización (`id__i32`, `P_id__i32`, ...)
  con el AST sustituido, comprueba su cuerpo y elimina la plantilla de la IR.
  Incluye métodos genéricos de `impl`, de `impl Trait for Tipo` y métodos de
  `trait` con cuerpo por defecto; se rechazan usar un método genérico como valor,
  métodos genéricos sin `self`, traits genéricos y firmas de impl incompatibles.
- Plantillas de arrays abiertos: las funciones y métodos con `[T]` en parámetro o
  retorno se especializan por cada combinación concreta de longitudes, igual que
  los genéricos. La longitud se infiere de los argumentos, del tipo esperado o
  del cuerpo; los callbacks con firma `fn([T]) -> [R]` se concretan desde otros
  argumentos o un array local del cuerpo. Los campos de struct/enum y `main` no
  admiten arrays abiertos.
- Los errores son `ErrorTipos` con `linea` y `columna` (inicio del nodo que falla);
  `str(e)` las incluye en el mensaje.

### Efectos y alias (`src/semantica/gen_efectos.py`)

- Analiza el AST tipado después de la monomorfización.
- Calcula por función: pureza, IO, entorno, pánico explícito, pánico aritmético
  potencial, GPU, llamadas directas, llamadas indirectas, lecturas y
  escrituras por raíz de memoria.
- Mide seguridad de bucles `for`/`while`: detecta escrituras compartidas,
  reducciones, salidas tempranas, `break`/`continue`, IO, entorno, pánico,
  GPU y llamadas impuras, desconocidas o indirectas. Un `for` solo es
  paralelizable si no tiene motivos de rechazo; los `while` se rechazan
  siempre y sus condiciones se analizan con el cuerpo; las reducciones se
  informan pero no se paralelizan.
- API JSON (`analiza_efectos`, `analiza_texto`, `analiza_archivo`) y CLI.
- El verificador de IR acepta `efectos` opcional y contrasta el cierre
  transitivo de IO, entorno, pánico, llamadas indirectas, GPU, memoria,
  pánico aritmético (solo si la IR lo tiene y el análisis no) y pureza
  (IR108/IR109) en funciones presentes en ambos lados; `panico_indice`,
  `bucle_while`, `escrituras` y `retorno_temprano` no se contrastan y solo
  guían la DCE. La DCE de slots y SSA consume pureza, escrituras, índice y
  pánico aritmético, conserva operaciones con pánico potencial y retira solo
  llamadas directas descartables; en Stage1 reutiliza el mapa del verificador
  (`ver_VefMapa`/`ver_vef_*`) y `optimiza_ssa` verifica su salida con el mismo
  verificador (IR108/IR109).
- Pruebas en `tests/correr_efectos.py` (69 pruebas).

### Memoria mutable, ownership, COPY/MOVE y referencias

- `a[i] = v`, `p.x = v`, `a[i].x = v` y compuestos; la raíz debe ser `mut`.
- Índices constantes fuera de rango se rechazan en semántica; los dinámicos
  usan `getindex`/`setindex` con comprobación de límites en C/LLVM/SSA.
- COPY/MOVE: son Copy los escalares, las referencias, `fn` sin captura (fuera
  de parámetros) y los agregados solo de Copy sin `fn`; son Move `String`,
  `Buffer`, `Vec<T>`, closures con captura, structs con referencias, agregados
  con Move o referencias y agregados con `fn`. Mover invalida el origen, también
  al mover un campo/elemento o pasar el contenedor; los parámetros `fn` son Move
  en el cuerpo de la función. `liberar`/`libre`/`free` consume, `clonar`/`clone`
  copia explícitamente y mover un struct con referencias transfiere sus
  préstamos; el análisis de ramas y bucles es conservador.
- Referencias `&T`/`&mut T`: parámetros ref con ABI oculta `__refret_<fn>` para
  `&mut` sin retorno ref, NLL por último uso y retorno de referencias con
  origen verificado (un único parámetro ref o `self`; `ref__T` en IR/C/LLVM).
  Límites: sin lifetimes nominales ni sintaxis de lifetime, sin elegir origen
  entre varios parámetros ref, sin referencias en campos/agregados/arrays/`fn`
  ni capturadas en closures, y sin borrow checker completo tipo Rust.
- Golden de tipos IR: `tests/correr_tipos_ir.py` (10 pruebas) compara SHA-256 y
  longitud de IR/C/LLVM de los 84 programas válidos con `main` contra
  `tests/golden_tipos_ir.json`; el golden está actualizado (84/84); no cubre SSA,
  errores ni ejecución.
- Pruebas en `tests/correr_memoria.py` (86), `tests/correr_referencias.py`
  (169) y `tests/correr_tipos_ir.py` (10, golden 84/84 actualizado).

### IR textual (`src/ir/gen_ir.py`)

- IR de tres direcciones con slots y temporales `%tN`.
- Opcodes actuales: constantes enteras/flotantes/bool/str, operaciones
  enteras/flotantes, casts, comparaciones, `slot`, `store`, `load`, `call`,
  `global %fn`, `make_closure`, `firma_fn`, `getindex`, `setindex`, `getfield`, `setfield`,
  `printf`/`println`, `assert`/`panic`, `argv`/`loadarg`, `jump`/`brfalse`,
  `ret`, `phi`.
- Arrays son slots de tamaño fijo `slot array <tipo>[N] %nombre`; las lecturas
  dinámicas se bajan a `getindex` y las escrituras a `setindex` (literal o
  dinámico); las cadenas anidadas usan slots ocultos para copiar-modificar.
  Antes de bajar a IR, toda plantilla `[T]` se especializa a longitudes
  concretas; la IR no contiene arrays abiertos ni `__None` en sus nombres.

### Verificador (`src/ir/gen_verificador.py` y `src/ir/gen_cfg.py`)

Comprueba, por función:

- sintaxis de instrucciones, etiquetas, slots y temporales únicos;
- tipos de operandos y resultados; firmas de llamadas directas e indirectas
  mediante `firma_fn` (presencia, aridad, tipos);
- dominancia de definiciones sobre usos y saltos/terminadores;
- arrays: base declarada, tipo de índice, IR094 para `setindex` literal fuera
  de rango e IR095 para `getindex` literal o constante derivada fuera de rango;
- valores constantes i32: IR101 división/resto por cero, IR102 overflow de
  división/resto, IR103 overflow aritmético constante e IR104 desplazamiento
  constante fuera de `0..31` (en IR normal; en modo SSA se omite el plegado de
  constantes para no rechazar ramas muertas de cortocircuito y se conserva la
  comprobación literal);
- en modo SSA: `phi` al inicio, predecesores coincidentes con CFG, dominancia,
  prohibición de `slot` (IR105), `store` (IR106), `load` (IR078) y
  `setfield`/`setindex` sin destino (IR107); bases/índices SSA y `zero`.

`firma_fn` se valida con IR096–IR100: duplicados, tipos válidos, slot/valor
asociado y coincidencia de firma con `global`, `store` y `phi`.

### CFG y SSA (`src/ir/gen_cfg.py`, `src/ir/gen_ssa.py`)

- CFG con bloques `entry`, etiquetas `.L*` y `.B*`; dominadores iterativos,
  `idom`, fronteras de dominancia y árbol dominador.
- Renombrado Cytron con `phi` para todos los slots: escalares, structs,
  arrays y `fn`. Genera `phi P`, `phi array__...` y `phi fn`, usa `zero` y
  `setfield`/`setindex` funcionales, y llamadas indirectas `call %valor(...)`;
  la IR SSA no contiene `slot`/`store`/`load`.
- El backend C consume IR de slots; SSA se consume por la vía LLVM.

### Optimizador (`src/ir/gen_opt.py`)

- Pases actuales: promoción conservadora de parámetros (excluye `fn`), plegado
  de constantes enteras con división/resto truncados hacia cero (sin plegar
  división por cero, `INT_MIN / -1` ni resultados fuera de i32), propagación
  de copias conservadora (se corta en etiquetas, terminadores y llamadas; no
  toca slots `fn`) y DCE que conserva `lee`, `getindex`, `call`, `println` y
  `printf` por defecto. Con el resultado opcional de `analiza_efectos` en
  `optimiza(ir, efectos=...)`/`elimina_muertos(lineas, efectos=...)`, la DCE
  retira llamadas directas no usadas a funciones puras, sin escrituras, sin
  pánico aritmético potencial, sin índice potencial y sin llamadas encadenadas
  con efectos; conserva las impuras, con escrituras, con pánico, recursivas,
  con `while` y las operaciones aritméticas con pánico potencial. Sin `efectos`
  mantiene el comportamiento histórico.
- Limitaciones: este modulo trabaja solo sobre IR de slots; la optimizacion SSA
  esta en `gen_opt_ssa.py` (plegado de enteros/bool/flotantes y casts, alias y
  `phi` triviales, DCE a punto fijo con `phi` y con efectos, inlining encadenado
  de un bloque, mini e-graph y reglas del bucle IA verificado integrado; con
  `efectos` verifica la SSA resultante con IR108/IR109). Faltan desenrollado,
  vectorizacion, IPO, Memory SSA, optimizacion de `phi` con valores multiples y
  pases sobre agregados complejos (`getfield`/`setfield`). El plegado de enteros
  usa i32 y no modela overflow: deja sin plegar los resultados que no caben; los
  constantes con overflow se rechazan antes en semántica y verificador.

### Backends CPU

- **C (`gen_c.py`)**: traduce IR a C; `main` recibe `argc/argv`; arrays con
  `slot array`; `fn` como punteros a función con `firma_fn`; desde este ciclo
  llama a `__genesis_check_bounds` antes de `getindex`, compara como `uint32_t`
  y emite `PANIC: indice fuera de limites` + `exit(1)` si el índice sale de rango.
  También llama a `__genesis_check_div`, `__genesis_check_arith` y
  `__genesis_check_neg` antes de `/`, `%`, `+`, `-`, `*` y la negación, y emite
  pánico con código 1 para división/resto inválidos y overflow aritmético.
  Para `<<`/`>>` comprueba el contador con `__genesis_check_shift` y usa
  `__genesis_shift_left` sobre `uint32_t` y `__genesis_shift_right` aritmético
  explícito, definidos sin UB y coherentes con LLVM/SSA.
- **LLVM (`gen_llvm.py`)**: genera LLVM IR textual; tipos mapeados a LLVM;
  `phi` nativo; `fn` como `ptr`; `getindex` llama a
  `@__genesis_check_bounds` con la misma salida y `exit(1)`. También llama a
  `@__genesis_check_div`, `@__genesis_check_arith` y `@__genesis_check_neg`
  antes de `/`, `%`, `+`, `-`, `*` y la negación, con los mismos mensajes de
  pánico y código 1 que C. Para `<<`/`>>` llama a `@__genesis_check_shift` y usa
  `shl`/`ashr` definidos (envolvente y aritmético). Todos los `alloca`
  se colocan en el bloque `entry` de la función (necesario a `-O0`, donde un
  `alloca` dentro de un bucle agota la pila). Requiere `clang`
  (disponible), pero en este entorno faltan `opt`, `llc`, `llvm-as`,
  `llvm-config` ni `mlir-opt`, por lo que el pipeline LLVM usa `clang` y su
  optimizador textual propio (`gen_llvm_pipeline.py`), y el emisor MLIR escalar
  (`gen_mlir.py`) no se ha verificado con herramientas MLIR externas.

### Backends GPU/RT y runtime

- `gpu(cuda)`, `gpu(tensor)` y `rt` simbólico se bajan a IR (`gpu_map`/`gpu_matmul`/`gpu_nop`), pasan por verificador, efectos, SSA, optimizador y diferencial C/LLVM/SSA+LLVM; `src/backends/cuda/gen_cuda.py` genera el `.cu` desde IR (plantilla con `genesis_pipeline.hpp`/`genesis::FramePipeline` para `cuda`/`rt` y `wmma` para Tensor Cores) y `genesis_build.py` lo compila con nvcc. Los backends de host tratan las operaciones GPU como comentario/no-op; hay suites CPU (`tests/correr_gpu_ir.py`) y GPU aparte (`tests/correr_gpu_buffering.py`).
- `src/backends/vulkan/` es un backend gráfico real independiente (fase 2
  inicial): ventana Win32 propia, swapchain Vulkan con FIFO/MAILBOX/IMMEDIATE,
  dynamic rendering, shaders SPIR-V, `VK_EXT_present_timing`, timestamps
  calibrados y entrada sintética `SendInput`; se compila con
  `build_vulkan.py` y se mide con `benchmarks/omega_graphics.cpp` y
  `benchmarks/bench_graphics.py`. No se baja desde el lenguaje ni forma parte de
  `gpu(cuda)`/`gpu(tensor)`/`rt { }`; ver `docs/OMEGA_GRAPHICS.md`.
- `src/backends/tensor/` y `src/backends/rt/` contienen prototipos/artefactos
  de medición; no están integrados como motores completos en el pipeline.
- `src/runtime/gen_runtime.py` reparte ejecución con rutas fijas de Windows y
  WinRM; no es un runtime multiplicador ni un scheduler portátil.
- `gpu(cuda)`, `gpu(tensor)` y `rt { }` simbólico se bajan a IR; en CPU los
  kernels se tratan como comentario/no-op y no se debe afirmar control directo
  de Tensor/RT Cores desde el pipeline principal.

### Pruebas y tooling

- `tests/programas/*.gen` con comentarios `// esperado: N`, `// error: tipo`,
  `// panico: mensaje`, `// argv:`.
- `tests/correr_verificador_ast.py` (17 pruebas), `tests/correr_fuzz.py`
  (29 pruebas con semilla fija, diferencial generado con enums/match y negativos, fuzzer diferencial SSA crudo vs SSA-opt y optimización con efectos),
  `tests/correr_tipos_comun.py` (32 pruebas de mapas/helpers de tipos y payloads
  `fn`) y `tests/correr_tipos_ir.py` (10 pruebas de golden de IR/C/LLVM para 84 programas; golden 84/84 actualizado).
- Runners C, LLVM, SSA+LLVM, diferencial, verificador y optimizador; el runner
  diferencial compara código de salida y salida impresa entre C, LLVM y
  SSA+LLVM; `correr_optimizador.py` prueba los pases y ejecuta C optimizado;
  `correr_constantes.py` cubre evaluación de constantes, IR095/IR101–IR104,
  desplazamientos sin UB, casts flotante→i32 y pánico runtime de división/resto,
  overflow aritmético y desplazamientos en las tres vías; `correr_genericos.py`
  cubre la monomorfización (IR sin `$T`/`T`, ejecución C/LLVM/SSA y errores de
  inferencia); `correr_gpu_buffering.py` cubre el buffering CUDA y
  `correr_graphics_vulkan.py` cubre ventana/swapchain Vulkan, timings y entrada
  sintética (se salta si no hay Vulkan/g++/glslc).
- `src/ast_api.py` ofrece lectura/escritura/edicion y simbolos del AST;
  `src/tools/gen_format.py`, `gen_lsp.py` (completo: definicion, referencias,
  rename, code actions, hover, autocompletado y diagnosticos), `gen_mcp.py`
  (MCP por stdio con diez herramientas), `gen_repair.py` (reparacion y
  refactorizacion verificadas), `gen_explica.py` (explicaciones comprobadas),
  `gen_cli.py` y `gen_pkg.py` no tocan el pipeline de compilacion. Faltan
  debugger/profiler dedicados, documentacion automatica, resolucion de paquetes
  por red y biblioteca estandar amplia.
- `src/ir/gen_ia_loop.py` valida y aplica reglas de `ia_verificada.py` dentro
  de `optimiza_ssa`; `mini_superoptimizador.py` y `stoke_mini.py` siguen
  aislados.
- `tests/correr_agentes.py` (115 pruebas) cubre AST, reparacion/refactorizacion,
  explicaciones, bucle IA, LSP completo (unidad y protocolo), MCP (directo y
  protocolo) y comandos CLI nuevos.
- `benchmarks/bench_compilador.py` mide compilación (parser, tipos, IR,
  optimizador/SSA y generación C/LLVM) sobre los `.gen` que compilan.
- `benchmarks/bench_ejecucion.py` mide ejecución y memoria pico de C, LLVM,
  SSA+LLVM y SSA+LLVM optimizada sobre `benchmarks/ejecucion/*.gen`; valida que
  la salida coincide antes de cronometrar y no afirma mejoras sin medirlas.

## Deuda arquitectónica prioritaria

1. Verificador: `firma_fn` y constantes i32 ya cubiertos; queda validar alias
   y flujos más complejos, y decidir si los diagnósticos de constantes se
   aplican también a SSA con análisis de alcanzabilidad.
2. Diagnósticos: `span` por nodo, línea/columna uniformes en lexer/parser/tipos.
3. [Resuelto] Mapas y helpers de tipos unificados en
   `src/ir/gen_tipos_ir.py` para semántica, IR, C, LLVM y verificador.
4. Separar explícitamente responsabilidades de futuras capas (HIR/MIR) solo si
   aportan análisis reales; no añadir capas vacías.
5. Hacer portátil la configuración de compiladores y herramientas; hoy hay
   rutas absolutas de Windows en runners/build/runtime.
6. Integrar o aislar de forma explícita los prototipos GPU/RT; no presentarlos
   como pipeline completo.
