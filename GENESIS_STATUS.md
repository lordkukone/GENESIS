# GENESIS_STATUS.md

> **Nota de estado (2027-01-01):** Stage1 marcador **75/108 válidos + 23/23 rechazos = 98/108** (`MARCADOR_STAGE1.md`; evidencia sellada 2027-01-01: tirada limpia repartida PC1/PC2 de `paridad_c.py`, PC1 i7-12700 afinidad `0xFFFF` 50 objetivos `TOTAL=50 OK=50 FALLOS=0 MARCADOR=50/108`, PC2 i9-10900K local 25 objetivos `TOTAL=25 OK=25 FALLOS=0 MARCADOR=25/108`, total 75/75; `RECHAZOS=23/23`): 75 programas válidos del corpus pasan por `semantica.gen` -> `gen_ir.gen` -> `gen_c.gen` -> C -> gcc con paridad Stage0 (`stage1/paridad_c.py`); `compilador.gen` acepta cualquier programa del corpus por índice de `tests/programas/_indice.txt`; el backend C es mínimo y no hay bootstrap Stage2/Stage3. Las cifras de este documento de la auditoría del 29/12/2026 se conservan como históricas; el estado actual medido está en `README.md`, `docs/ESTADO_REAL.md` y `MARCADOR_STAGE1.md`. El Bloque 0 (portabilidad POSIX, toolchain por PATH/env, lista blanca del agente, LICENSE Apache-2.0, CI Windows/Linux) está aplicado; el CI de GitHub Actions quedó en verde en Linux y Windows sobre el commit `9b2d947` (31/32 suites en verde y `correr_matmul.py` omitida sin GPU). La tirada limpia de las 32 suites en Windows del 31/12/2026 dio **32/32 suites en verde, 0 fallos, 0 opcionales omitidas** (`correr_matmul.py` 13/13 con GPU).

Fecha de auditoría: 29/12/2026. Rama: `buffy/p0-ssa-completa`. Commit base: `91ff5116ca0e3c09bf8d0001268e9420c2c7243b`.

## Estado del árbol

- Commits de esta sesión: `d0a067a` (`stage1/semantica: añade patrones de tupla en match con paridad Python`), `a8f9b8a` (`docs: registra auditoría Stage0 y estado de paridad semántica`) `cf183bd` (`stage1/optimizador: distingue .ef vacío de ausencia de .ef`) y `ddd94ef` (`stage1/semantica: añade constantes globales const con paridad Python`).
- El checkout conserva cambios previos sin confirmar en otros ficheros y directorios Stage1; no se han incluido en este commit.
- La auditoría del 29/12/2026 no tocó `benchmarks/omega_graphics.cpp`, `tests/correr_graphics_vulkan.py` ni `src/compiler/gen_llvm.py`; el 31/12/2026 se reparó `src/compiler/gen_llvm.py` para emitir el helper de `loadargstr` solo cuando el IR lo usa.

## FRS: contrato real

`stage1/paridad_firmas.py` lee `_indice.txt` y el prefijo de rutas directamente de `stage1/semantica.gen`. Resultado medido el 29/12/2026:

- `FRS=175`, `esperadas=176`.
- Única diferencia: `{'doble': 1}` (lambda hoisted por el parser Python).
- Salida: `PARIDAD (solo difieren {'doble': 1} lambdas hoisted por Python)`.
- `RC_FIRMAS=0`.

El fallo comunicado como "Esperadas: 0 coincidencias encontradas" no se reproduce en este checkout; el contrato vigente está en verde y no se ha relajado.

## Suites de Stage0 ejecutadas

Comando: `PYTHONDONTWRITEBYTECODE=1 python tests/correr_suites.py`

Resultado de la tirada limpia del 31/12/2026 en Windows: **32/32 suites en verde, 0 fallos, 0 suites opcionales omitidas** (`PYTHONDONTWRITEBYTECODE=1 python tests/correr_suites.py`; `correr_agentes.py` 115/115; `correr_tipos_ir.py` 10/10 con golden IR/C/LLVM 84/84; `correr_matmul.py` 13/13 en la RTX 5070). La tabla siguiente conserva la auditoría histórica del 29/12/2026; sus conteos coinciden con la tirada actual.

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
| `correr_stdlib.py` | 52/52, 0 fallos |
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
| `paridad_modulos.py` | 7/7, 0 fallos, 5 positivos, 2 negativas (grafo, rutas, ciclos, diamantes) |
| `paridad_firmas.py` | FRS=175, esperadas=176, diferencia permitida `doble`, RC=0 |
| `paridad_tipos_ir.py` | 63/63, 0 fallos |
| `paridad_cfg.py` | 6/6, 0 fallos |
| `paridad_efectos.py` | 10/10, 0 fallos |
| `paridad_ssa.py` | 17/17, 0 fallos |
| `paridad_verificador.py` | 137/137, 0 fallos (incluye 7 comprobaciones `.ef`) |
| `paridad_pases.py` | 3/3, 0 fallos |
| `paridad_opt.py` | 20/20, 0 fallos, negativas 5/5 |
| `paridad_genera_pipeline.py` | 6/6, 0 fallos, deriva/determinismo/paridad de `gen_pipeline.gen` y `gen_opt_ssa.gen` completos (compuesto desde `gen_opt_ssa_base.gen`), base sin modificar y restauracion de ambos artefactos |
| `paridad_pipeline.py` | 21/21, 0 fallos, negativas 12/12, cadena 35 entradas (base=17 ef=18) |
| `paridad_semantica.py` | 355/355, 0 fallos, 126 positivos, 229 negativas |
| `paridad_ir.py` | 67/67, 0 fallos, 3005 líneas IR; incluye 3 casos `enlace_*` y `for`; AST tipado emitido por `semantica.gen` verificado contra `stage1/casos_ir_ast/` |
| `paridad_c.py` | 75/75, 0 fallos, `MARCADOR=75/108` (tirada limpia repartida PC1/PC2, sello 2027-01-01); 75 programas del corpus (entre ellos `bucle_for.gen` rc=45, `bool_fn.gen` rc=1 y `bucle_while.gen` rc=10) por `semantica -> AST -> IR -> C -> gcc` con stdout y rc iguales a Stage0 |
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
   - **Caso real (29/12):** se añade `casos_opt_pruebas/memoria_viva.gen` con `__rt_memoria_viva` y `__rt_memoria_liberar` en llamadas transitivas, su `.ssa` generada desde el `.gen` con `pruebas_internas=True` y su `.ef`; entra como `pruebas_ef/memoria_viva.ssa` con `pruebas_internas=true`. La cadena pasa a 30 entradas (base=17 ef=13), sin diagnósticos y con optimización y verificación final exactas; `paridad_pipeline.py` sigue en `TOTAL=21 FALLOS=0`, `NEGATIVAS=12/12`.
   - **Caso `liberar` (29/12):** se añade `casos_opt_pruebas/liberar.gen` con `__rt_memoria_liberar`; `paridad_opt.py` confirma rechazo `IR073` sin `pruebas_internas` y salida exacta con el flag (en ese momento `TOTAL=17 FALLOS=0`, `NEGATIVAS=2/2`; hoy `TOTAL=20`, `NEGATIVAS=5/5`); entra en el pipeline como `pruebas_ef/liberar.ssa`, que pasa a 31 entradas (base=17 ef=14).

4. Métodos concretos y traits básicos:
   - `fn T.m`, `impl T`, `self`/`mut self`, llamadas a métodos y asignación a campos; `impl` con rasgos valida métodos, firmas y métodos por defecto.
   - Rechaza métodos inexistentes, sin `self`, aridad/tipo incorrectos, duplicados y errores de traits con el mismo código/mensaje que Python.
5. Enums (genéricos y no genéricos) y `match` de sentencia:
   - Variantes unit/tupla/struct, constructores `E::V` explícitos o inferidos, patrones de literal, comodín `_`, patrones de struct/enum genéricos con ligado de campos; comprueba exhaustividad, duplicados y recursión sin indirección.

Añadidos 43 casos en `stage1/casos_semantica/` (15 positivos, 28 negativos) y actualizado `_indice.txt`. Documentación y hashes actualizados en `stage1/README_STAGE1.md`, `stage1/paridad_semantica.py`, `MIGRATION_STATUS.md`, `PYTHON_MIGRATION.md` y `BOOTSTRAP.md`. `git diff --check`: OK. Bloque de hashes del README: 45/45 válidos.

- **Tuplas y `let` destructuring (29/12):** `semantica.gen` representa tipos tupla `(T, U)` y `(T,)` en atomos S-expr protegidos, infiere literales, comprueba anotaciones, parametros, retorno y acceso `.0`/`.1`, y liga patrones de tupla anidados con `_`, `..`, anotacion y `mut`. Añadidos 16 casos (6 positivos, 10 negativos); `paridad_semantica.py` 150/150 y `paridad_firmas.py` en verde.
- **Constantes globales `const` (29/12):** `semantica.gen` recolecta y resuelve `const` globales escalares (`i32`, `f32`, `f64`, `bool`, `str`) y arrays fijos `[T; N]`, con referencias cruzadas, detección de ciclos, evaluación de operadores constantes, uso en expresiones e índices constantes y rechazo de duplicados, colisiones, tipos no soportados y modificación con los códigos/mensajes de Python. Añadidos 29 casos (6 positivos, 23 negativos); `paridad_semantica.py` queda en `TOTAL=187 FALLOS=0 POSITIVOS=60 NEGATIVAS=127` y `paridad_firmas.py` sigue en `FRS=175`. Commit: `ddd94ef`.
- **Patrones de tupla en `match` (29/12):** `sem_match` de `semantica.gen` acepta patrones de tupla anidados con `_` y `..`, liga variables por brazo con su ambito y comprueba aridad, tipo de subpatrones, exhaustividad y ramas posteriores al patron exhaustivo con los mismos codigos/mensajes que Python. Añadidos 8 casos (3 positivos, 5 negativos); `paridad_semantica.py` queda en `TOTAL=158 FALLOS=0 POSITIVOS=54 NEGATIVAS=104` y `paridad_firmas.py` sigue en `FRS=175`. Commit: `d0a067a`.
- **Funciones genericas libres (29/12):** `semantica.gen` registra plantillas `fn f<T>`, infiere parametros de tipo desde argumentos (escalares, structs, arrays fijos y tuplas), sustituye tipos en parametros, retorno y anotaciones locales, cachea y analiza especializaciones por llamada con soporte de recursion y `void`, y reproduce los diagnosticos de Python para aridad, unificacion, retorno y genericos no inferibles. Añadidos 14 casos en `stage1/casos_semantica/` (9 positivos, 5 negativos); `paridad_semantica.py` queda en `TOTAL=201 FALLOS=0 POSITIVOS=69 NEGATIVAS=132` y `paridad_firmas.py` sigue en `FRS=175`.
- **Asignacion a lvalues de arrays fijos y metodos `impl` (29/12):** `sem_stmt` de `semantica.gen` unifica la extraccion de la raiz de `index`/`campo` (cadena de campos e indices anidados), valida pasos, indices y cotas con `sem_expr` y comprueba la mutabilidad de la raiz; se anaden 22 casos (8 positivos, 14 negativos); `paridad_semantica.py` queda en `TOTAL=223 FALLOS=0 POSITIVOS=77 NEGATIVAS=146` y `paridad_firmas.py` sigue en `FRS=175`.
- **Variantes anidadas de enum/Option/Result en `match` (30/12):** el parser interno emite `enumpat` y `optpat` anidados; `sem_match` y `sem_match_liga_sub` validan y ligan variantes de enum/Option/Result en payloads, tuplas, structs y patrones anidados, comprueban correspondencia de tipo, duplicados y cobertura exhaustiva recursiva con los codigos/mensajes de Python, y se añaden tipos/constructores basicos `Some`/`None`/`Ok`/`Err`; se añaden 26 casos (8 positivos, 18 negativos); `paridad_semantica.py` queda en `TOTAL=268 FALLOS=0 POSITIVOS=91 NEGATIVAS=177` y `paridad_firmas.py` en `FRS=175` (RC=0).
- **Patrones de struct en `match` (30/12):** el parser interno de `semantica.gen` emite `structpat` con campos abreviados, renombrados, `..` y subpatrones anidados de struct/tupla; `sem_match` detecta structs, valida campos desconocidos/duplicados/faltantes, liga campos por brazo con su ambito y comprueba correspondencia de tipo, exhaustividad y ramas posteriores con los codigos/mensajes de Python. Añadidos 20 casos (6 positivos, 14 negativos); `paridad_semantica.py` queda en `TOTAL=242 FALLOS=0 POSITIVOS=83 NEGATIVAS=159` y `paridad_firmas.py` en `FRS=175` (RC=0).
- **Variantes de struct de enum en `match` (30/12):** el parser interno declara variantes struct con campos y tipos, construye `E::V { campo: valor }`, emite patrones `E::V { campo, .. }` con campos abreviados/renombrados y subpatrones anidados, y `sem_expr`/`sem_liga_pat_enum`/`sem_cubre_enum_var`/`sem_patron_tiene_variante` validan campos desconocidos/duplicados/faltantes, formas de constructor/patron, tipos, variantes/duplicados y cobertura exhaustiva recursiva con los codigos/mensajes de Python. Añadidos 20 casos (6 positivos, 14 negativos); `paridad_semantica.py` queda en `TOTAL=288 FALLOS=0 POSITIVOS=97 NEGATIVAS=191` y `paridad_firmas.py` en `FRS=175` (RC=0).
- **Revision de variantes anidadas de enum/Option/Result (30/12):** se simplifica `sem_cubre_op_var`, se quita una rama muerta de `sem_liga_pat_opt`, se centraliza la validacion de patrones de enum en `sem_valida_pat_enum` y se simplifica `sem_patron_tiene_variante`; se retiran 4 casos negativos redundantes. `paridad_semantica.py` queda en `TOTAL=284 FALLOS=0 POSITIVOS=97 NEGATIVAS=187` y `paridad_firmas.py` en `FRS=175` (RC=0).
- **Revision de variantes de struct de enum (30/12):** se revisan los 20 casos (6 positivos, 14 negativos) y el flujo de parser, constructor, patron, ligado y cobertura; se eliminan helpers muertos (`sem_en_base_busca`, `sem_lista_contiene`, `sem_valida_retornos_abiertos`) sin cambio de comportamiento. `paridad_semantica.py` queda en `TOTAL=284 FALLOS=0 POSITIVOS=97 NEGATIVAS=187`, `paridad_firmas.py` en `FRS=175` y `paridad_ir.py` en `TOTAL=11 FALLOS=0 LINEAS_IR=305`; docs y hashes actualizados.
- **Genericos de structs, enums, traits y metodos (30/12):** `semantica.gen` valida argumentos de tipo en anotaciones, literales genericos de struct con argumentos explicitos/inferidos/esperados, campos y patrones de struct generico; constructores de enum generico unit/tupla/struct con inferencia/esperado, `match` exhaustivo y deteccion de recursion sin indireccion; metodos genericos en `impl Caja<T>` e `impl G for S` con parametros propios y metodos genericos de trait con implementacion por defecto. Anadidos 37 casos (12 positivos, 25 negativos); `paridad_semantica.py` queda en `TOTAL=321 FALLOS=0 POSITIVOS=109 NEGATIVAS=212` y `paridad_firmas.py` en `FRS=175` (RC=0).
- **Caso permanente de helper con `leer_fichero` (30/12):** se anade `ok_leer_fichero.ssa|base_leer_fichero` en `stage1/casos_verificador_ef/` (helper `carga` que llama a `leer_fichero`, con `.gen`, `.ef` y `.ssa`); el golden `tests/golden_buffy_pipeline_ef.json` pasa a 15 entradas y la cadena a 32 entradas (base=17 ef=15); `paridad_verificador.py` queda en `TOTAL=127 FALLOS=0` y `paridad_pipeline.py` en `TOTAL=21 FALLOS=0` (negativas 12/12).
- **Casos permanentes simetricos de `anexar` y `borrar` (30/12):** se anaden `ok_anexar_fichero.ssa|base_anexar_fichero` y `ok_borrar_fichero.ssa|base_borrar_fichero` en `stage1/casos_verificador_ef/` (helpers `anexa`/`borra` que llaman a `__rt_fs_anexar`/`__rt_fs_borrar`, con `.gen`, `.ef` y `.ssa`); `stage1/gen_efectos.gen` reconoce las llamadas directas `__rt_fs_leer`, `__rt_fs_escribir`, `__rt_fs_anexar` y `__rt_fs_borrar` como IO, igual que Python; el golden `tests/golden_buffy_pipeline_ef.json` pasa a 18 entradas y la cadena a 35 entradas (base=17 ef=18); se regenera `gen_pipeline.gen`; `paridad_verificador.py` queda en `TOTAL=130 FALLOS=0`, `paridad_genera_pipeline.py` en 6/6 y `paridad_pipeline.py` en `TOTAL=21 FALLOS=0` (negativas 12/12).
- **Caso permanente de helper con `escribir_fichero` (30/12):** el resumen de efectos de IR de Stage1 reconoce `__rt_fs_escribir` (y `__rt_fs_anexar`/`__rt_fs_borrar`) como IO, igual que Python; se anade `ok_escribir_fichero.ssa|base_escribir_fichero` en `stage1/casos_verificador_ef/` (helper `guarda` que llama a `escribir_fichero`, con `.gen`, `.ef` y `.ssa`); el golden `tests/golden_buffy_pipeline_ef.json` pasa a 16 entradas y la cadena a 33 entradas (base=17 ef=16); `paridad_verificador.py` queda en `TOTAL=128 FALLOS=0` y `paridad_pipeline.py` en `TOTAL=21 FALLOS=0` (negativas 12/12).
- **Revision del cambio `escribir_fichero` (30/12):** se revisa la simetria con `leer_fichero` en tipos, IR, efectos y verificador; no hay ramas redundantes en la rama de IO de efectos y el caso permanente `base_escribir_fichero` mantiene `.gen/.ef/.ssa` simetricos con `base_leer_fichero` y los casos `anexa`/`borra`; se actualizan `PYTHON_MIGRATION.md` (632 y 1507 lineas; cuatro `__rt_fs_*` reconocidos), `MIGRATION_STATUS.md` y `README_STAGE1.md`.
- **Revision del cambio `IR108` (30/12):** se retira la rama muerta de `extras` en `cm_en_estado` de `cargador_modulos.gen` (solo quedan los estados `activos` y `cargados`), se simplifica `vef_resumen_ir` en `gen_verificador.gen` y se aclara el comentario de `__rt_fs_leer` en Python; se actualizan `PYTHON_MIGRATION.md` (1506 lineas), los conteos de `gen_pipeline.gen` y los hashes, y se regeneran `gen_opt_ssa.gen` y `gen_pipeline.gen`.
- **IR inicial (30/12):** se anade `stage1/gen_ir.gen` con AST interno minimo y bajada a IR textual equivalente a `src/ir/gen_ir.py` en funciones libres (`i32`/`bool`/`void`), locales, asignaciones, llamadas, aritmetica/comparaciones/operadores de bits, booleanos, `return`, `if`/`else`, `while`, `break` y `continue`; `stage1/paridad_ir.py` con 11 casos en `stage1/casos_ir/` queda en `TOTAL=11 FALLOS=0 LINEAS_IR=305`. Faltan structs, arrays, tuplas, enums/`match`, `for`, metodos, referencias, casts, floats, strings, closures y genericos.
- **Puente semantica -> gen_ir con AST tipado (30/12):** `semantica.gen` emite `AST|...` para los 11 casos de `stage1/casos_ir/` (funciones, parametros, bloques, sentencias y expresiones con tipos), y `gen_ir.gen` consume esos AST desde `stage1/casos_ir_ast/` sin parser de fuente; `paridad_ir.py` comprueba que el AST emitido coincide con los ficheros guardados y mantiene la paridad IR contra Python (`TOTAL=11 FALLOS=0 LINEAS_IR=305`), con `paridad_semantica.py` 284/284 y `paridad_firmas.py` en `FRS=175`.
- **Retiro de `match` de expresion (30/12):** no existe en la referencia Python; se revierten los cambios `matchexpr` de `src/parser/gen_parser.py` y `src/semantica/gen_tipos.py` (conservando el resto de cambios pendientes de la referencia), se quita `matchexpr`/`sem_matchexpr` de `stage1/semantica.gen` y se retiran sus 13 casos de `stage1/casos_semantica/` y del indice. `paridad_semantica.py` queda en `TOTAL=222 FALLOS=0 POSITIVOS=77 NEGATIVAS=145`, `paridad_parser.py` en `PARIDAD EXACTA` y `paridad_firmas.py` en `FRS=175` (RC=0).
- **`match` de expresion (29/12, retirado el 30/12):** `semantica.gen` emite `matchexpr` desde su parser interno y lo comprueba en `sem_matchexpr` (tipo del valor, patrones y ligado con ambito, exhaustividad y ramas del mismo tipo para `i32`, enums y tuplas); se guardan 13 casos (4 positivos, 9 negativos); `paridad_semantica.py` queda en `TOTAL=236 FALLOS=0 POSITIVOS=81 NEGATIVAS=155`, `paridad_parser.py` en PARIDAD EXACTA y `paridad_firmas.py` en `FRS=175`.
- **Simplificacion de spans (29/12):** se elimina el fin de span (`lfin`/`cfin`, `tlf`/`tcf` y sufijo `:fin` de `marca`) en `semantica.gen`; solo se conservan `lin/col` de inicio. Se retiran `pos_matchexpr_anot` y `neg_impl_array_self_whole_type` por duplicar cobertura; `paridad_semantica.py` queda en `TOTAL=236 FALLOS=0 POSITIVOS=81 NEGATIVAS=155` y `paridad_firmas.py` en `FRS=175`.
- **Separacion base/artefacto del optimizador (29/12):** `genera_pipeline.gen` y `genera_pipeline.py` leen `gen_opt_ssa_base.gen` una sola vez y usan una unica variable para su ruta; no leen `gen_opt_ssa.gen` como fuente y solo lo escriben como salida. `paridad_genera_pipeline.py` queda en `TOTAL=6 FALLOS=0`, `paridad_opt.py` en `TOTAL=20 FALLOS=0` y `paridad_pipeline.py` en `TOTAL=21 FALLOS=0`, con `gen_opt_ssa.gen` y `gen_pipeline.gen` sin cambios.
- **Paridad del generador y bloque embebido (29/12):** `paridad_genera_pipeline.py` comprueba deriva, determinismo y paridad con el oraculo de `gen_pipeline.gen` y del bloque de verificador embebido de `gen_opt_ssa.gen`, y restaura ambos ficheros al terminar (`TOTAL=6 FALLOS=0`). Hashes de `REPRODUCIBLE_BUILDS.md` y `README_STAGE1.md` actualizados.
- **Optimizador, `.ef` vacío y validación estructural (29/12):** se añade `tiene_ef` a `optimiza_ssa` para distinguir ausencia de `.ef` de `.ef` vacío. Con `.ef` vacío se ejecuta el verificador embebido completo (`ver_verifica_con_efectos_pruebas`, equivalente a `exige_ir_valida` con `efectos={}`); sin `.ef` se mantiene la ruta sin validación de `efectos=None`. `pipeline_glue.txt` propaga `tiene_ef` en el flujo con efectos y en la cadena base. Se añaden `casos_opt_pruebas/estructural.ssa`, `valido_min.ssa`, `vacio.ef` y el contrato `vacio_ef`: `paridad_opt.py` queda en `TOTAL=18 FALLOS=0`, `NEGATIVAS=3/3`; `paridad_genera_pipeline.py` 3/3; `paridad_pipeline.py` `TOTAL=21 FALLOS=0`, `NEGATIVAS=12/12`, `cadena 31 entradas (base=17 ef=14)`. Commit: `cf183bd`.
- **Optimizador, negativas IR108/IR109 y `__rt_memoria_liberar` (29/12):** se añaden `casos_opt_pruebas/{ir108_general.ssa,ir108_general.ef,ir109_pura.ssa,ir109_pura.ef,liberar_sin_memoria.ef}` y sus salidas en `gen_opt_ssa.gen`; `paridad_opt.py` cubre `IR108` general de IO, `IR109` de pureza y `__rt_memoria_liberar` con `pruebas_internas` inactivo (`IR073`) y activo (salida exacta y `IR108` de memoria): `TOTAL=20 FALLOS=0`, `NEGATIVAS=5/5`.
- **Separacion del optimizador base y del artefacto generado (29/12):** el optimizador escrito a mano pasa a `stage1/gen_opt_ssa_base.gen`; `stage1/gen_opt_ssa.gen` se compone desde ese base y el verificador filtrado. El generador y el oraculo leen el base y componen el pipeline desde el base, sin leer ni reescribir el artefacto generado; `paridad_genera_pipeline.py` compara ambos artefactos completos y comprueba que el base no cambia (`TOTAL=6 FALLOS=0`).

## Avance Stage1 (30/12/2026)

- `stage1/paridad_ir.py`: valida los 3 casos `enlace_*` contra el oráculo Python y el caso nuevo `pos_for_rango.gen`; `TOTAL=15 FALLOS=0 LINEAS_IR=395`.
- `FOR`: `stage1/semantica.gen` emite `AST|FOR|var|i32` y `stage1/gen_ir.gen` baja `for` a IR; `pos_for_rango.gen` en `casos_ir/` y `casos_ir_ast/`.
- Backend C mínimo y compilador: `stage1/gen_c.gen` (`gc_c_de_ir`), `stage1/compilador.gen` (objetivo por índice 1-based de `tests/programas/_indice.txt`; la lista versionada `stage1/objetivo_c.txt` contiene los 21 programas y `paridad_c.py` la lee en solo lectura) y `stage1/paridad_c.py`; compila con gcc y ejecuta con paridad Stage0 `bucle_for.gen` (rc=45), `bool_fn.gen` (rc=1) y `bucle_while.gen` (rc=10); `TOTAL=3 FALLOS=0 MARCADOR=3/108`.
- Sincronizacion con OpenCode (30/12/2026): se integran los 3 fixes puntuales de `stage1/gen_c.gen` de `xoxete/stage1-ola-16-108` (`dd40af1`) y la lista de 21 objetivos en `stage1/paridad_c.py`; `TOTAL=21 FALLOS=0 MARCADOR=21/108`.
- Cierre 31/12/2026: compuerta con `stage1/objetivo_c.txt` de 21 programas y `stage1/paridad_c.py` no mutante (`--objetivo`, `--jobs`, compilador reutilizado una vez); `paridad_c.py --jobs 8` -> `TOTAL=21 OK=21 FALLOS=0 MARCADOR=21/108` (40,9 s); arreglo de retorno completo en genericos monomorfizados -> `paridad_rechazos.py` `EXACTOS=17 DISTINTOS=6 ACEPTA=0 RECHAZOS=17/23`; `paridad_semantica.py` `TOTAL=355 FALLOS=0`; `gen_c.gen` corrige la sintaxis `panic` para Stage0.

## Matriz de estado

Categorías usadas: Implementado, Integrado, Validado. "Stage0" es el compilador Python de referencia; "Stage1" es el port en GENESIS. No se calcula un porcentaje global porque faltan criterios de aceptación cerrados por subsistema; no se inventan porcentajes.

| Subsistema | Stage0 | Stage1 | Integración | Validación |
|---|---|---|---|---|
| Lexer | Implementado | Implementado | Stage1 independiente | Validado por paridad 108/108 |
| Parser a S-expr | Implementado | Implementado | Stage1 independiente | Validado por paridad exacta |
| Arena y firmas | Implementado | Implementado | Stage1 independiente | Validado FRS=175/176 con diferencia permitida |
| Semántica Fase 2 | Implementado | Parcial | Parcial: emite AST tipado mínimo para `gen_ir.gen` | Validado por paridad 355/355 |
| Bajada AST → IR (`gen_ir`) | Implementado | Parcial (`stage1/gen_ir.gen`, subconjunto mínimo) | Conectado a `semantica.gen` por AST tipado (`stage1/casos_ir_ast/`); hay compilador mínimo hasta C/gcc para 63 programas del corpus | Validado 67/67 contra `gen_ir.py` (`paridad_ir.py`, 3005 líneas IR, incluye 3 casos `enlace_*` y `for`); faltan structs, arrays, tuplas, enums/`match`, métodos, referencias, casts, floats, strings, closures y genéricos |
| CFG / SSA | Implementado | Implementado | Parcial sobre IR textual | Validado por paridades |
| Verificador de IR | Implementado | Implementado | Conectado al pipeline Stage1 | Validado 137/137 |
| Efectos | Implementado | Implementado | Conectado al pipeline Stage1 | Validado 10/10 |
| Optimizador SSA | Implementado | Implementado | Conectado al pipeline Stage1 | Validado 20/20 + negativas 5/5 |
| Pases SSA | Implementado | Implementado | Conectado al pipeline Stage1 | Validado 3/3 |
| Backend C | Implementado | Parcial (mínimo: `stage1/gen_c.gen` + `stage1/compilador.gen`) | Integrado en el compilador mínimo para 75 programas del corpus | Validado 75/75 (`paridad_c.py`, `MARCADOR=75/108`); sin cobertura general ni runtime |
| Compilador mínimo | Implementado | Parcial (`stage1/compilador.gen`) | `semantica.gen` -> `gen_ir.gen` -> `gen_c.gen` -> C por stdout; objetivo por índice 1-based de `tests/programas/_indice.txt` | Validado en `bucle_for.gen` (rc=45), `bool_fn.gen` (rc=1) y `bucle_while.gen` (rc=10), con stdout y rc iguales a Stage0 |
| Backend LLVM | Implementado | No implementado | No | No validado en Stage1 |
| CUDA / Tensor / GPU / RT | Parcial en Stage0 | No implementado | No | No validado en Stage1 |
| Runtime y stdlib | Parcial en Stage0 | No implementado | No | No validado en Stage1 |
| CLI y módulos | Implementado en Stage0 | Parcial: cargador de grafos (`stage1/cargador_modulos.gen`); sin CLI nativa | No | Validado 7/7 en grafo, rutas, ciclos y diamantes; faltan espacios de nombres y enlazado |
| Bootstrap Stage1 → Stage2 → Stage3 | No aplica | No iniciado | No | No validado |

## Asignación de los cinco agentes

Las asignaciones definen ámbitos y entregables. En esta sesión Buffy auditó, implementó los incrementos semánticos de Stage1 y ejecutó las suites; los agentes 2-5 quedan definidos para trabajo paralelo cuando exista interfaz estable.

| Agente | Ámbito de archivos | Siguiente entregable |
|---|---|---|
| Agente 1: Semántica y tipos | `stage1/semantica.gen`, `stage1/casos_semantica/`, `stage1/paridad_semantica.py` | Completar constructos pendientes con paridad Python y casos positivos/negativos |
| Agente 2: IR, SSA y optimización | `stage1/gen_ir.gen`, `stage1/casos_ir/`, `stage1/casos_ir_ast/`, `stage1/paridad_ir.py`, `stage1/gen_cfg.gen`, `stage1/gen_ssa.gen`, `stage1/gen_pases_ssa.gen`, `stage1/gen_opt_ssa_base.gen` -> `stage1/gen_opt_ssa.gen` | Extender `gen_ir.gen` por subconjuntos con paridad Python (empezando por structs y control pendiente), manteniendo el AST tipado de `semantica.gen` |
| Agente 3: Backends | `stage1/` backends futuros; no tocar `src/compiler/gen_llvm.py` sin coordinación | Corte vertical `.gen` → IR → C → ejecución |
| Agente 4: Runtime y stdlib | `src/runtime/`, `std/`, runtime Stage1 futuro | ABI mínima y runtime para el corte vertical |
| Agente 5: CLI, módulos y seguridad | `src/tools/`, `stage1/cargador_modulos.gen`, `stage1/paridad_modulos.py`, pruebas adversariales | Integrar el cargador de módulos en parser/semántica/IR y CLI nativa de Stage1 |

## Bloqueos reales

1. Stage1 ya tiene un `stage1/gen_ir.gen` con paridad 67/67 en un subconjunto mínimo y conectado a `semantica.gen` mediante el AST tipado mínimo (`stage1/casos_ir_ast/`); el compilador mínimo (`stage1/compilador.gen` + `stage1/gen_c.gen`) ejecuta 75 programas válidos del corpus de punta a punta con paridad Stage0 (75/108 válidos; 98/108 con los 23 rechazos exactos), con objetivo elegido por índice de `tests/programas/_indice.txt`, pero faltan structs, arrays, tuplas, enums/`match`, métodos, referencias, casts, floats, strings, closures y genéricos.
2. La semántica Stage1 cubre genéricos de structs y enums, métodos genéricos en `impl` y traits con parámetros propios, y métodos genéricos de traits con implementación por defecto; no cubre traits genéricos de tipo, closures, referencias/ownership/lifetimes ni arrays abiertos en funciones/métodos. El cargador de grafos de módulos (Fase 1) existe y tiene paridad 7/7, pero faltan espacios de nombres, enlazado y su integración en parser/semántica/IR/CLI.
3. Existe backend C mínimo y compilador mínimo para 75/108 válidos (98/108 con rechazos); no existen backend LLVM/CUDA/Tensor/GPU/RT en Stage1 ni CLI nativa, y `gen_c.gen` no cubre todavía el resto del corpus.
4. No existe bootstrap Stage1 → Stage2 → Stage3.
5. El árbol tiene cambios previos sin confirmar; antes de commits atómicos hay que separar trabajo y revisar autoría.
6. La reproducibilidad en entorno limpio y fuera de Windows/raíz del repositorio no está demostrada.

## Criterio de este informe

Solo se registran resultados ejecutados en este checkout hasta el 30/12/2026. Los documentos de diseño y los documentos históricos no se toman como evidencia de implementación.
