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
1. SSA en la IR ..................... hecho en rama P1 (gen_ssa.py, nodos phi); falta llevar el optimizador a SSA
2. E-GRAPHS (equality saturation) ... egg/egglog: explorar todas las variantes a la vez
3. AUTO-TUNING de kernels GPU ...... probar tamanos de bloque y MEDIR
4. Superoptimizacion (Souper/STOKE) . secuencia optima de instrucciones
5. Polyhedral (Polly) .............. optimizar bucles anidados
6. IA verificada (autopilot) ....... la IA propone, el compilador verifica

## P1 - estado real (actualizado 26/12/2026, rama buffy/p0-ssa-completa, base feat/genesis-arquitectura-10)
Medido el 26/12/2026 en 30 suites, todas en verde: 108 ficheros `.gen` de prueba en `tests/programas`
(85 válidos: 84 con `main` y `lib.gen` saltado, + 23 tests de error; 111 `.gen` en `tests/`) = 108/108 en C y 108/108 en LLVM con 9/9 regresiones LLVM; 108/108 por
SSA+LLVM con 39 nodos phi, 5/5 regresiones SSA y 22/22 regresiones SSA de valores (structs, arrays, closures y fn; sin `slot`/`load`/`store`); 108/108 en diferencial C vs LLVM vs SSA;
verificador 85/85 IR validas, 45 casos invalidos rechazados, 5 regresiones CFG, 10 regresiones de efectos y 4 temporales;
optimizador 76/76 (plegado entero/bool/flotante/casts en SSA, alias y `phi` triviales, DCE a punto fijo con `phi`, inlining encadenado de un bloque, DCE con efectos en slots y SSA, verificación de efectos, compatible sin efectos); constantes 100/100;
genericos y structs genericos 119/119;
`Option`/`Result` 53/53; enums y patrones 147/147 (con métodos en `impl` de enums genéricos, acceso/destructuring de tuplas y variantes anidadas en variantes/structs/tuplas/Option/Result); efectos 69/69; memoria y ownership 48/48; buffering GPU 56/56; Vulkan 21/21 en la corrida del 26/12/2026;
verificador AST 17/17; fuzzing 29/29 (con enums/match generados, negativos y fuzzer diferencial C/LLVM/SSA/SSA-opt de SSA crudo vs SSA-opt); tipos comunes 32/32; tipos IR 10/10 (golden 84/84); referencias 141/141 y lifetimes 32/32;
span OK. Constantes incluye IR104, desplazamientos sin UB y panicos de desplazamientos y
casts flotante→i32 en C/LLVM/SSA.
Implementado: IR tipada (i32/f32/f64/bool/str/struct/array), casts `as`, CFG,
dominadores, SSA con phi (gen_ssa.py), verificador de invariantes (gen_verificador.py),
modulos locales (`use` carga `modulo.gen` del mismo directorio), lambdas sin captura,
funciones como valor en parametros y variables locales `fn`, monomorfizacion de funciones,
metodos, traits y structs genericos, `Option`/`Result` con `?`, enums generales con
`match` exhaustivo, metodos en `impl` de enums genericos y patrones de structs/variantes con `..`, trait/impl estaticos,
limites de arrays comprobados en compilacion/verificador/ejecucion, asignacion indexada mutable y de campos anidados con limites y ownership minimo (raiz mut, sin alias mutables), validacion de
`break`/`continue`/`return`, seguridad aritmética con desplazamientos sin UB, efectos y
alias por raiz con seguridad de bucles y DCE del optimizador asistida por efectos
(pureza, escrituras y pánico aritmético en slots y SSA, conservando pánico potencial), verificador de IR con contraste de efectos IR108/IR109, verificador AST, fuzzing determinista, mapas de
tipos unificados, buffering CUDA en backend directo, backend grafico Vulkan independiente,
`argv(i)` y benchmark de ejecucion/memoria C vs LLVM vs SSA+LLVM (`benchmarks/bench_ejecucion.py`).
Pendiente (no implementado): MLIR, prestamos/lifetimes completos (referencias y NLL minimos ya existen), async/await/hilos/canales,
paquetes/biblioteca estandar/enlazado general, closures con captura, retorno de tipo
`fn`, tipos `fn` anidados o en arrays/structs, traits con despacho dinamico, associated
types, const generics, funciones/metodos genericos como valor, GPU/Tensor/RT en la IR,
auto-optimizacion SSA/inlining/vectorizacion, comparacion de ejecucion frente a
C/C++/Rust/Zig nativos, LSP/formateador completos, debugger/profiler/PGO/autopilot real y
e-graphs/superoptimizador/STOKE/IA verificada integrados.
Ver docs/ESTADO_REAL.md.
