# GENESIS_ARCHITECTURE v0.1

Arquitectura modular del ecosistema GENESIS. Autor: Xoxete · 20/12/2026 · Para aprobación de Kuki.

> **Aviso de estado real:** este documento describe la arquitectura objetivo.
No hay MLIR ni los modulos `genesis-*` de abajo; no hay scheduler, runtime ni
autopilot completo integrados (el ciclo basico del agente programador esta en
`src/tools/gen_agente.py`). La estructura real esta en `docs/ESTADO_REAL.md`:
src/parser, src/semantica, src/ir y src/compiler.

## Visión
Un solo lenguaje con doble interfaz (texto + AST), una IR propia, un compilador nativo que reutiliza lo maduro (LLVM/MLIR) y un runtime que decide en qué unidad de hardware corre cada tarea: CPU, CUDA Cores, Tensor Cores o RT Cores - detectando las capacidades REALES de cada GPU.

## Módulos
```
genesis-language ..... sintaxis, tipos, semantica          G:\GENESIS\src\language
genesis-parser ....... lexer, parser, AST canonico         src\parser
genesis-ir ........... IR propia sobre MLIR (dialectos)    src\ir
genesis-compiler ..... optimizacion, lowers, codegen       src\compiler
genesis-cpu .......... backend x86-64 (via LLVM)           src\backends\cpu
genesis-cuda ......... backend CUDA (NVPTX + NVRTC)        src\backends\cuda
genesis-tensor ....... mma / CUTLASS / wmma                src\backends\tensor
genesis-rt ........... geometria, BVH, OptiX/DXR           src\backends\rt
genesis-runtime ...... memoria, streams, colas             src\runtime
genesis-scheduler .... planificador heterogeneo            src\scheduler
genesis-ai ........... API para modelos locales            src\ai
genesis-autopilot .... generar -> compilar -> probar -> corregir  src\autopilot
genesis-learning ..... experimentacion y memoria tecnica   src\learning
genesis-knowledge .... base de conocimiento versionada     src\knowledge
genesis-engine ....... motor de videojuegos                src\engine
genesis-science ...... librerias cientificas               src\science
genesis-security ..... verificacion y sandbox             src\security
genesis-tools ........ CLI, LSP, formateador, debugger     src\tools
```

## Decisiones técnicas (justificadas)
1. **Reutilizar LLVM/MLIR** en vez de inventar un backend: décadas de optimización hechas. GENESIS aporta su frontend, su IR de alto nivel y sus dialectos propios.
2. **IR sobre MLIR** con dialectos: `genesis.core`, `genesis.tensor`, `genesis.rt`, `genesis.mem`, `genesis.async`. Así se pueden escribir transformaciones por dialecto.
3. **AST canónico JSON** como segunda interfaz: las IA generan AST y el parser valida con round-trip.
4. **Planificador heterogéneo** con perfilado: elige CPU/CUDA/Tensor/RT midiendo, no adivinando. Aprende con cada ejecución.
5. **Backends por capacidad**: Blackwell (SM120: bf16, fp8, nvfp4, mma) vs Turing (SM75: fp16, int8, sin bf16). El backend consulta `torch.cuda.get_device_capability` o `cudaDeviceGetAttribute`.
4 GPUs en 2 nodos: el scheduler distingue LOCAL vs REMOTO; nunca presenta VRAM remota como unificada.
6. **Autopilot con verificación**: ningún cambio se da por bueno sin compilar, ejecutar y pasar tests. Reversión de cambios disponible.
7. **Aprendizaje verificable**: cada conocimiento guarda origen, fecha, hardware, condiciones y nivel de confianza.

## Flujo de compilación
```
texto -> parser -> AST -> semantica/tipos -> GENESIS IR (MLIR)
      -> optimizaciones -> lower a LLVM IR / NVVM / SPIR-V
      -> binario CPU o modulo CUDA
      -> runtime decide donde ejecutar (CPU/GPU/tensor/rt)
```

## Hardware objetivo
```
CPU:  x86-64 (i9-10900K, i7-12700) · ARM64 como objetivo futuro
GPU:  RTX 5070 · RTX 5060 Ti (Blackwell SM120) · 2x RTX 2080 Ti (Turing SM75)
Nodos: 2 PCs por LAN - trabajos distribuidos, no memoria compartida
```

## Riesgos principales
```
1. Alcance gigante -> se avanza por fases con criterios de aceptación.
2. Motor AAA -> se construye incremental; lo realista primero.
3. Autoevolucion -> siempre con aprobacion humana, tests y reversion.
4. Muchos componentes -> interfaces claras y documentadas desde el dia 1.
5. "Prometer de mas" -> ninguna capacidad se documenta como hecha sin prueba.
```

## Estado de los documentos
```
[x] GENESIS_LANGUAGE_SPEC
[x] GENESIS_ARCHITECTURE (este)
[ ] GENESIS_COMPILER_DESIGN
[ ] GENESIS_IR_SPEC
[ ] GENESIS_RUNTIME_DESIGN
[ ] GENESIS_NVIDIA_GPU_ARCHITECTURE
[ ] GENESIS_TENSOR_CORES_DESIGN
[ ] GENESIS_RT_CORES_DESIGN
[ ] GENESIS_HARDWARE_COMPATIBILITY
[ ] GENESIS_AI_SPEC
[ ] GENESIS_AUTOPILOT_SPEC
[ ] GENESIS_SELF_LEARNING_SPEC
[ ] GENESIS_KNOWLEDGE_BASE
[ ] GENESIS_GAME_ENGINE_SPEC
[ ] GENESIS_SCIENCE_SPEC
[ ] GENESIS_SECURITY
[ ] GENESIS_ROADMAP
[ ] GENESIS_BENCHMARK_PLAN
[ ] GENESIS_DEPENDENCIES_AND_LICENSES
[ ] GENESIS_RISK_REGISTER
```
