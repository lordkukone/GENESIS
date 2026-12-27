# STAGE1 - el compilador de GENESIS escrito en GENESIS

Estado al 26/12/2026 (todo medido):

| Pieza | Fichero | Estado |
|---|---|---|
| Lexer | stage1/lexer.gen | **108/108** archivos con paridad exacta contra el lex() de Python (0 DIF, 0 skip) |
| Parser | stage1/parser.gen | **PARIDAD EXACTA** del AST (S-expr) contra el parsear() de Python en el programa gordo (cmp) |
| Semantica | stage1/semantica.gen | paso 1: S-expr -> arena + tabla de declaraciones/firmas (compila y corre; en curso) |

Pendiente: semantica (resto), IR, SSA, verificador, backends (C/LLVM), CLI.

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
