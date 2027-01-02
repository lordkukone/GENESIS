# GENESIS OMEGA - Fase 2 inicial: backend gráfico Vulkan

Fecha: 23/12/2026 · Rama: `feat/genesis-arquitectura-10`.
Estado: **backend gráfico real implementado, probado y medido** con ventana Win32 y
swapchain Vulkan. No es un motor de renderizado ni está integrado en el lenguaje.
Actualización 01/01/2027: `tests/correr_graphics_vulkan.py` pasa 24/24–25/25 (las
comprobaciones condicionales dependen de capacidades del driver) con 0 fallos; la
prueba de entrada sintética pierde el foco con una ventana ajena y verifica 0
tecleas entregadas a esa ventana (`input_foreign_keys=0`). El traspaso de foco
adjunta los hilos de entrada implicados y usa `SwitchToThisWindow` como respaldo
para que el foco no dependa de que otro proceso lo ceda en ese instante. Antes
del arreglo, una ejecución de la suite completa dio 23/25 con 2 fallos
(`perdido=False enviados=0`, `entregados=0`); después, 3 ejecuciones directas
dieron 0 fallos y la suite completa quedó en 32/32.

## 1. Qué se ha implementado

Archivos nuevos:

- `src/backends/vulkan/genesis_vulkan.hpp`: backend Vulkan 1.3/1.4 solo cabecera.
- `src/backends/vulkan/shaders/triangle.vert` y `triangle.frag`: triángulo a pantalla
  completa con tres colores y pulso de brillo mediante push constant `phase`.
- `src/backends/vulkan/build_vulkan.py`: compila shaders con `glslc` y el ejecutable
  con `g++ -std=c++17 -O2`, `vulkan-1.lib`, `user32` y `gdi32`.
- `benchmarks/omega_graphics.cpp`: ventana/swapchain real y emisión de `RESULT_JSON`.
- `benchmarks/bench_graphics.py`: ejecuta la matriz, guarda CSV/JSON en
  `benchmarks/resultados_omega/`.
- `tests/correr_graphics_vulkan.py`: 18 pruebas ejecutadas en la corrida actual:
  compilación, shaders, FIFO, ritmo a 45 FPS, IMMEDIATE, entrada sintética y modo
  inválido.

### Backend (`genesis_vulkan.hpp`)

- Ventana Win32 propia (640x360 por defecto, topmost configurable) con bucle de
  mensajes; no usa la ventana de consola ni scripts de escritorio.
- Instancia Vulkan con `VK_KHR_surface`/`VK_KHR_win32_surface`; elección de GPU con
  colas de gráficos y presentación; superficie real.
- Swapchain con formato `B8G8R8A8_UNORM` (44 en esta medición), 3 imágenes, y modos
  `fifo`, `fifo-relaxed`, `mailbox`, `immediate` y `fifo-latest-ready` si el driver
  los ofrece.
- Dynamic rendering (`VK_KHR_dynamic_rendering`), 2 frames en vuelo, un render pass
  por frame sin framebuffers, depth/stencil no usado.
- Pipeline gráfico con los shaders SPIR-V; viewport y scissor dinámicos; color blend
  opaco y cull desactivado.
- `VK_EXT_present_timing` + `VK_KHR_present_id2` + timestamps calibrados:
  - consulta `VK_PRESENT_STAGE_IMAGE_FIRST_PIXEL_OUT_BIT_EXT`;
  - dominio real del driver `VK_TIME_DOMAIN_PRESENT_STAGE_LOCAL_EXT` (id 1000208000);
  - calibración a QPC con `vkGetCalibratedTimestampsKHR` y
    `VkSwapchainCalibratedTimestampInfoEXT`;
  - no se mezcla la etapa `queue_operations_end` si falta `image_first_pixel_out`.
- `VkSwapchainTimingPropertiesEXT` para clasificar el refresco:
  - `refreshDuration == refreshInterval` -> `fixed_refresh`;
  - `refreshInterval == UINT64_MAX` -> `vrr_active`;
  - resto -> `adaptive_interval`.
- Entrada sintética: `SendInput` con `VK_F13` dirigido a la ventana propia,
  registrando `inject_qpc`, `submit_qpc` y la marca calibrada de presentación.
- Diagnóstico opcional con `GENESIS_VK_DEBUG=1` por `stderr`.

Corrección importante encontrada durante la fase: el binario `-O2` de MinGW
GCC 16.2.0 fallaba con Segmentation fault al usar `std::ifstream`. Un programa
mínimo con `std::ifstream` a `-O2` también falla en este entorno. La lectura de
shaders se cambió a `std::fopen/fseek/ftell/fread`; el binario `-O2` ya arranca
y ejecuta las corridas reales.

### Pruebas y medición

- `PYTHONDONTWRITEBYTECODE=1 python tests/correr_graphics_vulkan.py`
  -> `Vulkan grafico: 18 pruebas · 0 fallos`.
- `PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_graphics.py`
  -> 5 corridas completas; CSV/JSON escritos.

## 2. Entorno medido

- Windows 11 Pro 10.0.26300, MinGW g++ 16.2.0, Vulkan SDK 1.4.363.0 (glslc).
- GPU: `NVIDIA GeForce RTX 5070` (GPU 0 del nodo local).
- Salida/escritorio actual de esta sesión: 1920x1080 informado por el sistema,
  escritorio 1536x864; la swapchain informa refresco fijo de **60,000 Hz**
  (`refreshDuration = refreshInterval = 16.666.7 µs`).
- `VkSwapchainTimingPropertiesEXT`: `vrr_status = fixed_refresh`,
  `vrr_active = false` en la salida actual. No se cambió driver, resolución,
  monitor ni configuración de VRR.

## 3. Método

- Cada ejecución crea su propia ventana y swapchain; `--frames` indica frames
  totales (incluido calentamiento) y `--warmup` los primeros que no se miden.
- V-Sync se mide con `fifo` y `--target-fps 60` (el bucle espera al siguiente
  plazo antes de dibujar). El intervalo de presentación es la diferencia entre
  marcas `image_first_pixel_out` de frames consecutivos, convertidas a QPC.
- VRR se clasifica con las propiedades de la swapchain y se contrasta con
  `--target-fps 45`: si el refresco es fijo no hay VRR y los intervalos deben
  cuantizarse a múltiplos de 16,667 ms; si hubiera VRR activo, los intervalos
  deberían acercarse a 22,22 ms. No se asume el resultado de antemano.
- Tearing no se verifica con cámara ni a ojo. Lo que se mide es el comportamiento
  temporal con `immediate`/`mailbox` (FPS de host y marcas de presentación). En
  ventana con compositor (DWM) las solicitudes pueden coalescerse y no tener marca
  `image_first_pixel_out`; se informa `present_stage_missing` y no se convierte en
  una afirmación de tearing visible.
- Latencia de entrada: tecla sintética `VK_F13` con `SendInput`; se mide
  entrada -> `vkQueueSubmit` (QPC) y entrada -> `image_first_pixel_out` (reloj
  calibrado). Es entrada sintética, no hardware humano, e incluye la cola de
  presentación y el compositor.
- Una corrida por configuración; hay ruido de Windows, DWM y frecuencia. Las
  cifras son de esta sesión, no una promesa para otras GPU, monitores o sesiones.

## 4. Resultados medidos

Archivos: `benchmarks/resultados_omega/graphics_runs.csv` y
`benchmarks/resultados_omega/graphics_summary.json`.

| Corrida | Modo | Objetivo | Frames/warmup | FPS host | Intervalos válidos | Present p50 | Present p95 | Notas |
|---|---|---|---:|---:|---:|---:|---:|---|
| `fifo_60` | fifo | 60 FPS | 180 / 30 | 59,24 | 174 | 16,6666 ms | 16,6677 ms | p99 42,33 ms; máx 116,67 ms; 171/174 dentro de ±5% del refresco; 0 bajo refresco |
| `fifo_45` | fifo | 45 FPS | 120 / 20 | 45,00 | 115 | 16,6669 ms | 33,3338 ms | mín 16,6662; máx 33,3345; 72 cerca de 16,67; 0 bajo refresco |
| `immediate` | immediate | libre | 240 / 30 | 3.671,85 | 0 | - | - | 240 registros completos, 239 sin `image_first_pixel_out`; 1 marca suelta con submit->present 25,43 ms |
| `mailbox` | mailbox | libre | 120 / 20 | 4.175,51 | 0 | - | - | 120 registros completos, 119 sin etapa; 1 marca suelta con submit->present 26,54 ms |
| `input_fifo_60` | fifo | 60 FPS + entrada | 120 / 10 | 60,01 | 119 | 16,6668 ms | 16,6670 ms | 120/120 eventos entregados; calibración maxdev 100 ns |

### 4.1 V-Sync

Con `fifo` y objetivo 60 FPS la swapchain entrega intervalos estables:
media 17,62 ms (afectada por 3 intervalos largos), mediana 16,6666 ms, p95
16,6677 ms, 171 de 174 intervalos dentro de ±5% del refresco y **0 intervalos por
debajo del refresco**. El refresco informado es 60,000 Hz fijo. La corrida de
entrada con el mismo modo dio 119/119 intervalos cerca de 16,667 ms (media
16,6668 ms, p95 16,6670 ms), sin intervalos bajo refresco.

Esto mide el comportamiento de la swapchain en ventana y esta salida; no prueba
V-Sync en pantalla completa exclusiva ni en otro monitor.

### 4.2 VRR

`refreshDuration = refreshInterval = 16.666.700 ns` (60,000 Hz) tanto en FIFO
como en IMMEDIATE/MAILBOX; `vrr_status = fixed_refresh`, `vrr_active = false`.
Con `--target-fps 45` los intervalos medidos son 16,6662 ms, 16,6669 ms de mediana
y 33,3338 ms p95 (máximo 33,3345 ms): cuantización entre 1 y 2 refrescos de 60 Hz.
El error medio frente al periodo objetivo de 22,22 ms es **7,63 ms** y **0,0%**
de intervalos quedan dentro de ±2 ms; `vrr_paced_within_2ms_ratio = 0,0`.

Conclusión de esta sesión: **no hay VRR activo medido** en la salida actual; el
ritmo de 45 FPS se cuantiza a 60 Hz fijo. No se afirma que la GPU o un monitor
compatible no puedan usar VRR en otra configuración.

### 4.3 Tearing / presentación no sincronizada

- `immediate`: host a **3.671,85 FPS** con 240 frames; 240 registros completos,
  pero solo 1 con etapa `image_first_pixel_out` (239 sin etapa).
- `mailbox`: host a **4.175,51 FPS** con 120 frames; 119 de 120 sin etapa.
- En ambos casos no hay dos marcas de presentación consecutivas utilizables, así
  que no se calcula una cadencia de pantalla por frame ni se concluye tearing
  visible. El compositor de ventana coalesce/reemplaza presentaciones antes de la
  primera salida de píxel; las corridas previas de depuración mostraron que la
  disponibilidad de la etapa varía con la sesión.
- **No se ha verificado visualmente tearing** (no hay captura de pantalla ni
  observación humana/cámara en esta fase). Lo medido es que `immediate`/`mailbox`
  permiten presentar al host muy por encima de 60 Hz; la evidencia de tearing
  visible queda pendiente.

### 4.4 Latencia de entrada

Corrida `input_fifo_60` (FIFO, objetivo 60 FPS, 120 frames tras 10 de calentamiento):

| Métrica | Valor |
|---|---:|
| Eventos `SendInput` enviados / entregados | 120 / 120 |
| Entrada -> `vkQueueSubmit` medio / p95 | 1,8198 ms / 2,5115 ms |
| `vkQueueSubmit` -> `image_first_pixel_out` medio / p95 | 47,1524 ms / 47,5066 ms |
| Entrada -> `image_first_pixel_out` medio | **48,9722 ms** |
| Entrada -> presentación p50 / p95 / p99 | 48,9746 ms / 48,9793 ms / 48,9799 ms |
| Muestras con reloj calibrado | 120 (maxdev 100 ns) |

La latencia es entrada **sintética** (tecla `VK_F13` por `SendInput`) hasta la
primera salida de píxel, con 2 frames en vuelo y la cola de DWM. No es latencia de
un ratón o teclado físico real, y no incluye el tiempo de reacción humano.

## 5. Limitaciones y lo que NO está implementado

- No hay pantalla completa exclusiva ni comparación DX12; la medición es en
  ventana Win32 con compositor.
- No hay captura/verificación visual de tearing; VRR no estaba activo en esta
  salida, por lo que no se midió comportamiento VRR real.
- La latencia de entrada es sintética; faltan dispositivos reales, sondeo de
  hardware y medida de latencia de ratón/teclado físico.
- La ventana es de tamaño fijo (640x360 por defecto); no hay manejo de resize,
  minimización, oclusión ni cambio de pantalla.
- Solo se dibuja un triángulo con pulso de color; no hay escena, texturas,
  modelos, iluminación ni motor de juego.
- No hay integración con el lenguaje (`Renderer::new`, `begin_frame/end_frame/
  present`, `set_buffering` siguen siendo diseño), ni con `gpu(cuda)`/`gpu(tensor)`
  ni con `rt { }`.
- `VK_EXT_present_timing` puede devolver registros completos sin
  `image_first_pixel_out`; se informa `present_stage_missing` en vez de inventar
  intervalos. En ventana con DWM no se puede suponer que cada present llega a
  pantalla.
- Las cifras son de una corrida en esta máquina y sesión; no se ha probado en las
  otras GPU del laboratorio ni en el nodo i7.

## 6. Reproducir

```bash
# pruebas (compila shaders y backend en carpeta temporal; SKIP sin Vulkan/g++/glslc)
PYTHONDONTWRITEBYTECODE=1 python tests/correr_graphics_vulkan.py

# matriz completa: fifo 60, fifo 45, immediate, mailbox, entrada fifo 60
PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_graphics.py

# version corta para humo
PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_graphics.py --quick
```

El runner compila en una carpeta temporal y borra esa carpeta al terminar; los
resultados quedan en `benchmarks/resultados_omega/graphics_runs.csv` y
`graphics_summary.json`.

Compilación manual equivalente (con `VULKAN_SDK`/`VK_SDK_PATH`):

```bash
g++ -std=c++17 -O2 -I "$VK_SDK_PATH/Include" -I src/backends/vulkan \
  benchmarks/omega_graphics.cpp "$VK_SDK_PATH/Lib/vulkan-1.lib" \
  -luser32 -lgdi32 -o /tmp/omega_graphics.exe
# compilar shaders con glslc:
glslc src/backends/vulkan/shaders/triangle.vert -o /tmp/triangle.vert.spv
glslc src/backends/vulkan/shaders/triangle.frag -o /tmp/triangle.frag.spv
/tmp/omega_graphics.exe --present-mode fifo --target-fps 60 --frames 180 --warmup 30 \
  --shaders /tmp
```

Diagnóstico de inicialización: `GENESIS_VK_DEBUG=1` antes del ejecutable.
