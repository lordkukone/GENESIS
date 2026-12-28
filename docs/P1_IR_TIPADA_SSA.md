# GENESIS P1 - IR tipada, verificador, CFG/SSA y LLVM f32/f64

Estado medido originalmente el 23/12/2026 en la rama `feat/genesis-arquitectura-10`; tabla de pruebas y limitaciones actualizadas al 27/12/2026. Para el estado vigente completo, ver `README.md` y `docs/ESTADO_REAL.md`.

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
- Funciones como valor en parametros y variables locales `fn` (firma explicita o inferida).
- Limites de arrays: rechazo en compilacion de indices constantes fuera de rango,
  panico en ejecucion para indices dinamicos en C y LLVM/SSA, e IR094/IR095 en el verificador.
- Constantes y division segura: evaluacion de constantes i32 (indices, `+ - * / %`,
  negacion y desplazamientos `<<`/`>>`), rechazo de division/resto por cero,
  `INT_MIN / -1`, `INT_MIN % -1`, overflow constante y desplazamientos fuera de
  `0..31`; IR101–IR104 en el verificador y panico runtime antes de `/`, `%`, `+`,
  `-`, `*`, negacion y desplazamientos en C y LLVM/SSA. En C `<<` se calcula
  sobre `uint32_t` (envolvente a 32 bits) y `>>` con desplazamiento aritmetico
  explicito para evitar comportamiento indefinido y coincidir con LLVM/SSA en
  desbordamiento y valores negativos. Mensajes: `PANIC: desplazamiento fuera de
  rango`, `PANIC: cast a i32 con NaN`, `PANIC: cast a i32 con infinito` y
  `PANIC: cast a i32 fuera de rango`.
- Control de flujo: `break`/`continue` fuera de bucle y `return` incompatible con el retorno se rechazan en semantica.
- Error de tipos si se mezclan tipos sin cast (`1.5 + 2.0f64`).
- Integrado desde `feat/p0-p1-genesis`: módulos locales (`use` carga `modulo.gen`
  del mismo directorio con detección de ciclos), lambdas sin captura y `argv(i)`.

## Verificador de invariantes (gen_verificador.py)

Comprueba por funcion:

- sintaxis de instrucciones y etiquetas;
- slots declarados una vez y tipos conocidos;
- temporales con una sola definicion;
- tipos de operandos y resultado en cada operacion;
- constantes i32: IR095 para `getindex` con indice constante derivado fuera de
  rango, IR101/IR102/IR103 para division/resto por cero, overflow de division/resto
  y overflow aritmetico constante, e IR104 para desplazamientos constantes fuera
  de `0..31` (en IR normal; en modo SSA se conserva la comprobacion
  literal/estructural para no rechazar ramas muertas de cortocircuito);
- dominancia: toda definicion domina sus usos;
- destinos de salto existentes y terminadores;
- firmas de llamada, genericos y retorno;
- en modo SSA (`exigir_ssa=True`):
  - `phi` solo al inicio del bloque;
  - predecesores del `phi` iguales a los del CFG;
  - valores del `phi` dominan el final del predecesor;
  - prohibido `slot` (IR105), `store` (IR106), `load` (IR078) y
    `setfield`/`setindex` sin destino (IR107);
  - `zero` inicializa valores sin inicializar; bases e índices de
    `getfield`/`setfield`/`getindex`/`setindex` deben ser valores SSA;
  - llamadas indirectas con target `%valor` y `firma_fn` compatible.

Cada error es un `Diagnostico(linea, codigo, mensaje, columna=1)` con
`fase='verificador'` y `to_dict()`; la API es
`verificar_ir(texto, exigir_ssa=False)` y `exige_ir_valida(...)`. Los
backends C (`C001`), LLVM (`LLVM001`–`LLVM003`) y MLIR (`MLIR001`) exponen
errores con codigo, mensaje y linea/columna, y `diagnostico.desde_excepcion`
los convierte al diagnostico uniforme.

## CFG, dominancia y SSA (gen_cfg.py, gen_ssa.py)

- CFG con bloques `entry`, etiquetas `.L*` y bloques generados `.B*`.
- Dominadores iterativos, `idom`, fronteras de dominancia y arbol dominador.
- SSA completa de valores por renombrado sobre el arbol dominador:
  - promueve todos los slots (`i32`, `f32`, `f64`, `bool`, `str`, structs,
    arrays, `fn` y genericos);
  - emite `%t = zero T` para valores sin inicializar;
  - `setfield`/`setindex` son funcionales con destino (`%r = setfield ...`);
  - `getfield`/`getindex` operan sobre valores SSA;
  - inserta nodos `phi` en fronteras de dominancia (`i32`, `P`, `array__...`, `fn`);
  - las llamadas indirectas usan `call %valor(...)` y `firma_fn` se emite para
    temporales usados como destino;
  - no quedan `slot`/`store`/`load` en la IR SSA;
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
- `println`, `assert` (fallo imprime `ASSERT FALLIDO` y sale con código 1), `panic`, `lee`, llamadas, retornos de structs por valor.
- Nodos `phi` con predecesores del CFG.
- Codigo muerto tras un terminador se omite hasta la siguiente etiqueta.

## Pruebas medidas

| Suite | Resultado |
|---|---|
| `tests/correr_tests.py` (C) | No verde en este árbol: `fn_retorno_fn.gen` falla con `__gen_mem_free_ptr` indefinido; fuera de los conteos verdes |
| `tests/correr_tests_llvm.py` (LLVM) | No verde en este árbol: `fn_retorno_fn.gen` falla con `__gen_mem_free_ptr` indefinido; 9/9 regresiones LLVM verdes; fuera de los conteos verdes |
| `tests/correr_tests_ssa.py` (SSA+LLVM) | No verde en este árbol: `fn_retorno_fn.gen` falla con `__gen_mem_free_ptr` indefinido; 39 nodos phi, 5/5 regresiones SSA y 22/22 valores verdes; fuera de los conteos verdes |
| `tests/correr_diferencial.py` | No verde en este árbol: `fn_retorno_fn.gen` falla con `__gen_mem_free_ptr` indefinido; argv real 1/1 verde; fuera de los conteos verdes |
| `tests/correr_verificador.py` | 85/85 IR validas (normal, optimizada y SSA, con y sin efectos) + 45 casos invalidos rechazados + 5 regresiones CFG + 10 regresiones de efectos + 4 temporales (IR108/IR109) |
| `tests/correr_optimizador.py` | 76/76 pruebas del optimizador (plegado de enteros/bool/flotantes y casts en SSA, DCE de slots y SSA a punto fijo con `phi` y sin/con efectos, conservacion de panico aritmetico, negacion, escrituras funcionales, `while`, indice potencial, alias y `phi` triviales, inlining encadenado de un bloque, promocion, pipeline C/LLVM optimizado, cadenas y alcance por funcion) |
| `tests/correr_pases_ssa.py` | 29/29 pruebas (SCCP, CSE/GVN, plegado de ramas/bloques muertos y `phi` constantes, alias y `phi` triviales) |
| `tests/correr_constantes.py` | 100/100 pruebas de constantes, IR095/IR101–IR104, casts flotante→i32, desplazamientos sin UB y panico runtime C/LLVM/SSA |
| `tests/correr_genericos.py` | 119/119 pruebas de monomorfizacion (IR sin `$T`/`T`, C/LLVM/SSA y errores de inferencia) |
| `tests/correr_option_result.py` | 53/53 pruebas de `Option`/`Result`, `match` y `?` |
| `tests/correr_enums.py` | 147/147 pruebas de enums generales, métodos en enums genéricos (`impl Caja<T>`), tuplas con acceso `t.0` y destructuring `let (a, b) = t`, `match` exhaustivo con subpatrones anidados de struct/tupla/variante (incluidas variantes dentro de variantes, structs, tuplas y Option/Result) y `..`, genéricos con inferencia desde retorno y temporales sin colisión |
| `tests/correr_efectos.py` | 69/69 pruebas de efectos, alias por raíz, seguridad de bucles y pánico aritmético en desplazamientos/casts/asignaciones compuestas |
| `tests/correr_memoria.py` | 86/86 pruebas de memoria mutable indexada, ownership, préstamos locales, COPY/MOVE (`Copy`/`Move`, `clonar`/`clone`, closures en parámetros, campos y arrays y rechazo de uso tras mover), compuestas tipadas y diferencial C/LLVM/SSA/SSA-opt |
| `tests/correr_referencias.py` | 167/167 pruebas de referencias `&T`/`&mut T`, NLL, retorno de referencias con origen verificado y COPY/MOVE |
| `tests/correr_gpu_buffering.py` | 48/48 pruebas de buffering CUDA (single/double/triple/adaptive con reeval, compartido por banco y backend directo) |
| `tests/correr_graphics_vulkan.py` | 24/24 pruebas en la corrida del 27/12/2026 de ventana/swapchain Vulkan, timings y entrada sintética y modo inválido |
| `tests/correr_verificador_ast.py` | 17/17 pruebas del AST, spans, ciclos y JSON |
| `tests/correr_fuzz.py` | 29/29 pruebas de fuzzing, propiedades, generación de programas con enums/match (todas las variantes positivas) y negativos, fuzzer diferencial SSA crudo vs SSA-opt y no regresión de optimización con efectos |
| `tests/correr_tipos_comun.py` | 32/32 pruebas de mapas, helpers de tipos y payloads `fn` |
| `tests/correr_span.py` | OK · posiciones exactas del AST |

Tests nuevos de P1: `floats_ops.gen`, `floats64.gen`, `casts.gen`, `error_cast.gen`,
`error_mezcla.gen`. Integrados de OpenCode: `lambda.gen`, `argv_test.gen`,
`import_real.gen` y la biblioteca `lib.gen`. Las regresiones nuevas cubren los
diagnosticos IR040, IR043, IR084, IR087 a IR109 y casos limite de CFG, SSA, efectos y LLVM.
Las pruebas de `argv` anaden `argv_usos.gen` y `argv_bordes.gen`, con argumentos
de linea de comandos declarados en el comentario `// argv:` para las cuatro suites.

## Limitaciones conocidas (P1)

- El backend C consume la IR de slots; la via SSA se consume con LLVM (`SSA+LLVM` y `SSA-opt+LLVM`).
- La IR SSA no usa slots ni Memory SSA; no hay analisis de alias/escape en la IR (`gen_efectos` ofrece un alias conservador por raiz fuera de la IR).
- Las funciones y metodos genericos (impl y traits) se especializan por llamada
  antes de bajar a IR (monomorfizacion en `gen_tipos.py`); quedan fuera usar una
  funcion o metodo generico como valor, traits genericos de tipo, associated types
  y const generics.
- El optimizador tiene pases sobre slots (`gen_opt.py`) y sobre SSA (`optimiza_ssa`: SCCP, CSE/GVN, plegado/DCE con `phi`, inlining encadenado de un bloque y mini e-graph); faltan Memory SSA, optimizacion de `phi` con valores multiples y analisis/alias de escape en la IR (`gen_efectos` ofrece un alias conservador por raiz).
- No hay intrinsics/SIMD, informacion de depuracion, ABI avanzada ni enlazado
  general entre modulos; `use` solo resuelve `modulo.gen` del mismo directorio.
- `gpu(...)`/`rt` se bajan a IR (`gpu_map`/`gpu_matmul`/`gpu_nop`), pasan por verificador, efectos, SSA y optimizador, y `genesis_build.py` genera el `.cu` desde IR; faltan streams/eventos/memoria GPU expuestos en el lenguaje, ejecucion GPU real en las suites de CPU y multi-GPU.
- Valores `fn` completos y closures: captura por valor, captura mutable por
  referencia compartida con celdas heap (`alloc`/`deref`/`deref_store`/
  `ref_field`/`ref_index`, tipo interno `ref__T`), lambdas con expresion
  o bloque, retorno `fn`, `fn` en structs/enums/arrays/`Option`/`Result`, `fn`
  anidados y lambdas como argumento. En SSA todos los valores `fn` se promueven
  (incluidos los llamados indirectamente): `make_closure`, `phi fn`, `firma_fn`
  para temporales y `call %valor(...)`. El verificador valida `firma_fn`
  (duplicados, tipos y consistencia con `store`/`global`/`make_closure`/`phi`,
  IR096–IR100). Mutar una captura no mutable se rechaza; los entornos y celdas
  usan un registro que se libera al volver de `main` y con `atexit` en salidas
  tempranas o pánicos, y los entornos/celdas no escapados se liberan de forma
  determinista al salir del ámbito (incluidos `return`/`break`/`continue`); falta GC.
- Seguridad de memoria parcial: hay limites de arrays, asignacion indexada
  mutable con raiz `mut`, referencias `&T`/`&mut T`, prestamos locales con NLL,
  retorno de referencias con origen verificado y COPY/MOVE (golden de tipos IR
  pendiente de actualizar en este árbol por `closure_anidada.gen`) y aritmetica
  segura (constantes y runtime, incluido overflow
  de `+`/`-`/`*` y negacion); faltan lifetimes nominales/sintaxis de lifetime,
  borrowing completo, RAII y alias analysis completo.
