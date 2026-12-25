# GENESIS

Prototipo de lenguaje de programación de KUKIA. Tiene doble interfaz (texto + AST JSON) y un compilador escrito en Python, sin dependencias externas, con backends para C y LLVM IR.

GENESIS está en desarrollo. Solo se documenta como hecho lo que se ha ejecutado y medido en este estado. La auditoría técnica está en `AUDIT.md`, la arquitectura real en `ARCHITECTURE.md`, el plan priorizado en `ROADMAP.md` y el baseline en `BENCHMARKS_BASELINE.md`.

## Qué es hoy

Un subconjunto pequeño de lenguaje con:

- lexer, parser y AST canónico en JSON;
- comprobación estricta de tipos;
- IR propia tipada de tres direcciones;
- optimizaciones básicas y verificación de invariantes;
- backend C (gcc) y backend LLVM (clang);
- módulos locales (`use`), lambdas con o sin captura, closures con captura por valor y captura mutable por referencia compartida (celda en heap), y `argv(i)`;
- valores `fn` completos: parámetros, variables locales, retorno, campos de struct/enum, arrays, `Option`/`Result` y lambdas como argumento (firma explícita o inferida);
- `Option<T>` y `Result<T, E>` con `Some`/`None`/`Ok`/`Err`, `match` exhaustivo sobre variantes y propagación temprana con `?`;
- monomorfización real de funciones genéricas: cada llamada concreta genera una función especializada y la IR y los backends solo reciben tipos concretos (sin `$T`/`T`);
- arrays reales `[T; N]` de longitud fija y `[T]` de longitud abierta en parámetros y retorno (especializados por longitud en cada llamada), con copia por valor, arrays anidados, structs, métodos y callbacks;
- comprobación de límites de arrays: rechazo en compilación de índices constantes fuera de rango y pánico en ejecución para índices dinámicos en C y LLVM/SSA;
- comprobación de constantes y aritmética segura: índices constantes derivados, rechazo en compilación de división/resto por cero, `INT_MIN / -1`, `INT_MIN % -1`, overflow constante de `+ - *`, desplazamientos `<<`/`>>` fuera de `0..31` (IR104) y casts constantes flotante→i32 con NaN, infinito o fuera de rango; pánico en ejecución en C y LLVM/SSA para división/resto por cero, `INT_MIN / -1`, overflow de `+`, `-`, `*`, negación y desplazamientos fuera de `0..31` (`PANIC: desplazamiento fuera de rango`), con `<<` envolvente a 32 bits y `>>` aritmético para negativos en C/LLVM/SSA (C usa helpers con aritmética sin signo y desplazamiento aritmético definidos para evitar UB), y para casts flotante→i32 (`PANIC: cast a i32 con NaN`, `PANIC: cast a i32 con infinito`, `PANIC: cast a i32 fuera de rango`);
- validación semántica de `break`/`continue` fuera de bucle y de `return` incompatible con el tipo de retorno;
- pruebas automáticas y suite diferencial entre backends.

```genesis
module demo;

struct Punto { x: i32, y: i32 }

fn suma(a: i32, b: i32) -> i32 = a + b

fn main() -> i32 {
    let p = Punto { x: 3, y: 4 };
    let v = [2, 3, 4];
    mut total = 0;
    for i in 0..10 {
        total += suma(i, 2);
    }
    if total > 20 && total < 100 {
        println("grande");
    } else if total == 20 {
        println("justo");
    }
    return total + p.x + v[0];
}
```

## Estado (lo medido)

Medido el 23/12/2026 en `buffy/p0-ssa-completa` (base `feat/genesis-arquitectura-10`):

| Área | Resultado |
|---|---|
| Ficheros `.gen` | 88 en total: 66 válidos (65 con `main` compilados y `lib.gen`, que se salta) + 22 tests de error |
| Tests totales en C | 88/88 (0 fallos) |
| Tests totales en LLVM | 88 OK · 0 FALLO · 0 no soportados · 8/8 regresiones LLVM |
| IR SSA + LLVM | 88/88 tests · 30 nodos `phi` · 5/5 regresiones SSA · 14/14 regresiones SSA de valores (structs, arrays, closures y fn; sin `slot`/`load`/`store`) |
| Diferencial C vs LLVM vs SSA+LLVM | 88/88 programas con el mismo código de salida y la misma salida impresa; argv real 1/1 |
| Verificador de IR | 66/66 IR válidas (normal, optimizada y SSA, con y sin efectos) + 41 casos inválidos rechazados + 4 regresiones CFG + 9 regresiones de efectos (IR108/IR109; IR094/IR095, IR101–IR109) |
| Optimizador (`tests/correr_optimizador.py`) | 73/73 pruebas · división negativa truncada hacia cero, plegado de enteros/bool/flotantes y casts en SSA, propagación de alias y `phi` triviales, DCE a punto fijo con `phi`, inlining encadenado de un bloque, DCE seguro asistido por efectos (pureza, escrituras, pánico aritmético, índice potencial y `while`) en slots y SSA, verificación de efectos, propagación conservadora y compatibilidad sin efectos |
| Pases SSA (`tests/correr_pases_ssa.py`) | 20/20 pruebas · SCCP con lattice UNDEF/CONST/OVER sobre CFG, propagación por `phi` en aristas ejecutables, plegado de `brfalse` constante, bloques inalcanzables eliminados, entradas `phi` de predecesores muertos limpiadas y `phi` constantes plegados; CSE/GVN con árbol dominador y expresiones conmutativas; conserva llamadas/efectos de ramas constantes muertas; medición en `BENCHMARKS_BASELINE.md` §8 |
| Constantes y seguridad aritmética (`tests/correr_constantes.py`) | 100/100 pruebas · 0 fallos · constantes globales (`const` escalares, cadenas y arrays fijos, referencias adelantadas, shadowing y rechazo de duplicados, colisiones, tipos no soportados, ciclos, mutación y errores constantes), semántica, IR095/IR101–IR104, casts flotante→i32, desplazamientos sin UB y pánico runtime C/LLVM/SSA en desplazamientos y casts |
| Monomorfización (`tests/correr_genericos.py`) | 111/111 pruebas · funciones y métodos genéricos (impl/traits) especializados por tipos concretos en C/LLVM/SSA; IR sin marcadores `$T`/`T` |
| Tipo array (`tests/correr_arrays.py`) | 24/24 pruebas · `[T; N]` fijo y `[T]` abierto en funciones, métodos, retornos anidados y callbacks; arrays en structs, `Option`/`Result`, enums y referencias; límites en compilación y pánico en ejecución; negativos de tipo, longitud y retorno |
| `Option`/`Result` y `?` (`tests/correr_option_result.py`) | 53/53 pruebas · constructores, `match` exhaustivo con rechazo de ramas tras `_`, propagación temprana, tipos anidados/structs y genéricos en C/LLVM/SSA |
| Enums generales y `match` exhaustivo (`tests/correr_enums.py`) | 139/139 pruebas · variantes unitarias/de tupla/struct, enums genéricos monomorfizados con inferencia desde retorno y métodos en `impl Caja<T>` con rechazo de `impl` sin argumentos o parámetros duplicados, tuplas con acceso `t.0`, destructuring `let (a, b) = t` y parámetros con destructuring `fn f((a, b): (i32, i32))`, patrones exhaustivos anidados de structs, tuplas y variantes (incluidas variantes dentro de variantes, structs, tuplas y Option/Result) con `..`, temporales IR/C/LLVM sin colisión con locales `t1`/`t2`/`t16`/`t17` y `g1`/`fc1`/`__gen_call1`, en C/LLVM/SSA |
| Faltantes y herramientas (`tests/correr_faltantes.py`) | 54/54 pruebas · diagnósticos uniformes con código/mensaje/línea/columna en parser, semántica, verificadores AST/IR y backends C/LLVM/MLIR/CUDA con pruebas negativas, emisor MLIR escalar, pipeline LLVM con optimización textual, optimizador SSA con inlining/e-graph, `std::math`/`std::io`, paquetes locales, CLI con caché y perfilado, formateador, LSP con diagnósticos y bajada de `rt { }` válido |
| Biblioteca estándar mínima (`tests/correr_stdlib.py`) | 34/34 pruebas · `String`/`Buffer` mutables, `Vec<T>` (`i32`/`str`/`f64`) con indexado, mapas `std::map`, ficheros `std::fs`, errores comunes `std::error`, `len(str)` en literales, variables, constantes, campos, funciones, arrays y `String::to_str`, Runtime C/LLVM solo si se usa, diferencial C/LLVM/SSA+LLVM/SSA-opt+LLVM, 23 negativos semánticos y 3 pánicos de runtime |
| Herramientas para agentes e IA verificada (`tests/correr_agentes.py`) | 115/115 pruebas · API de lectura/escritura del AST, reparación y refactorización verificadas, explicaciones de errores generadas y comprobadas, bucle IA verificado integrado en `optimiza_ssa`/CLI, ciclo completo de agente programador (`gen_agente.py`: escribe, compila, ejecuta pruebas, lee errores y se corrige hasta pasar; exige `--prueba` en modo borrador y rechaza soluciones que encogen el programa; CLI `agent` y MCP), LSP completo (definición, referencias, rename, code actions, hover, autocompletado, diagnósticos) y MCP propio por stdio |
| Efectos y paralelismo (`tests/correr_efectos.py`) | 59/59 pruebas · pureza, IO, entorno, pánico, GPU, alias por raíz, seguridad de bucles, pánico aritmético en desplazamientos/casts/asignaciones compuestas y motivos de rechazo conservadores |
| Memoria mutable y ownership mínimo (`tests/correr_memoria.py`) | 27/27 pruebas · asignación indexada y campos anidados, límites en compilación/ejecución, raíz `mut` explícita, asignaciones compuestas tipadas, préstamos locales (incluidos prestamos `mut` en bloque), sin alias mutables (copia por valor) y diferencial C/LLVM/SSA |
| Referencias inmutables y mutables (`tests/correr_referencias.py`) | 38/38 pruebas · `&T`/`&mut T` en parámetros, anotaciones `let` y argumentos; ABI oculta `__refret_<fn>` con copia de entrada/salida para `&mut`; reglas mínimas de préstamo (exclusividad `&mut`, múltiples `&`, conflictos entre argumentos, préstamos temporales liberados) y lifetimes verificables (sin retorno de referencias, campos, agregados ni captura/parámetros ref en closures; sin prestar un préstamo ni ocultar variables prestadas); positivos y negativos con diferencial C/LLVM/SSA+LLVM |
| GPU/RT a IR (`tests/correr_gpu_ir.py`) | 37/37 pruebas · `gpu(cuda)` y `gpu(tensor)` bajan a `gpu_map`/`gpu_matmul`; `rt` válido a host y `rt` simbólico a `gpu_map rt`; `gpu_nop`; verificador/efectos/SSA/opt; C/LLVM diferencial; `gen_cuda` desde IR; negativos semánticos e IR |
| Buffering GPU (`tests/correr_gpu_buffering.py`) | 48/48 pruebas · biblioteca CUDA con single/double/triple/adaptive (politicas y reeval) y backend directo |
| Gráficos Vulkan (`tests/correr_graphics_vulkan.py`) | 20/20 pruebas en la corrida del 23/12/2026 · shaders, ventana/swapchain, FIFO, IMMEDIATE, entrada sintética y modo inválido |
| Verificador AST (`tests/correr_verificador_ast.py`) | 17/17 pruebas · nodos, atributos, spans, ciclos y JSON |
| Fuzzing y propiedades (`tests/correr_fuzz.py`) | 28/28 pruebas · 88 programas `.gen`, 2×320 entradas de frontend, 500 mutaciones de IR, programas generados con enums/match (todas las variantes positivas, patrones y 8 negativos) y no regresión de optimización con efectos en C/SSA |
| Tipos comunes (`tests/correr_tipos_comun.py`) | 32/32 pruebas · mapas, helpers i32, payloads `fn` y reexportaciones |
| Tipos IR (`tests/correr_tipos_ir.py`) | 9/9 pruebas · golden de IR/C/LLVM idéntico en 65/65 programas |
| Span del AST (`tests/correr_span.py`) | OK · posiciones exactas |
| Pases SSA medidos (`benchmarks/bench_optimizador_ssa.py`) | 24/12/2026: 65 programas con `main` · SSA 1103 → 885 líneas (-19,8%), bloques 136 → 111 (-18,4%), `phi` 30 → 19 (-36,7%), `brfalse` 51 → 30 (-41,2%), llamadas 43 → 20 (-53,5%), LLVM 12.830 → 12.580 líneas (-1,9%); `optimiza_ssa` mediana 246,95 ms (3,80 ms/programa), SCCP 20,72 ms, CSE 10,31 ms; detalles en `BENCHMARKS_BASELINE.md` §8 |
| Ejecución `arrays_bucle` (2M iter, -O2, mediana) | C 15,89 ms · LLVM 16,91 ms · SSA+LLVM 17,03 ms; working set pico 3,67 / 3,85 / 3,85 MiB |
| Ejecución `bucle_entero` (2M iter, -O2, mediana) | C 21,55 ms · LLVM 21,41 ms · SSA+LLVM 21,85 ms; working set pico 3,67 / 3,85 / 3,85 MiB |
| Compilación C (56 ficheros válidos, 549 líneas) | mediana 42,1 ms · 1.332 programas/s · 13.054 líneas/s (5 ejecuciones; rango 41,6–47,2 ms) |
| Compilación LLVM (56 ficheros válidos, 549 líneas) | mediana 37,5 ms · 1.494 programas/s · 14.642 líneas/s (5 ejecuciones; rango 36,4–37,9 ms) |
| Compilación SSA+LLVM (56 ficheros válidos, 549 líneas) | mediana 47,8 ms · 1.172 programas/s · 11.489 líneas/s (5 ejecuciones; rango 46,8–48,7 ms) |

Benchmark de compilación medido en Intel Core i9-10900K (10 núcleos/20 hilos), Windows 11 Pro 10.0.26300, Python 3.12.9, gcc de MSYS2 y clang 23.1.7, con `PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_compilador.py` (5 ejecuciones, mediana y rango). Mide pipelines sobre los `.gen` que pasan semántica e IR: C (parser, tipos, IR, optimizador y generación de C), LLVM (parser, tipos, IR y generación de LLVM), SSA+LLVM (parser, tipos, IR, SSA y generación de LLVM) y SSA+LLVM optimizada (añade `optimiza_ssa`); no incluye gcc, clang ni la verificación de IR. La medición del 24/12/2026 con la cuarta vía (69 válidos, 776 líneas) está en `BENCHMARKS_BASELINE.md` §7; el baseline anterior (54 válidos, 535 líneas) y la advertencia de comparación están en el mismo documento. La medición nueva de los pases SCCP/CSE y del coste de compilación con el corpus actual (73 válidos, 817 líneas) está en §8.

Benchmark de ejecución medido con `PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_ejecucion.py` (2 workloads, 2.000.000 iteraciones, `-O2`, validación de salida, 2 calentamientos y 5 ejecuciones cronometradas). Mide tiempo de pared y memoria pico del proceso completo; C usa gcc y LLVM/SSA+LLVM usan clang, así que las cifras incluyen arranque, runtime y diferencias de compilador. No se concluye mejora ni regresión: el detalle, los rangos y las advertencias están en `BENCHMARKS_BASELINE.md`. Las cifras de compilación y ejecución de las tablas se midieron el 22/12/2026 tras los cambios de constantes, división y overflow aritmético en ejecución; el conjunto de 56 ficheros válidos no cambió. La fase P0 SSA (23/12/2026) tiene mediciones propias antes/después en `docs/INFORME_P0_SSA_COMPLETA.md` (61 ficheros válidos, 667 líneas).

Comandos que producen estos resultados:

```bash
python tests/correr_tests.py        # C: 88 tests · 0 fallos
python tests/correr_tests_llvm.py   # LLVM: 88 OK · 0 FALLO · 8/8 regresiones
python tests/correr_tests_ssa.py    # SSA+LLVM: 88 OK · 30 phis · 5/5 regresiones · 14/14 valores
python tests/correr_verificador.py  # verificador: 66/66 IR válidas + 41 negativos + 4 regresiones CFG + 9 de efectos
python tests/correr_optimizador.py  # optimizador: 73 pruebas · 0 fallos
python tests/correr_pases_ssa.py   # pases SSA (SCCP/CSE): 20 pruebas · 0 fallos
python tests/correr_constantes.py    # constantes/división: 100 pruebas · 0 fallos
python tests/correr_genericos.py      # monomorfización: 111 pruebas · 0 fallos
python tests/correr_arrays.py         # tipo array: 24 pruebas · 0 fallos
python tests/correr_option_result.py  # Option/Result y ?: 53 pruebas · 0 fallos
python tests/correr_enums.py          # enums y patrones: 128 pruebas · 0 fallos
python tests/correr_faltantes.py      # faltantes y herramientas: 54 pruebas · 0 fallos
python tests/correr_stdlib.py         # biblioteca estándar mínima: 34 pruebas · 0 fallos
python tests/correr_agentes.py        # agentes e IA verificada: 115 pruebas · 0 fallos
python tests/correr_efectos.py        # efectos: 59 pruebas · 0 fallos
python tests/correr_memoria.py     # memoria y ownership: 27 pruebas · 0 fallos
python tests/correr_gpu_ir.py      # GPU/RT a IR: 37 pruebas · 0 fallos
python tests/correr_gpu_buffering.py  # buffering GPU: 48 pruebas · 0 fallos
python tests/correr_graphics_vulkan.py # Vulkan: 20 pruebas · 0 fallos (corrida 23/12/2026)
python tests/correr_verificador_ast.py # verificador AST: 17 pruebas · 0 fallos
python tests/correr_fuzz.py           # fuzzing: 28 pruebas · 0 fallos
python tests/correr_tipos_comun.py    # tipos comunes: 32 pruebas · 0 fallos
python tests/correr_tipos_ir.py       # tipos IR: 9 pruebas · golden 65/65
python tests/correr_span.py           # span del AST: OK
python tests/correr_diferencial.py  # 88/88 C == LLVM == SSA+LLVM
python benchmarks/bench_compilador.py  # C, LLVM, SSA+LLVM y SSA+LLVM optimizada: mediana y rango
python benchmarks/bench_optimizador_ssa.py  # pases SCCP/CSE: tamaño SSA/LLVM y tiempos (3 ejecuciones)
python benchmarks/bench_ejecucion.py  # ejecución C/LLVM/SSA+LLVM/SSA+LLVM opt: tiempo y memoria (5 ejecuciones)
```

Las cifras de rendimiento de bucles, GPU, Tensor Cores, RT, multi-GPU y tamaño de binario no se han re-medido en este estado y no se presentan como medidas.

## Closures y valores `fn`: soporte y limitaciones

Las closures capturan variables locales por valor en el momento de crearse; el entorno se copia y la mutación posterior de la variable original no afecta a la closure. Si algún closure asigna a una variable local `mut` que captura, esa variable se guarda en una celda en heap y las closures que la capturan comparten la referencia: las mutaciones se ven entre closures y fuera de ellas, incluso si el closure escapa de la función. Mutar una variable capturada no mutable se rechaza en semántica (`no se puede mutar una variable capturada inmutable`). Las lambdas pueden tener cuerpo de expresión o bloque, pasarse directamente como argumento, devolverse, guardarse en variables `let`/`mut`, campos de struct o enum, arrays, `Option`/`Result` y encadenarse (`f(1)(2)`). El parámetro puede declararse con firma explícita `f: fn(i32) -> i32` o con `fn` a secas; la firma se infiere de llamadas directas con un identificador o una lambda como argumento.

- Una variable `fn` solo puede contener una función con la misma firma; `mut` permite reasignarla a otra función o closure de la misma firma, pero no cambiar de firma.
- Mutar una variable capturada dentro de la lambda se rechaza en semántica; capturar una variable `mut` y mutarla después fuera de la lambda es válido y la closure conserva el valor capturado.
- `Option<fn(...) -> ...>` y `Result<fn(...) -> ..., E>` están soportados; `void` sigue prohibido como payload.
- En C y LLVM, una closure es un par `{code, env}`; las funciones normales usan wrappers y las lambdas con captura generan thunks con el entorno copiado. Los entornos y las celdas mutables se asignan mediante un registro común: se liberan antes de volver de `main` y con `atexit` ante pánicos o salidas tempranas. En SSA se promueven los valores `fn` (`phi fn`, `firma_fn`, `call %valor(...)`, `make_closure`) sin `slot`/`load`/`store`.
- El verificador exige `firma_fn` en llamadas indirectas, comprueba aridad y tipos, valida duplicados, tipos y consistencia de firma con `store`, `global`, `make_closure` y `phi` (IR096–IR100), aplica las reglas SSA estrictas IR105–IR107 y IR078 y, con `efectos`, contrasta IO, entorno, pánico, llamadas indirectas, pánico aritmético y pureza (IR108/IR109).
- Las funciones genéricas y los métodos genéricos en `impl`/`trait` se monomorfizan por los tipos concretos de sus argumentos; también los métodos de enums genéricos (`impl Caja<T> { ... }`, `impl Resultado<T, E> { ... }`), incluidos métodos con genéricos propios y llamadas encadenadas. Usar una función o método genérico como valor no está soportado todavía. Los entornos y celdas de closure se gestionan con un registro que se libera al terminar `main` y con `atexit` en salidas tempranas; no hay liberación determinista al salir de cada ámbito ni GC.

## Arrays: soporte y limitaciones

- `[T; N]` es un array de longitud fija (`N` entero positivo). El literal `[a, b, c]` infiere la longitud; `let v: [i32] = ...` adopta la longitud del valor.
- `[T]` es un array de longitud abierta. Solo se admite en parámetros y retorno de funciones y métodos: cada llamada concreta genera una especialización con las longitudes reales (`array__<elem>__<N>` en la IR). También se admite dentro de firmas `fn([T]) -> [R]` cuando la longitud se puede concretar en la llamada.
- La longitud de retorno abierta se infiere del tipo esperado, de otro retorno concreto (`return a`, `return m[0]`, `return s.campo`, `return f(a)`) o de un parámetro de array compatible. Si no hay una longitud única, se rechaza con un error claro; todas las ramas de una misma plantilla deben devolver la misma longitud.
- Los arrays se copian por valor; se admiten anidados, en structs, enums, `Option`/`Result` y tras referencias `&T`/`&mut T`. Los índices constantes fuera de rango se rechazan en compilación y los dinámicos provocan `PANIC: indice fuera de limites` en C/LLVM/SSA.
- Limitaciones: no se admiten arrays abiertos en campos de struct/enum, parámetros de lambda ni como retorno de `main`; usar una función o método genérico como valor tampoco está soportado.
- Pruebas en `tests/correr_arrays.py` (24/24) y arrays abiertos genéricos en `tests/correr_genericos.py`.

## Biblioteca estándar mínima

Implementada en `std/` y probada en `tests/correr_stdlib.py` (34/34):

- **Cadenas y buffers mutables** (`std::string`, `std::buffer`): tipos integrados `String` y `Buffer` con `String::nuevo()`, `String::desde(s)`, `Buffer::nuevo()`/`Buffer::desde(s)` y métodos `push_str`, `push`, `len`, `is_empty`, `clear`, `set_str`, `to_str`, `contains`, `equals`, `char_at`, `substr`, `trim` (y alias en español). `str == str` compara contenido (`streq` en IR), `str + str` concatena y `to_str(i32)` convierte un entero a `str`.
- **Arrays dinámicos** (`std::vec`): `Vec<T>::nuevo()` para `i32`, `str` y `f64`; métodos `push`, `pop`, `get`, `set`, `len`, `is_empty`, `clear` y acceso/escritura `v[i]` (con `mut`).
- **Mapas** (`std::map`): `Mapa<K, V>` sobre `Vec<T>` con búsqueda lineal y constructores `mapa_{i32,str}_{i32,str,f64}_nuevo`; `insertar`, `obtener`, `obtener_o`, `get_or`, `tiene`/`contiene`, `quitar`, `len`, `limpiar`.
- **Ficheros y errores** (`std::fs`, `std::error`): `leer`, `leer_texto`, `escribir`, `anexar`, `existe` y `borrar` devuelven `Result<T, Error>` con códigos comunes (0 ok, 1 no encontrado, 2 permiso, 3 existe, 4 E/S, 5 inválido, 6 memoria).
- El runtime `__rt_*` se genera en C y LLVM solo si la IR lo usa; los tipos integrados se pueden sombrear con declaraciones del usuario. No hay liberación de memoria ni recolección de basura.

## Lo que realmente falta (no implementado)

Implementado en el ciclo anterior (54/54 en `tests/correr_faltantes.py`): diagnósticos unificados con código, mensaje y línea/columna en parser (`SYN`/`ErrorSintaxis`), semántica (`SEM001`–`SEM007`), verificadores AST (`AST001`–`AST006`) e IR (`IR001+`), y backends C (`C001`), LLVM (`LLVM001`–`LLVM003`), MLIR (`MLIR001`) y CUDA (`CUDA001`), con salida JSON y pruebas negativas por fase; emisor MLIR escalar (`func`/`arith`/`cf`); pipeline LLVM textual con plegado/DCE, `-O0..-O3`, `opt`/`llc` opcionales, LTO y PGO por flags; optimizador SSA con plegado, inlining y mini e-graph integrado; resolución `std::math`/`std::io` y paquetes locales con `genesis.json`; CLI `build/run/check/emit/profile/fmt/lsp/pkg/cache/debug` con caché incremental; formateador consciente de cadenas/comentarios; LSP con diagnósticos; y bajada de `rt { }` válido al bloque host.

Implementado en el último ciclo (115/115 en `tests/correr_agentes.py`): **ciclo completo del agente programador** (`src/tools/gen_agente.py`) que escribe o parte de un borrador GENESIS, lo compila con el pipeline real (C/LLVM/SSA), ejecuta pruebas contra el ejecutable generado, lee diagnósticos y fallos de prueba y se corrige con un modelo OpenAI-compatible o con reparación local verificada hasta que todas pasen; exige una prueba explícita en modo borrador y rechaza soluciones que encogen el programa; se integra en el CLI (`agent`) y en el MCP (`genesis_agent`), con límite de intentos y sin declarar éxito si no pasan las pruebas. También: API de lectura, escritura y edición del AST (`src/ast_api.py`); reparación automática verificada (variable no declarada, retorno faltante, `match` no exhaustivo, punto y coma, `mut`) y refactorización verificada (rename y anotación de tipos) en `src/tools/gen_repair.py`; explicaciones de errores generadas y comprobadas en `src/tools/gen_explica.py`; bucle IA verificado (`src/ir/gen_ia_loop.py`) que valida equivalencia y compilador y se aplica por defecto dentro de `optimiza_ssa`; LSP completo con definición, referencias, rename, code actions, hover contextual, autocompletado y diagnósticos; MCP propio por stdio con diez herramientas para agentes; y comandos CLI `explain`, `repair`, `refactor`, `ast`, `agent`, `mcp` y `emit ssa-opt`.

Implementado en este ciclo (20/20 en `tests/correr_pases_ssa.py`): pases reales sobre SSA en `src/ir/gen_pases_ssa.py` integrados en `optimiza_ssa`: SCCP con lattice UNDEF/CONST/OVER sobre CFG, propagación por `phi` solo en aristas ejecutables, plegado de `brfalse` constante a `jump`, eliminación de bloques inalcanzables, limpieza de entradas `phi` de predecesores muertos y plegado de `phi` constantes; CSE/GVN con árbol dominador y expresiones conmutativas normalizadas; conserva llamadas y efectos (pánico/IO/GPU) de ramas constantes muertas para no divergir del análisis de efectos. Medición en `BENCHMARKS_BASELINE.md` §8.

Implementado en el ciclo anterior (59/59 efectos, 73/73 optimizador, verificador 66/66 + 41 negativos + 4 regresiones CFG + 9 de efectos, memoria 27/27): integración de `gen_efectos` en el verificador y en los pases SSA, y optimizaciones SSA medidas (plegado entero/bool/flotante/casts, alias y `phi` triviales, DCE a punto fijo con `phi`, inlining encadenado de un bloque; ver `BENCHMARKS_BASELINE.md` §7). El verificador acepta `efectos` en `verificar_ir`/`exige_ir_valida` y contrasta el cierre transitivo de IO, entorno, pánico, llamada indirecta, pánico aritmético y pureza (IR108/IR109); el pipeline lo pasa en `gen_c`, `genesis_build`, `gen_llvm_pipeline`, `gen_cli`, `diagnostico` y el agente. La DCE SSA y la DCE de slots conservan las operaciones aritméticas con pánico potencial cuando el análisis lo indica, retiran solo llamadas directas descartables y `optimiza_ssa` verifica la SSA resultante con efectos; `gen_efectos` también marca `>>`/`<<`, casts y asignaciones compuestas como pánico aritmético.

La revisión posterior de la Etapa 2 corrigió el análisis de efectos de bloques `rt` válidos, la dominancia del índice dinámico de `setindex`, el rechazo de asignaciones compuestas con tipos no numéricos o `%=` sobre flotantes, la propagación de alias/inlining sin tocar cadenas y la DCE SSA separada por función; además simplificó el cálculo de pureza y unificó helpers/constantes del optimizador. La revisión de la integración en optimizador y pipeline añadió `panico_indice` y `bucle_while` para conservar llamadas con índice potencial o `while`, conservó la negación entera con pánico y las escrituras funcionales `setfield`/`setindex`, validó efectos en `gen_llvm_pipeline` (también sin SSA), `gen_cli` profile, `gen_mcp` y `gen_runtime`, y simplificó `_prepara`, la optimización MCP y las importaciones de `gen_opt_ssa`.

Sigue pendiente:

- **MLIR completo**: el emisor cubre un subconjunto escalar y no hay `mlir-opt` ni dialectos propios en este entorno; no se ha verificado con herramientas MLIR reales. Tampoco hay `opt`, `llc`, `llvm-as` ni `llvm-config`; el pipeline LLVM usa clang y su optimizador textual propio. Faltan vectorización, IPO, LTO/PGO de extremo a extremo y caché para C.
- **Préstamos, ownership y lifetimes completos**: hay referencias `&T`/`&mut T` con reglas mínimas de préstamo y lifetimes verificables (ámbito léxico, sin escape de referencias, ABI de copia de entrada/salida para `&mut`), además de las reglas de ownership (raíz `mut`, límites en compilación/ejecución y copia por valor sin alias mutables). No hay lifetimes nominales, préstamos no léxicos (NLL), punteros reales en IR ni verificación de memoria completa tipo Rust.
- **`async` / `await`, hilos, tareas y canales**: no implementado.
- **Paquetes, biblioteca estándar y enlazado general**: hay `std::math`, `std::io`, `std::string`, `std::buffer`, `std::vec`, `std::map`, `std::fs` y `std::error`, además de paquetes locales por ruta con `genesis.json`; faltan descarga/resolución de versiones, enlazado general y una biblioteca estándar amplia (mapas hash, ordenación, red, fechas, etc.).
- **Tipos y características avanzadas**: hay enums generales (incluidos genéricos y sus métodos monomorfizados), tuplas (acceso `t.0`, destructuring `let (a, b) = t` y destructuring de tuplas en parámetros `fn f((a, b): (i32, i32))`), patrones anidados, traits estáticos y genéricos monomorfizados, closures con captura por valor, captura mutable por referencia compartida y valores `fn` completos; los entornos y celdas se liberan al terminar `main` o con `atexit`, pero faltan liberación determinista por ámbito y GC, traits con despacho dinámico, funciones/métodos genéricos como valor, traits genéricos de tipo, associated types, const generics, SIMD/intrinsics y depuración con información de líneas.
- **Diagnósticos**: `analiza_fuente`, `analiza_backend`, el CLI y el LSP unifican sintaxis, AST, semántica, IR, verificador y backends C/LLVM/MLIR/CUDA con código, mensaje y línea/columna; las pruebas negativas cubren cada fase.
- **Verificador**: comprueba duplicados, tipos, `firma_fn` con `global`/`store`/`phi`, SSA estricta, CFG y, opcionalmente, efectos con `gen_efectos` (IR108/IR109); los diagnósticos de IR llevan línea.
- **Optimizador**: hay pases sobre slots y sobre SSA (SCCP con plegado de ramas y bloques muertos, CSE/GVN dominador, plegado de enteros/bool/flotantes/casts, propagación de alias y `phi` triviales, DCE a punto fijo con `phi` y asistido por efectos, inlining encadenado de un bloque, mini e-graph y bucle IA verificado integrado para reglas simples); faltan desenrollado, vectorización, IPO, Memory SSA, optimización de `phi` con valores múltiples y pases sobre agregados complejos.
- **GPU, Tensor Cores y RT**: `gpu(cuda)` y `gpu(tensor)` se validan y bajan a IR (`gpu_map`/`gpu_matmul`/`gpu_nop`), con verificador, efectos, SSA, optimizador y diferencial C/LLVM/SSA+LLVM; `rt { }` válido se baja a host y el `rt` simbólico a `gpu_map rt`. `genesis_build.py` detecta el kernel en IR y genera el `.cu` desde IR (plantilla con buffering para `cuda`/`rt` y `wmma` para Tensor Cores). Los backends de host tratan las ops GPU como comentario/no-op; faltan ejecución GPU real en las suites de CPU, múltiples kernels en un mismo `.cu`, streams/eventos/memoria GPU en el lenguaje y multi-GPU.
- **Herramientas**: el LSP está completo (diagnósticos, hover, autocompletado, definición, referencias, rename y code actions) y el MCP propio expone check, AST, formato, reparación, refactor, explicaciones, optimización, bucle IA y el agente (`genesis_agent`); el CLI añade `explain`, `repair`, `refactor`, `ast`, `agent`, `mcp` y `emit ssa-opt`. El comando `debug` lanza `gdb`/`lldb` si existen (en este entorno faltan). No hay debugger/profiler/GDB integrados, documentación automática ni autopilot completo: el ciclo del agente programador (escribir, compilar, probar, corregir) está integrado; faltan planificación de proyectos multiarchivo, empaquetado y autooptimización.
- **Superoptimizador, STOKE e IA verificada**: el bucle IA verificado está integrado en `optimiza_ssa` y en el CLI; el mini e-graph sigue integrado. Los prototipos `mini_superoptimizador.py` y `stoke_mini.py` siguen aislados.

## Dónde pierde GENESIS (sin adornos)

GENESIS no sustituye hoy a Rust ni a C, y hay que decirlo claro:

- El borrow checker aún no es completo.
- El compilador está escrito en Python y no se auto-compila.
- El ecosistema es cero.
- 88 programas de prueba no son los millones de líneas que un lenguaje real aguanta.

La comparación justa es otra: Rust tiene décadas de trabajo y GENESIS tiene ideas que Rust no trae en el core, como efectos, GPU y verificación propia. GENESIS va un día a la vez. Cada suite que suma lo acerca un poco más, y eso hay que darlo a conocer sin vender humo.

## Componentes reales

```text
src/parser        lexer, parser y AST canonico (JSON)
src/semantica     tipos, structs, arrays, mutabilidad, fn como valor, errores
src/ir            gen_ir.py (IR tipada) · gen_verificador.py (invariantes)
                  gen_cfg.py (CFG y dominancia) · gen_ssa.py (SSA completa con phi)
                  gen_opt.py (plegado, copias, DCE) + prototipos aislados
src/compiler      gen_c.py (backend C) · gen_llvm.py (backend LLVM)
                  genesis_build.py (build basico)
src/ast_api.py    API de lectura/escritura/edicion del AST y simbolos con spans
src/ir            gen_ia_loop.py (bucle IA verificado integrado en optimiza_ssa)
src/tools         gen_format.py, gen_lsp.py (completo), gen_mcp.py, gen_cli.py,
                  gen_pkg.py, gen_repair.py, gen_explica.py, gen_agente.py
                  (formateador, LSP, MCP, CLI, paquetes, reparacion/refactor,
                  explicaciones y ciclo completo del agente programador)
std               biblioteca estandar GENESIS (math, io, string, buffer, vec, map, fs, error)
src/backends      cuda, tensor y rt: prototipos separados del pipeline
tests             programas .gen y runners C, LLVM, SSA+LLVM, verificador y diferencial
docs              diseño, estado real y resultados medidos
dataset           ejemplos para entrenar una LoRA del lenguaje
benchmarks        bench_compilador.py (compilación) · bench_ejecucion.py (ejecución y memoria)
```

## Requisitos

- Python 3.10+ para el compilador (sin dependencias externas).
- GCC o Clang para el código nativo.
- NVIDIA CUDA Toolkit para los prototipos GPU (opcional).
- OptiX SDK para el prototipo RT (opcional).

## Uso

```bash
# compilar y ejecutar un programa (via C)
python src/compiler/gen_c.py programa.gen --run

# via LLVM (valida la IR; --ssa pasa por CFG + SSA con phi)
python src/compiler/gen_llvm.py programa.gen > programa.ll
python src/compiler/gen_llvm.py programa.gen --ssa > programa.ll
clang programa.ll -o programa.exe

# verificar una IR
python src/ir/gen_verificador.py programa.ll --ssa

# herramientas para agentes
python src/tools/gen_cli.py explain programa.gen --json
python src/tools/gen_cli.py repair programa.gen --write
python src/tools/gen_cli.py refactor programa.gen rename suma sumar --write
python src/tools/gen_cli.py ast programa.gen --formato simbolos
python src/tools/gen_cli.py agent --tarea "Devuelve 42" --prueba rc=42 --url http://127.0.0.1:8093/v1
python src/tools/gen_cli.py agent --borrador prog.gen --prueba rc=42 --salida resultado.gen
python src/tools/gen_cli.py lsp
python src/tools/gen_cli.py mcp

# tests
python tests/correr_tests.py        # backend C
python tests/correr_tests_llvm.py   # backend LLVM
python tests/correr_tests_ssa.py    # SSA con phi + LLVM
python tests/correr_verificador.py  # invariantes de la IR
python tests/correr_optimizador.py  # pases del optimizador y C optimizado
python tests/correr_constantes.py    # constantes, división/resto y desbordamiento
python tests/correr_genericos.py     # monomorfización de genéricos
python tests/correr_option_result.py # Option/Result y propagación con ?
python tests/correr_diferencial.py  # C vs LLVM vs SSA: mismo resultado y salida
python benchmarks/bench_ejecucion.py  # ejecución C/LLVM/SSA+LLVM: tiempo y memoria
```

## Filosofía

- La IA **propone**; el compilador y los tests **disponen**.
- Nada se documenta como hecho sin haberlo medido.
- La seguridad de memoria completa tipo Rust sigue pendiente: hay referencias `&T`/`&mut T` con reglas mínimas de préstamo y lifetimes verificables, pero no lifetimes nominales, NLL, punteros reales en IR ni cobertura de todos los casos. `Option`/`Result` y `?` ya existen con las limitaciones indicadas en `docs/ESTADO_REAL.md`.

## Licencia

Por decidir (documento de licencias en `docs/GENESIS_DEPENDENCIES_AND_LICENSES.md`).
