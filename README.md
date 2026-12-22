# GENESIS

Prototipo de lenguaje de programación de KUKIA. Tiene doble interfaz (texto + AST JSON) y un compilador escrito en Python, sin dependencias externas, con backends para C y LLVM IR.

GENESIS está en desarrollo. Solo se documenta como hecho lo que se ha ejecutado y medido en este estado. El detalle está en `docs/ESTADO_REAL.md`.

## Qué es hoy

Un subconjunto pequeño de lenguaje con:

- lexer, parser y AST canónico en JSON;
- comprobación estricta de tipos;
- IR propia tipada de tres direcciones;
- optimizaciones básicas y verificación de invariantes;
- backend C (gcc) y backend LLVM (clang);
- módulos locales (`use`), lambdas sin captura y `argv(i)`;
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

Medido el 22/12/2026 en la rama `buffy/p1-supreme` (base `7c06e7c`, integrada con `feat/p0-p1-genesis` `63dbc55`):

| Área | Resultado |
|---|---|
| Programas de prueba | 46 ejecutables + 1 biblioteca (`lib.gen`, se salta) + 5 tests de error = 52 ficheros |
| Tests totales en C | 52/52 (0 fallos) |
| Tests totales en LLVM | 52 OK · 0 FALLO · 0 no soportados · 7/7 regresiones LLVM |
| IR SSA + LLVM | 52/52 tests · 28 nodos `phi` · 4/4 regresiones SSA |
| Diferencial C vs LLVM vs SSA+LLVM | 52/52 programas con el mismo código de salida y la misma salida impresa |
| Verificador de IR | 47/47 IR válidas (normal y optimizada) + 21 casos inválidos rechazados + 4 regresiones CFG |
| Compilación (C, 52 ficheros, 500 líneas) | mediana 34,6 ms · 1.501 programas/s · 14.436 líneas/s (5 ejecuciones; rango 12.171–14.530 líneas/s) |

Benchmark de compilación medido en Intel Core i9-10900K (10 núcleos/20 hilos), Windows 11 Pro y Python 3.12.9, con `PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_compilador.py` (5 ejecuciones, mediana y rango). Mide parser, tipos, IR, optimizador y generación de C; no incluye gcc ni clang.

Comandos que producen estos resultados:

```bash
python tests/correr_tests.py        # C: 52 tests · 0 fallos
python tests/correr_tests_llvm.py   # LLVM: 52 OK · 0 FALLO · 7/7 regresiones
python tests/correr_tests_ssa.py    # SSA+LLVM: 52 OK · 28 phis · 4/4 regresiones
python tests/correr_verificador.py  # verificador: 21 negativos + 4 regresiones CFG
python tests/correr_diferencial.py  # C == LLVM == SSA+LLVM
python benchmarks/bench_compilador.py  # compilación: 5 ejecuciones, mediana y rango
```

La única cifra de rendimiento re-medida en este estado es la del benchmark del compilador de la tabla anterior. Las cifras de bucles, GPU, Tensor Cores, RT, multi-GPU y tamaño de binario no se han re-medido y no se presentan como medidas.

## Lo que realmente falta (no implementado)

- **MLIR**: no se usa. La IR es propia y textual (tres direcciones con slots y SSA con `phi`).
- **Préstamos, ownership y lifetimes**: no existen. No hay verificación de memoria ni comprobación de límites de arrays.
- **`Option` / `Result`**: no existen en el lenguaje. No hay propagación de errores con `?`.
- **`async` / `await`, hilos, tareas y canales**: no implementado.
- **Módulos y paquetes**: `use` carga `modulo.gen` del mismo directorio con detección de ciclos; faltan paquetes, biblioteca estándar y enlazado entre módulos.
- **Tipos y características avanzadas**: faltan enums, std solo tiene `println`/`lee`/`argv`, pattern matching solo para `i32`/identificador, closures y funciones como valor (las lambdas sin captura sí existen), traits con despacho dinámico, genéricos con monomorfización real, SIMD/intrinsics y depuración.
- **GPU, Tensor Cores y RT dentro del compilador**: los bloques `gpu(...)` y `rt { }` se reconocen, pero no se bajan a IR ni se ejecutan desde el pipeline principal. Hay prototipos separados en `src/backends/` que no se verifican en este estado.
- **Herramientas**: faltan LSP, formateador, debugger, profiler, PGO, autopilot real y gestor de paquetes.
- **e-graphs, superoptimizador, STOKE e IA verificada**: son prototipos experimentales aislados; no están integrados en el compilador ni medidos.

## Componentes reales

```
src/parser        lexer, parser y AST canonico (JSON)
src/semantica     tipos, structs, arrays, mutabilidad, errores
src/ir            gen_ir.py (IR tipada) · gen_verificador.py (invariantes)
                  gen_cfg.py (CFG y dominancia) · gen_ssa.py (SSA con phi)
                  gen_opt.py (plegado, copias, DCE) + prototipos aislados
src/compiler      gen_c.py (backend C) · gen_llvm.py (backend LLVM)
                  genesis_build.py (build basico)
src/backends      cuda, tensor y rt: prototipos separados del pipeline
tests             programas .gen y runners C, LLVM, SSA+LLVM, verificador y diferencial
docs              diseño, estado real y resultados medidos
dataset           ejemplos para entrenar una LoRA del lenguaje
benchmarks        bench_compilador.py (medida reproducible de compilación); bench_4gpu.ps1 sin re-medir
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
python tests/correr_diferencial.py  # C vs LLVM vs SSA: mismo resultado y salida
```

## Filosofía

- La IA **propone**; el compilador y los tests **disponen**.
- Nada se documenta como hecho sin haberlo medido.
- La seguridad de memoria y el manejo de errores (`Option`/`Result`) son objetivos pendientes, no características actuales.

## Licencia

Por decidir (documento de licencias en `docs/GENESIS_DEPENDENCIES_AND_LICENSES.md`).
