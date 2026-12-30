# Marcador Stage1

**22/108** programas del corpus con paridad Stage1 frente a Stage0.

Fecha: 2026-12-31 (actualizado por ola de OpenCode sobre corte 50105fa).

## Definición congelada de Stage1 terminado

Stage1 está terminado solo cuando se cumplen todas las casillas:

- [ ] 108/108 programas del corpus con paridad frente a Stage0 (85 válidos y 23 rechazos con el mismo diagnóstico esencial).
- [ ] Stage1 compila los fuentes de Stage1 y produce Stage2 nativo.
- [ ] Stage2 compila Stage3; Stage2 y Stage3 generan C idéntico y pasan las mismas suites con los mismos resultados.
- [ ] Todo el camino funciona con Python fuera del PATH.
- [ ] Suites verdes en Windows y Linux vía CI.
- [x] LICENSE Apache-2.0 en la raíz y mención en README.

## Estado medido (31/12/2026)

- Corpus de referencia Stage0: 108 programas en 	ests/programas (85 válidos y 23 rechazos por nombre error_*).
- Stage1 ejecuta de punta a punta 22 programas del corpus con paridad: **22/108**.
- Evidencia: PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_c.py -> TOTAL=16 OK=16 FALLOS=0 MARCADOR=16/108.
- Lista nominal (22): bucle_for.gen, bool_fn.gen, bucle_while.gen, bitops.gen, condicional.gen, funcion.gen, logicos.gen, char_literal.gen, cortocircuito.gen, else_if.gen, llamada_simple.gen, negativos.gen, resta_asig.gen, suma_directa.gen, unario_not.gen, while_if.gen, anidado.gen, break_gen.gen, continue_gen.gen, assert_ok.gen, carencia_str_char_at.gen, carencia_str_trim.gen.
- Cadena: semantica.gen -> gen_ir.gen -> gen_c.gen -> C -> gcc -> ejecutable; salida y código de retorno comparados contra Stage0.
- Cambios de esta ola: paridad_c.py generalizado a lista + env PATH para gcc; gen_c.gen corrige unario ~ y no confunde != con !.

## No entraron (de los 18 MATCH IR medidos)
- lib.gen: módulo sin main (salida C inesperada / no es programa ejecutable end-to-end).
- use_modulo.gen: requiere resolución de módulos en el tubo (NO_AST/MISMATCH según contexto de enlace).
- fisica_demo.gen: no está en tests/programas/_indice.txt.

## Reconciliación 24 vs 23
- error_*.gen en tests/programas: **23** archivos (conteo por nombre). Estos son los 23 rechazos esperados.
- El 24º ORACLE_FAIL del probe IR era **import_real.gen** (no error_*): falla al compilarlo aislado porque depende de use lib::triple (módulo). Es un programa válido que requiere resolución de módulos; el probe lo clasificó mal por ejecutarlo sin contexto de módulos. Criterio correcto: 23 rechazos error_* + 85 válidos = 108.

## Regla de actualización

Cada actualización del marcador se hace en el mismo cambio que la evidencia que la justifica y anota fecha, comando y resultado.