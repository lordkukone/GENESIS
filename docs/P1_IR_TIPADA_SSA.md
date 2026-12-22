# GENESIS P1 - IR tipada, verificador, CFG/SSA y LLVM f32/f64

Estado medido el 22/12/2026 en la rama `buffy/p1-supreme`.

## Pipeline real

```
texto .gen
  -> gen_parser.py       lexer + parser + AST
  -> gen_tipos.py        semantica y tipos estrictos
  -> gen_ir.py           IR tipada de tres direcciones
  -> gen_verificador.py  verificador de invariantes (diagnosticos con codigo)
  -> gen_cfg.py          CFG, dominadores, idom, fronteras de dominancia
  -> gen_ssa.py          SSA con nodos phi (algoritmo de Cytron)
  -> gen_c.py            C -> gcc
  -> gen_llvm.py         LLVM IR -> clang (acepta IR normal o SSA con phi)
```

Cada etapa se puede usar por separado. La CLI de `gen_c.py`, `gen_llvm.py` y
`genesis_build.py` valida la IR antes de generar codigo.

## IR tipada (gen_ir.py)

- Tipos: `i32`, `f32`, `f64`, `bool`, `str`, `void`, structs y arrays.
- Cada temporal y slot lleva tipo en el bajado (`self.tipos`, `self.tipos_slot`).
- Opcodes nuevos respecto a v0.1:
  - `fconst` / `dconst`, `fadd..fdiv`, `dadd..ddiv`, `fcmp_*`, `dcmp_*`, `fneg`, `dneg`.
  - `sitofp_f32`, `sitofp_f64`, `fptosi_f32`, `fptosi_f64`, `fpext`, `fptrunc`.
  - `printf fmt, args...` con formato generado segun el tipo de cada argumento.
  - `argv idx` / `%t = loadarg` para `argv(i)`.
- Contratos:
  - Las operaciones enteras (`+ - * / % << >> & | ^`) son solo `i32`.
  - Las comparaciones exigen el mismo tipo en ambos lados.
  - No hay mezcla implicita `f32`/`f64` ni `i32`/flotante.

## Lenguaje anadido en P1

- Literales `f64` con sufijo: `2.5f64` (sin sufijo son `f32`).
- Conversiones explicitas: `expr as i32 | f32 | f64` (solo entre numericos).
- `let x: f64 = ...` comprueba el tipo anotado.
- Error de tipos si se mezclan tipos sin cast (`1.5 + 2.0f64`).
- Integrado desde `feat/p0-p1-genesis`: módulos locales (`use` carga `modulo.gen`
  del mismo directorio con detección de ciclos), lambdas sin captura y `argv(i)`.

## Verificador de invariantes (gen_verificador.py)

Comprueba por funcion:

- sintaxis de instrucciones y etiquetas;
- slots declarados una vez y tipos conocidos;
- temporales con una sola definicion;
- tipos de operandos y resultado en cada operacion;
- dominancia: toda definicion domina sus usos;
- destinos de salto existentes y terminadores;
- firmas de llamada, genericos y retorno;
- en modo SSA (`exigir_ssa=True`):
  - `phi` solo al inicio del bloque;
  - predecesores del `phi` iguales a los del CFG;
  - valores del `phi` dominan el final del predecesor;
  - prohibido `load`/`store` de slots escalares.

Cada error es un `Diagnostico(linea, codigo, mensaje)`. La API es
`verificar_ir(texto, exigir_ssa=False)` y `exige_ir_valida(...)`.

## CFG, dominancia y SSA (gen_cfg.py, gen_ssa.py)

- CFG con bloques `entry`, etiquetas `.L*` y bloques generados `.B*`.
- Dominadores iterativos, `idom`, fronteras de dominancia y arbol dominador.
- SSA por renombrado sobre el arbol dominador:
  - promueve slots escalares (`i32`, `f32`, `f64`, `bool`, `str`, genericos);
  - inserta nodos `phi` en fronteras de dominancia;
  - elimina `slot`/`store`/`load` de esos slots;
  - los slots de struct y array siguen en memoria;
  - elimina bloques inalcanzables.
- Formato de phi en la IR:

```
.L1:
    %t11 = phi i32 entry: %t1, .L3: %t8
```

- El backend LLVM emite `phi` nativo de LLVM.
- El backend C consume la IR con slots (el SSA se verifica por la via LLVM).

## Backend LLVM (gen_llvm.py v0.2)

- `f32` (`float`) y `f64` (`double`): constantes, aritmetica, negacion, comparaciones.
- Casts: `sitofp`, `fptosi`, `fpext`, `fptrunc`.
- Structs con campos tipados (GEP + load/store del tipo real del campo).
- Arrays tipados (elemento `i32`, `f32`, `f64`, `bool`, ...).
- `printf` variadico: enteros, cadenas, booleanos (`zext`) y flotantes (`fpext`).
- `println`, `assert`, `panic`, `lee`, llamadas, retornos de structs por valor.
- Nodos `phi` con predecesores del CFG.
- Codigo muerto tras un terminador se omite hasta la siguiente etiqueta.

## Pruebas medidas

| Suite | Resultado |
|---|---|
| `tests/correr_tests.py` (C) | 52/52 ficheros (46 ejecutables + `lib.gen` saltado + 5 tests de error), 0 fallos |
| `tests/correr_tests_llvm.py` (LLVM) | 52 OK, 0 FALLO, 0 no soportados + 7/7 regresiones LLVM |
| `tests/correr_tests_ssa.py` (SSA+LLVM) | 52/52 OK - 28 nodos phi + 4/4 regresiones SSA |
| `tests/correr_diferencial.py` | 52/52 programas iguales en C, LLVM y SSA+LLVM (codigo y salida) |
| `tests/correr_verificador.py` | 47/47 IR validas (normal y optimizada) + 21 casos invalidos rechazados + 4 regresiones CFG |

Tests nuevos de P1: `floats_ops.gen`, `floats64.gen`, `casts.gen`, `error_cast.gen`,
`error_mezcla.gen`. Integrados de OpenCode: `lambda.gen`, `argv_test.gen`,
`import_real.gen` y la biblioteca `lib.gen`. Las regresiones nuevas cubren los
diagnosticos IR040, IR043, IR084, IR087 a IR091 y casos limite de CFG, SSA y LLVM.
Las pruebas de `argv` anaden `argv_usos.gen` y `argv_bordes.gen`, con argumentos
de linea de comandos declarados en el comentario `// argv:` para las cuatro suites.

## Limitaciones conocidas (P1)

- SSA solo se consume en la via LLVM; el backend C usa la IR de slots.
- No hay Memory SSA, alias analysis ni analisis de flujo de datos adicionales.
- Los genericos no se monomorfizan: una funcion generica usada con `f64`
  no produce una instancia `f64` (fase P2).
- El optimizador (`gen_opt.py`) trabaja sobre la IR de slots, no sobre la SSA.
- No hay intrinsics/SIMD, informacion de depuracion, ABI avanzada ni enlazado
  general entre modulos; `use` solo resuelve `modulo.gen` del mismo directorio.
- `gpu(...)` y `rt { }` siguen sin bajado en la IR (se tratan en sus backends).
