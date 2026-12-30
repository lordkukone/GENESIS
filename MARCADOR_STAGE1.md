# Marcador Stage1

**3/108** programas del corpus con paridad Stage1 frente a Stage0.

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
- [x] Marcador 3/108 visible en README y en este fichero.
- [x] CI Windows/Linux definida en `.github/workflows/ci.yml` (runner oficial en push/PR; matmul GPU omitida explícitamente sin GPU con `GENESIS_SIN_GPU=1`).
- [ ] CI de GitHub Actions ejecutado en verde en Windows y Linux: **pendiente** (no hay commit/push en esta sesión; no se declara verde sin verlo en Actions).

## Estado medido

- Corpus de referencia Stage0: 108 programas en `tests/programas` (85 válidos y 23 rechazos).
- Stage1 ejecuta de punta a punta tres programas del corpus con paridad: **3/108**: `bucle_for.gen` (rc=45), `bool_fn.gen` (rc=1) y `bucle_while.gen` (rc=10), todos con stdout vacío y rc igual que Stage0.
- Evidencia (30/12/2026): `PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_c.py` ->
  `OK bucle_for.gen stage1_rc=45 stage0_rc=45 salida=''`;
  `OK bool_fn.gen stage1_rc=1 stage0_rc=1 salida=''`;
  `OK bucle_while.gen stage1_rc=10 stage0_rc=10 salida=''`;
  `TOTAL=3 FALLOS=0 MARCADOR=3/108`.
- `stage1/compilador.gen` elige el objetivo con `argv(1)` como índice 1-based de `tests/programas/_indice.txt`; se retiró `stage1/objetivo_c.txt`. La cadena Stage1 es `semantica.gen` -> `gen_ir.gen` -> `gen_c.gen` -> C -> gcc -> ejecutable; es un backend C mínimo, no cubre todavía el resto del corpus.
- El trabajo en curso de módulos y paridad parcial no cambia este marcador hasta que un programa del corpus pase por el tubo completo de Stage1 (Bloque 2 en adelante).
- El marcador solo sube con evidencia de programa del corpus ejecutado/rechazado igual que Stage0.

## Regla de actualización

Cada actualización del marcador se hace en el mismo cambio que la evidencia que la justifica y anota fecha, comando y resultado. No se declara una característica "hecha" sin programas del corpus pasándola.
