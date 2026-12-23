// GENESIS - biblioteca de pipeline CPU-GPU con buffering configurable (fase 1).
//
// Implementa:
//   - 1, 2 o 3 conjuntos de buffers (single / double / triple).
//   - Un stream CUDA por slot y eventos por frame (sin sincronizacion global).
//   - Memoria host fijada (pinned) cuando el sistema la concede, con reserva
//     de todas las asignaciones al construir el pipeline (pool fijo).
//   - Reutilizacion segura de un slot: antes de escribir en el se espera el
//     evento de fin del frame anterior que lo uso.
//   - Medida por frame: tiempo GPU, H2D, kernel, D2H y latencia de submit a
//     resultado.
//   - Comprobacion de resultados contra el calculo esperado en CPU.
//
// No es un motor de renderizado ni usa swapchain, V-Sync ni VRR. El trabajo
// por frame es una carga de computo y transferencia real y verificable.
#pragma once

#include <cuda_runtime.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <stdexcept>
#include <string>
#include <vector>

namespace genesis {

inline void cuda_check(cudaError_t e, const char* que) {
    if (e != cudaSuccess) {
        throw std::runtime_error(std::string("CUDA error en ") + que + ": " +
                                 cudaGetErrorString(e));
    }
}

inline double ahora_ms() {
    using clk = std::chrono::steady_clock;
    static const clk::time_point t0 = clk::now();
    return std::chrono::duration<double, std::milli>(clk::now() - t0).count();
}

enum class BufferingMode { Single = 1, Double = 2, Triple = 3 };

inline const char* nombre_modo(BufferingMode m) {
    switch (m) {
        case BufferingMode::Single: return "single";
        case BufferingMode::Double: return "double";
        case BufferingMode::Triple: return "triple";
    }
    return "?";
}

struct PipelineConfig {
    int elements = 1 << 20;   // floats por frame y por buffer
    int max_slots = 3;        // slots reservados en el pool
    int frames_in_flight = 2; // slots activos (1, 2 o 3)
    bool use_pinned = true;
    int threads = 256;
    float scale = 1.0001f;
    float bias = 0.5f;
    bool binary = false;      // true = dos entradas a,b y salida a op b
    int op = 0;               // 0=suma, 1=resta, 2=multiplicacion (modo binario)
};

struct FrameSample {
    double frame_time_ms = 0.0; // intervalo entre resultados consecutivos
    double latency_ms = 0.0;    // inicio de prepare -> resultado disponible
    double gpu_ms = 0.0;        // H2D + kernel + D2H en el stream del slot
    double h2d_ms = 0.0;
    double kernel_ms = 0.0;
    double d2h_ms = 0.0;
};

struct PipelineCounters {
    uint64_t frames_submitted = 0;
    uint64_t frames_reaped = 0;
    uint64_t checksum_errors = 0;
    uint64_t slots_reused_waits = 0;
};

// Carga de trabajo por frame: transformacion afina memoria.
__global__ void frame_transform_kernel(const float* __restrict__ in,
                                       float* __restrict__ out,
                                       int n, float scale, float bias) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i < n) out[i] = in[i] * scale + bias;
}

__host__ __device__ inline float aplica_binaria(float a, float b, int op) {
    if (op == 1) return a - b;
    if (op == 2) return a * b;
    return a + b;
}

// Carga de trabajo para gpu(cuda): c[i] = a[i] op b[i].
__global__ void frame_binary_kernel(const float* __restrict__ a,
                                    const float* __restrict__ b,
                                    float* __restrict__ out,
                                    int n, int op) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i < n) out[i] = aplica_binaria(a[i], b[i], op);
}

inline uint32_t mezcla32(uint32_t x) {
    x ^= x >> 16;
    x *= 0x7feb352du;
    x ^= x >> 15;
    x *= 0x846ca68bu;
    x ^= x >> 16;
    return x;
}

// Prepara la entrada del frame en CPU. Devuelve la suma esperada de la salida.
inline double prepara_entrada(float* h, int n, uint64_t frame, int cpu_iters,
                              float scale, float bias) {
    double suma = 0.0;
    for (int i = 0; i < n; ++i) {
        uint32_t hsh = mezcla32((uint32_t)i + (uint32_t)frame * 2654435761u);
        float v = (float)(hsh & 0xFFFFFFu) * (1.0f / 16777216.0f);
        for (int k = 0; k < cpu_iters; ++k) v = v * 0.9995f + 0.00025f;
        h[i] = v;
        suma += (double)(v * scale + bias);
    }
    return suma;
}

// Prepara dos entradas deterministas para gpu(cuda). Devuelve la suma esperada.
inline double prepara_binaria(float* h_a, float* h_b, int n, uint64_t frame,
                              int cpu_iters, int op) {
    double suma = 0.0;
    for (int i = 0; i < n; ++i) {
        uint32_t hasha = mezcla32((uint32_t)i + (uint32_t)frame * 2654435761u);
        uint32_t hashb = mezcla32((uint32_t)i + (uint32_t)frame * 2246822519u +
                                  0x9e3779b9u);
        float va = (float)(hasha & 0xFFFFFFu) * (1.0f / 16777216.0f);
        float vb = (float)(hashb & 0xFFFFFFu) * (1.0f / 16777216.0f);
        for (int k = 0; k < cpu_iters; ++k) {
            va = va * 0.9995f + 0.00025f;
            vb = vb * 0.9995f + 0.00025f;
        }
        h_a[i] = va;
        h_b[i] = vb;
        suma += (double)aplica_binaria(va, vb, op);
    }
    return suma;
}

class FramePipeline {
public:
    explicit FramePipeline(const PipelineConfig& cfg) : cfg_(cfg) {
        if (cfg_.elements <= 0) throw std::runtime_error("elements debe ser > 0");
        if (cfg_.max_slots < 1 || cfg_.max_slots > 3)
            throw std::runtime_error("max_slots debe estar entre 1 y 3");
        if (cfg_.frames_in_flight < 1 || cfg_.frames_in_flight > cfg_.max_slots)
            throw std::runtime_error("frames_in_flight fuera de rango");
        if (cfg_.threads < 1 || cfg_.threads > 1024)
            throw std::runtime_error("threads fuera de rango");
        if (cfg_.binary && (cfg_.op < 0 || cfg_.op > 2))
            throw std::runtime_error("operacion binaria fuera de rango");
        active_slots_ = cfg_.frames_in_flight;
        bytes_ = (size_t)cfg_.elements * sizeof(float);
        bloques_ = (cfg_.elements + cfg_.threads - 1) / cfg_.threads;
        try {
            reserva();
        } catch (...) {
            libera();
            throw;
        }
    }

    FramePipeline(const FramePipeline&) = delete;
    FramePipeline& operator=(const FramePipeline&) = delete;

    ~FramePipeline() { libera(); }

    // Espera, comprueba y libera todo lo que siga en vuelo. No registra medidas.
    void drain() {
        for (auto& s : slots_) {
            if (s.busy) reap(s, false);
        }
        next_slot_ = 0;
    }

    // Cambia el numero de frames en vuelo en un punto seguro (drena antes).
    void set_active_slots(int n) {
        if (n < 1 || n > cfg_.max_slots)
            throw std::runtime_error("slots activos fuera de rango");
        if (n == active_slots_) return;
        drain();
        active_slots_ = n;
        next_slot_ = 0;
    }

    int active_slots() const { return active_slots_; }
    int max_slots() const { return cfg_.max_slots; }
    const PipelineConfig& config() const { return cfg_; }

    void start_recording() {
        recording_ = true;
        has_last_reap_ = false;
        last_reap_ms_ = 0.0;
        stats_.clear();
    }

    void stop_recording() { recording_ = false; }

    std::vector<FrameSample> take_stats() {
        std::vector<FrameSample> out;
        out.swap(stats_);
        return out;
    }

    void submit(uint64_t frame_id, int cpu_iters) {
        Slot& s = slots_[next_slot_];
        next_slot_ = (next_slot_ + 1) % active_slots_;
        if (s.busy) {
            reap(s, true);
            counters_.slots_reused_waits++;
        }

        double t_submit = ahora_ms();
        if (cfg_.binary) {
            s.expected_sum = prepara_binaria(s.h_in, s.h_b, cfg_.elements, frame_id,
                                             cpu_iters, cfg_.op);
        } else {
            s.expected_sum = prepara_entrada(s.h_in, cfg_.elements, frame_id,
                                             cpu_iters, cfg_.scale, cfg_.bias);
        }

        cuda_check(cudaEventRecord(s.ev_start, s.stream), "record inicio");
        if (cfg_.binary) {
            cuda_check(cudaMemcpyAsync(s.d_in, s.h_in, bytes_, cudaMemcpyHostToDevice,
                                       s.stream), "H2D a");
            cuda_check(cudaMemcpyAsync(s.d_b, s.h_b, bytes_, cudaMemcpyHostToDevice,
                                       s.stream), "H2D b");
        } else {
            cuda_check(cudaMemcpyAsync(s.d_in, s.h_in, bytes_, cudaMemcpyHostToDevice,
                                       s.stream), "H2D");
        }
        cuda_check(cudaEventRecord(s.ev_h2d, s.stream), "record H2D");
        if (cfg_.binary) {
            frame_binary_kernel<<<bloques_, cfg_.threads, 0, s.stream>>>(
                s.d_in, s.d_b, s.d_out, cfg_.elements, cfg_.op);
        } else {
            frame_transform_kernel<<<bloques_, cfg_.threads, 0, s.stream>>>(
                s.d_in, s.d_out, cfg_.elements, cfg_.scale, cfg_.bias);
        }
        cuda_check(cudaGetLastError(), "lanzar kernel");
        cuda_check(cudaEventRecord(s.ev_kernel, s.stream), "record kernel");
        cuda_check(cudaMemcpyAsync(s.h_out, s.d_out, bytes_, cudaMemcpyDeviceToHost,
                                   s.stream), "D2H");
        cuda_check(cudaEventRecord(s.ev_done, s.stream), "record fin");

        s.frame_id = frame_id;
        s.t_submit_ms = t_submit;
        s.record = recording_;
        s.busy = true;
        counters_.frames_submitted++;
    }

    // Cierra la medida actual, comprueba lo pendiente y devuelve las muestras.
    std::vector<FrameSample> finish() {
        bool grabar = recording_;
        std::vector<Slot*> pendientes;
        for (auto& s : slots_) {
            if (s.busy) pendientes.push_back(&s);
        }
        std::sort(pendientes.begin(), pendientes.end(),
                  [](Slot* a, Slot* b) { return a->frame_id < b->frame_id; });
        for (Slot* s : pendientes) reap(*s, grabar);
        recording_ = false;
        next_slot_ = 0;
        return take_stats();
    }

    const PipelineCounters& counters() const { return counters_; }
    bool host_pinned() const { return host_pinned_; }
    size_t mem_host_bytes() const { return mem_host_bytes_; }
    size_t mem_device_bytes() const { return mem_device_bytes_; }
    size_t device_free_before() const { return device_free_before_; }
    size_t device_free_after_alloc() const { return device_free_after_alloc_; }
    size_t device_free_after_free() const { return device_free_after_free_; }

private:
    struct Slot {
        float* h_in = nullptr;
        float* h_b = nullptr;
        float* h_out = nullptr;
        float* d_in = nullptr;
        float* d_b = nullptr;
        float* d_out = nullptr;
        cudaStream_t stream = nullptr;
        cudaEvent_t ev_start = nullptr;
        cudaEvent_t ev_h2d = nullptr;
        cudaEvent_t ev_kernel = nullptr;
        cudaEvent_t ev_done = nullptr;
        bool busy = false;
        bool record = false;
        uint64_t frame_id = 0;
        double t_submit_ms = 0.0;
        double expected_sum = 0.0;
        bool pinned = false;
    };

    void reserva() {
        cuda_check(cudaMemGetInfo(&device_free_before_, &device_total_),
                   "mem libre inicial");
        slots_.resize(cfg_.max_slots);
        for (auto& s : slots_) {
            s.stream = nullptr;
            cuda_check(cudaStreamCreateWithFlags(&s.stream, cudaStreamNonBlocking),
                       "crear stream");
            cuda_check(cudaEventCreate(&s.ev_start), "crear evento");
            cuda_check(cudaEventCreate(&s.ev_h2d), "crear evento");
            cuda_check(cudaEventCreate(&s.ev_kernel), "crear evento");
            cuda_check(cudaEventCreate(&s.ev_done), "crear evento");

            std::vector<float**> host_destinos;
            host_destinos.push_back(&s.h_in);
            host_destinos.push_back(&s.h_out);
            if (cfg_.binary) host_destinos.push_back(&s.h_b);
            bool pinned = false;
            if (cfg_.use_pinned) {
                bool ok = true;
                for (float** p : host_destinos) {
                    *p = nullptr;
                    if (cudaHostAlloc((void**)p, bytes_, cudaHostAllocDefault) != cudaSuccess) {
                        cudaGetLastError();
                        ok = false;
                        break;
                    }
                }
                if (ok) {
                    pinned = true;
                } else {
                    for (float** p : host_destinos) {
                        if (*p) {
                            cudaFreeHost(*p);
                            *p = nullptr;
                        }
                    }
                }
            }
            if (!pinned) {
                for (float** p : host_destinos) *p = new float[cfg_.elements];
            }
            s.pinned = pinned;
            if (pinned) host_pinned_ = true;
            cuda_check(cudaMalloc((void**)&s.d_in, bytes_), "cudaMalloc d_in");
            cuda_check(cudaMalloc((void**)&s.d_out, bytes_), "cudaMalloc d_out");
            if (cfg_.binary) cuda_check(cudaMalloc((void**)&s.d_b, bytes_), "cudaMalloc d_b");
            mem_host_bytes_ += host_destinos.size() * bytes_;
            mem_device_bytes_ += (cfg_.binary ? 3 : 2) * bytes_;
        }
        cuda_check(cudaMemGetInfo(&device_free_after_alloc_, &device_total_),
                   "mem libre tras reservar");
    }

    void reap(Slot& s, bool steady) {
        cuda_check(cudaEventSynchronize(s.ev_done), "esperar fin de slot");
        double t_reap = ahora_ms();
        counters_.frames_reaped++;

        float h2d = 0.0f, ker = 0.0f, d2h = 0.0f;
        cuda_check(cudaEventElapsedTime(&h2d, s.ev_start, s.ev_h2d), "tiempo H2D");
        cuda_check(cudaEventElapsedTime(&ker, s.ev_h2d, s.ev_kernel), "tiempo kernel");
        cuda_check(cudaEventElapsedTime(&d2h, s.ev_kernel, s.ev_done), "tiempo D2H");

        // Comprobacion de resultados: suma completa y 16 muestras exactas.
        double suma = 0.0;
        for (int i = 0; i < cfg_.elements; ++i) suma += (double)s.h_out[i];
        bool mal = std::fabs(suma - s.expected_sum) > 1e-4 * (double)cfg_.elements;
        for (int k = 0; k < 16 && !mal; ++k) {
            int i = (int)((uint64_t)k * (uint64_t)(cfg_.elements - 1) / 15u);
            float esperado = cfg_.binary
                                 ? aplica_binaria(s.h_in[i], s.h_b[i], cfg_.op)
                                 : s.h_in[i] * cfg_.scale + cfg_.bias;
            if (std::fabs(s.h_out[i] - esperado) > 1e-4f) mal = true;
        }
        if (mal) counters_.checksum_errors++;

        if (recording_ && s.record && steady) {
            FrameSample fs;
            fs.latency_ms = t_reap - s.t_submit_ms;
            fs.h2d_ms = (double)h2d;
            fs.kernel_ms = (double)ker;
            fs.d2h_ms = (double)d2h;
            fs.gpu_ms = (double)h2d + (double)ker + (double)d2h;
            if (has_last_reap_) fs.frame_time_ms = t_reap - last_reap_ms_;
            stats_.push_back(fs);
            last_reap_ms_ = t_reap;
            has_last_reap_ = true;
        }
        s.busy = false;
    }

    void libera() {
        if (slots_.empty()) return;
        for (auto& s : slots_) {
            if (s.busy) {
                cudaEventSynchronize(s.ev_done);
                s.busy = false;
            }
        }
        for (auto& s : slots_) {
            if (s.h_in || s.h_out || s.h_b) {
                if (s.pinned) {
                    if (s.h_in) cudaFreeHost(s.h_in);
                    if (s.h_out) cudaFreeHost(s.h_out);
                    if (s.h_b) cudaFreeHost(s.h_b);
                } else {
                    delete[] s.h_in;
                    delete[] s.h_out;
                    delete[] s.h_b;
                }
            }
            if (s.d_in) cudaFree(s.d_in);
            if (s.d_out) cudaFree(s.d_out);
            if (s.d_b) cudaFree(s.d_b);
            if (s.ev_start) cudaEventDestroy(s.ev_start);
            if (s.ev_h2d) cudaEventDestroy(s.ev_h2d);
            if (s.ev_kernel) cudaEventDestroy(s.ev_kernel);
            if (s.ev_done) cudaEventDestroy(s.ev_done);
            if (s.stream) cudaStreamDestroy(s.stream);
        }
        slots_.clear();
        cudaGetLastError();
        if (cudaMemGetInfo(&device_free_after_free_, &device_total_) != cudaSuccess) {
            device_free_after_free_ = 0;
            cudaGetLastError();
        }
    }

    PipelineConfig cfg_;
    std::vector<Slot> slots_;
    int active_slots_ = 1;
    int next_slot_ = 0;
    int bloques_ = 0;
    size_t bytes_ = 0;
    bool recording_ = false;
    bool has_last_reap_ = false;
    double last_reap_ms_ = 0.0;
    bool host_pinned_ = false;
    std::vector<FrameSample> stats_;
    PipelineCounters counters_;
    size_t mem_host_bytes_ = 0;
    size_t mem_device_bytes_ = 0;
    size_t device_free_before_ = 0;
    size_t device_free_after_alloc_ = 0;
    size_t device_free_after_free_ = 0;
    size_t device_total_ = 0;
};

} // namespace genesis
