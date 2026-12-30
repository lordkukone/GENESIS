# BOOTSTRAP de GENESIS

## Definiciones

- **Stage0**: compilador GENESIS actual escrito en Python. Construye los
  ejecutables de prueba y compila el código fuente GENESIS de Stage1.
- **Stage1**: compilador escrito en GENESIS (`stage1/*.gen`) compilado por
  Stage0. Debe compilar programas GENESIS y, cuando esté completo, compilar su
  propio código fuente.
- **Stage2**: compilador GENESIS generado por Stage1 a partir del código fuente
  de Stage1. No usa Python.
- **Stage3**: compilador generado por Stage2; debe ser reproducible y
  semánticamente equivalente a Stage2.

## Estado medido (29/12/2026)

| Etapa | Estado | Evidencia |
|---|---|---|
| Stage0 Python | Funcional (en la medición histórica del 29/12/2026: 32/32 suites en verde; estado 30/12/2026 en `README.md`; no es bloqueo de bootstrap) | `tests/correr_suites.py`, `MIGRATION_STATUS.md` |
| Stage1 portado | Parcial | 10+ ports `.gen` + generador y pipeline generado; paridades 108/108, 10/10, 6/6, 17/17, 128/128, 3/3, 20/20 + 5 negativas, semántica 321/321, IR 15/15, pipeline 21/21 con 12/12 negativas, generador 6/6 y 63/63; `tests/paridad_buffy` 7/7; backend C mínimo y compilador mínimo con `paridad_c.py` 21/21 (marcador **21/108**: 21 programas del corpus, p. ej. `bucle_for.gen`, `bool_fn.gen` y `bucle_while.gen`) |
| Stage1 compila Stage1 | **No** | Hay backend C y compilador mínimos que aceptan cualquier programa del corpus por índice de `tests/programas/_indice.txt`; faltan cobertura completa de semántica/IR, runtime y CLI/proceso nativo |
| Stage1 compila Stage2 | **No** | Bloqueado por lo anterior |
| Stage2 compila Stage2 | **No** | No existe Stage2 |
| Stage3 reproducible | **No** | No existe Stage3 |

## Proceso objetivo

```text
Stage0 (Python)  --compila-->  Stage1 (escrito en GENESIS)
Stage1           --compila-->  Stage2 (compilador GENESIS independiente)
Stage2           --compila-->  Stage3 (reconstrucción)
Stage3           ==semántica y artefactos reproducibles==  Stage2/Stage3
```

Comandos previstos cuando exista el compilador Stage1 (`genesis` nativo):

```sh
# 1) Construir Stage1 con Stage0 (fase actual; todavía con Python)
PYTHONDONTWRITEBYTECODE=1 python src/tools/gen_cli.py build stage1/gen_pipeline.gen

# 2) Cuando Stage1 pueda compilar .gen:
stage1 --emit c stage1/compilador.gen -o build/stage1.c
gcc build/stage1.c -O2 -o build/stage1
build/stage1 --emit c stage1/compilador.gen -o build/stage2.c
gcc build/stage2.c -O2 -o build/stage2
build/stage2 --emit c stage1/compilador.gen -o build/stage3.c
gcc build/stage3.c -O2 -o build/stage3
sha256sum build/stage2 build/stage3
```

(El nombre exacto del ejecutable y las opciones se fijarán al crear el CLI
Stage1; los comandos anteriores definen el contrato de bootstrap, no una
implementación existente.)

## Bloqueos actuales, en orden

1. **Semántica/tipos** (`src/semantica/gen_tipos.py`, 6289 líneas):
   `stage1/semantica.gen` construye arena S-expr y firmas y tiene Fase 2 parcial
   (AST/tipos canónicos, resolución de nombres e inferencia local;
   `paridad_semantica.py` 321/321, 109 positivos y 212 negativos: structs y
   structs genéricos, métodos/traits básicos y genéricos, enums genéricos y no
   genéricos, `match` de sentencia, patrones de tupla/struct, variantes de
   struct de enum y variantes anidadas de
   enum/Option/Result, control de flujo, casts numéricos `as`, arrays fijos,
   tuplas con `let` destructuring, `const` globales, funciones genéricas libres
   y métodos genéricos monomorfizados). Faltan arrays abiertos en
   funciones/métodos, traits genéricos de tipo, referencias, ownership,
   préstamos/NLL, COPY/MOVE y closures.
2. **Bajada a IR** (`src/ir/gen_ir.py`, 3216 líneas): no existe port; sin IR
   no se conectan efectos/SSA/optimizador con un programa `.gen`.
3. **Backend y runtime** (`gen_c.py`, `gen_stdlib_rt.py`, `gen_llvm.py`): no hay
   emisión C/LLVM ni helpers `__rt_*`; no se puede producir un ejecutable nativo
   Stage1.
4. **Proceso externo y FS**: el runtime GENESIS no expone invocación de
   procesos (`gcc`/`clang`); `std::fs` no lista directorios. Un compilador
   independiente necesita lanzar el toolchain nativo y resolver módulos.
5. **Rutas portables**: los corpus se leen con rutas relativas a la raíz desde
   ficheros `_indice.txt`; faltan parámetros de ruta/CLI para máquinas limpias.
6. **Paridad completa**: ampliar comparadores de cada port de corpus a API
   completa y casos negativos antes de sustituir cada módulo Python.

## Regla de paridad previa a sustitución

Mientras exista Python, cada módulo se compara con su referencia:
lexer/parser/AST, tipos, errores, efectos, IR, SSA, optimizador, C/LLVM y
ejecución. Solo se elimina el módulo Python cuando la versión GENESIS supera
las pruebas permanentes; no se borran tests ni se rebajan aserciones.

Ver también `STAGE0_STAGE1_STAGE2.md`, `REPRODUCIBLE_BUILDS.md` y
`PYTHON_DEPENDENCIES.md`.
