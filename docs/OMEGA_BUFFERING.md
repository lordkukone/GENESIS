# GENESIS OMEGA - Fase 1: pipeline de buffering CPU-GPU

Fecha: 23/12/2026 · Rama: `feat/genesis-arquitectura-10`.
Estado: **fase 1 implementada, probada y medida**. No es un motor de renderizado.

## 1. Auditoria previa

Lo que ya existia en el repositorio antes de esta fase:

| Componente | Que hacia de verdad | Limite |
|---|---|---|
| `src/backends/cuda/gen_cuda.py` | Reconoce un bloque `gpu(cuda)` con un `for` y genera un `.cu` con kernel + comparacion CPU/GPU | Solo `c[i] = a[i] + b[i]` (o `-`, `*`); sin buffering, sin streams, sin eventos |
| `PLANTILLA_TENSOR` en `gen_cuda.py` | Genera un `.cu` con `matmul` clasico y `wmma` fp16 para `c = a @ b` | N=512 fijo, una sola ejecucion, sin integracion en IR |
| `src/backends/tensor/*.cu` | Prototipos de matmul (wmma, tiled, regtile, grande, int8) | Programas sueltos; no hay API comun ni pipeline |
| `src/compiler/genesis_build.py` | Detecta `gpu(...)`, invoca `gen_cuda` y compila con nvcc | Solo un bloque GPU por programa; sin runtime |
| `src/runtime/gen_runtime.py` | Reparte un programa por WinRM entre i9 e i7 | Rutas fijas de Windows; no es un scheduler ni gestiona GPU |
| `docs/GENESIS_*_DESIGN.md` | Diseno objetivo (GPU, Tensor, RT, runtime, motor) | Documentos, no implementacion |

No existia: pipeline de frames, doble/triple buffer, streams/eventos, memoria
pinned, medicion de latencia, modo adaptativo ni verificacion de reutilizacion
de buffers. En aquel estado tampoco existia swapchain ni backend grafico; la
fase 2 añade un backend Vulkan independiente (`docs/OMEGA_GRAPHICS.md`).

## 2. Fase 1 implementada

Archivos nuevos:

- `src/backends/cuda/genesis_pipeline.hpp`: biblioteca C++17/CUDA, solo cabecera.
- `benchmarks/omega_buffering.cu`: banco de pruebas con la carga real y CLI.
- `benchmarks/bench_buffering.py`: compila y ejecuta la matriz; escribe CSV/JSON.
- `benchmarks/resultados_omega/buffering_runs.csv` y `buffering_summary.json`:
  resultados de la ultima medicion.

### Que hace la biblioteca

- **Modos**: `single` (1 slot), `double` (2 slots), `triple` (3 slots). Cada
  slot es un conjunto completo `h_in/h_out` en host y `d_in/d_out` en GPU.
- **Streams y eventos**: un `cudaStream_t` por slot y eventos por frame
  (`inicio`, `fin H2D`, `fin kernel`, `fin frame`). No hay sincronizacion global
  por frame: el host encola y solo espera cuando va a reutilizar un slot.
- **Reutilizacion segura**: antes de escribir en un slot ocupado se espera su
  evento de fin. Eso impide sobrescribir un buffer que la GPU aun usa y leer un
  resultado antes de tiempo.
- **Pool fijo**: todas las asignaciones se hacen al construir el pipeline
  (sin `cudaMalloc` por frame). Host con `cudaHostAlloc` (pinned) si el sistema
  lo concede; si falla, memoria normal. Liberacion RAII de buffers, eventos y
  streams.
- **Carga por frame verificable**:
  1. CPU prepara `elements` floats (hash + iteraciones configurables).
  2. H2D asincrono de `h_in` a `d_in`.
  3. Kernel `out[i] = in[i] * scale + bias`.
  4. D2H asincrono de `d_out` a `h_out`.
  5. CPU comprueba suma completa y 16 muestras exactas contra lo esperado.
- **Metres por frame**: `frame_time` (entre resultados consecutivos),
  `latency` (inicio de prepare -> resultado disponible), `gpu` (H2D+kernel+D2H)
  y tiempos separados de H2D, kernel y D2H.
- **Cambio de modo en punto seguro**: `set_active_slots()` drena los frames en
  vuelo antes de cambiar el numero de slots activos.
- **Modo adaptativo**: `AdaptiveBuffering` vive en la biblioteca y lo usan
  tanto el banco de pruebas como los ejecutables generados por `gpu(cuda)`.
  Sondea los tres candidatos por ventanas, puntua con la politica elegida
  (`throughput`, `latency`, `stability`) y ejecuta el mejor. Con re-sondeo
  (`reevaluate`) vuelve a medir por tramos y solo cambia si la mejora supera la
  histeresis (3% por defecto).

### API C++ real (ejemplo)

```cpp
genesis::PipelineConfig cfg;
cfg.elements = 1 << 20;
cfg.frames_in_flight = 2;   // double; 1=single, 3=triple
genesis::FramePipeline pipe(cfg);

pipe.submit(0, 8);          // prepara, H2D, kernel, D2H (sin esperar)
pipe.submit(1, 8);
auto muestras = pipe.finish();  // drena y devuelve metricas por frame
```

La API conceptual del lenguaje (`Renderer::new()`, `set_buffering(Adaptive)`,
`begin_frame/end_frame/present`, V-Sync) **no** existe todavia y no hay tipos
de recurso en GENESIS. Este ejemplo es una propuesta de diseno.

### 2.1 Integracion con `gpu(cuda)` (fase 1.1)

- `gen_cuda.py` genera ahora, para un bloque `gpu(cuda)` real, un `.cu` que
  incluye `genesis_pipeline.hpp` y usa `genesis::FramePipeline` en modo binario:
  `cfg.binary = true`, `cfg.op` (`0` suma, `1` resta, `2` multiplicacion) y
  `cfg.elements = N` del bloque. El kernel `frame_binary_kernel` calcula
  `c[i] = a[i] op b[i]`.
- El ejecutable generado acepta `--mode single|double|triple|adaptive` (por
  defecto `double`), `--frames`, `--warmup`, `--cpu-iters`, `--threads` y
  `--no-pinned`; para `adaptive` acepta `--policy
  throughput|latency|stability`, `--probe-rounds`, `--probe-frames`, `--exploit`,
  `--reeval 0|1` y `--hysteresis`. Imprime metricas, historial de seleccion y
  una linea `RESULT_JSON`.

### 2.2 Controlador adaptativo en la biblioteca y en `gpu(cuda)`

- `genesis::AdaptiveBuffering` (en `genesis_pipeline.hpp`) sondea 1, 2 y 3
  slots con `set_active_slots()` (punto seguro), puntua segun la politica y
  devuelve el modo elegido; `measure()` ejecuta los frames medidos (tramos de
  `exploit_frames`) y `reevaluate()` repite el sondeo y aplica histeresis sobre
  puntuaciones positivas o negativas. La cadencia `--hz` se aplica al sondeo y a
  los tramos medidos.
- El banco `omega_buffering.cu` y `gpu(cuda)` generado usan el mismo controlador;
  el banco conserva `--verbose` mediante el callback opcional `on_probe`. Los
  frames de sondeo no cuentan en `frames_recorded` y se informan en
  `probe_frames` y `selected_history`. Probado en `tests/correr_gpu_buffering.py`:
  48/48, con `adaptive` (30 frames medidos, 24 de sondeo) y `adaptive --reeval 1`
  (16 medidos, 48 de sondeo), 0 errores de comprobacion.
- `genesis_build.py` compila el `.cu` con `nvcc -std=c++17 -O3 -arch=sm_120
  -I src/backends/cuda` y pasa los argumentos despues de `--` al ejecutable
  cuando se usa `--run`.
- `FramePipeline` mantiene sin cambios su modo unario para
  `benchmarks/omega_buffering.cu`. `drain()` y `finish()` comprueban tambien
  los frames que quedan en vuelo al final, y `finish()` los registra en las
  metricas.
- `gpu(tensor)` sigue usando su plantilla `wmma` separada; no pasa por esta
  biblioteca.

Medicion integrada (RTX 5070, SM 12.0, `tests/programas/gpu_vec.gen` con
N = 16.777.216 y `+`, 40 frames medidos, 8 de calentamiento, `cpu-iters=0`,
pool de 3 slots: 603.979.776 bytes host y device, pinned activo, delta de
memoria GPU tras liberar = 0 bytes, `checksum_errors = 0`):

| Modo | FPS medio | frametime medio | frametime p95 | latencia p95 | H2D | kernel | D2H |
|---|---:|---:|---:|---:|---:|---:|---:|
| single | 10,10 | 99,05 ms | 99,91 ms | 83,57 ms | 20,04 ms | 0,353 ms | 9,50 ms |
| double | 14,50 | 68,95 ms | 71,97 ms | 126,49 ms | 20,17 ms | 0,367 ms | 9,55 ms |
| triple | 14,96 | 66,84 ms | 71,18 ms | 194,88 ms | 20,12 ms | 0,360 ms | 9,55 ms |

Doble y triple suben el caudal ~43,7% y ~48,2% frente a single en esta
corrida, a costa de mayor latencia. Es una sola corrida con ruido de Windows y
frecuencia de CPU; no afirma una mejora universal. Resultados en
`benchmarks/resultados_omega/gpu_vec_buffering_runs.csv` y
`gpu_vec_buffering_summary.json`.

Pruebas: `tests/correr_gpu_buffering.py` (48 comprobaciones: generacion,
compilacion y ejecucion real con `genesis_build.py`, modos single/double/triple,
adaptativo y adaptativo con reeval, suma/resta/multiplicacion, conservacion de
`gpu(tensor)` y comprobacion estatica de que el banco reutiliza
`AdaptiveBuffering` sin duplicar sondeo ni puntuacion).

## 3. Metodo de medicion

- Comando: `PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_buffering.py`
  (25 corridas; cada una calienta 60 frames y luego mide; la comprobacion de
  fugas es una ejecucion aparte).
- La matriz se simplifico en la revision de cierre: se quitaron las corridas
  adaptativas duplicadas por carga, por Hz y en la segunda GPU; `adaptive` se
  mide solo en su seccion. Las cargas usan single/double/triple; las cadencias
  usan single/double/triple; la segunda GPU usa single/double/triple.
- Hardware medida: GPU 0 `NVIDIA GeForce RTX 5070` (SM 12.0, 12.227 MiB) y
  GPU 1 `NVIDIA GeForce RTX 5060 Ti` (SM 12.0, 16.311 MiB), en el nodo local
  i9-10900K, Windows 11, CUDA 13.4 (nvcc 13.4.92), compilado con `-O3
  -arch=sm_120`. No se tocaron drivers, toolkit ni BIOS.
- Carga por frame: `elements` floats. Carga ligera 262.144 (CPU iters=4),
  media 1.048.576 (iters=8), pesada 4.194.304 (iters=8). El trabajo de CPU
  domina en la carga ligera/media; la GPU mueve ~5 ms en la carga pesada.
- `--hz` simula un presupuesto de frame (espera activa hasta el plazo). **No es
  V-Sync ni VRR reales**; no hay swapchain.
- Latencia = tiempo desde el inicio de `prepare` de un frame hasta que su
  resultado se recoge. Incluye la cola de frames en vuelo.
- 1% low / 0,1% low = FPS equivalente de la media de los `max(1, n/100)` /
  `max(1, n/1000)` peores `frame_time`.
- `drift` = cambio porcentual de la media de `frame_time` del ultimo cuarto
  frente al primero, en orden cronologico de muestra. La revision corrigio el
  calculo anterior, que ordenaba los tiempos y comparaba el cuarto rapido con
  el lento en vez del primer cuarto con el ultimo.
- Cada corrida se hace una vez; hay ruido de Windows y de frecuencia de CPU.
  Las diferencias pequenas no deben leerse como mejoras.

## 4. Resultados medidos (RTX 5070, carga x modo)

`FPS medio / 1% low / 0,1% low`; `frametime medio/p95/p99` en ms;
`latencia media/p95/p99` en ms.

| Carga | Modo | FPS medio | 1% low | 0,1% low | ft medio | ft p95 | ft p99 | lat media | lat p95 | lat p99 | drift |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ligera (262K) | single | 624,8 | 456,0 | 400,6 | 1,60 | 1,65 | 1,79 | **1,35** | **1,40** | **1,54** | -0,5% |
| ligera | double | 815,9 | **578,6** | **485,5** | 1,23 | 1,33 | 1,45 | 2,19 | 2,34 | 2,60 | -1,7% |
| ligera | triple | **821,6** | 549,9 | 475,8 | **1,22** | **1,26** | 1,48 | 3,40 | 3,54 | 4,02 | -1,4% |
| media (1M) | single | 120,8 | 110,5 | 105,7 | 8,28 | 8,50 | 8,84 | **7,26** | **7,47** | **7,83** | 0,2% |
| media | double | **143,4** | 126,1 | 116,0 | **6,98** | **7,19** | **7,67** | 12,92 | 13,29 | 13,75 | -0,6% |
| media | triple | 143,1 | **127,0** | **121,0** | 6,99 | 7,32 | 7,70 | 19,95 | 20,65 | 21,02 | -1,0% |
| pesada (4M) | single | 30,7 | 29,8 | 29,7 | 32,62 | 33,19 | 33,47 | **28,57** | **29,06** | **29,36** | 0,0% |
| pesada | double | 36,1 | **34,1** | 33,8 | 27,70 | **28,43** | **28,91** | 51,38 | 52,58 | 53,33 | -0,8% |
| pesada | triple | **36,2** | 33,9 | **33,9** | **27,63** | 28,67 | 29,15 | 79,01 | 80,77 | 81,58 | -2,7% |

Memoria y errores: `host_bytes = device_bytes` = 6 MiB (ligera), 24 MiB (media)
y 96 MiB (pesada) con el pool de 3 slots; pinned activo en todas las corridas;
`checksum_errors = 0` en las 25 corridas; delta de memoria libre tras liberar
= **0 bytes** en las 25 corridas.

Tiempos GPU medios en la carga media: H2D ~0,63 ms, kernel ~0,05 ms, D2H
~0,64 ms. En la pesada: H2D ~2,52 ms, kernel ~0,10-0,14 ms, D2H ~2,42 ms. El
solape de CPU con H2D/kernel/D2H explica la subida de caudal de single a
double/triple.

## 5. Cadencias objetivo (RTX 5070, carga media)

`--hz` marca un plazo por frame (espera activa). Es una simulacion de cadencia,
no sincronizacion de pantalla.

| Objetivo | Modo | FPS medio | 1% low | ft p95 | lat p95 (ms) |
|---|---|---:|---:|---:|---:|
| 60 Hz | single | 60,2 | 60,0 | 16,67 | **15,67** |
| 60 Hz | double | 60,5 | 59,9 | 16,67 | 32,33 |
| 60 Hz | triple | 60,8 | 59,9 | 16,67 | 49,00 |
| 144 Hz | single | 120,5 | 109,5 | 8,60 | **7,53** |
| 144 Hz | double | 143,2 | 119,1 | 7,17 | 13,44 |
| 144 Hz | triple | 143,6 | **125,1** | 7,26 | 20,72 |
| 240 Hz | single | 120,7 | 110,8 | 8,45 | **7,43** |
| 240 Hz | double | 142,7 | 120,2 | 7,43 | 13,65 |
| 240 Hz | triple | **144,8** | **130,0** | **7,09** | 20,12 |

Lectura: a 60 Hz sobra presupuesto (16,67 ms) y todos los modos dan ~60 FPS;
la latencia crece con el numero de frames en vuelo. A 144/240 Hz la carga media
(~7 ms de trabajo real) queda por debajo del presupuesto de 240 Hz, y double y
triple dan ~143-145 FPS; triple tiene el pico (144,8 FPS a 240 Hz) y mejor 1%
low (130,0), mientras double mantiene menor latencia p95 (~13,5 ms frente a
~20 ms de triple).

## 6. Politicas adaptativas (RTX 5070, carga media)

Sondeo: 2 rondas x 3 candidatos x 80 frames = 480 frames de sondeo (no cuentan
en las metricas); luego 400 frames medidos.

| Politica | Modo elegido | FPS medio | 1% low | ft p95 | lat p95 | drift |
|---|---|---:|---:|---:|---:|---:|
| throughput | triple (3) | 144,1 | 130,6 | 7,15 | 20,33 | -2,5% |
| latency | single (1) | 121,4 | 112,2 | 8,34 | **7,32** | -0,3% |
| stability (ft p95) | double (2) | **144,2** | **133,6** | **7,13** | 13,16 | -0,7% |
| throughput + reeval | triple (3) | 145,9 | 135,2 | 7,09 | 20,13 | -2,8% |

En esta corrida las politicas eligieron modos coherentes con su criterio:
throughput triple, latency single y stability double. No hay un modo ganador
universal; la seleccion depende de la politica y se mide. El banco de pruebas y
`gpu(cuda)` usan el mismo `AdaptiveBuffering` de la biblioteca (seccion 2.2); no
hay dos implementaciones del sondeo ni de la histeresis.

`--reeval 1` ejecuto 720 frames de sondeo (180 iniciales + 540 de reevaluacion)
y 500 frames medidos; con histeresis del 3% no cambio de modo
(`selected_history = [3]`). La revision corrigio la comparacion de mejora para
puntuaciones negativas (`latency`/`stability`): ahora se exige que la nueva
puntuacion supere a la actual mas un 3% de su magnitud, sea positiva o negativa.
El historial completo esta en `selected_history` del JSON.

## 7. Segunda GPU local (RTX 5060 Ti, carga media)

| Modo | FPS medio | 1% low | ft p95 | lat p95 | errores |
|---|---:|---:|---:|---:|---:|
| single | 120,8 | 112,5 | 8,41 | 7,39 | 0 |
| double | 143,7 | 125,9 | 7,12 | 13,15 | 0 |
| triple | **143,8** | **126,2** | 7,15 | 20,43 | 0 |

La misma biblioteca compila para SM 12.0 y funciona en las dos GPU Blackwell
locales sin cambios. No se probo en las RTX 2080 Ti (SM 75) del i7.

## 8. Fugas, correcciones y garantia

- `leak-check`: 20 ciclos de crear pipeline, enviar 2 frames, drenar y destruir.
  Memoria libre antes = despues = 11.571.036.160 bytes; delta **0 bytes**;
  `errores=0`. El runner ahora falla si el comando de fuga devuelve error, si
  el delta no es 0 o si hay errores de comprobacion.
- Revision de integracion: `omega_buffering.cu` y `gpu(cuda)` usan
  `AdaptiveBuffering::measure()`; se eliminaron del banco el sondeo, `puntua` y
  los helpers `percentil`/`media` duplicados, y la plantilla CUDA reutiliza
  `genesis::percentil` y `genesis::media`. `percentil` ordena una copia y la
  puntuacion de latencia ya no depende de que existan muestras de frametime.
- Revision de cierre aplicada a `genesis_pipeline.hpp` y `omega_buffering.cu`:
  `drift` cronologico corregido; histeresis de `--reeval` corregida para
  puntuaciones negativas; constructor con liberacion segura si falla una
  reserva; validacion de `--exploit`, `--window`, `--probe-rounds`, `--hz`,
  `--cpu-iters` y `--reeval`; comprobacion de errores CUDA y captura de
  excepciones en `main`; se quitaron dos funciones de tamano no usadas y
  erroneas en modo binario.
- Cada frame de las 25 corridas se comprobo contra la suma esperada y 16
  muestras exactas: **0 errores**.
- No se detecto sobrescritura de buffer en uso: el orden evento -> espera ->
  reutilizacion se aplica siempre; si fallara, la comprobacion de resultado
  daria error (no se vio ninguno).
- Limite de la garantia: es una garantia de ejecucion (eventos + comprobacion),
  no una prueba formal ni una integracion con ownership/prestamos del lenguaje.

## 9. Lo que NO esta implementado (no declarar como hecho)

Nota: la fase 2 inicial añade un backend grafico Vulkan independiente con ventana
real y swapchain; ver `docs/OMEGA_GRAPHICS.md`. Las limitaciones de esta seccion
son de la biblioteca CUDA de buffering y de la integracion con el lenguaje.

- **Adaptativo fuera de `gpu(cuda)`/banco**: `AdaptiveBuffering` ya esta en la
  biblioteca y en `--mode adaptive` de `gpu(cuda)` (48/48 pruebas), pero no hay
  monitorizacion continua por ventana movil, politica energetica ni seleccion
  desde el lenguaje o el runtime.
- **Renderizado real dentro del pipeline CUDA/gpu(cuda)**: no hay ventana,
  swapchain, presentacion, shaders, rasterizador, texturas ni escena en
  `genesis_pipeline.hpp`; el backend grafico vive aislado en
  `src/backends/vulkan/`. El "frame" de `FramePipeline` es una carga de computo y
  transferencia.
- **V-Sync, VRR, tearing y latencia de entrada en el pipeline CUDA**: no
  implementados alli; `--hz` es solo un plazo de CPU simulado. El backend Vulkan
  de `docs/OMEGA_GRAPHICS.md` mide V-Sync/FIFO, clasifica VRR, prueba
  `immediate`/`mailbox` sin afirmar tearing visual y mide entrada sintetica con
  `SendInput`.
- **Buffers graficos especificos**: no hay frame/back/front buffer, staging,
  uniform, storage, vertex, index, indirect, constant, texture ni structured
  buffers como tipos de recurso. Solo hay buffers lineales por slot.
- **Alineacion/padding configurable, zero-copy, memoria unificada, P2P,
  multipla GPU, colas de render**: no implementados. Solo un pool fijo de
  buffers lineales con pinned y un stream por slot.
- **Tensor Cores, RT Cores, SIMD, cuantizacion (FP16/BF16/INT8/FP8), auto-tuning
  de kernel**: los prototipos existentes siguen aislados; esta biblioteca no
  los usa.
- **Politica de eficiencia energetica**: no hay medida de vatios; no se puede
  seleccionar por energia sin NVML u otra fuente, no instalada.
- **Integracion en el lenguaje**: `gpu(cuda)`, `gpu(tensor)` y `rt` simbólico se
  bajan a IR (`gpu_map`/`gpu_matmul`/`gpu_nop`), pasan por verificador, efectos,
  SSA y optimizador, y `genesis_build.py` genera el `.cu` desde IR (plantilla con
  buffering o `wmma`). `gpu(cuda)` usa esta biblioteca en el backend directo;
  no existe la API `Renderer` del ejemplo y `rt { }` no usa esta biblioteca.
- **Ownership/borrowing/lifetimes**: hay referencias `&T`/`&mut T`, NLL, retorno
  de referencias con origen verificado y COPY/MOVE; faltan lifetimes nominales y
  borrowing completo tipo Rust. La seguridad de buffers aqui es de ejecucion
  (RAII + eventos + comprobacion).
- **Otras GPU del laboratorio**: faltan RTX 2080 Ti (SM 75, 11 y 22 GB) y el
  i7-12700; no se toco el nodo remoto.

## 10. Siguientes fases

1. [Hecho] Integrar esta biblioteca con `gen_cuda.py`/`genesis_build.py` para
   `gpu(cuda)`/`gpu(tensor)`/`rt` desde IR, incluido `--mode adaptive` y
   `--reeval` (48/48 pruebas). Faltan los tipos de recurso del lenguaje,
   streams/eventos visibles en el lenguaje y pools configurables.
2. Tipos de recurso con alineacion, uso y pool por tipo; transfers separadas
   H2D/D2H con motores distintos y fences.
3. [Hecho inicial] Backend grafico Vulkan con ventana real y swapchain para
   medir V-Sync, VRR, tearing y latencia de entrada (`docs/OMEGA_GRAPHICS.md`,
   `tests/correr_graphics_vulkan.py`, `benchmarks/bench_graphics.py`). Medido:
   FIFO 60 Hz fijo, VRR no activo en la salida actual, `immediate`/`mailbox` sin
   bloqueo de host pero sin verificacion visual de tearing, entrada sintetica
   ~49 ms entrada->presentacion (FIFO 60). Faltan pantalla completa exclusiva,
   DX12, VRR real y entrada de hardware.
4. Tensor/RT/multi-GPU con deteccion de capacidad y fallback; medir en las
   4 GPU y los 2 nodos.
5. Planificador adaptativo con politica energetica (requiere medir vatios) y
   monitorizacion continua por ventana movil.
6. Integrar con ownership/prestamos cuando existan en el lenguaje.

## 11. Reproducir

```bash
PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_buffering.py
# integracion con gpu(cuda) real:
PYTHONDONTWRITEBYTECODE=1 python tests/correr_gpu_buffering.py
PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_gpu_buffering.py
PYTHONDONTWRITEBYTECODE=1 python tests/correr_graphics_vulkan.py
PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_graphics.py
PYTHONDONTWRITEBYTECODE=1 python src/compiler/genesis_build.py \
  tests/programas/gpu_vec.gen --run -- --mode double --frames 20
# solo una prueba rapida:
PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_buffering.py --quick
# el runner compila benchmarks/omega_buffering.exe con nvcc; despues se puede
# ejecutar directo:
./benchmarks/omega_buffering.exe --device 0 --mode adaptive --policy latency \
  --frames 400 --elements 1048576 --cpu-iters 8
```
