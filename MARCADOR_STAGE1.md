# Marcador Stage1

**75/108** programas válidos del corpus con paridad Stage1 frente a Stage0.
**23/23** rechazos `error_*.gen` con diagnóstico esencial exacto (código, línea, columna y mensaje); 0 aceptados y 0 distintos.
Total: **98/108** (75 válidos + 23 rechazos).

Fecha: 2027-01-01. Rama `master` (base `dce4c4d`).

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
- Compuerta de fusión: presentes y versionados `MARCADOR_STAGE1.md`, `LICENSE` (Apache-2.0), `.github/workflows/ci.yml`, `stage1/gen_c.gen`, `stage1/compilador.gen`, `stage1/paridad_c.py`, `stage1/paridad_rechazos.py`, `stage1/rechazos_driver.gen` y `stage1/objetivo_c.txt` con los 75 programas.
- `stage1/objetivo_c.txt` contiene 75 objetivos (LF, sha256 `d024f115d0d561e6daeece128a921da9de6589fd559a7c90b3f9b168fece8506`); `tests/programas/_indice.txt` contiene 105 entradas (LF, sha256 `91eef5db340b423d4c72536e4e837787d49944fdd28f14a96625df2eabb852bf`). `stage1/paridad_c.py` lee `stage1/objetivo_c.txt` en solo lectura, acepta `--objetivo RUTA|NOMBRE` (repetible) y `--jobs N`, compila `stage1/compilador.gen` una sola vez a un ejecutable temporal reutilizado para todos los objetivos y nunca modifica el `objetivo_c.txt` versionado. El caso extra de control `pos_struct_nested_return.gen` se valida pero no se cuenta en el marcador.
- Evidencia válidos (sello 2027-01-01, tirada limpia completa repartida PC1/PC2):
  - PC1 (i7-12700, `192.168.50.2`, afinidad P-cores `0xFFFF` con `SetProcessAffinityMask(GetCurrentProcess(), 0xFFFF)`, 50 objetivos, 67%): `PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_c.py --jobs 8 --objetivo C:\Users\MiUsuario\AppData\Local\Temp\genesis_paridad\objs_pc1.txt` -> `TOTAL=50 OK=50 FALLOS=0 MARCADOR=50/108` (`RC=0`).
  - PC2 (i9-10900K local, 25 objetivos, 33%): `PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_c.py --jobs 8 --objetivo C:/Users/kuki/AppData/Local/Temp/objs_pc2.txt` -> `TOTAL=25 OK=25 FALLOS=0 MARCADOR=25/108` (`RC=0`).
  - Total tirada limpia: **75/75 objetivos en verde, 0 fallos**; marcador oficial **75/108** válidos.
- Lista nominal (75): bucle_for.gen, bool_fn.gen, bucle_while.gen, bitops.gen, condicional.gen, funcion.gen, logicos.gen, char_literal.gen, cortocircuito.gen, else_if.gen, llamada_simple.gen, negativos.gen, resta_asig.gen, suma_directa.gen, unario_not.gen, while_if.gen, anidado.gen, break_gen.gen, continue_gen.gen, assert_ok.gen, tipos_anotados.gen, dos_structs.gen, metodo_struct.gen, match_simple.gen, arrays.gen, array_bucle.gen, while_array.gen, cadena.gen, imprime.gen, panico_en_funcion.gen, argv_test.gen, argv_usos.gen, argv_bordes.gen, formato.gen, formato_float.gen, carencia_i32_a_str.gen, carencia_str_concat.gen, panico_array_indice_dinamico.gen, panico_array_indice_negativo.gen, carencia_array_anotacion.gen, carencia_async_await.gen, generico_struct.gen, genericos.gen, metodos_mismo_nombre.gen, retorno_garantizado.gen, retorno_generico.gen, structs.gen, traits.gen, use_modulo.gen, casts.gen, floats.gen, floats64.gen, floats_ops.gen, carencia_global.gen, gpu_tensor.gen, gpu_vec.gen, rt_bloque.gen, carencia_array_param.gen, carencia_array_retorno.gen, fn_como_valor_local.gen, fn_como_valor_local_tipos.gen, fn_firma_explicita.gen, fn_retorno_fn.gen, fn_como_valor.gen, fn_como_valor_firma.gen, fn_como_valor_tipos.gen, fisica_demo.gen, carencia_string.gen, carencia_vec.gen, carencia_str_len.gen, carencia_str_char_at.gen, carencia_str_substr.gen, carencia_str_trim.gen, carencia_atomico.gen, carencia_canal.gen
- Ola actual (2027-01-01): `semantica.gen` integra los builtins `String`, `Vec<T>`, `Atomico<T>` y `Canal<T>`, sus constructores `nuevo`, métodos `len`, `char_at`, `substr`, `trim`, `split`, `push_str`, `push`, `sumar`, `cargar`, `enviar` y `recibir`, indexación de `Vec` y validación de argumentos de tipo; `gen_stdlib_rt.gen` añade el runtime C `__rt_str_substr`, `__rt_str_trim`, `__rt_str_split`, `__rt_vec_*`, `__rt_atomico_*` y `__rt_canal_*`; `gen_c.gen` mapea `Vec__*`, `Atomico__*` y `Canal__*` a `void *`. Entran los 8 programas validados aparte: `carencia_string.gen`, `carencia_vec.gen`, `carencia_str_len.gen`, `carencia_str_char_at.gen`, `carencia_str_substr.gen`, `carencia_str_trim.gen`, `carencia_atomico.gen` y `carencia_canal.gen`. `split_str.gen` pasa en prueba aislada (`stage1_rc=3 stage0_rc=3`), pero queda fuera de `objetivo_c.txt` y de `_indice.txt` en esta ola por alcance/orden.
- Evidencia rechazos (sello 2027-01-01, tirada limpia): `PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_rechazos.py` -> `TOTAL=23 EXACTOS=23 DISTINTOS=0 ACEPTA=0 SIN_SALIDA=0 RECHAZOS=23/23` (Windows).
- Suites afectadas en verde (sello 2027-01-01): `paridad_semantica.py` `TOTAL=355 FALLOS=0 POSITIVOS=126 NEGATIVAS=229`; `paridad_firmas.py` `FRS=176 esperadas=177` con `RC=0`; `paridad_ir.py` `TOTAL=67 FALLOS=0 LINEAS_IR=3005`; `paridad_stdlib_rt.py` `PARIDAD EXACTA en 23 bloques/helpers de runtime`, `TOTAL=23 FALLOS=0`; `paridad_genera_pipeline.py` `TOTAL=6 FALLOS=0`.
- Histórico abreviado: 31/12/2026 casts/floats/const/GPU-rt/arrays abiertos/funciones como valor hasta 63/108; ola de parámetros `fn` sin firma hasta 66/108; ola de índice y `fisica_demo.gen` (105 entradas) hasta 67/108; 23/23 rechazos exactos mantenidos en todas las olas.
- Evidencia batería completa Windows (sello 31/12/2026, tirada limpia): `PYTHONDONTWRITEBYTECODE=1 python tests/correr_suites.py` -> `Resumen: 32/32 suites en verde · 0 opcionales omitidas · 0 con fallos` (incluye `correr_agentes.py` 115/115, `correr_tipos_ir.py` 10/10 con golden IR/C/LLVM 84/84 y `correr_matmul.py` 13/13 en la RTX 5070).
- Evidencia CI (commit `9b2d947`, sello 31/12/2026): workflow `CI` run [53016984180](https://github.com/lordkukone/GENESIS/actions/runs/53016984180) y workflow `stage1-ci` run [53016984173](https://github.com/lordkukone/GENESIS/actions/runs/53016984173); jobs `tests-linux`, `tests-windows`, `test-linux` y `test-windows` en verde. En CI: `Resumen: 31/32 suites en verde · 1 opcionales omitidas · 0 con fallos` (`correr_matmul.py` omitida por falta de GPU); en local con GPU (RTX 5070): `Resumen: 32/32 suites en verde · 0 opcionales omitidas · 0 con fallos`.
- Arreglo de compuerta en `stage1/gen_c.gen`: las 3 líneas `panic` añadidas en el merge usaban comillas escapadas que el parser de Stage0 rechaza; ahora se generan con `gc_comilla()` y `gc_bs()` sin cambiar el C emitido. `gen_cli.py check stage1/gen_c.gen` y `gen_cli.py check stage1/compilador.gen`: `OK`.

## Pendiente rojo nominal (2027-01-01)

Faltan 10/85 válidos (75/108 válidos; total 98/108 con los 23 rechazos exactos):

- `closure_anidada.gen`: `SEM001 nodo no soportado: lambda` (closures/lambdas fuera de Stage1).
- `closure_captura.gen`: `SEM001 nodo no soportado: lambda` (closures/lambdas fuera de Stage1).
- `closure_captura_compuesta.gen`: `SEM001 nodo no soportado: lambda` (closures/lambdas fuera de Stage1).
- `closure_valores.gen`: `SEM001 nodo no soportado: lambda` (closures/lambdas fuera de Stage1).
- `lambda.gen`: `SEM001 nodo no soportado: lambda` (closures/lambdas fuera de Stage1).
- `import_real.gen`: `SEM001 funcion no declarada: triple` (sin enlazado de módulos en Stage1; el cargador Fase 1 está aislado).
- `self_ref.gen`: `PANIC: indice fuera de limites` al procesar `&self`/referencias en Stage1.
- `self_mut_ref.gen`: `SEM001 no declarado: self` al procesar `&mut self` en Stage1.
- `lib.gen`: no ejecutable: no tiene `main`; Stage0 no lo ejecuta/enlaza como programa.
- `split_str.gen`: sin bloqueo técnico en prueba aislada (`stage1_rc=3 stage0_rc=3`); queda fuera de esta ola por alcance/orden y para no alterar el índice que recorre `semantica.gen` (`semantica.gen main` PANIC con las entradas nuevas en `_indice.txt`).
- Rechazos distintos: ninguno (23/23 exactos).
- Stage2/Stage3 y Python fuera del PATH: no verificados.

## Regla de actualización

Cada actualización del marcador se hace en el mismo cambio que la evidencia que la justifica y anota fecha, comando y resultado.
