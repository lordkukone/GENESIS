# Contrato de migracion a GENESIS - modulos de Buffy

Estado: referencia Python medida para la migracion pieza a pieza a `stage1/*.gen`.
No es una implementacion en GENESIS. La implementacion de referencia es la de
`src/` y la paridad se mide contra ella con el corpus de este documento.

Modulos cubiertos: `gen_efectos`, `gen_verificador`, `gen_cfg`, `gen_pases_ssa`,
`gen_opt_ssa`, `gen_ssa`.

## Reglas generales de paridad

- Las cadenas, listas y numeros deben coincidir con la referencia Python.
- Los JSON se comparan por valor: claves, listas y objetos; el orden de claves no
  importa. Las listas ordenadas de la salida si importan (`sort_keys=True` solo
  ordena claves de objetos).
- Las lineas de texto IR/SSA deben coincidir exactamente, incluidos espacios,
  saltos finales y el comentario `; opt-ssa: N cambios`.
- Los errores se identifican por codigo, mensaje, linea y columna. En efectos no
  hay codigos propios: se propagan `ErrorSintaxis` y `ErrorTipos` del parser y de
  tipos. En el verificador cada diagnostico tiene codigo `IRnnn`.
- Las funciones no modifican el AST/IR de entrada salvo lo indicado en cada
  modulo; los analizadores de tipos previos si pueden mutar el AST.

## 1. `gen_efectos.py`

Ruta Python: `src/semantica/gen_efectos.py`.

### API publica

- `analiza_efectos(ast, pruebas_internas=False) -> dict`
  - Entrada: AST ya analizado por `gen_tipos.analiza(ast)` (firmas, tipos y
    metodos genericos monomorfizados). `pruebas_internas=True` habilita los
    helpers `__rt_memoria_viva`/`__rt_memoria_liberar`; sin el flag no son
    builtins.
  - Salida JSON-serializable:
    - `funciones`: `{nombre: {pura, io, entorno, panico, panico_aritmetico,
      panico_indice, gpu, memoria, retorno_temprano, bucle_while,
      llamada_indirecta, llamadas[], llamadas_indirectas[], lecturas[],
      escrituras[]}}`.
    - `bucles`: lista ordenada por `id` con `{id, tipo, funcion, linea, columna,
      variable, paralelizable, motivos[], escrituras_compartidas[],
      reducciones[], llamadas[], lecturas[], io, panico, gpu}`.
    - `resumen`: `{funciones, funciones_puras, bucles, bucles_paralelizables}`.
  - No modifica el AST. No escribe por pantalla.
- `analiza_texto(texto, pruebas_internas=False) -> dict`
  - Hace `parsear(texto)` + `analiza(ast, pruebas_internas=...)` + `analiza_efectos(ast, pruebas_internas=...)`.
  - Propaga `pruebas_internas` al parser de tipos y al analisis de efectos.
- `analiza_archivo(ruta, pruebas_internas=False) -> dict`
  - Igual, leyendo el archivo con `parsear_archivo`.
- `main() -> int`
  - CLI: `python src/semantica/gen_efectos.py programa.gen`.
  - `0`: imprime JSON con `indent=2, sort_keys=True, ensure_ascii=False`.
  - `1`: error de parseo/tipos en `stderr` con prefijo `error: `.
  - `2`: uso incorrecto (no hay exactamente un argumento).

### Codigos/motivos de error y rechazo

- Excepciones propagadas sin codigo propio: `ErrorSintaxis`, `ErrorTipos`.
- Motivos de bucle (`motivos[]`):
  `bucle_while_no_soportado`, `limites_con_efectos`, `io`, `entorno`, `panico`,
  `gpu`, `memoria`, `break`, `continue`, `retorno`,
  `escritura_compartida:<var>`, `llamada_impura:<fn>`,
  `llamada_desconocida:<fn>`, `llamada_indirecta:<nombre>`.
- Un `for` es paralelizable solo si `motivos == []`; un `while` nunca lo es.
- `reducciones[]` describe `+=`, `-=`, `*=`, `/=`, `%=` sobre variables externas
  y su asociatividad; no convierte el bucle en paralelizable por si solo.
- `panico_aritmetico` y `panico_indice` se informan en efectos de funcion, pero no
  son motivos de rechazo de bucles.

## 2. `gen_verificador.py`

Ruta Python: `src/ir/gen_verificador.py`.

### API publica

- `analizar_ir(texto) -> dict`
  - Parsea IR textual en `{structs: [(nombre, [(campo, tipo)], linea)],
    funcs: [{nombre, params, ret, cuerpo: [(linea, texto)], linea}]}`.
  - Lanza `ErrorIR([Diagnostico(...)])` para IR001..IR004.
- `verificar_ir(texto, exigir_ssa=False, efectos=None, pruebas_internas=False) -> list[Diagnostico]`
  - Devuelve lista vacia si la IR es valida. Con `pruebas_internas=True` acepta
    las firmas y efectos de memoria de los helpers `__rt_memoria_*`; sin el flag
    son funciones no declaradas.
  - `exigir_ssa=True`: prohibe slots/load/store escalares, comprueba phi al
    inicio de bloque, predecesores y dominancia SSA.
  - `efectos`: dict de `gen_efectos.analiza_efectos`; contrasta IO, entorno,
    panico, llamada indirecta, GPU, memoria, panico aritmetico (solo si la IR
    lo tiene y el analisis no) y pureza (si el analisis no marca GPU) en
    funciones presentes en ambos lados (IR108/IR109). `panico_indice`,
    `bucle_while`, `escrituras` y `retorno_temprano` no se contrastan.
  - No lanza excepciones para errores de IR: los devuelve como diagnosticos.
- `exige_ir_valida(texto, exigir_ssa=False, efectos=None, pruebas_internas=False) -> True`
  - Igual que `verificar_ir`; lanza `ErrorIR(diagnosticos)` si hay alguno.
- `Diagnostico`:
  - Atributos: `linea`, `columna`, `codigo`, `mensaje`, `fase='verificador'`.
  - `to_dict() -> {fase, codigo, mensaje, linea, columna}`.
  - `str(d) -> "linea L, columna C [IRnnn]: mensaje"`.
- `ErrorIR`: `diagnosticos` lista; `str(e)` une los diagnosticos con `; `.
- CLI: `python src/ir/gen_verificador.py [--ssa] [archivo|-]`; imprime `IR VALIDA`
  o diagnosticos y sale con 1 si hay errores.

### Codigos de error

- Parseo IR: `IR001` campo de struct mal formado, `IR002` parametro mal formado,
  `IR003` linea inesperada fuera de funcion, `IR004` funcion sin cerrar.
- Structs: `IR010` duplicado, `IR011` campo duplicado, `IR012` tipo desconocido.
- Funciones: `IR020` duplicada, `IR021` parametro duplicado, `IR022` tipo de
  parametro desconocido, `IR023` retorno desconocido.
- Instrucciones/slots/temporales: `IR040` instruccion invalida, `IR041` slot
  duplicado, `IR042` tipo de slot desconocido, `IR043` temporal reservado o
  invalido, `IR044` temporal redefinido.
- Operandos/tipos: `IR050` tipo desconocido, `IR051` valor no definido, `IR052`
  operando invalido, `IR053` tipo esperado distinto.
- Memoria/control/llamadas: `IR060` store a slot no declarado, `IR061` setindex
  no array, `IR062` setfield no struct, `IR063` campo inexistente, `IR064`/`IR065`
  salto a etiqueta inexistente, `IR066` ret con valor en void, `IR067` ret sin
  valor, `IR068` tipo desconocido en alloc/phi/getfield, `IR069` phi despues de
  instrucciones, `IR070` phi con predecesor inexistente, `IR071` phi sin
  dominancia, `IR072` predecesores phi no coinciden con CFG, `IR073` funcion no
  declarada, `IR074` numero de argumentos, `IR075` generico inconsistente,
  `IR076` retorno de call no compatible, `IR077` load de slot no declarado,
  `IR078` load prohibido en SSA, `IR079` getindex no array, `IR080` getfield no
  struct, `IR081` campo inexistente, `IR082` uso antes de definicion, `IR083`
  definicion no domina uso, `IR084` funcion sin bloques, `IR085` funcion no void
  sin ret, `IR086` sucesor inexistente.
- Etiquetas/phis/firmas fn: `IR087` etiqueta duplicada, `IR088` call void
  asignado, `IR089` predicado flotante invalido, `IR090` predecesor duplicado en
  phi, `IR091` brfalse sin bloque de caida, `IR092` global de funcion no
  declarada, `IR093` call indirecto no fn, `IR094` ref_index fuera de rango,
  `IR095` getindex constante fuera de rango, `IR096` firma_fn duplicada,
  `IR097` retorno invalido en firma_fn, `IR098` firma_fn sin slot/parametro,
  `IR099` store de firma_fn incompatible, `IR100` phi con firmas fn incompatibles.
- Constantes/aritmetica: `IR101` division por cero constante, `IR102`
  desbordamiento constante, `IR103` negacion con desbordamiento, `IR104`
  desplazamiento fuera de 0..31.
- SSA: `IR105` slot prohibido, `IR106` store prohibido, `IR107` setindex en
  memoria prohibido.
- Efectos: `IR108` efecto no coincide con el analisis, `IR109` pureza no coincide.
- GPU: `IR110` instruccion GPU mal formada, `IR111` unidad no soportada,
  `IR112` N no positivo, `IR113` operador no soportado.
- Referencias: `IR114` deref de no referencia, `IR115` ref_field de no
  referencia, `IR116` ref_field sobre no struct, `IR117` ref_index de no
  referencia.

### Port Stage1 (`stage1/gen_verificador.gen`)

- Paridad exacta con `verificar_ir(texto, exigir_ssa, efectos, pruebas_internas)`
  en `normal` y `ssa` sobre el corpus y `stage1/casos_verificador/` (100 casos
  extra, indice en `_indice.txt`), `stage1/casos_verificador_ef/` (10 con
  efectos) y `pruebas/` (3 de `pruebas_internas`): `TOTAL=130 FALLOS=0` con
  `PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_verificador.py`.
- Cobertura medida: 78/78 codigos `IRnnn` implementados; 76/78 ejercitados por
  los casos. Implementa firmas de usuario/genericos, `firma_fn`/valores `fn`
  (IR096..IR100), referencias/alloc/arrays/structs (IR094/IR114..IR117),
  dominancia y CFG (IR069..IR072, IR082/IR083/IR085/IR086), constantes i32
  (IR101..IR104), GPU (IR110/IR112), reglas SSA (IR105..IR107), efectos
  (IR108/IR109 con `verifica_con_efectos`) y `pruebas_internas` para
  `__rt_memoria_viva`/`__rt_memoria_liberar`.
- Limite medido: `IR108`/`IR109` requieren el resumen `efectos` externo y se
  activan con `verifica_con_efectos(_pruebas)`; sin filas `F|` no contrastan
  efectos. Solo comparan funciones presentes en `.ef` y en la IR: `IR108`
  contrasta io, entorno, panico, llamada_indirecta, gpu y memoria;
  `panico_aritmetico` solo se denuncia si la IR lo tiene y `.ef` no; `IR109`
  contrasta pureza cuando `.ef` marca `gpu=0`. `panico_indice`, `bucle_while`,
  `escrituras` y `retorno_temprano` no se contrastan con IR108/IR109 (guian la
  DCE del optimizador). `IR111`/`IR113` son comprobaciones defensivas no
  alcanzables desde IR textual porque el parser GPU restringe unidad y operador.

## 3. `gen_cfg.py`

Ruta Python: `src/ir/gen_cfg.py`. Sin dependencias externas.

### API publica

- `es_etiqueta(s) -> bool`: etiqueta `.nombre:` o `nombre:`.
- `es_terminador(s) -> bool`: `jump`, `brfalse`, `ret`, `panic`.
- `Bloque(nombre, lineas, numeros=None)`:
  - Atributos: `nombre`, `lineas` (sin etiqueta), `numeros`, `succ[]`, `pred[]`.
  - `terminador() -> (indice, texto) | (None, None)`.
- `construir_cfg(cuerpo, numeros=None) -> CFG`
  - `cuerpo`: lista de lineas IR de una funcion, sin `fn` ni llaves. Ignora
    lineas vacias y comentarios `;`/`#`.
  - `numeros`: lista paralela opcional de numeros de linea originales.
  - Crea bloques por lideres: inicio, etiquetas y linea siguiente a terminador.
  - Bloque inicial sin etiqueta se llama `entry`; los demas sin etiqueta `.B1`,
    `.B2`, ...; etiqueta explicita conserva su nombre sin `:`.
  - Aristas: `jump` -> destino; `brfalse cond, .L` -> destino y caida al
    siguiente bloque si existe y es distinto; `ret`/`panic` -> sin sucesores;
    bloque sin terminador cae al siguiente; bloque vacio cae al siguiente.
  - Rellena `succ` y `pred` (sin duplicados, orden de aparicion).
  - Error: `ValueError("etiqueta duplicada: <nombre>")`.
- `CFG(bloques)`:
  - Atributos: `bloques`, `mapa` (nombre->Bloque), `entrada` (`entry` si existe,
    si no el primero).
  - `alcanzables() -> list[str]` en orden de bloques.
  - `dominadores(alcanzables=None) -> dict[b, set[b]]` (incluye el propio nodo).
  - `idom(dom=None) -> dict[b, b|None]`; entrada -> `None`.
  - `fronteras(dom=None, idom=None) -> dict[b, set[b]]` de dominancia.
  - `arbol_dominador(dom=None, idom=None) -> dict[b, list[hijos]]`.
- CLI de prueba lee lineas de stdin, ignora `fn `, `struct ` y `}` e imprime
  bloques con `succ`, `pred`, `dom` ordenados.

## 4. `gen_pases_ssa.py`

Ruta Python: `src/ir/gen_pases_ssa.py`.

### API publica

- `sccp_ssa(texto) -> (texto_ssa, cambios:int)`
  - SCCP sobre IR SSA: propaga constantes, pliega `brfalse` constante, elimina
    bloques inalcanzables y entradas phi de predecesores muertos.
- `propaga_constantes_ssa = sccp_ssa` (alias exacto, misma identidad).
- `cse_ssa(texto) -> (texto_ssa, cambios:int)`
  - CSE/GVN sobre arbol dominador; reutiliza expresiones identicas ya dominadas
    mediante `%tN = alias %tM`; conserva orden de panicos.
- `resumen_ssa(texto) -> dict`
  - Claves: `lineas`, `bloques`, `phis`, `alias`, `ramas`, `saltos`, `funciones`,
    `llamadas`.
- Entrada: texto IR SSA textual (sin slots/load/store). Salida: texto y numero
  de cambios; no verifica la IR (el llamador debe llamar al verificador).
- Sin codigos de error propios: los errores de formato son responsabilidad del
  verificador.

## 5. `gen_opt_ssa.py`

Ruta Python: `src/ir/gen_opt_ssa.py`. Depende de `gen_tipos_ir`, `gen_opt`,
`gen_pases_ssa` y, en `optimiza_ssa`, de `gen_ia_loop`, `mini_egraph` y
`gen_verificador`.

### API publica

- `pliega_ssa(texto) -> (texto_ssa, cambios:int)`
  - Plegado de constantes i32/bool/f32/f64; division truncada hacia cero; no
    pliega division por cero, INT_MIN / -1 ni overflow.
- `propaga_alias_ssa(texto) -> (texto_ssa, cambios:int)`
  - Propaga alias encadenados y phis triviales/constantes equivalentes; elimina
    definiciones de copia y actualiza `firma_fn` cuando aplica.
- `elimina_muertos_ssa(texto, funciones_puras=None, efectos=None) -> (texto_ssa, cambios:int)`
  - DCE de definiciones puras hasta punto fijo. Con `efectos` retira llamadas
    directas no usadas a funciones descartables y conserva panico aritmetico.
- `inline_ssa(texto, max_instr=24) -> (texto_ssa, cambios:int)`
  - Inlining de funciones de un bloque sin recursion.
- `aplica_egraph_ssa(texto) -> (texto_ssa, cambios:int)`
  - Simplifica `x+0`, `x*1`, `x*0`, `x-0`; si `mini_egraph` no existe devuelve
    `(texto, 0)`. No aliasa literales.
- `optimiza_ssa(texto, efectos=None, inline=True, max_vueltas=6, usar_ia=True, pruebas_internas=False) -> texto_ssa`
  - Bucle de pases: `pliega_ssa`, `sccp_ssa`, `propaga_alias_ssa`, `aplica_ia_ssa`
    (si `usar_ia`), `aplica_egraph_ssa`, `inline_ssa` (si `inline`) y
    `elimina_muertos_ssa` hasta punto fijo.
  - Si hay cambios antepone `; opt-ssa: <total> cambios\n`.
  - Con `efectos` dict llama a `exige_ir_valida(..., exigir_ssa=True, efectos=efectos,
    pruebas_internas=pruebas_internas)`; puede lanzar `ErrorIR` con codigos del
    verificador (IR108/IR109, etc.).
- Sin codigos de error propios.

### Port Stage1 (`stage1/gen_opt_ssa_base.gen` -> `stage1/gen_opt_ssa.gen`)

- `stage1/gen_opt_ssa_base.gen` es la fuente escrita a mano del optimizador;
  `stage1/gen_opt_ssa.gen` es el artefacto generado que compone ese base con el
  verificador filtrado. El generador no lee ni reescribe el artefacto generado
  como fuente: lee el base y compone por separado `gen_opt_ssa.gen` y el pipeline
  (este ultimo desde el base, con el verificador prefijado `ver_`).
- Paridad de corpus: 15/15 casos (3 corpus + 7 extra + 5 con efectos) y contratos
  de `pruebas_internas`, `IR108` general, `IR109` de pureza, `liberar` y
  `.ef` vacio (`vacio_ef`) en `paridad_opt.py`
  (`TOTAL=20 FALLOS=0`, `NEGATIVAS=5/5`).
- El port aislado usa `pruebas_internas` cuando recibe `.ef`: la validacion
  final llama al verificador embebido (`ver_verifica_con_efectos_pruebas` con
  `exigir_ssa=true`), que comprueba estructura, efectos y helpers internos.
  `optimiza_ssa` recibe `tiene_ef` explicito: `tiene_ef=true` significa que hay
  `.ef` (aunque tenga cero bytes) y ejecuta la validacion estructural completa,
  como `efectos={}` en Python; `tiene_ef=false` significa ausencia de `.ef` y no
  valida, como con `efectos=None` en Python. La DCE usa el mismo flag: con
  `.ef` vacio conserva la aritmetica muerta potencialmente panica como
  `efectos={}`; sin `.ef` usa la ruta historica sin efectos. La DCE con `.ef`
  reutiliza el mapa y el parser del verificador (`ver_VefMapa`,
  `ver_vef_carga`, `ver_vef_cierra`, `ver_vef_idx`, `ver_vef_csv_tokens`); no
  mantiene un `OptEf` ni un cierre propio. `panico_indice`, `bucle_while` y
  `escrituras` guian la DCE, pero no tienen comprobacion IR108/IR109; con `.ef`
  vacio la validacion estructural se ejecuta igualmente y no produce
  diagnosticos de efectos.
- `pruebas_neg/vacio_ef.ssa` comprueba ambos lados: sin `.ef` la salida
  coincide exactamente con Python (`efectos=None`, sin validacion y con DCE sin
  efectos); con `.ef` vacio `valido_min.ssa` conserva la aritmetica muerta como
  `efectos={}` y una SSA estructuralmente invalida devuelve el mismo primer
  diagnostico (`IR051`).
- La API devuelve un unico `ERROR|codigo|mensaje` con el primer diagnostico
  (Python lanza `ErrorIR` con la lista completa). El pipeline unificado propaga
  `pruebas_internas` en `pipe_flujo_ef` a efectos, verificador y optimizador;
  los casos base y `opt_ef`/`verificador_ef` usan `false`, y
  `pruebas_ef/viva.ssa`, `pruebas_ef/memoria_viva.ssa` y `pruebas_ef/liberar.ssa`
  usan `true`.
- Caso de paridad `stage1/casos_opt_pruebas/viva` (`_indice.txt`, llamada
  `__rt_memoria_viva`): con `pruebas_internas=true` se compara la salida
  optimizada exacta; con `false` se compara exactamente el primer diagnostico
  de Python (`IR073`, `funcion no declarada: __rt_memoria_viva`).
  `viva_aridad.ssa` compara el mensaje exacto del diagnostico `IR074` (`espera
  0 argumentos, recibe 1`). La negativa de memoria (`viva_sin_memoria.ef`)
  compara exactamente el primer `IR108` de Python.
- Casos `stage1/casos_opt_pruebas/ir108_general` e `ir109_pura`: el primero
  compara el primer `IR108` general de IO (`println` en IR con `.ef` sin IO);
  el segundo compara el primer `IR109` de pureza (`main` pura en IR con
  `pura=0` en `.ef`).
- Caso `stage1/casos_opt_pruebas/liberar` (`__rt_memoria_liberar`): con
  `pruebas_internas=false` compara el primer diagnostico `IR073` de Python;
  con `true` la salida optimizada exacta y, con `liberar_sin_memoria.ef`, el
  primer `IR108` de memoria; tambien entra en el pipeline como
  `pruebas_ef/liberar.ssa`.
- Caso real del pipeline `stage1/casos_opt_pruebas/memoria_viva`: `.gen` con
  `__rt_memoria_viva` y `__rt_memoria_liberar` en llamadas transitivas
  (`main -> llama -> contador` y `main -> libera`), `.ssa` generada por Stage0
  con `pruebas_internas=True` (sin el flag falla por `__rt_memoria_liberar`)
  y `.ef`; entra como `pruebas_ef/memoria_viva.ssa` con `pruebas_internas=true`,
  sin diagnosticos y con optimizacion y verificacion final exactas frente a
  Python. El optimizador propaga `pruebas_internas` en esas llamadas
  transitivas y conserva sus efectos.

## 6. `gen_ssa.py`

Ruta Python: `src/ir/gen_ssa.py`. Depende de `gen_cfg` y `gen_tipos_ir`.

### API publica

- `a_ssa(ir_texto) -> texto_ssa`
  - Entrada: IR tipada normal (con slots/load/store).
  - Salida: IR SSA sin slots/load/store escalares; agrega `zero` para valores sin
    inicializar y `firma_fn` cuando hay valores fn; structs/arrays usan
    `getfield`/`setfield`/`getindex`/`setindex` funcionales.
  - Construye CFG, dominadores, idom, fronteras, inserta phi en fronteras y
    renombra sobre el arbol dominador (Cytron).
  - Preserva cabecera/estructuras y funciones no tocadas; anade preheader
    explicito si la funcion empieza por etiqueta.
- `main` (ejecucion directa): `python src/ir/gen_ssa.py archivo.gen` imprime SSA.
- Sin codigos de error propios: asume IR de entrada valida; la salida se valida
  con `gen_verificador.verificar_ir(ssa, exigir_ssa=True)`.

## Corpus de paridad y comando

Corpus de entrada:

- `tests/paridad_buffy/efectos/*.gen`: programas GENESIS para `gen_efectos`.
- `tests/paridad_buffy/ir/cfg_*.ir`: IR normal valida para `gen_cfg` y `gen_ssa`.
- `tests/paridad_buffy/ir/malo_*.ir`: IR con errores para `gen_verificador`.
- `tests/paridad_buffy/ssa/pass_*.ssa`: SSA para `sccp_ssa`, `cse_ssa` y
  `resumen_ssa`.
- `tests/paridad_buffy/ssa/opt_*.ssa`: SSA para los pases de `gen_opt_ssa`.
- `tests/paridad_buffy/ssa/malo_*.ssa`: SSA invalida para `gen_verificador`.

Goldens:

- `tests/golden_buffy_efectos.json`
- `tests/golden_buffy_cfg.json`
- `tests/golden_buffy_ssa.json`
- `tests/golden_buffy_pases_ssa.json`
- `tests/golden_buffy_optimizador.json`
- `tests/golden_buffy_verificador.json`
- `tests/golden_buffy_pipeline.json`
- `tests/golden_buffy_pipeline_ef.json`

Comparacion exacta contra Python:

```
python tests/paridad_buffy.py
```

Regenerar goldens (solo si cambia la referencia Python de forma deliberada):

```
python tests/paridad_buffy.py --actualizar
```

Cada golden guarda la salida completa de la referencia Python para cada entrada.
La comparacion usa igualdad por valor y tipos; las listas y el texto IR/SSA se
comparan en orden exacto. El script devuelve codigo 0 solo si los siete modulos
coinciden.

## Orden de migracion acordado

1. Lexer y parser: ya medidos en `stage1` (108/108 y AST exacto).
2. `gen_efectos.py`: Buffy.
3. SSA (`gen_cfg`, `gen_ssa`, `gen_pases_ssa`, `gen_opt_ssa`, `gen_verificador`):
   Buffy.
4. `gen_tipos.py`, `gen_ir.py`, backends y CLI: en curso por Xoxete.
5. Bootstrap de `stage1`: las dos partes.

Piloto `gen_cfg.py -> gen_cfg.gen`: hecho.
- Port: `stage1/gen_cfg.gen` (CFG, alcanzables, dominadores, idom, fronteras y
  arbol dominador sobre `tests/paridad_buffy/ir/cfg_*.ir`).
- Comparador de paridad contra `gen_cfg.py`: `PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_cfg.py`.
- Resultado: `TOTAL=6 FALLOS=0` (6 ficheros `ir/cfg_*.ir`).

Piloto `gen_efectos.py -> gen_efectos.gen`: hecho.
- Port: `stage1/gen_efectos.gen` (parser S-expr, hoist de lambdas, monomorfizacion de genericos, pureza y motivos de bucles sobre `tests/paridad_buffy/efectos/*.gen`).
- Comparador de paridad contra `gen_efectos.py`: `PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_efectos.py`.
- Resultado: `TOTAL=10 FALLOS=0` (3 corpus + 5 efectos + `pruebas/viva_false.gen` y `viva_true.gen`).

Piloto `gen_ssa.py -> gen_ssa.gen`: hecho.
- Port: `stage1/gen_ssa.gen` (CFG, dominancia, slots, phis, renombrado Cytron y ensamblado sobre `tests/paridad_buffy/ir/cfg_*.ir`, `ir/malo_*.ir` y `tests/paridad_buffy/ssa/*.ssa`).
- Comparador de paridad contra `gen_ssa.py`: `PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_ssa.py`.
- Resultado: `TOTAL=17 FALLOS=0` (6 cfg + 3 malo + 8 SSA).

Piloto pipeline integrado (`stage1/gen_pipeline.gen`):
- Generador oficial `stage1/genera_pipeline.gen` + GLUE en `stage1/pipeline_glue.txt`.
- `paridad_genera_pipeline.py`: `TOTAL=6 FALLOS=0` (deriva, determinismo y paridad GENESIS==Python de `gen_pipeline.gen` y `gen_opt_ssa.gen` completos, compuesto `gen_opt_ssa.gen` desde `gen_opt_ssa_base.gen`, base sin modificar y restauracion de ambos artefactos).
- `paridad_pipeline.py`: `TOTAL=21 FALLOS=0`, `NEGATIVAS=12/12`, cadena de 31 entradas (17 base + 14 con efectos, incluidos `pruebas_ef/viva.ssa`, `pruebas_ef/memoria_viva.ssa` y `pruebas_ef/liberar.ssa` con `pruebas_internas=true`).
