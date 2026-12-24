# GENESIS — Roadmap técnico priorizado

Fecha: 23/12/2026 · Rama: `buffy/p0-ssa-completa` (base `feat/genesis-arquitectura-10`).

Criterio: cada punto se considera hecho solo después de implementarlo, probarlo,
medirlo si aplica y documentar el resultado real. Lo que no esté en el código y
en las suites se queda como pendiente.

## Estado actual medido (23/12/2026, 19 suites)

- C/LLVM/SSA+LLVM/diferencial: 83/83 (61 válidos, incl. `lib.gen` saltado, +
  22 tests de error); 30 nodos `phi`; 7/7 regresiones LLVM, 4/4 SSA y 11/11
  regresiones SSA de valores (sin `slot`/`load`/`store`).
- Verificador 61/61 IR válidas + 38 negativos + 4 regresiones CFG; optimizador
  39/39 (DCE con efectos, compatible sin efectos); constantes y seguridad
  aritmética 85/85.
- Genéricos y structs genéricos 111/111; `Option`/`Result` y `?` 53/53; enums
  y `match` exhaustivo 65/65; efectos y paralelismo 56/56; memoria mutable y
  ownership mínimo 22/22.
- Buffering GPU 47/47 (incluye adaptativo en biblioteca y `gpu(cuda)`); Vulkan 20/20 en la corrida del 23/12/2026; verificador AST 17/17; fuzzing 10/10;
  tipos comunes 31/31; tipos IR 9/9 (golden 60/60); span OK.

## Estado de partida (auditoría histórica, 22/12/2026)

- Base inicial: 67 tests en C/LLVM/SSA/diferencial, 54/54 IR válidas, 24
  negativos, 30 `phi`; todo verde.
- Benchmark de compilación reparado (antes fallaba por los tests de error).
- Cinco ciclos implementados: límites de arrays (compilación, runtime y
  verificador), validación semántica de `break`/`continue`/`return`,
  optimizador seguro, benchmark de ejecución y comprobaciones de constantes,
  división/resto por cero y desbordamiento.
- Resultado de esa auditoría histórica: 74 tests C/LLVM/SSA, 56/56 IR válidas,
  33 negativos, 30 `phi`, 7/7 regresiones LLVM, 4/4 SSA, diferencial 74/74,
  argv 1/1, optimizador 33/33, constantes 45/45, span OK.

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
      evalúa constantes i32; verificador añade IR101–IR104 e IR095 derivado;
      C y LLVM/SSA añaden pánico runtime para `/`/`%` por cero, `INT_MIN/-1`,
      overflow de `+`/`-`/`*`, negación, desplazamientos fuera de `0..31` y
      casts flotante→i32; en C `<<`/`>>` usan helpers definidos sin UB.
- [x] Corregir plegado de división entera negativa y cubrirlo con tests;
      pases actuales revisados y endurecidos (DCE, copias y promoción).

## Fase B — Correctitud, verificación y fuzzing (avance 1)

- [x] AST JSON canónico recursivo y verificador estructural de AST
      (`src/parser/gen_verificador_ast.py`, 17 pruebas).
- [x] Fuzzing determinista de parser/semántica/IR y programas generados con
      comparación diferencial C/C-opt/LLVM/SSA (`tests/correr_fuzz.py`, 10 pruebas).
- [x] SSA completa para structs, arrays y valores `fn`: todos los slots se promueven con `zero`, `setfield`/`setindex` funcionales, `phi P`/`phi array__...`/`phi fn` y `call %valor`; sin `slot`/`load`/`store`; 11/11 regresiones SSA de valores y verificador IR105–IR107. Informe: `docs/INFORME_P0_SSA_COMPLETA.md`.
- [ ] Fuzzing prolongado, más propiedades del optimizador y herramientas
      externas (Alive2, sanitizers, etc.) cuando estén disponibles.

## Fase B2 — Núcleo de tipos (siguiente prioridad alta)

- [x] Mapas y helpers de tipos unificados en `src/ir/gen_tipos_ir.py`
      (primitivos, `TIPO_C`, `TIPO_LLVM`, arrays, nombres canónicos y helpers
      i32), con reexportaciones compatibles, `tests/correr_tipos_comun.py`
      (31 pruebas) y golden de IR/C/LLVM para 60 programas en
      `tests/correr_tipos_ir.py` (9 pruebas).
- [x] Genéricos reales con monomorfización por llamada, incluidos structs genéricos; resolver `$T` en IR y backends (`tests/correr_genericos.py`, 111/111).
- [~] Funciones, métodos y traits genéricos monomorfizados; faltan usar funciones/métodos genéricos como valor, traits genéricos de tipo, associated types y const generics.
- [~] Traits/impl con resolución estática y validación de contrato; faltan detección de ambigüedades complejas.
- [ ] Associated types y const generics cuando la base anterior esté estable.
- [x] `Option`/`Result` y propagación de errores `?` con pruebas positivas y
      negativas (`tests/correr_option_result.py`, 53/53).
- [~] Pattern matching exhaustivo de variantes (`Option`/`Result` y enums de
      usuario) con patrones de structs y variantes con `..`; faltan tuplas y
      patrones de tupla.
- [ ] Inferencia local más robusta sin comprometer mensajes precisos.

## Fase C — Memoria y seguridad verificable

- [ ] Ownership/borrowing/lifetimes con reglas simples y comprobables.
- [ ] Alias analysis y análisis de escape.
- [ ] Prevención de use-after-free y data races a nivel de tipos.
- [ ] Comprobación de límites de arrays completa (ya hay base runtime y
      aritmética segura); añadir tests de estrés y análisis de memoria más amplio.
- [ ] Eliminar el tratamiento actual de `str` como puntero anulable sin control
      (`Option`/`Result` ya existen y no usan `null`).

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

- [~] Fase 1 de buffering GPU: biblioteca CUDA
      (`src/backends/cuda/genesis_pipeline.hpp`) con single/double/triple y
      modo adaptativo, streams/eventos, pinned y pool fijo; integrada en el
      backend directo de `gpu(cuda)` por `gen_cuda.py`/`genesis_build.py` con
      pruebas (`tests/correr_gpu_buffering.py`, 47/47) y medicion
      (`benchmarks/bench_gpu_buffering.py`); 25 corridas medidas en RTX 5070 y
      RTX 5060 Ti en `benchmarks/bench_buffering.py` (matriz simplificada y
      revisión de cierre con drift cronológico e histéresis corregidos); 0
      errores y fuga 0 bytes (`docs/OMEGA_BUFFERING.md`). Faltan Tensor/RT, multi-GPU y bajada a
      IR/lenguaje.
- [~] Fase 2 inicial: backend grafico Vulkan real con ventana Win32 y swapchain
      (`src/backends/vulkan/genesis_vulkan.hpp`, `benchmarks/omega_graphics.cpp`),
      pruebas (`tests/correr_graphics_vulkan.py`, 20/20 en la corrida actual) y medicion
      (`benchmarks/bench_graphics.py`, CSV/JSON en
      `benchmarks/resultados_omega/`). Medido en RTX 5070: FIFO 60 Hz fijo con
      171/174 intervalos cerca del refresco; VRR no activo en la salida actual
      (`fixed_refresh`; a 45 FPS se cuantiza a 16,67/33,33 ms); `immediate`/
      `mailbox` sin bloqueo de host (3.672/4.176 FPS) pero sin verificacion
      visual de tearing; entrada sintetica `SendInput` ~49 ms entrada->presentacion
      (FIFO 60, 120/120 eventos). Faltan pantalla completa exclusiva, DX12, VRR
      real, verificacion visual de tearing, entrada de hardware y uso desde el
      lenguaje (`docs/OMEGA_GRAPHICS.md`).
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

- [x] Etapa 1 de fundamentos (23/12/2026): análisis estático de efectos,
      alias por raíz y seguridad de bucles en `src/semantica/gen_efectos.py`,
      API JSON/CLI y 56 pruebas (`tests/correr_efectos.py`). Ver
      `docs/GENESIS_PLAN_10.md`.
- [~] Integración de efectos en el pipeline: el optimizador consume pureza,
      escrituras y pánico aritmético en la DCE desde `gen_c`, `genesis_build`
      y `gen_runtime` (39/39 pruebas del optimizador); falta usarlos en el
      verificador y en pases SSA.
- [x] Etapa 2: memoria mutable indexada segura (`a[i] = v`, campos anidados,
      límites en compilación y ejecución) y reglas mínimas de ownership (raíz
      `mut` explícita, sin destinos temporales, copia por valor sin alias
      mutables); diferencial C/LLVM/SSA y 22 pruebas en
      `tests/correr_memoria.py`. Sin referencias/préstamos/lifetimes completos.
- [ ] Etapa 3: runtime portable de hilos/tareas y `parallel for` con análisis
      de carreras; solo se paraleliza lo demostrado seguro.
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
