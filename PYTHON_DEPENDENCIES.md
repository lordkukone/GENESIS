# Dependencias de Python

Fecha: 28/12/2026 · Estado: **Python sigue siendo dependencia obligatoria del
compilador principal (Stage0).** Este documento enumera dónde está y qué hará
falta para eliminarla.

## 1. Dependencias de terceros

**Ninguna.** No hay `pip`, `requirements.txt`, paquetes instalados ni
servicios externos. Se usa solo la biblioteca estándar de Python 3.12.9:

`os`, `sys`, `re`, `json`, `tempfile`, `subprocess`, `shutil`, `struct`,
`time`, `math`, `copy`, `urllib.request`, `random`, `itertools`, `hashlib`,
`difflib`, `argparse`, `collections`.

## 2. Dónde se usa Python hoy

| Área | Ficheros/scripts | Dependencia |
|---|---|---|
| Compilador Stage0 | `src/parser/*.py`, `src/semantica/*.py`, `src/ir/*.py`, `src/compiler/*.py`, `src/backends/**/*.py`, `src/tools/gen_cli.py` | Intérprete Python + stdlib; imports locales de `src/` |
| Backends GPU/gráficos | `src/backends/**` | Python genera fuentes/descriptores y llama a `nvcc`/herramientas Vulkan |
| Build y runtime | `src/compiler/genesis_build*.py`, `src/runtime/gen_runtime.py` | `subprocess`, `tempfile`, `shutil`; rutas Windows |
| Tests de regresión | `tests/correr_*.py`, `tests/paridad_buffy.py` | Python ejecuta el compilador y compara resultados |
| Stage1 | `stage1/*.gen` | **Para compilar/ejecutar Stage1 hoy se necesita `src/tools/gen_cli.py` Python**; los `.gen` no son ejecutables sin Stage0 |
| Paridad Stage1 | `stage1/paridad_*.py` | Ejecutan `gen_cli.py`, importan módulos Python de `src/` como referencia y comparan |
| Generador de pipeline | `stage1/genera_pipeline.gen`, `stage1/pipeline_glue.txt` | Generador oficial en GENESIS (se ejecuta con `gen_cli.py`); `stage1/genera_pipeline.py` queda solo como oraculo Python opcional de paridad en `paridad_genera_pipeline.py` |
| Corpus/goldens | `tests/paridad_buffy.py`, `tests/golden_buffy_*.json` | Python calcula/verifica la referencia |

## 3. Dependencias nativas permitidas (toolchain explícito)

- `gcc` 16.2.0 (MSYS2) para backend C.
- `clang`/LLVM 23.1.7 y `lld` para backend LLVM/LTO (clang está en LLVM pero no
  en el `PATH` de Git Bash; el pipeline lo busca).
- CUDA Toolkit `nvcc` 13.4 para kernels.
- SDK Vulkan, `glslc` y compilador C++ para los backends gráficos.
- Herramientas ausentes en este entorno: `opt`, `llc`, `llvm-as`, `llvm-dis`,
  `mlir-opt`, `mlir-translate`; no se usan.

## 4. Dependencias ocultas/indirectas actuales

1. `gen_cli.py run/check/build` importa y ejecuta todo el pipeline Python; a su
   vez llama a `subprocess` para `gcc`, `clang`, `nvcc` y para scripts Python
   de backends (`genesis_build.py`, `gen_opencl.py`, etc.).
2. Los comparadores `stage1/paridad_*.py` importan módulos de `src/` como
   oráculo; sirven mientras no se elimine la referencia Python.
3. `stage1/gen_pipeline.gen` se regenera con el generador GENESIS
   `stage1/genera_pipeline.gen` (ejecutado con `gen_cli.py`) y el GLUE unico en
   `stage1/pipeline_glue.txt`; `genera_pipeline.py` ya no es necesario para
   construir Stage1 y solo se usa como oraculo opcional de paridad.
4. Los ports Stage1 leían rutas absolutas de máquina incrustadas en `.gen`;
   una máquina limpia fallaba aunque tuviera el ejecutable. Corregido en el
   Bloque 0: usan rutas relativas al repositorio.

## 5. Qué eliminar al completar la migración

- El camino crítico `texto .gen -> Python -> IR -> C/LLVM -> gcc/clang`.
- Toda invocación a `sys.executable`, `python` o scripts `.py` desde el
  compilador final.
- La dependencia del oraculo Python `genera_pipeline.py` en
  `paridad_genera_pipeline.py` cuando el pipeline generado quede congelado por
  goldens; el generador oficial ya es `stage1/genera_pipeline.gen`.
- El oráculo Python para aceptar un módulo: sustituir por goldens/regresiones
  permanentes cuando el módulo esté portado y congelado.
- Los scripts Python imprescindibles para construir/ejecutar Stage1.

## 6. Qué conservar como auxiliar opcional

- Documentación, benchmarks históricos y herramientas auxiliares que no
  participen en compilar/ejecutar GENESIS.
- Tests diferenciales Python mientras se verifica paridad; después pueden
  quedar como comparadores opcionales contra goldens.
- `probe_*.py` de raíz son temporales/auxiliares y no forman parte del
  compilador.

## 7. Verificación de independencia (cuando exista Stage1)

En una máquina limpia, con las dependencias nativas documentadas en `README.md`
y **sin Python en `PATH`**:

```sh
# Debe ejecutarse el binario Stage1/Stage2 sin python
stage1 --compilar programa.gen -o programa
./programa
```

Criterio de aceptación: compilar los módulos de Stage1, generar C/LLVM,
enlazar y ejecutar pruebas sin que aparezca `python`, `sys.executable` ni
imports `.py` en el proceso. Hoy esto **no se puede ejecutar** porque Stage1 no
tiene todavía backend/CLI independiente (ver `BOOTSTRAP.md`).
