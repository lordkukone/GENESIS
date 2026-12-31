# Stage0, Stage1 y Stage2

## Stage0 (hoy)

- Implementación: Python 3.12 en `src/` (48 módulos, 30.163 líneas).
- Uso real: `src/tools/gen_cli.py` ejecuta parser, semántica, efectos, IR,
  SSA, optimizador, backend C o LLVM y llama a `gcc`/`clang`/`nvcc`.
- Compila los ports Stage1 (`stage1/*.gen`) y los ejecuta con `--via c` o
  LLVM/SSA; también permite `check`.
- Estado del árbol: 32/32 suites en verde (0 fallos), incluido `fn_retorno_fn.gen`
  y el golden de tipos IR (84/84). La paridad Stage1 medida se mantiene.

## Stage1 (port GENESIS compilado por Stage0)

- Fuente: `stage1/*.gen`; `stage1/gen_pipeline.gen` es el pipeline unificado
  generado por `stage1/genera_pipeline.py` (aún script Python).
- Estado: ports verificados de lexer/parser parcial, arena/firmas, tipos
  compartidos, efectos parcial, CFG, SSA, verificador, pases SSA, optimizador
  SSA y flujo encadenado. Paridades: 108/108, 3/3, 6/6, 14/14, 117/117,
  3/3, 8/8 (optimizador; 3 corpus + 5 extra), 7/7 (pipeline; negativas 7/7;
  `optimizador=8`), 63/63.
- Lo que **no** es Stage1 todavía: no compila `.gen` a IR ni a C/LLVM; no
  ejecuta un backend nativo; no tiene CLI propio ni resuelve módulos/rutas;
  no puede compilarse a sí mismo.
- Comandos de verificación actuales (necesitan Python como Stage0):

```sh
PYTHONDONTWRITEBYTECODE=1 python src/tools/gen_cli.py check stage1/gen_tipos_ir.gen
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_tipos_ir.py
PYTHONDONTWRITEBYTECODE=1 python src/tools/gen_cli.py check stage1/gen_pipeline.gen
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_pipeline.py
PYTHONDONTWRITEBYTECODE=1 python tests/paridad_buffy.py
```

## Stage2 (objetivo aún no alcanzado)

Stage2 será el compilador GENESIS generado al ejecutar Stage1 sobre el código
fuente de Stage1. Requiere que Stage1 implemente y emita por sí mismo todas las
fases necesarias. Criterios:

1. Stage1 compila `stage1/compilador.gen` (o el conjunto de fuentes Stage1) y
   produce un nativo sin Python.
2. El binario Stage2 ejecuta el mismo pipeline sobre los programas de prueba.
3. Stage2 compila de nuevo el código fuente de Stage1 y produce Stage3.
4. Stage2 y Stage3 son semánticamente equivalentes; los artefactos comparables
   (IR, C/LLVM, salida de ejecución) coinciden; hashes de texto coinciden salvo
   metadatos inevitables (timestamps/rutas).
5. Un intérprete Python ausente del `PATH` no cambia el resultado de compilar
   y ejecutar Stage2/Stage3.

## Stage3 (reproducibilidad)

- Compilación repetida de las mismas fuentes con el mismo Stage2 debe producir
  el mismo código C/LLVM y el mismo comportamiento.
- Para binarios nativos se comparan hashes solo si el toolchain elimina
  metadatos variables; si no, se normalizan timestamps/rutas y se comparan
  secciones y salida funcional.
- Ver `REPRODUCIBLE_BUILDS.md` para el protocolo de hashes y pendientes.

## Bloqueos para pasar de Stage1 a Stage2

1. No hay `gen_tipos.gen` completo (semántica/tipos/ownership).
2. No hay `gen_ir.gen`.
3. No hay backend C/LLVM ni runtime `gen_stdlib_rt.gen`.
4. No hay CLI/runtime de proceso para invocar `gcc`/`clang` desde GENESIS.
5. Los ports actuales hardcodean rutas `G:/GENESIS/...` en lectura de corpus.
6. Faltan comparadores completos y casos negativos de las suites Python para
   cada fase antes de retirar Python.
