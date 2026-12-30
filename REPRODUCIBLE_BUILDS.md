# Construcciones reproducibles (REPRODUCIBLE_BUILDS)

## Objetivo

Que dos construcciones del mismo compilador GENESIS y de los mismos programas
produzcan artefactos comparables y comportamiento idéntico, admitiendo solo
diferencias inevitables de timestamps, rutas absolutas y metadatos del
toolchain.

## Lo que ya es determinista

- Los ports Stage1 generan texto IR/SSA/canonico determinista y tienen
  comparadores exactos por línea/valor.
- `stage1/genera_pipeline.gen` regenera `stage1/gen_pipeline.gen` y compone
  `stage1/gen_opt_ssa.gen` desde el optimizador escrito a mano
  (`stage1/gen_opt_ssa_base.gen`) y el verificador filtrado, sin leer ni
  reescribir el artefacto generado como fuente, de forma determinista (dos
  ejecuciones y paridad byte a byte con el oraculo Python). Medido el
  30/12/2026: `gen_pipeline.gen` tiene 566 funciones (incluido `main`), 14219
  lineas y 513527 bytes; `paridad_genera_pipeline.py` da `TOTAL=6 FALLOS=0`
  (deriva, determinismo y paridad GENESIS==Python de `gen_pipeline.gen` y de
  `gen_opt_ssa.gen` completos, base sin modificar y restauracion de ambos
  artefactos) y `paridad_pipeline.py` da `TOTAL=21 FALLOS=0`,
  `NEGATIVAS=12/12`. SHA-256 vigentes: `gen_pipeline.gen` =
  `b16bb23d54c264be98540e2710a8a8e1e2b3387c0a3c7bf07e8729fa3446ae8a`,
  `gen_opt_ssa_base.gen` =
  `0bf3f54c70c93ac9cdc7405aee49d9e92f1edcaf8e84a36f128e124f8881e6d3`,
  `gen_opt_ssa.gen` =
  `8cf223bb956d133b09d958e579299ff3c80b777e5863636248ff23265f897e6e`
  y bloque de verificador embebido =
  `df429bfb8a7b8f8d9df3d7e4a70621c7a7dd0b9fbd29ce2daa4cf43605830cc3`.
- `PYTHONDONTWRITEBYTECODE=1` evita `.pyc` durante compilaciones/paridades.
- Los ports y goldens se comparan con diferencia exacta (texto y JSON).
- `stage1/gen_tipos_ir.gen` produce las mismas cadenas que `nombre_tipo`,
  `nombre_ir_tipo`, `mangle_tipo` y `clave_tipo` de Python en 63/63 líneas de
  prueba (paridad medida).

## Manual de medición actual (Stage0 todavía)

```sh
PYTHONDONTWRITEBYTECODE=1 python src/tools/gen_cli.py run stage1/genera_pipeline.gen --via c
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_genera_pipeline.py
sha256sum stage1/gen_pipeline.gen stage1/gen_opt_ssa_base.gen stage1/gen_opt_ssa.gen
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_tipos_ir.py
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_verificador.py
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_pipeline.py
PYTHONDONTWRITEBYTECODE=1 python tests/paridad_buffy.py
```

Nota: `gen_cli.py` y los backends escriben temporales en el directorio temporal
del sistema; `run --via c` en este árbol coloca las opciones antes del
programa (`run --via c archivo`) para seleccionar realmente la vía C.

## Fuentes de no reproducibilidad ya detectadas

1. **Rutas absolutas**: corregido en los ports Stage1 y en
  `stage1/pipeline_glue.txt`; usan rutas relativas al directorio de ejecución
  (comprobado: sin rutas absolutas de máquina en `stage1/*.gen`, `stage1/*.py` ni GLUE).
  Hay que ejecutar desde la raíz del repo para que las rutas relativas
  apunten al corpus correcto.
2. **Generador del pipeline**: el generador oficial ya es
  `stage1/genera_pipeline.gen` (GENESIS) y `stage1/pipeline_glue.txt` es la
  unica copia del GLUE; aun se necesita el Stage0 Python (`gen_cli.py`) para
  ejecutarlo. `genera_pipeline.py` queda solo como oraculo de paridad.
3. **Diferencias CRLF/LF**: Git en Windows avisa de conversión de LF a CRLF en
  checkout; los hashes de texto deben calcularse sobre bytes normalizados LF
  (`git show :archivo` o normalizando) al comparar entre sistemas.
4. **Binarios nativos**: gcc/clang pueden incrustar rutas, timestamps, orden de
  secciones o build-id; no se debe exigir igualdad byte a byte sin normalizar.
   Para C/LLVM generado por GENESIS, comparar texto exacto (con saltos finales
   normalizados) y comportamiento de ejecución.
5. **Ruta de herramientas**: `clang` no está en `PATH` de Git Bash; el pipeline
  lo localiza por rutas conocidas. Una máquina limpia debe documentar/incluir
   su ruta o variable explícita.
6. **Orden de ficheros/módulos**: los ports procesan listas fijas o `glob`
  ordenado; al migrar el resolvedor de módulos hay que ordenar rutas de forma
  estable.

## Protocolo Stage2/Stage3 (objetivo)

Cuando exista Stage1 independiente:

1. Construir Stage1 con Stage0 y guardar hashes SHA-256 de fuentes `.gen` y
   binario.
2. Ejecutar Stage1 sobre su propio código fuente -> `stage2.c`/`stage2.ll` y
   `stage2`; guardar hashes normalizados.
3. Ejecutar Stage2 sobre el mismo código fuente -> `stage3.c`/`stage3.ll` y
   `stage3`; comparar:
   - texto C/LLVM generado (normalizado LF, rutas temporales sustituidas);
   - salida de ejecución de la suite de regresión;
   - diagnóstico de errores;
   - hashes de binarios solo tras normalizar metadatos o comparar secciones
     funcionales.
4. Repetir en una máquina limpia sin Python en `PATH` y con las mismas
   versiones de toolchain nativas documentadas.
5. Reportar cualquier diferencia y su causa; no declarar reproducibilidad sin
   la comparación ejecutada.

## Estado

- Reproducibilidad interna de Stage1 actual: **parcial** (paridades exactas de
  corpus y pipeline regenerable idempotente).
- Stage2/Stage3: **no medidos; bloqueados** por la falta de semántica, IR,
  backend/runtime y CLI Stage1 (ver `BOOTSTRAP.md`).
