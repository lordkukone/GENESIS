# STAGE1 - el compilador de GENESIS escrito en GENESIS

Estado al 28/12/2026 (todo medido):

| Pieza | Fichero | Estado |
|---|---|---|
| Lexer | stage1/lexer.gen | **108/108** archivos con paridad exacta contra el lex() de Python (0 DIF, 0 skip) |
| Parser | stage1/parser.gen | **PARIDAD EXACTA** del AST (S-expr) contra el parsear() de Python en el programa gordo (cmp) |
| Semantica | stage1/semantica.gen | paso 1: S-expr -> arena + tabla de declaraciones/firmas (compila y corre; en curso) |
| Verificador | stage1/gen_verificador.gen | **76/78 codigos IR implementados**; paridad exacta en 117 ficheros (17 corpus + 100 casos extra); 74/78 codigos ejercitados |
| Pases SSA | stage1/gen_pases_ssa.gen | paridad exacta en 3/3 corpus `pass_*.ssa` (SCCP/CSE/resumen); `TOTAL=3 FALLOS=0` |
| Optimizador SSA | stage1/gen_opt_ssa.gen | paridad exacta en 8/8 casos (3 corpus `opt_*.ssa` + 5 extra en `stage1/casos_opt/`) (plegado/alias/muertos/inline/egraph/`optimiza_ssa` con y sin IA); `TOTAL=8 FALLOS=0` |
| Tipos compartidos | stage1/gen_tipos_ir.gen | paridad exacta 63/63 lineas contra `gen_tipos_ir.py` (tipos, arrays, mapas C/LLVM, helpers i32); representacion textual adaptada |
| Pipeline unificado | stage1/gen_pipeline.gen | CFG -> SSA -> efectos -> verificador -> pases -> optimizador + flujo encadenado sobre corpus completo; `optimizador=8`, `TOTAL=7 FALLOS=0`, `NEGATIVAS=7/7` |

Pendiente: semantica (resto), IR, backends (C/LLVM), CLI.

Limite medido del port del verificador:
- `IR108`/`IR109` (contraste con resumen de efectos y pureza) no estan integrados:
  el port recibe solo texto IR y `es_ssa`, sin `efectos` como Python; no se emiten.
- `IR111`/`IR113` existen como comprobaciones defensivas en el port, pero el parser
  GPU solo admite unidades/operadores validos, asi que no son alcanzables desde IR
  textual (igual que en Python).
- El resto de codigos (parseo, structs, funciones, firmas fn/genericos, referencias,
  arrays, constantes, dominancia, CFG, SSA y GPU) se cubren con
  `stage1/casos_verificador/` (ver `_indice.txt`).

## Cambios de hoy (26/12) para que compilen
- parser.gen / semantica.gen: parametro `tok: Vec<str>` -> `&Vec<str>` (se pasa por nombre dentro;
  `&tok` en main). Antes fallaban: "uso despues de mover: tok".
- semantica.gen: arena (txt/hij/her) pasada como `&mut Vec<...>`; `s` de lee_uno/lee_todos es `str`
  (Copy, se pasa por valor en la recursion dentro de un while); hoist de `her[nn]` a variable antes
  de cuenta_hijos(hij, her, hn2) (conflicto de prestamo).

## Como se mide la paridad
- Lexer:  python stage1/paridad_lexer.py   (genera y compara; AAA)
- Parser:  compilar y ejecutar stage1/parser.gen -> parser8.out; python stage1/paridad_parser.py
- Efectos: python stage1/paridad_efectos.py   (gen_efectos.gen contra gen_efectos.py; TOTAL=3 FALLOS=0)
- SSA: python stage1/paridad_ssa.py   (gen_ssa.gen contra gen_ssa.py; TOTAL=14 FALLOS=0)
- Verificador: python stage1/paridad_verificador.py   (gen_verificador.gen contra gen_verificador.py; TOTAL=117 FALLOS=0)
  - Incluye `tests/paridad_buffy/{ir,ssa}` y los 100 casos de `stage1/casos_verificador/`.
- Pases SSA: python stage1/paridad_pases.py   (gen_pases_ssa.gen contra gen_pases_ssa.py; TOTAL=3 FALLOS=0)
- Optimizador SSA: python stage1/paridad_opt.py   (gen_opt_ssa.gen contra actual_optimizador() y casos extra; TOTAL=8 FALLOS=0)
- Tipos compartidos: python stage1/paridad_tipos_ir.py   (gen_tipos_ir.gen contra gen_tipos_ir.py; TOTAL=63 FALLOS=0)
- Pipeline (fase 5): python stage1/paridad_pipeline.py   (gen_pipeline.gen contra goldens/Python; TOTAL=7 FALLOS=0, NEGATIVAS=7/7)

## Fases 3 y 4 (medido, 28/12/2026)

Referencia Git: rama `buffy/p0-ssa-completa`. Commits de estas fases:
`f7a999f` (verificador, 17/17), `b94da53` (pases SSA, 3/3) y `34256c9`
(verificador, pases, optimizador SSA y pipeline unificado).

### Fase 3: verificador

Comandos exactos:
```sh
PYTHONDONTWRITEBYTECODE=1 python src/tools/gen_cli.py check stage1/gen_verificador.gen
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_verificador.py
sha256sum stage1/gen_verificador.gen stage1/paridad_verificador.py stage1/casos_verificador/_indice.txt tests/golden_buffy_verificador.json
```

Resultados medidos:
- `check`: `OK: stage1/gen_verificador.gen`
- `paridad_verificador.py` (compila y ejecuta con `gen_cli.py run ... --via c`): `TOTAL=117 FALLOS=0`
  (17 ficheros de corpus + 100 casos extra de `stage1/casos_verificador/`).
- Cobertura: 76/78 codigos IR implementados; 74/78 ejercitados. Limites: `IR108`/`IR109`
  requieren entrada `efectos` y `IR111`/`IR113` no son alcanzables desde el parser GPU.

Hashes SHA-256:
```text
04d9808fb99d052c7c3a896350bc6512802fee420db1405a2ec87526ee59c2e2  stage1/gen_verificador.gen
cffa524a9c53525c5160f373d554689cdcacea843c07c18b422f7d2e31a021aa  stage1/paridad_verificador.py
aec2b73e5eb9d6e90f5d7b894af3b0bd7f05f16d26f7c46f8a2b021df82abf37  stage1/casos_verificador/_indice.txt
49cc565537661dd46681acc05ad2a6a3ef710998a381bd626dd47b3fca2e5cbc  tests/golden_buffy_verificador.json
```

### Fase 4: pases SSA y optimizador

Comandos exactos:
```sh
PYTHONDONTWRITEBYTECODE=1 python src/tools/gen_cli.py check stage1/gen_pases_ssa.gen
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_pases.py
PYTHONDONTWRITEBYTECODE=1 python src/tools/gen_cli.py check stage1/gen_opt_ssa.gen
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_opt.py
sha256sum stage1/gen_pases_ssa.gen stage1/paridad_pases.py tests/golden_buffy_pases_ssa.json stage1/gen_opt_ssa.gen stage1/paridad_opt.py tests/golden_buffy_optimizador.json
```

Resultados medidos:
- `check` pases SSA: `OK: stage1/gen_pases_ssa.gen`
- `paridad_pases.py`: `TOTAL=3 FALLOS=0`
  (`pass_cse` sccp=0 cse=0; `pass_phi` sccp=0 cse=0; `pass_sccp` sccp=5 cse=0)
- `check` optimizador: `OK: stage1/gen_opt_ssa.gen`
- `paridad_opt.py` (compila y ejecuta con `gen_cli.py run ... --via c`): `TOTAL=8 FALLOS=0`
  - 3 casos del corpus `tests/paridad_buffy/ssa/opt_*.ssa`:
    - `opt_basico.ssa`: pliega=2 alias=0 muertos=3 inline=3 egraph=2
    - `opt_flotantes.ssa`: pliega=1 alias=0 muertos=0 inline=0 egraph=0
    - `opt_ia.ssa`: pliega=0 alias=0 muertos=0 inline=0 egraph=0
  - 5 casos extra de `stage1/casos_opt/*.ssa`:
    - `opt_extra_alias.ssa`: pliega=0 alias=4 muertos=6 inline=0 egraph=0
    - `opt_extra_dce.ssa`: pliega=3 alias=1 muertos=8 inline=0 egraph=0
    - `opt_extra_egraph.ssa`: pliega=0 alias=1 muertos=29 inline=0 egraph=12
    - `opt_extra_ia.ssa`: pliega=0 alias=0 muertos=0 inline=0 egraph=10
    - `opt_extra_inline.ssa`: pliega=0 alias=0 muertos=1 inline=10 egraph=0
  - Igualdad exacta en `optimiza_sin_inline`, `optimiza_con_inline` y `optimiza_ia`.

Hashes SHA-256 (actualizados tras corregir CSE en Fase 5 y anadir los casos
extra; la paridad 3/3 de pases y 8/8 de optimizador se mantiene):
```text
3cf353f78d529960319dac5df578d643ce8ec033d8e840ff95a684d3d9dd7fdd  stage1/gen_pases_ssa.gen
bbcf6fbc70c450a80646c6d121062f1f67fbf563ca2b7eb4c11819dde4665430  stage1/paridad_pases.py
44d02a0deec4eb24a07518d549ee18c211a9c5eee75d23ad004f2135875c04be  tests/golden_buffy_pases_ssa.json
cdd576ae4a4f1b05febf9cc2d4e1d20bae8b19dceae5af9b25455b9655237acd  stage1/gen_opt_ssa.gen
35f5bbecf085d8cb279ceeb2489c387c2d8bc4b00ee0f329f91600e5bbb70ffd  stage1/paridad_opt.py
8ef856022e992fd05cc514a2e87a6d1458d725cb9da913eddd96821cd79f1d16  tests/golden_buffy_optimizador.json
```

## Fase 5: pipeline unificado (medido, 28/12/2026)

`stage1/gen_pipeline.gen` une los seis ports de Stage1 con prefijos unicos
(`cfg_`, `ssa_`, `ef_`, `ver_`, `pas_`, `opt_`). Lo regenera
`stage1/genera_pipeline.py`. El `main` ejecuta las etapas en orden
CFG -> SSA -> efectos -> verificador -> pases -> optimizador y anade el flujo
encadenado `SSA -> verificador -> pases -> optimizador -> verificador` sobre
el corpus completo `tests/paridad_buffy/{ir/cfg_*.ir,ssa/*.ssa}` (14 entradas).
El modulo `optimizador` compara 3 entradas del golden base mas 5 casos extra
de `stage1/casos_opt/*.ssa` (8 entradas en total).

Comandos exactos:
```sh
PYTHONDONTWRITEBYTECODE=1 python stage1/genera_pipeline.py
PYTHONDONTWRITEBYTECODE=1 python src/tools/gen_cli.py check stage1/gen_pipeline.gen
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_pipeline.py
PYTHONDONTWRITEBYTECODE=1 python tests/paridad_buffy.py
sha256sum stage1/gen_pases_ssa.gen stage1/gen_opt_ssa.gen stage1/genera_pipeline.py stage1/gen_pipeline.gen stage1/paridad_pipeline.py tests/paridad_buffy.py tests/golden_buffy_pipeline.json
```

Resultados medidos:
- `check`: `OK: stage1/gen_pipeline.gen`
- `paridad_pipeline.py` (compila y ejecuta `gen_pipeline.gen --via c`):
  `TOTAL=7 FALLOS=0`; secciones `cfg=6`, `ssa=14`, `efectos=3`,
  `verificador=117`, `pases=3`, `optimizador=8`, `flujo=14`; `NEGATIVAS=7/7`.
- `tests/paridad_buffy.py`: `TOTAL=7 FALLOS=0` (los 6 goldens por etapa mas
  `golden_buffy_pipeline.json`, 14 entradas).
- Corpus: los 20 ficheros de `tests/paridad_buffy/` (3 `.gen`, 9 `.ir`, 8 `.ssa`)
  mas los 100 casos de `stage1/casos_verificador/` y los 5 casos extra de
  `stage1/casos_opt/` para el optimizador.
- Negativas comprobadas: `ir/cfg_etiqueta_duplicada.ir`,
  `ir/cfg_salto_inexistente.ir`, `ssa/malo_phi.ssa` y `ssa/malo_slot_ssa.ssa`
  en el flujo (error de SSA o diagnosticos del verificador), y
  `ir/malo_cierre.ir`, `ir/malo_etiqueta.ir`, `ir/malo_tipo.ir` con
  diagnostico normal del verificador.
- Diferencia detectada y corregida: el CSE de los ports de pases y optimizador
  no usaba el arbol dominador como Python; el flujo completo la expuso en
  `ir/cfg_basico.ir`. Corregido en `gen_pases_ssa.gen` y `gen_opt_ssa.gen`
  (CSE con dominadores, propagacion por arbol y claves conmutativas, flotantes, cast y streq).

Hashes SHA-256:
```text
3cf353f78d529960319dac5df578d643ce8ec033d8e840ff95a684d3d9dd7fdd  stage1/gen_pases_ssa.gen
cdd576ae4a4f1b05febf9cc2d4e1d20bae8b19dceae5af9b25455b9655237acd  stage1/gen_opt_ssa.gen
06eab3581d4fb8b329f9a2d18778d4d39f1b9b80751c5d2ceff0ce1892e7ae69  stage1/genera_pipeline.py
9a9ed0937c40b1ee5d2ec314f03f428d9086b1e15611c6b9c02578fd916b132e  stage1/gen_pipeline.gen
5e22ddff5eea24d28b16fad9e79f977b6f29f3d4affb54f28d94bf6b2fa1ae5c  stage1/paridad_pipeline.py
3fde698dc77f4f3afbe1dee546a3c47035665a1f158149575bef5d52fb5266fa  tests/paridad_buffy.py
dd8a8b0f0f68c7a2002de80abe83068ba7141ccbba47942be49c6b2ec0be2e80  tests/golden_buffy_pipeline.json
```

## Fase de tipos compartidos (medido, 28/12/2026)

`stage1/gen_tipos_ir.gen` adapta `src/ir/gen_tipos_ir.py` a texto canonico de
tipos (`Option<i32>`, `[i32; 3]`, `fn(i32) -> i32`, ...): normalizacion,
predicados, nombres legibles/IR, mangle, clave, arrays IR, mapas C/LLVM,
formato y helpers i32. No modifica la API de Python.

```sh
PYTHONDONTWRITEBYTECODE=1 python src/tools/gen_cli.py check stage1/gen_tipos_ir.gen
PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_tipos_ir.py
sha256sum stage1/gen_tipos_ir.gen stage1/paridad_tipos_ir.py
```

Resultado: `check` OK; `PARIDAD EXACTA en 63 lineas` y `TOTAL=63 FALLOS=0`.

```text
e3edf416b296a479a8c228b0e879c80e69aaedf3368ed6a000a56187296b8629  stage1/gen_tipos_ir.gen
2e06e0687fb6692e93b15bbfd010b2100f22a6b8380f808d0d8a730019f60858  stage1/paridad_tipos_ir.py
```
