# Marcador Stage1

Fecha: 2026-12-31
Rama: `buffy/p0-ssa-completa` (base `e9a77f6`)

Ver `MARCADOR_STAGE1.md` para la definición congelada y la evidencia completa.

## Estado medido

- Válidos con paridad Stage1: **22/108** (`PYTHONDONTWRITEBYTECODE=1 python -u stage1/paridad_c.py --jobs 8` -> `TOTAL=22 OK=22 FALLOS=0 MARCADOR=22/108`, 43 s; sello 31/12/2026; incluye los 21 anteriores y `dos_structs.gen`).
- Rechazos `error_*.gen` exactos: **23/23** (`PYTHONDONTWRITEBYTECODE=1 python -u stage1/paridad_rechazos.py` -> `TOTAL=23 EXACTOS=23 DISTINTOS=0 ACEPTA=0 SIN_SALIDA=0 RECHAZOS=23/23`, 31 s; sello 31/12/2026); sin rechazos distintos.
- Arreglado el fallo grave `error_retorno_generico_falta.gen` (antes aceptado; ahora `SEM001 3:1 id__i32 declara -> i32 pero puede no retornar`).
- `stage1/objetivo_c.txt` contiene los 22 programas y `stage1/paridad_c.py` no lo modifica.

## Pendiente de Stage1

- Faltan 63/108 válidos; los 23 rechazos ya son exactos.
- `panico_en_funcion.gen` no está en los 21 válidos.
- Stage2/Stage3, Python fuera del PATH y CI verde Windows/Linux siguen pendientes de verificar.
