# Construcciones reproducibles (REPRODUCIBLE_BUILDS)

## Objetivo

Que dos construcciones del mismo compilador GENESIS y de los mismos programas
produzcan artefactos comparables y comportamiento idéntico, admitiendo solo
diferencias inevitables de timestamps, rutas absolutas y metadatos del
toolchain.

## Lo que ya es determinista

- Los ports Stage1 generan texto IR/SSA/canonico determinista y tienen
  comparadores exactos por línea/valor.
- `stage1/genera_pipeline.py` regenera `stage1/gen_pipeline.gen` de forma
  idempotente. Medido el 28/12/2026:
  SHA-256 antes y después = `6ef95bc180f9a7056990216f1926213290ef30f215a1e16718d142b7ca8cabb1`
  (actualizado tras ampliar el optimizador a 8/8 casos, simplificar los ports y
  regenerar el pipeline).
- `PYTHONDONTWRITEBYTECODE=1` evita `.pyc` durante compilaciones/paridades.
- Los ports y goldens se comparan con diferencia exacta (texto y JSON).
- `stage1/gen_tipos_ir.gen` produce las mismas cadenas que `nombre_tipo`,
  `nombre_ir_tipo`, `mangle_tipo` y `clave_tipo` de Python en 63/63 líneas de
  prueba (paridad medida).

## Manual de medición actual (Stage0 todavía)

```sh
PYTHONDONTWRITEBYTECODE=1 python stage1/genera_pipeline.py
sha256sum stage1/gen_pipeline.gen
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_tipos_ir.py
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_verificador.py
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_pipeline.py
PYTHONDONTWRITEBYTECODE=1 python tests/paridad_buffy.py
```

Nota: `gen_cli.py` y los backends escriben temporales en el directorio temporal
del sistema; `run --via c` en este árbol coloca las opciones antes del
programa (`run --via c archivo`) para seleccionar realmente la vía C.

## Fuentes de no reproducibilidad ya detectadas

1. **Rutas absolutas**: `stage1/gen_pipeline.gen`, `gen_opt_ssa.gen`,
  `gen_pases_ssa.gen`, `gen_verificador.gen` y otros ports contienen
  `G:/GENESIS/tests/paridad_buffy/...` en el código generado. Cambiar de ruta o
  máquina rompe la ejecución de los ports. Hay que pasar rutas por parámetro
  o usar un manifiesto relativo.
2. **Dependencia de generador Python**: `genera_pipeline.py` es un paso Python
  para reconstruir el pipeline; debe integrarse en GENESIS para un bootstrap
  independiente.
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
