# GENESIS — Auditoría técnica

Fecha: 22/12/2026 · Rama: `feat/p0-p1-genesis` · Commit base: `a7564d2` (más los cambios de este ciclo).

> **Aviso de estado:** este documento es una auditoría histórica de los ciclos 1–6.
> Las cifras de suites que aparecen aquí no son el estado actual; consulta
> `README.md`, `docs/ESTADO_REAL.md` y `docs/GENESIS_PLAN_10.md` para el estado
> medido vigente.

Este documento separa lo medido de lo pendiente. No usa cifras históricas no re-medidas.

## 1. Línea base ejecutada antes de tocar código

Comandos ejecutados desde la raíz:

```bash
PYTHONDONTWRITEBYTECODE=1 python tests/correr_tests.py
PYTHONDONTWRITEBYTECODE=1 python tests/correr_tests_llvm.py
PYTHONDONTWRITEBYTECODE=1 python tests/correr_tests_ssa.py
PYTHONDONTWRITEBYTECODE=1 python tests/correr_diferencial.py
PYTHONDONTWRITEBYTECODE=1 python tests/correr_verificador.py
```

Resultado real inicial (todas exit 0):

| Suite | Resultado inicial |
|---|---|
| C (`correr_tests.py`) | 67 tests · 0 fallos |
| LLVM (`correr_tests_llvm.py`) | 67 OK · 0 fallos · 7/7 regresiones |
| SSA+LLVM (`correr_tests_ssa.py`) | 67 OK · 30 `phi` · 4/4 regresiones |
| Diferencial | 67/67 · argv 1/1 |
| Verificador | 54/54 IR válidas · 24 negativos · 4 regresiones CFG · 0 fallos |

El arnés `benchmarks/bench_compilador.py` **fallaba** en este estado con
`KeyError: 'tipo_ret'`: intentaba bajar a IR tests de error después de que
`analiza()` fallara. Se corrigió para medir solo los 54 ficheros que sí compilan
(535 líneas). La medición base real, antes de los cambios de este ciclo, fue:

- C: mediana 36,7 ms · 1.471 programas/s · 14.574 líneas/s
- LLVM: mediana 31,1 ms · 1.736 programas/s · 17.199 líneas/s
- SSA+LLVM: mediana 40,8 ms · 1.322 programas/s · 13.102 líneas/s

Detalle y entorno en `BENCHMARKS_BASELINE.md`.

## 2. Inventario de componentes

| Componente | Archivo principal | Líneas aprox. | Responsabilidad real |
|---|---|---:|---|
| Lexer/parser | `src/parser/gen_parser.py` | 684 | Tokens, AST, módulos locales, desazucarado de lambdas |
| Semántica/tipos | `src/semantica/gen_tipos.py` | 600 | Tipos estrictos, structs, arrays, `fn` como valor, comprobaciones |
| IR tipada | `src/ir/gen_ir.py` | 600 | Bajada a IR textual de tres direcciones con slots |
| Verificador | `src/ir/gen_verificador.py` | 820 | Invariantes de IR, tipos, dominancia, CFG, SSA y llamadas |
| CFG/dominancia | `src/ir/gen_cfg.py` | 209 | Bloques, aristas, dominadores, `idom`, fronteras |
| SSA | `src/ir/gen_ssa.py` | 228 | Cytron con `phi`; promueve escalares, no structs/arrays/`fn` |
| Optimizador | `src/ir/gen_opt.py` | 122 | Promoción de parámetros, plegado, copias, DCE |
| Backend C | `src/compiler/gen_c.py` | 475 | C desde IR; compila con gcc |
| Backend LLVM | `src/compiler/gen_llvm.py` | 701 | LLVM IR textual; compila con clang |
| Build/runtime | `genesis_build.py`, `gen_runtime.py` | 192 | Build básico y reparto Windows/WinRM con rutas fijas |
| Prototipos GPU/RT | `src/backends/` | — | CUDA/tensor/RT separados del pipeline; no integrados en IR |
| Pruebas | `tests/` | — | Programas `.gen`, runners C/LLVM/SSA/diferencial/verificador |

Total Python del compilador principal: ~5.000 líneas.

## 3. Mapa de dependencias

```text
texto .gen
  -> parser (lex, AST, use locales, lambdas)
  -> semantica (tipos, firmas, fn como valor)
  -> gen_ir (IR textual con slots)
       -> gen_verificador <- gen_cfg
       -> gen_opt
       -> gen_ssa <- gen_cfg
       -> gen_c -> gcc
       -> gen_llvm (normal o SSA) -> clang
```

Dependencias cruzadas y deuda visibles:

- `gen_c.py` y `gen_llvm.py` mantienen mapas de tipos propios duplicados; el
  verificador tiene otro mapa de tipos válidos.
- `gen_verificador.py` importa `gen_cfg.py`; `gen_ssa.py` importa `gen_cfg.py`.
- `gen_parser.py` resuelve `use` fusionando declaraciones de `modulo.gen` del
  mismo directorio; no hay enlazado general.
- `genesis_build.py` y `gen_runtime.py` tienen rutas absolutas de Windows
  (`gcc`, `clang`, `vcvars64.bat`, `nvcc`, IP y recurso de red).
- Los runners de tests duplican lógica de compilación/ejecución y listas de
  rutas de compiladores.
- Los prototipos GPU/tensor/RT están separados: `gpu(...)` y `rt { }` se
  reconocen en parser, pero no tienen bajada a IR dentro del pipeline principal.

## 4. Los diez problemas técnicos de mayor impacto

1. **Accesos a arrays sin límites (crítico, resuelto en ciclo 1).** `getindex`
   y `setindex` no comprobaban límites en C/LLVM; `a[5]` en un array de 3
   compilaba y leía memoria fuera del array. El verificador tampoco rechazaba
   `setindex`/`getindex` literales fuera de rango.
2. **Control de flujo y retorno inválidos aceptados por semántica (crítico,
   resuelto en ciclo 2).** `break`/`continue` fuera de bucle se aceptaban y
   desaparecían silenciosamente en IR. `return 1` en función void y `return;`
   en función `i32` llegaban a IR inválida o incorrecta.
3. **Verificador incompleto para `firma_fn` (alto, resuelto).** Ya rechaza
   `firma_fn` duplicadas, valida tipos de retorno/parámetros y comprueba que la
   firma declarada coincida con `global %fn`, `store` o `phi` (IR096–IR100);
   quedan por endurecer alias y flujos indirectos más complejos.
4. **Diagnósticos sin ubicación uniforme (alto, resuelto en semántica/AST).**
   Lexer, parser y semántica ya llevan línea/columna; el AST guarda `span` por
   nodo. El verificador lleva línea; faltan diagnósticos uniformes en otras fases.
5. **Cobertura y medición insuficientes (medio, parcial).** El benchmark de
   compilación estaba roto por tests de error y ya se corrigió; también hay un
   benchmark reproducible de ejecución y memoria C/LLVM/SSA+LLVM. Faltan
   comparaciones frente a C/C++/Rust/Zig nativos y medición de tamaño de
   binario/PGO.
6. **Optimizador limitado (alto, parcial).** Hace promoción de parámetros,
   plegado de constantes, propagación de copias y DCE sobre slots. El plegado
   entero ya trunca hacia cero como C/LLVM y no pliega división por cero,
   `INT_MIN / -1` ni resultados fuera de i32; DCE conserva efectos/pánicos y
   la propagación/promoción son conservadoras. Sigue sin haber optimización
   sobre SSA, inlining, desenrollado, vectorización, DCE interprocedural ni
   caché incremental.
7. **Genéricos y traits incompletos (alto, parcial).** Las funciones
   genéricas ya se monomorfizan por llamada: cada combinación de tipos concretos
   produce una función especializada y la IR/backends no reciben `$T`/`T`.
   Quedan métodos genéricos, usar una función genérica como valor, associated
   types, const generics y traits con resolución más completa.
8. **Modelo de memoria y errores incompleto (alto, pendiente).** No hay
   ownership, borrowing, lifetimes, alias analysis ni `Option`/`Result`.
   Ahora hay comprobación de límites de arrays, rechazo de índices constantes
   fuera de rango, rechazo de división/resto por cero y de overflow constante, y
   pánico en ejecución en división/resto inválidos y en overflow de `+`/`-`/`*`
   y negación en C y LLVM/SSA. Falta la verificación de memoria más amplia.
9. **Backends y portabilidad acoplados (medio-alto, pendiente).** Mapas de
   tipos duplicados, rutas fijas de Windows/Visual Studio, ausencia de `opt`,
   `llc`, `llvm-as`, `llvm-config` y MLIR en el entorno actual; no hay capa HIR
   ni MIR separada; C y LLVM no comparten una representación de bajo nivel.
10. **Capacidades de sistema ausentes (alto, pendiente).** Sin concurrencia
    (`async`/`await`, tareas, canales), runtime propio, SIMD/intrinsics,
    PGO/FDO, LSP, formateador, debugger, gestor de paquetes, biblioteca estándar
    amplia, tensores/autodiferenciación nativos ni integración GPU/RT en el
    pipeline. Son fases posteriores; no se declaran implementadas.

## 5. Cambios realizados en este ciclo (con evidencia)

### Ciclo 1 — Seguridad de límites de arrays

- `src/semantica/gen_tipos.py`: rechazo en compilación de índices constantes
  fuera de rango (`a[5]` o `a[-1]` con array de tamaño 3).
- `src/ir/gen_verificador.py`: diagnóstico IR094 para `setindex` literal fuera
  de rango e IR095 para `getindex` literal fuera de rango.
- `src/compiler/gen_c.py`: helper `__genesis_check_bounds` con `uint32_t` para
  capturar negativos; comprobación antes de cada `getindex`. El `setindex` es
  siempre literal y lo validan la semántica y el verificador.
- `src/compiler/gen_llvm.py`: helper LLVM `@__genesis_check_bounds` con salida
  `PANIC: indice fuera de limites` y `exit(1)`; misma salida y código que C.
- Pruebas nuevas: `error_array_indice_fuera.gen`,
  `panico_array_indice_dinamico.gen`, `panico_array_indice_negativo.gen`.
- `tests/correr_tests.py`, `correr_tests_llvm.py`, `correr_tests_ssa.py` y
  `correr_diferencial.py`: soporte de marcador `// panico: ...` y comprobación
  de pánico con código de salida distinto de 0 y mensaje esperado.
- `benchmarks/bench_compilador.py`: arreglo del fallo por tests de error y
  medición reproducible de C, LLVM y SSA+LLVM.

Resultado de ciclo 1: 70 tests en C/LLVM/SSA, 70/70 diferencial, 56 IR válidas,
33 negativos, 4 regresiones CFG, 30 `phi`, todo exit 0.

### Ciclo 2 — Validación de control de flujo y retorno

- `src/semantica/gen_tipos.py`:
  - `break` y `continue` fuera de bucle -> `ErrorTipos`.
  - `return` con valor en función sin retorno/void -> `ErrorTipos`.
  - `return` sin valor en función con retorno -> `ErrorTipos`.
  - propagación de contexto `en_bucle` en bloques `if`, `while`, `for` y `match`.
- Pruebas nuevas: `error_break_fuera_bucle.gen`,
  `error_continue_fuera_bucle.gen`, `error_return_void.gen`,
  `error_return_sin_valor.gen`.

Resultado de ciclo 2: 74 tests en C/LLVM/SSA, 74/74 diferencial, 56 IR válidas,
33 negativos, 4 regresiones CFG, 30 `phi`; todos los comandos exit 0.

### Ciclo 3 — Optimizador: división negativa y seguridad de pases

- `src/ir/gen_opt.py`:
  - `pliega_constantes` reconoce la IR real (`+ - * / %`, temporales `const`,
    negación unaria) y los alias históricos; la división y el resto truncan
    hacia cero (`-7/2 = -3`, `7/-2 = -3`, `-7/-2 = 3`, `-7%2 = -1`).
  - No pliega división/resto por cero, `INT_MIN / -1` ni resultados fuera de
    i32; olvida constantes en etiquetas y cambios de función.
  - `elimina_muertos` conserva `lee` y `getindex` (efecto de entrada y posible
    pánico), además de `call`/`println`/`printf`.
  - `propaga_copias` olvida el último valor en etiquetas, terminadores y
    llamadas, y no convierte a `alias` las cargas de slots `fn`.
  - La promoción de parámetros exige que el slot corresponda a un parámetro
    real de la cabecera, sin reescrituras ni otros usos; reescribe
    `load %p_x` como `alias %x`, elimina el `firma_fn p_x` huérfano y no
    promociona parámetros `fn` (LLVM necesita su slot).
- Pruebas nuevas: `tests/correr_optimizador.py` (33 pruebas) cubre plegado
  directo y sobre IR generada, división por cero/overflow/`INT_MIN/-1`, DCE
  con `lee`/`getindex`, propagación conservadora, promoción segura y ejecución
  C optimizada de divisiones negativas y valores `fn`.
- Regresión medida: los 55 programas con `main` se ejecutaron con IR original
  y optimizada en C, LLVM y SSA+LLVM (0 diferencias de código/salida); el
  verificador acepta la IR optimizada de los 56 válidos.

Resultado de ciclo 3: 74 tests C/LLVM/SSA, 74/74 diferencial, 56 IR válidas
(normal y optimizada), 33 negativos, 4 regresiones CFG, 33/33 optimizador.

### Ciclo 4 — Benchmark de ejecución y memoria

- `benchmarks/bench_ejecucion.py` y `benchmarks/ejecucion/arrays_bucle.gen`,
  `bucle_entero.gen`: compila los workloads por C (gcc), LLVM (clang) y
  SSA+LLVM (clang), exige la misma salida/código 0 en las tres vías y mide
  tiempo de pared y memoria pico del proceso hijo (`PeakWorkingSetSize` y
  `PeakPagefileUsage` en Windows). Incluye validación, calentamientos, orden
  rotado, mediana, mínimo y máximo; parámetros `--runs`, `--iter`, `--opt`,
  `--warmup`, `--workload` y `--timeout`.
- `src/compiler/gen_llvm.py`: todos los `alloca` se emiten en el bloque
  `entry`; antes un `slot` dentro de un bucle reservaba pila en cada iteración
  y desbordaba a `-O0`. El benchmark lo detectó al probar `--opt 0`.
- Medición por defecto (`-O2`, 2.000.000 iteraciones, 5 ejecuciones): tiempo
  mediano entre 13,95 y 16,78 ms en `arrays_bucle` y entre 24,98 y 25,07 ms en
  `bucle_entero`; working set pico entre 3,66 y 3,85 MiB. No se afirma mejora:
  incluye arranque/runtime y C usa gcc frente a clang; detalle en
  `BENCHMARKS_BASELINE.md`.

Resultado de ciclo 4: benchmark ejecutado en las tres vías (0 diferencias de
salida, también con `--opt 0`); suites 74/74 C/LLVM/SSA, 74/74 diferencial,
verificador 56/56, optimizador 33/33.

### Ciclo 5 — Constantes, división/resto y desbordamiento

- `src/semantica/gen_tipos.py`: evaluador de expresiones constantes i32 (num,
  negación unaria y `+ - * / %`) con truncamiento hacia cero; rechaza índices
  constantes derivados fuera de rango, división/resto por cero, `INT_MIN / -1`
  e `INT_MIN % -1`, overflow constante de `+ - *` y unario, y `/=`/`%=` con
  divisor constante cero.
- `src/ir/gen_verificador.py`: propaga constantes i32 por función para
  `getindex` (IR095 con temporales y expresiones plegadas) y añade IR101
  (división/resto por cero constante), IR102 (overflow de división/resto
  constante) e IR103 (overflow aritmético constante). `setindex` sigue siendo
  literal en la IR y conserva IR094. En modo SSA se mantiene la comprobación
  literal/estructural del verificador para no rechazar ramas muertas expuestas
  por SSA (p. ej. cortocircuito).
- `src/compiler/gen_c.py` y `src/compiler/gen_llvm.py`: helpers
  `__genesis_check_div`, `__genesis_check_arith` y `__genesis_check_neg` antes
  de `/`, `%`, `+`, `-`, `*` y la negación; en ejecución emiten pánico con
  código 1 y mensajes `PANIC: division por cero`, `PANIC: modulo por cero`,
  `PANIC: desbordamiento en division`, `PANIC: desbordamiento en modulo`,
  `PANIC: desbordamiento en suma`, `PANIC: desbordamiento en resta`,
  `PANIC: desbordamiento en multiplicacion` o `PANIC: desbordamiento en
  negacion`.
- `tests/correr_constantes.py`: 45 pruebas nuevas (semántica positiva/negativa,
  verificador IR095/IR101/IR102/IR103, ejecución C/LLVM/SSA con pánicos y
  operaciones válidas de división, resto, suma, resta, multiplicación y
  negación). `tests/correr_optimizador.py` ajusta su prueba de división por cero
  para no depender de la semántica.

Resultado de ciclo 5: constantes 45/45; suites 74/74 C/LLVM/SSA, 74/74
diferencial, verificador 56/56, 33 negativos, optimizador 33/33, span OK.

Re-medición de benchmarks tras estos cambios (detalle y rangos en
`BENCHMARKS_BASELINE.md`): compilación C 42,1 ms, LLVM 37,5 ms, SSA+LLVM
47,8 ms (56 válidos, 549 líneas, 5 ejecuciones); ejecución medianas
`arrays_bucle` C 15,89 / LLVM 16,91 / SSA+LLVM 17,03 ms y `bucle_entero` C
21,55 / LLVM 21,41 / SSA+LLVM 21,85 ms, con working set pico 3,67–3,85 MiB y
commit 0,58–0,63 MiB. No se afirma mejora ni regresión.

### Ciclo 6 — Monomorfización real de funciones genéricas

- `src/semantica/gen_tipos.py`: monomorfización lazy al comprobar llamadas
  genéricas. Infiere los tipos ligando cada parámetro `$Tn` contra el tipo real
  del argumento, rechaza ligaduras inconsistentes o no inferibles, crea una
  especialización (`id__i32`, `suma__f32`, `primero__i32_bool`, ...) con el AST
  sustituido, comprueba su cuerpo con tipos concretos y reutiliza la instancia
  en llamadas posteriores. Soporta varios parámetros de tipo, retorno inferido en
  forma corta, cuerpos en bloque y parámetros `fn(T) -> T`. Las plantillas
  genéricas se eliminan de la IR; los métodos genéricos y el uso de funciones
  genéricas como valor se rechazan con `ErrorTipos`.
- `tests/correr_genericos.py`: 24 pruebas; comprueba especializaciones en IR,
  ausencia de `$T`/`T` en todos los programas válidos, verificación normal,
  optimizada y SSA, ejecución equivalente en C/LLVM/SSA con `i32`, `f32`, `f64`,
  `bool` y `str`, caché de instancias y errores de tipos/inferencia con línea y
  columna.

Resultado de ciclo 6: `tests/correr_genericos.py` 24/24; suites 74/74 C/LLVM/SSA,
74/74 diferencial, verificador 56/56, 33 negativos, optimizador 33/33,
constantes 45/45 y span OK.

## 6. Problemas pendientes inmediatos

Orden recomendado para los próximos ciclos (sin fingir que están hechos):

1. [Hecho] Completar el verificador de `firma_fn` (duplicados, tipos y
   consistencia con `global`/`store`/`phi`).
2. [Hecho] Añadir línea/columna a los errores semánticos y `span` al AST.
3. [Hecho] Corregir y probar el plegado de división entera negativa y
   endurecer los pases actuales del optimizador. Queda llevar los pases a SSA
   y medir su efecto real.
4. [Hecho] Monomorfización de funciones genéricas por llamada (IR/backends sin
   `$T`/`T`, `tests/correr_genericos.py` 24/24). Quedan traits/métodos
   genéricos, funciones genéricas como valor, associated types y const generics.
5. Diseñar ownership/borrowing/lifetimes y `Option`/`Result` con pruebas
   negativas; no mezclarlo con features no relacionadas.
6. [Hecho] Benchmark reproducible de ejecución y memoria C/LLVM/SSA+LLVM.
   Queda comparar frente a C/C++/Rust/Zig nativos y medir tamaño/PGO.
7. [Hecho] Endurecer constantes y seguridad aritmética: evaluador i32 en
   semántica, IR101–IR103/IR095 derivado en verificador y pánico runtime en
   división/resto y overflow de `+ - *`/negación para C/LLVM/SSA.
8. Integrar una bajada real de GPU/tensor en IR o mantener explícito que los
   prototipos son externos; no afirmar control directo de RT Cores si solo se
   usa una API.
