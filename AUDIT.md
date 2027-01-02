# GENESIS â€” AuditorÃ­a tÃ©cnica

Fecha: 22/12/2026 Â· Rama: `feat/p0-p1-genesis` Â· Commit base: `a7564d2` (mÃ¡s los cambios de este ciclo).

> **Aviso de estado:** este documento es una auditorÃ­a histÃ³rica de los ciclos 1â€“6.
> Las cifras de suites que aparecen aquÃ­ no son el estado actual; consulta
> `README.md`, `docs/ESTADO_REAL.md` y `docs/GENESIS_PLAN_10.md` para el estado
> medido vigente.

Este documento separa lo medido de lo pendiente. No usa cifras histÃ³ricas no re-medidas.

## 1. LÃ­nea base ejecutada antes de tocar cÃ³digo

Comandos ejecutados desde la raÃ­z:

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
| C (`correr_tests.py`) | 67 tests Â· 0 fallos |
| LLVM (`correr_tests_llvm.py`) | 67 OK Â· 0 fallos Â· 7/7 regresiones |
| SSA+LLVM (`correr_tests_ssa.py`) | 67 OK Â· 30 `phi` Â· 4/4 regresiones |
| Diferencial | 67/67 Â· argv 1/1 |
| Verificador | 54/54 IR vÃ¡lidas Â· 24 negativos Â· 4 regresiones CFG Â· 0 fallos |

El arnÃ©s `benchmarks/bench_compilador.py` **fallaba** en este estado con
`KeyError: 'tipo_ret'`: intentaba bajar a IR tests de error despuÃ©s de que
`analiza()` fallara. Se corrigiÃ³ para medir solo los 54 ficheros que sÃ­ compilan
(535 lÃ­neas). La mediciÃ³n base real, antes de los cambios de este ciclo, fue:

- C: mediana 36,7 ms Â· 1.471 programas/s Â· 14.574 lÃ­neas/s
- LLVM: mediana 31,1 ms Â· 1.736 programas/s Â· 17.199 lÃ­neas/s
- SSA+LLVM: mediana 40,8 ms Â· 1.322 programas/s Â· 13.102 lÃ­neas/s

Detalle y entorno en `BENCHMARKS_BASELINE.md`.

## 2. Inventario de componentes

| Componente | Archivo principal | LÃ­neas aprox. | Responsabilidad real |
|---|---|---:|---|
| Lexer/parser | `src/parser/gen_parser.py` | 684 | Tokens, AST, mÃ³dulos locales, desazucarado de lambdas |
| SemÃ¡ntica/tipos | `src/semantica/gen_tipos.py` | 600 | Tipos estrictos, structs, arrays, `fn` como valor, comprobaciones |
| IR tipada | `src/ir/gen_ir.py` | 600 | Bajada a IR textual de tres direcciones con slots |
| Verificador | `src/ir/gen_verificador.py` | 820 | Invariantes de IR, tipos, dominancia, CFG, SSA y llamadas |
| CFG/dominancia | `src/ir/gen_cfg.py` | 209 | Bloques, aristas, dominadores, `idom`, fronteras |
| SSA | `src/ir/gen_ssa.py` | 228 | Cytron con `phi`; promueve escalares, no structs/arrays/`fn` |
| Optimizador | `src/ir/gen_opt.py` | 122 | PromociÃ³n de parÃ¡metros, plegado, copias, DCE |
| Backend C | `src/compiler/gen_c.py` | 475 | C desde IR; compila con gcc |
| Backend LLVM | `src/compiler/gen_llvm.py` | 701 | LLVM IR textual; compila con clang |
| Build/runtime | `genesis_build.py`, `gen_runtime.py` | 192 | Build bÃ¡sico y reparto Windows/WinRM con rutas fijas |
| Prototipos GPU/RT | `src/backends/` | â€” | CUDA/tensor/RT separados del pipeline; no integrados en IR |
| Pruebas | `tests/` | â€” | Programas `.gen`, runners C/LLVM/SSA/diferencial/verificador |

Total Python del compilador principal: ~5.000 lÃ­neas.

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
  verificador tiene otro mapa de tipos vÃ¡lidos.
- `gen_verificador.py` importa `gen_cfg.py`; `gen_ssa.py` importa `gen_cfg.py`.
- `gen_parser.py` resuelve `use` fusionando declaraciones de `modulo.gen` del
  mismo directorio; no hay enlazado general.
- `genesis_build.py` y `gen_runtime.py` tienen rutas absolutas de Windows
  (`gcc`, `clang`, `vcvars64.bat`, `nvcc`, IP y recurso de red).
- Los runners de tests duplican lÃ³gica de compilaciÃ³n/ejecuciÃ³n y listas de
  rutas de compiladores.
- Los prototipos GPU/tensor/RT estÃ¡n separados: `gpu(...)` y `rt { }` se
  reconocen en parser, pero no tienen bajada a IR dentro del pipeline principal.

## 4. Los diez problemas tÃ©cnicos de mayor impacto

1. **Accesos a arrays sin lÃ­mites (crÃ­tico, resuelto en ciclo 1).** `getindex`
   y `setindex` no comprobaban lÃ­mites en C/LLVM; `a[5]` en un array de 3
   compilaba y leÃ­a memoria fuera del array. El verificador tampoco rechazaba
   `setindex`/`getindex` literales fuera de rango.
2. **Control de flujo y retorno invÃ¡lidos aceptados por semÃ¡ntica (crÃ­tico,
   resuelto en ciclo 2).** `break`/`continue` fuera de bucle se aceptaban y
   desaparecÃ­an silenciosamente en IR. `return 1` en funciÃ³n void y `return;`
   en funciÃ³n `i32` llegaban a IR invÃ¡lida o incorrecta.
3. **Verificador incompleto para `firma_fn` (alto, resuelto).** Ya rechaza
   `firma_fn` duplicadas, valida tipos de retorno/parÃ¡metros y comprueba que la
   firma declarada coincida con `global %fn`, `store` o `phi` (IR096â€“IR100);
   quedan por endurecer alias y flujos indirectos mÃ¡s complejos.
4. **DiagnÃ³sticos sin ubicaciÃ³n uniforme (alto, resuelto en semÃ¡ntica/AST).**
   Lexer, parser y semÃ¡ntica ya llevan lÃ­nea/columna; el AST guarda `span` por
   nodo. El verificador lleva lÃ­nea; faltan diagnÃ³sticos uniformes en otras fases.
5. **Cobertura y mediciÃ³n insuficientes (medio, parcial).** El benchmark de
   compilaciÃ³n estaba roto por tests de error y ya se corrigiÃ³; tambiÃ©n hay un
   benchmark reproducible de ejecuciÃ³n y memoria C/LLVM/SSA+LLVM. Faltan
   comparaciones frente a C/C++/Rust/Zig nativos y mediciÃ³n de tamaÃ±o de
   binario/PGO.
6. **Optimizador limitado (alto, parcial).** Hace promociÃ³n de parÃ¡metros,
   plegado de constantes, propagaciÃ³n de copias y DCE sobre slots. El plegado
   entero ya trunca hacia cero como C/LLVM y no pliega divisiÃ³n por cero,
   `INT_MIN / -1` ni resultados fuera de i32; DCE conserva efectos/pÃ¡nicos y
   la propagaciÃ³n/promociÃ³n son conservadoras. Sigue sin haber optimizaciÃ³n
   sobre SSA, inlining, desenrollado, vectorizaciÃ³n, DCE interprocedural ni
   cachÃ© incremental.
7. **GenÃ©ricos y traits incompletos (alto, parcial).** Las funciones
   genÃ©ricas ya se monomorfizan por llamada: cada combinaciÃ³n de tipos concretos
   produce una funciÃ³n especializada y la IR/backends no reciben `$T`/`T`.
   Quedan mÃ©todos genÃ©ricos, usar una funciÃ³n genÃ©rica como valor, associated
   types, const generics y traits con resoluciÃ³n mÃ¡s completa.
8. **Modelo de memoria y errores incompleto (alto, pendiente).** No hay
   ownership, borrowing, lifetimes, alias analysis ni `Option`/`Result`.
   Ahora hay comprobaciÃ³n de lÃ­mites de arrays, rechazo de Ã­ndices constantes
   fuera de rango, rechazo de divisiÃ³n/resto por cero y de overflow constante, y
   pÃ¡nico en ejecuciÃ³n en divisiÃ³n/resto invÃ¡lidos y en overflow de `+`/`-`/`*`
   y negaciÃ³n en C y LLVM/SSA. Falta la verificaciÃ³n de memoria mÃ¡s amplia.
9. **Backends y portabilidad acoplados (medio-alto, pendiente).** Mapas de
   tipos duplicados, rutas fijas de Windows/Visual Studio, ausencia de `opt`,
   `llc`, `llvm-as`, `llvm-config` y MLIR en el entorno actual; no hay capa HIR
   ni MIR separada; C y LLVM no comparten una representaciÃ³n de bajo nivel.
10. **Capacidades de sistema ausentes (alto, pendiente).** Sin concurrencia
    (`async`/`await`, tareas, canales), runtime propio, SIMD/intrinsics,
    PGO/FDO, LSP, formateador, debugger, gestor de paquetes, biblioteca estÃ¡ndar
    amplia, tensores/autodiferenciaciÃ³n nativos ni integraciÃ³n GPU/RT en el
    pipeline. Son fases posteriores; no se declaran implementadas.

## 5. Cambios realizados en este ciclo (con evidencia)

### Ciclo 1 â€” Seguridad de lÃ­mites de arrays

- `src/semantica/gen_tipos.py`: rechazo en compilaciÃ³n de Ã­ndices constantes
  fuera de rango (`a[5]` o `a[-1]` con array de tamaÃ±o 3).
- `src/ir/gen_verificador.py`: diagnÃ³stico IR094 para `setindex` literal fuera
  de rango e IR095 para `getindex` literal fuera de rango.
- `src/compiler/gen_c.py`: helper `__genesis_check_bounds` con `uint32_t` para
  capturar negativos; comprobaciÃ³n antes de cada `getindex`. El `setindex` es
  siempre literal y lo validan la semÃ¡ntica y el verificador.
- `src/compiler/gen_llvm.py`: helper LLVM `@__genesis_check_bounds` con salida
  `PANIC: indice fuera de limites` y `exit(1)`; misma salida y cÃ³digo que C.
- Pruebas nuevas: `error_array_indice_fuera.gen`,
  `panico_array_indice_dinamico.gen`, `panico_array_indice_negativo.gen`.
- `tests/correr_tests.py`, `correr_tests_llvm.py`, `correr_tests_ssa.py` y
  `correr_diferencial.py`: soporte de marcador `// panico: ...` y comprobaciÃ³n
  de pÃ¡nico con cÃ³digo de salida distinto de 0 y mensaje esperado.
- `benchmarks/bench_compilador.py`: arreglo del fallo por tests de error y
  mediciÃ³n reproducible de C, LLVM y SSA+LLVM.

Resultado de ciclo 1: 70 tests en C/LLVM/SSA, 70/70 diferencial, 56 IR vÃ¡lidas,
33 negativos, 4 regresiones CFG, 30 `phi`, todo exit 0.

### Ciclo 2 â€” ValidaciÃ³n de control de flujo y retorno

- `src/semantica/gen_tipos.py`:
  - `break` y `continue` fuera de bucle -> `ErrorTipos`.
  - `return` con valor en funciÃ³n sin retorno/void -> `ErrorTipos`.
  - `return` sin valor en funciÃ³n con retorno -> `ErrorTipos`.
  - propagaciÃ³n de contexto `en_bucle` en bloques `if`, `while`, `for` y `match`.
- Pruebas nuevas: `error_break_fuera_bucle.gen`,
  `error_continue_fuera_bucle.gen`, `error_return_void.gen`,
  `error_return_sin_valor.gen`.

Resultado de ciclo 2: 74 tests en C/LLVM/SSA, 74/74 diferencial, 56 IR vÃ¡lidas,
33 negativos, 4 regresiones CFG, 30 `phi`; todos los comandos exit 0.

### Ciclo 3 â€” Optimizador: divisiÃ³n negativa y seguridad de pases

- `src/ir/gen_opt.py`:
  - `pliega_constantes` reconoce la IR real (`+ - * / %`, temporales `const`,
    negaciÃ³n unaria) y los alias histÃ³ricos; la divisiÃ³n y el resto truncan
    hacia cero (`-7/2 = -3`, `7/-2 = -3`, `-7/-2 = 3`, `-7%2 = -1`).
  - No pliega divisiÃ³n/resto por cero, `INT_MIN / -1` ni resultados fuera de
    i32; olvida constantes en etiquetas y cambios de funciÃ³n.
  - `elimina_muertos` conserva `lee` y `getindex` (efecto de entrada y posible
    pÃ¡nico), ademÃ¡s de `call`/`println`/`printf`.
  - `propaga_copias` olvida el Ãºltimo valor en etiquetas, terminadores y
    llamadas, y no convierte a `alias` las cargas de slots `fn`.
  - La promociÃ³n de parÃ¡metros exige que el slot corresponda a un parÃ¡metro
    real de la cabecera, sin reescrituras ni otros usos; reescribe
    `load %p_x` como `alias %x`, elimina el `firma_fn p_x` huÃ©rfano y no
    promociona parÃ¡metros `fn` (LLVM necesita su slot).
- Pruebas nuevas: `tests/correr_optimizador.py` (33 pruebas) cubre plegado
  directo y sobre IR generada, divisiÃ³n por cero/overflow/`INT_MIN/-1`, DCE
  con `lee`/`getindex`, propagaciÃ³n conservadora, promociÃ³n segura y ejecuciÃ³n
  C optimizada de divisiones negativas y valores `fn`.
- RegresiÃ³n medida: los 55 programas con `main` se ejecutaron con IR original
  y optimizada en C, LLVM y SSA+LLVM (0 diferencias de cÃ³digo/salida); el
  verificador acepta la IR optimizada de los 56 vÃ¡lidos.

Resultado de ciclo 3: 74 tests C/LLVM/SSA, 74/74 diferencial, 56 IR vÃ¡lidas
(normal y optimizada), 33 negativos, 4 regresiones CFG, 33/33 optimizador.

### Ciclo 4 â€” Benchmark de ejecuciÃ³n y memoria

- `benchmarks/bench_ejecucion.py` y `benchmarks/ejecucion/arrays_bucle.gen`,
  `bucle_entero.gen`: compila los workloads por C (gcc), LLVM (clang) y
  SSA+LLVM (clang), exige la misma salida/cÃ³digo 0 en las tres vÃ­as y mide
  tiempo de pared y memoria pico del proceso hijo (`PeakWorkingSetSize` y
  `PeakPagefileUsage` en Windows). Incluye validaciÃ³n, calentamientos, orden
  rotado, mediana, mÃ­nimo y mÃ¡ximo; parÃ¡metros `--runs`, `--iter`, `--opt`,
  `--warmup`, `--workload` y `--timeout`.
- `src/compiler/gen_llvm.py`: todos los `alloca` se emiten en el bloque
  `entry`; antes un `slot` dentro de un bucle reservaba pila en cada iteraciÃ³n
  y desbordaba a `-O0`. El benchmark lo detectÃ³ al probar `--opt 0`.
- MediciÃ³n por defecto (`-O2`, 2.000.000 iteraciones, 5 ejecuciones): tiempo
  mediano entre 13,95 y 16,78 ms en `arrays_bucle` y entre 24,98 y 25,07 ms en
  `bucle_entero`; working set pico entre 3,66 y 3,85 MiB. No se afirma mejora:
  incluye arranque/runtime y C usa gcc frente a clang; detalle en
  `BENCHMARKS_BASELINE.md`.

Resultado de ciclo 4: benchmark ejecutado en las tres vÃ­as (0 diferencias de
salida, tambiÃ©n con `--opt 0`); suites 74/74 C/LLVM/SSA, 74/74 diferencial,
verificador 56/56, optimizador 33/33.

### Ciclo 5 â€” Constantes, divisiÃ³n/resto y desbordamiento

- `src/semantica/gen_tipos.py`: evaluador de expresiones constantes i32 (num,
  negaciÃ³n unaria y `+ - * / %`) con truncamiento hacia cero; rechaza Ã­ndices
  constantes derivados fuera de rango, divisiÃ³n/resto por cero, `INT_MIN / -1`
  e `INT_MIN % -1`, overflow constante de `+ - *` y unario, y `/=`/`%=` con
  divisor constante cero.
- `src/ir/gen_verificador.py`: propaga constantes i32 por funciÃ³n para
  `getindex` (IR095 con temporales y expresiones plegadas) y aÃ±ade IR101
  (divisiÃ³n/resto por cero constante), IR102 (overflow de divisiÃ³n/resto
  constante) e IR103 (overflow aritmÃ©tico constante). `setindex` sigue siendo
  literal en la IR y conserva IR094. En modo SSA se mantiene la comprobaciÃ³n
  literal/estructural del verificador para no rechazar ramas muertas expuestas
  por SSA (p. ej. cortocircuito).
- `src/compiler/gen_c.py` y `src/compiler/gen_llvm.py`: helpers
  `__genesis_check_div`, `__genesis_check_arith` y `__genesis_check_neg` antes
  de `/`, `%`, `+`, `-`, `*` y la negaciÃ³n; en ejecuciÃ³n emiten pÃ¡nico con
  cÃ³digo 1 y mensajes `PANIC: division por cero`, `PANIC: modulo por cero`,
  `PANIC: desbordamiento en division`, `PANIC: desbordamiento en modulo`,
  `PANIC: desbordamiento en suma`, `PANIC: desbordamiento en resta`,
  `PANIC: desbordamiento en multiplicacion` o `PANIC: desbordamiento en
  negacion`.
- `tests/correr_constantes.py`: 45 pruebas nuevas (semÃ¡ntica positiva/negativa,
  verificador IR095/IR101/IR102/IR103, ejecuciÃ³n C/LLVM/SSA con pÃ¡nicos y
  operaciones vÃ¡lidas de divisiÃ³n, resto, suma, resta, multiplicaciÃ³n y
  negaciÃ³n). `tests/correr_optimizador.py` ajusta su prueba de divisiÃ³n por cero
  para no depender de la semÃ¡ntica.

Resultado de ciclo 5: constantes 45/45; suites 74/74 C/LLVM/SSA, 74/74
diferencial, verificador 56/56, 33 negativos, optimizador 33/33, span OK.

Re-mediciÃ³n de benchmarks tras estos cambios (detalle y rangos en
`BENCHMARKS_BASELINE.md`): compilaciÃ³n C 42,1 ms, LLVM 37,5 ms, SSA+LLVM
47,8 ms (56 vÃ¡lidos, 549 lÃ­neas, 5 ejecuciones); ejecuciÃ³n medianas
`arrays_bucle` C 15,89 / LLVM 16,91 / SSA+LLVM 17,03 ms y `bucle_entero` C
21,55 / LLVM 21,41 / SSA+LLVM 21,85 ms, con working set pico 3,67â€“3,85 MiB y
commit 0,58â€“0,63 MiB. No se afirma mejora ni regresiÃ³n.

### Ciclo 6 â€” MonomorfizaciÃ³n real de funciones genÃ©ricas

- `src/semantica/gen_tipos.py`: monomorfizaciÃ³n lazy al comprobar llamadas
  genÃ©ricas. Infiere los tipos ligando cada parÃ¡metro `$Tn` contra el tipo real
  del argumento, rechaza ligaduras inconsistentes o no inferibles, crea una
  especializaciÃ³n (`id__i32`, `suma__f32`, `primero__i32_bool`, ...) con el AST
  sustituido, comprueba su cuerpo con tipos concretos y reutiliza la instancia
  en llamadas posteriores. Soporta varios parÃ¡metros de tipo, retorno inferido en
  forma corta, cuerpos en bloque y parÃ¡metros `fn(T) -> T`. Las plantillas
  genÃ©ricas se eliminan de la IR; los mÃ©todos genÃ©ricos y el uso de funciones
  genÃ©ricas como valor se rechazan con `ErrorTipos`.
- `tests/correr_genericos.py`: 24 pruebas; comprueba especializaciones en IR,
  ausencia de `$T`/`T` en todos los programas vÃ¡lidos, verificaciÃ³n normal,
  optimizada y SSA, ejecuciÃ³n equivalente en C/LLVM/SSA con `i32`, `f32`, `f64`,
  `bool` y `str`, cachÃ© de instancias y errores de tipos/inferencia con lÃ­nea y
  columna.

Resultado de ciclo 6: `tests/correr_genericos.py` 24/24; suites 74/74 C/LLVM/SSA,
74/74 diferencial, verificador 56/56, 33 negativos, optimizador 33/33,
constantes 45/45 y span OK.

## 6. Problemas pendientes inmediatos

Orden recomendado para los prÃ³ximos ciclos (sin fingir que estÃ¡n hechos):

1. [Hecho] Completar el verificador de `firma_fn` (duplicados, tipos y
   consistencia con `global`/`store`/`phi`).
2. [Hecho] AÃ±adir lÃ­nea/columna a los errores semÃ¡nticos y `span` al AST.
3. [Hecho] Corregir y probar el plegado de divisiÃ³n entera negativa y
   endurecer los pases actuales del optimizador. Queda llevar los pases a SSA
   y medir su efecto real.
4. [Hecho] MonomorfizaciÃ³n de funciones genÃ©ricas por llamada (IR/backends sin
   `$T`/`T`, `tests/correr_genericos.py` 24/24). Quedan traits/mÃ©todos
   genÃ©ricos, funciones genÃ©ricas como valor, associated types y const generics.
5. DiseÃ±ar ownership/borrowing/lifetimes y `Option`/`Result` con pruebas
   negativas; no mezclarlo con features no relacionadas.
6. [Hecho] Benchmark reproducible de ejecuciÃ³n y memoria C/LLVM/SSA+LLVM.
   Queda comparar frente a C/C++/Rust/Zig nativos y medir tamaÃ±o/PGO.
7. [Hecho] Endurecer constantes y seguridad aritmÃ©tica: evaluador i32 en
   semÃ¡ntica, IR101â€“IR103/IR095 derivado en verificador y pÃ¡nico runtime en
   divisiÃ³n/resto y overflow de `+ - *`/negaciÃ³n para C/LLVM/SSA.
8. Integrar una bajada real de GPU/tensor en IR o mantener explÃ­cito que los
   prototipos son externos; no afirmar control directo de RT Cores si solo se
   usa una API.

