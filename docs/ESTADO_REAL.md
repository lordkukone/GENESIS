# GENESIS - ESTADO REAL (medido)

Fecha: 23/12/2026
Rama: `buffy/p0-ssa-completa` (base `feat/genesis-arquitectura-10`; incluye límites de arrays, control de flujo, optimizador seguro, constantes, división y desplazamientos seguros, genéricos, Option/Result, enums, efectos, memoria mutable y ownership mínimo, buffering GPU, tipos IR, tipos comunes y SSA completa de valores)

Este documento es la referencia de lo que existe y lo que falta. Los documentos
de diseño (`GENESIS_ARCHITECTURE.md`, `GENESIS_LANGUAGE_SPEC.md`,
`GENESIS_IR_SPEC.md`, etc.) describen objetivos; no son características
implementadas. La auditoría y el plan actualizados están en
`docs/GENESIS_PLAN_10.md`; las 19 suites están en verde. Estado más reciente: C 83/83,
LLVM 83/83 + 7/7 regresiones, SSA+LLVM 83/83 + 4/4 regresiones + 11/11 valores SSA, diferencial
83/83, verificador 61/61 + 38 negativos, optimizador 39/39, constantes 85/85,
genéricos 111/111, Option/Result 53/53, enums 65/65, efectos 56/56,
memoria mutable y ownership 22/22, buffering GPU 47/47 y
Vulkan 20/20 en la corrida del 23/12/2026; verificador AST 17/17, fuzzing/propiedades 10/10 (83 programas
`.gen` revisados; 2×320 entradas de fuzzing frontend y 500 mutaciones de IR) y
tipos comunes 31/31, tipos IR 9/9 (golden de IR/C/LLVM para 60 programas) y span del AST OK.

## Lo medido

| Prueba | Resultado |
|---|---|
| Ficheros `.gen` | 83 totales: 61 válidos (60 con `main` compilados y `lib.gen`, que se salta) + 22 tests de error |
| Ficheros de prueba en C (`tests/correr_tests.py`) | 83/83 (0 fallos) |
| Ficheros de prueba en LLVM (`tests/correr_tests_llvm.py`) | 83 OK · 0 fallos · 0 no soportados · 8/8 regresiones LLVM (incluye `assert_falla`) |
| SSA + LLVM (`tests/correr_tests_ssa.py`) | 83/83 · 30 nodos `phi` · 5/5 regresiones SSA (incluye `ssa_assert_falla`) · 11/11 regresiones SSA de valores (structs, arrays y fn; sin `slot`/`load`/`store`) |
| Diferencial C vs LLVM vs SSA+LLVM (`tests/correr_diferencial.py`) | 83/83 con mismo código de salida y misma salida impresa; argv real 1/1 |
| Verificador de IR (`tests/correr_verificador.py`) | 61/61 IR válidas (normal y optimizada) + 38 casos inválidos rechazados + 4 regresiones CFG (IR094/IR095, IR101–IR107) |
| Optimizador (`tests/correr_optimizador.py`) | 39/39 pruebas · 0 fallos · DCE con efectos (pureza/escrituras), compatibilidad sin efectos, plegado, copias, promoción y C optimizado |
| Constantes y seguridad aritmética (`tests/correr_constantes.py`) | 85/85 pruebas · 0 fallos · semántica, IR095/IR101–IR104, casts flotante→i32, desplazamientos definidos sin UB y pánico runtime C/LLVM/SSA |
| Monomorfización (`tests/correr_genericos.py`) | 111/111 pruebas · C/LLVM/SSA con funciones/métodos genéricos (impl/traits), i32/f32/f64/bool/str, structs, arrays y errores explícitos |
| `Option`/`Result` y `?` (`tests/correr_option_result.py`) | 53/53 pruebas · constructores, `match` exhaustivo con rechazo de ramas tras `_`, propagación temprana, tipos anidados/structs y genéricos en C/LLVM/SSA |
| Enums generales y `match` exhaustivo (`tests/correr_enums.py`) | 65/65 pruebas · variantes unitarias/de tupla/struct, bindings, enums genéricos monomorfizados, patrones de structs y variantes con `..`, enums anidados en structs/Option/genéricos y negativos en C/LLVM/SSA |
| Efectos y paralelismo (`tests/correr_efectos.py`) | 56/56 pruebas · pureza, IO, entorno, pánico, GPU, alias por raíz, seguridad de bucles y motivos de rechazo conservadores |
| Memoria mutable y ownership mínimo (`tests/correr_memoria.py`) | 22/22 pruebas · asignación indexada y campos anidados, límites en compilación/ejecución, raíz `mut` explícita, sin alias mutables (copia por valor) y diferencial C/LLVM/SSA |
| Buffering GPU fase 1 (`tests/correr_gpu_buffering.py`) | 47/47 pruebas · biblioteca CUDA con single/double/triple/adaptive (throughput/latency/stability, reeval con histeresis) y backend directo `gpu(cuda)` |
| Medición de buffering (`benchmarks/bench_buffering.py`) | 25 corridas en RTX 5070 y RTX 5060 Ti (SM 12.0): single/double/triple, 3 políticas adaptive + reeval, 60/144/240 Hz simulados, 0 errores de comprobación, fuga 0 bytes; revisión de cierre corrigió drift cronológico e histéresis de reeval; detalle en `docs/OMEGA_BUFFERING.md` |
| Gráficos Vulkan fase 2 inicial (`tests/correr_graphics_vulkan.py`) | 20/20 pruebas en la corrida del 23/12/2026: compilación de shaders, ventana/swapchain real, FIFO 60, ritmo 45, IMMEDIATE, entrada sintética y modo inválido; detalle en `docs/OMEGA_GRAPHICS.md` |
| Verificador AST (`tests/correr_verificador_ast.py`) | 17/17 pruebas · nodos, atributos, spans, ciclos y JSON |
| Fuzzing y propiedades (`tests/correr_fuzz.py`) | 10/10 pruebas · 83 programas `.gen`, 2×320 entradas de frontend y 500 mutaciones de IR |
| Tipos comunes (`tests/correr_tipos_comun.py`) | 31/31 pruebas · mapas, helpers i32 y reexportaciones |
| Tipos IR (`tests/correr_tipos_ir.py`) | 9/9 pruebas · golden de IR/C/LLVM idéntico en 60/60 programas |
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
- Enums generales definidos por el usuario (`enum Nombre { ... }`), incluidos enums genéricos monomorfizados (`enum Resultado<T, E> { ... }`), con variantes unitarias, de tupla y de struct; construcción cualificada `Enum::Variante`, `Enum::Variante(...)`, `Enum::Variante { campo: valor }` y `Enum<tipos>::Variante`; inferencia de argumentos de tipo desde el contexto o los valores; `match` exhaustivo con patrones `Enum::Variante`, bindings posicionales o por campo, comodín `_`, rechazo de variantes/campos desconocidos, duplicados, aridad incorrecta, patrones de otro enum y recursión sin indirección. El `match` admite patrones de struct (`P { x: a, .. }`, `Caja { b, .. }`) y patrones de variantes de struct con `..`, además de campos posicionales o por nombre. En IR se bajan a un struct con `tag: i32` y un campo por variante/campo; funcionan anidados en structs genéricos, arrays, `Option` y funciones genéricas. Pruebas en `tests/correr_enums.py` (65/65).
- Traits/impl con resolución estática y validación de contrato; faltan traits genéricos de tipo, despacho dinámico, associated types y const generics.
- Structs genéricos definidos por el usuario con monomorfización por argumentos
  de tipo y nombres canónicos en IR (`Caja__i32`, `Par__i32__f64`,
  `Caja__Option__i32`); layouts en C/LLVM y rechazo de recursión sin
  indirección. Pruebas en `tests/correr_genericos.py` (111/111).
- Análisis estático de efectos, alias por raíz y seguridad de bucles paralelos
  en `src/semantica/gen_efectos.py`: pureza, IO, entorno, pánico, GPU,
  llamadas directas/indirectas, lecturas/escrituras y motivos para rechazar
  paralelización; API JSON y CLI, con 56 pruebas. Los `while` se rechazan
  siempre; los `for` se rechazan por límites con efectos, IO, entorno, pánico
  explícito, GPU, salidas tempranas, escrituras compartidas, reducciones o
  llamadas impuras/desconocidas/indirectas. El optimizador consume esta
  información en la DCE para retirar llamadas directas no usadas a funciones
  puras, sin escrituras y sin pánico aritmético potencial, incluidas las
  llamadas encadenadas; el pipeline la calcula desde el AST en `gen_c`,
  `genesis_build` y `gen_runtime`. No implementa hilos ni paralelismo todavía.
- Verificador estructural del AST y AST JSON recursivo en
  `src/parser/gen_verificador_ast.py`: kinds, atributos, spans, ciclos y JSON;
  corrige la serialización de tuplas con nodos (antes fallaba en 10 de los 83
  `.gen`). Pruebas en `tests/correr_verificador_ast.py` (17/17).
- Fuzzing determinista del frontend/IR y programas generados con intérprete
  de referencia y ejecución diferencial C/C-opt/LLVM/SSA en
  `tests/correr_fuzz.py` (10/10, semilla 20261223).
- Mapas y helpers de tipos unificados en `src/ir/gen_tipos_ir.py`:
  primitivos/escalares, `TIPO_C`, `TIPO_LLVM` (con tipos GPU/cuantización),
  representación canónica, nombres IR, mangle/claves, arrays `array__...`
  (con formato heredado `array:` solo en el verificador) y helpers i32; los
  módulos previos conservan sus reexportaciones y fallbacks. Pruebas en
  `tests/correr_tipos_comun.py` (31/31) y golden de IR/C/LLVM para los 60
  programas válidos en `tests/correr_tipos_ir.py` (9/9).

## Limitaciones actuales de Option/Result y ?

- `None`, `Ok` y `Err` necesitan un tipo esperado (anotación `let`, retorno, parámetro o argumento); `Some` infiere el tipo de su payload.
- `?` exige que la función devuelva la misma familia (`Option` con `Option`; `Result` con `Result`) y, en `Result`, el mismo tipo de error. No hay conversión automática entre tipos de error ni entre Option y Result.
- No hay métodos `unwrap`/`expect` ni operador alternativo; el desempaquetado se hace con `match`.
- `None` usado directamente como argumento de una función o método genérico no infiere el parámetro de tipo; hay que pasar una variable anotada (`let x: Option<T> = None;`).
- `Option`/`Result` no admiten `void` ni tipos `fn` como payload. Los structs, los tipos anidados (`Option<Result<T, E>>`) y los genéricos con tipos inferibles están soportados.
- El `match` de variantes es de un nivel; para anidar se usan `match` anidados.
- Los enums de usuario admiten genéricos y patrones de structs y variantes con `..`; sus variantes se construyen y se hacen coincidir con nombre cualificado (`Enum::Variante`). No hay acceso directo a campos de variante fuera de `match`.
- IR tipada de tres direcciones (`gen_ir.py`).
- Verificador de invariantes (`gen_verificador.py`): slots, definición única,
  tipos, dominancia, saltos, terminadores, llamadas, `firma_fn` en llamadas
  indirectas y reglas SSA estrictas (IR105 `slot` prohibido, IR106 `store`
  prohibido, IR107 `setfield`/`setindex` sin destino, IR078 `load` prohibido,
  `zero` y dominancia de bases/índices SSA).
- CFG, dominadores, `idom`, fronteras de dominancia (`gen_cfg.py`).
- SSA completa de valores con nodos `phi` por renombrado en el árbol dominador (`gen_ssa.py`); promueve todos los slots: escalares, structs, arrays y `fn`. Usa `zero` para valores sin inicializar, `setfield`/`setindex` funcionales con destino, `getfield`/`getindex` sobre valores SSA, `phi P`/`phi array__...`/`phi fn`, y llamadas indirectas `call %valor(...)` con `firma_fn`. No quedan `slot`/`store`/`load` en la IR SSA.
- Optimizador (`gen_opt.py`): plegado de constantes enteras con división/resto
  truncados hacia cero (no pliega división por cero, `INT_MIN / -1` ni
  resultados fuera de i32); DCE conserva `lee`, `getindex`, `println`, `printf`
  y las llamadas con efectos; con el resultado opcional de `analiza_efectos`
  retira llamadas directas no usadas a funciones puras sin escrituras, sin
  pánico aritmético potencial y sin llamadas encadenadas con efectos, mientras
  conserva llamadas impuras, con escrituras, con pánico o recursivas;
  propagación de copias y promoción de parámetros conservadoras (corta en
  etiquetas/terminadores/llamadas, no toca slots `fn`).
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
  con pruebas en `tests/correr_gpu_buffering.py` (47/47) y medición en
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

## Limitaciones actuales de funciones como valor

- Solo funciones con nombre en parámetros y variables locales `fn`; no se admiten en campos de struct ni arrays.
- No se puede devolver una función: el retorno de tipo `fn` se rechaza en semántica.
- No hay tipos `fn` anidados (una función que reciba o devuelva otra función).
- Sin anotación, un parámetro `fn` infiere su firma solo desde llamadas directas cuyo argumento sea un identificador; si no hay llamada o llegan firmas distintas, da error. La anotación `fn(...) -> ...` fija la firma exacta.
- Una variable `mut` de tipo `fn` solo se puede reasignar a otra función con la misma firma.
- Las lambdas sin captura solo se admiten como `let nombre = |...| ...;` y se convierten en funciones con nombre; no se pueden pasar directamente como argumento.
- En SSA todos los valores `fn` (incluidos los llamados indirectamente) se promueven: `firma_fn` se emite para temporales y la llamada usa `call %valor(...)`.
- El verificador comprueba `firma_fn` en llamadas indirectas (presencia, aridad y tipos) y valida duplicados, tipos y consistencia de firma con `global`/`store`/`phi` (IR096–IR100).
- Las funciones y métodos genéricos se monomorfizan por tipos concretos; usar una función o método genérico como valor no está soportado todavía.

## No implementado (pendiente)

- **MLIR**: no se usa en ninguna etapa. Tampoco hay `opt`, `llc`, `llvm-as`,
  `llvm-config` ni MLIR en el entorno actual.
- **Préstamos / ownership / lifetimes completos**: no existen referencias,
  préstamos ni análisis de lifetimes. Hay reglas mínimas de ownership (raíz
  `mut` explícita, sin destinos temporales, límites en compilación/ejecución y
  copia por valor sin alias mutables), pero no verificación de memoria completa.
- **`async` / `await`**: no existen. Tampoco hilos, tareas, canales ni runtime escalable.
- **Paquetes y biblioteca estándar**: `use` solo carga `modulo.gen` del mismo
  directorio; no hay gestor de paquetes, biblioteca estándar ni enlazado general.
- **Closures con captura y tuplas**. Los enums generales (incluidos genéricos) y el match
  exhaustivo de variantes ya existen; también los patrones de structs y de
  variantes de struct con `..`. No hay tipo tupla en el lenguaje ni closures con
  captura. Las lambdas sin captura ya existen y las funciones como valor están
  soportadas con las limitaciones indicadas arriba.
- **Traits con despacho dinámico**, **associated types** y **const generics**;
  las funciones y métodos genéricos como valor siguen pendientes.
- **GPU / Tensor Cores / RT en el pipeline**: los bloques `gpu(...)` y `rt { }`
  se reconocen, pero no se bajan a IR. `gpu(cuda)` se compila en el backend
  directo con `gen_cuda.py`/`genesis_build.py` usando la biblioteca de buffering
  `src/backends/cuda/genesis_pipeline.hpp`; `gpu(tensor)` conserva su plantilla
  `wmma` separada y no se verifican en las suites de CPU. El backend gráfico
  Vulkan de fase 2 (`src/backends/vulkan/`) es independiente: tiene ventana y
  swapchain reales para medir V-Sync/VRR/entrada, pero no está integrado en el
  lenguaje, no es un motor, no verifica tearing visual, no usa Tensor/RT Cores y
  no maneja multi-GPU. La biblioteca CUDA de buffering sigue sin swapchain ni
  renderizado.
- **SIMD, intrinsics, información de depuración, ABI avanzada, enlazado entre módulos**.
- **LSP y formateador completos, debugger, profiler, PGO, autopilot real**:
  hay prototipos mínimos de formateador y LSP en `src/tools/`; faltan las
  versiones completas y el resto de herramientas.
- **e-graphs, superoptimizador, STOKE, IA verificada**: prototipos aislados, no
  integrados en el compilador ni medidos.
- **AST y diagnósticos**: cada nodo del AST tiene `span` de línea/columna y los
  errores semánticos (`ErrorTipos`) incluyen línea y columna; el verificador
  comprueba `firma_fn` y sus diagnósticos llevan línea. Faltan diagnósticos
  uniformes en todas las fases.
- **Optimizador**: limitado a pases sobre slots (plegado i32 conservador que
  evita división por cero, `INT_MIN / -1` y resultados fuera de i32, DCE y
  propagación conservadora); falta optimización SSA, inlining, vectorización,
  IPO, LTO, PGO y caché incremental.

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
python tests/correr_gpu_buffering.py
python tests/correr_graphics_vulkan.py
python benchmarks/bench_ejecucion.py
PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_buffering.py
PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_gpu_buffering.py
PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_graphics.py
```
