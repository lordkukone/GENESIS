# Marcador Stage1

**79/108** programas válidos del corpus con paridad Stage1 frente a Stage0.
**23/23** rechazos `error_*.gen` con diagnóstico esencial exacto (código, línea, columna y mensaje); 0 aceptados y 0 distintos.
Total: **102/108** (79 válidos + 23 rechazos).

Fecha: 2027-01-01. Rama `master` (base `1e083f4`, más el ajuste CRLF de `genera_pipeline` y esta ola sin commit).

## Definición congelada de Stage1 terminado

Stage1 está terminado solo cuando se cumplen todas las casillas:

- [ ] 108/108 programas del corpus con paridad frente a Stage0 (85 válidos y 23 rechazos con el mismo diagnóstico esencial).
- [ ] Stage1 compila los fuentes de Stage1 y produce Stage2 nativo.
- [ ] Stage2 compila Stage3; Stage2 y Stage3 generan C idéntico y pasan las mismas suites con los mismos resultados.
- [ ] Todo el camino funciona con Python fuera del PATH.
- [x] Suites verdes en Windows y Linux vía CI.
- [x] LICENSE Apache-2.0 en la raíz y mención en README.

## Estado medido (2027-01-01)

- Corpus de referencia Stage0: 108 programas en `tests/programas` (85 válidos y 23 rechazos por nombre `error_*`).
- Compuerta de fusión: presentes y versionados `MARCADOR_STAGE1.md`, `LICENSE` (Apache-2.0), `.github/workflows/ci.yml`, `stage1/gen_c.gen`, `stage1/compilador.gen`, `stage1/paridad_c.py`, `stage1/paridad_rechazos.py`, `stage1/rechazos_driver.gen` y `stage1/objetivo_c.txt` con los 79 programas.
- `stage1/objetivo_c.txt` contiene 79 objetivos (LF, sha256 `1151e5d86ea2446c9dcfa05381bbabe0cdb710bf2274ca6de52007838b36ecd4`); `tests/programas/_indice.txt` contiene 108 entradas (LF, sha256 `a2a5e51ce23065bb3cb41fdacccb2f835c40512ba63c9e4f64d9d7cd9e810eb4`) e incluye ya los 108 ficheros del corpus.
- Evidencia válidos (sello 2027-01-01, tirada limpia local Windows, 8 hilos): `PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_c.py --jobs 8` -> `TOTAL=79 OK=79 FALLOS=0 MARCADOR=79/108` (`RC=0`; los 79 objetivos de la lista nominal están en verde, sin fallos, sueltos ni cuarentena). Se conserva como histórico la tirada limpia repartida PC1/PC2 de la ola anterior (50+25 objetivos, 75/75).
- Lista nominal (79): bucle_for.gen, bool_fn.gen, bucle_while.gen, bitops.gen, condicional.gen, funcion.gen, logicos.gen, char_literal.gen, cortocircuito.gen, else_if.gen, llamada_simple.gen, negativos.gen, resta_asig.gen, suma_directa.gen, unario_not.gen, while_if.gen, anidado.gen, break_gen.gen, continue_gen.gen, assert_ok.gen, tipos_anotados.gen, dos_structs.gen, metodo_struct.gen, match_simple.gen, arrays.gen, array_bucle.gen, while_array.gen, cadena.gen, imprime.gen, panico_en_funcion.gen, argv_test.gen, argv_usos.gen, argv_bordes.gen, formato.gen, formato_float.gen, carencia_i32_a_str.gen, carencia_str_concat.gen, panico_array_indice_dinamico.gen, panico_array_indice_negativo.gen, carencia_array_anotacion.gen, carencia_async_await.gen, generico_struct.gen, genericos.gen, metodos_mismo_nombre.gen, retorno_garantizado.gen, retorno_generico.gen, structs.gen, traits.gen, use_modulo.gen, casts.gen, floats.gen, floats64.gen, floats_ops.gen, carencia_global.gen, gpu_tensor.gen, gpu_vec.gen, rt_bloque.gen, carencia_array_param.gen, carencia_array_retorno.gen, fn_como_valor_local.gen, fn_como_valor_local_tipos.gen, fn_firma_explicita.gen, fn_retorno_fn.gen, fn_como_valor.gen, fn_como_valor_firma.gen, fn_como_valor_tipos.gen, fisica_demo.gen, carencia_string.gen, carencia_vec.gen, carencia_str_len.gen, carencia_str_char_at.gen, carencia_str_substr.gen, carencia_str_trim.gen, carencia_atomico.gen, carencia_canal.gen, split_str.gen, self_ref.gen, self_mut_ref.gen, import_real.gen
- Ola actual (2027-01-01): entran 4 programas válidos con paridad Stage0:
  - `split_str.gen` (`stage1_rc=3`, `stage0_rc=3`): ya compilaba con los métodos de `str`; se incorpora a `_indice.txt` y `objetivo_c.txt`.
  - `self_ref.gen` (`stage1_rc=7`, `stage0_rc=7`) y `self_mut_ref.gen` (`stage1_rc=8`, `stage0_rc=8`): el parser de `semantica.gen` y `parser.gen` acepta parámetros `&self` y `&mut self` como parámetros `self` (mutables para `&mut self`), y la semántica/IR/C existentes emiten y ejecutan los métodos.
  - `import_real.gen` (`stage1_rc=12`, `stage0_rc=12`): `compilador.gen` enlaza módulos con `cargador_modulos.gen` (`cm_enlaza_entrada`) antes de analizar; `use lib::triple;` resuelve `lib.gen` y el programa se compila y ejecuta con paridad Stage0.
- Evidencia rechazos (sello 2027-01-01, tirada limpia): `PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_rechazos.py` -> `TOTAL=23 EXACTOS=23 DISTINTOS=0 ACEPTA=0 SIN_SALIDA=0 RECHAZOS=23/23` (Windows).
- Suites afectadas en verde (sello 2027-01-01): `paridad_semantica.py` `TOTAL=355 FALLOS=0 POSITIVOS=126 NEGATIVAS=229`; `paridad_firmas.py` `FRS=181 esperadas=182` con `RC=0`; `paridad_ir.py` `TOTAL=67 FALLOS=0 LINEAS_IR=3005`; `paridad_modulos.py` `TOTAL=14 FALLOS=0 POSITIVOS=12 NEGATIVAS=2`; `paridad_enlazado.py` `TOTAL=7 FALLOS=0 POSITIVOS=4 NEGATIVAS=3`; `paridad_genera_pipeline.py` `TOTAL=6 FALLOS=0`.
- Histórico abreviado: 31/12/2026 casts/floats/const/GPU-rt/arrays abiertos/funciones como valor hasta 63/108; ola de parámetros `fn` sin firma hasta 66/108; ola de índice y `fisica_demo.gen` (105 entradas) hasta 67/108; ola String/Vec/Atomico/Canal con tirada repartida PC1/PC2 hasta 75/108 (98/108 con rechazos); 23/23 rechazos exactos mantenidos en todas las olas.
- Evidencia batería completa Windows (sello 31/12/2026, tirada limpia): `PYTHONDONTWRITEBYTECODE=1 python tests/correr_suites.py` -> `Resumen: 32/32 suites en verde · 0 opcionales omitidas · 0 con fallos` (incluye `correr_agentes.py` 115/115, `correr_tipos_ir.py` 10/10 con golden IR/C/LLVM 84/84 y `correr_matmul.py` 13/13 en la RTX 5070).
- Evidencia CI (commit `9b2d947`, sello 31/12/2026): workflow `CI` run [53016984180](https://github.com/lordkukone/GENESIS/actions/runs/53016984180) y workflow `stage1-ci` run [53016984173](https://github.com/lordkukone/GENESIS/actions/runs/53016984173); jobs `tests-linux`, `tests-windows`, `test-linux` y `test-windows` en verde. En CI: `Resumen: 31/32 suites en verde · 1 opcionales omitidas · 0 con fallos` (`correr_matmul.py` omitida por falta de GPU); en local con GPU (RTX 5070): `Resumen: 32/32 suites en verde · 0 opcionales omitidas · 0 con fallos`.
- Arreglo de compuerta en `stage1/gen_c.gen`: las 3 líneas `panic` añadidas en el merge usaban comillas escapadas que el parser de Stage0 rechaza; ahora se generan con `gc_comilla()` y `gc_bs()` sin cambiar el C emitido. `gen_cli.py check stage1/gen_c.gen` y `gen_cli.py check stage1/compilador.gen`: `OK`.

## Pendiente rojo nominal (2027-01-01)

Faltan 6/85 válidos (79/108 válidos; total 102/108 con los 23 rechazos exactos):

- `closure_anidada.gen`: `SEM001 nodo no soportado: lambda` (closures/lambdas fuera de Stage1).
- `closure_captura.gen`: `SEM001 nodo no soportado: lambda` (closures/lambdas fuera de Stage1).
- `closure_captura_compuesta.gen`: `SEM001 nodo no soportado: lambda` (closures/lambdas fuera de Stage1).
- `closure_valores.gen`: `SEM001 nodo no soportado: lambda` (closures/lambdas fuera de Stage1).
- `lambda.gen`: `SEM001 nodo no soportado: lambda` (closures/lambdas fuera de Stage1).
- `lib.gen`: no ejecutable: no tiene `main`; Stage0 no lo ejecuta/enlaza como programa.
- Rechazos distintos: ninguno (23/23 exactos).
- Stage2/Stage3 y Python fuera del PATH: no verificados.

## Nota de alcance

`&self` y `&mut self` se aceptan en el subconjunto Stage1 como parámetros `self` (inmutable/mutable); `&mut self` muta la copia local del receptor en el C mínimo, sin un modelo general de referencias. `import_real.gen` usa el cargador de módulos Fase 1 existente.

## Regla de actualización

Cada actualización del marcador se hace en el mismo cambio que la evidencia que la justifica y anota fecha, comando y resultado.
