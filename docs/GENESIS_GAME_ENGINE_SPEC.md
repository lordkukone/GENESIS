# GENESIS_GAME_ENGINE_SPEC v0.1

Motor de videojuegos de GENESIS. Autor: Xoxete · 20/12/2026.

## Ambicion y realidad
Objetivo: un motor propio para juegos profesionales, capaz de aspirar a AAA.
Realidad honesta: se construye por capas, demostrando cada una. Primero un triangulo
con sombra, despues un mundo, despues un juego.

## Arquitectura por sistemas
```
nucleo ....... bucle, escena, entidades, componentes (ECS), tiempos
grafico ...... rasterizador -> PBR -> sombras -> RT (RT Cores) -> GI
              (Vulkan/DX12 como backend inicial)
geometria ..... mallas, LOD, virtual geometry (Nanite-like por fases)
materiales .... PBR, texturas, virtual texturing
animacion ..... esqueletos, blend, IK, pelo/tela (fases)
fisica ........ cuerpos rigidos, colisiones, destruccion
particulas .... GPU-driven
audio ......... espacial (3D), mezcla
red ........... multijugador, rollback
ia npc ........ via la capa IA local
ui/editor ..... editor visual propio
assets ........ importadores, formato propio
```

## Uso de las unidades
```
raster ....... CUDA Cores
shadows/reflejos/GI ... RT Cores (con respaldo)
denoise/SR/frames ..... Tensor Cores
IA del juego .......... Tensor Cores + los modelos locales
```

## Multi-GPU
- Render en una GPU, neural en otra (como el MGPU bridge que ya probamos).
- Trabajos independientes por GPU (mundo, fisica, luz horneada).
- Nunca asumir 61 GB unificados.

## Criterios de aceptacion por fase
```
F1: ventana + triangulo con shader propio
F2: escena con camara, texturas, PBR
F3: sombras y reflejos RT con respaldo software
F4: animacion de un personaje
F5: fisica y colisiones
F6: editor de escena
F7: juego jugable de ejemplo (minijuego completo)
```
