# GENESIS - ESTADO REAL (medido)

Fecha: 22/12/2026
Rama: `buffy/p1-supreme` (base `7c06e7c`)
Commits: `831a2a0` (IR tipada, f32/f64, LLVM), `da06001` (CFG, SSA, verificador, diferencial), integración con `feat/p0-p1-genesis` (`63dbc55`)

Este documento es la referencia de lo que existe y lo que falta. Los documentos
de diseño (`GENESIS_ARCHITECTURE.md`, `GENESIS_LANGUAGE_SPEC.md`, `GENESIS_IR_SPEC.md`,
etc.) describen objetivos; no son características implementadas.

## Lo medido

| Prueba | Resultado |
|---|---|
| Ficheros de prueba en C (`tests/correr_tests.py`) | 50/50 (44 ejecutables + 1 biblioteca `lib.gen` que se salta + 5 tests de error) |
| Ficheros de prueba en LLVM (`tests/correr_tests_llvm.py`) | 50 OK · 0 fallos · 0 no soportados · 7/7 regresiones LLVM |
| SSA + LLVM (`tests/correr_tests_ssa.py`) | 50/50 · 28 nodos `phi` · 4/4 regresiones SSA |
| Diferencial C vs LLVM vs SSA+LLVM (`tests/correr_diferencial.py`) | 50/50 con mismo código de salida y misma salida impresa |
| Verificador de IR (`tests/correr_verificador.py`) | 45/45 IR válidas (normal y optimizada) + 21 casos inválidos rechazados + 4 regresiones CFG |

Los 5 tests de error son: `error_mut.gen`, `error_tipo_let.gen`, `error_tipos.gen`,
`error_cast.gen` y `error_mezcla.gen`.

Las regresiones cubren los diagnósticos IR040, IR043, IR084, IR087 a IR091 y los
casos límite corregidos de CFG, SSA y LLVM (etiquetas, bloques `.B`, `phi` con
predecesores duplicados, cadenas con `%t`, `null`, exponentes y terminadores).

## Implementado y probado

- Lexer, parser y AST JSON.
- Tipos: `i32`, `f32`, `f64`, `bool`, `str`, `void`, structs y arrays de tamaño fijo.
- Tipos estrictos: sin mezcla implícita entre tipos numéricos; casts explícitos `as`;
  literales `f64` con sufijo (`2.5f64`); anotaciones `let x: tipo = ...`.
- Variables `let`/`mut`, asignación y operadores compuestos.
- Funciones (bloque y forma corta), `if`/`else`, `while`, `for a..b`, `break`, `continue`,
  `return`, `assert`, `panic`, `match` sobre `i32` y `_`.
- Structs, métodos con `impl`, campos, arrays, `println` con formato `{}`, `lee` y `argv(i)`.
- Módulos locales: `use modulo::nombre;` carga `modulo.gen` del mismo directorio (con detección de ciclos).
- Lambdas sin captura (`|x: i32| ...`) desugarizadas a funciones.
- Genéricos simples y traits/impl básicos con resolución estática; sin monomorfización real.
- IR tipada de tres direcciones (`gen_ir.py`).
- Verificador de invariantes (`gen_verificador.py`): slots, definición única,
  tipos, dominancia, saltos, terminadores, llamadas y reglas SSA.
- CFG, dominadores, `idom`, fronteras de dominancia (`gen_cfg.py`).
- SSA con nodos `phi` por renombrado en el árbol dominador (`gen_ssa.py`).
- Backend C y backend LLVM con f32/f64, casts, structs/arrays tipados, `printf`
  y nodos `phi`.

## No implementado (pendiente)

- **MLIR**: no se usa en ninguna etapa.
- **Préstamos / ownership / lifetimes**: no existen. Tampoco hay comprobación
  de límites de arrays ni verificación de memoria.
- **`Option` / `Result`**: no existen en el lenguaje; no hay `?` ni propagación
  de errores.
- **`async` / `await`**: no existen. Tampoco hilos, tareas, canales ni runtime.
- **Paquetes y biblioteca estándar**: `use` solo carga `modulo.gen` del mismo
  directorio; no hay gestor de paquetes, biblioteca estándar ni enlazado general.
- **Enums, closures, funciones como valor, pattern matching completo**. Las
  lambdas sin captura ya existen; las que capturan variables y las funciones
  como valor siguen pendientes.
- **Traits con despacho dinámico**.
- **GPU / Tensor Cores / RT en el pipeline**: los bloques `gpu(...)` y `rt { }`
  se reconocen, pero no se bajan a IR. Hay prototipos separados que no se
  verifican en este estado.
- **SIMD, intrinsics, información de depuración, ABI avanzada, enlazado entre módulos**.
- **LSP, formateador, debugger, profiler, PGO, autopilot real**.
- **e-graphs, superoptimizador, STOKE, IA verificada**: prototipos aislados, no
  integrados en el compilador ni medidos.

## Benchmark del compilador (medido)

Medido el 22/12/2026 en la rama `buffy/p1-supreme` (sobre `ad3c26d`, con
`benchmarks/bench_compilador.py` ajustado para medir esta rama y cargar módulos).
Entorno: Intel Core i9-10900K (10 núcleos, 20 hilos lógicos), Windows 11 Pro
10.0.26300, Python 3.12.9.
Comando: `PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_compilador.py`
(5 ejecuciones; el script calcula mediana y rango).
Alcance: pipeline C (parser, tipos, IR, optimizador y generación de C) sobre los
50 ficheros `.gen` de `tests/programas`; no incluye gcc ni clang.

| Métrica | Mediana | Mín–máx (5 ejecuciones) |
|---|---:|---:|
| Programas compilados | 50 (475 líneas GENESIS) | — |
| Tiempo total | 33,2 ms | 32,5–37,5 ms |
| Velocidad | 1.506 programas/s · 14.308 líneas/s | 1.334–1.539 programas/s · 12.670–14.621 líneas/s |

## Cifras no medidas en este estado

Las cifras de rendimiento de bucles, GFLOPS de Tensor Cores, aceleración CUDA,
suma multi-GPU y tamaño de binario que aparecen en documentos antiguos son
históricas del proyecto y no se han re-medido aquí. La única cifra de rendimiento
re-medida es el benchmark del compilador de la sección anterior.

## Regresión

Para comprobar este estado:

```bash
python tests/correr_tests.py
python tests/correr_tests_llvm.py
python tests/correr_tests_ssa.py
python tests/correr_verificador.py
python tests/correr_diferencial.py
```
