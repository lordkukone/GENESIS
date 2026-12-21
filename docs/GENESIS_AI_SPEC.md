# GENESIS_AI_SPEC v0.1

Capa de IA de GENESIS: modelos locales, memoria, RAG y agentes.
Autor: Xoxete · 20/12/2026.

## Objetivo
Que GENESIS use modelos de IA LOCALES (los de KUKIA) para escribir, revisar y evolucionar codigo, sin depender de la nube.

## Modelos disponibles en el laboratorio (medidos)
```
Qwen4 35B A3B Uncensored ... SlenderEngine i7, 94,9 tok/s (medido hoy), vision
Flint 40B abliterated ..... llama.cpp :8091, 113,6 tok/s
Qwen3-Coder 30B ........... Ollama, 127,0 tok/s
LFM 24B uncensored ........ Ollama, 120,9 tok/s
Omni 30B (ve y oye) ....... Ollama, 83,8 tok/s
Qwen3-Next 80B ........... Ollama, 63,7 tok/s
Muse Glimmer 1.5 ......... bajada hoy (30B, Apache 2.0) - por probar
```

## Arquitectura de la capa IA
```
1. Proveedores ... adaptadores a Ollama / llama.cpp / SlenderEngine / LM Studio
2. Router ....... elige modelo por tarea (rapido para borradores, grande para diseno)
3. Memoria ...... contexto de proyecto (AST, ficheros, decisiones) + RAG de la base tecnica
4. Agentes ...... planificador, programador, revisor, probador, documentador
5. Verificacion . ningun codigo de la IA se acepta sin compilar y pasar tests
```

## Reglas (no negociables)
- La IA PROPONE; el compilador y los tests DISPONEN.
- Contexto en AST cuando se pueda (la doble interfaz existe para esto).
- Nada de afirmar que un programa funciona sin ejecutarlo.
- Los prompts y respuestas no salen del laboratorio salvo que Kuki lo pida.

## Uso de RAG
- Fuente: base de conocimiento (GENESIS_KNOWLEDGE_BASE), docs del lenguaje, errores conocidos.
- Indices: el FTS5 que ya usa KUKIA + embeddings locales cuando haga falta.
- Regla: el modelo cita la fuente de lo que recupera.

## Lo que falta
- Elegir el modelo por defecto para cada agente (propuesta: Qwen4 para vision+general,
  Flint para codigo largo, Qwen3-Coder para parcheo rapido).
- Medir cada uno en las tareas reales antes de fijarlos.
