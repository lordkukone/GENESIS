# Biblioteca `lib.gen` (Stage1)

`tests/programas/lib.gen` es una biblioteca GENESIS real: no tiene `main` y no
se ejecuta como programa. Define `fn triple(x: i32) -> i32 = x * 3`.

## Prueba permanente

```text
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_biblioteca.py
```

La prueba `stage1/paridad_biblioteca.py` comprueba:

1. Stage0 valida `lib.gen` con `gen_cli.py check` (`rc=0`).
2. Stage1 (construido desde `stage1/compilador.gen`) compila `lib.gen` por su
   índice de `tests/programas/_indice.txt` y emite C sin `main`.
3. El C de Stage1 compila como objeto con `gcc -c` y se enlaza con un
   consumidor C que llama `triple(14)`; el ejecutable debe devolver `42` y
   `rc=0`.

Resultado medido el 2027-01-01 en Windows: `LIB lib.gen Stage1->C bytes=570
objeto=enlazado=True triple(14)=42 rc=0`, `TOTAL=1 OK=1 FALLOS=0
MARCADOR_BIBLIOTECA=1/1`. Con los 84 programas válidos y los 23 rechazos
exactos, el corpus queda cubierto en 108/108 entradas (107 ejecutables +
`lib.gen` como biblioteca).

Copyright 2026-2027 Ramon Manzanera Rodriguez
