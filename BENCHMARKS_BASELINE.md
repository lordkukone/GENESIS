# GENESIS — Benchmarks baseline

Fecha: 22/12/2026 · Rama: `feat/p0-p1-genesis` · Entorno: Intel Core i9-10900K
(10 núcleos / 20 hilos), Windows 11 Pro 10.0.26300, Python 3.12.9, gcc de
MSYS2 y clang 23.1.7 en PATH, `PYTHONDONTWRITEBYTECODE=1`. Medición histórica del 22/12/2026; el estado actual está en `README.md` y `docs/ESTADO_REAL.md`.

Las cifras de esta página son mediciones reales de este entorno. No se usan
cifras históricas no re-medidas.

> **Aviso de estado:** las cifras de suites de ciclos anteriores son históricas.
> El estado actual medido está en `README.md` y `docs/ESTADO_REAL.md`.

## 1. Estado inicial de las suites

Antes de modificar código (commit base `a7564d2`):

```bash
PYTHONDONTWRITEBYTECODE=1 python tests/correr_tests.py
PYTHONDONTWRITEBYTECODE=1 python tests/correr_tests_llvm.py
PYTHONDONTWRITEBYTECODE=1 python tests/correr_tests_ssa.py
PYTHONDONTWRITEBYTECODE=1 python tests/correr_diferencial.py
PYTHONDONTWRITEBYTECODE=1 python tests/correr_verificador.py
```

Resultado: C 67 tests · 0 fallos; LLVM 67 OK · 7/7 regresiones; SSA+LLVM 67 OK ·
30 `phi` · 4/4 regresiones; diferencial 67/67 · argv 1/1; verificador 54/54 IR
válidas · 24 negativos · 4 regresiones CFG. Todos exit 0.

## 2. Fallo del benchmark original y corrección

`benchmarks/bench_compilador.py` en `a7564d2` **no era ejecutable**:

```text
KeyError: 'tipo_ret' en gen_ir.py al llamar a a_ir(ast) después de que
analiza() fallara en un test de error.
```

El script capturaba la excepción de semántica y seguía bajando el AST a IR. Se
corrigió para excluir del benchmark los `.gen` que no pasan semántica+IR. El
arnés mide ahora tres vías (C, LLVM y SSA+LLVM) y muestra el número de ficheros
válidos y líneas reales.

## 3. Baseline antes de los cambios (con arnés corregido)

Medido con el mismo conjunto de ficheros válidos que había al inicio
(54 ficheros válidos de 67 `.gen`; 535 líneas GENESIS; 5 ejecuciones):

| Vía | Mediana | Mín–máx | Velocidad mediana |
|---|---:|---:|---:|
| C (parser, tipos, IR, optimizador y generación C) | 36,7 ms | 35,9–40,3 ms | 1.471 prog/s · 14.574 líneas/s |
| LLVM (parser, tipos, IR y generación LLVM) | 31,1 ms | 29,8–34,2 ms | 1.736 prog/s · 17.199 líneas/s |
| SSA+LLVM (parser, tipos, IR, SSA y generación LLVM) | 40,8 ms | 39,7–44,5 ms | 1.322 prog/s · 13.102 líneas/s |

No incluye gcc, clang ni la verificación de IR.

## 4. Medición de compilación tras los ciclos 1–5

Comando reproducible:

```bash
PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_compilador.py
```

Conjunto actual: 74 ficheros `.gen` totales; 56 válidos compilados (549 líneas
GENESIS); 5 ejecuciones. Los 18 restantes son tests de error que no llegan a IR.
Medición del 22/12/2026 tras los cambios de constantes, división y overflow
aritmético en ejecución:

| Vía | Mediana | Mín–máx | Velocidad mediana |
|---|---:|---:|---:|
| C (parser, tipos, IR, optimizador y generación C) | 42,1 ms | 41,6–47,2 ms | 1.332 prog/s · 13.054 líneas/s |
| LLVM (parser, tipos, IR y generación LLVM) | 37,5 ms | 36,4–37,9 ms | 1.494 prog/s · 14.642 líneas/s |
| SSA+LLVM (parser, tipos, IR, SSA y generación LLVM) | 47,8 ms | 46,8–48,7 ms | 1.172 prog/s · 11.489 líneas/s |

Esta medición sustituye a la anterior del mismo conjunto (C 43,6 ms, LLVM 39,1 ms,
SSA+LLVM 53,8 ms); el conjunto de 56 ficheros y 549 líneas no cambió.

**Advertencia de comparación:** el conjunto de programas cambió entre baseline y
esta medición (54 → 56 válidos; 535 → 549 líneas) porque se añadieron pruebas de
límites de arrays. Las diferencias respecto al baseline de la sección 3 no
demuestran una regresión ni una mejora de velocidad. En esta máquina la
variación entre ejecuciones es apreciable; la medición se presenta como línea
base reproducible del estado actual, no como comparativa de rendimiento.

## 5. Estado de las suites tras los cambios

Resultado real (todos exit 0):

| Suite | Resultado |
|---|---|
| C (`correr_tests.py`) | 74 tests · 0 fallos |
| LLVM (`correr_tests_llvm.py`) | 74 OK · 0 fallo · 0 no soportados · 7/7 regresiones |
| SSA+LLVM (`correr_tests_ssa.py`) | 74 OK · 0 fallo · 30 `phi` · 4/4 regresiones |
| Diferencial | 74/74 · argv 1/1 |
| Verificador | 56/56 IR válidas · 33 negativos · 4 regresiones CFG · 0 fallos |
| Optimizador (`correr_optimizador.py`) | 33/33 · 0 fallos |
| Constantes y seguridad aritmética (`correr_constantes.py`) | 45/45 · 0 fallos |

## 6. Benchmark de ejecución C vs LLVM vs SSA+LLVM (medido)

Comando reproducible:

```bash
PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_ejecucion.py
```

Por defecto usa los workloads `benchmarks/ejecucion/arrays_bucle.gen` y
`bucle_entero.gen`, 2.000.000 iteraciones pasadas por `argv(1)`, `-O2` en gcc
y clang, una ejecución de validación de salida, 2 calentamientos extra y 5
ejecuciones cronometradas por vía en orden rotado. Opciones disponibles:
`--runs`, `--iter`, `--opt`, `--warmup`, `--workload` y `--timeout`.

Alcance y método:

- C: gcc 16.2.0 sobre `gen_c(optimiza(gen_ir))`; LLVM: clang 23.1.7 sobre
  `gen_llvm(gen_ir)`; SSA+LLVM: clang 23.1.7 sobre `gen_llvm(gen_ssa(gen_ir))`.
- Tiempo: pared del proceso completo (arranque + ejecución + salida) medido en
  Python con `time.perf_counter`.
- Memoria: working set pico (`PeakWorkingSetSize`) y commit pico
  (`PeakPagefileUsage`) del proceso hijo mediante `GetProcessMemoryInfo` de
  Windows; no incluye el proceso Python.
- Antes de cronometrar se exige que las tres vías devuelvan código 0 y la
  misma salida impresa.
- Incluye el arranque del proceso y el runtime del sistema. C usa gcc y
  LLVM/SSA+LLVM usan clang; no es una comparación aislada de un solo backend.

Medición del 22/12/2026 tras los cambios de constantes, división y overflow
aritmético en ejecución, en el entorno indicado arriba (Windows 11, Python
3.12.9, gcc 16.2.0, clang 23.1.7). Salidas comunes validadas: `249706` en
`arrays_bucle` y `257117` en `bucle_entero`:

| Workload | Vía | Tiempo mediano (mín–máx) | Working set pico mediano (mín–máx) | Commit pico mediano (mín–máx) |
|---|---|---:|---:|---:|
| `arrays_bucle` | C (gcc) | 15,89 ms (13,07–22,42) | 3,67 MiB (3,66–3,67) | 0,58 MiB (0,58–0,59) |
| `arrays_bucle` | LLVM (clang) | 16,91 ms (13,75–20,19) | 3,85 MiB (3,85–3,85) | 0,62 MiB (0,61–0,62) |
| `arrays_bucle` | SSA+LLVM (clang) | 17,03 ms (14,50–27,37) | 3,85 MiB (3,85–3,85) | 0,62 MiB (0,61–0,62) |
| `bucle_entero` | C (gcc) | 21,55 ms (20,28–21,63) | 3,67 MiB (3,66–3,67) | 0,58 MiB (0,58–0,59) |
| `bucle_entero` | LLVM (clang) | 21,41 ms (20,39–21,79) | 3,85 MiB (3,85–3,85) | 0,62 MiB (0,62–0,62) |
| `bucle_entero` | SSA+LLVM (clang) | 21,85 ms (21,01–22,55) | 3,85 MiB (3,85–3,85) | 0,62 MiB (0,62–0,63) |

Lectura de esta medición, sin afirmar mejoras:

- Los tiempos medianos de `arrays_bucle` quedaron entre 15,89 y 17,03 ms; los
  de `bucle_entero`, entre 21,41 y 21,85 ms. La variación entre ejecuciones es
  apreciable y en este entorno aparecieron picos aislados; no se concluye
  mejora ni regresión con estos datos frente a la medición anterior.
- El working set pico estuvo entre 3,66 y 3,85 MiB y el commit pico entre 0,58
  y 0,63 MiB. Las diferencias son pequeñas y están dominadas por el arranque y
  el runtime; los workloads no asignan memoria dinámica.
- También se probó `--opt 0` con 200.000 iteraciones en ambos workloads: las
  tres vías coinciden en salida. Durante un ciclo anterior se corrigió que LLVM
  emitiera `alloca` dentro de bucles (desbordaba la pila a `-O0`); ahora todos
  los `alloca` van al bloque `entry`.
- Esta medición es posterior a los helpers de pánico runtime de división/resto
  y overflow aritmético; no se concluye mejora ni regresión de rendimiento.
- Estas cifras son una línea base reproducible, no una demostración de mejora
  de rendimiento.

## 7. Medición de optimizaciones SSA (24/12/2026)

Se añadió una cuarta vía a los dos scripts existentes para medir el pase
`optimiza_ssa` (plegado constante, propagación de copias/`phi` triviales, DCE e
inlining): `SSA+LLVM optimizada` en `bench_compilador.py` y `SSA+LLVM opt
(clang)` en `bench_ejecucion.py`.

### 7.1 Compilación

Comando reproducible:

```bash
PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_compilador.py 3
```

Conjunto actual: 103 ficheros `.gen` totales, 69 válidos compilados, 776 líneas
GENESIS, 3 ejecuciones. Mediana (mín–máx):

| Vía | Mediana | Mín–máx | Velocidad mediana |
|---|---:|---:|---:|
| C (gcc) | 90,1 ms | 89,8–97,2 ms | 766 prog/s · 8.617 líneas/s |
| LLVM (clang) | 80,5 ms | 79,2–81,5 ms | 857 prog/s · 9.638 líneas/s |
| SSA+LLVM (clang) | 97,3 ms | 94,8–97,6 ms | 709 prog/s · 7.972 líneas/s |
| SSA+LLVM optimizada (clang) | 149,9 ms | 147,3–182,8 ms | 460 prog/s · 5.178 líneas/s |

La vía optimizada añade el coste de `optimiza_ssa` al pipeline (mediana +52,6 ms
sobre 69 programas; también incluye la inicialización del bucle IA verificado).
No es una mejora de velocidad de compilación; es el coste medido del pase.

### 7.2 Ejecución

Comando reproducible:

```bash
PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_ejecucion.py
```

2 workloads, 2.000.000 iteraciones, `-O2`, validación de salida, 2
calentamientos y 5 ejecuciones cronometradas. Salidas comunes validadas:
`249706` en `arrays_bucle` y `257117` en `bucle_entero`:

| Workload | Vía | Tiempo mediano (mín–máx) | Working set pico mediano (mín–máx) | Commit pico mediano (mín–máx) |
|---|---|---:|---:|---:|
| `arrays_bucle` | C (gcc) | 12,25 ms (12,07–12,43) | 3,65 MiB (3,65–3,65) | 0,58 MiB (0,58–0,59) |
| `arrays_bucle` | LLVM (clang) | 13,05 ms (12,96–13,19) | 3,85 MiB (3,84–3,85) | 0,62 MiB (0,62–0,63) |
| `arrays_bucle` | SSA+LLVM (clang) | 12,84 ms (12,72–12,91) | 3,84 MiB (3,84–3,85) | 0,62 MiB (0,62–0,63) |
| `arrays_bucle` | SSA+LLVM opt (clang) | 12,76 ms (12,67–12,98) | 3,84 MiB (3,84–3,84) | 0,62 MiB (0,61–0,62) |
| `bucle_entero` | C (gcc) | 18,55 ms (18,39–18,97) | 3,65 MiB (3,65–3,65) | 0,58 MiB (0,58–0,59) |
| `bucle_entero` | LLVM (clang) | 19,03 ms (18,72–19,53) | 3,85 MiB (3,84–3,85) | 0,62 MiB (0,62–0,63) |
| `bucle_entero` | SSA+LLVM (clang) | 18,98 ms (18,78–19,68) | 3,85 MiB (3,84–3,85) | 0,62 MiB (0,62–0,62) |
| `bucle_entero` | SSA+LLVM opt (clang) | 19,05 ms (18,85–19,38) | 3,85 MiB (3,84–3,85) | 0,62 MiB (0,62–0,63) |

Lectura medida, sin afirmar mejora de rendimiento:

- El pase SSA elimina 2 nodos `phi` muertos en `arrays_bucle` y 1 en
  `bucle_entero` (la SSA pasa de 75 a 73 líneas de instrucciones sin contar la
  cabecera del comentario `; opt-ssa` en `arrays_bucle`, y de 40 a 39 en
  `bucle_entero`).
- Con `clang -O2`, las medianas de ejecución de SSA+LLVM y SSA+LLVM optimizada
  quedan dentro del ruido de medición (12,84 vs 12,76 ms y 18,98 vs 19,05 ms);
  no se concluye mejora ni regresión de tiempo de ejecución.
- El working set y el commit pico no cambian de forma apreciable; el benchmark
  incluye el arranque del proceso y no aísla el runtime.
- El beneficio verificado del pase está en las pruebas funcionales: plegado de
  constantes enteras/bool/flotantes y casts, eliminación de copias y `phi`
  triviales, DCE a punto fijo y reducción de llamadas por inlining (73/73 en
  `tests/correr_optimizador.py`).

## 8. Pases SSA reales SCCP y CSE/GVN (25/12/2026; §8.3 y §8.4 del 24/12/2026; §8.5 del 26/12/2026)

Comando reproducible para §8.1 y §8.2 (medidos el 25/12/2026):

```bash
PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_optimizador_ssa.py --runs 3
```

Entorno: Windows-11-10.0.26300-SP0, Python 3.12.9. Corpus: 84 programas
validos con `main` en `tests/programas`; 3 ejecuciones de `optimiza_ssa`.
Estos datos de entorno y corpus corresponden a §8.1 y §8.2 (25/12/2026).

### 8.1 Tamano del codigo (25/12/2026)

| Magnitud | Antes | Despues | Cambio |
|---|---:|---:|---:|
| Lineas SSA | 1387 | 1164 | -223 (-16,1%) |
| Bloques | 168 | 143 | -25 (-14,9%) |
| Nodos `phi` | 39 | 26 | -13 (-33,3%) |
| Ramas `brfalse` | 62 | 41 | -21 (-33,9%) |
| Llamadas | 86 | 63 | -23 (-26,7%) |
| Lineas LLVM | 47441 | 47189 | -252 (-0,5%) |

56/84 programas tienen menos lineas SSA. En una pasada aislada sobre la SSA
sin optimizar, SCCP reduce 1387 → 1356 lineas SSA y 62 → 50 `brfalse`; CSE
crea 80 `alias` (cada uno elimina una expresion repetida).

### 8.2 Tiempo del optimizador (25/12/2026)

| Medicion | Mediana (min-max) | Coste medio |
|---|---:|---:|
| `optimiza_ssa` sobre el corpus | 363,73 ms (319,41-376,22 ms) | 4,33 ms/programa |
| SCCP aislado | 28,07 ms (24,44-30,02 ms) | - |
| CSE aislado | 13,89 ms (11,11-16,43 ms) | - |

### 8.3 Coste de compilacion actual (24/12/2026)

Esta subseccion conserva la medicion del 24/12/2026: no se volvio a medir el
25/12/2026 y usa un corpus anterior, distinto del de §8.1 y §8.2.

`PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_compilador.py 3` imprime
103 `.gen` totales, 73 validos compilados y 817 lineas; el conjunto no es
identico al de §7 (69 validos, 776 lineas), por lo que no se compara 1:1:

| Via | Mediana (min-max) | Velocidad mediana |
|---|---:|---:|
| C | 160,7 ms (137,9-162,3 ms) | 454 prog/s · 5085 lineas/s |
| LLVM | 116,4 ms (115,0-140,5 ms) | 627 prog/s · 7020 lineas/s |
| SSA+LLVM | 147,9 ms (143,5-175,6 ms) | 493 prog/s · 5522 lineas/s |
| SSA+LLVM optimizada | 318,4 ms (310,9-384,1 ms) | 229 prog/s · 2566 lineas/s |

La via optimizada añade ~170,5 ms de mediana sobre el corpus actual (incluye
SCCP, CSE, alias, IA verificada, e-graph, inline y DCE). No es una mejora de
velocidad de compilacion; es el coste medido de los pases.

### 8.4 Ejecucion (24/12/2026)

Esta subseccion conserva la medicion del 24/12/2026: no se volvio a medir el
25/12/2026.

`PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_ejecucion.py --runs 3
--warmup 1` (2 workloads, 2.000.000 iteraciones, `-O2`, salidas validadas:
`249706` y `257117`):

| Workload | C (gcc) | LLVM (clang) | SSA+LLVM (clang) | SSA+LLVM opt (clang) |
|---|---:|---:|---:|---:|
| `arrays_bucle` | 15,89 ms | 14,78 ms | 15,51 ms | 15,18 ms |
| `bucle_entero` | 22,97 ms | 23,72 ms | 26,26 ms | 25,81 ms |

Working set pico ~3,65-3,85 MiB en todas las vias. Las diferencias entre
SSA+LLVM y SSA+LLVM optimizada quedan dentro del ruido (y el rango de SSA+LLVM
en `bucle_entero` es 24,45-47,84 ms); no se afirma mejora ni regresion de
tiempo de ejecucion.

### 8.5 Ahorro del precalculo de mascaras en ramas constantes (26/12/2026)

`PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_optimizador_ssa.py --runs 3`
incluye un caso sintetico con una cadena anidada de 300 ramas constantes,
900 bloques y efectos I/O y panico (`println`/`assert`) en ambos brazos. SCCP
pliega las 300 ramas y aplica 1500 cambios. La columna "sin precalculo" mide
el recorrido del subgrafo por rama de la version anterior, solo como
referencia dentro del mismo benchmark:

| Medicion | Mediana (min-max) |
|---|---:|
| SCCP completo con precalculo | 27,02 ms (26,82-27,41 ms) |
| Fase de mascaras con precalculo | 2,33 ms (2,32-2,46 ms) |
| Fase de mascaras sin precalculo (referencia) | 864,71 ms (863,55-870,42 ms) |

La fase de mascaras pasa de 864,71 ms a 2,33 ms: ~371,8 veces menos tiempo.
En una comparacion ejecutada contra la version anterior completa del modulo
(`4e2fe67^`), SCCP completo paso de 873,34 ms a 27,24 ms (~32 veces menos).
El corpus actual no muestra este efecto porque sus funciones tienen pocas
ramas constantes con efectos; esta prueba sintetica aisla el motivo del
precalculo y confirma que el coste crece de forma lineal con las ramas en
lugar de cuadratica.

## 9. Lo que no está medido

- No hay comparación medida frente a C/C++/Rust/Zig nativos (el C del benchmark
  de ejecución es la propia salida de GENESIS).
- No hay mediciones GPU/Tensor/RT/multi-GPU re-medidas en este ciclo; los
  prototipos de `src/backends/` no forman parte de estas suites.
- No hay medición de tamaño de ejecutable, latencia, throughput ni PGO.
- No se debe presentar ninguna cifra histórica de GFLOPS/TOPS/bucles como
  resultado actual de este baseline.
