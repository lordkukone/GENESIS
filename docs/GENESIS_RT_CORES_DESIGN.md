# GENESIS_RT_CORES_DESIGN v0.1

Uso de RT Cores en GENESIS. Autor: Xoxete · 20/12/2026.

## Que aceleran de verdad
- Interseccion rayo-triangulo / rayo-box (hardware BVH traversal).
- Consultas de visibilidad y oclusion.
- Denoising y reconstruccion neuronal (en RTX Neural Rendering).
NO aceleran: compilacion, logica general, bucles arbitrarios, ni "cualquier algoritmo".
Solo operaciones geometricas compatibles.

## APIs objetivo
```
NVIDIA .... OptiX (C) o DXR / Vulkan RT
Windows ... DirectX Raytracing (DXR)
Multi .... Vulkan Ray Tracing (VK_KHR_ray_tracing_pipeline)
```

## Modelo en GENESIS
```genesis
// construir
let bvh = rt::build(malla)            // estructura de aceleracion

// consultar
rt {
    if let Some(hit) = bvh.trace(rayo) {
        // hit.t, hit.normal, hit.material
    }
}
```
El compilador:
1. Detecta RT Cores disponibles antes de emitir `rt {}`.
2. Si no hay -> implementacion por software sobre CUDA Cores (mas lento, mismo resultado).
3. Reconstruye escenas cuando cambian (refit vs rebuild segun estabilidad).

## Aplicaciones (reales)
```
Juegos ...... sombras, reflejos, oclusion, path tracing, GI
Ciencia ..... trazado de fotones, visibilidad, intersecciones moleculares (si son rayos)
IA .......... acelerar busquedas espaciales (p. ej. enrutado por geometria)
```

## Reglas
- Nunca afirmar que un algoritmo general se acelera con RT Cores.
- Medir con las 4 GPUs reales (Turing y Blackwell tienen RT Cores, pero distintos).
- Siempre tener el respaldo software.
- Medir el coste de construir/refrescar el BVH: a veces supera la ganancia.

## Estado
Documento inicial. Primera meta realista: un trazador de rayos de ejemplo (una esfera, un plano) que funcione en las 4 GPUs por hardware y por software, y comparar tiempos.
