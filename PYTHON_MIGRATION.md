# Migración Python -> GENESIS

Fecha: 28/12/2026 · Rama: `buffy/p0-ssa-completa` · Base medida: `34256c9`

Este documento es el inventario y la matriz de migración real. No declara
migrado nada que no tenga implementación en `stage1/*.gen` y una comparación
ejecutada contra la referencia Python. El estado vivo está en
`MIGRATION_STATUS.md` y los bloqueos en `BOOTSTRAP.md`.

## 1. Inventario Python

- `src/`: **48 ficheros `.py`, 30.163 líneas**.
- `tests/`: 33 scripts `correr_*.py` (runner `correr_suites.py` + 32 suites).
- `stage1/`: 12 ficheros `.gen` (10 ports + `genera_pipeline.gen` y `gen_pipeline.gen`) y
  13 comparadores `paridad_*.py`.
- Herramientas auxiliares en raíz (`probe_*.py`): no son del compilador.
- Dependencias Python de terceros: **ninguna**. Solo biblioteca estándar de
  Python 3.12.9 y módulos locales de `src/`.
- Dependencias nativas externas: `gcc` 16.2.0 (MSYS2), `clang`/LLVM 23.1.7
  (el pipeline lo busca con `GENESIS_CLANG` o en `PATH`), CUDA `nvcc` 13.4 y SDK de Vulkan/compilador C++ para los backends
  gráficos. No hay paquetes pip ni servicios externos.

### 1.1 Matriz Python -> GENESIS (todos los módulos de `src/`)

Leyenda de estado: **Portado** = paridad medida contra Python; **Parcial** =
port cubre un corpus/subconjunto medido y declara límites; **Pendiente** = no
existe implementación GENESIS funcional; **Auxiliar** = herramienta o backend
fuera del camino mínimo de auto-hospedaje.

| Módulo Python | Líneas | Función principal | Sustituto GENESIS | Estado medido |
|---|---:|---|---|---|
| `src/parser/gen_parser.py` | 1423 | lexer, parser, AST `Nodo`, `parsear`, `parsear_archivo`, módulos locales | `stage1/lexer.gen`, `stage1/parser.gen`, `stage1/cargador_modulos.gen`, parte parser de `stage1/semantica.gen` | Parcial: lexer 108/108; AST S-expr exacto en un programa; cargador de módulos 7/7 (`paridad_modulos.py`, Fase 1: rutas, ciclos, diamantes); faltan spans/JSON, integración de módulos en el parser y corpus completo |
| `src/parser/gen_verificador_ast.py` | 269 | `verificar_ast`, validación de nodos/atributos/spans/ciclos/JSON | — | Pendiente |
| `src/semantica/gen_tipos.py` | 6289 | `analiza`, tipos, inferencia, genéricos, traits, monomorfización, ownership, préstamos/NLL, COPY/MOVE | `stage1/semantica.gen` (arena/firmas + Fase 2 parcial) | Parcial: `paridad_semantica.py` 321/321 (109 positivos, 212 negativas) en funciones libres, locales, structs y structs genéricos, campos, métodos concretos y genéricos en impl/traits, traits básicos y métodos genéricos de traits, enums genéricos y no genéricos, `Option`/`Result` básicos, `match` de sentencia, control (`if`/`while`/`for`, `if` de expresión, `break`/`continue`, `assert`/`panic`), casts numéricos `as`, arrays de longitud fija, tuplas con `let` destructuring, patrones de tupla/struct, variantes de struct de enum y variantes anidadas de enum/Option/Result en `match`, constantes globales `const`, funciones genéricas libres y métodos genéricos monomorfizados; emite AST tipado mínimo `AST|...` para el subconjunto de `stage1/casos_ir_ast/`; faltan arrays abiertos en funciones/métodos, traits genéricos de tipo, referencias, ownership, préstamos/NLL y closures |
| `src/semantica/gen_efectos.py` | 632 | `analiza_efectos`, pureza/IO/entorno/pánico/GPU/alias/bucles | `stage1/gen_efectos.gen` | Parcial: 10/10 (3 corpus + 5 efectos + 2 `pruebas_internas`); falta API JSON/CLI y cobertura completa |
| `src/ir/gen_tipos_ir.py` | 341 | tipos canónicos compartidos, nombres IR/mangle, arrays IR, mapas C/LLVM, helpers i32 | `stage1/gen_tipos_ir.gen` | **Portado**: paridad exacta 63/63 líneas en vectores de tipos, arrays, mapas C/LLVM e i32; representación textual adaptada |
| `src/tipos/gen_tipos_comun.py` | 7 | reexportación compatible de `gen_tipos_ir` | `stage1/gen_tipos_ir.gen` | Cubierto por el port de tipos compartidos |
| `src/ir/gen_cfg.py` | 209 | CFG, dominadores, `idom`, fronteras, árbol dominador | `stage1/gen_cfg.gen` | **Portado**: 6/6 corpus `ir/cfg_*.ir` |
| `src/ir/gen_ssa.py` | 422 | SSA Cytron, `phi`, preheader, valores `fn`/agregados | `stage1/gen_ssa.gen` | **Portado**: 17/17 corpus IR+SSA (6 cfg + 3 malo + 8 ssa) |
| `src/ir/gen_verificador.py` | 1507 | `analizar_ir`, `verificar_ir`, `exige_ir_valida`, diagnósticos IR001..IR117 | `stage1/gen_verificador.gen` | Parcial: 130/130 (17 corpus + 100 extra + 10 efectos + 3 `pruebas_internas`); 78/78 códigos implementados, 76/78 ejercitados; `IR108`/`IR109` se activan con `verifica_con_efectos`; el resumen de efectos reconoce `call __rt_fs_leer`, `call __rt_fs_escribir`, `call __rt_fs_anexar` y `call __rt_fs_borrar` como IO (`IR108` en helpers de `leer_fichero`/`escribir_fichero`/`__rt_fs_anexar`/`__rt_fs_borrar`) y contrastan solo funciones presentes en ambos lados y los campos IO/entorno/panico/llamada_indirecta/GPU/memoria/panico_aritmetico/pureza (`panico_indice`, `bucle_while`, `escrituras` y `retorno_temprano` no se contrastan); `pruebas_internas` habilita `__rt_memoria_*` |
| `src/ir/gen_pases_ssa.py` | 668 | SCCP, CSE/GVN dominador, `resumen_ssa` | `stage1/gen_pases_ssa.gen` | **Portado**: 3/3 corpus `ssa/pass_*.ssa` |
| `src/ir/gen_opt.py` | 302 | optimizador sobre IR de slots, DCE con efectos, copias | — | Pendiente |
| `src/ir/gen_opt_ssa.py` | 1000 | plegado, alias/phi, DCE, inlining, e-graph, `optimiza_ssa` con IA/efectos | `stage1/gen_opt_ssa_base.gen` -> `stage1/gen_opt_ssa.gen` (generado) | **Parcial (corpus)**: `TOTAL=20 FALLOS=0`, `NEGATIVAS=5/5` (15/15 corpus + contratos `viva`, `ir108_general`, `ir109_pura`, `liberar` y `vacio_ef`); `optimiza_ssa` con `efectos`/`inline`/`max_vueltas`/`usar_ia` en corpus; con `.ef` (incluso vacío) valida la salida con el verificador embebido (`ver_verifica_con_efectos_pruebas`); la DCE con `.ef` reutiliza `ver_VefMapa`/`ver_vef_carga`/`ver_vef_cierra` del verificador y `panico_indice`/`bucle_while`/`escrituras` no se contrastan con IR108/IR109; `tiene_ef` distingue `.ef` vacío de ausente (con `.ef` vacío valida como `efectos={}` en Python; sin `.ef` no valida, como `efectos=None`); casos `viva`, `viva_aridad`, `viva_sin_memoria`, `ir108_general`, `ir109_pura`, `liberar` y `liberar_sin_memoria` comparan salida exacta con flag o primer diagnóstico exacto de Python (la API devuelve un solo error); el pipeline propaga `pruebas_internas` e incluye `pruebas_ef/viva.ssa`, `pruebas_ef/memoria_viva.ssa` (caso real con `__rt_memoria_viva`/`__rt_memoria_liberar`, SSA generada con `pruebas_internas=True`) y `pruebas_ef/liberar.ssa` |
| `src/ir/gen_ir.py` | 3216 | bajada AST tipado -> IR textual, closures, agregados, referencias, genéricos | `stage1/gen_ir.gen` (subconjunto mínimo) | Parcial: consume el AST tipado mínimo `AST|...` que emite `stage1/semantica.gen` y se guarda en `stage1/casos_ir_ast/`; `paridad_ir.py` 15/15 (`TOTAL=15 FALLOS=0 LINEAS_IR=395`) en funciones libres con parámetros/retorno `i32`, `bool` o `void`, locales, asignaciones, llamadas, aritmética/comparaciones/operadores de bits, booleanos, `return`, `if`/`else`, `while`, `for` (`for i in a..b`), `break` y `continue`, más 3 casos `enlace_*` contra el oráculo Python; faltan structs, arrays, tuplas, enums/`match`, métodos, referencias, casts, floats, strings, closures y genéricos |
| `src/ir/gen_gpu_ir.py` | 195 | descriptores `gpu_map`/`gpu_matmul`/`gpu_nop` | — | Pendiente |
| `src/ir/gen_stdlib_rt.py` | 4886 | plantillas/runtime C-LLVM de `std` y helpers de memoria | — | Pendiente (bloqueo crítico para ejecutables) |
| `src/ir/gen_mlir.py` | 334 | emisor MLIR escalar | — | Pendiente |
| `src/ir/gen_ia_loop.py` | 245 | bucle IA verificado y `aplica_ia_ssa` | lógica embebida en `stage1/gen_opt_ssa_base.gen` | Parcial, sin comparador propio |
| `src/ir/ia_verificada.py` | 158 | reglas IA verificadas | reglas embebidas en `stage1/gen_opt_ssa_base.gen` | Parcial, sin comparador propio |
| `src/ir/mini_egraph.py` | 143 | mini e-graph | simplificación embebida en `stage1/gen_opt_ssa_base.gen` | Parcial, sin comparador propio |
| `src/ir/mini_superoptimizador.py` | 77 | prototipo aislado | — | Auxiliar, pendiente |
| `src/ir/stoke_mini.py` | 77 | prototipo aislado | — | Auxiliar, pendiente |
| `src/compiler/gen_c.py` | 889 | backend C y compilación con gcc | `stage1/gen_c.gen` (mínimo) + `stage1/compilador.gen` | Parcial (mínimo): traduce funciones `i32`/`bool`/`void`/`f32`/`f64`, `const`/`fconst`/`boolconst`, `slot`/`store`/`load`, aritmética/comparaciones (incluye `~`, `!=` y `fcmp_*`), llamadas, `if`/`else`, `while`, `for`, `break`/`continue` y `ret` a C11; `compilador.gen` elige el objetivo por índice 1-based de `tests/programas/_indice.txt`; `paridad_c.py` compila con gcc y ejecuta 21 programas del corpus (entre ellos `bucle_for.gen` rc=45, `bool_fn.gen` rc=1 y `bucle_while.gen` rc=10) con paridad Stage0 (`TOTAL=21 FALLOS=0 MARCADOR=21/108`); sin structs, arrays, strings, closures ni runtime/`__rt_*` |
| `src/compiler/gen_llvm.py` | 1343 | backend LLVM IR textual | — | Pendiente (bloqueo crítico para paridad LLVM) |
| `src/compiler/gen_llvm_pipeline.py` | 333 | pipeline LLVM, optimización textual, clang/LTO/PGO | — | Pendiente |
| `src/compiler/genesis_build.py` | 123 | build de proyecto, CUDA y ejecutables | — | Pendiente |
| `src/compiler/genesis_build_sm75.py` | 107 | variante de build SM75 | — | Auxiliar, pendiente |
| `src/diagnostico.py` | 225 | diagnósticos uniformes y orquestación frontend/backend | diagnósticos locales en cada port | Parcial (mensajes por módulo; falta módulo unificado) |
| `src/runtime/gen_runtime.py` | 103 | reparto remoto con WinRM y rutas locales | — | Auxiliar/distribuido, pendiente |
| `src/ast_api.py` | 304 | lectura/edición/renombrado/JSON del AST | — | Pendiente |
| `src/tools/gen_cli.py` | 682 | CLI `build/run/check/emit/fmt/lsp/...`, caché y perfil | — | Pendiente (bloqueo crítico para Stage1 independiente) |
| `src/tools/gen_agente.py` | 657 | agente programador con pruebas | — | Auxiliar, pendiente |
| `src/tools/gen_lsp.py` | 514 | servidor LSP | — | Auxiliar, pendiente |
| `src/tools/gen_mcp.py` | 410 | servidor MCP | — | Auxiliar, pendiente |
| `src/tools/gen_repair.py` | 341 | reparación y refactorización | — | Auxiliar, pendiente |
| `src/tools/gen_explica.py` | 140 | explicaciones de diagnósticos | — | Auxiliar, pendiente |
| `src/tools/gen_pkg.py` | 95 | manifiesto y dependencias locales | — | Pendiente (migración de gestión de dependencias) |
| `src/tools/gen_format.py` | 91 | formateador | — | Auxiliar, pendiente |
| `src/backends/cuda/gen_cuda.py` | 420 | generación CUDA desde AST/IR | — | Pendiente (requiere IR/runtime) |
| `src/backends/cuda/gen_multigpu.py` | 109 | descriptor multigpu | — | Auxiliar, pendiente |
| `src/backends/dx11/gen_dx11.py` | 102 | backend DirectX 11 | — | Auxiliar gráfico, pendiente |
| `src/backends/dx12/gen_dx12.py` | 151 | backend DirectX 12 | — | Auxiliar gráfico, pendiente |
| `src/backends/gpu_desc.py` | 58 | descriptor GPU desde fuente | — | Auxiliar, pendiente |
| `src/backends/opencl/gen_opencl.py` | 103 | backend OpenCL | — | Auxiliar gráfico, pendiente |
| `src/backends/physx/gen_physx.py` | 92 | backend PhysX | — | Auxiliar gráfico, pendiente |
| `src/backends/vulkan/build_vulkan.py` | 91 | compilación SDK/shaders Vulkan | — | Auxiliar gráfico, pendiente |
| `src/backends/vulkan/gen_vulkan.py` | 166 | backend Vulkan | — | Auxiliar gráfico, pendiente |
| `src/backends/webgl/gen_webgl.py` | 92 | backend WebGL2 | — | Auxiliar gráfico, pendiente |
| `src/backends/webgl/gen_webgl1.py` | 79 | backend WebGL1 | — | Auxiliar gráfico, pendiente |

### 1.2 Funciones y clases relevantes por módulo

La tabla anterior identifica el punto de entrada público de cada módulo. El
detalle de funciones/CLASES internas se conserva en el propio código Python,
que sigue siendo la referencia mientras exista. Los hitos de paridad de Stage1
están en `stage1/README_STAGE1.md` y `docs/CONTRATO_MIGRACION_BUFFY.md`.

## 2. Dependencias externas

### Python (hoy)

Solo biblioteca estándar: `os`, `sys`, `re`, `json`, `tempfile`, `subprocess`,
`shutil`, `struct`, `time`, `math`, `copy`, `urllib.request`, `random`,
`itertools`, `hashlib`, `difflib`, `argparse`, `collections`.

No hay `pip install`, `requirements.txt` ni paquetes de terceros. El coste de
dependencia es el intérprete Python y los scripts locales que importan `src/`.

### Nativas (permitidas como toolchain explícito)

`gcc`/`clang` (y `lld` para LTO), `nvcc`/CUDA Toolkit, SDK Vulkan y compilador
C++ para los backends gráficos. `opt`, `llc`, `llvm-as`, `mlir-opt` no están
disponibles en este entorno; el pipeline LLVM usa `clang` y su optimizador
textual propio. `clang` existe en LLVM pero no está en el `PATH` de Git Bash;
`gen_llvm_pipeline.herramientas()` lo localiza.

## 3. Dependencias circulares detectadas

- `gen_opt_ssa` importa `gen_pases_ssa`, `gen_opt` y, de forma diferida,
  `gen_ia_loop`, `mini_egraph`, `gen_verificador` y `gen_efectos`.
- `gen_ia_loop` verifica reglas compilando con `gen_parser -> gen_tipos ->
  gen_efectos -> gen_ir -> gen_ssa -> gen_verificador`; por eso `gen_opt_ssa`
  no puede exigir el verificador en tiempo de importación.
- `gen_c`, `gen_llvm` y `gen_verificador` comparten `gen_tipos_ir`,
  `gen_stdlib_rt` y `gen_gpu_ir`; `gen_ir` importa `gen_tipos` y
  `gen_stdlib_rt`, y llama a `gen_gpu_ir` de forma diferida.
- `diagnostico` importa todos los módulos de forma diferida; `gen_cli` y
  `gen_lsp`/`gen_mcp`/`gen_repair` también hacen imports diferidos.
- En Stage1 se rompe el ciclo por interfaces de texto: cada port recibe texto
  IR/SSA/S-expr y no importa módulos. La integración de `gen_tipos_ir.gen`
  debe mantener esa propiedad.

## 4. Orden topológico de migración

0. **Base ya disponible**: lexer/parser, `gen_tipos_ir` (nuevo port 63/63),
   `gen_cfg`, `gen_verificador_ast` (pendiente), `diagnostico`.
1. **Semántica/tipos** (`gen_tipos.py`): separar en (a) resolución de nombres
   y firmas (base en `semantica.gen`), (b) comprobación/inferencia de tipos y
   genéricos/traits/monomorfización, (c) ownership/préstamos/NLL/COPY-MOVE y
   closures. Es el mayor bloqueo.
2. **Efectos** (`gen_efectos.py`): ampliar el port actual al AST tipado y a
   toda la API JSON/CLI, con comparador contra Python.
3. **IR y optimizador de slots** (`gen_ir.py`, `gen_opt.py`, `gen_gpu_ir.py`):
   bajar el AST tipado a la IR textual que ya consumen los ports SSA.
4. **SSA/verificador/pases/optimizador**: ya portados en corpus; conectar
   `gen_tipos_ir.gen`, efectos, `gen_opt.gen` y verificación con efectos.
5. **Backend C + runtime** (`gen_stdlib_rt.py`, `gen_c.py`): existe un backend C
   mínimo (`stage1/gen_c.gen`) y un compilador mínimo (`stage1/compilador.gen`)
   que elige el objetivo por índice de `tests/programas/_indice.txt` y ya genera
   y ejecuta 21 programas del corpus (p. ej. `bucle_for.gen`, `bool_fn.gen` y
   `bucle_while.gen`) con gcc (`paridad_c.py`, 21/108); falta ampliar cobertura, runtime/std y después LLVM
   (`gen_llvm.py`, `gen_llvm_pipeline.py`), MLIR y CUDA.
6. **CLI, build, paquetes y herramientas** (`gen_cli.py`, `genesis_build*.py`,
   `gen_pkg.py`, `ast_api.py`, formateador/LSP/MCP/agente/repair): herramientas
   auxiliares; el CLI mínimo para bootstrap es obligatorio.
7. **Bootstrap**: Stage1 compila sus propios `.gen`; Stage2 se reconstruye;
   Stage3 comprueba hashes y equivalencia. Ver `BOOTSTRAP.md`.

## 5. Criterio de sustitución

Un módulo Python solo se marca sustituido cuando el port GENESIS coincide con
él en las pruebas de regresión permanentes y en los casos negativos. Los
comparadores de Stage1 ya miden: lexer 108/108, parser (programa de control),
efectos 10/10, CFG 6/6, SSA 17/17, verificador 130/130, pases 3/3, optimizador
20/20 + 5 negativas (`TOTAL=20 FALLOS=0`, `NEGATIVAS=5/5`), semántica 321/321,
pipeline 21/21 con 12/12 negativas (`tests/paridad_buffy` 7/7 y generador 6/6)
y tipos compartidos 63/63.
