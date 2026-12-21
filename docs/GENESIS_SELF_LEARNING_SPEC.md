# GENESIS_SELF_LEARNING_SPEC v0.1

Autoaprendizaje continuo y verificable. Autor: Xoxete · 20/12/2026.

## Principio
GENESIS no empieza de cero en cada proyecto: cada uno deja conocimiento tecnico reutilizable - pero solo se guarda lo que se ha VERIFICADO.

## Que se aprende
```
- Soluciones que compilan y pasan tests (con su codigo)
- Errores conocidos y su correccion exacta
- Compatibilidades por hardware (Turing vs Blackwell, VRAM, formatos)
- Optimizaciones medidas (tiempo, memoria, condiciones)
- Patrones de diseno que funcionaron
- Resultados de benchmarks
```

## Como se aprende (bucle de experimentacion)
```
1. Problema concreto
2. Generar 2-4 implementaciones alternativas
3. Compilar y ejecutar TODAS
4. Comprobar que dan el MISMO resultado
5. Medir tiempo y recursos
6. Elegir la mejor
7. Guardar la experiencia con su evidencia
```
Solo se aceptan optimizaciones que mantengan la correccion.

## Memoria tecnica (formato)
Cada conocimiento:
```
id, titulo, tipo (hecho | hipotesis | experimento | error conocido)
hardware (GPU, driver, sistema), fecha, proyecto, condiciones
codigo relacionado, resultado medido, nivel de confianza, estado (verificado | pendiente)
```
Versionada y exportable (JSON/Markdown).

## Aprendizaje por hardware
Perfiles por dispositivo: Turing (sin bf16), Blackwell (todos los formatos), CPU x86-64.
Se guardan las selecciones que ganan en cada uno.

## Autoaprendizaje con IA local
- RAG sobre la base de conocimiento.
- Los modelos locales proponen; el compilador y los benchmarks deciden.
- No se entrenan modelos gigantes: LoRA/finetune solo si aporta y es local.

## Autoevolucion (limitada)
GENESIS puede proponer mejoras a su lenguaje, IR, runtime o planificador.
Integracion SOLO tras: tests + benchmarks + verificacion + seguridad + regresion,
y con aprobacion humana y reversion disponible.

## Lo que NO se hace
- Guardar como "conocimiento" algo no verificado.
- Cambiar componentes criticos solo.
- Borrar experiencias antiguas (crece siempre).
