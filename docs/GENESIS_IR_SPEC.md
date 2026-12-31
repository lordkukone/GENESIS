# GENESIS_IR_SPEC v0.1

IR de GENESIS sobre MLIR (propuesta). Autor: Xoxete · 20/12/2026.

> **Aviso de estado real:** esta especificacion MLIR NO esta implementada.
La IR real es textual de tres direcciones: tipada en `src/ir/gen_ir.py`, con
CFG y dominancia (`gen_cfg.py`), SSA con nodos `phi` (`gen_ssa.py`) y
verificador de invariantes (`gen_verificador.py`). El detalle y los limites
estan en `docs/ESTADO_REAL.md` y `docs/P1_IR_TIPADA_SSA.md`.

## Dialectos propios
```
genesis.core .... tipos, funciones, control de flujo, modulos
genesis.mem ..... asignacion, prestamos, arena, crudo
genesis.tensor ... tensores, layouts, matmul, softmax, atencion
genesis.gpu ...... kernels, threads, shared, barreras, streams
genesis.rt ....... rayos, BVH, intersecciones, oclusion
genesis.async .... tareas, canales, await, spawn
genesis.effects .. efectos (io, gpu, unsafe) para el analisis
```

## Tipos base
```
!g.i8 !g.i16 !g.i32 !g.i64 !g.u8 ... !g.f16 !g.bf16 !g.f32 !g.f64
!g.tensor<f16, [1024, 1024], layout = row_major>
!g.slice<T>  !g.ref<T>  !g.mutref<T>  !g.arena<T>
!g.ray<f32>  !g.bvh
```

## Operaciones principales (ejemplos)
```
g.func @nombre(%a: !g.i32) -> !g.i32
g.if / g.for / g.while / g.match
g.call @otra
g.matmul %a, %b : tensor<f16,[M,K]> x tensor<f16,[K,N]> -> tensor<f16,[M,N]>
g.softmax %x
g.attn %q, %k, %v
g.kernel @mm(%a, %b, %c) { gpu.block<%bx, %by> { g.tensor.mma ... } }
g.raytrace %escena, %rayo -> !g.hit?
g.spawn @tarea(%dato) -> !g.task
g.await %tarea
```

## Invariantes
- Todo valor tiene tipo. Sin conversiones implícitas.
- Los tensores llevan layout explícito (importante para mma y tensor cores).
- Las operaciones `g.rt.*` solo existen donde hay geometría.
- Los kernels GPU se marcan con su espacio de memoria (global/shared/register).
- Efectos anotados por operación; el análisis los agrega por función.

## Pases (pipeline inicial)
```
1. genesis.core:  canonicalizacion, inlining, construccion de SSA
2. genesis.mem:   verificacion de prestamos, elision de copias
3. genesis.tensor: fusion de matmul+sesgos, seleccion de layout
4. genesis.gpu:   reparto de bloques/hilos, vectorizacion, mma cuando aplica
5. genesis.rt:    construccion de BVH, especializacion
6. lower a LLVM dialect -> LLVM IR ; lower a NVVM -> PTX
7. planificador: anota destino (cpu/cuda/tensor/rt) segun capacidades reales
```

## Verificación
- Cada pase con sus tests de ida y vuelta.
- `parse(print(ast)) == ast` para la interfaz textual.
- Property-based testing en las transformaciones de la IR.
