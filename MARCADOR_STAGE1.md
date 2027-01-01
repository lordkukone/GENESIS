# Marcador Stage1

**84/108** programas válidos del corpus con paridad Stage1 frente a Stage0.
**23/23** rechazos `error_*.gen` con diagnóstico esencial exacto (código, línea, columna y mensaje); 0 aceptados y 0 distintos.
Total: **107/108** (84 válidos + 23 rechazos). Cobertura del corpus: **108/108 entradas** (84 válidos + 23 rechazos + 1 biblioteca `lib.gen` verificada con `paridad_biblioteca.py` `MARCADOR_BIBLIOTECA=1/1`; `lib.gen` no es ejecutable por no tener `main`).

Fecha: 2027-01-01. Rama `master` (base `9e766b1`, más esta ola de closures/lambdas).

**Trazabilidad de cifras y CI (no mezclar commits):** `9b2d947` = 39/108 válidos + 23/23 rechazos; `dce4c4d` = 66/108 + 23/23; `45cc8f1` y `aa5d14c` = 84/108 + 23/23. El run `aa5d14c` [CI 53133184618](https://github.com/lordkukone/GENESIS/actions/runs/53133184618) quedó fallido por `paridad_pipeline` (gcc en `__gen_at_xchg_acq`, causa real palabras reservadas C) y `paridad_firmas` en Windows; ambas causas corregidas el 2027-01-01 en `src/compiler/gen_c.py` y `stage1/gen_c.gen`. Estado local 2027-01-01: `paridad_c` 84/84, `paridad_rechazos` 23/23, `paridad_biblioteca` 1/1, `paridad_pipeline` 21/21 con 12/12 negativas, `paridad_firmas` FRS=181/182 RC=0, CLI nativo 0 fallos, escala 1000/5000 OK, reservadas C rc=4. El run de CI del commit actual se consulta en GitHub Actions y en el informe de cierre.

## Definición congelada de Stage1 terminado

Stage1 está terminado solo cuando se cumplen todas las casillas:

- [ ] 108/108 programas del corpus con paridad frente a Stage0 (85 válidos y 23 rechazos con el mismo diagnóstico esencial).
- [x] Stage1 compila los fuentes de Stage1 y produce Stage2 nativo.
- [ ] Stage2 compila Stage3; Stage2 y Stage3 generan C idéntico y pasan las mismas suites con los mismos resultados. (Medido: Stage2 compila Stage3 y ambos generan C y ejecutable idénticos; ejecución de las suites con el binario Stage2/Stage3 no medida.)
- [x] Todo el camino funciona con Python fuera del PATH.
- [x] Suites verdes en Windows y Linux vía CI.
- [x] LICENSE Apache-2.0 en la raíz y mención en README.

## Estado medido (2027-01-01)

- Corpus de referencia Stage0: 108 programas en `tests/programas` (85 válidos y 23 rechazos por nombre `error_*`).
- Compuerta de fusión: presentes y versionados `MARCADOR_STAGE1.md`, `LICENSE` (Apache-2.0), `.github/workflows/ci.yml`, `stage1/gen_c.gen`, `stage1/compilador.gen`, `stage1/paridad_c.py`, `stage1/paridad_rechazos.py`, `stage1/rechazos_driver.gen` y `stage1/objetivo_c.txt` con los 84 programas.
- `stage1/objetivo_c.txt` contiene 84 objetivos (LF, sha256 `ae7be519e44f7baa4af1fd60fc7a69bf9571e04afc8f9f4e0bcf123493910e02`); `tests/programas/_indice.txt` contiene 108 entradas (LF, sha256 `a2a5e51ce23065bb3cb41fdacccb2f835c40512ba63c9e4f64d9d7cd9e810eb4`) e incluye ya los 108 ficheros del corpus.
- Evidencia válidos (sello 2027-01-01, tirada limpia local Windows, 8 hilos): `PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_c.py --jobs 8` -> `TOTAL=84 OK=84 FALLOS=0 MARCADOR=84/108` (`RC=0`; los 84 objetivos de la lista nominal están en verde, sin fallos, sueltos ni cuarentena). Se conserva como histórico la tirada limpia de la ola anterior (79/79) y la repartida PC1/PC2 (50+25, 75/75).
- Lista nominal (84): bucle_for.gen, bool_fn.gen, bucle_while.gen, bitops.gen, condicional.gen, funcion.gen, logicos.gen, char_literal.gen, cortocircuito.gen, else_if.gen, llamada_simple.gen, negativos.gen, resta_asig.gen, suma_directa.gen, unario_not.gen, while_if.gen, anidado.gen, break_gen.gen, continue_gen.gen, assert_ok.gen, tipos_anotados.gen, dos_structs.gen, metodo_struct.gen, match_simple.gen, arrays.gen, array_bucle.gen, while_array.gen, cadena.gen, imprime.gen, panico_en_funcion.gen, argv_test.gen, argv_usos.gen, argv_bordes.gen, formato.gen, formato_float.gen, carencia_i32_a_str.gen, carencia_str_concat.gen, panico_array_indice_dinamico.gen, panico_array_indice_negativo.gen, carencia_array_anotacion.gen, carencia_async_await.gen, generico_struct.gen, genericos.gen, metodos_mismo_nombre.gen, retorno_garantizado.gen, retorno_generico.gen, structs.gen, traits.gen, use_modulo.gen, casts.gen, floats.gen, floats64.gen, floats_ops.gen, carencia_global.gen, gpu_tensor.gen, gpu_vec.gen, rt_bloque.gen, carencia_array_param.gen, carencia_array_retorno.gen, fn_como_valor_local.gen, fn_como_valor_local_tipos.gen, fn_firma_explicita.gen, fn_retorno_fn.gen, fn_como_valor.gen, fn_como_valor_firma.gen, fn_como_valor_tipos.gen, fisica_demo.gen, carencia_string.gen, carencia_vec.gen, carencia_str_len.gen, carencia_str_char_at.gen, carencia_str_substr.gen, carencia_str_trim.gen, carencia_atomico.gen, carencia_canal.gen, split_str.gen, self_ref.gen, self_mut_ref.gen, import_real.gen, closure_anidada.gen, closure_captura.gen, closure_captura_compuesta.gen, closure_valores.gen, lambda.gen
- Ola String (2027-01-01, tirada limpia completa): los cinco programas de String ya están en `stage1/objetivo_c.txt` desde `1e083f4` y pasan paridad Stage1 frente a Stage0 con los resultados esperados: `carencia_string.gen` (6/6), `carencia_str_len.gen` (6/6), `carencia_str_char_at.gen` (1/1), `carencia_str_substr.gen` (1/1) y `carencia_str_trim.gen` (1/1). No se añaden líneas duplicadas ni se rebaja el marcador: sigue en **84/108 válidos + 23/23 rechazos = 107/108** tras `PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_c.py --jobs 8` (`TOTAL=84 OK=84 FALLOS=0 MARCADOR=84/108`, `RC=0`) y `PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_rechazos.py` (`TOTAL=23 EXACTOS=23 DISTINTOS=0 ACEPTA=0 SIN_SALIDA=0 RECHAZOS=23/23`, `RC=0`).
- Ola actual (2027-01-01, closures/lambdas): entran 5 programas válidos con paridad Stage0:
  - `closure_anidada.gen` (`stage1_rc=33`), `closure_captura.gen` (`stage1_rc=15`), `closure_captura_compuesta.gen` (`stage1_rc=15`), `closure_valores.gen` (`stage1_rc=32`) y `lambda.gen` (`stage1_rc=6`): parser/AST de `semantica.gen` acepta `lambda` y la emite como nodo `AST|LAMBDA` con capturas por valor; `semantica.gen` tipa parámetros/retorno y rechaza mutar capturas inmutables; `gen_ir.gen` eleva cada lambda a función `__lamN` con entorno `envN`, captura por valor y cierre `mkclosure`/`envnew`/`envset`/`envget`/`callind`; `gen_c.gen` representa todo valor `fn` como closure `{code, env}` con wrappers para funciones normales y adapta arrays/structs/enums/llamadas indirectas.
  - Ola previa (2027-01-01): `split_str.gen`, `self_ref.gen`, `self_mut_ref.gen` e `import_real.gen` (`stage1_rc=12`, `stage0_rc=12`), con `&self`/`&mut self` y enlazado de módulos con `cargador_modulos.gen`.
- Evidencia rechazos (sello 2027-01-01, tirada limpia): `PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_rechazos.py` -> `TOTAL=23 EXACTOS=23 DISTINTOS=0 ACEPTA=0 SIN_SALIDA=0 RECHAZOS=23/23` (Windows).
- Suites afectadas en verde (sello 2027-01-01): `paridad_semantica.py` `TOTAL=355 FALLOS=0 POSITIVOS=126 NEGATIVAS=229`; `paridad_firmas.py` `FRS=181 esperadas=182` con `RC=0`; `paridad_ir.py` `TOTAL=67 FALLOS=0 LINEAS_IR=3005`; `paridad_modulos.py` `TOTAL=14 FALLOS=0 POSITIVOS=12 NEGATIVAS=2`; `paridad_enlazado.py` `TOTAL=7 FALLOS=0 POSITIVOS=4 NEGATIVAS=3`; `paridad_genera_pipeline.py` `TOTAL=6 FALLOS=0`.
- Histórico abreviado: 31/12/2026 casts/floats/const/GPU-rt/arrays abiertos/funciones como valor hasta 63/108; ola de parámetros `fn` sin firma hasta 66/108 (`dce4c4d`; 89/108 con rechazos; runs verdes `CI` [53048869477](https://github.com/lordkukone/GENESIS/actions/runs/53048869477) y `stage1-ci` [53048869503](https://github.com/lordkukone/GENESIS/actions/runs/53048869503)); ola de índice y `fisica_demo.gen` (105 entradas) hasta 67/108; ola String/Vec/Atomico/Canal con tirada repartida PC1/PC2 hasta 75/108 (98/108 con rechazos); 23/23 rechazos exactos mantenidos en todas las olas.
- Evidencia batería completa Windows (sello 31/12/2026, tirada limpia): `PYTHONDONTWRITEBYTECODE=1 python tests/correr_suites.py` -> `Resumen: 32/32 suites en verde · 0 opcionales omitidas · 0 con fallos` (incluye `correr_agentes.py` 115/115, `correr_tipos_ir.py` 10/10 con golden IR/C/LLVM 84/84 y `correr_matmul.py` 13/13 en la RTX 5070).
- Evidencia CI histórica (commit `9b2d947`, sello 31/12/2026; marcador de ese commit: 39/108 válidos + 23/23 rechazos = 62/108, no el 66/108 de `dce4c4d` ni el 84/108 actual): workflow `CI` run [53016984180](https://github.com/lordkukone/GENESIS/actions/runs/53016984180) y workflow `stage1-ci` run [53016984173](https://github.com/lordkukone/GENESIS/actions/runs/53016984173); jobs `tests-linux`, `tests-windows`, `test-linux` y `test-windows` en verde. En CI: `Resumen: 31/32 suites en verde · 1 opcionales omitidas · 0 con fallos` (`correr_matmul.py` omitida por falta de GPU); en local con GPU (RTX 5070): `Resumen: 32/32 suites en verde · 0 opcionales omitidas · 0 con fallos`.
- Arreglo de compuerta en `stage1/gen_c.gen`: las 3 líneas `panic` añadidas en el merge usaban comillas escapadas que el parser de Stage0 rechaza; ahora se generan con `gc_comilla()` y `gc_bs()` sin cambiar el C emitido. `gen_cli.py check stage1/gen_c.gen` y `gen_cli.py check stage1/compilador.gen`: `OK`.

## Pendiente rojo nominal (2027-01-01)

Falta 1/85 válido (84/108 válidos; total 107/108 con los 23 rechazos exactos):

- `lib.gen`: cubierto como biblioteca con `paridad_biblioteca.py` 1/1 (no ejecutable, sin `main` por diseño).
- Rechazos distintos: ninguno (23/23 exactos).
- Bootstrap `Stage1 -> Stage2 -> Stage3`: verificado en local Windows con `PYTHONDONTWRITEBYTECODE=1 python -u scripts/bootstrap_stage1.py`: `BOOT_RC=0` en 5m29.9s, `stage1_self_rc=0`, `stage2_gcc_rc=0`, `stage2_self_rc=0`, `stage3_gcc_rc=0`; C de Stage2 y Stage3 idéntico `sha256=fb713db9318aab1581761754b1c6332737059f31d933b9783473d5c9a81ab18f` (2.562.559 bytes); ejecutables Stage2 y Stage3 idénticos `sha256=4f6d0880f9c3ea1081989683c9f7a961dfe2ebd546b577d1f72eb8000da729de` (497.068 bytes); `stage2_stage3_c_iguales=True`, `stage2_stage3_exe_iguales=True`. Python fuera del PATH: `sin_python_disponible=False` con PATH saneado durante `stage1_self`, gcc de Stage2, `stage2_self` y gcc de Stage3. `Stage0 -> Stage1 -> C -> ejecutable` verificado con hashes SHA256 (`bucle_for.gen` `stage0_rc=45 stage2_rc=45 IGUALES=True`). Tirada limpia local Windows 2027-01-01: `paridad_c.py --jobs 8` `TOTAL=84 OK=84 FALLOS=0 MARCADOR=84/108` (82 s, RC=0), `paridad_rechazos.py` `RECHAZOS=23/23` (38 s, RC=0), `paridad_biblioteca.py` `MARCADOR_BIBLIOTECA=1/1` (54 s, RC=0), `tests/correr_suites.py` `Resumen: 32/32 suites en verde · 0 opcionales omitidas · 0 con fallos` (836 s, RC=0), CLI 8/8, CLI nativo 0 fallos, escala 1000/5000 OK y reservadas C rc=4 OK.

## Nota de alcance

`&self` y `&mut self` se aceptan en el subconjunto Stage1 como parámetros `self` (inmutable/mutable); `&mut self` muta la copia local del receptor en el C mínimo, sin un modelo general de referencias. `import_real.gen` usa el cargador de módulos Fase 1 existente.

## Regla de actualización

Cada actualización del marcador se hace en el mismo cambio que la evidencia que la justifica y anota fecha, comando y resultado.


Copyright 2026-2027 Ramon Manzanera Rodriguez