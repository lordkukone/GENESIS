# Marcador Stage1

**21/108** programas válidos del corpus con paridad Stage1 frente a Stage0.
**17/23** rechazos `error_*.gen` con diagnóstico esencial exacto (código, línea, columna y mensaje); 0 aceptados y 6 distintos.

Fecha: 2026-12-31. Rama `buffy/p0-ssa-completa` (base `e9a77f6`).

## Definición congelada de Stage1 terminado

Stage1 está terminado solo cuando se cumplen todas las casillas:

- [ ] 108/108 programas del corpus con paridad frente a Stage0 (85 válidos y 23 rechazos con el mismo diagnóstico esencial).
- [ ] Stage1 compila los fuentes de Stage1 y produce Stage2 nativo.
- [ ] Stage2 compila Stage3; Stage2 y Stage3 generan C idéntico y pasan las mismas suites con los mismos resultados.
- [ ] Todo el camino funciona con Python fuera del PATH.
- [ ] Suites verdes en Windows y Linux vía CI.
- [x] LICENSE Apache-2.0 en la raíz y mención en README.

## Estado medido (31/12/2026)

- Corpus de referencia Stage0: 108 programas en `tests/programas` (85 válidos y 23 rechazos por nombre `error_*`).
- Compuerta de fusión: presentes y versionados `MARCADOR_STAGE1.md`, `LICENSE` (Apache-2.0), `.github/workflows/ci.yml`, `stage1/gen_c.gen`, `stage1/compilador.gen`, `stage1/paridad_c.py`, `stage1/paridad_rechazos.py`, `stage1/rechazos_driver.gen` y `stage1/objetivo_c.txt` con los 21 programas.
- `stage1/paridad_c.py` lee `stage1/objetivo_c.txt` en solo lectura, acepta `--objetivo RUTA|NOMBRE` (repetible) y `--jobs N`, compila `stage1/compilador.gen` una sola vez a un ejecutable temporal reutilizado para todos los objetivos y nunca modifica el `objetivo_c.txt` versionado.
- Evidencia válidos: `PYTHONDONTWRITEBYTECODE=1 python -u stage1/paridad_c.py --jobs 8` -> `TOTAL=21 OK=21 FALLOS=0 MARCADOR=21/108` (40,897 s; i9-10900K, Windows, 8 hilos; hash de `objetivo_c.txt` antes y después `c9fe43579cf690cfc12fa3bdcac6f999471f50ad537a57e9348d1f1446c1e06c`).
- Lista nominal (21): bucle_for.gen, bool_fn.gen, bucle_while.gen, bitops.gen, condicional.gen, funcion.gen, logicos.gen, char_literal.gen, cortocircuito.gen, else_if.gen, llamada_simple.gen, negativos.gen, resta_asig.gen, suma_directa.gen, unario_not.gen, while_if.gen, anidado.gen, break_gen.gen, continue_gen.gen, assert_ok.gen, tipos_anotados.gen.
- Evidencia rechazos: `PYTHONDONTWRITEBYTECODE=1 python -u stage1/paridad_rechazos.py` -> `TOTAL=23 EXACTOS=17 DISTINTOS=6 ACEPTA=0 SIN_SALIDA=0 RECHAZOS=17/23` (29 s; Windows i9).
- Base de rechazos medida en este árbol antes del arreglo: `TOTAL=23 EXACTOS=16 DISTINTOS=6 ACEPTA=1 SIN_SALIDA=0 RECHAZOS=16/23`; el único aceptado era `error_retorno_generico_falta.gen`. El arreglo en `stage1/semantica.gen` (`sem_ejecuta_instancia` exige terminación de bloque en especializaciones genéricas) lo deja en `OK error_retorno_generico_falta.gen SEM001 3:1 id__i32 declara -> i32 pero puede no retornar`.
- Paridad semántica tras el arreglo: `PYTHONDONTWRITEBYTECODE=1 python -u stage1/paridad_semantica.py` -> `TOTAL=355 FALLOS=0 POSITIVOS=126 NEGATIVAS=229` (30,448 ms).
- Arreglo de compuerta en `stage1/gen_c.gen`: las 3 líneas `panic` añadidas en el merge usaban comillas escapadas que el parser de Stage0 rechaza; ahora se generan con `gc_comilla()` y `gc_bs()` sin cambiar el C emitido. `gen_cli.py check stage1/gen_c.gen` y `gen_cli.py check stage1/compilador.gen`: `OK`.
- Aceleración medida: antes 33,697 ms para un programa con `gen_cli.py run --via c stage1/compilador.gen -- <indice>` (compilador reconstruido en cada programa; 21 en serie ≈ 708 s estimados, no medido completo); después 40,897 s para los 21 con un solo build de `compilador.gen` y 8 hilos. Prueba `--objetivo` con lista de 1 programa y `--jobs 1`: 35,858 s, `TOTAL=1 OK=1 FALLOS=0 MARCADOR=1/108`, hash de `objetivo_c.txt` sin cambios. `ccache`/`sccache` no están instalados en el i9.

## Pendiente rojo nominal (31/12/2026)

- Válidos: faltan 64/108 (85 válidos - 21).
- Rechazos distintos (6): error_closure_mutar_captura.gen, error_fn_comparar.gen, error_fn_firma_desconocida.gen, error_fn_firmas_distintas.gen, error_retorno_option_falta.gen, error_return_void.gen.
- `panico_en_funcion.gen` no entra en los 21 válidos; la rama `panic` de `gen_c.gen` queda compilable, pero su paridad propia no está medida ni cuenta en el marcador.
- Stage2/Stage3, Python fuera del PATH y CI verde Windows/Linux: no verificados.
- PC1 (i7-12700K) sin conexión SSH configurada/medida; no se usó en esta ola.

## Regla de actualización

Cada actualización del marcador se hace en el mismo cambio que la evidencia que la justifica y anota fecha, comando y resultado.
