# GENESIS_AUTOPILOT_SPEC v0.1

Programacion autonoma verificable. Autor: Xoxete · 20/12/2026.

## Flujo obligatorio (nada se salta)
```
1.  Analizar requisitos (texto del usuario -> especificacion)
2.  Disenar arquitectura (modulos, APIs, datos)
3.  Crear estructura (carpetas, ficheros)
4.  Generar codigo (AST preferentemente, no texto a ciegas)
5.  Crear recursos necesarios
6.  Compilar          <- fallo = volver al 4
7.  Ejecutar          <- fallo = volver al 4
8.  Probar (unit + integracion)
9.  Detectar errores (logs, asserts, diff)
10. Diagnosticar (causa, no sintoma)
11. Corregir
12. Repetir pruebas   <- bucle hasta verde
13. Perfilar
14. Optimizar (solo si mantiene resultados)
15. Validar (aceptacion contra la especificacion)
16. Empaquetar
17. Documentar
```

## Estado del proyecto (memoria del autopilot)
Cada proyecto guarda: especificacion, decisiones, modulos, dependencias, tests, errores conocidos, benchmarks y version del codigo. Se puede reabrir meses despues.

## Limites y seguridad
- Ejecucion aislada (sandbox) por defecto.
- Limites de tiempo y memoria por trabajo.
- Control de versiones de cada cambio + reversion automatica si rompe tests.
- No toca I:\CEREBRO, ni instalaciones existentes, ni configuraciones del sistema.
- Operaciones destructivas: SIEMPRE aprobacion de Kuki.

## Honestidad
El autopilot NO afirma que algo funciona: lo demuestra ejecutandolo y ensenando el resultado. Si no puede, lo dice con el error exacto.

## Estado
Documento inicial de la vision completa. Ciclo basico integrado en
`src/tools/gen_agente.py` (y en CLI `agent` / MCP `genesis_agent`): escribe o
parte de un borrador GENESIS, compila con C/LLVM/SSA, ejecuta pruebas reales,
lee diagnosticos y fallos, y se corrige con un modelo OpenAI-compatible o con
reparacion local verificada hasta que todas las pruebas pasan; 96/96 en
`tests/correr_agentes.py`. Faltan los pasos de planificacion multiarchivo,
recursos, empaquetado, documentacion automatica y autooptimizacion de la
especificacion.
