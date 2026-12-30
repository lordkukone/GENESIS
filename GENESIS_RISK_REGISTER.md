# GENESIS_RISK_REGISTER.md

Registro de riesgos de la misión Stage1 actualizado el 30/12/2026. Complementa `docs/GENESIS_RISK_REGISTER.md`; no repite riesgos históricos de modelos o hardware sin evidencia nueva.

| ID | Riesgo | Impacto | Evidencia actual | Mitigación | Responsable |
|---|---|---|---|---|---|
| ST1-R1 | Confundir Stage0 con Stage1 | Alto | Stage0 tenía 32/32 suites verdes en la medición histórica del 29/12/2026; Stage1 ya compila y ejecuta 21 programas (`bucle_for.gen`, `bool_fn.gen`, `bucle_while.gen`) por `semantica -> AST -> IR -> C -> gcc` con paridad Stage0 (`stage1/paridad_c.py`), pero su marcador es solo 21/108 (`MARCADOR_STAGE1.md`) y no cubre el corpus | Matriz separada Stage0/Stage1/integración/validación en `GENESIS_STATUS.md`; no declarar portado lo que solo existe en Python | Buffy |
| ST1-R2 | FRS mal interpretado | Alto | El fallo “esperadas=0” no se reproduce; el resultado real es FRS=175, esperadas=176, diferencia `doble`, RC=0 | Mantener el contrato de `paridad_firmas.py`; registrar comando, salida y hash; no relajar comparaciones | Agente 1 / Buffy |
| ST1-R3 | Semántica Stage1 incompleta | Alto | `paridad_semantica.py` 321/321 (109 positivos, 212 negativas) cubre un subconjunto: faltan arrays abiertos, traits genéricos de tipo, referencias, ownership, préstamos/NLL, lifetimes y closures | Incrementos con positivos/negativos y paridad Python; contrato de AST tipada antes de IR | Agente 1 |
| ST1-R4 | El parser emite nodos que la semántica rechaza | Medio | Ya están portados `as`, `if` de expresión, destructuring y llamadas a métodos; quedan nodos de la referencia pendientes de portar a la semántica Stage1 | Matriz de cobertura diferencial desde `tests/programas`; probar cada nodo del parser S-expr contra Python | Agente 1 |
| ST1-R5 | `gen_ir` Stage1 parcial bloquea el compilador | Alto | Existe bajada AST → IR mínima (`stage1/gen_ir.gen`) conectada a `semantica.gen` por AST tipado (`stage1/casos_ir_ast/`), con `for` y 3 casos `enlace_*` (`paridad_ir.py` 15/15, 395 líneas IR); faltan structs, arrays, tuplas, enums/`match`, métodos, referencias, casts, floats, strings, closures y genéricos, y las paridades de CFG/SSA/optimizador usan IR textual | Extender el AST tipado y `gen_ir.gen` por subconjuntos con paridad Python | Agente 2 |
| ST1-R6 | Backends sin ejecución real | Alto | Solo hay backend C mínimo (`stage1/gen_c.gen` + `stage1/compilador.gen`, objetivo por índice) y 21/108 programas del corpus ejecutados (`bucle_for.gen` rc=45, `bool_fn.gen` rc=1, `bucle_while.gen` rc=10); no hay backend LLVM/GPU Stage1 ni cobertura general; los de Stage0 no cuentan como portados | Ampliar el corte vertical `.gen` → IR → C → `gcc` → ejecución por programas del corpus antes de ampliar cobertura | Agente 3 |
| ST1-R7 | Runtime/ABI inexistente en Stage1 | Alto | No hay `__rt_*` Stage1 ni runtime propio | Empezar con runtime mínimo y ABI documentada; compartir contrato con backend C | Agente 4 |
| ST1-R8 | CLI, módulos y rutas dependientes de Python/Windows | Alto | Stage1 lee corpus por `_indice.txt` y rutas relativas a la raíz; CLI y módulos son Stage0 | Definir CLI/resolución de módulos Stage1 y probar rutas relativas, ciclos y entorno limpio | Agente 5 |
| ST1-R9 | Árbol de trabajo con cambios previos sin confirmar | Alto | Decenas de ficheros modificados y varios sin rastrear; trabajo de sesiones previas mezclado en `semantica.gen` y otros módulos | No hacer commits con trabajo ajeno; separar cambios por agente y revisar diffs antes de confirmar; mantener `git diff --check` | Buffy |
| ST1-R10 | Bootstrap lejano o declarado antes de tiempo | Alto | No existe Stage1 completo; menos aún Stage2/Stage3 | No iniciar Fase 2 hasta corte vertical y paridades críticas; medir Stage2/Stage3 con criterios explícitos | Buffy |
| ST1-R11 | Seguridad no demostrada | Alto | Stage0 tiene pruebas de memoria/referencias; Stage1 no tiene ownership, préstamos ni lifetimes | Portar checker y añadir pruebas negativas, fuzzing y Z3 donde aporte garantías; no declarar memory-safe sin evidencia | Agente 1 / Agente 5 |
| ST1-R12 | Documentación desactualizada o cifras inventadas | Medio | Varios documentos usan fechas y conteos históricos; el estado real cambia por sesión | Actualizar hashes y conteos solo tras ejecutar; enlazar evidencia y separar histórico de vigente | Buffy |
| ST1-R13 | Dependencia de hardware para validar GPU/matmul | Medio | `correr_matmul.py` pasó 13/13 en esta máquina, pero no hay garantía en otras máquinas | Marcar suite GPU como opcional fuera del hardware de referencia; registrar hardware y no extrapolar cifras | Agente 3 |
| ST1-R14 | Fugas de secretos o rutas personales al documentar/publicar | Alto | El registro histórico menciona tokens en texto claro y hay rutas absolutas de Windows en documentos | No copiar secretos; revisar antes de publicar; usar rutas relativas y variables de entorno | Agente 5 / Buffy |

## Reglas de control

- Un riesgo Alto no se cierra por documentación; se cierra con prueba ejecutada o criterio de aceptación medido.
- Todo cambio debe añadir o actualizar pruebas positivas y negativas cuando corresponda.
- No se acepta una implementación simulada como funcionalidad terminada.
- Los commits, cuando se autoricen, deben ser atómicos y no mezclar trabajo de varios agentes.
