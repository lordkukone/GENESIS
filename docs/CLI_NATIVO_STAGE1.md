# CLI nativo de Stage1 (fase 1)

Objetivo: compilar y comprobar fuentes `.gen` mediante rutas y argumentos
reales, sin depender en tiempo de ejecucion del driver Python ni de
`_indice.txt`. El binario inicial se construye con Stage0 como bootstrap
(`python src/tools/gen_cli.py build --via c stage1/cli.gen -o <exe>`) y
despues se ejecuta de forma autonoma.

## Interfaz

```text
stage1 [--emit c|ir|ast] [--check] [-o <salida>] <ruta.gen>
stage1 --check <ruta.gen>
stage1 --help
```

- `--emit c`: escribe C generado por el puente semantica -> AST -> IR -> C.
- `--emit ir`: escribe la IR textual del fuente.
- `--emit ast`: escribe el AST textual interno de `semantica.gen`.
- `--check`: valida sintaxis y semanticamente; imprime `OK: <ruta>`.
- Sin `-o`, la salida de `--emit` va a stdout. Con `-o`, se escribe en la
  ruta indicada con `escribir_fichero`.
- Los diagnosticos semanticos usan la ruta real: `<ruta>:<lin>:<col>:
  semantica[codigo] mensaje` mediante `sem_diag_ruta`.
- Codigos de salida: `0` correcto; `1` error de lectura, semantica o
  escritura; `2` error de uso.

## Argumentos de texto

`argv(i)` solo devuelve `i32` (`atoi` del argumento). La CLI necesita el
argumento literal (rutas, opciones), por lo que se anade el builtin:

```text
argv_str(i: i32) -> str
```

Devuelve el argumento `i` (0 es el ejecutable, 1 el primer argumento) o `""`
si el indice esta fuera de rango. Se baja en IR como `argv <indice>` seguido
de `%t = loadargstr`; el backend C lee `k_argv[k_arg]` con control de rango.
La CLI recorre `argv_str(1)`, `argv_str(2)`, ... hasta recibir `""`.

## Implementacion actual

- `stage1/cli.gen`: parseo de argumentos con `argv_str`, lectura con
  `leer_fichero`, semantica con `sem_ast_texto`/`sem_diag_ruta`, IR con
  `ir_texto_de_caso` y C con `gc_c_de_ir`.
- `stage1/semantica.gen`: nuevo `argv_str` y `sem_diag_ruta(ruta, fuente)`;
  `sem_diag_texto` conserva el prefijo `tests/programas/` para los indices.
- `stage1/gen_ir.gen`: baja `argv_str` a `argv` + `loadargstr`.
- `stage1/gen_c.gen`: emite `loadargstr` como lectura de `k_argv[k_arg]` y
  conserva el runtime minimo de argv; no hay emision de runtime de ficheros.
- Stage0 Python: `argv_str` en tipos, efectos, IR, verificador, optimizador,
  pases SSA, C y LLVM; `gen_cli.py build --via c` ya soporta el builtin y
  `leer_fichero`/`escribir_fichero` con su runtime.

## Fases siguientes

1. **Auto-compilacion de la CLI**: `gen_ir.gen`, `gen_c.gen` y
   `gen_stdlib_rt.gen` de Stage1 no bajan todavia `leer_fichero`,
   `escribir_fichero` ni `__rt_fs_*`; anadir esas ramas y el runtime de
   ficheros para compilar `stage1/cli.gen` con el propio Stage1.
2. **`build`/`run` nativos**: `stage1 build <ruta.gen> -o <exe>` y
   `stage1 run <ruta.gen> [args...]` requieren el toolchain C y lanzar
   procesos; no se incluyen en esta fase.
3. **Modulos reales**: integrar `cargador_modulos.gen` para resolver `use`
   por rutas reales sin `_indice.txt`.
4. **Bootstrap**: `stage1 --emit c stage1/cli.gen -o build/stage1.c` y
   iterar Stage1 -> Stage2 cuando (1)-(3) esten cerrados.

## Limites conocidos de la fase 1

- `leer_fichero` devuelve `""` tanto si el fichero esta vacio como si no se
  pudo leer; la CLI informa error de lectura en ambos casos.
- `--emit` usa `--emit <formato>`; la ruta, `--check`, `--emit` y `-o` se aceptan en cualquier orden (probado por `tests/correr_cli_nativo.py`, 0 fallos).
- La salida por stdout usa `println` y anade un salto de linea final.


Copyright 2026-2027 Ramon Manzanera Rodriguez