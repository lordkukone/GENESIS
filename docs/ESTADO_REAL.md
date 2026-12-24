# GENESIS - ESTADO REAL (medido)

Fecha: 23/12/2026
Rama: `buffy/p0-ssa-completa` (base `feat/genesis-arquitectura-10`; incluye límites de arrays, control de flujo, optimizador seguro, constantes, división y desplazamientos seguros, genéricos, Option/Result, enums, efectos, memoria mutable y ownership mínimo, buffering GPU, tipos IR, tipos comunes y SSA completa de valores)

Este documento es la referencia de lo que existe y lo que falta. Los documentos
de diseño (`GENESIS_ARCHITECTURE.md`, `GENESIS_LANGUAGE_SPEC.md`,
`GENESIS_IR_SPEC.md`, etc.) describen objetivos; no son características
implementadas. La auditoría y el plan actualizados están en
`docs/GENESIS_PLAN_10.md`; las 21 suites están en verde. Estado más reciente: C 88/88,
LLVM 88/88 + 8/8 regresiones, SSA+LLVM 88/88 + 5/5 regresiones + 14/14 valores SSA, diferencial
88/88, verificador 66/66 + 39 negativos + 4 regresiones CFG + 9 de efectos, optimizador 55/55, constantes 85/85,
genéricos 111/111, Option/Result 53/53, enums 96/96, efectos 59/59,
memoria mutable y ownership 24/24, buffering GPU 48/48 y
Vulkan 20/20 en la corrida del 23/12/2026; verificador AST 17/17, fuzzing/propiedades 11/11 (88 programas
`.gen` revisados; 2×320 entradas de fuzzing frontend, 500 mutaciones de IR y optimización con efectos) y
tipos comunes 32/32, tipos IR 9/9 (golden de IR/C/LLVM para 65 programas), span del AST OK
y faltantes y herramientas 54/54 (diagnósticos unificados con código/mensaje/línea/columna y pruebas negativas en parser, semántica, verificadores y backends, MLIR escalar, pipeline LLVM
textual, optimizador SSA con inlining/e-graph, `std`/paquetes, CLI con caché y
perfilado, formateador, LSP con diagnósticos y `rt { }` válido), y herramientas
para agentes e IA verificada 96/96 (API de AST, reparación y refactorización
verificadas, explicaciones comprobadas, bucle IA integrado, ciclo completo del
agente programador, LSP completo y MCP).

## Lo medido

| Prueba | Resultado |
|---|---|
| Ficheros `.gen` | 88 totales: 66 válidos (65 con `main` compilados y `lib.gen`, que se salta) + 22 tests de error |
| Ficheros de prueba en C (`tests/correr_tests.py`) | 88/88 (0 fallos) |
| Ficheros de prueba en LLVM (`tests/correr_tests_llvm.py`) | 88 OK · 0 fallos · 0 no soportados · 8/8 regresiones LLVM (incluye `assert_falla`) |
| SSA + LLVM (`tests/correr_tests_ssa.py`) | 88/88 · 30 nodos `phi` · 5/5 regresiones SSA (incluye `ssa_assert_falla`) · 14/14 regresiones SSA de valores (structs, arrays, closures y fn; sin `slot`/`load`/`store`) |
| Diferencial C vs LLVM vs SSA+LLVM (`tests/correr_diferencial.py`) | 88/88 con mismo código de salida y misma salida impresa; argv real 1/1 |
| Verificador de IR (`tests/correr_verificador.py`) | 66/66 IR válidas (normal, optimizada y SSA, con y sin efectos) + 39 casos inválidos rechazados + 4 regresiones CFG + 9 regresiones de efectos (IR108/IR109; IR094/IR095, IR101–IR109) |
| Optimizador (`tests/correr_optimizador.py`) | 55/55 pruebas · 0 fallos · DCE con efectos (pureza/escrituras/pánico aritmético/índice/`while`) en slots y SSA, verificación de efectos, compatibilidad sin efectos, plegado, copias, promoción y C/LLVM optimizados |
| Constantes y seguridad aritmética (`tests/correr_constantes.py`) | 85/85 pruebas · 0 fallos · semántica, IR095/IR101–IR104, casts flotante→i32, desplazamientos definidos sin UB y pánico runtime C/LLVM/SSA |
| Monomorfización (`tests/correr_genericos.py`) | 111/111 pruebas · C/LLVM/SSA con funciones/métodos genéricos (impl/traits), i32/f32/f64/bool/str, structs, arrays y errores explícitos |
| `Option`/`Result` y `?` (`tests/correr_option_result.py`) | 53/53 pruebas · constructores, `match` exhaustivo con rechazo de ramas tras `_`, propagación temprana, tipos anidados/structs y genéricos en C/LLVM/SSA |
| Enums generales y `match` exhaustivo (`tests/correr_enums.py`) | 96/96 pruebas · variantes unitarias/de tupla/struct, bindings, enums genéricos monomorfizados con inferencia desde retorno (`vacia<T>() -> Caja<T>`), tuplas y patrones exhaustivos anidados de structs/tuplas/variantes con `..`, enums anidados en structs/Option/genéricos y negativos en C/LLVM/SSA |
| Faltantes y herramientas (`tests/correr_faltantes.py`) | 54/54 pruebas · diagnósticos unificados con código/mensaje/línea/columna en parser, semántica, verificadores AST/IR y backends C/LLVM/MLIR/CUDA con pruebas negativas, emisor MLIR escalar (`mlir-opt` ausente), pipeline LLVM con optimización textual, optimizador SSA con inlining/e-graph, `std::math`/`std::io`, paquetes locales, CLI con caché/perfil/PGO/LTO, formateador, LSP con diagnósticos y bajada de `rt { }` válido |
| Herramientas para agentes e IA verificada (`tests/correr_agentes.py`) | 96/96 pruebas · API de lectura/escritura/edición del AST, reparación y refactorización verificadas, explicaciones de errores generadas y comprobadas, bucle IA verificado integrado en `optimiza_ssa`/CLI, ciclo completo del agente programador (`gen_agente.py`: escribe, compila, ejecuta pruebas, lee errores y se corrige hasta pasar; CLI `agent` y MCP), LSP completo (definición, referencias, rename, code actions, hover, autocompletado, diagnósticos) y MCP propio por stdio |
| Efectos y paralelismo (`tests/correr_efectos.py`) | 59/59 pruebas · pureza, IO, entorno, pánico, GPU, alias por raíz, seguridad de bucles, pánico aritmético en desplazamientos/casts/asignaciones compuestas y motivos de rechazo conservadores |
| Memoria mutable y ownership mínimo (`tests/correr_memoria.py`) | 24/24 pruebas · asignación indexada y campos anidados, límites en compilación/ejecución, raíz `mut` explícita, asignaciones compuestas tipadas, sin alias mutables (copia por valor) y diferencial C/LLVM/SSA |
| Buffering GPU fase 1 (`tests/correr_gpu_buffering.py`) | 48/48 pruebas · biblioteca CUDA con single/double/triple/adaptive (throughput/latency/stability, reeval con histeresis) compartida por banco y backend directo `gpu(cuda)` |
| Medición de buffering (`benchmarks/bench_buffering.py`) | 25 corridas en RTX 5070 y RTX 5060 Ti (SM 12.0): single/double/triple, 3 políticas adaptive + reeval, 60/144/240 Hz simulados, 0 errores de comprobación, fuga 0 bytes; revisión de cierre corrigió drift cronológico e histéresis de reeval; detalle en `docs/OMEGA_BUFFERING.md` |
| Gráficos Vulkan fase 2 inicial (`tests/correr_graphics_vulkan.py`) | 20/20 pruebas en la corrida del 23/12/2026: compilación de shaders, ventana/swapchain real, FIFO 60, ritmo 45, IMMEDIATE, entrada sintética y modo inválido; detalle en `docs/OMEGA_GRAPHICS.md` |
| Verificador AST (`tests/correr_verificador_ast.py`) | 17/17 pruebas · nodos, atributos, spans, ciclos y JSON |
| Fuzzing y propiedades (`tests/correr_fuzz.py`) | 11/11 pruebas · 88 programas `.gen`, 2×320 entradas de frontend, 500 mutaciones de IR y no regresión de optimización con efectos en C/SSA |
| Tipos comunes (`tests/correr_tipos_comun.py`) | 32/32 pruebas · mapas, helpers i32, payloads `fn` y reexportaciones |
| Tipos IR (`tests/correr_tipos_ir.py`) | 9/9 pruebas · golden de IR/C/LLVM idéntico en 65/65 programas |
| Span del AST (`tests/correr_span.py`) | OK · posiciones exactas |
| Medición gráfica (`benchmarks/bench_graphics.py`) | 5 corridas en RTX 5070: FIFO 60 Hz fijo (171/174 intervalos cerca del refresco), VRR no activo (`fixed_refresh`), IMMEDIATE/MAILBOX sin bloqueo de host (3.672/4.176 FPS) pero sin marcas por frame por coalescencia, entrada sintética FIFO 60 ~49 ms entrada->presentación (120/120 eventos); CSV/JSON en `benchmarks/resultados_omega/graphics_*` |
| Benchmark de ejecución (`benchmarks/bench_ejecucion.py`) | 2 workloads × 3 vías: misma salida validada; 2M iteraciones, `-O2`, 5 ejecuciones cronometradas |

Los tests de error incluyen los casos de `fn` como valor (`error_fn_*`),
índices constantes fuera de rango (`error_array_indice_fuera.gen`), `break`/
`continue` fuera de bucle y `return` incompatible con el retorno. Los casos nuevos
de constantes, división/resto y pánico runtime están en el runner dedicado
`tests/correr_constantes.py` (sin cambiar el número de `.gen`).

Las regresiones cubren diagnósticos IR040, IR043, IR084, IR087 a IR104 y los
casos límite corregidos de CFG, SSA, LLVM y verificación de límites de arrays.

## Implementado y probado

- Lexer, parser y AST JSON.
- Tipos: `i32`, `f32`, `f64`, `bool`, `str`, `void`, structs y arrays de tamaño fijo.
- Tipos estrictos: sin mezcla implícita entre tipos numéricos; casts explícitos `as`;
  literales `f64` con sufijo (`2.5f64`); anotaciones `let x: tipo = ...`.
- Variables `let`/`mut`, asignación y operadores compuestos.
- Funciones (bloque y forma corta), `if`/`else`, `while`, `for a..b`, `break`, `continue`,
  `return`, `assert`, `panic`, `match` sobre `i32` y `_`.
- Control de flujo validado: `break`/`continue` fuera de bucle y `return`
  incompatible con el tipo de retorno se rechazan en semántica.
- Structs, métodos con `impl`, campos, arrays, `println` con formato `{}`, `lee` y `argv(i)`.
- Módulos locales: `use modulo::nombre;` carga `modulo.gen` del mismo directorio (con detección de ciclos).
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
    parámetros, variables de bucle y destinos temporales (`f().x = 1`);
  - índices constantes fuera de rango rechazados en semántica; índices
    dinámicos comprobados en C/LLVM/SSA con `PANIC: indice fuera de limites`;
  - arrays y structs se copian por valor: dos variables `mut` no comparten
    almacenamiento, por lo que no hay alias mutables; no hay referencias ni
    préstamos en el lenguaje.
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
- Monomorfización real de funciones y métodos genéricos por llamada: `id<T>`, `suma<T>`, métodos en `impl` y `impl Trait for Tipo`, métodos de trait con cuerpo por defecto, varios parámetros de tipo, retorno inferido en forma corta, cuerpos en bloque y parámetros `fn(T) -> T`; la IR y los backends reciben solo tipos concretos (sin `$T`/`T`). Se rechazan usar una función o método genérico como valor, métodos genéricos sin `self`, traits genéricos de tipo e impls con métodos faltantes, extra o de firma incompatible.
- `Option<T>` y `Result<T, E>` con constructores `Some`/`None`/`Ok`/`Err`; `match` con patrones de variante (`Some(v)`, `None`, `Ok(v)`, `Err(e)`), comodín `_`, rechazo de patrones duplicados, de otra variante o de ramas posteriores al comodín y comprobación de exhaustividad; y propagación temprana con `?` en Option y Result (incluida la expresión `Some(f()?)` y el interior de bucles). Las especializaciones de funciones, métodos y traits genéricos aceptan Option/Result como tipos concretos. La representación en IR son structs cerrados `Option__<T>` y `Result__<T>__<E>` con etiqueta `tag` y campos `valor`/`error`; no hay `null`.
- Enums generales definidos por el usuario (`enum Nombre { ... }`), incluidos enums genéricos monomorfizados (`enum Resultado<T, E> { ... }`), con variantes unitarias, de tupla y de struct; construcción cualificada `Enum::Variante`, `Enum::Variante(...)`, `Enum::Variante { campo: valor }` y `Enum<tipos>::Variante`; inferencia de argumentos de tipo desde el contexto o los valores; `match` exhaustivo con patrones `Enum::Variante`, bindings posicionales o por campo, comodín `_`, rechazo de variantes/campos desconocidos, duplicados, aridad incorrecta, patrones de otro enum y recursión sin indirección. El `match` admite patrones de struct (`P { x: a, .. }`, `Caja { b, .. }`) y patrones de variantes de struct con `..`, además de campos posicionales o por nombre. En IR se bajan a un struct con `tag: i32` y un campo por variante/campo; funcionan anidados en structs genéricos, arrays, `Option` y funciones genéricas. La llamada a una función genérica sin argumentos que devuelve un enum genérico infiere sus parámetros desde el tipo esperado (`let c: Caja<i32> = vacia()`), con rechazo si no hay contexto o si entra en conflicto con los argumentos. Los patrones de structs y tuplas admiten subpatrones anidados (`P { x, y: (s, b), .. }`, `((a, b), Q { z, .. })`, `Some((a, b))`, `E::Par(P { x, .. }, (a, b))`), con cobertura exhaustiva recursiva: campos/elementos completos o `..`, sin variables duplicadas. Pruebas en `tests/correr_enums.py` (96/96).
- Tuplas como tipo `(T1, T2)` y literales `(a, b)`, con aridad fija, inferencia desde el contexto, parámetros/retornos y `match` exhaustivo con patrones `(a, b)`, `(a, _)` y `..` (`(a, ..)`); también `..` en variantes de tupla (`E::Par(a, ..)`). Se bajan a structs internos monomorfizados `__tuplaN__...` con campos `_0.._n`, con plantilla generada bajo demanda para cualquier aridad, y funcionan en IR, C, LLVM y SSA. Pruebas positivas y negativas, incluidos bordes de temporales, shadowing, `..` solo, patrones anidados y exhaustividad, en `tests/correr_enums.py` (96/96).
- Traits/impl con resolución estática y validación de contrato; faltan traits genéricos de tipo, despacho dinámico, associated types y const generics.
- Structs genéricos definidos por el usuario con monomorfización por argumentos
  de tipo y nombres canónicos en IR (`Caja__i32`, `Par__i32__f64`,
  `Caja__Option__i32`); layouts en C/LLVM y rechazo de recursión sin
  indirección. Pruebas en `tests/correr_genericos.py` (111/111).
- Análisis estático de efectos, alias por raíz y seguridad de bucles paralelos
  en `src/semantica/gen_efectos.py`: pureza, IO, entorno, pánico, GPU,
  llamadas directas/indirectas, lecturas/escrituras y motivos para rechazar
  paralelización; API JSON y CLI, con 59 pruebas. Los `while` se rechazan
  siempre; los `for` se rechazan por límites con efectos, IO, entorno, pánico
  explícito, GPU, salidas tempranas, escrituras compartidas, reducciones o
  llamadas impuras/desconocidas/indirectas. El pánico aritmético incluye las
  operaciones enteras, desplazamientos `<<`/`>>`, casts y asignaciones
  compuestas. El optimizador consume esta información en la DCE de slots y
  SSA para retirar llamadas directas no usadas a funciones puras, sin
  escrituras y sin pánico aritmético potencial, incluidas las llamadas
  encadenadas, conservando las operaciones aritméticas con pánico potencial.
  El verificador acepta `efectos` y contrasta el cierre transitivo de IO,
  entorno, pánico, llamada indirecta, pánico aritmético y pureza (IR108/IR109);
  el pipeline la calcula desde el AST en `gen_c`, `genesis_build`,
  `gen_llvm_pipeline`, `gen_cli`, `diagnostico` y el agente, y `optimiza_ssa`
  verifica la SSA resultante con efectos. No implementa hilos ni paralelismo
  todavía.
- Verificador estructural del AST y AST JSON recursivo en
  `src/parser/gen_verificador_ast.py`: kinds, atributos, spans, ciclos y JSON;
  corrige la serialización de tuplas con nodos (antes fallaba en 10 de los 83
  `.gen`). Pruebas en `tests/correr_verificador_ast.py` (17/17).
- Fuzzing determinista del frontend/IR y programas generados con intérprete
  de referencia y ejecución diferencial C/C-opt/LLVM/SSA en
  `tests/correr_fuzz.py` (11/11, semilla 20261223), con optimización con
efectos que conserva comportamiento y llamadas impuras, con escrituras, con
pánico o recursivas.
- Mapas y helpers de tipos unificados en `src/ir/gen_tipos_ir.py`:
  primitivos/escalares, `TIPO_C`, `TIPO_LLVM` (con tipos GPU/cuantización),
  representación canónica, nombres IR, mangle/claves, arrays `array__...`
  (con formato heredado `array:` solo en el verificador) y helpers i32; los
  módulos previos conservan sus reexportaciones y fallbacks. Pruebas en
  `tests/correr_tipos_comun.py` (32/32) y golden de IR/C/LLVM para los 65
  programas válidos en `tests/correr_tipos_ir.py` (9/9).

## Limitaciones actuales de Option/Result y ?

- `None`, `Ok` y `Err` necesitan un tipo esperado (anotación `let`, retorno, parámetro o argumento); `Some` infiere el tipo de su payload.
- `?` exige que la función devuelva la misma familia (`Option` con `Option`; `Result` con `Result`) y, en `Result`, el mismo tipo de error. No hay conversión automática entre tipos de error ni entre Option y Result.
- No hay métodos `unwrap`/`expect` ni operador alternativo; el desempaquetado se hace con `match`.
- `None` usado directamente como argumento de una función o método genérico no infiere el parámetro de tipo; hay que pasar una variable anotada (`let x: Option<T> = None;`).
- `Option`/`Result` no admiten `void` como payload; los tipos `fn` sí están soportados (`Option<fn(i32) -> i32>` y `Result<fn(i32) -> i32, E>`). Los structs, los tipos anidados (`Option<Result<T, E>>`) y los genéricos con tipos inferibles están soportados.
- Los patrones de structs, tuplas y payloads de `Option`/`Result` se pueden anidar; los patrones de variantes de enum dentro de otro patrón no están soportados y requieren `match` anidado.
- Los enums de usuario admiten genéricos y patrones exhaustivos de structs, variantes y tuplas con `..`, incluidos subpatrones anidados de structs y tuplas; sus variantes se construyen y se hacen coincidir con nombre cualificado (`Enum::Variante`). No hay acceso directo a campos de variante ni a elementos de tupla fuera de `match`.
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
- Optimizador SSA (`gen_opt_ssa.py`): plegado, alias, IA verificada, mini
  e-graph, inlining y DCE; con `efectos` la DCE usa funciones descartables y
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
  helpers/constantes compartidos del optimizador. Pruebas: memoria 24/24,
  optimizador 55/55, verificador 39 negativos + 9 regresiones de efectos.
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
  `benchmarks/bench_gpu_buffering.py`. Sigue sin bajarse a IR ni ser un motor
  de renderizado; `gpu(tensor)` conserva su plantilla `wmma` separada. Ver
  `docs/OMEGA_BUFFERING.md`.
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
- Mutar una variable capturada dentro de la lambda se rechaza en semántica (`no se puede mutar una variable capturada por valor`). Capturar una variable `mut` y mutarla después fuera de la lambda es válido.
- Las closures se pueden pasar como argumento, devolver desde funciones, guardar en variables `let`/`mut`, campos de struct/enum, arrays, `Option`/`Result`, capturar por otra closure y encadenar llamadas (`f(1)(2)`).
- Sin anotación, un parámetro `fn` infiere su firma desde llamadas directas cuyo argumento sea una función, variable `fn`, lambda o closure; si no hay llamada o llegan firmas distintas, da error. La anotación `fn(...) -> ...` fija la firma exacta.
- Una variable `mut` de tipo `fn` solo se puede reasignar a otra función o closure con la misma firma.
- En C y LLVM las closures son `{code, env}` con wrappers para funciones normales, thunks para lambdas capturadoras y entorno copiado con `malloc`; las lambdas sin captura y las funciones existentes conservan la ruta de generación previa. En SSA se promueven los valores `fn`: `make_closure`, `phi fn`, `firma_fn` y `call %valor(...)`.
- El verificador comprueba `firma_fn` en llamadas indirectas (presencia, aridad y tipos) y valida duplicados, tipos y consistencia de firma con `global`/`store`/`make_closure`/`phi` (IR096–IR100).
- Limitaciones: los entornos de closure no se liberan (sin destructores ni GC); no hay captura mutable por referencia; las funciones y métodos genéricos se monomorfizan por tipos concretos y usar una función o método genérico como valor no está soportado todavía.

## Implementado en este ciclo (integración de efectos en verificador y pases SSA)

Fecha: 23/12/2026. Estado: implementado, probado y medido; 21 suites en verde.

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
  `correr_efectos.py` (59/59), `correr_verificador.py` (66 IR + 39 negativos +
  4 CFG + 9 efectos) y `correr_optimizador.py` (55/55, incluida la ejecución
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
- Resultado medido: `tests/correr_agentes.py` 96/96 y las 20 suites previas en
  verde (21/21, 0 fallos). Las pruebas nuevas cubren el ciclo con generador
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
  lo que queda fuera del subconjunto. No hay `mlir-opt` en el entorno, así que
  la verificación externa no se ejecutó.
- **Pipeline LLVM** (`src/compiler/gen_llvm_pipeline.py`): plegado y DCE textual
  de LLVM IR, uso opcional de `opt`/`llc` si existen, `clang` con `-O0..-O3`,
  `-g`, LTO y PGO por flags; detección medida de herramientas.
- **Optimizador SSA** (`src/ir/gen_opt_ssa.py`): plegado i32/bool seguro, alias,
  DCE, inlining de funciones de un bloque y mini e-graph integrado (`x+0`, `x*1`,
  `x*0`, `x-0`). Verifica la IR SSA estricta resultante.
- **Módulos, `std` y paquetes**: `use std::math;` y `use std::io;` cargan
  `std/math.gen` y `std/io.gen`; `gen_pkg.py` gestiona `genesis.json` con
  dependencias locales por ruta y `parsear_archivo` busca módulos en esas rutas.
- **CLI y herramientas** (`src/tools/gen_cli.py`, `gen_format.py`, `gen_lsp.py`):
  `check/build/run/emit/profile/fmt/lsp/pkg/cache/debug`; caché incremental de
  ejecutables LLVM, perfilado de fases, formateador consciente de cadenas y
  comentarios, LSP con `publishDiagnostics` en `didOpen`/`didChange`/`didSave`.
  `debug` lanza `gdb`/`lldb` si están instalados (no están en este entorno).
- **`rt { }` válido**: el cuerpo se comprueba y se baja al bloque host; el
  bloque simbólico histórico de `rt_bloque.gen` conserva el comportamiento previo.

## No implementado (pendiente)

- **MLIR completo y LLVM avanzado**: no hay `mlir-opt`, `opt`, `llc`, `llvm-as`
  ni `llvm-config` en el entorno; el emisor MLIR es escalar y no tiene dialectos
  propios. Faltan vectorización, IPO, LTO/PGO de extremo a extremo y caché para C.
- **Préstamos / ownership / lifetimes completos**: no existen referencias,
  préstamos ni análisis de lifetimes. Hay reglas mínimas de ownership (raíz
  `mut` explícita, sin destinos temporales, límites en compilación/ejecución y
  copia por valor sin alias mutables), pero no verificación de memoria completa.
- **`async` / `await`**: no existen. Tampoco hilos, tareas, canales ni runtime escalable.
- **Paquetes y biblioteca estándar amplia**: hay paquetes locales con
  `genesis.json` y `std::math`/`std::io`; faltan resolución de versiones/red,
  enlazado general y biblioteca estándar completa.
- **Captura mutable por referencia, liberación de entornos y traits con despacho dinámico**.
- **Traits con despacho dinámico**, **associated types**, **const generics** y
  funciones/métodos genéricos como valor.
- **GPU / Tensor Cores / RT**: `rt { }` válido se baja a host; `gpu(cuda)` se
  compila en el backend directo con `gen_cuda.py`/`genesis_build.py` y
  `gpu(tensor)` conserva su plantilla `wmma` separada, pero no se bajan a IR ni
  se verifican en las suites de CPU. El backend Vulkan sigue siendo independiente.
- **SIMD, intrinsics, información de depuración de líneas, ABI avanzada y enlazado entre módulos**.
- **Depurador y perfilador dedicado**: el CLI tiene `profile` y `debug` delega
  en `gdb`/`lldb` si existen; no hay integración propia ni herramientas instaladas.
- **Superoptimizador, STOKE e IA verificada**: el bucle IA verificado está
  integrado en `optimiza_ssa` y en el CLI; el mini e-graph sigue integrado. Los
  prototipos `mini_superoptimizador.py` y `stoke_mini.py` siguen aislados.
- **Optimizador**: los pases SSA cubren plegado, DCE, alias, inlining de un
  bloque, mini e-graph y reglas del bucle IA verificado; faltan desenrollado,
  vectorización, IPO, Memory SSA y pases sobre agregados y nodos `phi`.
- **Diagnósticos**: el frontend y el CLI/LSP usan el formato uniforme; quedan
  mensajes históricos de parser/backends que no pasan por ese formato.

## Benchmark del compilador (medido)

Medido el 22/12/2026 en `feat/p0-p1-genesis` con
`PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_compilador.py` (5 ejecuciones;
mediana y rango), tras los cambios de constantes, división y overflow aritmético
en ejecución. Entorno: Intel Core i9-10900K (10 núcleos, 20 hilos lógicos),
Windows 11 Pro 10.0.26300, Python 3.12.9, gcc de MSYS2 y clang 23.1.7.
Alcance: tres pipelines sobre los 56 ficheros válidos (549 líneas GENESIS) de
`tests/programas`: C (parser, tipos, IR, optimizador y generación C), LLVM
(parser, tipos, IR y generación LLVM) y SSA+LLVM (parser, tipos, IR, SSA y
generación LLVM). No incluye gcc, clang ni verificación de IR.

| Vía | Programas | Tiempo mediana (mín–máx) | Velocidad mediana |
|---|---:|---:|---:|
| C | 56 (549 líneas) | 42,1 ms (41,6–47,2 ms) | 1.332 prog/s · 13.054 líneas/s |
| LLVM | 56 (549 líneas) | 37,5 ms (36,4–37,9 ms) | 1.494 prog/s · 14.642 líneas/s |
| SSA+LLVM | 56 (549 líneas) | 47,8 ms (46,8–48,7 ms) | 1.172 prog/s · 11.489 líneas/s |

El baseline anterior (54 válidos, 535 líneas) fue C 36,7 ms, LLVM 31,1 ms y
SSA+LLVM 40,8 ms. El conjunto cambió al añadir pruebas de límites; las cifras
no deben interpretarse como mejora o regresión de velocidad. La medición previa
del mismo conjunto fue C 43,6 ms, LLVM 39,1 ms y SSA+LLVM 53,8 ms. El conjunto
de 56 ficheros válidos no cambió. Detalle en `BENCHMARKS_BASELINE.md`.

## Benchmark de ejecución (medido)

Medido el 22/12/2026 con
`PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_ejecucion.py` (2 workloads,
2.000.000 iteraciones, `-O2`, validación de salida, 2 calentamientos y 5
ejecuciones cronometradas), tras los cambios de constantes, división y overflow
aritmético en ejecución. Mide tiempo de pared y memoria pico del proceso
completo; C usa gcc y LLVM/SSA+LLVM usan clang. Salidas comunes validadas:
`249706` en `arrays_bucle` y `257117` en `bucle_entero`.

| Workload | C (gcc) | LLVM (clang) | SSA+LLVM (clang) |
|---|---:|---:|---:|
| `arrays_bucle` tiempo mediano | 15,89 ms | 16,91 ms | 17,03 ms |
| `bucle_entero` tiempo mediano | 21,55 ms | 21,41 ms | 21,85 ms |
| Working set pico (rango de medianas) | 3,66–3,67 MiB | 3,85–3,85 MiB | 3,85–3,85 MiB |

Las diferencias son pequeñas y están dominadas por arranque/runtime; las tres
vías no asignan memoria dinámica en estos workloads. No se concluye mejora ni
regresión frente a la medición anterior (arrays 13,95–16,78 ms; bucle
24,98–25,07 ms). Rangos, commit pico y método completo en
`BENCHMARKS_BASELINE.md`.

## Cifras no medidas en este estado

Las demás cifras históricas de rendimiento (GFLOPS de Tensor Cores, aceleración
CUDA, suma multi-GPU y tamaño de binario) que aparecen en documentos antiguos
no se han re-medido aquí.

## Regresión

Para comprobar este estado:

```bash
python tests/correr_tests.py
python tests/correr_tests_llvm.py
python tests/correr_tests_ssa.py
python tests/correr_verificador.py
python tests/correr_optimizador.py
python tests/correr_constantes.py
python tests/correr_genericos.py
python tests/correr_option_result.py
python tests/correr_diferencial.py
python tests/correr_faltantes.py
python tests/correr_gpu_buffering.py
python tests/correr_graphics_vulkan.py
python benchmarks/bench_ejecucion.py
PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_buffering.py
PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_gpu_buffering.py
PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_graphics.py
```
