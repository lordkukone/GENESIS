# GENESIS_RUNTIME_DESIGN v0.1

Runtime de GENESIS. Autor: Xoxete · 20/12/2026.

> **Aviso de estado real:** diseno objetivo. No existe un runtime de GENESIS:
ni gestion de memoria con prestamos, ni scheduler heterogeneo, ni tareas,
ni multi-nodo. Ver `docs/ESTADO_REAL.md`.

## Responsabilidades
```
- Memoria: arena, heap, prestamos ya verificados en compilacion
- GPU: contextos por dispositivo, streams, eventos, pinned memory
- Tareas: cola local + cola distribuida entre los 2 nodos
- Transferencias: H2D / D2H asincronas, cero copias cuando se pueda
- Deteccion de hardware: GPUs, compute capability, VRAM, unidades
- Perfilado: tiempos por operacion y eleccion de unidad
- Recuperacion: reintentos, aislamiento de fallos por GPU
```

## Planificador heterogeneo (nucleo)
Para cada operacion candidata:
1. Consulta las unidades disponibles y sus capacidades reales.
2. Estima coste en cada una (modelo + mediciones historicas).
3. Elige el destino: CPU / CUDA / Tensor / RT.
4. Ejecuta y MIDE.
5. Guarda el resultado en la base de conocimiento (aprende).

Regla de oro: nunca elegir por fe - elegir por medicion, y si no hay medicion, medir.

## Multi-nodo
```
Nodo local ....... todas las GPUs del i9 (o i7)
Nodo remoto ...... trabajos por LAN (HTCondor / Ray / cola propia)
La VRAM remota JAMAS se presenta como local.
```

## Ejecucion segura
- Sandbox para trabajos del autopilot.
- Limites de memoria y tiempo por trabajo.
- Un trabajo de una GPU no tumba a las otras.

## API minima (borrador)
```genesis
runtime::gpus() -> [Gpu]
runtime::ejecutar(op, destino) -> Result
runtime::perfilar(op) -> Medida
runtime::aprender(medida)
```
