# GENESIS_ROADMAP v0.1

Autor: Xoxete · 20/12/2026. Cada fase con entregable y criterio para avanzar.

> **Aviso de estado real:** este roadmap describe objetivos. Que una fase figure
> aqui no significa que este implementada. Lo medido y lo pendiente esta en
> `docs/ESTADO_REAL.md`.

```
F0 Auditoria tecnica y hardware        ENTREGABLE: este conjunto de docs.
                                      CRITERIO: aprobacion de Kuki.
F1 Arquitectura universal            ENTREGABLE: GENESIS_ARCHITECTURE.
                                      CRITERIO: modulos e interfaces acordados.
F2 Especificacion del lenguaje       ENTREGABLE: LANGUAGE_SPEC v0.1.
                                      CRITERIO: sintaxis y tipos definidos.
F3 Lexer, parser, AST y tipos        ENTREGABLE: parsea y valida programas de ejemplo.
                                      CRITERIO: tests de ida y vuelta OK.
F4 Genesis IR                        ENTREGABLE: dialectos base y bajada desde AST.
                                      CRITERIO: verifica invariantes.
F5 Compilador CPU                    ENTREGABLE: "hola mundo" + aritmetica + bucles nativos.
                                      CRITERIO: binario ejecutable en Windows x86-64.
F6 Backend CUDA                     ENTREGABLE: kernel de suma de vectores.
                                      CRITERIO: mismo resultado que CPU (medido).
F7 Tensor Cores                     ENTREGABLE: matmul por mma.
                                      CRITERIO: verificado numerico + mas rapido medido.
F8 RT Cores                         ENTREGABLE: trazado de rayos de ejemplo.
                                      CRITERIO: hardware y respaldo software iguales.
F9 Runtime y planificador           ENTREGABLE: detectar GPUs, elegir unidad, medir.
                                      CRITERIO: las 4 GPUs categorizadas correctamente.
F10 APIs AI-native                  ENTREGABLE: AST JSON como entrada del compilador.
                                      CRITERIO: una IA local escribe un programa que compila.
F11 Autopilot                       ENTREGABLE: generar -> compilar -> probar -> corregir.
                                      CRITERIO: 1 programa nuevo de 50 lineas funcionando.
F12 Autoaprendizaje                 ENTREGABLE: base de conocimiento + bucle de experimentos.
                                      CRITERIO: 10 conocimientos verificados.
F13 Cientificas y multimedia        ENTREGABLE: minimos cuadrados CPU vs GPU.
                                      CRITERIO: resultados iguales, tiempo medido.
F14 Motor de videojuegos            ENTREGABLE: minijuego jugable.
                                      CRITERIO: F1-F7 del GAME_ENGINE_SPEC.
F15 Distribucion entre nodos        ENTREGABLE: trabajo en i9 + i7 por LAN.
                                      CRITERIO: mismo resultado que en un nodo.
F16 Optimizacion y madurez         ENTREGABLE: benchmarks vs C/C++/Python.
                                      CRITERIO: informe con cifras reales.
```

Regla: no se pasa de fase sin su criterio cumplido y documentado.

## TECNICAS EXPERIMENTALES ANADIDAS AL ROADMAP (21/12/2026)
Orden decidido con Kuki para hacer GENESIS "el mejor":
1. SSA en la IR ..................... hecho (gen_ssa.py, nodos phi) y optimizador SSA integrado (SCCP, CSE/GVN, DCE/phi, inlining de un bloque); faltan Memory SSA y phi multi-valor
2. E-GRAPHS (equality saturation) ... egg/egglog: explorar todas las variantes a la vez
3. AUTO-TUNING de kernels GPU ...... probar tamanos de bloque y MEDIR
4. Superoptimizacion (Souper/STOKE) . secuencia optima de instrucciones
5. Polyhedral (Polly) .............. optimizar bucles anidados
6. IA verificada (autopilot) ....... la IA propone, el compilador verifica

## P1 - estado histórico Stage0 (actualizado 28/12/2026; estado actual 31/12/2026: Stage1 39/108 válidos + 23/23 rechazos = 62/108 y Bloque 0 aplicado, ver README.md)
Medición histórica Stage0 (28/12/2026): 28 suites de CPU/CI del runner en verde y 0 fuera de los conteos verdes (32/32 suites en verde, incluido `correr_tipos_ir.py` con golden IR/C/LLVM 84/84; golden verificado el 31/12/2026). Estado actual 31/12/2026: Stage1 39/108 válidos + 23/23 rechazos = 62/108, Bloque 0 aplicado y tirada limpia Windows 32/32 suites en verde, ver `README.md`. Además hay 4 suites independientes: IA 12/12, lifetimes 32/32, Mapa<K,V> 18/18; matmul es de GPU/hardware. El corpus tiene 108 ficheros `.gen` de prueba en `tests/programas`
(85 válidos: 84 con `main` y `lib.gen` saltado, + 23 tests de error; 111 `.gen` en `tests/`); regresiones verdes: 9/9 LLVM, 5/5 SSA y 22/22 SSA de valores (structs, arrays, closures y fn; sin `slot`/`load`/`store`).
verificador 85/85 IR validas, 45 casos invalidos rechazados, 5 regresiones CFG, 10 regresiones de efectos y 4 temporales;
optimizador 76/76 (plegado entero/bool/flotante/casts en SSA, alias y `phi` triviales, DCE a punto fijo con `phi`, inlining encadenado de un bloque, DCE con efectos en slots y SSA, verificación de efectos, compatible sin efectos); constantes 100/100;
genericos y structs genericos 119/119;
`Option`/`Result` 53/53; enums y patrones 147/147 (con métodos en `impl` de enums genéricos, acceso/destructuring de tuplas y variantes anidadas en variantes/structs/tuplas/Option/Result); efectos 69/69; memoria y ownership 86/86 (con ownership, préstamos locales y COPY/MOVE, incluidas closures en parámetros, campos y arrays); buffering GPU 48/48; Vulkan 24/24 en la corrida del 27/12/2026;
verificador AST 17/17; fuzzing 29/29 (con enums/match generados, negativos y fuzzer diferencial C/LLVM/SSA/SSA-opt de SSA crudo vs SSA-opt); tipos comunes 32/32; referencias 169/169 y lifetimes 32/32;
span OK. Constantes incluye IR104, desplazamientos sin UB y panicos de desplazamientos y
casts flotante→i32 en C/LLVM/SSA.
Implementado: IR tipada (i32/f32/f64/bool/str/struct/array), casts `as`, CFG,
dominadores, SSA con phi (gen_ssa.py), verificador de invariantes (gen_verificador.py),
modulos locales (`use` carga `modulo.gen` del mismo directorio), lambdas sin captura,
closures con captura por valor y captura mutable por referencia (celdas heap), valores `fn` completos (retorno, structs, enums, arrays, Option/Result, `fn` anidados y lambdas como argumento),
funciones como valor en parametros y variables locales `fn`, monomorfizacion de funciones,
metodos, traits y structs genericos, `Option`/`Result` con `?`, enums generales con
`match` exhaustivo, metodos en `impl` de enums genericos y patrones de structs/variantes con `..`, trait/impl estaticos,
limites de arrays comprobados en compilacion/verificador/ejecucion, asignacion indexada mutable y de campos anidados con limites y ownership (raiz mut, sin alias mutables, COPY/MOVE y liberacion determinista por ambito de entornos/celdas no escapados), referencias `&T`/`&mut T`, prestamos locales con NLL y retorno de referencias con origen verificado, validacion de
`break`/`continue`/`return`, seguridad aritmética con desplazamientos sin UB, efectos y
alias por raiz con seguridad de bucles y DCE del optimizador asistida por efectos
(pureza, escrituras y pánico aritmético en slots y SSA, conservando pánico potencial), verificador de IR con contraste de efectos IR108/IR109, verificador AST, fuzzing determinista, mapas de
tipos unificados, buffering CUDA en backend directo, backend grafico Vulkan independiente,
`argv(i)` y benchmark de ejecucion/memoria C vs LLVM vs SSA+LLVM (`benchmarks/bench_ejecucion.py`).
Pendiente (no implementado): MLIR, lifetimes nominales/sintaxis de lifetime y borrow checker completo (hay referencias `&T`/`&mut T`, NLL, retorno de referencias con origen verificado, COPY/MOVE; golden de tipos IR actualizado, 84/84; ver `docs/ESTADO_REAL.md`), async/await/hilos/canales,
paquetes/biblioteca estandar/enlazado general, traits con despacho dinamico, associated
types, const generics, funciones/metodos genericos como valor,
auto-optimizacion SSA avanzada/vectorizacion, comparacion de ejecucion frente a
C/C++/Rust/Zig nativos, debugger/profiler dedicados, PGO de extremo a extremo, autopilot completo
y superoptimizador/STOKE/IA verificada avanzada; el mini e-graph y el bucle IA verificado estan integrados en `optimiza_ssa`.
Ver docs/ESTADO_REAL.md.
