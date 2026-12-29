# GENESIS_STATUS.md

Fecha de auditoría: 29/12/2026. Rama: `buffy/p0-ssa-completa`. Commit base: `91ff5116ca0e3c09bf8d0001268e9420c2c7243b`.

## Estado del árbol

- Commits de esta sesión: `d0a067a` (`stage1/semantica: añade patrones de tupla en match con paridad Python`), `a8f9b8a` (`docs: registra auditoría Stage0 y estado de paridad semántica`) `cf183bd` (`stage1/optimizador: distingue .ef vacío de ausencia de .ef`) y `ddd94ef` (`stage1/semantica: añade constantes globales const con paridad Python`).
- El checkout conserva cambios previos sin confirmar en otros ficheros y directorios Stage1; no se han incluido en este commit.
- No se han tocado `benchmarks/omega_graphics.cpp`, `tests/correr_graphics_vulkan.py` ni `src/compiler/gen_llvm.py` en esta sesión.

## FRS: contrato real

`stage1/paridad_firmas.py` lee `_indice.txt` y el prefijo de rutas directamente de `stage1/semantica.gen`. Resultado medido el 29/12/2026:

- `FRS=175`, `esperadas=176`.
- Única diferencia: `{'doble': 1}` (lambda hoisted por el parser Python).
- Salida: `PARIDAD (solo difieren {'doble': 1} lambdas hoisted por Python)`.
- `RC_FIRMAS=0`.

El fallo comunicado como "Esperadas: 0 coincidencias encontradas" no se reproduce en este checkout; el contrato vigente está en verde y no se ha relajado.

## Suites de Stage0 ejecutadas

Comando: `PYTHONDONTWRITEBYTECODE=1 python tests/correr_suites.py`

Resultado real de la auditoría completa ejecutada el 29/12/2026: **32/32 suites en verde, 0 fallos, 0 suites opcionales omitidas**. `correr_matmul.py` se ejecutó y pasó 13/13 (no quedó en SKIP). Log: `tmp/correr_suites_audit.log`.

| Suite | Resultado exacto |
|---|---|
| `correr_tests.py` (C) | 108/108 pruebas, 0 fallos |
| `correr_tests_llvm.py` | 108/108 OK, 0 fallos, 9/9 regresiones LLVM |
| `correr_tests_ssa.py` | 108/108 OK, 39 nodos phi, 5/5 regresiones, 22/22 valores |
| `correr_diferencial.py` | 108/108 programas, 0 fallos, argv 1/1 |
| `correr_verificador.py` | 85/85 IR válidas, 45 negativos, 5 CFG, 10 efectos, 4 temporales, 0 fallos |
| `correr_optimizador.py` | 76/76, 0 fallos |
| `correr_pases_ssa.py` | 29/29, 0 fallos |
| `correr_constantes.py` | 100/100, 0 fallos |
| `correr_genericos.py` | 119/119, 0 fallos |
| `correr_arrays.py` | 24/24, 0 fallos |
| `correr_option_result.py` | 53/53, 0 fallos |
| `correr_enums.py` | 147/147, 0 fallos |
| `correr_faltantes.py` | 53/53, 0 fallos |
| `correr_stdlib.py` | 34/34, 0 fallos |
| `correr_agentes.py` | 115/115, 0 fallos |
| `correr_efectos.py` | 69/69, 0 fallos |
| `correr_memoria.py` | 86/86, 0 fallos |
| `correr_referencias.py` | 169/169, 0 fallos |
| `correr_gpu_ir.py` | 37/37, 0 fallos |
| `correr_gpu_buffering.py` | 48/48, 0 fallos |
| `correr_graphics_vulkan.py` | 24/24, 0 fallos |
| `correr_verificador_ast.py` | 17/17, 0 fallos |
| `correr_fuzz.py` | 29/29, 0 fallos |
| `correr_fuzz_verificador.py` | 400 casos OK |
| `correr_tipos_comun.py` | 32/32, 0 fallos |
| `correr_tipos_ir.py` | 10/10, 0 fallos, golden IR/C/LLVM 84/84 |
| `correr_span.py` | OK, 10 nodos |
| `correr_carencias.py` | 15/15 OK, 0 pendientes |
| `correr_ia.py` | 12/12, 0 fallos |
| `correr_lifetimes.py` | 32/32, 0 fallos |
| `correr_mapa_kv.py` | 18/18, 0 fallos |
| `correr_matmul.py` | 13/13, 0 fallos |

## Paridades de Stage1 ejecutadas

Todas ejecutadas con `PYTHONDONTWRITEBYTECODE=1` y salida `RC=0`:

| Módulo | Resultado |
|---|---|
| `paridad_lexer.py` | 108/108, 0 DIF, 0 skip |
| `paridad_parser.py` | PARIDAD EXACTA |
| `paridad_firmas.py` | FRS=175, esperadas=176, diferencia permitida `doble`, RC=0 |
| `paridad_tipos_ir.py` | 63/63, 0 fallos |
| `paridad_cfg.py` | 6/6, 0 fallos |
| `paridad_efectos.py` | 10/10, 0 fallos |
| `paridad_ssa.py` | 17/17, 0 fallos |
| `paridad_verificador.py` | 125/125, 0 fallos |
| `paridad_pases.py` | 3/3, 0 fallos |
| `paridad_opt.py` | 18/18, 0 fallos, negativas 3/3 |
| `paridad_genera_pipeline.py` | 3/3, 0 fallos, determinismo y paridad SHA-256 |
| `paridad_pipeline.py` | 21/21, 0 fallos, negativas 12/12, cadena 31 entradas (base=17 ef=14) |
| `paridad_semantica.py` | 187/187, 0 fallos, 60 positivos, 127 negativas |
| `tests/paridad_buffy.py` | 7/7, 0 fallos |

## Trabajo realizado en esta sesión

Incrementos semánticos en `stage1/semantica.gen`:

1. Cast numérico `as`:
   - Infiere `i32`, `f32` y `f64` como destino y valida el tipo de origen.
   - Rechaza destinos no numéricos con el mensaje exacto de Python, incluido el formato de arrays (`{'array': 'i32', 'n': 2}`).
   - Comprueba constantes flotantes convertidas a `i32`: NaN, infinito y rango `i32`, con redondeo `f32` y división por cero constante.
2. `if` de expresión:
   - El parser interno de `semantica.gen` emite `ifexpr` (incluido `else if` y anidamiento).
   - La Fase 2 exige condición `bool`, exige ramas del mismo tipo y propaga el tipo resultante.
3. Cadena integrada con `pruebas_internas=true`:
   - `pipeline_glue.txt` propaga el flag en `pipe_flujo_ef` a efectos, verificador y optimizador.
   - Se añade `pruebas_ef/viva.ssa` al flujo con efectos; la cadena pasa de 28 a 29 entradas y demuestra el efecto real del flag.
   - **Caso real (29/12):** se añade `casos_opt_pruebas/memoria_viva.gen` con `__rt_memoria_viva` y `__rt_memoria_liberar` en llamadas transitivas, su `.ssa` generada desde el `.gen` y su `.ef`; entra como `pruebas_ef/memoria_viva.ssa` con `pruebas_internas=true`. La cadena pasa a 30 entradas (base=17 ef=13), sin diagnósticos y con optimización y verificación final exactas; `paridad_pipeline.py` sigue en `TOTAL=21 FALLOS=0`, `NEGATIVAS=12/12`.
   - **Caso `liberar` (29/12):** se añade `casos_opt_pruebas/liberar.gen` con `__rt_memoria_liberar`; `paridad_opt.py` confirma rechazo `IR073` sin `pruebas_internas` y salida exacta con el flag (`TOTAL=17 FALLOS=0`, `NEGATIVAS=2/2`); entra en el pipeline como `pruebas_ef/liberar.ssa`, que pasa a 31 entradas (base=17 ef=14).

4. Métodos concretos y traits básicos:
   - `fn T.m`, `impl T`, `self`/`mut self`, llamadas a métodos y asignación a campos; `impl` con rasgos valida métodos, firmas y métodos por defecto.
   - Rechaza métodos inexistentes, sin `self`, aridad/tipo incorrectos, duplicados y errores de traits con el mismo código/mensaje que Python.
5. Enums no genéricos y `match` de sentencia:
   - Variantes unit/tupla, constructores `E::V`, patrones de literal, comodín `_` y variantes con ligado de campos; comprueba exhaustividad y duplicados.

Añadidos 43 casos en `stage1/casos_semantica/` (15 positivos, 28 negativos) y actualizado `_indice.txt`. Documentación y hashes actualizados en `stage1/README_STAGE1.md`, `stage1/paridad_semantica.py`, `MIGRATION_STATUS.md`, `PYTHON_MIGRATION.md` y `BOOTSTRAP.md`. `git diff --check`: OK. Bloque de hashes del README: 45/45 válidos.

- **Tuplas y `let` destructuring (29/12):** `semantica.gen` representa tipos tupla `(T, U)` y `(T,)` en atomos S-expr protegidos, infiere literales, comprueba anotaciones, parametros, retorno y acceso `.0`/`.1`, y liga patrones de tupla anidados con `_`, `..`, anotacion y `mut`. Añadidos 16 casos (6 positivos, 10 negativos); `paridad_semantica.py` 150/150 y `paridad_firmas.py` en verde.
- **Constantes globales `const` (29/12):** `semantica.gen` recolecta y resuelve `const` globales escalares (`i32`, `f32`, `f64`, `bool`, `str`) y arrays fijos `[T; N]`, con referencias cruzadas, detección de ciclos, evaluación de operadores constantes, uso en expresiones e índices constantes y rechazo de duplicados, colisiones, tipos no soportados y modificación con los códigos/mensajes de Python. Añadidos 29 casos (6 positivos, 23 negativos); `paridad_semantica.py` queda en `TOTAL=187 FALLOS=0 POSITIVOS=60 NEGATIVAS=127` y `paridad_firmas.py` sigue en `FRS=175`. Commit: `ddd94ef`.
- **Patrones de tupla en `match` (29/12):** `sem_match` de `semantica.gen` acepta patrones de tupla anidados con `_` y `..`, liga variables por brazo con su ambito y comprueba aridad, tipo de subpatrones, exhaustividad y ramas posteriores al patron exhaustivo con los mismos codigos/mensajes que Python. Añadidos 8 casos (3 positivos, 5 negativos); `paridad_semantica.py` queda en `TOTAL=158 FALLOS=0 POSITIVOS=54 NEGATIVAS=104` y `paridad_firmas.py` sigue en `FRS=175`. Commit: `d0a067a`.
- **Optimizador, `.ef` vacío y validación estructural (29/12):** se añade `tiene_ef` a `optimiza_ssa` para distinguir ausencia de `.ef` de `.ef` vacío. Con `.ef` vacío se ejecuta el verificador embebido completo (`ver_verifica_con_efectos_pruebas`, equivalente a `exige_ir_valida` con `efectos={}`); sin `.ef` se mantiene la ruta sin validación de `efectos=None`. `pipeline_glue.txt` propaga `tiene_ef` en el flujo con efectos y en la cadena base. Se añaden `casos_opt_pruebas/estructural.ssa`, `valido_min.ssa`, `vacio.ef` y el contrato `vacio_ef`: `paridad_opt.py` queda en `TOTAL=18 FALLOS=0`, `NEGATIVAS=3/3`; `paridad_genera_pipeline.py` 3/3; `paridad_pipeline.py` `TOTAL=21 FALLOS=0`, `NEGATIVAS=12/12`, `cadena 31 entradas (base=17 ef=14)`. Commit: `cf183bd`.

## Matriz de estado

Categorías usadas: Implementado, Integrado, Validado. "Stage0" es el compilador Python de referencia; "Stage1" es el port en GENESIS. No se calcula un porcentaje global porque faltan criterios de aceptación cerrados por subsistema; no se inventan porcentajes.

| Subsistema | Stage0 | Stage1 | Integración | Validación |
|---|---|---|---|---|
| Lexer | Implementado | Implementado | Stage1 independiente | Validado por paridad 108/108 |
| Parser a S-expr | Implementado | Implementado | Stage1 independiente | Validado por paridad exacta |
| Arena y firmas | Implementado | Implementado | Stage1 independiente | Validado FRS=175/176 con diferencia permitida |
| Semántica Fase 2 | Implementado | Parcial | No conectada al pipeline de compilación | Validado por paridad 187/187 |
| Bajada AST → IR (`gen_ir`) | Implementado | No implementado | No | No validado en Stage1 |
| CFG / SSA | Implementado | Implementado | Parcial sobre IR textual | Validado por paridades |
| Verificador de IR | Implementado | Implementado | Conectado al pipeline Stage1 | Validado 125/125 |
| Efectos | Implementado | Implementado | Conectado al pipeline Stage1 | Validado 10/10 |
| Optimizador SSA | Implementado | Implementado | Conectado al pipeline Stage1 | Validado 18/18 + negativas 3/3 |
| Pases SSA | Implementado | Implementado | Conectado al pipeline Stage1 | Validado 3/3 |
| Backend C | Implementado | No implementado | No | No validado en Stage1 |
| Backend LLVM | Implementado | No implementado | No | No validado en Stage1 |
| CUDA / Tensor / GPU / RT | Parcial en Stage0 | No implementado | No | No validado en Stage1 |
| Runtime y stdlib | Parcial en Stage0 | No implementado | No | No validado en Stage1 |
| CLI y módulos | Implementado en Stage0 | No implementado | No | No validado en Stage1 |
| Bootstrap Stage1 → Stage2 → Stage3 | No aplica | No iniciado | No | No validado |

## Asignación de los cinco agentes

Las asignaciones definen ámbitos y entregables. En esta sesión Buffy auditó, implementó los incrementos semánticos de Stage1 y ejecutó las suites; los agentes 2-5 quedan definidos para trabajo paralelo cuando exista interfaz estable.

| Agente | Ámbito de archivos | Siguiente entregable |
|---|---|---|
| Agente 1: Semántica y tipos | `stage1/semantica.gen`, `stage1/casos_semantica/`, `stage1/paridad_semantica.py` | Completar constructos pendientes con paridad Python y casos positivos/negativos |
| Agente 2: IR, SSA y optimización | `stage1/gen_ir` futuro, `stage1/gen_cfg.gen`, `stage1/gen_ssa.gen`, `stage1/gen_pases_ssa.gen`, `stage1/gen_opt_ssa.gen` | Contrato de AST tipada y port de `gen_ir` por subconjunto mínimo |
| Agente 3: Backends | `stage1/` backends futuros; no tocar `src/compiler/gen_llvm.py` sin coordinación | Corte vertical `.gen` → IR → C → ejecución |
| Agente 4: Runtime y stdlib | `src/runtime/`, `std/`, runtime Stage1 futuro | ABI mínima y runtime para el corte vertical |
| Agente 5: CLI, módulos y seguridad | `src/tools/`, resolución de módulos Stage1 futura, pruebas adversariales | Resolución de módulos/rutas y CLI nativa de Stage1 |

## Bloqueos reales

1. Stage1 no compila `.gen` a IR ni a código nativo; `semantica.gen` todavía no alimenta un `gen_ir` Stage1.
2. La semántica Stage1 no cubre genéricos, traits/enums genéricos, patrones de struct o variantes anidadas en `match`, closures, referencias/ownership/lifetimes, arrays abiertos en funciones/métodos ni módulos; los métodos/traits, enums/`match`, patrones de tupla y tuplas/`let` destructuring actuales son básicos y concretos.
3. No existe backend C/LLVM/CUDA/Tensor/GPU/RT en Stage1 ni runtime o CLI nativa.
4. No existe bootstrap Stage1 → Stage2 → Stage3.
5. El árbol tiene cambios previos sin confirmar; antes de commits atómicos hay que separar trabajo y revisar autoría.
6. La reproducibilidad en entorno limpio y fuera de Windows/raíz del repositorio no está demostrada.

## Criterio de este informe

Solo se registran resultados ejecutados en este checkout el 29/12/2026. Los documentos de diseño y los documentos históricos no se toman como evidencia de implementación.
