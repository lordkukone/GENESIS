# STAGE1 - el compilador de GENESIS escrito en GENESIS

## Estado actual (medido, 29/12/2026)

| Pieza | Fichero | Estado |
|---|---|---|
| Lexer | `stage1/lexer.gen` | **108/108** archivos con paridad exacta contra `lex()` de Python (0 DIF, 0 skip) |
| Parser | `stage1/parser.gen` | **PARIDAD EXACTA** del AST (S-expr) contra `parsear()` de Python en el programa gordo |
| Semantica | `stage1/semantica.gen` | Fase 1: S-expr -> arena + tabla de declaraciones/firmas; `FRS=175`, esperadas=176, unica diferencia lambda hoisted `doble`; `RC=0`. Fase 2 parcial: AST comun (arena S-expr), tipos canonicos (`i32`, `bool`, `str`, structs, enums no genericos, arrays fijos `[T; N]`, tuplas `(T, U)`), resolucion de nombres e inferencia local de un subconjunto; incluye metodos concretos/traits basicos, enums/`match` de sentencia, patrones de tupla en `match` y `let` con destructuring de tuplas, y constantes globales `const` escalares y arrays fijos; `paridad_semantica.py` `TOTAL=187 FALLOS=0 POSITIVOS=60 NEGATIVAS=127` |
| CFG | `stage1/gen_cfg.gen` | paridad exacta en el corpus CFG; `TOTAL=6 FALLOS=0` |
| Efectos | `stage1/gen_efectos.gen` | paridad exacta; `TOTAL=10 FALLOS=0` (incluye `pruebas/viva_false` y `viva_true` con `__rt_memoria_*`) |
| SSA | `stage1/gen_ssa.gen` | paridad exacta; `TOTAL=17 FALLOS=0` |
| Verificador | `stage1/gen_verificador.gen` | **78/78 codigos IR implementados**, 76/78 ejercitados; `TOTAL=125 FALLOS=0` (17 corpus + 100 casos extra + 6 con efectos + 2 de `pruebas_internas`) |
| Pases SSA | `stage1/gen_pases_ssa.gen` | paridad exacta en 3/3 corpus `pass_*.ssa` (SCCP/CSE/resumen); `TOTAL=3 FALLOS=0` |
| Optimizador SSA | `stage1/gen_opt_ssa.gen` | `TOTAL=18 FALLOS=0` (15 casos de corpus: 3 corpus + 7 extra + 5 con efectos, mas contratos de `pruebas_internas`: `viva` y `liberar`, y de `.ef` vacío: `vacio_ef`), `NEGATIVAS=3/3`; con `.ef` (incluso vacío) valida la salida con el verificador embebido completo (`ver_verifica_con_efectos_pruebas`) y `pruebas_internas`; `tiene_ef` distingue ausencia de `.ef` de `.ef` vacío; API de corpus con efectos, `inline`, `max_vueltas`, `usar_ia`; devuelve el primer diagnóstico como `ERROR|codigo|mensaje` |
| Tipos compartidos | `stage1/gen_tipos_ir.gen` | paridad exacta 63/63 lineas contra `gen_tipos_ir.py` (tipos, arrays, mapas C/LLVM, helpers i32); representacion textual adaptada |
| Pipeline unificado | `stage1/gen_pipeline.gen` | IR/SSA -> SSA -> efectos -> verificador -> pases -> optimizador -> verificador final + cadena integrada: `cadena 31 entradas (base=17 ef=14)`, `NEGATIVAS=12/12`, `TOTAL=21 FALLOS=0`; incluye `pruebas_ef/viva.ssa`, `pruebas_ef/memoria_viva.ssa` y `pruebas_ef/liberar.ssa` con `pruebas_internas=true` en el flujo con efectos; incluye limpieza de `mains`; `gen_cfg` queda fuera del generador |
| Generador pipeline | `stage1/genera_pipeline.gen` + `stage1/pipeline_glue.txt` | generador oficial en GENESIS; `paridad_genera_pipeline.py` `TOTAL=3 FALLOS=0`; `genera_pipeline.py` queda solo como oraculo de paridad |

`gen_pipeline.gen`: 572 funciones (incluido `main`), 14304 lineas, 515658 bytes, 0 `*_main_orig`, un unico `main`. El bloque de verificador embebido de `gen_opt_ssa.gen` (4046 lineas, solo funciones alcanzables desde `ver_verifica_con_efectos_pruebas`) lo regenera `genera_pipeline.gen` y no se duplica en el pipeline: al componer se quita y se usa el verificador prefijado `ver_`. Las cifras de la tabla son las mediciones vigentes; el historial solo conserva cifras marcadas como historicas.

Pendiente: semantica (resto), IR, backends (C/LLVM/CUDA), runtime/`__rt_*`, CLI nativo y bootstrap.

Limites conocidos:
- El verificador cubre 78/78 codigos implementados; `IR108`/`IR109` se activan con `verifica_con_efectos`. `IR111`/`IR113` existen como comprobaciones defensivas, pero el parser GPU no los alcanza desde IR textual (igual que en Python).
- `pruebas_internas` tiene comportamiento real en efectos y verificador: efectos clasifica los helpers `__rt_memoria_viva`/`__rt_memoria_liberar` como memoria solo con el flag; el verificador registra sus firmas y efectos solo con el flag. En el optimizador aislado `pruebas_internas` **no es un parametro inerte**: al pasar `.ef` la validación final llama al verificador embebido (`ver_verifica_con_efectos_pruebas` con `exigir_ssa=true`) y comprueba efectos y helpers `__rt_memoria_*` (con `false` rechaza `IR073`; con `true` acepta y comprueba aridad `IR074`). `optimiza_ssa` recibe `tiene_ef` explícito: con `.ef` (incluso vacío) ejecuta la validación estructural completa y de efectos (`efectos={}` en Python); sin `.ef` no ejecuta validación final, como con `efectos=None` en Python. `pruebas_neg/vacio_ef.ssa` cubre ambos contratos: sin `.ef` la salida coincide exactamente con Python; con `.ef` vacío una SSA estructuralmente inválida produce el mismo primer diagnóstico (`IR051`). La API devuelve un único `ERROR|codigo|mensaje` con el primer diagnóstico; Python lanza `ErrorIR` con la lista completa. El pipeline unificado propaga `pruebas_internas` en `pipe_flujo_ef` a efectos, verificador y optimizador; los casos base y `opt_ef`/`verificador_ef` usan `false`, y los casos integrados `pruebas_ef/viva.ssa`, `pruebas_ef/memoria_viva.ssa` y `pruebas_ef/liberar.ssa` usan `true`. Caso de paridad `stage1/casos_opt_pruebas/viva` (índice `_indice.txt`, llamada `__rt_memoria_viva`): con `pruebas_internas=true` la salida optimizada coincide exactamente con Python; con `false` Stage1 coincide exactamente con el primer diagnóstico de Python (`IR073`), y `viva_aridad.ssa`/`viva_sin_memoria.ef` comparan exactamente el primer diagnóstico (`IR074`/`IR108`). El caso `stage1/casos_opt_pruebas/liberar` (llamada `__rt_memoria_liberar`) rechaza con `pruebas_internas=false` el primer diagnóstico `IR073` de Python y acepta con `pruebas_internas=true` la salida optimizada exacta; entra en el pipeline como `pruebas_ef/liberar.ssa`. El caso real `stage1/casos_opt_pruebas/memoria_viva` parte de un `.gen` con `__rt_memoria_viva` y `__rt_memoria_liberar` en llamadas transitivas, con `.ssa` generada por Stage0; entra en el pipeline como `pruebas_ef/memoria_viva.ssa` con `pruebas_internas=true`, sin diagnósticos y con optimización y verificación final exactas frente a Python.
- `semantica.gen` cubre arena/firmas y la Fase 2 parcial: funciones libres, locales con ambitos lexicos, parametros, structs no genericos, campos, llamadas, literales, operadores, `if`/`while`/`for`, `if` de expresion, `break`/`continue`, `assert`/`panic`, `return`, casts numericos `as` (con comprobacion de constantes NaN, infinito y rango) y arrays de longitud fija (literal, indice con cotas constantes, asignacion a elemento, anotacion fija o abierta en `let`, parametros, retorno y campos). `paridad_semantica.py` compara en positivos las declaraciones inferidas (nombre, tipo, mutabilidad) observadas en `Ambito.declara` de Python y en negativos codigo y mensaje exactos de `ErrorTipos`; no compara linea/columna (la arena S-expr aun no tiene spans). Incluye constantes globales `const` escalares (`i32`, `f32`, `f64`, `bool`, `str`) y arrays fijos `[T; N]`, con referencias cruzadas, evaluacion de operadores constantes, deteccion de ciclos y rechazo de duplicados, colisiones, tipos no soportados y modificacion. Incluye metodos concretos (`fn T.m`, `impl T`, `self`/`mut self`, llamadas y asignacion a campos), traits basicos (validacion de metodos/firmas y metodos por defecto), enums no genericos (variantes unit/tupla), `match` de sentencia sobre escalares, enums y tuplas (literales, comodin `_`, variantes con ligado de campos, patrones de tupla anidados con `_` y `..`, y exhaustividad) y tuplas `(T, U)` con literales, acceso `.0`/`.1`, parametros/retorno, anotaciones y `let` con destructuring de tuplas (anidado, `_`, `..`, anotacion y `mut`, con aridad y tipos comprobados). Siguen sin portar arrays abiertos en parametros/retorno, genericos, traits/enums genericos, patrones de struct o variantes anidadas en `match`, `match` de expresion, referencias (`&T`/`&mut T`, `&self`), ownership, prestamos, lifetimes, closures, metodos genericos ni monomorfizacion.
- No hay rutas absolutas `G:/GENESIS` en `stage1/*.gen`, `stage1/*.py` ni `pipeline_glue.txt`; los corpus se leen desde ficheros `_indice.txt` relativos a la raiz.

### Como se mide

```sh
PYTHONDONTWRITEBYTECODE=1 python src/tools/gen_cli.py check stage1/<fichero>.gen
PYTHONDONTWRITEBYTECODE=1 python src/tools/gen_cli.py run stage1/genera_pipeline.gen --via c
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_lexer.py
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_parser.py
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_firmas.py
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_semantica.py
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_cfg.py
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_efectos.py
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_ssa.py
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_verificador.py
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_pases.py
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_opt.py
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_tipos_ir.py
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_genera_pipeline.py
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_pipeline.py
PYTHONDONTWRITEBYTECODE=1 python tests/paridad_buffy.py
```

### Hashes SHA-256 del estado actual

```text
a3de98f4192bab1fa8ee3a26d74fca4ef28bcdccbf87941652c314a06a2ee9fd  stage1/lexer.gen
bce0c9acb3ee5174e0cf419b07203641353886fb4f5f3dee3a4bc5fc60fa2019  stage1/parser.gen
0c4a0d3e24b820f9e128fa8995f94f4b8114fe2e1e95e02eeab6504e85c7bfaf  stage1/semantica.gen
c974c05db2765a3939c1f9a47f10d42923969c096e4b01e8fe6a9a6b1f9e5359  stage1/gen_cfg.gen
b26d2c8c8f90d964ccc3966f24ce0973d61c6da0247d30f4abf4dac3ddc03b0d  stage1/gen_efectos.gen
86edce399aa4363da1657f94d62a287f7fd552ad2da58942c8fc377356607ec8  stage1/gen_ssa.gen
3a787a8f64a6373c3c569487016c1bd4335fb84f655d3233700982f3d843e220  stage1/gen_verificador.gen
f9dbf6217d6f5bbf6418228e366c27ad8a476e0f6e9c1f50d0b0a27794a2f4a3  stage1/gen_pases_ssa.gen
d75fa956b1de111ef8db67e8f2e4acaf8dc8d4bf3d42cc2f8aabde164c631929  stage1/gen_opt_ssa.gen
e3edf416b296a479a8c228b0e879c80e69aaedf3368ed6a000a56187296b8629  stage1/gen_tipos_ir.gen
51c443a1b1632e3980bef1f8943edd888a7d80930de51c362532a4997849c3f5  stage1/gen_pipeline.gen
e0b3f72ffc920ffe16f2349f986f1f6b23bc4c860e3f6b378af606ab7fb2d2f4  stage1/genera_pipeline.gen
09307f510e9829d743ebb75cfc82e13020a42f78a23ca3370ebac85fb6358923  stage1/genera_pipeline.py
440fa1bc8e7eaf043353193c8a6003190add4e9547dc40d75d49caff6174292d  stage1/pipeline_glue.txt
edd6c473de8df69c025faf0160211fd3740d6511d5f450eed9114eb5f34f912c  stage1/paridad_lexer.py
b98e835ca24e5f055b78f5d6898130b88bca48a26f18d4f493653c83f2d68a6b  stage1/paridad_parser.py
7ebe934f1b99365052e66e1f9e152786daee6020a2e1fc8e7ce0d0bf71437a63  stage1/paridad_firmas.py
9e96e27660cf083d30f0d284fe76673bc1f7305aa3fa910c7fd1468bb7afef38  stage1/paridad_semantica.py
37a031a5f27c8010cb67eaf2d7d499670cbc0f9ed5cd512f03fd3cd2afaac863  stage1/paridad_cfg.py
e19cac4961e057e55f53c6e195d40fba5a31692bad3c4fcb8b2dedfd6fa34064  stage1/paridad_efectos.py
2d8c087be5b9910071799481e9b8c1e1e5f26f295394fae6c0d82570c20af3f7  stage1/paridad_ssa.py
87443706866b83ff5f778ba365ab98d611502ab17c32f68daf21c5fbab36adc8  stage1/paridad_verificador.py
bbcf6fbc70c450a80646c6d121062f1f67fbf563ca2b7eb4c11819dde4665430  stage1/paridad_pases.py
dba0926fdd2c469813b13e9a2fa4a50b339fbde2d5f7ac3172f17f9888237d73  stage1/paridad_opt.py
2e06e0687fb6692e93b15bbfd010b2100f22a6b8380f808d0d8a730019f60858  stage1/paridad_tipos_ir.py
54e84732836e3e5bedb23d906e3932165d5f1246981fa2791e5820c45cb84268  stage1/paridad_genera_pipeline.py
94a6be30324657d9287f187080f8285181c0fe87e96ddd60d19cbf4e10a0f193  stage1/paridad_pipeline.py
d350ee0cac70cf11b831a0eee737f3a823fbf659795aa6b3706bc5afc267a013  tests/paridad_buffy.py
52d9972aa1eadc2f0eebcf4962c1e473fe5a611aa8b15ec8ecf4554a3904ad9e  tests/golden_buffy_pipeline.json
4e242373b0f1b0a6fb933868575f16fbfd16a772df1e1777c67014662298022e  tests/golden_buffy_pipeline_ef.json
61f4b524140de0028b85513bbd689055341f66d7737d0620c22b52456c76846d  tests/golden_buffy_optimizador.json
44d02a0deec4eb24a07518d549ee18c211a9c5eee75d23ad004f2135875c04be  tests/golden_buffy_pases_ssa.json
49cc565537661dd46681acc05ad2a6a3ef710998a381bd626dd47b3fca2e5cbc  tests/golden_buffy_verificador.json
846d160b4813a43a14834b5f10c2edac50777ceae467a5934a5d7161e741e0c9  tests/golden_buffy_ssa.json
f0368a2b87f7c04b9fe794b2658e4a5c55d6976d7c7fc944c5f86ea4e1ecc745  tests/programas/_indice.txt
f8b8a65e10ebbd616d7063eab4abc98588c5b77518a654a92ad2c059a4cae7d7  tests/paridad_buffy/_indice_cfg.txt
3f292bf052e7d953bb466d33be16f5df87e03aae34262bf660049027d931baf1  tests/paridad_buffy/_indice_ssa.txt
f36e5422833865d9dbbf26a0ba3717237f85f6e3eaa4a3e56157357f823eaba2  tests/paridad_buffy/efectos/_indice.txt
98ba9ad5867f0687728868d2cc8c4fe67cc39f6c393c80135d57ce058d394dac  tests/paridad_buffy/ssa/_indice_pases.txt
a049ce7a5144db209070204f2ee2142fe53b14562a1ea943c0739d51bd1b6f04  tests/paridad_buffy/ssa/_indice_opt.txt
55094e6e1550dbe440add77a0c6e3df37951ee6f3585dcbe0d00cc77b0e98f22  stage1/casos_opt/_indice.txt
1c79cd5f0585c56e6241ad981ef5c23bebda104078242c4b9063bc0e61033aa5  stage1/casos_opt_ef/_indice.txt
aec2b73e5eb9d6e90f5d7b894af3b0bd7f05f16d26f7c46f8a2b021df82abf37  stage1/casos_verificador/_indice.txt
faef036b58a5d242bf9bed83737e1ae592dbfc77d2ce30a35bc54895fa9b2968  stage1/casos_verificador_ef/_indice.txt
ab17f199045fe6e0d33e7436e6622a8f5e954b32ce87987643be59ad9f0507c1  stage1/casos_opt_pruebas/_indice.txt
```

## Historial util

- **Commits por etapa:** `f7a999f` (verificador; medicion historica de ese commit retirada), `b94da53` (pases SSA, 3/3), `34256c9` (verificador, pases, optimizador SSA y pipeline unificado), `e20de39` (tipos compartidos y migracion), `b957178` (mas casos del optimizador y pipeline), `cfc3bb6` (poda del optimizador y pipeline) y `91ff511` (arreglo de `paridad_firmas.py` para leer `_indice.txt` y ejecutar desde la raiz).
- **26/12:** `parser.gen` y `semantica.gen` pasan `tok` por referencia (`&Vec<str>`); en `semantica.gen` la arena usa `&mut Vec<...>`, `s` se pasa por valor y se evita un conflicto de prestamo en `cuenta_hijos`.
- **28/12:** integrados efectos y verificador (`IR108`/`IR109`, `verifica_con_efectos`), DCE con efectos en el optimizador y casos `casos_opt_ef`/`casos_verificador_ef`. Se sustituyen listas fijas y rutas absolutas por indices `_indice.txt`; los ports y el pipeline usan rutas relativas a la raiz.
- **28/12:** el pipeline queda con `main` unico: `genera_pipeline.py` elimina los `main` de modulo antes de renombrar; la cadena integrada pasa por SSA -> efectos -> verificador -> pases -> optimizador -> verificador y conserva las negativas IR/SSA.
- **29/12:** el generador oficial del pipeline pasa a `genera_pipeline.gen` con el GLUE unico en `pipeline_glue.txt`; Python queda solo para paridad. Se anade poda de funciones no alcanzables desde `main`, se elimina `cfg` de `MODULOS` (sin funciones alcanzables) y se quitan wrappers sin uso (`pipe_stage_efectos`, `pipe_stage_pases`, `pipe_ruta`, `optimiza_ssa_ef`).
- **29/12:** revision de negativas `ir/malo_*` y `verificador_ir`: se quita el wrapper trivial `pipe_stage_verificar`, el flag duplicado `vir_ok`, el import indirecto de `paridad_verificador` y un conteo doble de `total`; las paridades siguen verdes (`TOTAL=21 FALLOS=0`, `NEGATIVAS=12/12`).
- **29/12:** se retira la opcion duplicada `optimiza_ef_pruebas` de los casos con efectos y `opt_negativo_flags.ssa` queda como `opt_recursion.ssa`. `pruebas_internas` tiene soporte real en efectos y verificador; el optimizador aislado embebe el verificador prefijado (`ver_verifica_con_efectos_pruebas`) y valida la salida optimizada con efectos y helpers internos (`IR073` sin flag, `IR074` de aridad, `IR108`/`IR109`); `paridad_opt.py` compara el primer diagnostico exacto y anade `viva_aridad.ssa`. El generador regenera el bloque embebido y lo omite al componer el pipeline; en ese momento el pipeline usaba el verificador con efectos sin `pruebas_internas` (luego paso a propagarlo en `pipe_flujo_ef`).
- **29/12:** limpieza del optimizador y pipeline: se eliminan 12 funciones muertas del optimizador (validacion antigua duplicada), el bloque embebido se poda a las 152 funciones alcanzables y el generador comparte la alcanzabilidad (`gp_alcanzables`/`_alcanzables`); `paridad_opt.py`, `paridad_genera_pipeline.py` y `paridad_pipeline.py` siguen verdes.
- **29/12:** Fase 2 parcial de semantica: representacion comun de AST (arena S-expr) y tipos canonicos en `semantica.gen`, resolucion de nombres e inferencia local para funciones/locales/structs/campos/llamadas/control; se anade `paridad_semantica.py` con 6 casos positivos y 19 negativos contra `gen_tipos.py` (`TOTAL=25 FALLOS=0`) y se mantiene `paridad_firmas.py` en verde (`FRS=175`, `RC=0`).
- **29/12:** Fase 2 de semantica, `if` de expresion: el parser interno de `semantica.gen` emite `ifexpr`, la Fase 2 exige condicion `bool`, ramas del mismo tipo y propaga el tipo; se anaden 4 positivos y 4 negativos (`paridad_semantica.py` `TOTAL=91 FALLOS=0 POSITIVOS=30 NEGATIVAS=61`) y se mantiene `paridad_firmas.py` en verde (`FRS=175`, `RC=0`).
- **29/12:** Fase 2 de semantica, casts numericos: `semantica.gen` infiere `as` entre `i32`, `f32` y `f64`, rechaza destinos no numericos con el mismo formato de Python y comprueba constantes flotantes convertidas a `i32` (NaN, infinito y rango, con redondeo `f32`); se anaden 5 positivos y 11 negativos (`paridad_semantica.py` `TOTAL=83 FALLOS=0 POSITIVOS=26 NEGATIVAS=57`) y se mantiene `paridad_firmas.py` en verde (`FRS=175`, `RC=0`).
- **29/12:** Fase 2 de semantica, control de flujo: `for` con variable `i32` inmutable y ambito propio, `break`/`continue` solo dentro de bucle, `assert` de tipo `bool` y `panic` de tipo `str` con terminacion de bloque; se anaden 6 positivos y 11 negativos (`paridad_semantica.py` `TOTAL=67 FALLOS=0 POSITIVOS=21 NEGATIVAS=46`) y se mantiene `paridad_firmas.py` en verde (`FRS=175`, `RC=0`).
- **29/12:** Fase 2 de semantica, arrays de longitud fija: `semantica.gen` representa `[T; N]` en el atomo S-expr, infiere literales, valida indices con cotas constantes, asigna elementos con mutabilidad, comprueba anotaciones fijas y abiertas en `let`, y admite arrays en parametros, retorno y campos; se anaden 9 positivos y 25 negativos (`paridad_semantica.py` `TOTAL=50 FALLOS=0 POSITIVOS=15 NEGATIVAS=35`) y se mantiene `paridad_firmas.py` en verde (`FRS=175`, `RC=0`).
- **29/12:** cadena integrada con `pruebas_internas=true` en efectos: `pipe_flujo_ef` recibe el flag y lo pasa a `ef_ef_efectos_fuente_opt`, `ver_verifica_con_efectos_pruebas` y `opt_optimiza_ssa`; se anade `pruebas_ef/viva.ssa` desde `casos_opt_pruebas/_indice.txt` y el golden `golden_buffy_pipeline_ef.json`; `paridad_pipeline.py` queda en `cadena 29 entradas (base=17 ef=12)`, `NEGATIVAS=12/12`, `TOTAL=21 FALLOS=0` y `paridad_genera_pipeline.py` en 3/3.
- **29/12:** caso real del pipeline con `pruebas_internas=true`: se anade `casos_opt_pruebas/memoria_viva.gen` (contador `__rt_memoria_viva`, liberacion con `__rt_memoria_liberar`, llamadas transitivas), su `.ssa` generada desde el `.gen` y su `.ef`; entra como `pruebas_ef/memoria_viva.ssa` en `golden_buffy_pipeline_ef.json`. La cadena pasa a `30 entradas (base=17 ef=13)` y `paridad_pipeline.py` sigue en `TOTAL=21 FALLOS=0`, `NEGATIVAS=12/12`.
- **29/12:** caso de paridad `liberar` con `__rt_memoria_liberar`: se anade `casos_opt_pruebas/liberar.gen` (`.ssa` generada desde el `.gen` y `.ef`); `paridad_opt.py` confirma rechazo con `pruebas_internas=false` (`IR073`) y salida exacta con `true` (`TOTAL=17 FALLOS=0`, `NEGATIVAS=2/2`), y el pipeline lo incluye como `pruebas_ef/liberar.ssa` (`cadena 31 entradas (base=17 ef=14)`).
- **29/12:** semantica, metodos/traits/enums/match: se anaden metodos concretos (`fn T.m`, `impl T`, `self`/`mut self`, llamadas y asignacion a campos), traits basicos con validacion de metodos/firmas y metodos por defecto, enums no genericos (unit/tupla) y `match` de sentencia sobre escalares/enums con ligado de campos y exhaustividad; 43 casos nuevos en `stage1/casos_semantica/` (15 positivos, 28 negativos; `TOTAL=134 FALLOS=0 POSITIVOS=45 NEGATIVAS=89`) y `paridad_firmas.py` sigue en `FRS=175`.
- **29/12:** semantica, tuplas y destructuring en `let`: `semantica.gen` representa tipos tupla `(T, U)` y `(T,)` en atomos S-expr protegidos, infiere literales, comprueba anotaciones, parametros, retorno y acceso `.0`/`.1`, y liga patrones de tupla anidados con `_`, `..`, anotacion y `mut`; se anaden 16 casos nuevos (6 positivos, 10 negativos; `paridad_semantica.py` `TOTAL=150 FALLOS=0 POSITIVOS=51 NEGATIVAS=99`) y `paridad_firmas.py` sigue en `FRS=175`.
- **29/12:** revision de `pruebas_internas`: efectos y verificador clasifican los helpers `__rt_memoria_*` solo con el flag; en el optimizador la validacion final con efectos es un unico llamado al verificador embebido (`ver_verifica_con_efectos_pruebas`), sin logica alterna. El generador quita el bloque embebido antes de procesar el modulo optimizador (igual que el oraculo Python), para no renombrar ni podar una copia duplicada del verificador; `gen_opt_ssa.gen` y `gen_pipeline.gen` no cambian.
- **29/12:** semantica, patrones de tupla en `match`: `sem_match` acepta patrones de tupla anidados con `_` y `..`, liga variables por brazo con su ambito y comprueba aridad, tipo de subpatrones, exhaustividad y ramas posteriores al patron exhaustivo con los codigos/mensajes de Python; se anaden 8 casos (3 positivos, 5 negativos) y `paridad_semantica.py` queda en `TOTAL=158 FALLOS=0 POSITIVOS=54 NEGATIVAS=104`, con `paridad_firmas.py` en `FRS=175` (commit `d0a067a`).
- **29/12:** semantica, constantes globales `const`: `semantica.gen` resuelve constantes escalares y arrays fijos con referencias cruzadas y deteccion de ciclos, evalua expresiones constantes con los diagnosticos de Python, usa las constantes en expresiones/indices y rechaza duplicados, colisiones, tipos no soportados y modificacion; se anaden 29 casos (6 positivos, 23 negativos; `paridad_semantica.py` `TOTAL=187 FALLOS=0 POSITIVOS=60 NEGATIVAS=127`) y `paridad_firmas.py` sigue en `FRS=175` (commit `ddd94ef`).
- **29/12:** optimizador, `.ef` vacio y validacion estructural completa: se anade `tiene_ef` a `optimiza_ssa` para distinguir ausencia de `.ef` de `.ef` vacio; con `.ef` vacio se ejecuta el verificador embebido completo (`ver_verifica_con_efectos_pruebas`), como `efectos={}` en Python, y sin `.ef` se mantiene la ruta sin validacion de `efectos=None`. `pipeline_glue.txt` propaga `tiene_ef` en el flujo con efectos y en la cadena base. Se anaden `casos_opt_pruebas/{estructural.ssa,valido_min.ssa,vacio.ef}` y el contrato `vacio_ef`; `paridad_opt.py` queda en `TOTAL=18 FALLOS=0`, `NEGATIVAS=3/3`, y `paridad_genera_pipeline.py` y `paridad_pipeline.py` siguen en verde.
- **Medicion historica (28/12, no vigente):** 31/31 suites no-Vulkan de `tests/` en verde, sin `correr_graphics_vulkan.py` ni el meta-lanzador `correr_suites.py`.
