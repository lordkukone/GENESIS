# GENESIS_DEPENDENCIES_AND_LICENSES v0.1

Autor: Xoxete · 20/12/2026. Solo lo comprobado; el resto "pendiente".

## Base tecnica propuesta
```
LLVM / MLIR ........ Apache-2.0 con excepciones LLVM (comprobar al integrar)
CUDA toolkit ....... propietario NVIDIA (uso permitido con su EULA)
CUTLASS ............ BSD-3 (NVIDIA)
OptiX SDK .......... propietario NVIDIA (EULA de OptiX)
Vulkan / DXR ....... especificaciones abiertas (Khronos / Microsoft)
Python ............. PSF (solo para herramientas)
ComfyUI ............ GPL-3.0 (si se usa como motor visual del estudio)
llama.cpp .......... MIT
Ollama ............. MIT
LTX (codigo) ....... ver su repo (pendiente)
Wan 2.x ............ Apache-2.0
MiniMax H3 ......... Community License con la UE EXCLUIDA (documentado)
SAM 3 / 3.1 ........ licencia propia de Meta, pesos gated
Diffutoon .......... Apache-2.0
ToonCrafter ........ Apache-2.0
ID-V2V ............. Apache-2.0
TRELLIS.2 .......... MIT (comprobar)
Hunyuan3D .......... licencia propia Tencent (comprobar)
```

## Reglas
1. Antes de usar una dependencia: comprobar licencia y uso comercial.
2. Documentar version exacta.
3. No distribuir pesos de modelos sin leer su licencia.
4. Priorizar abiertas (MIT/Apache/BSD) para el nucleo de GENESIS.
5. Los componentes con restricciones territoriales (H3, Vidu) se documentan y Kuki decide.

## Pendiente
- Licencia de los pesos de LTX.
- Licencia de Hunyuan3D y TRELLIS.2 exacta.
- Revisar si MLIR mantiene las excepciones de LLVM.
