# Marcador Stage1

Fecha: 2026-12-31
Rama: `buffy/p0-ssa-completa` (base `e9a77f6`)

Ver `MARCADOR_STAGE1.md` para la definición congelada y la evidencia completa.

## Estado medido

- Válidos con paridad Stage1: **39/108** (`PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_c.py --jobs 8` -> `TOTAL=39 OK=39 FALLOS=0 MARCADOR=39/108`; sello 31/12/2026; lista nominal completa en `MARCADOR_STAGE1.md`; hash de `objetivo_c.txt` `87c5d48a67c6dcd7a5bd3e063b41f99e43012bf189ba0c93bd67b05d34f89abe`).
- Rechazos `error_*.gen` exactos: **23/23** (`PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_rechazos.py` -> `TOTAL=23 EXACTOS=23 DISTINTOS=0 ACEPTA=0 SIN_SALIDA=0 RECHAZOS=23/23`; sello 31/12/2026); sin rechazos distintos.
- Total del marcador: **62/108** (39 válidos + 23 rechazos).
- Runtime minimo con paridad Python: `PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_stdlib_rt.py` -> `PARIDAD EXACTA en 23 bloques/helpers de runtime`, `TOTAL=23 FALLOS=0`.
- Batería completa Windows (sello 31/12/2026): `PYTHONDONTWRITEBYTECODE=1 python tests/correr_suites.py` -> `32/32 suites en verde · 0 opcionales omitidas · 0 con fallos` (`correr_agentes.py` 115/115; `correr_tipos_ir.py` 10/10 golden IR/C/LLVM 84/84; `correr_matmul.py` 13/13 en RTX 5070).
- `stage1/objetivo_c.txt` contiene los 39 programas y `stage1/paridad_c.py` no lo modifica.

## Pendiente de Stage1

- Faltan 46/108 válidos; los 23 rechazos ya son exactos.
- Stage2/Stage3, Python fuera del PATH y CI verde Windows/Linux siguen pendientes de verificar.
