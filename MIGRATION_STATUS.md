# Estado de la migración Python -> GENESIS

Fecha: 28/12/2026 · Rama: `buffy/p0-ssa-completa` · Último commit de fase: `b957178`

## Resumen ejecutivo

La migración **no está terminada**. El compilador principal sigue siendo
Python (Stage0). Existen ports Stage1 funcionales y medidos para parser/lexer
parcial, tipos compartidos, CFG, SSA, efectos parcial, verificador, pases SSA,
optimizador SSA parcial y un pipeline unificado de esos módulos. **No existe
todavía un compilador Stage1 que traduzca un `.gen` completo a C/LLVM, genere
un ejecutable y se compile a sí mismo.**

Regla de lectura: "Portado" significa paridad medida contra Python; "Parcial"
significa subconjunto/corpus; "Pendiente" significa sin implementación GENESIS.

## Matriz por componente solicitado

| Componente | Python de referencia | GENESIS Stage1 | Estado | Evidencia / bloqueo |
|---|---|---|---|---|
| Lexer | `src/parser/gen_parser.py` | `stage1/lexer.gen`, tokenizador en `parser.gen` | Parcial | 108/108 ficheros; unificar lexer/parser y cubrir todos los tokens/errores |
| Parser | `src/parser/gen_parser.py` | `stage1/parser.gen`, `stage1/semantica.gen` | Parcial | AST S-expr exacto en programa de control; faltan corpus completo, spans, JSON, módulos/`use` |
| AST | `src/parser/gen_parser.py` | S-expr (`parser.gen`) | Parcial | Sin `Nodo` con spans ni serialización JSON equivalentes |
| Resolución de nombres | `src/semantica/gen_tipos.py` | `stage1/semantica.gen` (arena + firmas) | Parcial | Solo declara firmas/árbol; sin resolución de variables/campos/métodos |
| Sistema de módulos | `src/parser/gen_parser.py`, `src/tools/gen_pkg.py` | — | Pendiente | Falta cargar `use`, ciclos, manifiesto y rutas |
| Sistema de tipos / inferencia | `src/semantica/gen_tipos.py`, `gen_tipos_ir.py` | `stage1/gen_tipos_ir.gen`; semántica parcial | Parcial | Tipos compartidos 63/63; falta comprobación/inferencia estricta completa |
| Genéricos / traits / monomorfización | `src/semantica/gen_tipos.py` | parser reconoce sintaxis; efectos parcial | Pendiente | No hay semántica ni sustitución/monomorfización en Stage1 |
| Análisis semántico | `src/semantica/gen_tipos.py` | `stage1/semantica.gen` | Parcial mínimo | Solo arena S-expr + firmas; falta todo el análisis |
| Ownership / borrow checker / lifetimes | `src/semantica/gen_tipos.py` | — | Pendiente | Sin COPY/MOVE, préstamos, NLL ni retorno de referencias en Stage1 |
| CFG / dominancia | `src/ir/gen_cfg.py` | `stage1/gen_cfg.gen` | Portado | 6/6 corpus `tests/paridad_buffy/ir/cfg_*.ir` |
| IR | `src/ir/gen_ir.py` | — | Pendiente (crítico) | 3153 líneas; sin bajada AST->IR no hay cadena completa |
| SSA / phi | `src/ir/gen_ssa.py` | `stage1/gen_ssa.gen` | Portado | 14/14 corpus IR+SSA |
| Verificador de IR | `src/ir/gen_verificador.py` | `stage1/gen_verificador.gen` | Parcial | 117/117 ficheros; 76/78 códigos; falta conectar IR108/IR109 con efectos |
| Sistema de efectos | `src/semantica/gen_efectos.py` | `stage1/gen_efectos.gen` | Parcial | 3/3 corpus; faltan API JSON/CLI y cobertura completa |
| Optimizador de slots | `src/ir/gen_opt.py` | — | Pendiente | No portado |
| Optimizador SSA | `src/ir/gen_opt_ssa.py` | `stage1/gen_opt_ssa.gen` | Parcial | 8/8 casos (3 corpus `opt_*.ssa` + 5 extra en `stage1/casos_opt/`); faltan API completa y verificación con efectos |
| E-Graphs | `src/ir/mini_egraph.py` | embebido en `gen_opt_ssa.gen` | Parcial | Sin comparador independiente |
| Análisis de alias | `src/ir/gen_opt_ssa.py`, `gen_efectos.py` | alias SSA en `gen_opt_ssa.gen` | Parcial | Casos 8/8 (3 corpus + 5 extra); sin API completa |
| Escape analysis | `src/semantica/gen_tipos.py` / runtime | — | Pendiente | No existe módulo separado en Python; la gestión de entornos/closure está en semántica/IR/backend |
| Backend C | `src/compiler/gen_c.py` | — | Pendiente (crítico) | Sin generador C; gcc es toolchain nativo |
| Backend LLVM | `src/compiler/gen_llvm.py`, `gen_llvm_pipeline.py` | — | Pendiente (crítico para paridad LLVM) | Sin `llvm_de_ir`/pipeline en Stage1 |
| Backend CUDA | `src/backends/cuda/gen_cuda.py` | — | Pendiente | Depende de IR/runtime; `nvcc` 13.4 disponible |
| Runtime | `src/ir/gen_stdlib_rt.py`, `src/runtime/gen_runtime.py` | — | Pendiente (crítico) | Plantillas C/LLVM de 4886 líneas sin portar; runtime distribuido ausente |
| Gestión de memoria | `src/semantica/gen_tipos.py`, `gen_stdlib_rt.py`, backends | — | Pendiente | Ownership en semántica y helpers `__rt_memoria_*` sin portar |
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
| Tipos compartidos | `stage1/gen_tipos_ir.gen` | `paridad_tipos_ir.py` | **63/63** |
| Efectos | `stage1/gen_efectos.gen` | `paridad_efectos.py` | 3/3 |
| CFG | `stage1/gen_cfg.gen` | `paridad_cfg.py` | 6/6 |
| SSA | `stage1/gen_ssa.gen` | `paridad_ssa.py` | 14/14 |
| Verificador | `stage1/gen_verificador.gen` | `paridad_verificador.py` | 117/117 |
| Pases SSA | `stage1/gen_pases_ssa.gen` | `paridad_pases.py` | 3/3 |
| Optimizador SSA | `stage1/gen_opt_ssa.gen` | `paridad_opt.py` | 8/8 (3 corpus + 5 extra) |
| Pipeline | `stage1/gen_pipeline.gen` | `paridad_pipeline.py` + `tests/paridad_buffy.py` | 7/7; negativas 7/7; `optimizador=8` |

## Commits de fase

- `34256c9` — Stage1 Fases 3-5: verificador, optimizador SSA y pipeline unificado.
- `b957178` — Stage1 Fase 4/5: 5 casos extra del optimizador (8/8), regeneración del pipeline y README con hashes actuales.
- Pendiente de commit al cerrar este hito: `stage1/gen_tipos_ir.gen` y
  `stage1/paridad_tipos_ir.py` (paridad 63/63) más documentación de migración.

## Bloqueos exactos actuales

1. **Semántica ausente**: `semantica.gen` no comprueba tipos, nombres,
   ownership/préstamos/lifetimes, genéricos/traits ni monomorfización. Sin
   AST tipado, `gen_ir` no puede portarse con fidelidad.
2. **IR y backend C ausentes**: no hay `gen_ir.gen`, `gen_c.gen` ni
   `gen_stdlib_rt.gen`. Stage1 no puede hoy compilar ningún `.gen` completo a
   ejecutable.
3. **CLI de toolchain nativo**: un compilador Stage1 independiente necesita
   invocar `gcc`/`clang`; el runtime/std de GENESIS no tiene proceso/ejecución
   de herramientas (solo Python `subprocess`), y `std::fs` no ofrece listado de
   directorios para resolver módulos. Hay que añadir esa capacidad al language
   runtime antes de que Stage1 compile sin Python.
4. **Rutas fijas**: los ports que leen corpus usan `G:/GENESIS/...` en texto
   `.gen`; deben recibir rutas por argumento/API o un mecanismo de fichero
   portable para una máquina limpia.
5. **Paridad parcial**: varios ports miden solo corpus (`3/3`, `6/6`, `14/14`)
   y no la API completa ni todos los casos negativos de las suites Python; hay
   que ampliar comparadores antes de marcar módulos como sustituidos.
6. **Bootstrap no iniciado**: no se ha compilado Stage1 con Stage1 ni generado
   Stage2/Stage3.
