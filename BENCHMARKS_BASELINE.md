# GENESIS — Benchmarks baseline

Fecha: 22/12/2026 · Rama: `feat/p0-p1-genesis` · Entorno: Intel Core i9-10900K
(10 núcleos / 20 hilos), Windows 11 Pro 10.0.26300, Python 3.12.9, gcc de
MSYS2 (`C:\msys64\mingw64\bin\gcc.exe`), clang 23.1.7
(`C:\Program Files\LLVM\bin\clang.exe`), `PYTHONDONTWRITEBYTECODE=1`.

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

## 7. Lo que no está medido

- No hay comparación medida frente a C/C++/Rust/Zig nativos (el C del benchmark
  de ejecución es la propia salida de GENESIS).
- No hay mediciones GPU/Tensor/RT/multi-GPU re-medidas en este ciclo; los
  prototipos de `src/backends/` no forman parte de estas suites.
- No hay medición de tamaño de ejecutable, latencia, throughput ni PGO.
- No se debe presentar ninguna cifra histórica de GFLOPS/TOPS/bucles como
  resultado actual de este baseline.
