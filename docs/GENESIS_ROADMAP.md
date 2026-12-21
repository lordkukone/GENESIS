# GENESIS_ROADMAP v0.1

Autor: Xoxete · 20/12/2026. Cada fase con entregable y criterio para avanzar.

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
1. SSA en la IR ..................... base de todo (hoy son slots en memoria)
2. E-GRAPHS (equality saturation) ... egg/egglog: explorar todas las variantes a la vez
3. AUTO-TUNING de kernels GPU ...... probar tamanos de bloque y MEDIR
4. Superoptimizacion (Souper/STOKE) . secuencia optima de instrucciones
5. Polyhedral (Polly) .............. optimizar bucles anidados
6. IA verificada (autopilot) ....... la IA propone, el compilador verifica

## P1 - conclusion sobre SSA manual (21/12/2026)
Comprobado: gcc y LLVM aplican mem2reg (SSA) solos sobre la IR basada en slots.
Implementar SSA con phi a mano en GENESIS no mejora el binario de forma medible
(ya empata con C). El valor real de P1 se ha conseguido en la parte TIPADA de la IR:
opcodes de float (fadd/fcmp...), tipos de slot (i32/f32/bool/str/struct/array)
y seguimiento de tipos en los backends C y LLVM.
Siguiente paso de P1: paridad completa de la suite LLVM con la de C.
