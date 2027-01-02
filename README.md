# GENESIS

<p align="center">
  <img src="docs/assets/genesis_portada.jpeg" alt="Portada GENESIS" width="100%">
</p>

Lenguaje de programación self-hosting creado por Ramon Manzanera Rodriguez. Su compilador está escrito en GENESIS: Stage2 y Stage3 son idénticos y Python queda fuera del PATH en el bootstrap sellado. Stage0 en Python es solo el arranque histórico.

Estado medido 2027-01-02 (base `fc407ce`): paridad 84/84, rechazos exactos 23/23, biblioteca 1/1 y CI verde Linux/Windows en la base. C de Stage2/Stage3 `sha256=efb22e58e7b41f64a9b1d71ca54246ecfc5224c4a1b97ad685f8c5ecf84a5415` (2.569.781 bytes); ejecutables Stage2/Stage3 `sha256=fe3ce9147120a9dd31a3fc18e4f327e9d4f480fcbf8fd9bdb9156a7dabe681fb` (498.272 bytes). Bootstrap local 2027-01-02: Stage1 -> Stage2 -> Stage3 idéntico, sin Python en PATH y con `cwd_stage1_igual=True` (el compilador nativo emite C desde `stage1/` y desde el directorio padre).

CI de la base `fc407ce`: [run 53193067178](https://github.com/lordkukone/GENESIS/actions/runs/53193067178) verde en `ubuntu-latest` y `windows-latest` (incluye bootstrap Stage1 -> Stage2 -> Stage3 sin Python en PATH).

GENESIS está en desarrollo. Solo se documenta como hecho lo que se ha ejecutado y medido en este estado. La auditoría técnica está en `AUDIT.md`, la arquitectura real en `ARCHITECTURE.md`, el plan priorizado en `ROADMAP.md` y el baseline en `BENCHMARKS_BASELINE.md`.

## Backends y APIs en `.gen` (medido 2027-01-01 en este PC)

Mediciones de esta sesión en Windows con RTX 5070 + RTX 5060 Ti (2 GPUs), ejecutando `python src/tools/gen_cli.py run --via <via> <programa.gen>` salvo donde se indica:

| API / vía | Prueba y resultado medido | Estado |
|---|---|---|
| CUDA tensor (`gpu(tensor)`, `--via cuda` o `--via tensor`) | `gpu_tensor.gen`: wmma Tensor Cores 0.03 ms -> 9328 GFLOPS; clásico 0.20 ms -> 1375 GFLOPS; aceleración 6.8x; RC=0 | verde |
| Tensor Cores / matmul | `tests/correr_matmul.py`: `Matmul GPU: 13 pruebas · 0 fallos`; doblebuffer 4.33 ms -> 31752 GFLOPS (67.7% de cuBLAS), regtile 7.63 ms -> 18021 GFLOPS (38.4%), cuBLAS 2.93 ms -> 46865 GFLOPS | verde |
| OpenCL | `gpu_vec.gen`: `OpenCL mapa add N=16777216: 0.358 ms, 562.4 GB/s, correcto=1`; RC=0 | verde |
| Vulkan compute | `gpu_vec.gen`: `Vulkan compute add N=16777216: 24.705 ms, 8.1 GB/s, correcto=1`; RC=0 | verde |
| Vulkan ventana nativa | `tests/correr_graphics_vulkan.py`: `Vulkan grafico: 25 pruebas · 0 fallos`; RC=0 | verde |
| DirectX 11 | `gpu_vec.gen`: `DirectX11 compute add N=16777216: 2.651 ms, 75.9 GB/s, correcto=1 (feature level 0xb000)`; RC=0 | verde |
| DirectX 12 | `gpu_vec.gen`: `D3D12 compute add N=16777216: 11.512 ms, 17.5 GB/s, correcto=1`; RC=0 | verde |
| WebGL2 | `gpu_vec.gen`: `WEBGL2 transform-feedback add N=16777216: ... correcto=1` en `WebGL 2.0 (OpenGL ES 3.0 Chromium)`; RC=0 | verde |
| WebGL1 | `gpu_vec.gen`: `WEBGL1 render-add N=16777216: correcto=1` en `WebGL 1.0 (OpenGL ES 2.0 Chromium)`; RC=0 | verde |
| multi-GPU | `gpu_vec.gen`: `MULTIGPU add N=16777216 en 2 GPUs: correcto=1` (GPU 0: 205 us ok=1; GPU 1: 306 us ok=1); RC=0 | verde |
| IA y agentes | `tests/correr_ia.py`: `TOTAL=12 OK=12 FALLA=0` (reglas 15 aceptadas/4 rechazadas/12 aplicables, 10 aplicaciones y speedup 18 -> 3 instrucciones con `ret %a`); `tests/correr_agentes.py`: `Agentes e IA verificada: 115 pruebas · 0 fallos`; ambos RC=0 | verde |
| PhysX CPU | `fisica_demo.gen` con `GENESIS_PHYSX_DIR=G:/descargas/PhysX`: `PhysX CPU (20 hilos): y0=10.00 -> y1=5.01 (cae OK)`; RC=0 | verde |
| Ejemplos | `gen_cli.py check examples/*.gen`: 6/6 `OK` (`demo_completa`, `fibonacci`, `reparto`, `sangre_sph`, `tetris`, `zelda`); RC=0 | verde |
| PhysX GPU (CUDA) | `--via physx` con fuente `physx_gpu` y `GENESIS_PHYSX_DIR=G:/descargas/PhysX`: `cudaContextManager=OK valid=1`; `PhysX GPU (CUDA): y0=10.00 -> y1=5.01 (cae OK)`; RC=0 | verde |
| IA completa | bucle IA verificado 12/12 medido; falta prueba de IA completa de extremo a extremo con modelo real | pendiente |
| Metal | no disponible en Windows; sin backend | pendiente (no disponible en este PC) |
| OpenGL | sin backend ni `--via`; `glad`/`glfw` existen solo en el build RT no versionado | pendiente |
| ray tracing real | `rt { }` baja a host / `gpu_map rt`; no hay `--via` RT ni integración OptiX a `.gen`; el binario OptiX local no es fuente versionada | pendiente |
| ROCm/HIP | `hipcc` no instalado; sin backend | pendiente (no disponible en este PC) |
| WebGPU | sin backend ni `--via` en `gen_cli.py`; sonda Chrome headless sin adaptador confirmado | pendiente |

Las APIs no verdes no se presentan como terminadas. Las limitaciones del lenguaje y de la ventana nativa siguen en las secciones de abajo y en `docs/ESTADO_REAL.md`.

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
- referencias `&T`/`&mut T` con reglas mínimas de préstamo, NLL (préstamos no léxicos), retorno de referencias con origen verificado y COPY/MOVE (Copy para valores sin propiedad, Move con `clonar`/`clone` explícito y rechazo de uso tras mover);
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

Medido el 2027-01-01 en Windows (árbol local, RTX 5070) y validado por CI Linux/Windows. Stage1 sellado en local: `paridad_c.py --jobs 8` -> `TOTAL=84 OK=84 FALLOS=0 MARCADOR=84/108`; `paridad_rechazos.py` -> `TOTAL=23 EXACTOS=23 DISTINTOS=0 ACEPTA=0 SIN_SALIDA=0 RECHAZOS=23/23`; `paridad_biblioteca.py` -> `lib.gen` Stage0 check rc=0, Stage1->C 570 bytes, objeto enlazado con consumidor `triple(14)=42`, `MARCADOR_BIBLIOTECA=1/1` (108/108 entradas del corpus cubiertas: 84 válidos + 23 rechazos + 1 biblioteca no ejecutable); `paridad_pipeline.py` -> `TOTAL=21 FALLOS=0 NEGATIVAS=12/12 RC=0`; `paridad_firmas.py` -> `FRS=181 esperadas=182` con `RC=0`; `tests/correr_cli_nativo.py` -> `CLI NATIVO: 0 fallos`; `tests/correr_reservadas_c.py` -> rc=4 OK; `tests/correr_escala.py` -> 1000 líneas 0.172 s / 32.7 MB (límite 6 s / 96 MB), 5000 líneas 1.062 s / 150.8 MB (límite 12 s / 256 MB). Memoria Stage1 antes/después (límite 1800 MB en antes): 100 líneas 12.97 MB/0.084 s -> 5.45 MB/0.025 s; 250 100.35/0.120 -> 11.25/0.036; 500 417.22/0.371 -> 17.72/0.057; 1000 1670.78/1.314 -> 30.41/0.120; 2000 tope 1800 MB/2.656 s -> 57.74/0.288; 5000 tope 1800 MB/12.591 s -> 146.70/1.053 (Stage0 5000: 6.0 s local; auditoría: 16.7 s). Buffers constructores explícitos `String` en `stage1/semantica.gen`, `stage1/gen_ir.gen` y `stage1/gen_c.gen`; palabras reservadas C renombradas al emitir en `stage1/gen_c.gen` y `src/compiler/gen_c.py`; bootstrap `Stage0 -> Stage1 -> C -> ejecutable` verificado con hashes SHA256 en `scripts/bootstrap_stage1.py` (`bucle_for.gen` rc=45 igual a Stage0); bootstrap `Stage1 -> Stage2 -> Stage3` verificado en local Windows: `PYTHONDONTWRITEBYTECODE=1 python -u scripts/bootstrap_stage1.py` -> `BOOT_RC=0` en 5m29.9s; `stage1_self_rc=0`, `stage2_gcc_rc=0`, `stage2_self_rc=0`, `stage3_gcc_rc=0`; C de Stage2 y Stage3 idéntico `sha256=fb713db9318aab1581761754b1c6332737059f31d933b9783473d5c9a81ab18f` (2.562.559 bytes); ejecutables Stage2 y Stage3 idénticos `sha256=4f6d0880f9c3ea1081989683c9f7a961dfe2ebd546b577d1f72eb8000da729de` (497.068 bytes); `stage2_stage3_c_iguales=True` y `stage2_stage3_exe_iguales=True`. Python fuera del PATH comprobado: `sin_python_disponible=False` con PATH saneado (sin entradas de Python/Python312; `shutil.which('python')` y `python3` ausentes) durante `stage1_self`, gcc de Stage2, `stage2_self` y gcc de Stage3; el paso está en `.github/workflows/ci.yml`. Tirada limpia local Windows 2027-01-01: `paridad_c.py --jobs 8` -> `TOTAL=84 OK=84 FALLOS=0 MARCADOR=84/108` (82 s, RC=0); `paridad_rechazos.py` -> `TOTAL=23 EXACTOS=23 DISTINTOS=0 ACEPTA=0 SIN_SALIDA=0 RECHAZOS=23/23` (38 s, RC=0); `paridad_biblioteca.py` -> `TOTAL=1 OK=1 FALLOS=0 MARCADOR_BIBLIOTECA=1/1` (54 s, RC=0); `tests/correr_suites.py` -> `Resumen: 32/32 suites en verde · 0 opcionales omitidas · 0 con fallos` (836 s, RC=0); `tests/correr_cli.py` 8/8, `correr_cli_nativo.py` 0 fallos, `correr_escala.py` 1000/5000 OK y `correr_reservadas_c.py` rc=4 OK (todos RC=0). Los detalles históricos de abajo conservan sus fechas de medición.

**Trazabilidad de cifras y CI (no mezclar commits):** `9b2d947` = 39/108 válidos + 23/23 rechazos; `dce4c4d` = 66/108 + 23/23; `45cc8f1` y `aa5d14c` = 84/108 + 23/23. Estado actual 2027-01-01 en `master`: bootstrap GENESIS se compila a sí mismo con commits `2f957a3` (bootstrap Stage2/Stage3 + foco Vulkan) y `567a602` (shim POSIX sin Python); CI [53180159508](https://github.com/lordkukone/GENESIS/actions/runs/53180159508) verde en Linux (10m53s) y Windows (28m03s), con el paso de bootstrap sin Python en ambos jobs y `tests/correr_suites.py` 32/32. Copyright 2026-2027 Ramon Manzanera Rodriguez; licencia Apache-2.0 (`LICENSE`).

Criterio de conteo: en `tests/` hay 33 scripts `correr_*.py`: el runner `correr_suites.py` y 32 suites. Las 32 suites están en la lista `SUITES`: 28 suites de CPU/CI y 4 independientes:

- `tests/correr_ia.py` — IA verificada (reglas aceptadas/rechazadas/aplicables, aplicador y speedup): 12/12 OK.
- `tests/correr_lifetimes.py` — lifetimes en structs (campos `&T`/`&mut T`): 32/32 OK.
- `tests/correr_mapa_kv.py` — `Mapa<K, V>` con claves y valores `i32`/`str`: 18/18 OK.
- `tests/correr_matmul.py` — kernels matmul frente a cuBLAS en GPU (exige `nvcc` y RTX 5070; 13/13 en la RTX 5070 el 28/12/2026; sin GPU informa SKIP): suite de hardware/GPU opcional, no cuenta como fallo si se omite.

| Área | Resultado |
|---|---|
| Ficheros `.gen` | 111 en `tests/`: 108 en `tests/programas` (85 válidos: 84 con `main` compilados y `lib.gen`, que se salta; + 23 tests de error) + 3 `.gen` de soporte/benchmark (`tests/stdlib_basico.gen`, `tests/benchmark/bench.gen`, `tests/benchmark/bench_fib.gen`) |
| Tests totales en C | 108/108 pruebas · 0 fallos |
| Tests totales en LLVM | 108/108 OK · 0 fallos · 9/9 regresiones LLVM |
| IR SSA + LLVM | 108/108 OK · 39 nodos `phi` · 5/5 regresiones SSA · 22/22 valores SSA |
| Diferencial C vs LLVM vs SSA+LLVM | 108/108 programas · 0 fallos · argv real 1/1 |
| Verificador de IR | 85/85 IR válidas (normal, optimizada y SSA, con y sin efectos) + 45 casos inválidos rechazados + 5 regresiones CFG + 10 regresiones de efectos + 4 regresiones temporales |
| Optimizador (`tests/correr_optimizador.py`) | 76/76 pruebas · división negativa truncada hacia cero, plegado de enteros/bool/flotantes y casts en SSA, propagación de alias y `phi` triviales, DCE a punto fijo con `phi`, inlining encadenado de un bloque (incluidos parámetros llamados `tN`), DCE seguro asistido por efectos (pureza, escrituras, pánico aritmético, índice potencial y `while`) en slots y SSA, verificación de efectos, propagación conservadora y compatibilidad sin efectos |
| Pases SSA (`tests/correr_pases_ssa.py`) | 29/29 pruebas · SCCP con lattice UNDEF/CONST/OVER sobre CFG, propagación por `phi` en aristas ejecutables, plegado de `brfalse` constante, bloques inalcanzables eliminados, entradas `phi` de predecesores muertos limpiadas (también con literales) y `phi` constantes plegados; propagación de alias y `phi` con constantes equivalentes en temporales distintos; CSE/GVN con árbol dominador y expresiones conmutativas; conserva llamadas/efectos de ramas constantes muertas; medición en `BENCHMARKS_BASELINE.md` §8 |
| Constantes y seguridad aritmética (`tests/correr_constantes.py`) | 100/100 pruebas · 0 fallos · constantes globales (`const` escalares, cadenas y arrays fijos, referencias adelantadas, shadowing y rechazo de duplicados, colisiones, tipos no soportados, ciclos, mutación y errores constantes), semántica, IR095/IR101–IR104, casts flotante→i32, desplazamientos sin UB y pánico runtime C/LLVM/SSA en desplazamientos y casts |
| Monomorfización (`tests/correr_genericos.py`) | 119/119 pruebas · funciones y métodos genéricos (impl/traits) especializados por tipos concretos en C/LLVM/SSA; IR sin marcadores `$T`/`T` |
| Tipo array (`tests/correr_arrays.py`) | 24/24 pruebas · `[T; N]` fijo y `[T]` abierto en funciones, métodos, retornos anidados y callbacks; arrays en structs, `Option`/`Result`, enums y referencias; límites en compilación y pánico en ejecución; negativos de tipo, longitud y retorno |
| `Option`/`Result` y `?` (`tests/correr_option_result.py`) | 53/53 pruebas · constructores, `match` exhaustivo con rechazo de ramas tras `_`, propagación temprana, tipos anidados/structs y genéricos en C/LLVM/SSA |
| Enums generales y `match` exhaustivo (`tests/correr_enums.py`) | 147/147 pruebas · variantes unitarias/de tupla/struct, enums genéricos monomorfizados con inferencia desde retorno y métodos en `impl Caja<T>` con rechazo de `impl` sin argumentos o parámetros duplicados, tuplas con acceso `t.0`, destructuring `let (a, b) = t` y parámetros con destructuring `fn f((a, b): (i32, i32))`, patrones exhaustivos anidados de structs, tuplas y variantes (incluidas variantes dentro de variantes, structs, tuplas y Option/Result) con `..`, temporales IR/C/LLVM sin colisión con locales `t1`/`t2`/`t16`/`t17` y `g1`/`fc1`/`__gen_call1`, en C/LLVM/SSA |
| Faltantes y herramientas (`tests/correr_faltantes.py`) | 53/53 pruebas · diagnósticos uniformes con código/mensaje/línea/columna en parser, semántica, verificadores AST/IR y backends C/LLVM/MLIR/CUDA con pruebas negativas, emisor MLIR escalar (17/85 programas válidos; sin `mlir-opt`), pipeline LLVM con optimización textual, optimizador SSA con inlining/e-graph, `std::math`/`std::io`, paquetes locales, CLI con caché y perfilado, formateador, LSP con diagnósticos y bajada de `rt { }` válido |
| Biblioteca estándar mínima (`tests/correr_stdlib.py`) | 52/52 pruebas · `String`/`Buffer` mutables, `Vec<T>` (`i32`/`str`/`f64`) con indexado, mapas `std::map`, ficheros `std::fs`, errores comunes `std::error`, `len(str)` en literales, variables, constantes, campos, funciones, arrays y `String::to_str`, Runtime C/LLVM solo si se usa, diferencial C/LLVM/SSA+LLVM/SSA-opt+LLVM, 23 negativos semánticos y 3 pánicos de runtime |
| Herramientas para agentes e IA verificada (`tests/correr_agentes.py`) | 115/115 pruebas · API de lectura/escritura del AST, reparación y refactorización verificadas, explicaciones de errores generadas y comprobadas, bucle IA verificado integrado en `optimiza_ssa`/CLI, ciclo completo de agente programador (`gen_agente.py`: escribe, compila, ejecuta pruebas, lee errores y se corrige hasta pasar; exige `--prueba` en modo borrador y rechaza soluciones que encogen el programa; CLI `agent` y MCP), LSP completo (definición, referencias, rename, code actions, hover, autocompletado, diagnósticos) y MCP propio por stdio |
| Efectos y paralelismo (`tests/correr_efectos.py`) | 69/69 pruebas · pureza, IO, entorno, pánico, GPU, alias por raíz, seguridad de bucles, pánico aritmético en desplazamientos/casts/asignaciones compuestas y motivos de rechazo conservadores |
| Memoria mutable y ownership mínimo (`tests/correr_memoria.py`) | 86/86 pruebas · 0 fallos · asignación indexada y campos anidados, límites en compilación/ejecución, raíz `mut` explícita y parámetros `mut x: T` por valor, asignaciones compuestas tipadas, préstamos locales (incluidos prestamos `mut` en bloque), sin alias mutables (copia por valor), COPY/MOVE (Copy para escalares, `fn` sin captura y agregados Copy sin `fn`; Move y `clonar`/`clone` explícito para `String`/`Buffer`/`Vec`/closures con captura a través de parámetros, campos de struct y arrays; structs/arrays con `fn` son Move; uso tras mover rechazado) y diferencial C/LLVM/SSA/SSA-opt |
| Referencias inmutables y mutables (`tests/correr_referencias.py`) | 169/169 pruebas · `&T`/`&mut T` en parámetros, anotaciones `let` y argumentos; ABI oculta `__refret_<fn>` con copia de entrada/salida para `&mut`; reglas mínimas de préstamo (exclusividad `&mut`, múltiples `&`, conflictos entre argumentos, préstamos temporales liberados), NLL (préstamos no léxicos) por último uso incluido en bloques y ramas, parámetros `mut x: T`, retorno de referencias con origen verificado (un único parámetro ref o `self`; `&mut` exige origen `&mut`; también en genéricas monomorfizadas), límites de campos/agregados y captura/parámetros ref en closures; positivos y negativos con diferencial C/LLVM/SSA+LLVM/SSA-opt |
| GPU/RT a IR (`tests/correr_gpu_ir.py`) | 37/37 pruebas · `gpu(cuda)` y `gpu(tensor)` bajan a `gpu_map`/`gpu_matmul`; `rt` válido a host y `rt` simbólico a `gpu_map rt`; `gpu_nop`; verificador/efectos/SSA/opt; C/LLVM diferencial; `gen_cuda` desde IR; negativos semánticos e IR |
| Buffering GPU (`tests/correr_gpu_buffering.py`) | 48/48 pruebas · biblioteca CUDA con single/double/triple/adaptive (politicas y reeval) y backend directo |
| Gráficos Vulkan (`tests/correr_graphics_vulkan.py`) | 24/24 pruebas en la corrida del 27/12/2026 · shaders, ventana/swapchain, FIFO, IMMEDIATE, entrada sintética y modo inválido |
| Verificador AST (`tests/correr_verificador_ast.py`) | 17/17 pruebas · nodos, atributos, spans, ciclos y JSON |
| Fuzzing y propiedades (`tests/correr_fuzz.py`) | 29/29 pruebas · 108 programas `.gen` de `tests/programas`, 2×320 entradas de frontend, 500 mutaciones de IR, 13 casos generados, 16 programas para el fuzzer diferencial C/LLVM/SSA/SSA-opt (SSA crudo vs SSA-opt) y 8 negativos con enums/match y no regresión de optimización con efectos en C/SSA |
| Fuzzing del verificador (`tests/correr_fuzz_verificador.py`) | 400 casos OK |
| Tipos comunes (`tests/correr_tipos_comun.py`) | 32/32 pruebas · mapas, helpers i32, payloads `fn` y reexportaciones |
| Tipos IR (`tests/correr_tipos_ir.py`) | 10/10 pruebas · golden IR/C/LLVM 84/84 |
| Span del AST (`tests/correr_span.py`) | OK · 10 nodos revisados, posiciones exactas |
| Carencias (`tests/correr_carencias.py`) | 15/15 OK · 0 pendientes |
| Pases SSA medidos (`benchmarks/bench_optimizador_ssa.py`) | 25/12/2026: 84 programas con `main` · SSA 1387 → 1164 líneas (-16,1%), bloques 168 → 143 (-14,9%), `phi` 39 → 26 (-33,3%), `brfalse` 62 → 41 (-33,9%), llamadas 86 → 63 (-26,7%), LLVM 47.441 → 47.189 líneas (-0,5%), 56/84 programas con menos líneas SSA; SCCP 1387 → 1356 líneas y 62 → 50 `brfalse`, CSE 80 `alias`; `optimiza_ssa` mediana 363,73 ms (4,33 ms/programa), SCCP 28,07 ms, CSE 13,89 ms; detalles en `BENCHMARKS_BASELINE.md` §8 |
| Ejecución `arrays_bucle` (2M iter, -O2, mediana) | C 15,77 ms · LLVM 16,91 ms · SSA+LLVM 14,88 ms; working set pico 3,59 / 3,78 / 3,78 MiB |
| Ejecución `bucle_entero` (2M iter, -O2, mediana) | C 22,58 ms · LLVM 22,12 ms · SSA+LLVM 22,53 ms; working set pico 3,59 / 3,78 / 3,78 MiB |
| Compilación C (85 ficheros válidos, 949 líneas) | mediana 163,9 ms · 519 programas/s · 5.789 líneas/s (3 ejecuciones; rango 159,1–177,6 ms) |
| Compilación LLVM (85 ficheros válidos, 949 líneas) | mediana 145,5 ms · 584 programas/s · 6.523 líneas/s (3 ejecuciones; rango 144,1–154,2 ms) |
| Compilación SSA+LLVM (85 ficheros válidos, 949 líneas) | mediana 179,3 ms · 474 programas/s · 5.292 líneas/s (3 ejecuciones; rango 168,1–181,0 ms) |
| Compilación SSA+LLVM optimizada (85 ficheros válidos, 949 líneas) | mediana 334,2 ms · 254 programas/s · 2.839 líneas/s (3 ejecuciones; rango 324,7–394,8 ms) |

Benchmark de compilación medido el 25/12/2026 en Intel Core i9-10900K (10 núcleos/20 hilos), Windows 11 Pro 10.0.26300, Python 3.12.9, gcc de MSYS2 y clang 23.1.7, con `PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_compilador.py 3` (3 ejecuciones, mediana y rango). Mide pipelines sobre los `.gen` que pasan semántica e IR: C (parser, tipos, IR, optimizador y generación de C), LLVM (parser, tipos, IR y generación de LLVM), SSA+LLVM (parser, tipos, IR, SSA y generación de LLVM) y SSA+LLVM optimizada (añade `optimiza_ssa`); no incluye gcc, clang ni la verificación de IR. Las cifras de ejecución y de pases SSA se midieron el 25/12/2026 con `PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_ejecucion.py --runs 3 --warmup 1` y `PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_optimizador_ssa.py --runs 3`; el detalle histórico está en `BENCHMARKS_BASELINE.md`.

Comandos que producen estos resultados:

```bash
python tests/correr_suites.py       # 28 suites del runner CPU/CI; ver nota de las 4 suites independientes
python tests/correr_suites.py --actualizar-docs  # actualiza conteos medidos en README.md y docs/ESTADO_REAL.md
python tests/correr_tests.py        # C: 108/108 · 0 fallos
python tests/correr_tests_llvm.py   # LLVM: 108 OK · 9/9 regresiones
python tests/correr_tests_ssa.py    # SSA: 108 OK · 5/5 regresiones · 22/22 valores
python tests/correr_verificador.py  # verificador: 85/85 IR válidas + 45 negativos + 5 regresiones CFG + 10 de efectos + 4 temporales
python tests/correr_optimizador.py  # optimizador: 76 pruebas · 0 fallos
python tests/correr_pases_ssa.py   # pases SSA (SCCP/CSE): 29 pruebas · 0 fallos
python tests/correr_constantes.py    # constantes/división: 100 pruebas · 0 fallos
python tests/correr_genericos.py      # monomorfización: 119 pruebas · 0 fallos
python tests/correr_arrays.py         # tipo array: 24 pruebas · 0 fallos
python tests/correr_option_result.py  # Option/Result y ?: 53 pruebas · 0 fallos
python tests/correr_enums.py          # enums y patrones: 147/147 · 0 fallos
python tests/correr_faltantes.py      # faltantes y herramientas: 53 pruebas · 0 fallos
python tests/correr_stdlib.py         # biblioteca estándar mínima: 52 pruebas · 0 fallos
python tests/correr_agentes.py        # agentes e IA verificada: 115 pruebas · 0 fallos
python tests/correr_efectos.py        # efectos: 69 pruebas · 0 fallos
python tests/correr_memoria.py     # memoria y ownership: 86/86 · 0 fallos
python tests/correr_referencias.py # referencias y NLL: 169/169 · 0 fallos
python tests/correr_carencias.py   # carencias: 15/15 OK · 0 pendientes
python tests/correr_gpu_ir.py      # GPU/RT a IR: 37 pruebas · 0 fallos
python tests/correr_gpu_buffering.py  # buffering GPU: 48 pruebas · 0 fallos
python tests/correr_graphics_vulkan.py # Vulkan: 24 pruebas · 0 fallos (corrida 27/12/2026)
python tests/correr_verificador_ast.py # verificador AST: 17 pruebas · 0 fallos
python tests/correr_fuzz.py           # fuzzing: 29 pruebas · 0 fallos
python tests/correr_fuzz_verificador.py # verificador: 400 casos OK
python tests/correr_tipos_comun.py    # tipos comunes: 32 pruebas · 0 fallos
python tests/correr_tipos_ir.py       # golden IR/C/LLVM 84/84
python tests/correr_tipos_ir.py --comparar-golden  # diff detallado del golden sin escribir
python tests/correr_tipos_ir.py --regenerar-golden # escribe tests/golden_tipos_ir.nuevo.json y muestra el diff
python tests/correr_tipos_ir.py --revisar-golden   # revisa el diff del candidato frente al golden
python tests/correr_tipos_ir.py --aplicar-golden   # aplica el candidato solo si coincide con la generación actual
python tests/correr_span.py           # span del AST: OK (10 nodos)
python tests/correr_diferencial.py  # 108/108 · argv 1/1
python benchmarks/bench_compilador.py  # C, LLVM, SSA+LLVM y SSA+LLVM optimizada: mediana y rango
python benchmarks/bench_optimizador_ssa.py  # pases SCCP/CSE: tamaño SSA/LLVM y tiempos (3 ejecuciones)
python benchmarks/bench_ejecucion.py --runs 3 --warmup 1  # ejecución C/LLVM/SSA+LLVM/SSA+LLVM opt: tiempo y memoria (3 ejecuciones)
```

Para cambiar el golden de tipos IR (`tests/golden_tipos_ir.json`) solo con un cambio deliberado:

1. Comparar sin escribir: `PYTHONDONTWRITEBYTECODE=1 python tests/correr_tipos_ir.py --comparar-golden` (muestra los cambios y sale con 1 si hay diferencias).
2. Regenerar sin tocar el golden: `PYTHONDONTWRITEBYTECODE=1 python tests/correr_tipos_ir.py --regenerar-golden` (escribe `tests/golden_tipos_ir.nuevo.json` y muestra el diff unificado).
3. Revisar el diff: la salida impresa, `PYTHONDONTWRITEBYTECODE=1 python tests/correr_tipos_ir.py --revisar-golden` o `git diff --no-index -- tests/golden_tipos_ir.json tests/golden_tipos_ir.nuevo.json`.
4. Aplicar lo revisado: `PYTHONDONTWRITEBYTECODE=1 python tests/correr_tipos_ir.py --aplicar-golden` (rechaza el candidato si no coincide con la generación actual; reemplaza el golden y borra el candidato).
5. Confirmar: `PYTHONDONTWRITEBYTECODE=1 python tests/correr_tipos_ir.py` (sin fallos y golden actualizado).

Las cifras de rendimiento de GPU, Tensor Cores, RT, multi-GPU y tamaño de binario no se han re-medido en este estado y no se presentan como medidas.

## Préstamos en retorno, COPY/MOVE y golden de tipos IR: estado y limitaciones

- **Préstamos en retorno**: una función o método puede devolver `&T` o `&mut T` con origen verificado. En funciones libres el origen es el único parámetro ref; en métodos es `self` (`&self` o `&mut self`). Se admiten retorno del parámetro, campos del parámetro o de `self` (`&p.x`, `&self.x`), anotaciones `let r: &T` y métodos con `&mut self`; devolver una referencia local o de otro origen se rechaza, `&mut` exige origen `&mut`, y en el llamador el préstamo devuelto sigue activo (no se puede leer ni mutar la variable prestada mientras la referencia se use).
  - Límites: sin lifetimes nominales ni sintaxis de parámetros de lifetime; en funciones libres no se puede elegir origen entre varios parámetros ref (se rechaza como lifetime no verificable); no se devuelven structs con referencias, referencias en campos/agregados/arrays/`fn` ni capturadas en closures; no hay borrow checker completo tipo Rust. Los préstamos locales `let` pueden apuntar a una variable local o a campos/índices suyos (no a temporales ni a otras referencias). La IR usa `ref__T` (C `T*`, LLVM `ptr`) en funciones que devuelven referencia; las funciones con `&mut` y retorno normal mantienen la ABI oculta `__refret_<fn>` con copia de entrada/salida.
- **COPY/MOVE**: son Copy los escalares (`i32`, `f32`, `f64`, `bool`, `str`, `void`), las referencias, `fn` sin captura (fuera de parámetros) y los structs/arrays/`Option`/`Result`/tuplas compuestos solo de Copy sin `fn`; se copian por valor. Son Move `String`, `Buffer`, `Vec<T>`, closures con captura, structs con referencias, agregados que contienen un tipo Move o referencias y agregados que contienen `fn` (pueden guardar closures). Mover (`let b = a`, argumento, retorno o asignación) invalida el origen (`uso despues de mover`); también invalidan la variable raíz mover un campo o elemento `fn` y pasar un struct/array con `fn`. En el cuerpo de una función, un parámetro `fn` se trata conservadoramente como Move; en el llamador, un `fn` sin captura sigue siendo Copy. `liberar`/`libre`/`free` consume el valor y rechaza uso posterior o doble liberación; no se puede mover una variable con préstamo activo; `clonar`/`clone` es la copia explícita de `String`/`Buffer`/`Vec`; mover un struct con referencias transfiere sus préstamos al nuevo dueño.
  - Límites: el movimiento se registra por variable raíz (mover un campo o elemento afecta a toda la variable); el análisis de ramas y bucles es conservador (si una rama mueve, la variable queda movida tras el `if`/`match`; mover dentro de un bucle sin reinicializar antes de cada uso se rechaza); no hay RAII/destructores generales ni GC.
- **Golden de tipos IR**: `tests/correr_tipos_ir.py` compara SHA-256 y longitud de IR, C y LLVM de los 84 programas válidos con `main` (excluye `lib.gen` y los 23 programas de error) contra `tests/golden_tipos_ir.json`; el golden está actualizado y la comparación queda 84/84. El procedimiento `--comparar-golden`, `--regenerar-golden`, `--revisar-golden` y `--aplicar-golden` está arriba.
  - Límites: el golden cubre solo la salida base IR/C/LLVM de programas válidos con `main`; no cubre SSA/SSA-opt, diagnósticos de error ni ejecución (los cubren otras suites), y guarda huellas y longitudes, no el texto completo.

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

Implementada en `std/` y probada en `tests/correr_stdlib.py` (52/52):

- **Cadenas y buffers mutables** (`std::string`, `std::buffer`): tipos integrados `String` y `Buffer` con `String::nuevo()`, `String::desde(s)`, `Buffer::nuevo()`/`Buffer::desde(s)` y métodos `push_str`, `push`, `len`, `is_empty`, `clear`, `set_str`, `to_str`, `contains`, `equals`, `char_at`, `substr`, `trim` (y alias en español). `str == str` compara contenido (`streq` en IR), `str + str` concatena y `to_str(i32)` convierte un entero a `str`.
- **Arrays dinámicos** (`std::vec`): `Vec<T>::nuevo()` para `i32`, `str` y `f64`; métodos `push`, `pop`, `get`, `set`, `len`, `is_empty`, `clear` y acceso/escritura `v[i]` (con `mut`).
- **Mapas** (`std::map`): `Mapa<K, V>` sobre `Vec<T>` con búsqueda lineal y constructores `mapa_{i32,str}_{i32,str,f64}_nuevo`; `insertar`, `obtener`, `obtener_o`, `get_or`, `tiene`/`contiene`, `quitar`, `len`, `limpiar`.
- **Ficheros y errores** (`std::fs`, `std::error`): `leer`, `leer_texto`, `escribir`, `anexar`, `existe` y `borrar` devuelven `Result<T, Error>` con códigos comunes (0 ok, 1 no encontrado, 2 permiso, 3 existe, 4 E/S, 5 inválido, 6 memoria).
- El runtime `__rt_*` se genera en C y LLVM solo si la IR lo usa; los tipos integrados se pueden sombrear con declaraciones del usuario. Los entornos y celdas no escapados se liberan de forma determinista al salir del ámbito (incluidos `return`/`break`/`continue`) y el resto al volver de `main` o con `atexit`; no hay GC. `String`/`Buffer`/`Vec` usan `liberar`/`clonar` explícitos en vez de liberación automática del runtime.

## Lo que realmente falta (no implementado)

Implementado en el ciclo anterior (53/53 en `tests/correr_faltantes.py`): diagnósticos unificados con código, mensaje y línea/columna en parser (`SYN`/`ErrorSintaxis`), semántica (`SEM001`–`SEM007`), verificadores AST (`AST001`–`AST006`) e IR (`IR001+`), y backends C (`C001`), LLVM (`LLVM001`–`LLVM003`), MLIR (`MLIR001`) y CUDA (`CUDA001`), con salida JSON y pruebas negativas por fase; emisor MLIR escalar (`func`/`arith`/`cf`); pipeline LLVM textual con plegado/DCE, `-O0..-O3` y `-g` con clang, `opt`/`llc` opcionales (ausentes en este entorno) y flags LTO/PGO con límites medidos (LTO usa `-flto -fuse-ld=lld` con el `lld` de LLVM y PGO `use` falla sin perfil); optimizador SSA con plegado, inlining y mini e-graph integrado; resolución `std::math`/`std::io` y paquetes locales con `genesis.json`; CLI `build/run/check/emit/profile/fmt/lsp/pkg/cache/debug` con caché incremental; formateador consciente de cadenas/comentarios; LSP con diagnósticos; y bajada de `rt { }` válido al bloque host.

Implementado en el último ciclo (115/115 en `tests/correr_agentes.py`): **ciclo completo del agente programador** (`src/tools/gen_agente.py`) que escribe o parte de un borrador GENESIS, lo compila con el pipeline real (C/LLVM/SSA), ejecuta pruebas contra el ejecutable generado, lee diagnósticos y fallos de prueba y se corrige con un modelo OpenAI-compatible o con reparación local verificada hasta que todas pasen; exige una prueba explícita en modo borrador y rechaza soluciones que encogen el programa; se integra en el CLI (`agent`) y en el MCP (`genesis_agent`), con límite de intentos y sin declarar éxito si no pasan las pruebas. También: API de lectura, escritura y edición del AST (`src/ast_api.py`); reparación automática verificada (variable no declarada, retorno faltante, `match` no exhaustivo, punto y coma, `mut`) y refactorización verificada (rename y anotación de tipos) en `src/tools/gen_repair.py`; explicaciones de errores generadas y comprobadas en `src/tools/gen_explica.py`; bucle IA verificado (`src/ir/gen_ia_loop.py`) que valida equivalencia y compilador y se aplica por defecto dentro de `optimiza_ssa`; LSP completo con definición, referencias, rename, code actions, hover contextual, autocompletado y diagnósticos; MCP propio por stdio con diez herramientas para agentes; y comandos CLI `explain`, `repair`, `refactor`, `ast`, `agent`, `mcp` y `emit ssa-opt`.

Implementado en este ciclo (29/29 en `tests/correr_pases_ssa.py`): pases reales sobre SSA en `src/ir/gen_pases_ssa.py` integrados en `optimiza_ssa`: SCCP con lattice UNDEF/CONST/OVER sobre CFG, propagación por `phi` solo en aristas ejecutables, plegado de `brfalse` constante a `jump`, eliminación de bloques inalcanzables, limpieza de entradas `phi` de predecesores muertos y plegado de `phi` constantes; CSE/GVN con árbol dominador y expresiones conmutativas normalizadas; conserva llamadas y efectos (pánico/IO/GPU) de ramas constantes muertas para no divergir del análisis de efectos. Medición en `BENCHMARKS_BASELINE.md` §8.

Implementado en el ciclo anterior (69/69 efectos, 76/76 optimizador, verificador 85/85 + 45 negativos + 5 regresiones CFG + 10 de efectos + 4 temporales, memoria 86/86): integración de `gen_efectos` en el verificador y en los pases SSA, y optimizaciones SSA medidas (plegado entero/bool/flotante/casts, alias y `phi` triviales, DCE a punto fijo con `phi`, inlining encadenado de un bloque; ver `BENCHMARKS_BASELINE.md` §7). El verificador acepta `efectos` en `verificar_ir`/`exige_ir_valida` y contrasta el cierre transitivo de IO, entorno, pánico, llamada indirecta, pánico aritmético y pureza (IR108/IR109); el pipeline lo pasa en `gen_c`, `genesis_build`, `gen_llvm_pipeline`, `gen_cli`, `diagnostico` y el agente. La DCE SSA y la DCE de slots conservan las operaciones aritméticas con pánico potencial cuando el análisis lo indica, retiran solo llamadas directas descartables y `optimiza_ssa` verifica la SSA resultante con efectos; `gen_efectos` también marca `>>`/`<<`, casts y asignaciones compuestas como pánico aritmético.

La revisión posterior de la Etapa 2 corrigió el análisis de efectos de bloques `rt` válidos, la dominancia del índice dinámico de `setindex`, el rechazo de asignaciones compuestas con tipos no numéricos o `%=` sobre flotantes, la propagación de alias/inlining sin tocar cadenas y la DCE SSA separada por función; además simplificó el cálculo de pureza y unificó helpers/constantes del optimizador. La revisión de la integración en optimizador y pipeline añadió `panico_indice` y `bucle_while` para conservar llamadas con índice potencial o `while`, conservó la negación entera con pánico y las escrituras funcionales `setfield`/`setindex`, validó efectos en `gen_llvm_pipeline` (también sin SSA), `gen_cli` profile, `gen_mcp` y `gen_runtime`, y simplificó `_prepara`, la optimización MCP y las importaciones de `gen_opt_ssa`.

Sigue pendiente:

- **MLIR completo**: el emisor cubre un subconjunto escalar (medido: 17/85 programas válidos emiten MLIR; fallan `phi`, `argv`, `assert`, arrays, strings y agregados) y no hay `mlir-opt` ni `mlir-translate` en `PATH` ni en el directorio de LLVM del entorno; no hay dialectos propios ni verificación con herramientas MLIR reales. Tampoco hay `opt`, `llc`, `llvm-as`, `llvm-dis` ni `llvm-config`; el pipeline LLVM usa clang y su optimizador textual propio. LTO funciona con clang mediante `-flto -fuse-ld=lld` y el `lld` de LLVM añadido al `PATH` de compilación; PGO no es de extremo a extremo (falta perfil/`llvm-profdata`) y faltan vectorización, IPO, pases LLVM (`opt`) y caché para C.
- **Préstamos, ownership y lifetimes completos**: hay referencias `&T`/`&mut T` con reglas mínimas de préstamo, NLL (préstamos no léxicos) por último uso incluido en bloques y ramas, parámetros `mut x: T`, retorno de referencias con origen verificado (un único parámetro ref o `self`; ABI `__refret_<fn>` para `&mut` sin retorno ref y `ref__T` para retorno ref), COPY/MOVE y ownership con raíz `mut` y copia por valor sin alias mutables. Faltan lifetimes nominales y sintaxis de lifetimes para elegir origen entre varios parámetros ref, RAII/destructores generales y verificación de memoria completa tipo Rust; ver la sección anterior y `docs/ESTADO_REAL.md`.
- **`async` / `await`, hilos, tareas y canales**: no implementado.
- **Paquetes, biblioteca estándar y enlazado general**: hay `std::math`, `std::io`, `std::string`, `std::buffer`, `std::vec`, `std::map`, `std::fs` y `std::error`, además de paquetes locales por ruta con `genesis.json`; faltan descarga/resolución de versiones, enlazado general y una biblioteca estándar amplia (mapas hash, ordenación, red, fechas, etc.).
- **Tipos y características avanzadas**: hay enums generales (incluidos genéricos y sus métodos monomorfizados), tuplas (acceso `t.0`, destructuring `let (a, b) = t` y destructuring de tuplas en parámetros `fn f((a, b): (i32, i32))`), patrones anidados, traits estáticos y genéricos monomorfizados, closures con captura por valor, captura mutable por referencia compartida y valores `fn` completos; los entornos y celdas no escapados se liberan de forma determinista al salir del ámbito (incluidos `return`/`break`/`continue`) y el resto al terminar `main` o con `atexit`; falta GC, traits con despacho dinámico, funciones/métodos genéricos como valor, traits genéricos de tipo, associated types, const generics, SIMD/intrinsics y depuración con información de líneas.
- **Diagnósticos**: `analiza_fuente`, `analiza_backend`, el CLI y el LSP unifican sintaxis, AST, semántica, IR, verificador y backends C/LLVM/MLIR/CUDA con código, mensaje y línea/columna; las pruebas negativas cubren cada fase.
- **Verificador**: comprueba duplicados, tipos, `firma_fn` con `global`/`store`/`phi`, SSA estricta, CFG y, opcionalmente, efectos con `gen_efectos` (IR108/IR109); los diagnósticos de IR llevan línea.
- **Optimizador**: hay pases sobre slots y sobre SSA (SCCP con plegado de ramas y bloques muertos, CSE/GVN dominador, plegado de enteros/bool/flotantes/casts, propagación de alias y `phi` triviales, DCE a punto fijo con `phi` y asistido por efectos, inlining encadenado de un bloque, mini e-graph y bucle IA verificado integrado para reglas simples); faltan desenrollado, vectorización, IPO, Memory SSA, optimización de `phi` con valores múltiples y pases sobre agregados complejos.
- **GPU, Tensor Cores y RT**: `gpu(cuda)` y `gpu(tensor)` se validan y bajan a IR (`gpu_map`/`gpu_matmul`/`gpu_nop`), con verificador, efectos, SSA, optimizador y diferencial C/LLVM/SSA+LLVM; `rt { }` válido se baja a host y el `rt` simbólico a `gpu_map rt`. `genesis_build.py` detecta el kernel en IR y genera el `.cu` desde IR (plantilla con buffering para `cuda`/`rt` y `wmma` para Tensor Cores). Los backends de host tratan las ops GPU como comentario/no-op; faltan ejecución GPU real en las suites de CPU, múltiples kernels en un mismo `.cu`, streams/eventos/memoria GPU en el lenguaje y multi-GPU.
- **Herramientas**: el LSP está completo (diagnósticos, hover, autocompletado, definición, referencias, rename y code actions) y el MCP propio expone check, AST, formato, reparación, refactor, explicaciones, optimización, bucle IA y el agente (`genesis_agent`); el CLI añade `explain`, `repair`, `refactor`, `ast`, `agent`, `mcp` y `emit ssa-opt`. El comando `debug` lanza `gdb`/`lldb` si están en `PATH` (en este entorno no están en `PATH`; `lldb.exe` existe en LLVM sin usarse). No hay debugger/profiler/GDB integrados, documentación automática ni autopilot completo: el ciclo del agente programador (escribir, compilar, probar, corregir) está integrado; faltan planificación de proyectos multiarchivo, empaquetado y autooptimización.
- **Superoptimizador, STOKE e IA verificada**: el bucle IA verificado está integrado en `optimiza_ssa` y en el CLI; el mini e-graph sigue integrado. Los prototipos `mini_superoptimizador.py` y `stoke_mini.py` siguen aislados.

## Dónde pierde GENESIS (sin adornos)

GENESIS no sustituye hoy a Rust ni a C, y hay que decirlo claro:

- El borrow checker aún no es completo.
- El compilador self-hosting existe (Stage2/Stage3 idénticos), pero el arranque histórico y las herramientas de desarrollo siguen en Python; el ecosistema y la biblioteca estándar amplia siguen pendientes.
- 108 programas de prueba no son los millones de líneas que un lenguaje real aguanta.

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

- Stage1+ no necesita Python; para el bootstrap histórico Stage0 y las herramientas de desarrollo se usa Python 3.10+ sin dependencias externas.
- GCC o Clang para el código nativo.
- NVIDIA CUDA Toolkit, Vulkan SDK, DirectX/Visual Studio en Windows y Chrome headless para los backends GPU/WebGL ya medidos (opcionales según la vía).
- PhysX SDK y MSVC para `--via physx` (opcional; `GENESIS_PHYSX_DIR` y `GENESIS_VCVARS`).
- OptiX SDK para el prototipo RT (opcional; todavía no está enlazado a `.gen`).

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
- La seguridad de memoria completa tipo Rust sigue pendiente: hay referencias `&T`/`&mut T` con reglas mínimas de préstamo, NLL (préstamos no léxicos) por último uso, retorno de referencias con origen verificado y COPY/MOVE, pero no lifetimes nominales ni cobertura de todos los casos; ver las limitaciones de la sección anterior y `docs/ESTADO_REAL.md`. `Option`/`Result` y `?` ya existen con las limitaciones indicadas en `docs/ESTADO_REAL.md`.

## Licencia

Copyright 2026-2027 Ramon Manzanera Rodriguez

Licencia: Apache-2.0. Ver LICENSE.
