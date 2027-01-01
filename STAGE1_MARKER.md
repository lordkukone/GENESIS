# Marcador Stage1

Fecha: 2027-01-01
Rama: `master` (base `dce4c4d`)

Ver `MARCADOR_STAGE1.md` para la definición congelada y la evidencia completa.

## Estado medido

- Válidos con paridad Stage1: **75/108** (tirada limpia completa repartida PC1/PC2: PC1 i7-12700 con afinidad `0xFFFF` y 50 objetivos -> `TOTAL=50 OK=50 FALLOS=0 MARCADOR=50/108`; PC2 i9-10900K local con 25 objetivos -> `TOTAL=25 OK=25 FALLOS=0 MARCADOR=25/108`; total 75/75, 0 fallos; sello 2027-01-01; lista nominal completa en `MARCADOR_STAGE1.md`; hash de `objetivo_c.txt` `d024f115d0d561e6daeece128a921da9de6589fd559a7c90b3f9b168fece8506`; `_indice.txt` 105 entradas, hash `91eef5db340b423d4c72536e4e837787d49944fdd28f14a96625df2eabb852bf`).
- Rechazos `error_*.gen` exactos: **23/23** (`PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_rechazos.py` -> `TOTAL=23 EXACTOS=23 DISTINTOS=0 ACEPTA=0 SIN_SALIDA=0 RECHAZOS=23/23`; sello 2027-01-01); sin rechazos distintos.
- Total del marcador: **98/108** (75 válidos + 23 rechazos).
- Runtime minimo con paridad Python: `PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_stdlib_rt.py` -> `PARIDAD EXACTA en 23 bloques/helpers de runtime`, `TOTAL=23 FALLOS=0`.
- Suites afectadas en verde: `paridad_semantica.py` `TOTAL=355 FALLOS=0`; `paridad_ir.py` `TOTAL=67 FALLOS=0 LINEAS_IR=3005`; `paridad_firmas.py` `FRS=176 esperadas=177` (`RC=0`); `paridad_genera_pipeline.py` `TOTAL=6 FALLOS=0`.
- Bateria completa Windows (sello 31/12/2026): `PYTHONDONTWRITEBYTECODE=1 python tests/correr_suites.py` -> `32/32 suites en verde · 0 opcionales omitidas · 0 con fallos` (`correr_agentes.py` 115/115; `correr_tipos_ir.py` 10/10 golden IR/C/LLVM 84/84 verificado en variantes Windows/POSIX; `correr_matmul.py` 13/13 en RTX 5070).
- `stage1/objetivo_c.txt` contiene los 75 programas y `stage1/paridad_c.py` no lo modifica.

## Pendiente de Stage1

- Faltan 10/85 válidos: `closure_anidada.gen`, `closure_captura.gen`, `closure_captura_compuesta.gen`, `closure_valores.gen`, `lambda.gen` (`SEM001 nodo no soportado: lambda`); `import_real.gen` (`SEM001 funcion no declarada: triple`); `self_ref.gen` (`PANIC: indice fuera de limites`); `self_mut_ref.gen` (`SEM001 no declarado: self`); `lib.gen` (sin `main`, Stage0 no ejecuta); `split_str.gen` (pasa aislado, fuera de esta ola por alcance). Los 23 rechazos ya son exactos.
- Stage2/Stage3 y Python fuera del PATH siguen pendientes de verificar.
