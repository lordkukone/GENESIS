# GENESIS_ROADMAP.md

> **Nota de estado (01/01/2027):** Stage1 marcador **75/108 válidos + 23/23 rechazos = 98/108** (`MARCADOR_STAGE1.md`); la auditoría de abajo es histórica del 29/12/2026 y no el estado actual. El Bloque 0 (portabilidad POSIX, toolchain por PATH/env, lista blanca del agente, LICENSE Apache-2.0, CI Windows/Linux) está aplicado en el árbol; el CI de GitHub Actions quedó en verde en Linux y Windows sobre el commit `9b2d947` (31/32 suites en verde y `correr_matmul.py` omitida sin GPU). Ver `README.md`.

Plan de ejecución basado en la auditoría del 29/12/2026. El estado detallado está en `GENESIS_STATUS.md`; el catálogo completo de diseño existente sigue en `docs/GENESIS_ROADMAP.md`, `ROADMAP.md` y `ARCHITECTURE.md`. Este documento prioriza lo que falta para que Stage1 sea un compilador real y autónomo.

## Principio de avance

Cada incremento debe tener: cambio acotado, prueba positiva, prueba negativa, paridad o criterio de aceptación medido, documentación y actualización de hashes cuando aplique. No se declara una fase terminada sin ejecución real.

## Fase 0 — Auditoría y congelación

Estado: **completada en esta sesión**.

- Rama y commit identificados: `buffy/p0-ssa-completa`, `91ff511`.
- Suites Stage0 en la auditoría histórica del 29/12/2026: 32/32 verdes, 0 fallos, 0 omisiones.
- Paridades Stage1: 13/13 verdes y `tests/paridad_buffy.py` 7/7.
- FRS resuelto: `FRS=175`, esperadas=176, diferencia permitida `doble`, RC=0.
- Documentos creados: `GENESIS_STATUS.md`, `GENESIS_ROADMAP.md`, `GENESIS_RISK_REGISTER.md`.
- Trabajo sin confirmar registrado; no se crearon commits.

## Fase 1 — Completar Stage1

Criterio de salida: Stage1 compila programas GENESIS reales, resuelve sus dependencias, genera IR y código ejecutable, ejecuta y mantiene paridad semántica con Stage0.

### 1.1 Semántica y tipos (Agente 1)

Hecho en esta sesión: casts numéricos `as`, `if` de expresión, métodos/traits básicos, enums/`match` de sentencia, tipos/constructores básicos `Option`/`Result`, tuplas con `let` destructuring, patrones de struct y variantes anidadas de enum/Option/Result en `match`, variantes de struct de enum en `match`, constantes globales `const`, funciones genéricas libres monomorfizadas por llamada, genéricos de structs y enums, métodos genéricos en `impl`/traits y asignación a elementos anidados/campos de arrays fijos en `impl`, con paridad 321/321 (109 positivos, 212 negativas).

Orden propuesto:

1. Cerrar el contrato de AST tipada observable para comparar tipos de expresiones y destinos, no solo declaraciones y primer error.
2. Implementar métodos `impl`, `self`, llamadas a métodos y campos mutables. (hecho: métodos concretos, `impl`, `self`/`mut self` y traits básicos)
3. Implementar `let` con destructuring y tuplas si el parser ya los emite. (hecho: tuplas, `let` destructuring y patrones de tupla/struct en `match`; paridad 321/321)
4. Implementar genéricos, traits y monomorfización con la misma estrategia que Stage0. (hecho parcial: funciones genéricas libres, structs/enums genéricos, métodos genéricos en `impl`/traits con paridad 321/321; faltan traits genéricos de tipo)
5. Implementar enums, `match` y exhaustividad. (hecho parcial: enums genéricos y no genéricos, `Option`/`Result` básicos y `match` de sentencia sobre escalares, enums, tuplas, structs, variantes anidadas y variantes de struct de enum con paridad 321/321)
6. Implementar closures, referencias, ownership, préstamos y lifetimes.
7. Implementar arrays abiertos en parámetros/retorno y módulos/`use`; las constantes globales `const` escalares y arrays fijos ya están portadas.

Cada punto necesita casos positivos y negativos contra `src/semantica/gen_tipos.py` y actualización de `paridad_semantica.py`.

### 1.2 IR y typed AST (Agente 2)

Orden propuesto:

1. Definir la interfaz entre `semantica.gen` y el futuro `gen_ir` Stage1. (hecho: AST tipado mínimo `AST|...` emitido por `semantica.gen` para los 11 casos de `stage1/casos_ir/` y consumido por `gen_ir.gen` desde `stage1/casos_ir_ast/`; `paridad_ir.py` verifica el AST emitido y la paridad IR contra Python)
2. Portar `gen_ir` por subconjunto mínimo: funciones, locales, llamadas, aritmética, `if`/`while`/`for`, `return` y structs. (hecho parcial: `stage1/gen_ir.gen` consume el AST tipado de `semantica.gen` y da paridad 11/11 en `paridad_ir.py` para funciones libres `i32`/`bool`/`void`, locales, asignaciones, llamadas, aritmética/comparaciones/bits, booleanos, `return`, `if`/`else`, `while`, `break` y `continue`; faltan structs, arrays, tuplas, enums/`match`, `for`, métodos, referencias, casts, floats, strings, closures y genéricos)
3. Validar la IR generada con el verificador Stage1 existente.
4. Conectar efectos, CFG, SSA, pases y optimizador con la IR de Stage1.
5. Extender el subconjunto sin romper las paridades actuales.

Criterio de salida: un programa `.gen` simple produce IR válida y el pipeline Stage1 la procesa de punta a punta.

### 1.3 Backends y corte vertical (Agente 3)

Orden propuesto:

1. Backend C mínimo para la IR Stage1.
2. Runtime mínimo: entrada/salida, enteros, cadenas básicas y `panic`.
3. Corte vertical ejecutable: `.gen` → semántica → IR → C → `gcc` → ejecución.
4. Comparar salida y código de retorno con Stage0.
5. Añadir LLVM cuando el corte C esté verde.
6. Extender a GPU/CUDA/Tensor/RT solo con hardware y pruebas reales.

Criterio de salida: un programa real con `main` se compila con Stage1 y su salida coincide con Stage0.

### 1.4 Runtime, CLI y módulos (Agentes 4 y 5)

Orden propuesto:

1. ABI y helpers `__rt_*` mínimos compartidos con el backend C.
2. Resolución de módulos, rutas relativas, importaciones y detección de ciclos.
3. CLI Stage1: `check`, `build`, `run` y opciones de optimización.
4. Diagnósticos estructurados con archivo, línea y columna; spans reales en la arena.
5. Pruebas adversariales de rutas y ficheros.

## Fase 2 — Bootstrap completo

Estado: **no iniciado**.

- Stage1 compila las fuentes de Stage1.
- Generar Stage2 y comprobar que ejecuta las mismas suites.
- Stage2 compila las fuentes y genera Stage3.
- Comparar Stage2 y Stage3 en resultados funcionales y artefactos comparables.
- Repetir en entorno limpio sin depender de scripts Python.
- Documentar cualquier diferencia binaria y no confundir reproducibilidad funcional con identidad binaria.

## Fase 3 — Seguridad y verificación formal

Estado: iniciado solo en Stage0; Stage1 no tiene checker de ownership/lifetimes ni verificación formal integrada.

- Portar ownership, borrowing, NLL y lifetimes a Stage1.
- Pruebas negativas de use-after-free, double-free, overflow, índice fuera de rango, use-after-move, aliasing y data races.
- Integrar Z3 donde aporte garantías reales y separar propiedad demostrada, comprobada estáticamente, cubierta por tests y no demostrada.
- Fuzzing y sanitizers cuando el entorno los permita.

## Fase 4 — Lenguaje y biblioteca estándar

Estado: parcial en Stage0; Stage1 no tiene stdlib ni runtime.

- Portar `Option`, `Result`, `?`, `Vec`, `Map`, `Set`, iteradores y algoritmos.
- Mantener una API coherente, sin duplicados.
- Documentar complejidad y comportamiento de memoria.

## Fase 5 — GPU, Tensor Cores, RT Cores y multi-GPU

Estado: prototipos y pruebas en Stage0; Stage1 no tiene backend GPU.

- Portar CUDA, Tensor, multi-GPU, buffering y RT solo sobre una base IR/backend estable.
- Medir throughput, latencia y memoria con hardware disponible.
- No afirmar control directo de RT Cores si se delega en una API externa.
- No publicar cifras no reproducidas.

## Fase 6 — AI-native

Estado: herramientas y API de AST en Stage0; Stage1 sin interfaz de agente.

- AST JSON canónico con round-trip y versionado.
- Errores estructurados en JSON con código, mensaje, archivo, línea, columna, token esperado/recibido y contexto.
- Consulta de tipos, efectos e IR para agentes.
- Flujo de propuestas IA: validación, tests, verificación, benchmark y aprobación humana antes de producción.

## Fase 7 — Rendimiento y competitividad

Estado: benchmarks base en Stage0; sin comparación de Stage1.

- Medir compilación, ejecución, CPU, SIMD, GPU, memoria, latencia y escalabilidad con método reproducible.
- Optimizar solo con mediciones antes/después.
- Comparar con C/C++/Rust/Zig/Swift/Julia/Mojo/Python sin cifras inventadas.

## Fase 8 — Publicación

Estado: no iniciado.

- Instalador, CLI, especificación, tutoriales, ejemplos y licencia confirmada por el autor.
- CI Windows/Linux y pruebas de instalación limpia.
- Auditoría de seguridad y dependencias.
- README honesto, benchmarks reproducibles y release v1.0 solo al cumplir los criterios de aceptación.

## Siguiente objetivo prioritario

Extender `stage1/gen_ir.gen` con paridad Python (empezando por structs y el control pendiente) manteniendo la cadena `semantica.gen` -> AST tipado -> IR y conectándola con SSA, optimizador, backends y bootstrap. En paralelo, el Agente 1 debe cerrar métodos `impl` y genéricos antes de que el IR tenga que bajarlos.
