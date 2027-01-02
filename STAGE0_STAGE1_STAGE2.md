# Stage0, Stage1 y Stage2

## Stage0 (hoy)

- ImplementaciÃ³n: Python 3.12 en `src/` (48 mÃ³dulos, 30.163 lÃ­neas).
- Uso real: `src/tools/gen_cli.py` ejecuta parser, semÃ¡ntica, efectos, IR,
  SSA, optimizador, backend C o LLVM y llama a `gcc`/`clang`/`nvcc`.
- Compila los ports Stage1 (`stage1/*.gen`) y los ejecuta con `--via c` o
  LLVM/SSA; tambiÃ©n permite `check`.
- Estado histÃ³rico (mediciÃ³n Stage0 del 28/12/2026; estado actual 30/12/2026 en `README.md`): 32/32 suites en verde (0 fallos), incluido `fn_retorno_fn.gen`
  y el golden de tipos IR (84/84). La paridad Stage1 medida se mantiene en ese histÃ³rico; Stage1 sigue en marcador 21/108 (`MARCADOR_STAGE1.md`).

## Stage1 (port GENESIS compilado por Stage0)

- Fuente: `stage1/*.gen`; `stage1/gen_pipeline.gen` es el pipeline unificado
  generado por `stage1/genera_pipeline.gen` con el GLUE de
  `stage1/pipeline_glue.txt`. `stage1/genera_pipeline.py` queda solo como
  oraculo Python opcional de paridad.
- Estado: ports verificados de lexer/parser parcial, arena/firmas, tipos
  compartidos, efectos parcial, CFG, SSA, verificador, pases SSA, optimizador
  SSA y flujo encadenado. Paridades: lexer 108/108, efectos 10/10, CFG 6/6,
  SSA 17/17, verificador 128/128, pases 3/3, optimizador 20/20 + 5 negativas,
  semantica 321/321, tests/paridad_buffy 7/7 (pipeline 17 entradas), generador 6/6,
  paridad_pipeline 21/21 con negativas 12/12, cadena de 33 entradas (base=17 ef=16, incluidos `pruebas_ef/viva.ssa`, `pruebas_ef/memoria_viva.ssa` y `pruebas_ef/liberar.ssa` con `pruebas_internas=true`) y tipos 63/63.
- Lo que **no** es Stage1 todavÃ­a: no compila `.gen` a IR ni a C/LLVM; no
  ejecuta un backend nativo; no tiene CLI propio ni resuelve mÃ³dulos/rutas;
  no puede compilarse a sÃ­ mismo.
- Comandos de verificaciÃ³n actuales (necesitan Python como Stage0):

```sh
PYTHONDONTWRITEBYTECODE=1 python src/tools/gen_cli.py check stage1/gen_tipos_ir.gen
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_tipos_ir.py
PYTHONDONTWRITEBYTECODE=1 python src/tools/gen_cli.py check stage1/genera_pipeline.gen
PYTHONDONTWRITEBYTECODE=1 python src/tools/gen_cli.py run stage1/genera_pipeline.gen --via c
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_genera_pipeline.py
PYTHONDONTWRITEBYTECODE=1 python src/tools/gen_cli.py check stage1/gen_pipeline.gen
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_pipeline.py
PYTHONDONTWRITEBYTECODE=1 python tests/paridad_buffy.py
```

## Stage2 (objetivo aÃºn no alcanzado)

Stage2 serÃ¡ el compilador GENESIS generado al ejecutar Stage1 sobre el cÃ³digo
fuente de Stage1. Requiere que Stage1 implemente y emita por sÃ­ mismo todas las
fases necesarias. Criterios:

1. Stage1 compila `stage1/compilador.gen` (o el conjunto de fuentes Stage1) y
   produce un nativo sin Python.
2. El binario Stage2 ejecuta el mismo pipeline sobre los programas de prueba.
3. Stage2 compila de nuevo el cÃ³digo fuente de Stage1 y produce Stage3.
4. Stage2 y Stage3 son semÃ¡nticamente equivalentes; los artefactos comparables
   (IR, C/LLVM, salida de ejecuciÃ³n) coinciden; hashes de texto coinciden salvo
   metadatos inevitables (timestamps/rutas).
5. Un intÃ©rprete Python ausente del `PATH` no cambia el resultado de compilar
   y ejecutar Stage2/Stage3.

## Stage3 (reproducibilidad)

- CompilaciÃ³n repetida de las mismas fuentes con el mismo Stage2 debe producir
  el mismo cÃ³digo C/LLVM y el mismo comportamiento.
- Para binarios nativos se comparan hashes solo si el toolchain elimina
  metadatos variables; si no, se normalizan timestamps/rutas y se comparan
  secciones y salida funcional.
- Ver `REPRODUCIBLE_BUILDS.md` para el protocolo de hashes y pendientes.

## Bloqueos para pasar de Stage1 a Stage2

1. No hay `gen_tipos.gen` completo (semÃ¡ntica/tipos/ownership).
2. `gen_ir.gen` es parcial (15/15, subconjunto mÃ­nimo con `for` y 3 casos `enlace_*`); faltan structs, arrays, tuplas, enums/`match`, mÃ©todos, referencias, casts, floats, strings, closures y genÃ©ricos.
3. Hay backend C mÃ­nimo (`stage1/gen_c.gen` + `stage1/compilador.gen`, objetivo por Ã­ndice de `tests/programas/_indice.txt`) y 21/108 programas del corpus ejecutados (`bucle_for.gen` rc=45, `bool_fn.gen` rc=1, `bucle_while.gen` rc=10); no hay backend LLVM ni runtime `gen_stdlib_rt.gen`.
4. No hay CLI/runtime de proceso para invocar `gcc`/`clang` desde GENESIS.
5. Los corpus se leen con rutas relativas a la raÃ­z vÃ­a `_indice.txt`; faltan
   parÃ¡metros de ruta/CLI para ejecutar en mÃ¡quinas limpias fuera de la raÃ­z.
6. Faltan comparadores completos y casos negativos de las suites Python para
   cada fase antes de retirar Python.

