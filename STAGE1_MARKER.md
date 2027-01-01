# Marcador Stage1

Fecha: 2027-01-01
Rama: `master` (base `1e083f4`)

Ver `MARCADOR_STAGE1.md` para la definición congelada y la evidencia completa.

## Estado medido

- Válidos con paridad Stage1: **79/108** (tirada limpia local Windows, sello 2027-01-01: `PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_c.py --jobs 8` -> `TOTAL=79 OK=79 FALLOS=0 MARCADOR=79/108`, `RC=0`; lista nominal completa en `MARCADOR_STAGE1.md`; hash de `objetivo_c.txt` `1151e5d86ea2446c9dcfa05381bbabe0cdb710bf2274ca6de52007838b36ecd4`; `_indice.txt` 108 entradas, hash `a2a5e51ce23065bb3cb41fdacccb2f835c40512ba63c9e4f64d9d7cd9e810eb4`).
- Rechazos `error_*.gen` exactos: **23/23** (`PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_rechazos.py` -> `TOTAL=23 EXACTOS=23 DISTINTOS=0 ACEPTA=0 SIN_SALIDA=0 RECHAZOS=23/23`; sello 2027-01-01); sin rechazos distintos.
- Total del marcador: **102/108** (79 válidos + 23 rechazos).
- Runtime minimo con paridad Python: `PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_stdlib_rt.py` -> `PARIDAD EXACTA en 23 bloques/helpers de runtime`, `TOTAL=23 FALLOS=0`.
- Suites afectadas en verde: `paridad_semantica.py` `TOTAL=355 FALLOS=0`; `paridad_ir.py` `TOTAL=67 FALLOS=0 LINEAS_IR=3005`; `paridad_firmas.py` `FRS=181 esperadas=182` (`RC=0`); `paridad_modulos.py` `TOTAL=14 FALLOS=0`; `paridad_enlazado.py` `TOTAL=7 FALLOS=0`; `paridad_genera_pipeline.py` `TOTAL=6 FALLOS=0`.
- Bateria completa Windows (sello 31/12/2026): `PYTHONDONTWRITEBYTECODE=1 python tests/correr_suites.py` -> `32/32 suites en verde · 0 opcionales omitidas · 0 con fallos` (`correr_agentes.py` 115/115; `correr_tipos_ir.py` 10/10 golden IR/C/LLVM 84/84 verificado en variantes Windows/POSIX; `correr_matmul.py` 13/13 en RTX 5070).
- `stage1/objetivo_c.txt` contiene los 79 programas y `stage1/paridad_c.py` no lo modifica.

## Pendiente de Stage1

- Faltan 6/85 válidos: `closure_anidada.gen`, `closure_captura.gen`, `closure_captura_compuesta.gen`, `closure_valores.gen`, `lambda.gen` (`SEM001 nodo no soportado: lambda`); `lib.gen` (sin `main`, Stage0 no ejecuta). Los 23 rechazos ya son exactos.
- Stage2/Stage3 y Python fuera del PATH siguen pendientes de verificar.
