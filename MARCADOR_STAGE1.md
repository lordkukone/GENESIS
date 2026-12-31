# Marcador Stage1

**66/108** programas válidos del corpus con paridad Stage1 frente a Stage0.
**23/23** rechazos `error_*.gen` con diagnóstico esencial exacto (código, línea, columna y mensaje); 0 aceptados y 0 distintos.
Total: **89/108** (66 válidos + 23 rechazos).

Fecha: 2026-12-31. Rama `master` (base `9b2d947`).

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
- Compuerta de fusión: presentes y versionados `MARCADOR_STAGE1.md`, `LICENSE` (Apache-2.0), `.github/workflows/ci.yml`, `stage1/gen_c.gen`, `stage1/compilador.gen`, `stage1/paridad_c.py`, `stage1/paridad_rechazos.py`, `stage1/rechazos_driver.gen` y `stage1/objetivo_c.txt` con los 66 programas.
- `stage1/paridad_c.py` lee `stage1/objetivo_c.txt` en solo lectura, acepta `--objetivo RUTA|NOMBRE` (repetible) y `--jobs N`, compila `stage1/compilador.gen` una sola vez a un ejecutable temporal reutilizado para todos los objetivos y nunca modifica el `objetivo_c.txt` versionado. El caso extra de control `pos_struct_nested_return.gen` se valida pero no se cuenta en el marcador.
- Evidencia válidos (sello 31/12/2026, tirada limpia): `PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_c.py --jobs 8` -> `TOTAL=66 OK=66 FALLOS=0 MARCADOR=66/108` (Windows, 8 hilos; hash de `objetivo_c.txt` `8b02b03b9ba98a18831028a2f4e5f8321055f2218e24148f7af435b586137807`; los 66 programas de la lista nominal están en verde, sin fallos, sueltos ni cuarentena).
- Lista nominal (66): bucle_for.gen, bool_fn.gen, bucle_while.gen, bitops.gen, condicional.gen, funcion.gen, logicos.gen, char_literal.gen, cortocircuito.gen, else_if.gen, llamada_simple.gen, negativos.gen, resta_asig.gen, suma_directa.gen, unario_not.gen, while_if.gen, anidado.gen, break_gen.gen, continue_gen.gen, assert_ok.gen, tipos_anotados.gen, dos_structs.gen, metodo_struct.gen, match_simple.gen, arrays.gen, array_bucle.gen, while_array.gen, cadena.gen, imprime.gen, panico_en_funcion.gen, argv_test.gen, argv_usos.gen, argv_bordes.gen, formato.gen, formato_float.gen, carencia_i32_a_str.gen, carencia_str_concat.gen, panico_array_indice_dinamico.gen, panico_array_indice_negativo.gen, carencia_array_anotacion.gen, carencia_async_await.gen, generico_struct.gen, genericos.gen, metodos_mismo_nombre.gen, retorno_garantizado.gen, retorno_generico.gen, structs.gen, traits.gen, use_modulo.gen, casts.gen, floats.gen, floats64.gen, floats_ops.gen, carencia_global.gen, gpu_tensor.gen, gpu_vec.gen, rt_bloque.gen, carencia_array_param.gen, carencia_array_retorno.gen, fn_como_valor_local.gen, fn_como_valor_local_tipos.gen, fn_firma_explicita.gen, fn_retorno_fn.gen, fn_como_valor.gen, fn_como_valor_firma.gen, fn_como_valor_tipos.gen.
- Ampliación Stage1 (31/12/2026): casts y floats (`f32`/`f64`, comparaciones y asignación compuesta), constantes globales `const` en AST/IR/C, bloques `gpu`/`rt` como no-op en C (paridad con Stage0), arrays abiertos con especialización registrada en AST/C y funciones como valor mediante typedef de puntero a función; entran 24 programas nuevos (18 preparados y 6 candidatos de arrays abiertos y funciones como valor validados individualmente) y los 63 pasan la tirada limpia.
- Ola de parámetros `fn` sin firma (31/12/2026, tirada limpia): `semantica.gen` infiere la firma concreta del argumento y especializa las funciones con parámetros `fn` sin firma; conserva los rechazos de firma desconocida y de firmas distintas. Entran `fn_como_valor.gen`, `fn_como_valor_firma.gen` y `fn_como_valor_tipos.gen`; `paridad_c.py --jobs 8` deja `TOTAL=66 OK=66 FALLOS=0 MARCADOR=66/108` y `paridad_rechazos.py` deja `TOTAL=23 EXACTOS=23 DISTINTOS=0 ACEPTA=0 SIN_SALIDA=0 RECHAZOS=23/23`.
- Evidencia rechazos (sello 31/12/2026, tirada limpia): `PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_rechazos.py` -> `TOTAL=23 EXACTOS=23 DISTINTOS=0 ACEPTA=0 SIN_SALIDA=0 RECHAZOS=23/23` (Windows).
- Suites de regresión en verde en la tirada limpia: `paridad_semantica.py` `TOTAL=355 FALLOS=0 POSITIVOS=126 NEGATIVAS=229`; `paridad_firmas.py` `FRS=175 esperadas=176`; `paridad_ir.py` `TOTAL=67 FALLOS=0 LINEAS_IR=3005`; `paridad_pipeline.py` `TOTAL=21 FALLOS=0`; `paridad_genera_pipeline.py` `TOTAL=6 FALLOS=0`; `paridad_stdlib_rt.py` `TOTAL=23 FALLOS=0`; `paridad_verificador.py` `TOTAL=137 FALLOS=0` (incluye 7 comprobaciones `.ef exacto`).
- Evidencia batería completa Windows (sello 31/12/2026, tirada limpia): `PYTHONDONTWRITEBYTECODE=1 python tests/correr_suites.py` -> `Resumen: 32/32 suites en verde · 0 opcionales omitidas · 0 con fallos` (incluye `correr_agentes.py` 115/115, `correr_tipos_ir.py` 10/10 con golden IR/C/LLVM 84/84 y `correr_matmul.py` 13/13 en la RTX 5070). Reparación asociada: `src/compiler/gen_llvm.py` emite `@__gen_readargstr` y `@__gen_empty_str` solo si el IR usa `loadargstr`; el golden LLVM de `correr_tipos_ir.py` cubre las variantes Windows y POSIX y se verifica exacto en 84/84 programas sin cambios de comportamiento.
- Arreglo de compuerta en `stage1/gen_c.gen`: las 3 líneas `panic` añadidas en el merge usaban comillas escapadas que el parser de Stage0 rechaza; ahora se generan con `gc_comilla()` y `gc_bs()` sin cambiar el C emitido. `gen_cli.py check stage1/gen_c.gen` y `gen_cli.py check stage1/compilador.gen`: `OK`.

## Pendiente rojo nominal (31/12/2026)

- Válidos: faltan 19/108 (85 válidos - 66); total actual 89/108 con los 23 rechazos exactos.
- Rechazos distintos: ninguno (23/23 exactos).
- Stage2/Stage3, Python fuera del PATH y CI verde Windows/Linux: no verificados.
- PC1 (i7-12700K) sin conexión SSH configurada/medida; no se usó en esta ola.

## Regla de actualización

Cada actualización del marcador se hace en el mismo cambio que la evidencia que la justifica y anota fecha, comando y resultado.
