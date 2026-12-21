# GENESIS_SCIENCE_SPEC v0.1

GENESIS para ciencia e ingenieria. Autor: Xoxete · 20/12/2026.

## Campos
```
IA / ML / deep learning · bioinformatica · simulacion molecular
fisica · matematicas · quimica computacional · imagen y video
robotica · big data · computacion distribuida
```

## Que aporta GENESIS
- Un solo lenguaje para experimento y produccion.
- Tensores nativos -> Tensor Cores para algebra lineal compatible.
- Reproducibilidad: semillas, versiones y resultados guardados.
- Ejecucion distribuida entre los 2 nodos (trabajos, no memoria compartida).

## Librerias objetivo
```
algebra lineal (BLAS/LAPACK compatibles), FFT, estadistica,
optimizacion, EDOs/EDPs, grafos, imagenes (OpenCV-like)
+ puentes a Python para el ecosistema cientifico existente (numpy, torch)
```

## Reglas de rigor
- Cada resultado cientifico con su metodo, condiciones y comparacion.
- Nunca presentar estimaciones como medidas.
- Preferir precisas f64 en ciencia; f16/bf16 solo cuando se demuestre que no cambia el resultado.

## Primera meta
Un ejemplo reproducible: ajuste de una recta con minimos cuadrados en GENESIS, ejecutado en CPU y en GPU (Tensor Cores), comparando resultados y tiempos.
