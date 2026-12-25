# GENESIS — Informe de fase P0: SSA completa

Fecha: 23/12/2026 · Rama: `buffy/p0-ssa-completa` (creada desde
`feat/genesis-arquitectura-10` en `6780bac`) · Checkpoint previo: `c0cc04c`.

Este informe registra la auditoría previa, el plan priorizado y la primera fase
ejecutada del master prompt. Solo presenta como hecho lo compilado, ejecutado y
medido en esta máquina.

## 1. Auditoría previa (antes de modificar)

- Repositorio real: `G:/GENESIS` (Windows 11, Git Bash). La rama original
  `feat/genesis-arquitectura-10` estaba en `6780bac` (MCP de Xoxete); el
  trabajo previo sin commit se conservó en `c0cc04c` sobre la rama nueva.
- Suites no-Vulkan: **18/18 en verde, 0 fallos**. Suite Vulkan documentada como
  intermitente por foco/entrada sintética (`SendInput`).
- Línea base SSA: 83/83 en C, LLVM y SSA+LLVM, 30 nodos `phi`, 4/4 regresiones
  SSA y 7/7 regresiones SSA de valores; verificador 61/61 + 33 negativos.
- En SSA quedaban en memoria los agregados accedidos por campos/índices y los
  `fn` usados como destino de llamada indirecta directa: `gen_ssa.py` solo
  promovía escalares y slots de valor sin acceso ni llamada, y conservaba
  `slot`/`store`/`load`/`setfield %slot`/`getindex %slot`/`call f(...)`.
  El verificador solo prohibía `load`/`store` de slots escalares. El backend
  LLVM no tenía `zero`, operaciones funcionales de agregados ni llamadas
  indirectas sobre valores SSA.
- Deuda técnica observada (no toda resuelta en esta fase):
  - C consume la IR de slots; SSA solo se consume por la vía LLVM.
  - El optimizador trabaja sobre la IR de slots, no sobre SSA.
  - No hay Memory SSA, análisis de alias/escape en la IR ni pases SSA.
  - Documentación histórica con cifras anteriores a esta fase
    (`AUDIT.md`, `BENCHMARKS_BASELINE.md`); se conservan como históricos.
  - El frontend no tiene referencias, préstamos, lifetimes, concurrencia ni
    `async`; `gpu(...)`/`rt { }` no se bajan a IR.
- Benchmarks antes de la fase (guardados en `/tmp`):
  - `python benchmarks/bench_ejecucion.py --runs 3 --iter 200000 --opt 2`:
    `arrays_bucle.gen`: C 8.30 ms · LLVM 8.13 ms · SSA+LLVM 10.24 ms;
    `bucle_entero.gen`: C 9.94 ms · LLVM 8.41 ms · SSA+LLVM 10.17 ms.
  - `python benchmarks/bench_compilador.py` (61 válidos, 667 líneas, 5
    ejecuciones): C 74.3 ms · LLVM 65.7 ms · SSA+LLVM 78.0 ms (mediana).

## 2. Plan técnico priorizado

El master prompt pide P0–P5 completos. El estado real solo permite avanzar por
fases verificables; este es el plan priorizado, sin declarar hecho lo que no
está implementado:

- **P0 — Fiabilidad (en curso)**
  - **P0.1 (ejecutada aquí):** SSA completa para structs, arrays y valores `fn`,
    con verificador estricto y pruebas C/LLVM/SSA.
  - P0.2: fuzzing diferencial y mutacional específico de SSA; más propiedades
    del verificador y del optimizador; validación externa (Alive2,
    sanitizers) cuando esté disponible.
  - P0.3: optimizador sobre SSA (plegado/DCE/eliminación de `phi` triviales)
    con verificación antes y después.
  - P0.4: reproducibilidad y caché incremental; medición de tiempos y
    artefactos reproducibles.
- **P1 — Runtime:** tareas, scheduler, hilos/canales, `async`/`await`, y
  buffering adaptativo CPU/GPU con benchmarks. Partir de interfaces y pruebas
  mínimas; no hay runtime de concurrencia todavía.
- **P2 — Computación avanzada:** kernels CUDA/PTX, Tensor Cores, RT, multi-GPU
  y ejecución distribuida. Existen prototipos aislados (buffering GPU y Vulkan),
  no integrados en el lenguaje; no se declaran capacidades nuevas sin medirlas.
- **P3 — IA nativa:** ampliar AST JSON, consultas semánticas, transformaciones
  verificadas y API de agentes sobre el MCP existente; integración del
  optimizador verificable.
- **P4 — Seguridad futura:** criptografía postcuántica mediante bibliotecas
  auditadas, firmas de paquetes, SBOM y sandboxing; no hay implementación aún.
- **P5 — Ecosistema:** LSP, formatter, debugger, profiler, gestor de paquetes,
  stdlib y aplicaciones de referencia completas; hoy solo hay prototipos.

Cada fase siguiente debe mantener las 19 suites en verde, añadir pruebas y
benchmarks propios, y dejar un commit local reversible.

## 3. Qué se modificó en P0.1

Sin cambios en `gen_c.py` ni en la IR de slots (`gen_ir.py`, `gen_opt.py`):

- `src/ir/gen_ssa.py` (420 líneas): reescrito para promover todos los slots:
  - `%t = zero T` para valores sin inicializar;
  - `setfield`/`setindex` funcionales con destino (`%r = setfield %v, campo, %x`);
  - `getfield`/`getindex` sobre valores SSA;
  - `phi` de tipos struct, array y `fn`;
  - llamadas indirectas sobre valores SSA (`call %valor(...)`);
  - emisión de `firma_fn` para temporales `fn` usados como destino de llamada.
- `src/ir/gen_verificador.py` (1100 líneas): reglas SSA estrictas:
  - IR105: `slot` prohibido en modo SSA;
  - IR106: `store` prohibido en modo SSA;
  - IR107: `setfield`/`setindex` sin destino prohibidos en modo SSA;
  - IR078: `load` prohibido en modo SSA;
  - soporte de `zero`, bases/índices SSA, dominancia de bases y target `%valor`
    de llamadas indirectas con `firma_fn`.
- `src/compiler/gen_llvm.py` (1043 líneas):
  - `zero` -> `freeze %T zeroinitializer` o `freeze ptr null`;
  - `setfield`/`getfield` -> `insertvalue`/`extractvalue`;
  - `setindex`/`getindex` constantes -> `insertvalue`/`extractvalue`; índices
    dinámicos -> `alloca` temporal en `entry` + GEP/load/store;
  - llamadas indirectas sobre valores SSA.
- `tests/correr_tests_ssa.py`: las 3 regresiones que exigían memoria ahora
  exigen SSA sin `slot`/`load`/`store` y operaciones funcionales; se añadieron
  4 regresiones nuevas (mutación de struct con `phi`, array con índice dinámico,
  `fn` mutable con llamada indirecta y `phi fn`, parámetro `fn` llamado como
  valor). Cada regresión comprueba C, LLVM y SSA+LLVM.
- `tests/correr_verificador.py`: 5 negativos SSA nuevos (IR105, IR106, IR107 ×2,
  IR078).

## 4. Capacidades que funcionan realmente

- La salida SSA de los 60 programas con `main` del corpus no contiene `slot`,
  `store` ni `load`: 0/60 en cada caso. Aparecen 9 programas con `setfield`
  funcional, 6 con `setindex` funcional y 2 con `firma_fn` para temporales;
  los 60 pasan `verificar_ir(..., exigir_ssa=True)`.
- SSA+LLVM ejecuta los 83 programas (61 válidos, incluido `lib.gen` saltado, y
  22 errores): 83 OK, 0 fallo, 30 `phi`; regresiones SSA 5/5 (incluye `ssa_assert_falla`
  añadida después) y regresiones SSA de valores 11/11 (structs, arrays con índice constante y dinámico, `fn`,
  mutaciones y llamadas indirectas).
- La verificación SSA rechaza `slot`, `store`, `load` y `setfield`/`setindex`
  sin destino, además de comprobar dominancia, tipos y firmas `fn`.

## 5. Pruebas ejecutadas

Comando: `for t in tests/correr_*.py` (todas las suites; Vulkan aparte).
Resultado: **0 fallos**.

| Suite | Resultado |
|---|---|
| `correr_tests.py` (C) | 83/83 · 0 fallos |
| `correr_tests_llvm.py` | 83 OK · 0 fallo · 8/8 regresiones LLVM (incluye `assert_falla`) |
| `correr_tests_ssa.py` | 83 OK · 0 fallo · 30 `phi` · 5/5 regresiones SSA (incluye `ssa_assert_falla`) · 11/11 regresiones SSA de valores |
| `correr_diferencial.py` | 83/83 C == LLVM == SSA+LLVM · argv 1/1 |
| `correr_verificador.py` | 61/61 válidas · 38 negativos · 4 regresiones CFG |
| `correr_optimizador.py` | 39/39 |
| `correr_constantes.py` | 85/85 |
| `correr_efectos.py` | 56/56 |
| `correr_enums.py` | 127/127 (incluye inferencia por retorno, métodos en enums genéricos, tuplas con `t.0` y destructuring, y patrones anidados con variantes y `..`) |
| `correr_fuzz.py` | 10/10 |
| `correr_genericos.py` | 111/111 |
| `correr_gpu_buffering.py` | 48/48 (incluye adaptativo en biblioteca, banco y `gpu(cuda)`) |
| `correr_memoria.py` | 22/22 |
| `correr_option_result.py` | 53/53 |
| `correr_span.py` | OK |
| `correr_tipos_comun.py` | 31/31 |
| `correr_tipos_ir.py` | 9/9 · golden 60/60 |
| `correr_verificador_ast.py` | 17/17 |
| `correr_graphics_vulkan.py` | 20/20 en esta corrida (suite de ventana/entrada sintética) |

No falló ninguna prueba. La suite Vulkan es sensible al foco de la ventana;
en esta corrida pasó completa. No se modificó el backend Vulkan.

## 6. Benchmarks antes/después

Mismas condiciones en ambas mediciones: Windows 11 10.0.26300, Python 3.12.9,
gcc 16.2.0 de MSYS2, clang 23.1.7, `PYTHONDONTWRITEBYTECODE=1`.

### Ejecución

`python benchmarks/bench_ejecucion.py --runs 3 --iter 200000 --opt 2`
(mediana de 3 ejecuciones cronometradas, 2 calentamientos, tiempo de pared del
proceso completo):

| Workload / vía | Antes | Después |
|---|---:|---:|
| `arrays_bucle` · C (gcc) | 8.30 ms | 7.04 ms |
| `arrays_bucle` · LLVM (clang) | 8.13 ms | 8.30 ms |
| `arrays_bucle` · SSA+LLVM (clang) | 10.24 ms | 7.66 ms |
| `bucle_entero` · C (gcc) | 9.94 ms | 7.99 ms |
| `bucle_entero` · LLVM (clang) | 8.41 ms | 8.39 ms |
| `bucle_entero` · SSA+LLVM (clang) | 10.17 ms | 9.09 ms |

Working set y commit pico se mantuvieron en ~3.84 MiB y ~0.62 MiB para LLVM/SSA.
El backend C no cambió, pero su mediana varió (8.30 -> 7.04 ms), lo que indica
ruido de entorno. Por eso **no se concluye una mejora de rendimiento** por estas
cifras; solo se registra la medición repetible con sus rangos.

### Compilación

`python benchmarks/bench_compilador.py` (61 ficheros válidos, 667 líneas, 5
ejecuciones; parser, tipos, IR, SSA y generación, sin gcc/clang):

| Pipeline | Antes | Después |
|---|---:|---:|
| C | 74.3 ms (821 prog/s) | 66.8 ms (914 prog/s) |
| LLVM | 65.7 ms (928 prog/s) | 57.8 ms (1055 prog/s) |
| SSA+LLVM | 78.0 ms (782 prog/s) | 74.1 ms (823 prog/s) |

La variación de C y LLVM (sin cambios en esos pipelines) también refleja ruido
de la máquina; no se atribuye a SSA. La sobrecarga de SSA frente a LLVM pasó de
12.3 ms a 16.3 ms en estas medianas.

## 7. Compatibilidad de hardware

- x64 Windows 11 con CPU Intel (i9-10900K documentado en `README.md`), Python
  3.12.9, gcc 16.2.0 y clang 23.1.7. Esta fase es de compilador CPU; no cambia
  CUDA, Vulkan ni PTX.
- La suite Vulkan se ejecutó en el hardware local y pasó 20/20. No se
  re-midieron CUDA/Tensor/RT ni se declara compatibilidad GPU nueva.
- No se probó en Linux, macOS, ARM ni otras versiones de compiladores.

## 8. Limitaciones pendientes

- C sigue consumiendo la IR de slots; SSA solo alimenta LLVM.
- No hay Memory SSA, análisis de alias/escape ni pases de optimización sobre
  SSA; el optimizador actual sigue sobre slots.
- El `alloca` temporal para índices dinámicos en LLVM se emite en `entry`; no
  hay promoción a registros ni límite de crecimiento de temporales.
- No hay validación con Alive2, sanitizers ni fuzzing prolongado específico de
  SSA; la cobertura es el corpus de 83 `.gen`, 5 negativos nuevos y 11
  regresiones SSA de valores.
- Siguen sin existir referencias, préstamos, lifetimes, concurrencia/runtime,
  paquetes, MLIR, criptografía postcuántica ni aplicaciones de referencia
  completas. `gpu(...)`/`rt { }` no se bajan a IR.

## 9. Riesgos detectados

- Los agregados SSA se pasan por valor en LLVM (`insertvalue`/`extractvalue` y
  `phi` de struct/array); con structs/arrays grandes puede aumentar el tamaño
  del código generado. No hay benchmark de agregados que lo mida aún.
- El verificador acepta IR SSA sintética compleja; los 5 negativos nuevos
  cubren las reglas añadidas, pero falta fuzzing específico de SSA.
- Los diagnósticos IR105/IR106/IR107 pueden aparecer junto a IR078 en IR
  inválida con slots; las pruebas aceptan cualquiera de ellos y el orden de
  diagnósticos no es una garantía pública.
- La suite Vulkan depende del foco de ventana y de entrada sintética; puede
  ser intermitente en sesiones no interactivas.
- Las cifras de benchmarks tienen ruido de máquina; no deben usarse para
  afirmar superioridad.

## 10. Siguiente fase recomendada

Continuar **P0** con P0.2/P0.3: fuzzing mutacional y diferencial específico de
la salida SSA, y un primer pase de optimización sobre SSA (eliminación de `phi`
triviales, plegado/DCE con verificación antes y después) midiendo con los
mismos benchmarks. Después abrir **P1** con el diseño mínimo de tareas/hilos y
buffering adaptativo, sin mezclar ambos cambios en el mismo commit.

## Reversión

- Revertir solo esta fase: `git revert <commit-de-esta-fase>` (restaura el
  checkpoint `c0cc04c` sin borrar cambios ajenos del árbol de trabajo).
- Volver a la base sin tocar el checkpoint: `git switch feat/genesis-arquitectura-10`
  (en `6780bac`), preferible con el árbol de trabajo limpio.
- No usar `git reset --hard` si hay trabajo concurrente sin commit en el árbol;
  el checkpoint `c0cc04c` conserva el trabajo previo de AST/fuzz/tipos.
- No se ha hecho push ni se ha tocado `opencode/wip`.
