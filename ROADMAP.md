# GENESIS — Roadmap técnico priorizado

Fecha: 22/12/2026 · Rama: `feat/p0-p1-genesis`.

Criterio: cada punto se considera hecho solo después de implementarlo, probarlo,
medirlo si aplica y documentar el resultado real. Lo que no esté en el código y
en las suites se queda como pendiente.

## Estado de partida (auditoría)

- Base inicial: 67 tests en C/LLVM/SSA/diferencial, 54/54 IR válidas, 24
  negativos, 30 `phi`; todo verde.
- Benchmark de compilación reparado (antes fallaba por los tests de error).
- Cinco ciclos implementados: límites de arrays (compilación, runtime y
  verificador), validación semántica de `break`/`continue`/`return`,
  optimizador seguro, benchmark de ejecución y comprobaciones de constantes,
  división/resto por cero y desbordamiento.
- Resultado actual: 74 tests C/LLVM/SSA, 56/56 IR válidas, 33 negativos, 30
  `phi`, 7/7 regresiones LLVM, 4/4 SSA, diferencial 74/74, argv 1/1, optimizador
  33/33, constantes 45/45, span OK.

## Fase A — Estabilización y seguridad básica (base completada)

- [x] Comprobación de límites de arrays en C y LLVM/SSA para `getindex`.
- [x] Rechazo de índices constantes fuera de rango en semántica y en el
      verificador (`IR094`/`IR095`).
- [x] `break`/`continue` fuera de bucle y `return` incompatible con el retorno
      rechazados en semántica con pruebas negativas.
- [x] Arreglo del benchmark de compilación y baseline documentado.
- [x] Completar verificador de `firma_fn`: duplicados, tipos válidos y
      consistencia con `global`/`store`/`phi`.
- [x] Añadir línea/columna a diagnósticos semánticos y `span` por nodo en el AST.
- [x] Endurecer verificación de `getindex`/`setindex` para más constantes y
      comprobar desbordamiento/división por cero donde corresponda: semántica
      evalúa constantes i32; verificador añade IR101–IR103 e IR095 derivado;
      C y LLVM/SSA añaden pánico runtime para `/`/`%` por cero, `INT_MIN/-1`,
      overflow de `+`/`-`/`*` y negación.
- [x] Corregir plegado de división entera negativa y cubrirlo con tests;
      pases actuales revisados y endurecidos (DCE, copias y promoción).

## Fase B — Núcleo de tipos (siguiente prioridad alta)

- [x] Genéricos reales con monomorfización por llamada; resolver `$T` en IR y backends (`tests/correr_genericos.py`, 24/24).
- [ ] Métodos genéricos, funciones genéricas como valor, associated types y const generics.
- [ ] Traits/impl coherentes con resolución estática; detectar ambigüedades.
- [ ] Associated types y const generics cuando la base anterior esté estable.
- [ ] `Option`/`Result` y propagación de errores `?` con pruebas positivas y
      negativas.
- [ ] Pattern matching exhaustivo y con tipos, no solo `i32`/identificador.
- [ ] Inferencia local más robusta sin comprometer mensajes precisos.

## Fase C — Memoria y seguridad verificable

- [ ] Ownership/borrowing/lifetimes con reglas simples y comprobables.
- [ ] Alias analysis y análisis de escape.
- [ ] Prevención de use-after-free y data races a nivel de tipos.
- [ ] Comprobación de límites de arrays completa (ya hay base runtime y
      aritmética segura); añadir tests de estrés y análisis de memoria más amplio.
- [ ] `Option`/`Result` sin `null`; eliminar el tratamiento actual de `str`
      como puntero anulable sin control.

## Fase D — Compilador y optimización

- [ ] Pases de optimización sobre SSA (no solo slots): folding, DCE, copy
      propagation, promoción de memoria.
- [ ] Inlining, especialización, loop unrolling y vectorización medidos.
- [ ] Análisis interprocedural y LTO; evaluar `opt`/`llc` si el entorno los
      instala (hoy faltan; MLIR/LLVM dev no están disponibles).
- [ ] Compilación incremental y caché reproducible con mediciones.
- [x] Benchmark reproducible de ejecución y memoria C vs LLVM vs SSA+LLVM
      (`benchmarks/bench_ejecucion.py`), medido y documentado; no afirma mejoras.
- [ ] Comparación de ejecución y memoria frente a C/C++/Rust/Zig nativos, con
      comandos reproducibles; no afirmar mejoras sin medirlas.
- [ ] SIMD/intrinsics y AVX2/AVX-512/NEON/SVE solo cuando haya backend y
      medición real; PGO/FDO con harness reproducible.

## Fase E — GPU y ejecución heterogénea

- [ ] Definir IR/bajada real para `gpu(...)` y `gpu(tensor)`, o mantener los
      prototipos aislados sin presentarlos como pipeline del lenguaje.
- [ ] Gestión de memoria GPU, streams, eventos, sincronización y transferencias
      asíncronas desde el lenguaje.
- [ ] Tensor Cores con formatos probados y comparados (FP16/BF16/TF32/INT8;
      FP8 solo si el hardware/entorno lo permite).
- [ ] Multi-GPU: detección de capacidades, VRAM heterogénea, P2P con fallback
      PCIe, scheduling y sincronización; no asumir GPUs idénticas.
- [ ] RT: integrar o documentar como API externa; no afirmar control directo
      de RT Cores si solo se usa una API.

## Fase F — IA nativa, concurrencia y ecosistema

- [ ] Tensores nativos, autodiferenciación forward/reverse, operaciones,
      cuantización/precisión mixta, KV cache y atención eficiente.
- [ ] Concurrencia segura: async/await, tareas, hilos, canales, atomics,
      work stealing y runtime escalable; integrarla con ownership.
- [ ] Ecosistema: paquetes, std/biblioteca estándar, LSP, formateador,
      debugger, profiler, documentación automática y CLI.
- [ ] IA programadora autónoma con verificación obligatoria y agentes
      especializados; sin declarar éxito sin tests y verificaciones.
- [ ] Autooptimización con búsqueda, benchmarking estadístico y verificación de
      equivalencia; conservar la mejor variante solo si es correcta.

## Reglas de ejecución

- Un ciclo = una mejora concreta, con diseño, código, pruebas, regresiones,
  posible medición y documentación.
- No romper las suites existentes ni borrar tests para pasar.
- No inventar resultados ni declarar implementado lo que solo está diseñado.
- No hacer cambios destructivos ni alterar instalaciones externas.
