# Marcador Stage1

Fecha: 2026-12-31
Rama: `buffy/p0-ssa-completa` (base `e9a77f6`)

Ver `MARCADOR_STAGE1.md` para la definición congelada y la evidencia completa.

## Estado medido

- Válidos con paridad Stage1: **21/108** (`PYTHONDONTWRITEBYTECODE=1 python -u stage1/paridad_c.py --jobs 8` -> `TOTAL=21 OK=21 FALLOS=0 MARCADOR=21/108`, 40,897 s).
- Rechazos `error_*.gen` exactos: **17/23** (`PYTHONDONTWRITEBYTECODE=1 python -u stage1/paridad_rechazos.py` -> `TOTAL=23 EXACTOS=17 DISTINTOS=6 ACEPTA=0 SIN_SALIDA=0 RECHAZOS=17/23`, 29 s); los 6 distintos están listados en `MARCADOR_STAGE1.md`.
- Arreglado el fallo grave `error_retorno_generico_falta.gen` (antes aceptado; ahora `SEM001 3:1 id__i32 declara -> i32 pero puede no retornar`).
- `stage1/objetivo_c.txt` contiene los 21 programas y `stage1/paridad_c.py` no lo modifica.

## Pendiente de Stage1

- Faltan 64/108 válidos y 6/23 rechazos exactos.
- `panico_en_funcion.gen` no está en los 21 válidos.
- Stage2/Stage3, Python fuera del PATH y CI verde Windows/Linux siguen pendientes de verificar.
