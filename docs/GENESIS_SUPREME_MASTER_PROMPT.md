# GENESIS SUPREME - MASTER PROMPT (de Kuki)

> El texto original exacto está en la memoria de KUKIA (opencode.db).
> Este documento es su especificación condensada y operativa, aprobada por Kuki el 21/12/2026.

## 1. Misión absoluta
GENESIS = el lenguaje universal del ecosistema KUKIA. No un prototipo: lenguaje real
con compilador propio, IR, optimizador, runtime, depurador, herramientas y ejecución nativa.
Competir con los mejores y demostrar superioridad con benchmarks reproducibles.

## 2. Cinco principios
1. Máxima facilidad de programación.
2. Máxima eficiencia de ejecución.
3. Máxima capacidad de paralelización.
4. Máxima compatibilidad con hardware moderno.
5. Máxima facilidad de comprensión y generación por IA.

## 3. GENESIS CORE (sintaxis, innegociable lo existente)
module · struct · fn (bloque y forma corta) · i32 str bool void · structs propios · [i32]
let mut if else for while return println lee
+ - * / == != < > <= >= && || ! llamadas · p.campo · v[indice]
gpu(cuda) { } · gpu(tensor) { }
REGLA: no romper el código existente; ampliaciones documentadas y probadas.

## 4. Compilador por etapas
lexer -> parser -> AST -> semántica -> tipos -> GENESIS IR -> optimizador -> backend -> ejecución.
Con errores precisos, módulos, linker, depurador, perfilador y tests.
LLVM/MLIR como referencia e integración; identidad propia.

## 5. IR universal
Independiente del lenguaje y del hardware: escalar, vectores, matrices, tensores,
paralelismo, memoria, sincronización, gráficos, IA. Determinista, serializable, inspeccionable.

## 6. Autopilot de optimización
Paralelizar lo paralelizable, fusionar, reutilizar, decidir CPU/GPU/Tensor/RT,
reducir transferencias. Const folding, DCE, CSE, unrolling, fusión de bucles, SIMD,
inlining, análisis de dependencias, kernel fusion, optimización por perfiles.
Siempre respetando la semántica.

## 7. Multi-GPU real
CUDA/PTX, NVLink si existe, PCIe, P2P si compatible, memoria distribuida, streams,
balanceo y planificación. Detectar arquitectura, VRAM, precisión y ancho de banda.
NUNCA asumir que usar todas las GPUs es más rápido.

## 8. Tensor Engine
FP64 a INT4, matmul, convoluciones, atención, reducciones, disperso.
Tensor Cores SOLO cuando de verdad corresponda. Benchmarks CPU/GPU/Tensor/multi-GPU.

## 9. AI-native
AST e IR estructuradas, errores estructurados, herramientas para agentes:
leer, comprender, crear, modificar, probar, detectar, reparar, medir, optimizar y verificar.
La IA trabaja sobre estructuras semánticas, no texto a ciegas. Integración LSP/MCP.

## 10. Self-evolving (supervisado)
Autoanálisis, propuestas, parches, benchmarks y regresiones. NADA entra en producción sin
tests, revisión y reversión. Aprende de resultados medidos, no de suposiciones.

## 11. Motor AAA
2D/3D, rasterizado, ray tracing, path tracing, GI, física, animación, partículas, audio,
IA de NPC, streaming, multijugador y editor. RT Cores y Tensor Cores solo en lo compatible.

## 12. Motor de memoria
Stack/heap, ownership/borrowing, RAII, pools, allocators, pinned, unified, VRAM y distribuida.
Sin buffer overflow, use-after-free, double free, data races, leaks ni accesos fuera de rango.

## 13. Motor de concurrencia
Threads, tasks, async/await, work stealing, pools, paralelismo de datos y tareas,
atomics, canales y scheduling, con comportamiento correcto y predecible.

## 14. Biblioteca universal + gestor de paquetes
Math, colecciones, strings, ficheros, red, compresión, criptografía, serialización, JSON,
base de datos, threading, async, GPU, Tensor, AI, gráficos, audio, vídeo, física, ML.
Paquetes con versiones, integridad, licencias, caché y seguridad.

## 15. Toolchain
genesis compiler · runtime · debugger · profiler · formatter · package manager ·
test · benchmark · optimizer · documentación · language server.

## 16. Seguridad
Tipos, límites, análisis estático, sanitizers, permisos, fuzz, pruebas diferenciales.
El código generado por IA NO es de confianza hasta pasar las comprobaciones.

## 17. Hardware KUKIA (laboratorio real)
5070 12 GB · 5060 Ti 16 GB · 2080 Ti 22 GB · 2080 Ti 11 GB · i9-10900K · i7-12700.
Local-first. No modificar instalaciones, drivers, CUDA, BIOS o red sin autorización.

## 18. Benchmarks (la superioridad se demuestra)
Contra C, C++, Rust, Zig, Python+NumPy, CUDA C++. 15 categorías, código y metodología
públicos, sin benchmarks artificiales que favorezcan a GENESIS.

## 19. Fases
1 CORE · 2 IR · 3 GPU · 4 Autopilot · 5 Multi-GPU · 6 AI-native · 7 Universal ·
8 AAA · 9 Self-evolving. Cada fase con entregables verificables.

## 20. Reglas de trabajo
No inventar · no afirmar sin implementar · no sustituir medidas por estimaciones ·
no romper compatibilidad sin documentar · no avanzar con errores críticos ·
documentar todo · mantener siempre una versión estable funcional.

## 21-22. Objetivo final y primer encargo
"ONE LANGUAGE. EVERY MACHINE. EVERY DOMAIN. BUILT FOR HUMAN AND ARTIFICIAL INTELLIGENCE."
Primer encargo: auditar, identificar lo real, diseñar, plan de migración y FASE 1 CON CÓDIGO.

## Estado real de GENESIS hoy (21/12/2026)
Ver docs/GENESIS_ARCHITECTURE.md y el repo: https://github.com/lordkukone/GENESIS
18/18 tests en C y LLVM · CUDA y Tensor Cores desde el lenguaje · RT via OptiX.
