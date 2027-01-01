# Estado de la migración Python -> GENESIS

Fecha: 30/12/2026 · Rama: `buffy/p0-ssa-completa` · Último commit: `91ff511`

## Resumen ejecutivo

La migración **no está terminada**. El compilador principal sigue siendo
Python (Stage0). Existen ports Stage1 funcionales y medidos para parser/lexer
parcial, tipos compartidos, CFG, SSA, efectos parcial, verificador, pases SSA,
optimizador SSA parcial y un pipeline unificado de esos módulos. Existe un
**compilador mínimo Stage1** (`stage1/compilador.gen` + `stage1/gen_c.gen`)
que elige cualquier programa del corpus por índice de `tests/programas/_indice.txt`
y traduce 21 programas del corpus (entre ellos `bucle_for.gen`, `bool_fn.gen` y `bucle_while.gen`) por
`semántica -> AST -> IR -> C -> gcc`, con paridad Stage0 (`21/108`); **no existe
todavía un compilador Stage1 que traduzca el corpus completo a C/LLVM y se
compile a sí mismo.**

Regla de lectura: "Portado" significa paridad medida contra Python; "Parcial"
significa subconjunto/corpus; "Pendiente" significa sin implementación GENESIS.

## Matriz por componente solicitado

| Componente | Python de referencia | GENESIS Stage1 | Estado | Evidencia / bloqueo |
|---|---|---|---|---|
| Lexer | `src/parser/gen_parser.py` | `stage1/lexer.gen`, tokenizador en `parser.gen` | Parcial | 108/108 ficheros; unificar lexer/parser y cubrir todos los tokens/errores |
| Parser | `src/parser/gen_parser.py` | `stage1/parser.gen`, `stage1/semantica.gen`, `stage1/cargador_modulos.gen` | Parcial | AST S-expr exacto en programa de control; faltan corpus completo, spans, JSON e integración del cargador de módulos (`use`) en el parser |
| AST | `src/parser/gen_parser.py` | S-expr (`parser.gen`); arena común en `stage1/semantica.gen` | Parcial | Sin `Nodo` con spans ni serialización JSON equivalentes; la arena S-expr común ya representa decls, bloques, expresiones y structs del subconjunto semántico |
| Resolución de nombres | `src/semantica/gen_tipos.py` | `stage1/semantica.gen` (arena + firmas + Fase 2) | Parcial | Resuelve locales/parámetros con ámbitos, incluido el del `for`, funciones libres, campos de structs genéricos y no genéricos, métodos concretos y genéricos (`impl`/receptor), `self`/`mut self`, traits básicos con métodos genéricos, enums genéricos y no genéricos, variantes/patrones de `match`, arrays fijos, tuplas con `let` destructuring y asignaciones; faltan traits genéricos de tipo y módulos |
| Sistema de módulos | `src/parser/gen_parser.py`, `src/tools/gen_pkg.py` | `stage1/cargador_modulos.gen`, `stage1/paridad_modulos.py` | Parcial | Fase 1: grafo de módulos con paridad 7/7 (5 positivos, 2 negativas) contra `parsear_archivo`: resolución local `a/b.gen` y `a.gen`, rutas relativas al fichero actual, `rutas_extra`, raíz por basename, `std::` explícito, `use` no resuelto ignorado, ciclo/autociclo `SYN002`, diamante único y aplanado DFS de declaraciones `(kind, nombre)`. Faltan espacios de nombres, renombrado/enlazado, manifiesto `genesis.json` e integración con parser/semántica/IR/CLI |
| Sistema de tipos / inferencia | `src/semantica/gen_tipos.py`, `gen_tipos_ir.py` | `stage1/gen_tipos_ir.gen`; `stage1/semantica.gen` Fase 2 parcial | Parcial | Tipos compartidos 63/63; `paridad_semantica.py` 321/321 (109 positivos, 212 negativas) con inferencia local de literales, operadores, llamadas, structs y structs genericos, metodos concretos y genericos en impl/traits, enums genericos y no genericos, `match` de sentencia generico y concreto, control (`if`/`while`/`for`, `if` de expresion, `break`/`continue`, `assert`/`panic`), casts numericos `as`, arrays de longitud fija (literal, indice con cotas constantes, anotacion fija/abierta en let, asignacion a elemento, a cadenas anidadas y a campos/indices de arrays en `impl`, parametros, retorno y campos), constantes globales `const`, tuplas `(T, U)` con literales, acceso `.0`/`.1`, parametros/retorno, anotaciones y `let` destructuring anidado, patrones de struct en `match` con subpatrones anidados de struct/tupla y `..`, variantes de struct de enum en `match` (declaracion, constructor `E::V { campo: valor }`, patrones `E::V { campo, .. }` y cobertura exhaustiva), variantes anidadas de enum/Option/Result en `match` con tipos y constructores basicos `Some`/`None`/`Ok`/`Err`, y funciones genericas libres y metodos genericos monomorfizados por llamada; faltan arrays abiertos en funciones/metodos, traits genericos de tipo y comprobacion completa |
| Genéricos / traits / monomorfización | `src/semantica/gen_tipos.py` | `stage1/semantica.gen` (traits básicos, structs/enums genéricos y funciones/métodos genéricos); efectos parcial | Parcial | Trait no genéricos con validación de métodos/firmas y métodos por defecto, con métodos genéricos; structs genéricos con literales explícitos/inferidos/esperados, campos y `match`; enums genéricos con constructores unit/tupla/struct, inferencia, `match` exhaustivo y recursión; funciones y métodos genéricos con inferencia, sustitución, caché y monomorfización por llamada; faltan traits genéricos de tipo |
| Análisis semántico | `src/semantica/gen_tipos.py` | `stage1/semantica.gen` | Parcial | Arena S-expr + firmas + Fase 2 (nombres, inferencia local, métodos/traits básicos y genéricos, structs/enums genéricos, enums/`match`, control de flujo básico, casts numéricos, `if` de expresión, arrays fijos, tuplas, `let` destructuring, patrones de struct, variantes de struct de enum y variantes anidadas de enum/Option/Result en `match`, diagnósticos); `paridad_semantica.py` 321/321; faltan traits genéricos de tipo, ownership, préstamos/NLL, closures y resto del lenguaje |
| Ownership / borrow checker / lifetimes | `src/semantica/gen_tipos.py` | — | Pendiente | Sin COPY/MOVE, préstamos, NLL ni retorno de referencias en Stage1 |
| CFG / dominancia | `src/ir/gen_cfg.py` | `stage1/gen_cfg.gen` | Portado | 6/6 corpus `tests/paridad_buffy/ir/cfg_*.ir` |
| IR | `src/ir/gen_ir.py` | `stage1/gen_ir.gen`, `stage1/casos_ir_ast/`, `stage1/paridad_ir.py` | Parcial | Fase inicial (subconjunto mínimo): consume el AST tipado `AST|...` emitido por `semantica.gen` desde `stage1/casos_ir_ast/` -> IR textual con paridad exacta en funciones libres (`i32`/`bool`/`void`), locales, asignaciones, llamadas, aritmética/comparaciones/operadores de bits, booleanos, `return`, `if`/`else`, `while`, `for` (`for i in a..b`), `break` y `continue`; `paridad_ir.py` valida también 3 casos `enlace_*` contra el oráculo Python y verifica el AST emitido: `TOTAL=15 FALLOS=0 LINEAS_IR=395`. Faltan structs, arrays, tuplas, enums/`match`, métodos, referencias, casts, floats, strings, closures y genéricos |
| SSA / phi | `src/ir/gen_ssa.py` | `stage1/gen_ssa.gen` | Portado | 17/17 corpus IR+SSA (6 cfg + 3 malo + 8 ssa) |
| Verificador de IR | `src/ir/gen_verificador.py` | `stage1/gen_verificador.gen` | Parcial | 130/130 ficheros (17 corpus + 100 extra + 10 efectos + 3 `pruebas_internas`); 78/78 códigos implementados, 76/78 ejercitados; `IR108`/`IR109` se activan con `verifica_con_efectos`; el resumen de efectos reconoce `call __rt_fs_leer`, `call __rt_fs_escribir`, `call __rt_fs_anexar` y `call __rt_fs_borrar` como IO (`IR108` en helpers de `leer_fichero`/`escribir_fichero`/`__rt_fs_anexar`/`__rt_fs_borrar` (casos `carga`/`guarda`/`anexa`/`borra`)); solo contrastan funciones presentes en ambos lados y los campos IO/entorno/panico/llamada_indirecta/GPU/memoria/panico_aritmetico/pureza (`panico_indice`, `bucle_while`, `escrituras` y `retorno_temprano` no se contrastan) |
| Sistema de efectos | `src/semantica/gen_efectos.py` | `stage1/gen_efectos.gen` | Parcial | 10/10 (3 corpus + 5 efectos + 2 `pruebas_internas`); faltan API JSON/CLI y cobertura completa |
| Optimizador de slots | `src/ir/gen_opt.py` | — | Pendiente | No portado |
| Optimizador SSA | `src/ir/gen_opt_ssa.py` | `stage1/gen_opt_ssa_base.gen` -> `stage1/gen_opt_ssa.gen` (generado) | Parcial | `TOTAL=20 FALLOS=0`, `NEGATIVAS=5/5` (15/15 corpus + contratos `viva`, `ir108_general`, `ir109_pura`, `liberar` y `vacio_ef`); API de corpus con efectos, `inline`, `max_vueltas`, `usar_ia`; con `.ef` (incluso vacío) valida la salida con el verificador embebido (`ver_verifica_con_efectos_pruebas`); la DCE con `.ef` reutiliza `ver_VefMapa`/`ver_vef_carga`/`ver_vef_cierra` y `panico_indice`/`bucle_while`/`escrituras` no se contrastan con IR108/IR109; `tiene_ef` distingue ausencia de `.ef` de `.ef` vacío; devuelve el primer diagnóstico como `ERROR|codigo|mensaje`; `paridad_opt.py` cubre `viva`, `viva_aridad`, `viva_sin_memoria`, `IR108` general de IO, `IR109` de pureza, `liberar` (`IR073` sin flag, salida exacta con flag e `IR108` de memoria) y `vacio_ef` |
| E-Graphs | `src/ir/mini_egraph.py` | embebido en `stage1/gen_opt_ssa_base.gen` | Parcial | Sin comparador independiente |
| Análisis de alias | `src/ir/gen_opt_ssa.py`, `gen_efectos.py` | alias SSA en `stage1/gen_opt_ssa_base.gen` | Parcial | Casos 15/15 (3 corpus + 7 extra + 5 efectos); sin API completa |
| Escape analysis | `src/semantica/gen_tipos.py` / runtime | — | Pendiente | No existe módulo separado en Python; la gestión de entornos/closure está en semántica/IR/backend |
| Backend C | `src/compiler/gen_c.py` | `stage1/gen_c.gen` (mínimo) | Parcial (mínimo) | `gc_c_de_ir` traduce funciones `i32`/`bool`/`void`, `const`/`boolconst`, `slot`/`store`/`load`, aritmética/comparaciones, llamadas, `if`/`else`, `while`, `for`, `break`/`continue` y `ret` a C11; sin structs, arrays, strings, floats, closures ni runtime/`__rt_*`; gcc es toolchain nativo |
| Compilador mínimo | `src/tools/gen_cli.py` + `src/compiler/gen_c.py` | `stage1/compilador.gen` | Parcial (21/108) | `semantica.gen` -> `gen_ir.gen` -> `gen_c.gen` -> C por stdout; objetivo con `argv(1)` como índice 1-based de `tests/programas/_indice.txt`; `stage1/objetivo_c.txt` versiona los 21 programas y `paridad_c.py` lo lee en solo lectura (`--objetivo`/`--jobs`, compilador reutilizado una vez); compila con gcc y ejecuta 21 programas del corpus (entre ellos `bucle_for.gen` rc=45, `bool_fn.gen` rc=1 y `bucle_while.gen` rc=10): `TOTAL=21 FALLOS=0 MARCADOR=21/108` |
| Backend LLVM | `src/compiler/gen_llvm.py`, `gen_llvm_pipeline.py` | — | Pendiente (crítico para paridad LLVM) | Sin `llvm_de_ir`/pipeline en Stage1 |
| Backend CUDA | `src/backends/cuda/gen_cuda.py` | — | Pendiente | Depende de IR/runtime; `nvcc` 13.4 disponible |
| Runtime | `src/ir/gen_stdlib_rt.py`, `src/runtime/gen_runtime.py` | — | Pendiente (crítico) | Plantillas C/LLVM de 4886 líneas sin portar; runtime distribuido ausente |
| Gestión de memoria | `src/semantica/gen_tipos.py`, `gen_stdlib_rt.py`, backends | — | Pendiente | Ownership en semántica; helpers `__rt_memoria_*` en efectos/verificador y validación con efectos del optimizador cuando `pruebas_internas` está activo; sin runtime ni backend |
| Closures | `src/semantica/gen_tipos.py`, `gen_ir.py`, backends | parser/efectos parciales | Pendiente | Sin lowering/backend en Stage1 |
| Concurrencia | `src/semantica/gen_tipos.py` (sintaxis `spawn`/`await`), runtime | parser reconoce sintaxis | Pendiente | No hay runtime, hilos, canales ni ejecución async |
| Sistema de errores | `src/diagnostico.py` y diagnósticos por fase | diagnósticos locales por port | Parcial | Faltan códigos/mensajes unificados (SYN/SEM/AST/IR/C/LLVM) y API JSON |
| Compilación incremental | `src/tools/gen_cli.py` (caché) | — | Pendiente | Sin caché ni manifiesto de artefactos |
| Gestión de dependencias | `src/tools/gen_pkg.py` | — | Pendiente | Solo existe en Python |
| CLI / build | `src/tools/gen_cli.py`, `genesis_build*.py` | — | Pendiente (crítico) | Stage1 se ejecuta hoy mediante `gen_cli.py` Python |
| Herramientas auxiliares | `ast_api`, LSP, MCP, repair, explica, format, agente | — | Pendiente/auxiliar | No bloquean el primer bootstrap; sí para autonomía total |

## Stage1 medido hoy

| Port | Fichero | Prueba | Resultado |
|---|---|---|---:|
| Lexer | `stage1/lexer.gen` | `paridad_lexer.py` | 108/108 |
| Parser | `stage1/parser.gen` | `paridad_parser.py` | Paridad S-expr (programa de control) |
| Semántica (arena/firmas) | `stage1/semantica.gen` | `paridad_firmas.py` | 175 FRS (diferencia 1 lambda hoisted) |
| Semántica Fase 2 (nombres/inferencia) | `stage1/semantica.gen` | `paridad_semantica.py` | **321/321** (109 positivos, 212 negativas) en subconjunto, incluidos métodos/traits básicos y genéricos, structs/enums genéricos, enums/`match`, control de flujo básico, `if` de expresión, casts numéricos, arrays fijos, tuplas con `let` destructuring, patrones de tupla/struct, variantes de struct de enum y variantes anidadas de enum/Option/Result en `match`, constantes globales `const`, funciones genéricas libres y métodos genéricos monomorfizados; emite AST tipado mínimo para `stage1/casos_ir_ast/` |
| IR | `stage1/gen_ir.gen` | `paridad_ir.py` | `TOTAL=15 FALLOS=0 LINEAS_IR=395`; consume el AST tipado emitido por `semantica.gen` y guardado en `stage1/casos_ir_ast/`; incluye `for` y 3 casos `enlace_*` |
| Backend C mínimo | `stage1/gen_c.gen` -> `stage1/compilador.gen` | `paridad_c.py` | `TOTAL=21 FALLOS=0 MARCADOR=21/108` (21 programas del corpus; p. ej. `bucle_for.gen` rc=45, `bool_fn.gen` rc=1, `bucle_while.gen` rc=10; stdout y rc iguales a Stage0) |
| Tipos compartidos | `stage1/gen_tipos_ir.gen` | `paridad_tipos_ir.py` | **63/63** |
| Efectos | `stage1/gen_efectos.gen` | `paridad_efectos.py` | 10/10 |
| CFG | `stage1/gen_cfg.gen` | `paridad_cfg.py` | 6/6 |
| SSA | `stage1/gen_ssa.gen` | `paridad_ssa.py` | 17/17 |
| Verificador | `stage1/gen_verificador.gen` | `paridad_verificador.py` | 130/130 |
| Pases SSA | `stage1/gen_pases_ssa.gen` | `paridad_pases.py` | 3/3 |
| Optimizador SSA | `stage1/gen_opt_ssa_base.gen` -> `stage1/gen_opt_ssa.gen` (generado) | `paridad_opt.py` | `TOTAL=20 FALLOS=0`, `NEGATIVAS=5/5` (15/15 corpus + 5 contratos) |
| Pipeline | `stage1/gen_pipeline.gen` | `paridad_pipeline.py` + `tests/paridad_buffy.py` | `paridad_pipeline` 21/21 con negativas 12/12 y cadena de 35 entradas (base=17, ef=18; incluye `pruebas_ef/viva.ssa`, `pruebas_ef/memoria_viva.ssa` y `pruebas_ef/liberar.ssa` con `pruebas_internas=true`; `memoria_viva` parte de un `.gen` real con `__rt_memoria_viva`/`__rt_memoria_liberar` y `.ssa` generada con `pruebas_internas=True`); `tests/paridad_buffy` 7/7 (pipeline 17 entradas base) |
| Generador pipeline | `stage1/genera_pipeline.gen` | `paridad_genera_pipeline.py` | 6/6 (deriva, determinismo y paridad de `gen_pipeline.gen` y `gen_opt_ssa.gen` completos, base sin modificar y restauracion de ambos artefactos) |

## Commits de fase

- `34256c9` — Stage1 Fases 3-5: verificador, optimizador SSA y pipeline unificado.
- `b957178` — Stage1 Fase 4/5: 5 casos extra del optimizador, regeneración del pipeline y README con hashes.
- `e20de39` — Stage1: tipos compartidos y documentación de migración.
- `cfc3bb6` — Stage1: poda del optimizador y pipeline.
- `91ff511` — `paridad_firmas.py` lee el corpus real desde `_indice.txt`.
- Los cambios posteriores del pipeline están en el árbol de trabajo, sin commit.

## Bloqueos exactos actuales

1. **Semántica incompleta**: `semantica.gen` ya cubre arena S-expr, firmas y
   Fase 2 parcial (nombres, inferencia local, structs genéricos y no genéricos, métodos
   concretos y traits básicos, enums no genéricos y `match` de sentencia,
   controles básicos, casts numéricos `as`, arrays de longitud fija, tuplas
   con `let` destructuring, patrones de tupla/struct y variantes anidadas de
   enum/Option/Result en `match`, constantes globales `const`, funciones
   genéricas libres y métodos genéricos monomorfizados, structs/enums genéricos;
   `paridad_semantica.py` 321/321). Faltan
   ownership/préstamos/lifetimes, traits genéricos de tipo,
   arrays abiertos en funciones/métodos, referencias y closures. Existe un
   AST tipado mínimo (`AST|...`) para el subconjunto actual de `gen_ir`; falta
   extenderlo al resto del lenguaje para portar `gen_ir` con fidelidad.
2. **IR parcial y backend C mínimo**: `stage1/gen_ir.gen` cubre ya un
   subconjunto mínimo con paridad 15/15 contra `src/ir/gen_ir.py`, con `for` y
   3 casos `enlace_*`, y conectado a `semantica.gen` mediante el AST tipado de
   `stage1/casos_ir_ast/`; faltan structs, arrays, tuplas, enums/`match`,
   métodos, referencias, casts, floats, strings, closures y genéricos. Hay un
   backend C mínimo (`stage1/gen_c.gen`) y un compilador mínimo
   (`stage1/compilador.gen`) que elige cualquier programa del corpus por índice
   de `tests/programas/_indice.txt` y ejecuta 21 programas del corpus de punta a
   punta con paridad Stage0 (`paridad_c.py`, `TOTAL=21 FALLOS=0 MARCADOR=21/108`; p. ej. `bucle_for.gen`, `bool_fn.gen` y `bucle_while.gen`); faltan cobertura completa, `gen_stdlib_rt.gen` y el pipeline
   nativo general.
3. **CLI de toolchain nativo**: un compilador Stage1 independiente necesita
   invocar `gcc`/`clang`; el runtime/std de GENESIS no tiene proceso/ejecución
   de herramientas (solo Python `subprocess`), y `std::fs` no ofrece listado de
   directorios para resolver módulos. Hay que añadir esa capacidad al language
   runtime antes de que Stage1 compile sin Python.
4. **Rutas portables**: los corpus se leen con rutas relativas a la raíz desde
   ficheros `_indice.txt`; faltan parámetros de ruta/CLI para una máquina limpia.
5. **Paridad parcial**: varios ports miden solo corpus (`10/10`, `6/6`, `17/17`)
   y no la API completa ni todos los casos negativos de las suites Python; hay
   que ampliar comparadores antes de marcar módulos como sustituidos.
6. **Bootstrap no iniciado**: no se ha compilado Stage1 con Stage1 ni generado
   Stage2/Stage3.
