# GENESIS_KNOWLEDGE_BASE v0.1

Base de conocimiento versionada de GENESIS. Autor: Xoxete · 20/12/2026.

## Contenido
```
conocimiento/
   lenguaje/      decisiones del lenguaje y motivos
   errores/       errores conocidos del compilador y su correccion
   hardware/      perfiles Turing / Blackwell / CPU con medidas
   optimizaciones/experimentos ganadores con evidencia
   bibliotecas/   APIs usadas y limites reales
   proyectos/     experiencia por proyecto
```

## Formato (una entrada = un fichero MD con cabecera)
```
---
id: KB-0001
tipo: hecho | hipotesis | experimento | error-conocido
hardware: RTX 2080 Ti (SM75)
fecha: 2026-12-20
confianza: alta | media | baja
estado: verificado | pendiente
---
Descripcion, evidencia (logs, tiempos), codigo relacionado.
```

## Reglas
1. Solo entra lo verificado (estado verificado) o lo marcado claramente como hipotesis.
2. Nunca se borra: se corrige anadiendo (crece siempre).
3. Consultable por el RAG de la capa IA.
4. Exportable a Markdown/JSON para compartir con otros agentes.

## Primeras entradas (de este laboratorio)
- KB: bf16 no nativo en Turing -> SAM 3.1 a 54 s/frame (medido 19/12).
- KB: J:/K: del i7 no existen -> wgp_config con rutas por PC (19/12).
- KB: MiniMax H3 Community License excluye la UE (documentado).
- KB: quanto int8 exige optimum-quanto (descubierto instalando Helios).
