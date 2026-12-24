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
- módulos locales (`use`), lambdas sin captura y `argv(i)`;
- funciones como valor en parámetros y variables locales `fn` (firma explícita o inferida);
- `Option<T>` y `Result<T, E>` con `Some`/`None`/`Ok`/`Err`, `match` exhaustivo sobre variantes y propagación temprana con `?`;
- monomorfización real de funciones genéricas: cada llamada concreta genera una función especializada y la IR y los backends solo reciben tipos concretos (sin `$T`/`T`);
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
| Ficheros `.gen` | 83 en total: 61 válidos (60 con `main` compilados y `lib.gen`, que se salta) + 22 tests de error |
| Tests totales en C | 83/83 (0 fallos) |
| Tests totales en LLVM | 83 OK · 0 FALLO · 0 no soportados · 7/7 regresiones LLVM |
| IR SSA + LLVM | 83/83 tests · 30 nodos `phi` · 4/4 regresiones SSA · 11/11 regresiones SSA de valores (structs, arrays y fn; sin `slot`/`load`/`store`) |
| Diferencial C vs LLVM vs SSA+LLVM | 83/83 programas con el mismo código de salida y la misma salida impresa; argv real 1/1 |
| Verificador de IR | 61/61 IR válidas (normal y optimizada) + 38 casos inválidos rechazados + 4 regresiones CFG (IR094/IR095, IR101–IR107) |
| Optimizador (`tests/correr_optimizador.py`) | 39/39 pruebas · división negativa truncada hacia cero, DCE seguro asistido por efectos (pureza y escrituras), propagación conservadora y compatibilidad sin efectos |
| Constantes y seguridad aritmética (`tests/correr_constantes.py`) | 85/85 pruebas · 0 fallos · semántica, IR095/IR101–IR104, casts flotante→i32, desplazamientos sin UB y pánico runtime C/LLVM/SSA en desplazamientos y casts |
| Monomorfización (`tests/correr_genericos.py`) | 111/111 pruebas · funciones y métodos genéricos (impl/traits) especializados por tipos concretos en C/LLVM/SSA; IR sin marcadores `$T`/`T` |
| `Option`/`Result` y `?` (`tests/correr_option_result.py`) | 53/53 pruebas · constructores, `match` exhaustivo con rechazo de ramas tras `_`, propagación temprana, tipos anidados/structs y genéricos en C/LLVM/SSA |
| Enums generales y `match` exhaustivo (`tests/correr_enums.py`) | 65/65 pruebas · variantes unitarias/de tupla/struct, enums genéricos monomorfizados, patrones de structs y variantes con `..` en C/LLVM/SSA |
| Efectos y paralelismo (`tests/correr_efectos.py`) | 56/56 pruebas · pureza, IO, entorno, pánico, GPU, alias por raíz, seguridad de bucles y motivos de rechazo conservadores |
| Memoria mutable y ownership mínimo (`tests/correr_memoria.py`) | 22/22 pruebas · asignación indexada y campos anidados, límites en compilación/ejecución, raíz `mut` explícita, sin alias mutables (copia por valor) y diferencial C/LLVM/SSA |
| Buffering GPU (`tests/correr_gpu_buffering.py`) | 47/47 pruebas · biblioteca CUDA con single/double/triple/adaptive (politicas y reeval) y backend directo |
| Gráficos Vulkan (`tests/correr_graphics_vulkan.py`) | 20/20 pruebas en la corrida del 23/12/2026 · shaders, ventana/swapchain, FIFO, IMMEDIATE, entrada sintética y modo inválido |
| Verificador AST (`tests/correr_verificador_ast.py`) | 17/17 pruebas · nodos, atributos, spans, ciclos y JSON |
| Fuzzing y propiedades (`tests/correr_fuzz.py`) | 10/10 pruebas · 83 programas `.gen`, 2×320 entradas de frontend y 500 mutaciones de IR |
| Tipos comunes (`tests/correr_tipos_comun.py`) | 31/31 pruebas · mapas, helpers i32 y reexportaciones |
| Tipos IR (`tests/correr_tipos_ir.py`) | 9/9 pruebas · golden de IR/C/LLVM idéntico en 60/60 programas |
| Span del AST (`tests/correr_span.py`) | OK · posiciones exactas |
| Ejecución `arrays_bucle` (2M iter, -O2, mediana) | C 15,89 ms · LLVM 16,91 ms · SSA+LLVM 17,03 ms; working set pico 3,67 / 3,85 / 3,85 MiB |
| Ejecución `bucle_entero` (2M iter, -O2, mediana) | C 21,55 ms · LLVM 21,41 ms · SSA+LLVM 21,85 ms; working set pico 3,67 / 3,85 / 3,85 MiB |
| Compilación C (56 ficheros válidos, 549 líneas) | mediana 42,1 ms · 1.332 programas/s · 13.054 líneas/s (5 ejecuciones; rango 41,6–47,2 ms) |
| Compilación LLVM (56 ficheros válidos, 549 líneas) | mediana 37,5 ms · 1.494 programas/s · 14.642 líneas/s (5 ejecuciones; rango 36,4–37,9 ms) |
| Compilación SSA+LLVM (56 ficheros válidos, 549 líneas) | mediana 47,8 ms · 1.172 programas/s · 11.489 líneas/s (5 ejecuciones; rango 46,8–48,7 ms) |

Benchmark de compilación medido en Intel Core i9-10900K (10 núcleos/20 hilos), Windows 11 Pro 10.0.26300, Python 3.12.9, gcc de MSYS2 y clang 23.1.7, con `PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_compilador.py` (5 ejecuciones, mediana y rango). Mide tres pipelines sobre los `.gen` que pasan semántica e IR: C (parser, tipos, IR, optimizador y generación de C), LLVM (parser, tipos, IR y generación de LLVM) y SSA+LLVM (parser, tipos, IR, SSA y generación de LLVM); no incluye gcc, clang ni la verificación de IR. El baseline anterior (54 válidos, 535 líneas) y la advertencia de comparación están en `BENCHMARKS_BASELINE.md`.

Benchmark de ejecución medido con `PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_ejecucion.py` (2 workloads, 2.000.000 iteraciones, `-O2`, validación de salida, 2 calentamientos y 5 ejecuciones cronometradas). Mide tiempo de pared y memoria pico del proceso completo; C usa gcc y LLVM/SSA+LLVM usan clang, así que las cifras incluyen arranque, runtime y diferencias de compilador. No se concluye mejora ni regresión: el detalle, los rangos y las advertencias están en `BENCHMARKS_BASELINE.md`. Las cifras de compilación y ejecución de las tablas se midieron el 22/12/2026 tras los cambios de constantes, división y overflow aritmético en ejecución; el conjunto de 56 ficheros válidos no cambió. La fase P0 SSA (23/12/2026) tiene mediciones propias antes/después en `docs/INFORME_P0_SSA_COMPLETA.md` (61 ficheros válidos, 667 líneas).

Comandos que producen estos resultados:

```bash
python tests/correr_tests.py        # C: 83 tests · 0 fallos
python tests/correr_tests_llvm.py   # LLVM: 83 OK · 0 FALLO · 7/7 regresiones
python tests/correr_tests_ssa.py    # SSA+LLVM: 83 OK · 30 phis · 4/4 regresiones · 11/11 valores
python tests/correr_verificador.py  # verificador: 61/61 IR válidas + 38 negativos + 4 regresiones CFG
python tests/correr_optimizador.py  # optimizador: 39 pruebas · 0 fallos
python tests/correr_constantes.py    # constantes/división: 85 pruebas · 0 fallos
python tests/correr_genericos.py      # monomorfización: 111 pruebas · 0 fallos
python tests/correr_option_result.py  # Option/Result y ?: 53 pruebas · 0 fallos
python tests/correr_enums.py          # enums: 65 pruebas · 0 fallos
python tests/correr_efectos.py        # efectos: 56 pruebas · 0 fallos
python tests/correr_memoria.py        # memoria y ownership: 22 pruebas · 0 fallos
python tests/correr_gpu_buffering.py  # buffering GPU: 47 pruebas · 0 fallos
python tests/correr_graphics_vulkan.py # Vulkan: 20 pruebas · 0 fallos (corrida 23/12/2026)
python tests/correr_verificador_ast.py # verificador AST: 17 pruebas · 0 fallos
python tests/correr_fuzz.py           # fuzzing: 10 pruebas · 0 fallos
python tests/correr_tipos_comun.py    # tipos comunes: 31 pruebas · 0 fallos
python tests/correr_tipos_ir.py       # tipos IR: 9 pruebas · golden 60/60
python tests/correr_span.py           # span del AST: OK
python tests/correr_diferencial.py  # 83/83 C == LLVM == SSA+LLVM
python benchmarks/bench_compilador.py  # C, LLVM y SSA+LLVM: 5 ejecuciones, mediana y rango
python benchmarks/bench_ejecucion.py  # ejecución C/LLVM/SSA+LLVM: tiempo y memoria (5 ejecuciones)
```

Las cifras de rendimiento de bucles, GPU, Tensor Cores, RT, multi-GPU y tamaño de binario no se han re-medido en este estado y no se presentan como medidas.

## Funciones como valor: soporte y limitaciones

Las funciones con nombre se pueden pasar como argumento y guardar en variables locales (`let`/`mut`); se llaman a través de la variable. El parámetro puede declararse con firma explícita `f: fn(i32) -> i32` o con `fn` a secas; en este último caso la firma se infiere de llamadas directas con un identificador como argumento.

Limitaciones actuales:

- No hay closures ni captura de variables. Las lambdas sin captura (`|x: i32| ...`) solo se admiten en `let nombre = |...| ...;` y se convierten en funciones con nombre; no se pueden pasar directamente como argumento.
- Una variable `fn` solo puede contener una función con la misma firma; `mut` permite reasignarla a otra función de la misma firma, pero no cambiar de firma.
- No se puede devolver una función: el retorno de tipo `fn` se rechaza en semántica.
- No hay tipos `fn` anidados ni valores `fn` en campos de struct o arrays.
- En SSA todos los slots se promueven a valores: structs, arrays y `fn` usan `zero`, `setfield`/`setindex` funcionales, `phi P`, `phi array__...`, `phi fn` y llamadas indirectas `call %valor(...)`; no quedan `slot`/`load`/`store` en la IR SSA.
- El verificador exige `firma_fn` en llamadas indirectas, comprueba aridad y tipos, valida duplicados, tipos y consistencia de firma con `store`, `global` y `phi` (IR096–IR100), y aplica las reglas SSA estrictas IR105–IR107 y IR078.
- Las funciones genéricas y los métodos genéricos en `impl`/`trait` se monomorfizan por los tipos concretos de sus argumentos; usar una función o método genérico como valor no está soportado todavía.

## Lo que realmente falta (no implementado)

- **MLIR y pipeline LLVM avanzado**: no se usa MLIR; la IR es propia y textual. En este entorno faltan `opt`, `llc`, `llvm-as`, `llvm-config` y MLIR, por lo que no hay optimización textual LLVM ni MLIR verificable.
- **Préstamos, ownership y lifetimes completos**: no existen referencias, préstamos ni análisis de lifetimes. Sí hay reglas mínimas de ownership: la asignación indexada y de campos exige una raíz `mut`, rechaza temporales, comprueba límites en compilación y ejecución y usa copia por valor, por lo que no hay alias mutables; faltan referencias, préstamos y verificación de memoria completa.
- **`async` / `await`, hilos, tareas y canales**: no implementado.
- **Módulos y paquetes**: `use` carga `modulo.gen` del mismo directorio con detección de ciclos; faltan paquetes, biblioteca estándar y enlazado general.
- **Tipos y características avanzadas**: std solo tiene `println`/`lee`/`argv`; hay enums generales (incluidos genéricos) con `match` exhaustivo de variantes y patrones de structs y variantes con `..`, pero faltan tuplas como tipo del lenguaje, closures con captura, traits con despacho dinámico, genéricos avanzados (funciones y métodos genéricos como valor, traits genéricos de tipo, associated types y const generics), SIMD/intrinsics y depuración.
- **AST y diagnósticos**: cada nodo del AST tiene `span` (línea/columna de inicio y fin) y los errores semánticos incluyen línea y columna; faltan diagnósticos uniformes en todas las fases del compilador.
- **Verificador**: comprueba duplicados, tipos y consistencia de `firma_fn` con `global`/`store`/`phi`; los diagnósticos de IR llevan línea.
- **Optimizador**: limitado a pases sobre slots (promoción conservadora de parámetros, plegado i32 con división/resto truncados hacia cero y sin plegar división por cero/`INT_MIN/-1`/overflow, copias conservadoras y DCE que conserva `lee`/`getindex`; con efectos retira llamadas directas no usadas a funciones puras sin escrituras ni pánico aritmético potencial, y sin efectos mantiene el comportamiento histórico); sin optimización SSA, inlining, desenrollado, vectorización, IPO, LTO, PGO ni caché incremental.
- **GPU, Tensor Cores y RT dentro del compilador**: los bloques `gpu(...)` y `rt { }` se reconocen, pero no se bajan a IR ni se ejecutan desde el pipeline principal. Hay prototipos separados en `src/backends/` que no se verifican en este estado.
- **Herramientas**: hay prototipos mínimos de formateador y LSP en `src/tools/`; faltan LSP y formateador completos, debugger, profiler, PGO, autopilot real y gestor de paquetes.
- **e-graphs, superoptimizador, STOKE e IA verificada**: son prototipos experimentales aislados; no están integrados en el compilador ni medidos.

## Componentes reales

```text
src/parser        lexer, parser y AST canonico (JSON)
src/semantica     tipos, structs, arrays, mutabilidad, fn como valor, errores
src/ir            gen_ir.py (IR tipada) · gen_verificador.py (invariantes)
                  gen_cfg.py (CFG y dominancia) · gen_ssa.py (SSA completa con phi)
                  gen_opt.py (plegado, copias, DCE) + prototipos aislados
src/compiler      gen_c.py (backend C) · gen_llvm.py (backend LLVM)
                  genesis_build.py (build basico)
src/tools         gen_format.py y gen_lsp.py: prototipos minimos de formateador y LSP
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
- La seguridad de memoria completa (referencias, préstamos y lifetimes) sigue pendiente; las reglas mínimas de ownership actuales se limitan a mutabilidad explícita, límites y copia por valor. `Option`/`Result` y `?` ya existen con las limitaciones indicadas en `docs/ESTADO_REAL.md`.

## Licencia

Por decidir (documento de licencias en `docs/GENESIS_DEPENDENCIES_AND_LICENSES.md`).
