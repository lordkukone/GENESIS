# Marcador Stage1

Fecha: 2026-12-30
Rama base: buffy/p0-ssa-completa @ 3eb4c6f (WIP local de Buffy)

## Marcador de bootstrap (definición del PROMPT MAESTRO v2)
- Programas del corpus compilados por Stage1 con paridad Stage0: **0/108**
- Motivo: no existe todavía el camino Stage1 completo (IR completo + backend C en GENESIS + runtime/CLI nativa + bootstrap). El puente AST->IR cubre 18/18 casos de subconjunto (medido en worktree aislado), no programas de corpus end-to-end por Stage1.

## Paridades Stage1 medidas (WIP Buffy, G:\GENESIS, 2026-12-30)
- paridad_ir.py: 11/11 (305 líneas IR)
- paridad_semantica.py: 321/321 (109 positivos, 212 negativos)
- paridad_modulos.py: 7/7
- paridad_firmas.py: FRS=175/176 (diferencia conocida: lambda hoisted doble)
- paridad_pipeline.py: 21/21 (negativas 12/12)

## Puerta Bloque 0
- [x] LICENSE Apache-2.0 (Copyright 2026 Ramon)
- [x] CI GitHub Actions (Windows + Linux) — fichero creado, ejecución pendiente de push
- [ ] README/ROADMAP corregidos con estado medido y fecha (sin tocar WIP de Buffy)
- [ ] Rutas absolutas Win32/C:\msys64/G:/GENESIS eliminadas del código
- [ ] windows.h condicional / equivalentes POSIX
- [ ] agente sin OPENAI_API_KEY a endpoint arbitrario (lista blanca)
- [ ] CI verde en Windows y Linux