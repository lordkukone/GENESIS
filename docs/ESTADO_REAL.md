# GENESIS - ESTADO REAL (medido)

Fecha: 22/12/2026
Rama: `feat/p0-p1-genesis` (base `a7564d2` + ciclos de límites de arrays, control de flujo, optimizador seguro, benchmark de ejecución y constantes/división segura)

Este documento es la referencia de lo que existe y lo que falta. Los documentos
de diseño (`GENESIS_ARCHITECTURE.md`, `GENESIS_LANGUAGE_SPEC.md`,
`GENESIS_IR_SPEC.md`, etc.) describen objetivos; no son características
implementadas. La auditoría y el plan están en `AUDIT.md`, `ARCHITECTURE.md`,
`ROADMAP.md` y `BENCHMARKS_BASELINE.md` en la raíz.

## Lo medido

| Prueba | Resultado |
|---|---|
| Ficheros `.gen` | 74 totales: 56 válidos compilados (incluye `lib.gen`, que se salta) + 18 tests de error |
| Ficheros de prueba en C (`tests/correr_tests.py`) | 74/74 (0 fallos) |
| Ficheros de prueba en LLVM (`tests/correr_tests_llvm.py`) | 74 OK · 0 fallos · 0 no soportados · 7/7 regresiones LLVM |
| SSA + LLVM (`tests/correr_tests_ssa.py`) | 74/74 · 30 nodos `phi` · 4/4 regresiones SSA |
| Diferencial C vs LLVM vs SSA+LLVM (`tests/correr_diferencial.py`) | 74/74 con mismo código de salida y misma salida impresa; argv real 1/1 |
| Verificador de IR (`tests/correr_verificador.py`) | 56/56 IR válidas (normal y optimizada) + 33 casos inválidos rechazados + 4 regresiones CFG |
| Optimizador (`tests/correr_optimizador.py`) | 33/33 pruebas · 0 fallos |
| Constantes y seguridad aritmética (`tests/correr_constantes.py`) | 45/45 pruebas · 0 fallos |
| Monomorfización (`tests/correr_genericos.py`) | 24/24 pruebas · C/LLVM/SSA con genéricos i32/f32/f64/bool/str y errores de inferencia |
| Benchmark de ejecución (`benchmarks/bench_ejecucion.py`) | 2 workloads × 3 vías: misma salida validada; 2M iteraciones, `-O2`, 5 ejecuciones cronometradas |

Los tests de error incluyen los casos de `fn` como valor (`error_fn_*`),
índices constantes fuera de rango (`error_array_indice_fuera.gen`), `break`/
`continue` fuera de bucle y `return` incompatible con el retorno. Los casos nuevos
de constantes, división/resto y pánico runtime están en el runner dedicado
`tests/correr_constantes.py` (sin cambiar el número de `.gen`).

Las regresiones cubren diagnósticos IR040, IR043, IR084, IR087 a IR103 y los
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
- Seguridad aritmética de constantes y división:
  - semántica: evaluador i32 (índices, `+ - * / %` y negación) que rechaza
    división/resto por cero, `INT_MIN / -1`, `INT_MIN % -1`, overflow constante
    y `/=`/`%=` con divisor constante cero;
  - verificador: IR101 (división/resto por cero constante), IR102 (overflow de
    división/resto constante) e IR103 (overflow aritmético constante) en IR normal;
  - ejecución C/LLVM/SSA: pánico con código 1 antes de `/`, `%`, `+`, `-`, `*` y
    la negación para divisor cero, `INT_MIN / -1`, overflow aritmético y
    negación de `INT_MIN`, con mensajes `PANIC: division por cero`, `PANIC:
    modulo por cero`, `PANIC: desbordamiento en division`, `PANIC: desbordamiento
    en modulo`, `PANIC: desbordamiento en suma`, `PANIC: desbordamiento en resta`,
    `PANIC: desbordamiento en multiplicacion` o `PANIC: desbordamiento en
    negacion`.
- Monomorfización real de funciones genéricas por llamada: `id<T>`, `suma<T>`, varios parámetros de tipo, retorno inferido en forma corta, cuerpos en bloque y parámetros `fn(T) -> T`; la IR y los backends reciben solo tipos concretos (sin `$T`/`T`). Los métodos genéricos y usar una función genérica como valor se rechazan.
- Traits/impl básicos con resolución estática; faltan traits/métodos genéricos, associated types y const generics.
- IR tipada de tres direcciones (`gen_ir.py`).
- Verificador de invariantes (`gen_verificador.py`): slots, definición única,
  tipos, dominancia, saltos, terminadores, llamadas, `firma_fn` en llamadas
  indirectas y reglas SSA.
- CFG, dominadores, `idom`, fronteras de dominancia (`gen_cfg.py`).
- SSA con nodos `phi` por renombrado en el árbol dominador (`gen_ssa.py`).
- Optimizador (`gen_opt.py`): plegado de constantes enteras con división/resto
  truncados hacia cero (no pliega división por cero, `INT_MIN / -1` ni
  resultados fuera de i32); DCE conserva `lee`, `getindex`, `call`, `println` y
  `printf`; propagación de copias y promoción de parámetros conservadoras
  (corta en etiquetas/terminadores/llamadas, no toca slots `fn`).
- Backend C y backend LLVM con f32/f64, casts, structs/arrays tipados, `printf`
  y nodos `phi`; ambos usan comprobación de límites en `getindex`.

## Limitaciones actuales de funciones como valor

- Solo funciones con nombre en parámetros y variables locales `fn`; no se admiten en campos de struct ni arrays.
- No se puede devolver una función: el retorno de tipo `fn` se rechaza en semántica.
- No hay tipos `fn` anidados (una función que reciba o devuelva otra función).
- Sin anotación, un parámetro `fn` infiere su firma solo desde llamadas directas cuyo argumento sea un identificador; si no hay llamada o llegan firmas distintas, da error. La anotación `fn(...) -> ...` fija la firma exacta.
- Una variable `mut` de tipo `fn` solo se puede reasignar a otra función con la misma firma.
- Las lambdas sin captura solo se admiten como `let nombre = |...| ...;` y se convierten en funciones con nombre; no se pueden pasar directamente como argumento.
- En SSA los slots `fn` permanecen en memoria; no se promueven a `phi`.
- El verificador comprueba `firma_fn` en llamadas indirectas (presencia, aridad y tipos) y valida duplicados, tipos y consistencia de firma con `global`/`store`/`phi` (IR096–IR100).
- Las funciones genéricas se monomorfizan por tipos concretos; usar una función genérica como valor o métodos genéricos no está soportado todavía.

## No implementado (pendiente)

- **MLIR**: no se usa en ninguna etapa. Tampoco hay `opt`, `llc`, `llvm-as`,
  `llvm-config` ni MLIR en el entorno actual.
- **Préstamos / ownership / lifetimes**: no existen. Hay límites de arrays y
  aritmética segura (constantes y runtime, incluido overflow de `+`/`-`/`*` y
  negación), pero no verificación de memoria.
- **`Option` / `Result`**: no existen en el lenguaje; no hay `?` ni propagación
  de errores.
- **`async` / `await`**: no existen. Tampoco hilos, tareas, canales ni runtime escalable.
- **Paquetes y biblioteca estándar**: `use` solo carga `modulo.gen` del mismo
  directorio; no hay gestor de paquetes, biblioteca estándar ni enlazado general.
- **Enums, closures, pattern matching completo**. Las lambdas sin captura ya
  existen y las funciones como valor están soportadas con las limitaciones
  indicadas arriba; las lambdas que capturan variables y los closures siguen
  pendientes.
- **Traits con despacho dinámico**, **associated types** y **const generics**;
  los métodos genéricos y las funciones genéricas como valor siguen pendientes.
- **GPU / Tensor Cores / RT en el pipeline**: los bloques `gpu(...)` y `rt { }`
  se reconocen, pero no se bajan a IR. Hay prototipos separados que no se
  verifican en este estado.
- **SIMD, intrinsics, información de depuración, ABI avanzada, enlazado entre módulos**.
- **LSP, formateador, debugger, profiler, PGO, autopilot real**.
- **e-graphs, superoptimizador, STOKE, IA verificada**: prototipos aislados, no
  integrados en el compilador ni medidos.
- **AST y diagnósticos**: cada nodo del AST tiene `span` de línea/columna y los
  errores semánticos (`ErrorTipos`) incluyen línea y columna; el verificador
  comprueba `firma_fn` y sus diagnósticos llevan línea. Faltan diagnósticos
  uniformes en todas las fases.
- **Optimizador**: limitado a pases sobre slots (plegado i32 sin modelar
  overflow, DCE y propagación conservadora); falta optimización SSA, inlining,
  vectorización, IPO, LTO, PGO y caché incremental.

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
python tests/correr_diferencial.py
python benchmarks/bench_ejecucion.py
```
