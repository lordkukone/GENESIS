# Marcador Stage1

**21/108** programas del corpus con paridad Stage1 frente a Stage0.

Fecha: 2026-12-30.

## Definición congelada de Stage1 terminado

Stage1 está terminado solo cuando se cumplen todas las casillas:

- [ ] 108/108 programas del corpus con paridad frente a Stage0 (85 válidos y 23 rechazos con el mismo diagnóstico esencial).
- [ ] Stage1 compila los fuentes de Stage1 y produce Stage2 nativo.
- [ ] Stage2 compila Stage3; Stage2 y Stage3 generan C idéntico y pasan las mismas suites con los mismos resultados.
- [ ] Todo el camino funciona con Python fuera del PATH.
- [ ] Suites verdes en Windows y Linux vía CI.
- [x] LICENSE Apache-2.0 en la raíz y mención en README.

## Bloque 0 — Base de verdad (30/12/2026)

- [x] Portabilidad mínima aplicada: runtime C con variantes Win32/POSIX; runtime LLVM sin Win32 cuando no hay tareas/canal/mutex (canal y mutex con spinlocks atómicos) y tareas con pthread en POSIX; toolchain gcc/g++/clang/nvcc por PATH o variables `GENESIS_*`; sin rutas absolutas de máquina ni datos de red interna en el código.
- [x] Seguridad del agente: lista blanca de endpoints y `OPENAI_API_KEY` solo se envía a `api.openai.com`.
- [x] `LICENSE` Apache-2.0 (Copyright 2026 Ramon) en la raíz y mención en README.
- [x] README/ROADMAP/docs corregidos con estado medido y fecha 30/12/2026; contradicciones históricas marcadas como tales.
- [x] Marcador 21/108 visible en README y en este fichero.
- [x] CI Windows/Linux definida en `.github/workflows/ci.yml` (runner oficial en push/PR; matmul GPU omitida explícitamente sin GPU con `GENESIS_SIN_GPU=1`).
- [ ] CI de GitHub Actions ejecutado en verde en Windows y Linux: **pendiente** (workflow no ejecutado en Actions; no se declara verde sin verlo en Actions).

## Estado medido

- Corpus de referencia Stage0: 108 programas en `tests/programas` (85 válidos y 23 rechazos).
- Stage1 ejecuta de punta a punta 21 programas del corpus con paridad: **21/108**: `bucle_for.gen`, `bool_fn.gen`, `bucle_while.gen`, `bitops.gen`, `condicional.gen`, `funcion.gen`, `logicos.gen`, `char_literal.gen`, `cortocircuito.gen`, `else_if.gen`, `llamada_simple.gen`, `negativos.gen`, `resta_asig.gen`, `suma_directa.gen`, `unario_not.gen`, `while_if.gen`, `anidado.gen`, `break_gen.gen`, `continue_gen.gen`, `assert_ok.gen` y `tipos_anotados.gen`.
- Evidencia (30/12/2026): `PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_c.py` ->
  `OK    bucle_for.gen            stage1_rc=45 stage0_rc=45 salida=''`;
  `OK    bool_fn.gen              stage1_rc=1 stage0_rc=1 salida=''`;
  `OK    bucle_while.gen          stage1_rc=10 stage0_rc=10 salida=''`;
  `TOTAL=21 FALLOS=0 MARCADOR=21/108` (21/21 con stdout y rc iguales a Stage0).
- `stage1/compilador.gen` elige el objetivo con `argv(1)` como índice 1-based de `tests/programas/_indice.txt`; se retiró `stage1/objetivo_c.txt`. La cadena Stage1 es `semantica.gen` -> `gen_ir.gen` -> `gen_c.gen` -> C -> gcc -> ejecutable; es un backend C mínimo, no cubre todavía el resto del corpus.
- Se integraron los 3 fixes puntuales de `stage1/gen_c.gen` de `xoxete/stage1-ola-16-108` (`dd40af1`, 21/108): `f32`/`f64`, `fconst`, `fcmp_*` y `~`/`!=`.
- El trabajo en curso de módulos y paridad parcial no cambia este marcador hasta que un programa del corpus pase por el tubo completo de Stage1 (Bloque 2 en adelante).
- El marcador solo sube con evidencia de programa del corpus ejecutado/rechazado igual que Stage0.

## Regla de actualización

Cada actualización del marcador se hace en el mismo cambio que la evidencia que la justifica y anota fecha, comando y resultado. No se declara una característica "hecha" sin programas del corpus pasándola.
