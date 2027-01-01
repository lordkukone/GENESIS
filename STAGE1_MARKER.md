# Marcador Stage1

Fecha: 2027-01-01
Rama: `master` (base `9e766b1`)

Ver `MARCADOR_STAGE1.md` para la definición congelada y la evidencia completa.

## Estado medido

- Válidos con paridad Stage1: **84/108** (tirada limpia local Windows, sello 2027-01-01: `PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_c.py --jobs 8` -> `TOTAL=84 OK=84 FALLOS=0 MARCADOR=84/108`, `RC=0`; lista nominal completa en `MARCADOR_STAGE1.md`; hash de `objetivo_c.txt` `ae7be519e44f7baa4af1fd60fc7a69bf9571e04afc8f9f4e0bcf123493910e02`; `_indice.txt` 108 entradas, hash `a2a5e51ce23065bb3cb41fdacccb2f835c40512ba63c9e4f64d9d7cd9e810eb4`).
- Rechazos `error_*.gen` exactos: **23/23** (`PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_rechazos.py` -> `TOTAL=23 EXACTOS=23 DISTINTOS=0 ACEPTA=0 SIN_SALIDA=0 RECHAZOS=23/23`; sello 2027-01-01); sin rechazos distintos.
- Total del marcador: **107/108** (84 válidos + 23 rechazos). Los cinco programas de String (`carencia_string.gen` rc=6, `carencia_str_len.gen` rc=6, `carencia_str_char_at.gen` rc=1, `carencia_str_substr.gen` rc=1 y `carencia_str_trim.gen` rc=1) ya están en `stage1/objetivo_c.txt` y pasan la tirada limpia completa; no se duplican objetivos ni cambia el total.
- Runtime minimo con paridad Python: `PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_stdlib_rt.py` -> `PARIDAD EXACTA en 23 bloques/helpers de runtime`, `TOTAL=23 FALLOS=0`.
- Suites afectadas en verde: `paridad_semantica.py` `TOTAL=355 FALLOS=0`; `paridad_ir.py` `TOTAL=67 FALLOS=0 LINEAS_IR=3005`; `paridad_firmas.py` `FRS=181 esperadas=182` (`RC=0`); `paridad_modulos.py` `TOTAL=14 FALLOS=0`; `paridad_enlazado.py` `TOTAL=7 FALLOS=0`; `paridad_genera_pipeline.py` `TOTAL=6 FALLOS=0`.
- Bateria completa Windows (sello 31/12/2026): `PYTHONDONTWRITEBYTECODE=1 python tests/correr_suites.py` -> `32/32 suites en verde · 0 opcionales omitidas · 0 con fallos` (`correr_agentes.py` 115/115; `correr_tipos_ir.py` 10/10 golden IR/C/LLVM 84/84 verificado en variantes Windows/POSIX; `correr_matmul.py` 13/13 en RTX 5070).
- `stage1/objetivo_c.txt` contiene los 84 programas y `stage1/paridad_c.py` no lo modifica.

## Pendiente de Stage1

- Falta 1/85 válido: `lib.gen` (sin `main`, Stage0 no ejecuta). Los 23 rechazos ya son exactos; los 5 closures/lambdas con captura ya pasan con paridad Stage0.
- Stage2/Stage3 y Python fuera del PATH siguen pendientes de verificar.
