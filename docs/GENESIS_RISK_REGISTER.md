# GENESIS_RISK_REGISTER v0.1

Autor: Xoxete · 20/12/2026. Riesgos con mitigacion.

```
ID  RIESGO                                     IMPACTO  MITIGACION
R1  Alcance demasiado grande                  ALTO     Fases con criterio de aceptacion.
R2  Prometer y no demostrar                  ALTO     Regla: nada se documenta sin prueba.
R3  Turing sin bf16 -> lento                 MEDIO    Backend elige fp16/int8 en SM75.
R4  VRAM repartida entre PCs mal usado       ALTO     Nodo local vs remoto, nunca unificar.
R5  Cuatro GPUs peleando por el mismo trabajo MEDIO   Cola unica con planificador.
R6  Licencia de un modelo que no permite uso ALTO     Comprobacion ANTES de bajar (ya paso
                                                      con Vidu S3 y H3: UE excluida).
R11 RAM agotada al cargar modelos grandes    MEDIO    Cargar por mmap / en GPU; liberar antes.
R7  Autoevolucion rompe el compilador        ALTO     Aprobacion humana + tests + reversion.
R8  Motor AAA inalcanzable                  MEDIO    Fases jugables primero; sin prometer.
R9  Dependencias abandonadas                MEDIO    Preferir LLVM/MLIR (mantenidas).
R10 Secretos filtrados                      ALTO     Nunca tokens en codigo; rotar si pasan.
```

## Riesgos ya materializados hoy (para aprender)
- R3: medido - el SAM bf16 en la 2080 Ti va a 54 s/frame.
- R4: medido - configs con rutas J:/K: en el i7 rompian el arranque.
- R11: medido - MemoryError cargando Helios con el PC cargado.
- R10: hay tokens hf_ en texto claro en varios archivos (pendiente moverlos a un gestor).
