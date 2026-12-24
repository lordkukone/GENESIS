
## Compilador
[x] lexer parser AST canonico tipos IR 3 direcciones optimizaciones
[x] backend C (gcc) · backend LLVM (clang) · CUDA (nvcc)
[x] plegado const · copias · DCE · e-graphs · superopt · STOKE · IA verificada · auto-tuning
[x] SSA completa de valores (todos los slots promovidos; struct/array/fn con `zero`, `setfield`/`setindex` funcionales, `phi P`/`phi array__...`/`phi fn` y `call %valor`; sin `slot`/`load`/`store`; verificador IR105–IR107 y 11/11 regresiones SSA de valores)
[ ] verificador formal de IR · alias analysis · memory SSA
[ ] PGO (intento fallido, pendiente) · vectorizacion propia · polyhedral (Polly)
[ ] MLIR de verdad (necesita LLVM dev)
[ ] mensajes de error con linea y columna exactas en todos

## GPU
[x] gpu(cuda) -> kernel CUDA · gpu(tensor) -> wmma · rt { } parseado
[x] Tensor medido: 9.606 -> 14.918 GFLOPS (regtile) · cuBLAS 37.793
[x] int8: 11,2 TOPS propios · cuBLAS 148,5 · RT OptiX optixTriangle OK
[x] doble/triple buffer adaptable en biblioteca CUDA y `gpu(cuda)` (single/double/triple/adaptive; politicas throughput/latency/stability; reeval con histeresis; 47/47 pruebas)
[ ] integrar buffering en IR/runtime del lenguaje · tiles 128 · CUTLASS
[ ] rt { } con codegen OptiX dentro del pipeline
[ ] thread index / grid / block / shared / barreras expuestos al lenguaje
[ ] planificador heterogeneo CPU/GPU/Tensor/RT

## Runtime
[ ] runtime propio · planificador multi-nodo · errores recuperables
[x] suma entre 4 GPUs de 2 PCs (manual)

## Herramientas
[ ] LSP · formatter · debugger · profiler · gestor de paquetes · stdlib
[ ] documentacion automatica · autopilot real · self-evolving

## Ecosistema
[ ] biblioteca estandar · red · ficheros · JSON · base de datos · graficos
[ ] motor AAA · editor visual · assets pipeline
[ ] LoRA de GENESIS entrenada para Qwen4
