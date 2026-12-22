# GENESIS - ESTADO REAL (medido)

Fecha: 22/12/2026
Rama: `buffy/p1-supreme` (base `7c06e7c`)
Commits: `831a2a0` (IR tipada, f32/f64, LLVM) y `da06001` (CFG, SSA, verificador, diferencial)

Este documento es la referencia de lo que existe y lo que falta. Los documentos
de diseño (`GENESIS_ARCHITECTURE.md`, `GENESIS_LANGUAGE_SPEC.md`, `GENESIS_IR_SPEC.md`,
etc.) describen objetivos; no son características implementadas.

## Lo medido

| Prueba | Resultado |
|---|---|
| Programas positivos en C (`tests/correr_tests.py`) | 41/41 |
| Programas positivos en LLVM (`tests/correr_tests_llvm.py`) | 41/41 |
| Tests totales en C (41 programas + 5 tests de error de tipos) | 46/46 |
| Tests totales en LLVM (41 programas + 5 tests de error de tipos) | 46/46, 0 no soportados |
| SSA + LLVM (`tests/correr_tests_ssa.py`) | 46/46 · 28 nodos `phi` |
| Diferencial C vs LLVM vs SSA+LLVM (`tests/correr_diferencial.py`) | 46/46 con mismo código de salida y misma salida impresa |
| Verificador de IR (`tests/correr_verificador.py`) | 41/41 IR válidas (normal y optimizada) + 10 casos inválidos rechazados |

Los 5 tests de error son: `error_mut.gen`, `error_tipo_let.gen`, `error_tipos.gen`,
`error_cast.gen` y `error_mezcla.gen`.

## Implementado y probado

- Lexer, parser y AST JSON.
- Tipos: `i32`, `f32`, `f64`, `bool`, `str`, `void`, structs y arrays de tamaño fijo.
- Tipos estrictos: sin mezcla implícita entre tipos numéricos; casts explícitos `as`;
  literales `f64` con sufijo (`2.5f64`); anotaciones `let x: tipo = ...`.
- Variables `let`/`mut`, asignación y operadores compuestos.
- Funciones (bloque y forma corta), `if`/`else`, `while`, `for a..b`, `break`, `continue`,
  `return`, `assert`, `panic`, `match` sobre `i32` y `_`.
- Structs, métodos con `impl`, campos, arrays, `println` con formato `{}`, `lee`.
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
- **Módulos reales**: `use ruta;` solo se parsea; no carga módulos. Sin gestor
  de paquetes ni biblioteca estándar.
- **Enums, closures, funciones como valor, pattern matching completo**.
- **Traits con despacho dinámico**.
- **GPU / Tensor Cores / RT en el pipeline**: los bloques `gpu(...)` y `rt { }`
  se reconocen, pero no se bajan a IR. Hay prototipos separados que no se
  verifican en este estado.
- **SIMD, intrinsics, información de depuración, ABI avanzada, enlazado entre módulos**.
- **LSP, formateador, debugger, profiler, PGO, autopilot real**.
- **e-graphs, superoptimizador, STOKE, IA verificada**: prototipos aislados, no
  integrados en el compilador ni medidos.

## Cifras no medidas en este estado

Las cifras de velocidad de compilación, rendimiento de bucles, GFLOPS de Tensor
Cores, aceleración CUDA, suma multi-GPU y tamaño de binario que aparecen en
documentos antiguos son históricas del proyecto y no se han re-medido aquí.

## Regresión

Para comprobar este estado:

```bash
python tests/correr_tests.py
python tests/correr_tests_llvm.py
python tests/correr_tests_ssa.py
python tests/correr_verificador.py
python tests/correr_diferencial.py
```
