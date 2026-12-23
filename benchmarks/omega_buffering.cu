// GENESIS - banco de pruebas del pipeline de buffering (fase 1).
//
// Mide el mismo workload real (preparar en CPU -> H2D -> kernel GPU -> D2H ->
// comprobar en CPU) con:
//   single   : 1 slot, sin solape (espera cada frame)
//   double   : 2 slots en vuelo
//   triple   : 3 slots en vuelo
//   adaptive : explora single/double/triple por ventanas y elige el mejor
//              segun la politica (throughput, latency o stability); cada
//              cambio drena antes el pipeline (punto seguro).
//
// No usa swapchain ni V-Sync real. --hz solo marca un presupuesto de frame
// (espera hasta el plazo), para probar el efecto de la cadencia objetivo.
#include "../src/backends/cuda/genesis_pipeline.hpp"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <algorithm>
#include <chrono>
#include <cmath>
#include <exception>
#include <memory>
#include <string>
#include <vector>

using namespace genesis;

struct Opciones {
    int device = 0;
    int frames = 1200;
    int warmup = 60;
    int elements = 1 << 20;
    int cpu_iters = 8;
    std::string mode = "double";
    std::string policy = "throughput";
    int window = 120;
    int exploit = 400;
    int probe_rounds = 2;
    int reeval = 0;
    double hz = 0.0;
    int leak_iters = 0;
    bool verbose = false;
};

static void uso() {
    std::printf(
        "uso: omega_buffering [--device N] [--frames N] [--warmup N]\n"
        "  [--elements N] [--cpu-iters N] [--mode single|double|triple|adaptive]\n"
        "  [--policy throughput|latency|stability] [--window N] [--exploit N]\n"
        "  [--probe-rounds N] [--reeval 0|1] [--hz H] [--leak-iters N] [--verbose]\n");
}

static bool parsea(int argc, char** argv, Opciones& o) {
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        auto valor = [&](const char* nombre) -> const char* {
            if (i + 1 >= argc) {
                std::fprintf(stderr, "falta valor para %s\n", nombre);
                std::exit(2);
            }
            return argv[++i];
        };
        if (a == "--device") o.device = std::atoi(valor("--device"));
        else if (a == "--frames") o.frames = std::atoi(valor("--frames"));
        else if (a == "--warmup") o.warmup = std::atoi(valor("--warmup"));
        else if (a == "--elements") o.elements = std::atoi(valor("--elements"));
        else if (a == "--cpu-iters") o.cpu_iters = std::atoi(valor("--cpu-iters"));
        else if (a == "--mode") o.mode = valor("--mode");
        else if (a == "--policy") o.policy = valor("--policy");
        else if (a == "--window") o.window = std::atoi(valor("--window"));
        else if (a == "--exploit") o.exploit = std::atoi(valor("--exploit"));
        else if (a == "--probe-rounds") o.probe_rounds = std::atoi(valor("--probe-rounds"));
        else if (a == "--reeval") o.reeval = std::atoi(valor("--reeval"));
        else if (a == "--hz") o.hz = std::atof(valor("--hz"));
        else if (a == "--leak-iters") o.leak_iters = std::atoi(valor("--leak-iters"));
        else if (a == "--verbose") o.verbose = true;
        else if (a == "--help" || a == "-h") { uso(); std::exit(0); }
        else { std::fprintf(stderr, "opcion desconocida: %s\n", a.c_str()); return false; }
    }
    return true;
}

static void espera_hasta(double objetivo_ms) {
    // Espera activa: sleep_for en Windows tiene granularidad de ~15 ms y
    // arruinaria la cadencia simulada de 60/144/240 Hz.
    while (ahora_ms() < objetivo_ms) {
        for (volatile int k = 0; k < 64; ++k) {}
    }
}

struct Resumen {
    int n_frametime = 0;
    int n_latencia = 0;
    double mean_ms = 0, p50 = 0, p95 = 0, p99 = 0, max_ms = 0, std_ms = 0;
    double fps_mean = 0, fps_1pct_low = 0, fps_01pct_low = 0;
    double latency_mean = 0, latency_p50 = 0, latency_p95 = 0, latency_p99 = 0;
    double gpu_mean = 0, h2d_mean = 0, kernel_mean = 0, d2h_mean = 0;
    double drift_pct = 0;
};

static int slots_para_modo(const std::string& modo) {
    if (modo == "single") return 1;
    if (modo == "double") return 2;
    return 3;
}

static bool comprueba_cuda(cudaError_t e, const char* que) {
    if (e == cudaSuccess) return true;
    std::fprintf(stderr, "%s: %s\n", que, cudaGetErrorString(e));
    return false;
}

static double percentil(const std::vector<double>& v, double p) {
    if (v.empty()) return 0.0;
    double pos = p * (double)(v.size() - 1);
    size_t lo = (size_t)pos;
    size_t hi = std::min(v.size() - 1, lo + 1);
    double frac = pos - (double)lo;
    return v[lo] * (1.0 - frac) + v[hi] * frac;
}

static double media(const std::vector<double>& v) {
    if (v.empty()) return 0.0;
    double s = 0.0;
    for (double x : v) s += x;
    return s / (double)v.size();
}

static Resumen resume(const std::vector<FrameSample>& muestras) {
    Resumen r;
    std::vector<double> ft, lat, gpu, h2d, ker, d2h;
    for (const auto& m : muestras) {
        if (m.frame_time_ms > 0.0) ft.push_back(m.frame_time_ms);
        lat.push_back(m.latency_ms);
        gpu.push_back(m.gpu_ms);
        h2d.push_back(m.h2d_ms);
        ker.push_back(m.kernel_ms);
        d2h.push_back(m.d2h_ms);
    }
    r.n_frametime = (int)ft.size();
    r.n_latencia = (int)lat.size();
    if (!ft.empty()) {
        std::vector<double> ord = ft;
        std::sort(ord.begin(), ord.end());
        r.mean_ms = media(ord);
        r.p50 = percentil(ord, 0.50);
        r.p95 = percentil(ord, 0.95);
        r.p99 = percentil(ord, 0.99);
        r.max_ms = ord.back();
        double var = 0.0;
        for (double x : ord) var += (x - r.mean_ms) * (x - r.mean_ms);
        r.std_ms = std::sqrt(var / (double)ord.size());
        r.fps_mean = 1000.0 / r.mean_ms;

        std::vector<double> desc(ord.rbegin(), ord.rend());
        int k1 = std::max(1, (int)ord.size() / 100);
        int k01 = std::max(1, (int)ord.size() / 1000);
        r.fps_1pct_low = 1000.0 / media(std::vector<double>(desc.begin(), desc.begin() + k1));
        r.fps_01pct_low = 1000.0 / media(std::vector<double>(desc.begin(), desc.begin() + k01));

        // Drift temporal: primer cuarto frente al ultimo cuarto, en orden de muestra.
        int q = (int)ft.size() / 4;
        if (q >= 2) {
            double m1 = 0.0, m4 = 0.0;
            for (int i = 0; i < q; ++i) {
                m1 += ft[i];
                m4 += ft[ft.size() - 1 - i];
            }
            m1 /= q;
            m4 /= q;
            if (m1 > 0.0) r.drift_pct = (m4 / m1 - 1.0) * 100.0;
        }
    }
    if (!lat.empty()) {
        std::vector<double> o = lat;
        std::sort(o.begin(), o.end());
        r.latency_mean = media(o);
        r.latency_p50 = percentil(o, 0.50);
        r.latency_p95 = percentil(o, 0.95);
        r.latency_p99 = percentil(o, 0.99);
    }
    r.gpu_mean = media(gpu);
    r.h2d_mean = media(h2d);
    r.kernel_mean = media(ker);
    r.d2h_mean = media(d2h);
    return r;
}

static double puntua(const Resumen& r, const std::string& policy) {
    if (policy == "latency") return -r.latency_p50;      // menor latencia mediana
    if (policy == "stability") return -r.p95;            // frametime p95 mas bajo
    return r.fps_mean;                                    // throughput
}

static std::string json_escape(const std::string& s) {
    std::string o;
    for (char c : s) {
        if (c == '"' || c == '\\') o.push_back('\\');
        o.push_back(c);
    }
    return o;
}

static int ejecuta(int argc, char** argv) {
    Opciones o;
    if (!parsea(argc, argv, o)) { uso(); return 2; }

    bool adaptativo = (o.mode == "adaptive");
    if (!adaptativo && o.mode != "single" && o.mode != "double" && o.mode != "triple") {
        std::fprintf(stderr, "modo desconocido: %s\n", o.mode.c_str());
        return 2;
    }
    if (o.policy != "throughput" && o.policy != "latency" && o.policy != "stability") {
        std::fprintf(stderr, "politica desconocida: %s\n", o.policy.c_str());
        return 2;
    }
    if (o.frames < 20 || o.warmup < 1 || o.elements < 1024 || o.cpu_iters < 0 ||
        o.hz < 0.0 || o.window < 1 || o.exploit < 1 || o.probe_rounds < 1 ||
        o.leak_iters < 0 || (o.reeval != 0 && o.reeval != 1)) {
        std::fprintf(stderr, "parametros fuera de rango\n");
        return 2;
    }

    if (!comprueba_cuda(cudaSetDevice(o.device), "cudaSetDevice")) return 3;
    cudaDeviceProp prop{};
    if (!comprueba_cuda(cudaGetDeviceProperties(&prop, o.device), "cudaGetDeviceProperties")) return 3;
    size_t free_antes = 0, total = 0;
    if (!comprueba_cuda(cudaMemGetInfo(&free_antes, &total), "cudaMemGetInfo inicial")) return 3;

    if (o.leak_iters > 0) {
        int leak_errors = 0;
        for (int i = 0; i < o.leak_iters; ++i) {
            PipelineConfig cfg;
            cfg.elements = o.elements;
            cfg.frames_in_flight = 2;
            cfg.max_slots = 3;
            FramePipeline p(cfg);
            p.submit(0, 1);
            p.submit(1, 1);
            p.drain();
            leak_errors += (int)p.counters().checksum_errors;
        }
        size_t libre = 0, t = 0;
        if (!comprueba_cuda(cudaMemGetInfo(&libre, &t), "cudaMemGetInfo tras leak")) return 3;
        std::printf("leak-check: %d ciclos, libre antes=%llu libre despues=%llu delta=%lld bytes errores=%d\n",
                    o.leak_iters, (unsigned long long)free_antes,
                    (unsigned long long)libre, (long long)libre - (long long)free_antes,
                    leak_errors);
    }

    PipelineConfig cfg;
    cfg.elements = o.elements;
    cfg.frames_in_flight = adaptativo ? 2 : slots_para_modo(o.mode);
    cfg.max_slots = 3;
    auto pipe_ptr = std::make_unique<FramePipeline>(cfg);
    FramePipeline& pipe = *pipe_ptr;

    std::vector<FrameSample> muestras;
    std::vector<int> historial;
    uint64_t siguiente_frame = 0;
    uint64_t probe_frames = 0;
    int adapt_elegido = 0;

    // Calentamiento sin medidas.
    for (int i = 0; i < o.warmup; ++i) pipe.submit(siguiente_frame++, o.cpu_iters);
    pipe.drain();

    const double t0 = ahora_ms();
    uint64_t frames_medidos = 0;

    if (!adaptativo) {
        pipe.start_recording();
        for (int i = 0; i < o.frames; ++i) {
            if (o.hz > 0.0) espera_hasta(t0 + (double)i * 1000.0 / o.hz);
            pipe.submit(siguiente_frame++, o.cpu_iters);
            frames_medidos++;
        }
        muestras = pipe.finish();
    } else {
        // Sondeo inicial: mide los tres candidatos y elige segun la politica.
        // Los frames de sondeo no cuentan como frames medidos del modo.
        double suma_score[4] = {0, 0, 0, 0};
        int n_score[4] = {0, 0, 0, 0};
        auto sondear = [&](int cand, int w) -> Resumen {
            pipe.set_active_slots(cand); // drena antes de cambiar (punto seguro)
            pipe.start_recording();
            double base = ahora_ms();
            for (int i = 0; i < w; ++i) {
                if (o.hz > 0.0) espera_hasta(base + (double)i * 1000.0 / o.hz);
                pipe.submit(siguiente_frame++, o.cpu_iters);
                probe_frames++;
            }
            return resume(pipe.finish());
        };
        auto mejor_candidato = [&]() -> int {
            int best = 1;
            double mb = -1e300;
            for (int c = 1; c <= 3; ++c) {
                double s = n_score[c] > 0 ? suma_score[c] / n_score[c] : -1e300;
                if (s > mb) { mb = s; best = c; }
            }
            return best;
        };
        int rondas = std::max(1, o.probe_rounds);
        int wprobe = std::max(8, o.window);
        for (int ronda = 0; ronda < rondas; ++ronda) {
            for (int c = 1; c <= 3; ++c) {
                Resumen rr = sondear(c, wprobe);
                double pv = puntua(rr, o.policy);
                suma_score[c] += pv;
                n_score[c]++;
                if (o.verbose) {
                    std::printf("  sondeo %d candidato %d: fps=%.1f lat_p50=%.2f p95=%.2f 1%%low=%.1f score=%.1f\n",
                                ronda, c, rr.fps_mean, rr.latency_p50, rr.latency_p95,
                                rr.fps_1pct_low, pv);
                }
            }
        }
        int actual = mejor_candidato();
        adapt_elegido = actual;
        historial.push_back(actual);

        // Fase medida con el modo elegido. Si --reeval 1, cada tramo exploit
        // vuelve a sondear y cambia de modo en punto seguro si otro gana.
        int restantes = o.frames;
        while (restantes > 0) {
            int tramo = restantes;
            if (o.reeval && restantes > o.exploit) tramo = o.exploit;
            pipe.set_active_slots(actual);
            pipe.start_recording();
            double base = ahora_ms();
            for (int i = 0; i < tramo; ++i) {
                if (o.hz > 0.0) espera_hasta(base + (double)i * 1000.0 / o.hz);
                pipe.submit(siguiente_frame++, o.cpu_iters);
                frames_medidos++;
            }
            auto parcial = pipe.finish();
            muestras.insert(muestras.end(), parcial.begin(), parcial.end());
            restantes -= tramo;
            if (o.reeval && restantes > 0) {
                for (int c = 1; c <= 3; ++c) {
                    Resumen rr = sondear(c, wprobe);
                    suma_score[c] = puntua(rr, o.policy);
                    n_score[c] = 1;
                }
                int nuevo = mejor_candidato();
                // Histéresis: solo cambia si la mejora supera el 3%.
                double s_actual = suma_score[actual];
                double s_nuevo = suma_score[nuevo];
                bool mejora = s_nuevo > s_actual + std::fabs(s_actual) * 0.03;
                if (nuevo != actual && mejora) {
                    actual = nuevo;
                    historial.push_back(actual);
                }
            }
        }
        adapt_elegido = actual;
    }

    Resumen r = resume(muestras);
    PipelineCounters c = pipe.counters();
    bool pinned = pipe.host_pinned();
    size_t mem_host = pipe.mem_host_bytes();
    size_t mem_dev = pipe.mem_device_bytes();
    int slots_activos = pipe.active_slots();

    // libera el pipeline antes de medir la memoria final
    size_t libre_final = 0, total_final = 0;
    pipe_ptr.reset();
    cudaGetLastError();
    if (!comprueba_cuda(cudaMemGetInfo(&libre_final, &total_final), "cudaMemGetInfo final")) return 3;

    std::printf("GPU: %s (SM %d.%d, %.0f MiB)\n", prop.name, prop.major, prop.minor,
                (double)prop.totalGlobalMem / (1024.0 * 1024.0));
    std::printf("modo=%s politica=%s hz=%.0f elements=%d cpu_iters=%d frames=%llu\n",
                o.mode.c_str(), o.policy.c_str(), o.hz, o.elements, o.cpu_iters,
                (unsigned long long)frames_medidos);
    std::printf("frames registrados=%d  FPS medio=%.1f  1%% low=%.1f  0.1%% low=%.1f\n",
                r.n_frametime, r.fps_mean, r.fps_1pct_low, r.fps_01pct_low);
    std::printf("frametime ms: medio=%.3f p50=%.3f p95=%.3f p99=%.3f max=%.3f std=%.3f drift=%.1f%%\n",
                r.mean_ms, r.p50, r.p95, r.p99, r.max_ms, r.std_ms, r.drift_pct);
    std::printf("latencia submit->resultado ms: medio=%.3f p50=%.3f p95=%.3f p99=%.3f\n",
                r.latency_mean, r.latency_p50, r.latency_p95, r.latency_p99);
    std::printf("GPU ms: total=%.3f h2d=%.3f kernel=%.3f d2h=%.3f\n",
                r.gpu_mean, r.h2d_mean, r.kernel_mean, r.d2h_mean);
    std::printf("memoria: host=%zu bytes device=%zu bytes pinned=%s\n",
                mem_host, mem_dev, pinned ? "si" : "no");
    std::printf("memoria GPU: libre antes=%zu tras liberar=%zu delta=%lld bytes\n",
                free_antes, libre_final,
                (long long)libre_final - (long long)free_antes);
    std::printf("comprobacion: errores=%llu  esperas_reuso=%llu\n",
                (unsigned long long)c.checksum_errors,
                (unsigned long long)c.slots_reused_waits);
    if (adaptativo) {
        std::printf("adaptive: elegido=%d sondeo_frames=%llu seleccion_historial =",
                    adapt_elegido, (unsigned long long)probe_frames);
        for (int m : historial) std::printf(" %d", m);
        std::printf("\n");
    }

    std::printf("RESULT_JSON {");
    std::printf("\"gpu\":\"%s\",\"sm\":\"%d.%d\",\"device\":%d,", json_escape(prop.name).c_str(),
                prop.major, prop.minor, o.device);
    std::printf("\"mode\":\"%s\",\"policy\":\"%s\",\"hz\":%.1f,", o.mode.c_str(),
                o.policy.c_str(), o.hz);
    std::printf("\"elements\":%d,\"cpu_iters\":%d,\"frames\":%llu,\"warmup\":%d,",
                o.elements, o.cpu_iters, (unsigned long long)frames_medidos, o.warmup);
    std::printf("\"pinned\":%s,\"slots\":%d,\"host_bytes\":%zu,\"device_bytes\":%zu,"
                "\"device_free_before\":%zu,\"device_free_after\":%zu,",
                pinned ? "true" : "false", slots_activos, mem_host, mem_dev,
                free_antes, libre_final);
    std::printf("\"frames_recorded\":%d,\"fps_mean\":%.3f,\"fps_1pct_low\":%.3f,\"fps_01pct_low\":%.3f,",
                r.n_frametime, r.fps_mean, r.fps_1pct_low, r.fps_01pct_low);
    std::printf("\"frametime_mean_ms\":%.4f,\"frametime_p50_ms\":%.4f,\"frametime_p95_ms\":%.4f,"
                "\"frametime_p99_ms\":%.4f,\"frametime_max_ms\":%.4f,\"frametime_std_ms\":%.4f,"
                "\"drift_pct\":%.3f,",
                r.mean_ms, r.p50, r.p95, r.p99, r.max_ms, r.std_ms, r.drift_pct);
    std::printf("\"latency_mean_ms\":%.4f,\"latency_p50_ms\":%.4f,\"latency_p95_ms\":%.4f,"
                "\"latency_p99_ms\":%.4f,",
                r.latency_mean, r.latency_p50, r.latency_p95, r.latency_p99);
    std::printf("\"gpu_mean_ms\":%.4f,\"h2d_mean_ms\":%.4f,\"kernel_mean_ms\":%.4f,\"d2h_mean_ms\":%.4f,",
                r.gpu_mean, r.h2d_mean, r.kernel_mean, r.d2h_mean);
    std::printf("\"checksum_errors\":%llu,\"reuse_waits\":%llu,"
                "\"probe_frames\":%llu,\"adaptive_chosen\":%d,\"selected_history\":[",
                (unsigned long long)c.checksum_errors,
                (unsigned long long)c.slots_reused_waits,
                (unsigned long long)probe_frames, adapt_elegido);
    for (size_t i = 0; i < historial.size(); ++i) {
        if (i) std::printf(",");
        std::printf("%d", historial[i]);
    }
    std::printf("]}\n");

    return c.checksum_errors == 0 ? 0 : 4;
}

int main(int argc, char** argv) {
    try {
        return ejecuta(argc, argv);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "error del pipeline: %s\n", e.what());
        return 5;
    }
}
