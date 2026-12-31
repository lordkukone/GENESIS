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

## Estado medido (28/12/2026)

| Etapa | Estado | Evidencia |
|---|---|---|
| Stage0 Python | Funcional (32/32 suites en verde, 0 fallos; no es bloqueo de bootstrap) | `tests/correr_suites.py`, `MIGRATION_STATUS.md` |
| Stage1 portado | Parcial | 11 ports `.gen` + pipeline; paridades 108/108, 3/3, 6/6, 14/14, 117/117, 3/3, 8/8 (optimizador; 3 corpus + 5 extra), 7/7 (pipeline; negativas 7/7; `optimizador=8`), 63/63 |
| Stage1 compila Stage1 | **No** | Falta semántica, IR, backend C/runtime y CLI/proceso nativo |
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

1. **Semántica/tipos** (`src/semantica/gen_tipos.py`, 6298 líneas):
   `stage1/semantica.gen` solo construye arena S-expr y firmas. Faltan tipos
   estrictos, inferencia, genéricos/traits/monomorfización, ownership,
   préstamos/NLL, COPY/MOVE y cierre de closures.
2. **Bajada a IR** (`src/ir/gen_ir.py`, 3153 líneas): no existe port; sin IR
   no se conectan efectos/SSA/optimizador con un programa `.gen`.
3. **Backend y runtime** (`gen_c.py`, `gen_stdlib_rt.py`, `gen_llvm.py`): no hay
   emisión C/LLVM ni helpers `__rt_*`; no se puede producir un ejecutable nativo
   Stage1.
4. **Proceso externo y FS**: el runtime GENESIS no expone invocación de
   procesos (`gcc`/`clang`); `std::fs` no lista directorios. Un compilador
   independiente necesita lanzar el toolchain nativo y resolver módulos.
5. **Rutas portables**: los ports actuales leen `G:/GENESIS/tests/...` fijo en
   el código; hay que parametrizar corpus/rutas para máquinas limpias.
6. **Paridad completa**: ampliar comparadores de cada port de corpus a API
   completa y casos negativos antes de sustituir cada módulo Python.

## Regla de paridad previa a sustitución

Mientras exista Python, cada módulo se compara con su referencia:
lexer/parser/AST, tipos, errores, efectos, IR, SSA, optimizador, C/LLVM y
ejecución. Solo se elimina el módulo Python cuando la versión GENESIS supera
las pruebas permanentes; no se borran tests ni se rebajan aserciones.

Ver también `STAGE0_STAGE1_STAGE2.md`, `REPRODUCIBLE_BUILDS.md` y
`PYTHON_DEPENDENCIES.md`.
