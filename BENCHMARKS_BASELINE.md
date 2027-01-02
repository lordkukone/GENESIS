# GENESIS â€” Benchmarks baseline

Fecha: 22/12/2026 Â· Rama: `feat/p0-p1-genesis` Â· Entorno: Intel Core i9-10900K
(10 nÃºcleos / 20 hilos), Windows 11 Pro 10.0.26300, Python 3.12.9, gcc de
MSYS2 y clang 23.1.7 en PATH, `PYTHONDONTWRITEBYTECODE=1`. MediciÃ³n histÃ³rica del 22/12/2026; el estado actual estÃ¡ en `README.md` y `docs/ESTADO_REAL.md`.

Las cifras de esta pÃ¡gina son mediciones reales de este entorno. No se usan
cifras histÃ³ricas no re-medidas.

> **Aviso de estado:** las cifras de suites de ciclos anteriores son histÃ³ricas.
> El estado actual medido estÃ¡ en `README.md` y `docs/ESTADO_REAL.md`.

## 1. Estado inicial de las suites

Antes de modificar cÃ³digo (commit base `a7564d2`):

```bash
PYTHONDONTWRITEBYTECODE=1 python tests/correr_tests.py
PYTHONDONTWRITEBYTECODE=1 python tests/correr_tests_llvm.py
PYTHONDONTWRITEBYTECODE=1 python tests/correr_tests_ssa.py
PYTHONDONTWRITEBYTECODE=1 python tests/correr_diferencial.py
PYTHONDONTWRITEBYTECODE=1 python tests/correr_verificador.py
```

Resultado: C 67 tests Â· 0 fallos; LLVM 67 OK Â· 7/7 regresiones; SSA+LLVM 67 OK Â·
30 `phi` Â· 4/4 regresiones; diferencial 67/67 Â· argv 1/1; verificador 54/54 IR
vÃ¡lidas Â· 24 negativos Â· 4 regresiones CFG. Todos exit 0.

## 2. Fallo del benchmark original y correcciÃ³n

`benchmarks/bench_compilador.py` en `a7564d2` **no era ejecutable**:

```text
KeyError: 'tipo_ret' en gen_ir.py al llamar a a_ir(ast) despuÃ©s de que
analiza() fallara en un test de error.
```

El script capturaba la excepciÃ³n de semÃ¡ntica y seguÃ­a bajando el AST a IR. Se
corrigiÃ³ para excluir del benchmark los `.gen` que no pasan semÃ¡ntica+IR. El
arnÃ©s mide ahora tres vÃ­as (C, LLVM y SSA+LLVM) y muestra el nÃºmero de ficheros
vÃ¡lidos y lÃ­neas reales.

## 3. Baseline antes de los cambios (con arnÃ©s corregido)

Medido con el mismo conjunto de ficheros vÃ¡lidos que habÃ­a al inicio
(54 ficheros vÃ¡lidos de 67 `.gen`; 535 lÃ­neas GENESIS; 5 ejecuciones):

| VÃ­a | Mediana | MÃ­nâ€“mÃ¡x | Velocidad mediana |
|---|---:|---:|---:|
| C (parser, tipos, IR, optimizador y generaciÃ³n C) | 36,7 ms | 35,9â€“40,3 ms | 1.471 prog/s Â· 14.574 lÃ­neas/s |
| LLVM (parser, tipos, IR y generaciÃ³n LLVM) | 31,1 ms | 29,8â€“34,2 ms | 1.736 prog/s Â· 17.199 lÃ­neas/s |
| SSA+LLVM (parser, tipos, IR, SSA y generaciÃ³n LLVM) | 40,8 ms | 39,7â€“44,5 ms | 1.322 prog/s Â· 13.102 lÃ­neas/s |

No incluye gcc, clang ni la verificaciÃ³n de IR.

## 4. MediciÃ³n de compilaciÃ³n tras los ciclos 1â€“5

Comando reproducible:

```bash
PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_compilador.py
```

Conjunto actual: 74 ficheros `.gen` totales; 56 vÃ¡lidos compilados (549 lÃ­neas
GENESIS); 5 ejecuciones. Los 18 restantes son tests de error que no llegan a IR.
MediciÃ³n del 22/12/2026 tras los cambios de constantes, divisiÃ³n y overflow
aritmÃ©tico en ejecuciÃ³n:

| VÃ­a | Mediana | MÃ­nâ€“mÃ¡x | Velocidad mediana |
|---|---:|---:|---:|
| C (parser, tipos, IR, optimizador y generaciÃ³n C) | 42,1 ms | 41,6â€“47,2 ms | 1.332 prog/s Â· 13.054 lÃ­neas/s |
| LLVM (parser, tipos, IR y generaciÃ³n LLVM) | 37,5 ms | 36,4â€“37,9 ms | 1.494 prog/s Â· 14.642 lÃ­neas/s |
| SSA+LLVM (parser, tipos, IR, SSA y generaciÃ³n LLVM) | 47,8 ms | 46,8â€“48,7 ms | 1.172 prog/s Â· 11.489 lÃ­neas/s |

Esta mediciÃ³n sustituye a la anterior del mismo conjunto (C 43,6 ms, LLVM 39,1 ms,
SSA+LLVM 53,8 ms); el conjunto de 56 ficheros y 549 lÃ­neas no cambiÃ³.

**Advertencia de comparaciÃ³n:** el conjunto de programas cambiÃ³ entre baseline y
esta mediciÃ³n (54 â†’ 56 vÃ¡lidos; 535 â†’ 549 lÃ­neas) porque se aÃ±adieron pruebas de
lÃ­mites de arrays. Las diferencias respecto al baseline de la secciÃ³n 3 no
demuestran una regresiÃ³n ni una mejora de velocidad. En esta mÃ¡quina la
variaciÃ³n entre ejecuciones es apreciable; la mediciÃ³n se presenta como lÃ­nea
base reproducible del estado actual, no como comparativa de rendimiento.

## 5. Estado de las suites tras los cambios

Resultado real (todos exit 0):

| Suite | Resultado |
|---|---|
| C (`correr_tests.py`) | 74 tests Â· 0 fallos |
| LLVM (`correr_tests_llvm.py`) | 74 OK Â· 0 fallo Â· 0 no soportados Â· 7/7 regresiones |
| SSA+LLVM (`correr_tests_ssa.py`) | 74 OK Â· 0 fallo Â· 30 `phi` Â· 4/4 regresiones |
| Diferencial | 74/74 Â· argv 1/1 |
| Verificador | 56/56 IR vÃ¡lidas Â· 33 negativos Â· 4 regresiones CFG Â· 0 fallos |
| Optimizador (`correr_optimizador.py`) | 33/33 Â· 0 fallos |
| Constantes y seguridad aritmÃ©tica (`correr_constantes.py`) | 45/45 Â· 0 fallos |

## 6. Benchmark de ejecuciÃ³n C vs LLVM vs SSA+LLVM (medido)

Comando reproducible:

```bash
PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_ejecucion.py
```

Por defecto usa los workloads `benchmarks/ejecucion/arrays_bucle.gen` y
`bucle_entero.gen`, 2.000.000 iteraciones pasadas por `argv(1)`, `-O2` en gcc
y clang, una ejecuciÃ³n de validaciÃ³n de salida, 2 calentamientos extra y 5
ejecuciones cronometradas por vÃ­a en orden rotado. Opciones disponibles:
`--runs`, `--iter`, `--opt`, `--warmup`, `--workload` y `--timeout`.

Alcance y mÃ©todo:

- C: gcc 16.2.0 sobre `gen_c(optimiza(gen_ir))`; LLVM: clang 23.1.7 sobre
  `gen_llvm(gen_ir)`; SSA+LLVM: clang 23.1.7 sobre `gen_llvm(gen_ssa(gen_ir))`.
- Tiempo: pared del proceso completo (arranque + ejecuciÃ³n + salida) medido en
  Python con `time.perf_counter`.
- Memoria: working set pico (`PeakWorkingSetSize`) y commit pico
  (`PeakPagefileUsage`) del proceso hijo mediante `GetProcessMemoryInfo` de
  Windows; no incluye el proceso Python.
- Antes de cronometrar se exige que las tres vÃ­as devuelvan cÃ³digo 0 y la
  misma salida impresa.
- Incluye el arranque del proceso y el runtime del sistema. C usa gcc y
  LLVM/SSA+LLVM usan clang; no es una comparaciÃ³n aislada de un solo backend.

MediciÃ³n del 22/12/2026 tras los cambios de constantes, divisiÃ³n y overflow
aritmÃ©tico en ejecuciÃ³n, en el entorno indicado arriba (Windows 11, Python
3.12.9, gcc 16.2.0, clang 23.1.7). Salidas comunes validadas: `249706` en
`arrays_bucle` y `257117` en `bucle_entero`:

| Workload | VÃ­a | Tiempo mediano (mÃ­nâ€“mÃ¡x) | Working set pico mediano (mÃ­nâ€“mÃ¡x) | Commit pico mediano (mÃ­nâ€“mÃ¡x) |
|---|---|---:|---:|---:|
| `arrays_bucle` | C (gcc) | 15,89 ms (13,07â€“22,42) | 3,67 MiB (3,66â€“3,67) | 0,58 MiB (0,58â€“0,59) |
| `arrays_bucle` | LLVM (clang) | 16,91 ms (13,75â€“20,19) | 3,85 MiB (3,85â€“3,85) | 0,62 MiB (0,61â€“0,62) |
| `arrays_bucle` | SSA+LLVM (clang) | 17,03 ms (14,50â€“27,37) | 3,85 MiB (3,85â€“3,85) | 0,62 MiB (0,61â€“0,62) |
| `bucle_entero` | C (gcc) | 21,55 ms (20,28â€“21,63) | 3,67 MiB (3,66â€“3,67) | 0,58 MiB (0,58â€“0,59) |
| `bucle_entero` | LLVM (clang) | 21,41 ms (20,39â€“21,79) | 3,85 MiB (3,85â€“3,85) | 0,62 MiB (0,62â€“0,62) |
| `bucle_entero` | SSA+LLVM (clang) | 21,85 ms (21,01â€“22,55) | 3,85 MiB (3,85â€“3,85) | 0,62 MiB (0,62â€“0,63) |

Lectura de esta mediciÃ³n, sin afirmar mejoras:

- Los tiempos medianos de `arrays_bucle` quedaron entre 15,89 y 17,03 ms; los
  de `bucle_entero`, entre 21,41 y 21,85 ms. La variaciÃ³n entre ejecuciones es
  apreciable y en este entorno aparecieron picos aislados; no se concluye
  mejora ni regresiÃ³n con estos datos frente a la mediciÃ³n anterior.
- El working set pico estuvo entre 3,66 y 3,85 MiB y el commit pico entre 0,58
  y 0,63 MiB. Las diferencias son pequeÃ±as y estÃ¡n dominadas por el arranque y
  el runtime; los workloads no asignan memoria dinÃ¡mica.
- TambiÃ©n se probÃ³ `--opt 0` con 200.000 iteraciones en ambos workloads: las
  tres vÃ­as coinciden en salida. Durante un ciclo anterior se corrigiÃ³ que LLVM
  emitiera `alloca` dentro de bucles (desbordaba la pila a `-O0`); ahora todos
  los `alloca` van al bloque `entry`.
- Esta mediciÃ³n es posterior a los helpers de pÃ¡nico runtime de divisiÃ³n/resto
  y overflow aritmÃ©tico; no se concluye mejora ni regresiÃ³n de rendimiento.
- Estas cifras son una lÃ­nea base reproducible, no una demostraciÃ³n de mejora
  de rendimiento.

## 7. MediciÃ³n de optimizaciones SSA (24/12/2026)

Se aÃ±adiÃ³ una cuarta vÃ­a a los dos scripts existentes para medir el pase
`optimiza_ssa` (plegado constante, propagaciÃ³n de copias/`phi` triviales, DCE e
inlining): `SSA+LLVM optimizada` en `bench_compilador.py` y `SSA+LLVM opt
(clang)` en `bench_ejecucion.py`.

### 7.1 CompilaciÃ³n

Comando reproducible:

```bash
PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_compilador.py 3
```

Conjunto actual: 103 ficheros `.gen` totales, 69 vÃ¡lidos compilados, 776 lÃ­neas
GENESIS, 3 ejecuciones. Mediana (mÃ­nâ€“mÃ¡x):

| VÃ­a | Mediana | MÃ­nâ€“mÃ¡x | Velocidad mediana |
|---|---:|---:|---:|
| C (gcc) | 90,1 ms | 89,8â€“97,2 ms | 766 prog/s Â· 8.617 lÃ­neas/s |
| LLVM (clang) | 80,5 ms | 79,2â€“81,5 ms | 857 prog/s Â· 9.638 lÃ­neas/s |
| SSA+LLVM (clang) | 97,3 ms | 94,8â€“97,6 ms | 709 prog/s Â· 7.972 lÃ­neas/s |
| SSA+LLVM optimizada (clang) | 149,9 ms | 147,3â€“182,8 ms | 460 prog/s Â· 5.178 lÃ­neas/s |

La vÃ­a optimizada aÃ±ade el coste de `optimiza_ssa` al pipeline (mediana +52,6 ms
sobre 69 programas; tambiÃ©n incluye la inicializaciÃ³n del bucle IA verificado).
No es una mejora de velocidad de compilaciÃ³n; es el coste medido del pase.

### 7.2 EjecuciÃ³n

Comando reproducible:

```bash
PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_ejecucion.py
```

2 workloads, 2.000.000 iteraciones, `-O2`, validaciÃ³n de salida, 2
calentamientos y 5 ejecuciones cronometradas. Salidas comunes validadas:
`249706` en `arrays_bucle` y `257117` en `bucle_entero`:

| Workload | VÃ­a | Tiempo mediano (mÃ­nâ€“mÃ¡x) | Working set pico mediano (mÃ­nâ€“mÃ¡x) | Commit pico mediano (mÃ­nâ€“mÃ¡x) |
|---|---|---:|---:|---:|
| `arrays_bucle` | C (gcc) | 12,25 ms (12,07â€“12,43) | 3,65 MiB (3,65â€“3,65) | 0,58 MiB (0,58â€“0,59) |
| `arrays_bucle` | LLVM (clang) | 13,05 ms (12,96â€“13,19) | 3,85 MiB (3,84â€“3,85) | 0,62 MiB (0,62â€“0,63) |
| `arrays_bucle` | SSA+LLVM (clang) | 12,84 ms (12,72â€“12,91) | 3,84 MiB (3,84â€“3,85) | 0,62 MiB (0,62â€“0,63) |
| `arrays_bucle` | SSA+LLVM opt (clang) | 12,76 ms (12,67â€“12,98) | 3,84 MiB (3,84â€“3,84) | 0,62 MiB (0,61â€“0,62) |
| `bucle_entero` | C (gcc) | 18,55 ms (18,39â€“18,97) | 3,65 MiB (3,65â€“3,65) | 0,58 MiB (0,58â€“0,59) |
| `bucle_entero` | LLVM (clang) | 19,03 ms (18,72â€“19,53) | 3,85 MiB (3,84â€“3,85) | 0,62 MiB (0,62â€“0,63) |
| `bucle_entero` | SSA+LLVM (clang) | 18,98 ms (18,78â€“19,68) | 3,85 MiB (3,84â€“3,85) | 0,62 MiB (0,62â€“0,62) |
| `bucle_entero` | SSA+LLVM opt (clang) | 19,05 ms (18,85â€“19,38) | 3,85 MiB (3,84â€“3,85) | 0,62 MiB (0,62â€“0,63) |

Lectura medida, sin afirmar mejora de rendimiento:

- El pase SSA elimina 2 nodos `phi` muertos en `arrays_bucle` y 1 en
  `bucle_entero` (la SSA pasa de 75 a 73 lÃ­neas de instrucciones sin contar la
  cabecera del comentario `; opt-ssa` en `arrays_bucle`, y de 40 a 39 en
  `bucle_entero`).
- Con `clang -O2`, las medianas de ejecuciÃ³n de SSA+LLVM y SSA+LLVM optimizada
  quedan dentro del ruido de mediciÃ³n (12,84 vs 12,76 ms y 18,98 vs 19,05 ms);
  no se concluye mejora ni regresiÃ³n de tiempo de ejecuciÃ³n.
- El working set y el commit pico no cambian de forma apreciable; el benchmark
  incluye el arranque del proceso y no aÃ­sla el runtime.
- El beneficio verificado del pase estÃ¡ en las pruebas funcionales: plegado de
  constantes enteras/bool/flotantes y casts, eliminaciÃ³n de copias y `phi`
  triviales, DCE a punto fijo y reducciÃ³n de llamadas por inlining (73/73 en
  `tests/correr_optimizador.py`).

## 8. Pases SSA reales SCCP y CSE/GVN (25/12/2026; Â§8.3 y Â§8.4 del 24/12/2026; Â§8.5 del 26/12/2026)

Comando reproducible para Â§8.1 y Â§8.2 (medidos el 25/12/2026):

```bash
PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_optimizador_ssa.py --runs 3
```

Entorno: Windows-11-10.0.26300-SP0, Python 3.12.9. Corpus: 84 programas
validos con `main` en `tests/programas`; 3 ejecuciones de `optimiza_ssa`.
Estos datos de entorno y corpus corresponden a Â§8.1 y Â§8.2 (25/12/2026).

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
sin optimizar, SCCP reduce 1387 â†’ 1356 lineas SSA y 62 â†’ 50 `brfalse`; CSE
crea 80 `alias` (cada uno elimina una expresion repetida).

### 8.2 Tiempo del optimizador (25/12/2026)

| Medicion | Mediana (min-max) | Coste medio |
|---|---:|---:|
| `optimiza_ssa` sobre el corpus | 363,73 ms (319,41-376,22 ms) | 4,33 ms/programa |
| SCCP aislado | 28,07 ms (24,44-30,02 ms) | - |
| CSE aislado | 13,89 ms (11,11-16,43 ms) | - |

### 8.3 Coste de compilacion actual (24/12/2026)

Esta subseccion conserva la medicion del 24/12/2026: no se volvio a medir el
25/12/2026 y usa un corpus anterior, distinto del de Â§8.1 y Â§8.2.

`PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_compilador.py 3` imprime
103 `.gen` totales, 73 validos compilados y 817 lineas; el conjunto no es
identico al de Â§7 (69 validos, 776 lineas), por lo que no se compara 1:1:

| Via | Mediana (min-max) | Velocidad mediana |
|---|---:|---:|
| C | 160,7 ms (137,9-162,3 ms) | 454 prog/s Â· 5085 lineas/s |
| LLVM | 116,4 ms (115,0-140,5 ms) | 627 prog/s Â· 7020 lineas/s |
| SSA+LLVM | 147,9 ms (143,5-175,6 ms) | 493 prog/s Â· 5522 lineas/s |
| SSA+LLVM optimizada | 318,4 ms (310,9-384,1 ms) | 229 prog/s Â· 2566 lineas/s |

La via optimizada aÃ±ade ~170,5 ms de mediana sobre el corpus actual (incluye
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

## 9. Lo que no estÃ¡ medido

- No hay comparaciÃ³n medida frente a C/C++/Rust/Zig nativos (el C del benchmark
  de ejecuciÃ³n es la propia salida de GENESIS).
- No hay mediciones GPU/Tensor/RT/multi-GPU re-medidas en este ciclo; los
  prototipos de `src/backends/` no forman parte de estas suites.
- No hay mediciÃ³n de tamaÃ±o de ejecutable, latencia, throughput ni PGO.
- No se debe presentar ninguna cifra histÃ³rica de GFLOPS/TOPS/bucles como
  resultado actual de este baseline.

