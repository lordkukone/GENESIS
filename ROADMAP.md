# GENESIS â€” Roadmap tÃ©cnico priorizado

Fecha: 30/12/2026 Â· Rama: `buffy/p0-ssa-completa` (base `feat/genesis-arquitectura-10`).

Criterio: cada punto se considera hecho solo despuÃ©s de implementarlo, probarlo,
medirlo si aplica y documentar el resultado real. Lo que no estÃ© en el cÃ³digo y
en las suites se queda como pendiente.

## Estado actual medido (30/12/2026)

- Stage1: marcador sellado (bootstrap 84/84) (`MARCADOR_STAGE1.md`); 21 programas del corpus (entre ellos `bucle_for.gen` rc=45, `bool_fn.gen` rc=1 y `bucle_while.gen` rc=10) pasan por `semantica.gen` -> `gen_ir.gen` -> `gen_c.gen` -> C -> gcc con paridad Stage0 (`stage1/paridad_c.py`); `compilador.gen` elige cualquier programa del corpus por Ã­ndice de `tests/programas/_indice.txt`; backend C mÃ­nimo, sin bootstrap Stage2/Stage3.
- Bloque 0 (portabilidad y base de verdad): runtime C/LLVM con variantes POSIX y sin Win32 en LLVM cuando no hay tareas/canal/mutex (canal y mutex con spinlocks atÃ³micos); toolchain gcc/g++/clang/nvcc por PATH o variables `GENESIS_*`; agente con lista blanca de endpoints y `OPENAI_API_KEY` solo hacia `api.openai.com`; `LICENSE` Apache-2.0 (Copyright 2026 Ramon); CI Windows/Linux en `.github/workflows/ci.yml` con matmul GPU omitida explÃ­citamente sin GPU (`GENESIS_SIN_GPU=1`).
- VerificaciÃ³n del 30/12/2026: Windows â€” ejecuciÃ³n completa de las 32 suites en curso/al cierre de esta ediciÃ³n (ver informe de entrega); Linux WSL (Ubuntu, GCC 15.2, Python 3.14, sin clang) â€” `correr_tests.py` 108/108 Â· 0 fallos y `correr_efectos.py` 69/69 Â· 0 fallos; las suites que requieren clang y el workflow de GitHub Actions estÃ¡n pendientes de ejecuciÃ³n real en CI. No se declara CI verde hasta verlo en GitHub Actions.
- La secciÃ³n siguiente es la mediciÃ³n histÃ³rica de Stage0 del 28/12/2026 y no es el estado actual de Stage1.

## MediciÃ³n histÃ³rica Stage0 (28/12/2026, 28 suites de CPU/CI en verde; 0 fuera de los conteos verdes; 32/32 suites en verde)

- C/LLVM/SSA+LLVM/diferencial: en verde (108/108 programas); el corpus conserva 108
  ficheros `.gen` (85 vÃ¡lidos, incl. `lib.gen` saltado, + 23 tests de error) y
  las regresiones verdes son 9/9 LLVM, 5/5 SSA y 22/22 SSA de valores (sin
  `slot`/`load`/`store`).
- Verificador 85/85 IR vÃ¡lidas + 45 negativos + 5 regresiones CFG + 10
  regresiones de efectos (IR108/IR109) + 4 temporales; optimizador 76/76;
  pases SSA 29/29 (SCCP, CSE/GVN, plegado/DCE con `phi`, alias y `phi`
  triviales, inlining encadenado de un bloque); constantes y seguridad
  aritmÃ©tica 100/100.
- GenÃ©ricos y structs genÃ©ricos 119/119; tipo array 24/24; `Option`/`Result` y
  `?` 53/53; enums y `match` exhaustivo 147/147 (incluye mÃ©todos en `impl` de
  enums genÃ©ricos, acceso `t.0`, destructuring de tuplas y variantes anidadas
  en variantes/structs/tuplas/Option/Result); efectos y paralelismo 69/69;
  memoria mutable y ownership 86/86 (incluye prÃ©stamos locales, COPY/MOVE de
  closures en parÃ¡metros, campos y arrays, y rechazo de uso tras mover);
  referencias 169/169 (incluye prÃ©stamos en retorno con origen verificado y
  casos internos con `__rt_memoria_*` comparados tambiÃ©n en SSA-opt+LLVM);
  biblioteca estÃ¡ndar 34/34; GPU/RT a IR 37/37.
- Faltantes y herramientas 53/53: diagnosticos unificados con codigo/mensaje/linea/columna en parser, semantica, verificadores y backends C/LLVM/MLIR/CUDA con pruebas negativas, emisor MLIR escalar, pipeline LLVM textual, optimizador SSA con inlining/e-graph, `std::math`/`std::io`, paquetes locales, CLI con cache/perfil/PGO/LTO, formateador y LSP con diagnosticos, `rt { }` valido.
- Herramientas para agentes e IA verificada 115/115: API de lectura/escritura/edicion del AST, reparacion y refactorizacion verificadas, explicaciones de errores generadas y comprobadas, bucle IA verificado integrado en `optimiza_ssa`/CLI, ciclo completo de agente programador (escribe, compila, ejecuta pruebas, lee errores y se corrige hasta pasar; `gen_agente.py`, CLI `agent` y MCP `genesis_agent`), LSP completo (definicion, referencias, rename, code actions, hover, autocompletado, diagnosticos) y MCP propio por stdio.
- Buffering GPU 48/48 (incluye adaptativo en biblioteca, banco y `gpu(cuda)`); Vulkan 24/24 en la corrida del 27/12/2026; verificador AST 17/17; fuzzing 29/29 (incluye programas generados con enums/match, negativos y fuzzer diferencial SSA crudo vs SSA-opt); fuzzing del verificador 400 casos OK; tipos comunes 32/32; carencias 15/15; span OK.
- Closures con captura por valor, captura mutable por referencia compartida (celda heap) y valores `fn` completos (retorno, structs, enums, arrays, Option/Result, lambdas como argumento y `fn` anidados) en C, LLVM y SSA; mutar una captura no mutable se rechaza. La captura mutable y la liberaciÃ³n determinista por Ã¡mbito de entornos/celdas no escapados estÃ¡n implementadas.
- Tipos IR 10/10 y golden IR/C/LLVM 84/84 en verde; no quedan suites fuera de los conteos verdes.

## Estado de partida (auditorÃ­a histÃ³rica, 22/12/2026)

- Base inicial: 67 tests en C/LLVM/SSA/diferencial, 54/54 IR vÃ¡lidas, 24
  negativos, 30 `phi`; todo verde.
- Benchmark de compilaciÃ³n reparado (antes fallaba por los tests de error).
- Cinco ciclos implementados: lÃ­mites de arrays (compilaciÃ³n, runtime y
  verificador), validaciÃ³n semÃ¡ntica de `break`/`continue`/`return`,
  optimizador seguro, benchmark de ejecuciÃ³n y comprobaciones de constantes,
  divisiÃ³n/resto por cero y desbordamiento.
- Resultado de esa auditorÃ­a histÃ³rica: 74 tests C/LLVM/SSA, 56/56 IR vÃ¡lidas,
  33 negativos, 30 `phi`, 7/7 regresiones LLVM, 4/4 SSA, diferencial 74/74,
  argv 1/1, optimizador 33/33, constantes 45/45, span OK.

## Fase A â€” EstabilizaciÃ³n y seguridad bÃ¡sica (base completada)

- [x] ComprobaciÃ³n de lÃ­mites de arrays en C y LLVM/SSA para `getindex`.
- [x] Rechazo de Ã­ndices constantes fuera de rango en semÃ¡ntica y en el
      verificador (`IR094`/`IR095`).
- [x] `break`/`continue` fuera de bucle y `return` incompatible con el retorno
      rechazados en semÃ¡ntica con pruebas negativas.
- [x] Arreglo del benchmark de compilaciÃ³n y baseline documentado.
- [x] Completar verificador de `firma_fn`: duplicados, tipos vÃ¡lidos y
      consistencia con `global`/`store`/`phi`.
- [x] AÃ±adir lÃ­nea/columna a diagnÃ³sticos semÃ¡nticos y `span` por nodo en el AST.
- [x] Endurecer verificaciÃ³n de `getindex`/`setindex` para mÃ¡s constantes y
      comprobar desbordamiento/divisiÃ³n por cero donde corresponda: semÃ¡ntica
      evalÃºa constantes i32; verificador aÃ±ade IR101â€“IR104 e IR095 derivado;
      C y LLVM/SSA aÃ±aden pÃ¡nico runtime para `/`/`%` por cero, `INT_MIN/-1`,
      overflow de `+`/`-`/`*`, negaciÃ³n, desplazamientos fuera de `0..31` y
      casts flotanteâ†’i32; en C `<<`/`>>` usan helpers definidos sin UB.
- [x] Corregir plegado de divisiÃ³n entera negativa y cubrirlo con tests;
      pases actuales revisados y endurecidos (DCE, copias y promociÃ³n).

## Fase B â€” Correctitud, verificaciÃ³n y fuzzing (avance 1)

- [x] AST JSON canÃ³nico recursivo y verificador estructural de AST
      (`src/parser/gen_verificador_ast.py`, 17 pruebas).
- [x] Fuzzing determinista de parser/semÃ¡ntica/IR y programas generados con
      comparaciÃ³n diferencial C/C-opt/LLVM/SSA y optimizaciÃ³n con efectos,
      incluida una regresiÃ³n que conserva llamadas impuras, con escrituras,
      con pÃ¡nico o recursivas (`tests/correr_fuzz.py`, 29 pruebas, incluidos enums/match generados, negativos y fuzzer diferencial SSA crudo vs SSA-opt).
- [x] SSA completa para structs, arrays y valores `fn`: todos los slots se promueven con `zero`, `setfield`/`setindex` funcionales, `phi P`/`phi array__...`/`phi fn` y `call %valor`; sin `slot`/`load`/`store`; 22/22 regresiones SSA de valores y verificador IR105â€“IR107. Informe: `docs/INFORME_P0_SSA_COMPLETA.md`.
- [x] Closures con captura por valor y valores `fn` completos: lambdas con expresiÃ³n o bloque, entorno copiado, wrappers/thunks en C y LLVM, `make_closure` en IR/SSA, retorno `fn`, `fn` en campos/arrays/enums/`Option`/`Result`, `fn` anidados y lambdas como argumento; pruebas en C/LLVM/SSA y rechazo de mutaciÃ³n de capturas. Captura mutable por referencia aÃ±adida con celdas heap (`alloc`/`deref`/`deref_store`/`ref_field`/`ref_index`), compartida entre closures y con escape, con pruebas positivas y negativas en C/LLVM/SSA (`correr_referencias.py`). Entornos y celdas usan un registro comÃºn que se libera antes de volver de `main` y con `atexit` ante pÃ¡nicos o salidas tempranas, y liberaciÃ³n determinista por Ã¡mbito de los entornos y celdas no escapados (con `liberar` en IR/SSA y `__gen_mem_free_ptr` en C/LLVM), tambiÃ©n antes de `return`, `break` y `continue`, con resumen interprocedural conservador para parÃ¡metros `fn` que solo se invocan y fijaciÃ³n de celdas al devolver closures anidadas; pruebas de contadores, bucles largos, retornos tempranos, paso a funciones y liberaciÃ³n en C/LLVM/SSA.
- [x] Ownership P0 de closures y valores `fn`: MOVE de closures con captura en `let`, asignaciÃ³n, retorno, paso por parÃ¡metros, campos de struct y arrays; extraer/mover un campo o elemento `fn` o pasar un struct/array con `fn` invalida la variable raÃ­z; structs/arrays/`Option`/`Result`/tuplas con `fn` son Move; parÃ¡metros `fn` son Move en el cuerpo de la funciÃ³n y `fn` sin captura sigue siendo Copy en el llamador. Pruebas positivas y negativas en `tests/correr_memoria.py` (86/86) con diferencial C/LLVM/SSA+LLVM/SSA-opt.
- [ ] Fuzzing prolongado, mÃ¡s propiedades del optimizador y herramientas
      externas (Alive2, sanitizers, etc.) cuando estÃ©n disponibles.

## Fase B2 â€” NÃºcleo de tipos (siguiente prioridad alta)

- [x] Mapas y helpers de tipos unificados en `src/ir/gen_tipos_ir.py`
      (primitivos, `TIPO_C`, `TIPO_LLVM`, arrays, nombres canÃ³nicos y helpers
      i32), con reexportaciones compatibles, `tests/correr_tipos_comun.py`
      (32 pruebas) y golden de IR/C/LLVM para 84 programas en
      `tests/correr_tipos_ir.py` (10 pruebas).
- [x] GenÃ©ricos reales con monomorfizaciÃ³n por llamada, incluidos structs genÃ©ricos; resolver `$T` en IR y backends (`tests/correr_genericos.py`, 119/119).
- [~] Funciones, mÃ©todos y traits genÃ©ricos monomorfizados; faltan usar funciones/mÃ©todos genÃ©ricos como valor, traits genÃ©ricos de tipo, associated types y const generics.
- [~] Traits/impl con resoluciÃ³n estÃ¡tica y validaciÃ³n de contrato; faltan detecciÃ³n de ambigÃ¼edades complejas.
- [ ] Associated types y const generics cuando la base anterior estÃ© estable.
- [x] `Option`/`Result` y propagaciÃ³n de errores `?` con pruebas positivas y
      negativas (`tests/correr_option_result.py`, 53/53).
- [x] Pattern matching exhaustivo de variantes (`Option`/`Result` y enums de
      usuario) con patrones anidados de structs, tuplas y variantes con `..`
      (incluidas variantes anidadas refutables con cobertura recursiva); tuplas
      `(T1, T2)` como tipo y literales, acceso a elementos `t.0` y destructuring
      `let (a, b) = t`, bajadas a structs internos `__tuplaN`.
- [ ] Inferencia local mÃ¡s robusta sin comprometer mensajes precisos.

## Fase C â€” Memoria y seguridad verificable

- [~] Ownership/borrowing/lifetimes con reglas simples y comprobables: hay
      referencias `&T`/`&mut T`, NLL por Ãºltimo uso, prÃ©stamos locales y en
      llamadas, y prÃ©stamos en retorno con origen verificado (`&T`/`&mut T`,
      Ãºnico parÃ¡metro ref o `self`, campos `&p.x`/`&self.x`, `ref__T` en
      IR/C/LLVM y ABI `__refret_<fn>` para `&mut` sin retorno ref; el prÃ©stamo
      devuelto sigue activo en el llamador); COPY/MOVE de closures con captura
      en parÃ¡metros, campos de struct y arrays, con structs/arrays con `fn`
      Move y rechazo de uso tras mover; `tests/correr_memoria.py` 86/86,
      `tests/correr_referencias.py` 169/169 (casos internos con
      `__rt_memoria_*` tambiÃ©n en SSA-opt+LLVM); golden de tipos IR 84/84 actualizado.
      Faltan lifetimes nominales, elegir origen entre varios parÃ¡metros ref y
      borrow checker completo (ver `docs/ESTADO_REAL.md`).
- [ ] Alias analysis y anÃ¡lisis de escape.
- [ ] PrevenciÃ³n de use-after-free y data races a nivel de tipos.
- [ ] ComprobaciÃ³n de lÃ­mites de arrays completa (ya hay base runtime y
      aritmÃ©tica segura); aÃ±adir tests de estrÃ©s y anÃ¡lisis de memoria mÃ¡s amplio.
- [ ] Eliminar el tratamiento actual de `str` como puntero anulable sin control
      (`Option`/`Result` ya existen y no usan `null`).

## Fase D â€” Compilador y optimizaciÃ³n

- [x] Pases de optimizaciÃ³n sobre SSA integrados en `optimiza_ssa`: SCCP con
      plegado de ramas/bloques muertos, CSE/GVN dominador, folding, DCE a punto
      fijo con `phi`, alias/`phi` triviales, inlining encadenado de un bloque y
      mini e-graph (`correr_pases_ssa.py` 29/29, `correr_optimizador.py`
      76/76); faltan Memory SSA, promociÃ³n completa y optimizaciÃ³n de `phi` con
      valores mÃºltiples.
- [~] Inlining encadenado de un bloque medido; faltan especializaciÃ³n, loop
      unrolling, vectorizaciÃ³n y mediciones propias de rendimiento.
- [~] LTO textual con clang/`-flto -fuse-ld=lld` y `lld` implementado y medido con
      lÃ­mites; faltan anÃ¡lisis interprocedural, pases LLVM `opt`/`llc`, MLIR/LLVM dev
      y PGO de extremo a extremo.
- [~] CachÃ© incremental de CLI existente; faltan mediciones reproducibles de
      compilaciÃ³n incremental y cachÃ© para C.
- [x] Benchmark reproducible de ejecuciÃ³n y memoria C vs LLVM vs SSA+LLVM
      (`benchmarks/bench_ejecucion.py`), medido y documentado; no afirma mejoras.
- [ ] ComparaciÃ³n de ejecuciÃ³n y memoria frente a C/C++/Rust/Zig nativos, con
      comandos reproducibles; no afirmar mejoras sin medirlas.
- [ ] SIMD/intrinsics y AVX2/AVX-512/NEON/SVE solo cuando haya backend y
      mediciÃ³n real; PGO/FDO con harness reproducible.

## Fase E â€” GPU y ejecuciÃ³n heterogÃ©nea

- [~] Fase 1 de buffering GPU: biblioteca CUDA
      (`src/backends/cuda/genesis_pipeline.hpp`) con single/double/triple y
      modo adaptativo, streams/eventos, pinned y pool fijo; integrada en el
      backend directo de `gpu(cuda)` por `gen_cuda.py`/`genesis_build.py` con
      pruebas (`tests/correr_gpu_buffering.py`, 48/48) y medicion
      (`benchmarks/bench_gpu_buffering.py`); 25 corridas medidas en RTX 5070 y
      RTX 5060 Ti en `benchmarks/bench_buffering.py` (matriz simplificada y
      revisiÃ³n de cierre con drift cronolÃ³gico e histÃ©resis corregidos); 0
      errores y fuga 0 bytes (`docs/OMEGA_BUFFERING.md`). `gpu(cuda)`/`gpu(tensor)`/`rt` ya bajan
      a IR (`gpu_map`/`gpu_matmul`/`gpu_nop`) y `genesis_build.py` genera el `.cu` desde IR;
      faltan Tensor/RT integrados, multi-GPU y ejecuciÃ³n GPU real en las suites de CPU.
- [~] Fase 2 inicial: backend grafico Vulkan real con ventana Win32 y swapchain
      (`src/backends/vulkan/genesis_vulkan.hpp`, `benchmarks/omega_graphics.cpp`),
      pruebas (`tests/correr_graphics_vulkan.py`, 24/24 en la corrida del 27/12/2026) y medicion
      (`benchmarks/bench_graphics.py`, CSV/JSON en
      `benchmarks/resultados_omega/`). Medido en RTX 5070: FIFO 60 Hz fijo con
      171/174 intervalos cerca del refresco; VRR no activo en la salida actual
      (`fixed_refresh`; a 45 FPS se cuantiza a 16,67/33,33 ms); `immediate`/
      `mailbox` sin bloqueo de host (3.672/4.176 FPS) pero sin verificacion
      visual de tearing; entrada sintetica `SendInput` ~49 ms entrada->presentacion
      (FIFO 60, 120/120 eventos). Faltan pantalla completa exclusiva, DX12, VRR
      real, verificacion visual de tearing, entrada de hardware y uso desde el
      lenguaje (`docs/OMEGA_GRAPHICS.md`).
- [x] Bajar `gpu(cuda)`, `gpu(tensor)` y `rt` simbÃ³lico a IR
      (`gpu_map`/`gpu_matmul`/`gpu_nop`), con verificador, efectos, SSA,
      optimizador, diferencial y `gen_cuda` desde IR (`correr_gpu_ir.py` 37/37).
- [ ] GestiÃ³n de memoria GPU, streams, eventos, sincronizaciÃ³n y transferencias
      asÃ­ncronas desde el lenguaje.
- [ ] Tensor Cores con formatos probados y comparados (FP16/BF16/TF32/INT8;
      FP8 solo si el hardware/entorno lo permite).
- [ ] Multi-GPU: detecciÃ³n de capacidades, VRAM heterogÃ©nea, P2P con fallback
      PCIe, scheduling y sincronizaciÃ³n; no asumir GPUs idÃ©nticas.
- [ ] RT: integrar o documentar como API externa; no afirmar control directo
      de RT Cores si solo se usa una API.

## Fase F â€” IA nativa, concurrencia y ecosistema

- [x] Etapa 1 de fundamentos (23/12/2026): anÃ¡lisis estÃ¡tico de efectos,
      alias por raÃ­z y seguridad de bucles en `src/semantica/gen_efectos.py`,
      API JSON/CLI y 69 pruebas (`tests/correr_efectos.py`). Ver
      `docs/GENESIS_PLAN_10.md`.
- [x] IntegraciÃ³n de efectos en el pipeline (23/12/2026): el optimizador
      consume pureza, escrituras y pÃ¡nico aritmÃ©tico en la DCE de slots y SSA,
      conserva las operaciones con pÃ¡nico potencial y retira solo llamadas
      descartables; el verificador contrasta opcionalmente IO, entorno, pÃ¡nico,
      llamadas indirectas, pÃ¡nico aritmÃ©tico y pureza (IR108/IR109) y se usa en
      `gen_c`, `genesis_build`, `gen_llvm_pipeline`, `gen_cli`, `diagnostico`
      y el agente; `optimiza_ssa` verifica la SSA resultante con efectos.
      Medido actual: 69 pruebas de efectos, 76 del optimizador y 85 IR vÃ¡lidas +
      45 negativos + 5 regresiones CFG + 10 de efectos + 4 temporales. La revisiÃ³n de la etapa
      corrigiÃ³ `rt` vÃ¡lido, dominancia de `setindex` dinÃ¡mico, asignaciones
      compuestas no numÃ©ricas, cadenas SSA y alcance de la DCE SSA por funciÃ³n.
- [x] Etapa 2: memoria mutable indexada segura (`a[i] = v`, campos anidados,
      lÃ­mites en compilaciÃ³n y ejecuciÃ³n) y ownership mÃ­nimo (raÃ­z `mut`
      explÃ­cita, sin destinos temporales, copia por valor sin alias mutables);
      ampliado despuÃ©s con referencias `&T`/`&mut T`, NLL, retorno de
      referencias de origen verificado y COPY/MOVE; cubierto por
      `tests/correr_memoria.py` 86/86 y `tests/correr_referencias.py` 169/169
      (golden de tipos IR 84/84; ver `docs/ESTADO_REAL.md`).
- [ ] Etapa 3: runtime portable de hilos/tareas y `parallel for` con anÃ¡lisis
      de carreras; solo se paraleliza lo demostrado seguro.
- [ ] Tensores nativos, autodiferenciaciÃ³n forward/reverse, operaciones,
      cuantizaciÃ³n/precisiÃ³n mixta, KV cache y atenciÃ³n eficiente.
- [ ] Concurrencia segura: async/await, tareas, hilos, canales, atomics,
      work stealing y runtime escalable; integrarla con ownership.
- [~] Ecosistema: paquetes locales con `genesis.json`, `std::math`/`std::io`, LSP completo, MCP propio con diez herramientas, API de AST, reparaciÃ³n/refactorizaciÃ³n y explicaciones verificadas, formateador y CLI con `profile`/cachÃ©/PGO/LTO. Faltan debugger real, profiler dedicado, documentaciÃ³n automÃ¡tica, resoluciÃ³n de paquetes por red y biblioteca estÃ¡ndar amplia.
- [~] Bucle IA verificado integrado en el pipeline: `gen_ia_loop.py` valida equivalencia y compilador de las propuestas de `ia_verificada.py`, aplica las reglas seguras en `optimiza_ssa` y la CLI informa las reglas aceptadas/rechazadas.
- [~] IA programadora autÃ³noma con verificaciÃ³n obligatoria: ciclo completo integrado en `gen_agente.py` (escribe o parte de un borrador, compila C/LLVM/SSA, ejecuta pruebas reales, lee errores y se corrige con modelo OpenAI-compatible o reparaciÃ³n local verificada hasta pasar; CLI `agent` y MCP `genesis_agent`); sin declarar Ã©xito sin tests. Faltan agentes especializados, planificaciÃ³n de proyectos multiarchivo y empaquetado.
- [ ] AutooptimizaciÃ³n con bÃºsqueda, benchmarking estadÃ­stico y verificaciÃ³n de
      equivalencia; conservar la mejor variante solo si es correcta.

## Reglas de ejecuciÃ³n

- Un ciclo = una mejora concreta, con diseÃ±o, cÃ³digo, pruebas, regresiones,
  posible mediciÃ³n y documentaciÃ³n.
- No romper las suites existentes ni borrar tests para pasar.
- No inventar resultados ni declarar implementado lo que solo estÃ¡ diseÃ±ado.
- No hacer cambios destructivos ni alterar instalaciones externas.


## Compilador autocomoilado IA (decision de Kuki, 24/12/2026)

La migracion a GENESIS no se hace a teclado: la hace el bucle IA verificado (gen_agente /
gen_ia_loop + modelo local), por piezas y con paridad obligatoria contra el compilador Python:

- [ ] Por piezas: lexer -> parser/AST -> semantica/tipos -> IR/verificador -> backends.
      Cada pieza la escribe el bucle IA EN GENESIS.
- [ ] Paridad obligatoria con el Python de referencia: mismos .gen -> misma IR, mismo rc y
      misma salida, en las 4 vias.
- [ ] Nada entra sin check + 4 vias + diferencial + suites; la IA propone, la verificacion dispone.
- [ ] Autoanalisis: el compilador ya en GENESIS detecta el fallo, propone parche, se verifica y
      se aplica; si no pasa, REVERSION.
- [ ] Catraca: cada pieza que pasa queda y sostiene la siguiente.
- [ ] Prohibido el cheque en blanco: no valen "soluciones" que encojan el programa (287->5 lineas)
      ni que no pasen la prueba de paridad.
- [ ] Cierre: stage1 (GENESIS compila el compilador GENESIS) + identidad de salida al recompilarse.
- [ ] Condicion de disparo: cuando todo este en verde y medido (carencias 15/15 actuales y P0-P6 en verde).


## Fisica, precision y computo heterogeneo (pedido de Kuki, 24/12/2026)

- [ ] f32 en Vec<T> (hoy Vec solo admite i32, str, f64): "Vec<f32>: tipo de elemento no soportado".
- [ ] Fisica en GENESIS en f32 y f64: particulas/SPH propios (base: examples/sangre_sph.gen,
      rejilla 4x4 con next; y la sangre 2048 con gpu(cuda) a ~11.000 fps en la RTX 5070).
- [ ] Multihilo en CPU: async/await, tareas, hilos, atomics, parallel for, runtime (P1).
- [ ] gpu(cuda) general: hoy solo c[i] = a[i] OP b[i] con arrays fijos; anadir bucles, mas
      operaciones y Vec (hoy con Vec: ErrorIR [IR040] gpu_map invalido).
- [ ] FFI C (extern "C"/bind) para librerias C; con eso, PhysX SDK (NVIDIA, BSD-3) si se quiere:
      contactos, ragdolls, vehiculos. Hasta entonces, fisica escrita en GENESIS.
- [ ] (bug abierto) IR041 slot duplicado: dos 'for i' o dos 'let c' en la misma funcion.

