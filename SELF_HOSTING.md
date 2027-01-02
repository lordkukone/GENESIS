# Auto-hospedaje de GENESIS (SELF_HOSTING)

## Objetivo

GENESIS debe poder compilar programas `.gen` y reconstruir su propio
compilador sin Python. El compilador final serÃ¡ un ejecutable nativo; podrÃ¡
usar herramientas nativas explÃ­citas (`gcc`, `clang`/`ld`, `nvcc`, SDK Vulkan)
pero no interpretarÃ¡ ni llamarÃ¡ a mÃ³dulos Python.

## Estado real actual (28/12/2026)

- **Stage0** es el compilador Python actual: `src/parser/gen_parser.py`,
  `src/semantica/gen_tipos.py`, `src/ir/gen_ir.py`, `src/compiler/gen_c.py`,
  `src/compiler/gen_llvm.py` y `src/tools/gen_cli.py`.
- **Stage1** es el conjunto de ports en `stage1/*.gen`. Se compila y ejecuta
  hoy **con Stage0 Python** (`gen_cli.py run --via c` o `check`).
- Stage1 cubre: lexer/parser parcial, arena/firmas, tipos compartidos
  (`gen_tipos_ir.gen`, 63/63), efectos parcial, CFG, SSA, verificador parcial,
  pases SSA, optimizador SSA parcial y pipeline unificado de mÃ³dulos.
- **Parcial incipiente**: hay backend C mÃ­nimo (`stage1/gen_c.gen`), compilador mÃ­nimo (`stage1/compilador.gen`, objetivo por Ã­ndice de `tests/programas/_indice.txt`) y 21/108 programas del corpus ejecutados con paridad Stage0 (`bucle_for.gen` rc=45, `bool_fn.gen` rc=1, `bucle_while.gen` rc=10); **no existe todavÃ­a** semÃ¡ntica completa, IR lowering general, backend LLVM, runtime/stdlib, CLI nativo ni proceso para compilar `.gen` de extremo a extremo. Por tanto **no se ha alcanzado el auto-hospedaje**.

## CÃ³mo se mide hoy

```sh
PYTHONDONTWRITEBYTECODE=1 python src/tools/gen_cli.py check stage1/gen_tipos_ir.gen
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_tipos_ir.py
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_pipeline.py
PYTHONDONTWRITEBYTECODE=1 python tests/paridad_buffy.py
```

## Requisitos para declarar auto-hospedaje

1. Un programa GENESIS (`stage1/compilador.gen` o el pipeline ampliado) que
   acepte un `.gen`, ejecute lexer/parser/semÃ¡ntica/efectos/IR/SSA/opt y
   genere C o LLVM.
2. Un backend nativo funcional (`gen_c` + runtime mÃ­nimo al menos) que enlace
   con `gcc`/`clang` sin intervenciÃ³n Python.
3. Un CLI Stage1 que resuelva rutas y argumentos sin depender de Python.
4. Capacidad de proceso/herramienta nativa en el runtime de GENESIS para
   invocar el compilador nativo (hoy solo existe en Python).
5. Paridad completa con las suites de regresiÃ³n y casos negativos antes de
   retirar Python del camino crÃ­tico.

## No auto-hospedaje (cosas que no cuentan)

- Un `.gen` que envuelva `subprocess`/intÃ©rprete Python o que ejecute scripts
  Python ocultos.
- Un port que solo reformatee la salida de Python.
- Un mÃ³dulo vacÃ­o o una simulaciÃ³n de fase.
- Usar `gen_cli.py` Python para construir el ejecutable final.

## Hitos siguientes

Ver `PYTHON_MIGRATION.md` (orden topolÃ³gico) y `BOOTSTRAP.md` (Stage0/1/2/3).
El siguiente bloque crÃ­tico es ampliar `gen_tipos.py` -> `gen_ir.gen` -> `gen_c.gen` +
runtime (ya hay un primer corte C para `bucle_for.gen`); sin esa cadena completa
no hay Stage1 independiente.

