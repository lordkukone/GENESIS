// GENESIS - banco de pruebas del backend grafico Vulkan (fase 2 inicial).
// Crea una ventana real, una swapchain y dibuja un triangulo animado con
// shaders propios. Mide intervalos de presentacion con VK_EXT_present_timing
// cuando esta disponible, propiedades de refresco (FRR/VRR), evidencia de
// presentacion no sincronizada, y latencia de entrada sintetica (SendInput)
// hasta la presentacion. No asume que V-Sync, VRR ni tearing esten activos.
#include "genesis_vulkan.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

using genesis::vk::Backend;
using genesis::vk::BackendOptions;
using genesis::vk::PresentRecord;
using genesis::vk::qpc_now;
using genesis::vk::qpc_to_ns;

namespace {

struct Opciones {
    int width = 640;
    int height = 360;
    int frames = 120;
    int warmup = 20;
    int device = -1;
    double target_fps = 0.0;
    bool input_test = false;
    int input_focus_loss_frame = -1;
    bool topmost = true;
    std::string present_mode = "fifo";
    std::string shaders = ".";
};

struct FrameHost {
    uint64_t present_id = 0;
    uint64_t submit_qpc = 0;
    uint64_t return_qpc = 0;
    uint64_t inject_qpc = 0;
    bool injected = false;
    bool input_delivered = false;
};

struct VentanaAjena {
    HWND hwnd = nullptr;
    int teclas_f13 = 0;

    static LRESULT CALLBACK wnd_proc(HWND h, UINT msg, WPARAM wp, LPARAM lp) {
        VentanaAjena* self = nullptr;
        if (msg == WM_NCCREATE) {
            CREATESTRUCTW* cs = reinterpret_cast<CREATESTRUCTW*>(lp);
            self = reinterpret_cast<VentanaAjena*>(cs->lpCreateParams);
            SetWindowLongPtrW(h, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(self));
        } else {
            self = reinterpret_cast<VentanaAjena*>(GetWindowLongPtrW(h, GWLP_USERDATA));
        }
        if (self && msg == WM_KEYDOWN && wp == VK_F13)
            self->teclas_f13++;
        return DefWindowProcW(h, msg, wp, lp);
    }

    bool crear() {
        HINSTANCE hinst = GetModuleHandleW(nullptr);
        WNDCLASSEXW wc;
        std::memset(&wc, 0, sizeof(wc));
        wc.cbSize = sizeof(wc);
        wc.lpfnWndProc = wnd_proc;
        wc.hInstance = hinst;
        wc.hCursor = LoadCursorW(nullptr, MAKEINTRESOURCEW(32512));
        wc.hbrBackground = (HBRUSH)GetStockObject(BLACK_BRUSH);
        wc.lpszClassName = L"GenesisVulkanVentanaAjena";
        RegisterClassExW(&wc);
        hwnd = CreateWindowExW(WS_EX_TOPMOST, wc.lpszClassName,
                               L"GENESIS ventana ajena",
                               WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU,
                               CW_USEDEFAULT, CW_USEDEFAULT, 320, 200,
                               nullptr, nullptr, hinst, this);
        if (!hwnd) return false;
        ShowWindow(hwnd, SW_SHOW);
        UpdateWindow(hwnd);
        return true;
    }

    void bombear() {
        MSG msg;
        while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) {
            if (msg.message == WM_QUIT) continue;
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
    }

    bool enfocar(int timeout_ms = 500) {
        if (!hwnd) return false;
        typedef void (WINAPI *FnSwitch)(HWND, BOOL);
        HMODULE user32 = GetModuleHandleW(L"user32.dll");
        FnSwitch switch_to = user32
            ? reinterpret_cast<FnSwitch>(reinterpret_cast<void*>(GetProcAddress(user32, "SwitchToThisWindow")))
            : nullptr;
        HWND fg = GetForegroundWindow();
        DWORD fg_tid = fg ? GetWindowThreadProcessId(fg, nullptr) : 0;
        DWORD cur_tid = GetCurrentThreadId();
        bool adjunto = fg_tid && fg_tid != cur_tid &&
                       AttachThreadInput(cur_tid, fg_tid, TRUE);
        ShowWindow(hwnd, SW_SHOW);
        BringWindowToTop(hwnd);
        SetForegroundWindow(hwnd);
        SetFocus(hwnd);
        if (GetForegroundWindow() != hwnd && switch_to) {
            switch_to(hwnd, TRUE);
            SetFocus(hwnd);
        }
        const uint64_t limit = GetTickCount64() + (uint64_t)(timeout_ms > 0 ? timeout_ms : 0);
        for (;;) {
            bombear();
            if (GetForegroundWindow() == hwnd && GetFocus() == hwnd) {
                if (adjunto) AttachThreadInput(cur_tid, fg_tid, FALSE);
                return true;
            }
            if (GetTickCount64() >= limit) {
                if (adjunto) AttachThreadInput(cur_tid, fg_tid, FALSE);
                return false;
            }
            Sleep(1);
        }
    }

    ~VentanaAjena() {
        if (hwnd) DestroyWindow(hwnd);
        hwnd = nullptr;
    }
};

void uso(const char* prog) {
    std::printf("uso: %s [--present-mode fifo|mailbox|immediate|fifo-relaxed|fifo-latest-ready]\n"
                "          [--frames N] [--warmup N] [--width N] [--height N]\n"
                "          [--shaders DIR] [--device N] [--topmost|--no-topmost]\n"
                "          [--target-fps FPS] [--input-test]\n"
                "          [--input-focus-loss-frame N]\n", prog);
}

bool parsea(int argc, char** argv, Opciones& o) {
    for (int i = 1; i < argc; ++i) {
        const char* a = argv[i];
        auto val = [&](const char* name) -> const char* {
            if (i + 1 >= argc) {
                std::fprintf(stderr, "falta valor para %s\n", name);
                return nullptr;
            }
            return argv[++i];
        };
        if (std::strcmp(a, "--present-mode") == 0) {
            const char* v = val(a); if (!v) return false; o.present_mode = v;
        } else if (std::strcmp(a, "--frames") == 0) {
            const char* v = val(a); if (!v) return false; o.frames = std::atoi(v);
        } else if (std::strcmp(a, "--warmup") == 0) {
            const char* v = val(a); if (!v) return false; o.warmup = std::atoi(v);
        } else if (std::strcmp(a, "--width") == 0) {
            const char* v = val(a); if (!v) return false; o.width = std::atoi(v);
        } else if (std::strcmp(a, "--height") == 0) {
            const char* v = val(a); if (!v) return false; o.height = std::atoi(v);
        } else if (std::strcmp(a, "--device") == 0) {
            const char* v = val(a); if (!v) return false; o.device = std::atoi(v);
        } else if (std::strcmp(a, "--shaders") == 0) {
            const char* v = val(a); if (!v) return false; o.shaders = v;
        } else if (std::strcmp(a, "--target-fps") == 0) {
            const char* v = val(a); if (!v) return false; o.target_fps = std::atof(v);
        } else if (std::strcmp(a, "--input-test") == 0) {
            o.input_test = true;
        } else if (std::strcmp(a, "--input-focus-loss-frame") == 0) {
            const char* v = val(a); if (!v) return false;
            o.input_focus_loss_frame = std::atoi(v);
        } else if (std::strcmp(a, "--topmost") == 0) {
            o.topmost = true;
        } else if (std::strcmp(a, "--no-topmost") == 0) {
            o.topmost = false;
        } else if (std::strcmp(a, "--help") == 0 || std::strcmp(a, "-h") == 0) {
            uso(argv[0]);
            return false;
        } else {
            std::fprintf(stderr, "argumento desconocido: %s\n", a);
            return false;
        }
    }
    return true;
}

double media(const std::vector<double>& v) {
    if (v.empty()) return 0.0;
    double s = 0.0;
    for (double x : v) s += x;
    return s / (double)v.size();
}

double percentil(std::vector<double> v, double p) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    double pos = p * (double)(v.size() - 1);
    size_t lo = (size_t)pos;
    size_t hi = std::min(v.size() - 1, lo + 1);
    double frac = pos - (double)lo;
    return v[lo] * (1.0 - frac) + v[hi] * frac;
}

std::string json_escape(const std::string& s) {
    std::string o;
    for (char c : s) {
        if (c == '"' || c == '\\') { o.push_back('\\'); o.push_back(c); }
        else if (c == '\n') o += "\\n";
        else if (c == '\r') o += "\\r";
        else o.push_back(c);
    }
    return o;
}

void espera_hasta_qpc(uint64_t objetivo) {
    while (qpc_now() < objetivo) {
        uint64_t ahora = qpc_now();
        if (objetivo - ahora > qpc_to_ns(2000000ull)) Sleep(1);
        else { }
    }
}

} // namespace

int main(int argc, char** argv) {
    std::setvbuf(stdout, nullptr, _IONBF, 0);
    Opciones o;
    if (!parsea(argc, argv, o)) return 2;
    if (o.width < 64 || o.width > 4096 || o.height < 64 || o.height > 4096) {
        std::fprintf(stderr, "ventana fuera de rango\n");
        return 2;
    }
    if (o.frames < 1 || o.warmup < 0) {
        std::fprintf(stderr, "frames debe ser >= 1 y warmup >= 0\n");
        return 2;
    }
    if (o.target_fps < 0.0 || o.target_fps > 1000.0) {
        std::fprintf(stderr, "target-fps fuera de rango\n");
        return 2;
    }
    if (o.input_focus_loss_frame >= 0 &&
        (!o.input_test || o.input_focus_loss_frame >= o.frames)) {
        std::fprintf(stderr, "input-focus-loss-frame fuera de rango\n");
        return 2;
    }

    BackendOptions bo;
    bo.width = o.width;
    bo.height = o.height;
    bo.device_index = o.device;
    bo.present_mode = o.present_mode;
    bo.shader_dir = o.shaders;
    bo.topmost = o.topmost;
    Backend backend(bo);
    std::string error;
    if (!backend.init(error)) {
        std::fprintf(stderr, "no se pudo iniciar Vulkan: %s\n", error.c_str());
        return 3;
    }
    const uint64_t freq = []() {
        LARGE_INTEGER f; QueryPerformanceFrequency(&f); return (uint64_t)f.QuadPart;
    }();
    const double ns_por_tick = 1e9 / (double)freq;
    const uint64_t intervalo_objetivo_ns = o.target_fps > 0.0
        ? (uint64_t)(1e9 / o.target_fps) : 0;
    auto espera_pace = [&](uint64_t inicio_qpc, int indice) {
        if (intervalo_objetivo_ns == 0) return;
        uint64_t objetivo_ns = (uint64_t)indice * intervalo_objetivo_ns;
        uint64_t objetivo_qpc = inicio_qpc + (uint64_t)(objetivo_ns / ns_por_tick);
        espera_hasta_qpc(objetivo_qpc);
    };

    // Calentamiento (tambien con el mismo ritmo si hay target-fps).
    uint64_t inicio_warmup = qpc_now();
    for (int i = 0; i < o.warmup; ++i) {
        backend.pump_events();
        if (backend.quit_requested()) break;
        espera_pace(inicio_warmup, i);
        uint64_t pid = 0, sub = 0, ret = 0;
        std::string e;
        if (!backend.draw_frame(pid, sub, ret, e)) {
            std::fprintf(stderr, "draw warmup fallo: %s\n", e.c_str());
            return 4;
        }
    }
    if (backend.quit_requested()) {
        std::fprintf(stderr, "ventana cerrada antes de medir\n");
        return 4;
    }

    std::vector<FrameHost> host;
    host.reserve((size_t)o.frames);
    const bool pedir_perdida_foco = o.input_test && o.input_focus_loss_frame >= 0;
    if (o.input_test && !pedir_perdida_foco) {
        // La inyeccion de prueba se entrega directamente a la ventana propia
        // (PostMessage); no depende de que el entorno le de foco al proceso.
        backend.enable_input_test_mode();
    } else if (pedir_perdida_foco && !backend.wait_for_input_focus(1500)) {
        std::fprintf(stderr, "aviso: ventana sin foco antes de medir entrada\n");
    }
    VentanaAjena ajena;
    bool foco_perdido = false;
    uint64_t inicio_medida = qpc_now();
    for (int i = 0; i < o.frames; ++i) {
        backend.pump_events();
        if (backend.quit_requested()) break;
        espera_pace(inicio_medida, i);

        FrameHost fh;
        if (o.input_test) {
            if (pedir_perdida_foco && i == o.input_focus_loss_frame) {
                const bool enfocada = ajena.crear() && ajena.enfocar();
                foco_perdido = enfocada && !backend.has_input_focus();
                if (!foco_perdido)
                    std::fprintf(stderr, "aviso: no se pudo quitar el foco\n");
            }
            if (!(foco_perdido && i >= o.input_focus_loss_frame))
                backend.wait_for_input_focus(200);
            uint64_t antes = backend.input_count();
            uint64_t inj = 0;
            bool enviado = backend.send_synthetic_key(inj);
            backend.pump_events();
            // La entrega puede retrasarse si el sistema esta ocupado; no se
            // confunde con perdida hasta agotar 50 ms.
            const uint64_t limite = qpc_now() + freq / 20;
            while (enviado && backend.input_count() == antes && qpc_now() < limite) {
                Sleep(1);
                backend.pump_events();
            }
            fh.injected = enviado;
            fh.inject_qpc = inj;
            fh.input_delivered = enviado && backend.input_count() > antes;
        }
        std::string e;
        if (!backend.draw_frame(fh.present_id, fh.submit_qpc, fh.return_qpc, e)) {
            std::fprintf(stderr, "draw fallo en frame %d: %s\n", i, e.c_str());
            return 4;
        }
        host.push_back(fh);
    }
    bool quit_early = backend.quit_requested();
    if (host.empty()) {
        std::fprintf(stderr, "no se midio ningun frame\n");
        return 4;
    }
    if (ajena.hwnd) ajena.bombear();
    const int teclas_ajenas = ajena.teclas_f13;

    backend.drain_present_timing(600);

    std::vector<double> sub_ms, ret_ms;
    for (size_t i = 0; i < host.size(); ++i) {
        if (i > 0) {
            uint64_t d = host[i].submit_qpc - host[i - 1].submit_qpc;
            sub_ms.push_back((double)d * ns_por_tick / 1e6);
            uint64_t dr = host[i].return_qpc - host[i - 1].return_qpc;
            ret_ms.push_back((double)dr * ns_por_tick / 1e6);
        }
    }

    const auto& records = backend.timing_records();
    std::vector<double> pres_ms, submit_a_present_ms;
    uint64_t prev_stage_ns = 0;
    int timing_found = 0, timing_complete = 0, timing_stage_missing = 0;
    bool dbg = getenv("GENESIS_VK_DEBUG") != nullptr;
    for (const auto& fh : host) {
        auto it = records.find(fh.present_id);
        if (it == records.end()) continue;
        const PresentRecord& rec = it->second;
        timing_found++;
        if (rec.complete) timing_complete++;
        uint64_t tns = 0;
        if (!backend.stage_time(rec, tns)) { timing_stage_missing++; continue; }
        if (dbg) {
            std::fprintf(stderr, "[gfx] pid=%llu complete=%d fpo=%llu used=%llu submit_ns=%.0f\n",
                         (unsigned long long)fh.present_id, rec.complete ? 1 : 0,
                         (unsigned long long)rec.first_pixel_out, (unsigned long long)tns,
                         (double)qpc_to_ns(fh.submit_qpc));
        }
        if (prev_stage_ns != 0 && tns > prev_stage_ns) {
            pres_ms.push_back((double)(tns - prev_stage_ns) / 1e6);
        }
        prev_stage_ns = tns;
        uint64_t present_qpc_ns = 0;
        if (backend.swapchain_ns_to_qpc_ns(tns, present_qpc_ns)) {
            double d = ((double)present_qpc_ns - (double)qpc_to_ns(fh.submit_qpc)) / 1e6;
            if (d >= 0.0) submit_a_present_ms.push_back(d);
        }
    }

    uint64_t refresh_duration = backend.refresh_duration_ns();
    uint64_t refresh_interval = backend.refresh_interval_ns();
    const char* vrr = Backend::vrr_status_for(refresh_duration, refresh_interval);
    bool vrr_active = (refresh_interval == UINT64_MAX);
    double refresh_hz = refresh_duration > 0 ? 1e9 / (double)refresh_duration : 0.0;
    double pres_mean = media(pres_ms);
    double pres_p50 = percentil(pres_ms, 0.50);
    double pres_p95 = percentil(pres_ms, 0.95);
    double pres_p99 = percentil(pres_ms, 0.99);
    double pres_min = pres_ms.empty() ? 0.0 : *std::min_element(pres_ms.begin(), pres_ms.end());
    double pres_max = pres_ms.empty() ? 0.0 : *std::max_element(pres_ms.begin(), pres_ms.end());
    double pres_fps = pres_mean > 0 ? 1000.0 / pres_mean : 0.0;
    double ratio_refresh = (refresh_duration > 0 && pres_ms.size() > 0)
        ? (pres_mean * 1e6) / (double)refresh_duration : 0.0;
    int pres_below_refresh = 0, pres_below_half = 0, pres_near_refresh = 0;
    double refresh_ms = refresh_duration > 0 ? (double)refresh_duration / 1e6 : 0.0;
    if (refresh_duration > 0) {
        for (double ms : pres_ms) {
            double ns = ms * 1e6;
            if (ns < (double)refresh_duration * 0.98) pres_below_refresh++;
            if (ns < (double)refresh_duration * 0.50) pres_below_half++;
            if (std::fabs(ms - refresh_ms) <= refresh_ms * 0.05) pres_near_refresh++;
        }
    }

    double paced_med = 0.0, paced_err = 0.0, paced_within = 0.0;
    if (o.target_fps > 0.0 && !pres_ms.empty()) {
        double objetivo_ms = 1000.0 / o.target_fps;
        paced_med = percentil(pres_ms, 0.50);
        std::vector<double> errs;
        int dentro = 0;
        for (double ms : pres_ms) {
            double e = std::fabs(ms - objetivo_ms);
            errs.push_back(e);
            if (e <= 2.0) dentro++;
        }
        paced_err = media(errs);
        paced_within = (double)dentro / (double)pres_ms.size();
    }

    int input_enviados = 0, input_entregados = 0;
    std::vector<double> in_sub_ms, in_pres_ms;
    for (const auto& fh : host) {
        if (!fh.injected) continue;
        input_enviados++;
        if (!fh.input_delivered) continue;
        input_entregados++;
        double inj_ns = (double)qpc_to_ns(fh.inject_qpc);
        double sub_ns = (double)qpc_to_ns(fh.submit_qpc);
        double d = (sub_ns - inj_ns) / 1e6;
        if (d >= 0.0) in_sub_ms.push_back(d);
        auto it = records.find(fh.present_id);
        if (it != records.end()) {
            uint64_t tns = 0;
            if (backend.stage_time(it->second, tns)) {
                uint64_t qpc_ns = 0;
                if (backend.swapchain_ns_to_qpc_ns(tns, qpc_ns)) {
                    double p = ((double)qpc_ns - inj_ns) / 1e6;
                    if (p >= 0.0) in_pres_ms.push_back(p);
                }
            }
        }
    }

    double host_fps = media(sub_ms) > 0 ? 1000.0 / media(sub_ms) : 0.0;
    std::string modos;
    for (const auto& m : backend.supported_present_modes()) {
        if (!modos.empty()) modos += ",";
        modos += m;
    }
    std::string dev = json_escape(backend.device_name());

    std::printf("GPU: %s\n", backend.device_name().c_str());
    std::printf("Vulkan: formato=%d modo=%s ventana=%dx%d\n",
                (int)backend.swapchain_format(), backend.present_mode_str().c_str(),
                (int)backend.extent().width, (int)backend.extent().height);
    std::printf("present_timing: soportado=%s activo=%s etapa=%s dominio=%s\n",
                backend.present_timing_supported() ? "si" : "no",
                backend.present_timing_active() ? "si" : "no",
                backend.display_stage_name(), backend.timing_domain_name());
    std::printf("refresco: duracion_ns=%llu intervalo_ns=%llu hz=%.3f estado_vrr=%s\n",
                (unsigned long long)refresh_duration, (unsigned long long)refresh_interval,
                refresh_hz, vrr);
    std::printf("frames=%d medidos=%d rendidos=%zu intervalos_present=%zu FPS_present=%.2f FPS_host=%.2f\n",
                o.frames, o.warmup, host.size(), pres_ms.size(), pres_fps, host_fps);
    std::printf("present_ms: medio=%.3f p50=%.3f p95=%.3f p99=%.3f min=%.3f max=%.3f\n",
                pres_mean, pres_p50, pres_p95, pres_p99, pres_min, pres_max);
    std::printf("submit_a_present: medio=%.3f ms p95=%.3f ms\n",
                media(submit_a_present_ms), percentil(submit_a_present_ms, 0.95));
    if (o.target_fps > 0.0) {
        std::printf("pacing: objetivo=%.2f fps mediana=%.3f ms error_medio=%.3f ms dentro_2ms=%.1f%%\n",
                    o.target_fps, paced_med, paced_err, paced_within * 100.0);
    }
    if (o.input_test) {
        std::printf("entrada: enviados=%d entregados=%d calibrado=%s calib_max_dev_ms=%.3f "
                    "a_submit_medio=%.3f ms a_present_medio=%.3f ms p95=%.3f ms n=%zu\n",
                    input_enviados, input_entregados, backend.calibrated() ? "si" : "no",
                    backend.calibration_max_deviation_ns() / 1e6,
                    media(in_sub_ms), media(in_pres_ms), percentil(in_pres_ms, 0.95), in_pres_ms.size());
    }
    std::printf("RESULT_JSON {\"renderer\":\"vulkan\",\"device\":\"%s\",\"present_mode\":\"%s\","
                "\"supported_modes\":\"%s\",\"swapchain_format\":%d,\"width\":%d,\"height\":%d,"
                "\"frames\":%d,\"warmup\":%d,\"rendered_frames\":%zu,\"quit_early\":%s,"
                "\"present_timing_supported\":%s,\"present_timing_active\":%s,"
                "\"present_id2\":%s,\"display_stage\":\"%s\",\"time_domain\":\"%s\","
                "\"timing_domain_id\":%llu,\"refresh_duration_ns\":%llu,"
                "\"refresh_interval_ns\":%llu,\"refresh_hz\":%.4f,\"vrr_status\":\"%s\","
                "\"vrr_active\":%s,\"calibrated\":%s,\"calibration_max_deviation_ns\":%llu,"
                "\"target_fps\":%.3f,\"host_submit_interval_mean_ms\":%.4f,"
                "\"host_submit_interval_p95_ms\":%.4f,\"host_present_return_interval_mean_ms\":%.4f,"
                "\"host_fps\":%.4f,"
                "\"present_timing_found\":%d,\"present_timing_complete\":%d,"
                "\"present_stage_missing\":%d,"
                "\"present_intervals\":%zu,\"present_interval_mean_ms\":%.4f,"
                "\"present_interval_p50_ms\":%.4f,\"present_interval_p95_ms\":%.4f,"
                "\"present_interval_p99_ms\":%.4f,\"present_interval_min_ms\":%.4f,"
                "\"present_interval_max_ms\":%.4f,\"present_fps\":%.4f,"
                "\"submit_to_present_mean_ms\":%.4f,\"submit_to_present_p95_ms\":%.4f,"
                "\"present_interval_ratio_to_refresh\":%.4f,"
                "\"present_intervals_below_refresh\":%d,\"present_intervals_below_half_refresh\":%d,"
                "\"present_intervals_near_refresh_5pct\":%d,"
                "\"vrr_paced_interval_median_ms\":%.4f,\"vrr_paced_abs_error_mean_ms\":%.4f,"
                "\"vrr_paced_within_2ms_ratio\":%.4f,"
                "\"input_test\":%s,\"input_sent\":%d,\"input_delivered\":%d,"
                "\"input_focus_loss_frame\":%d,\"input_focus_lost\":%s,"
                "\"input_foreign_keys\":%d,"
                "\"input_to_submit_mean_ms\":%.4f,\"input_to_submit_p95_ms\":%.4f,"
                "\"input_to_present_count\":%zu,\"input_to_present_mean_ms\":%.4f,"
                "\"input_to_present_p50_ms\":%.4f,\"input_to_present_p95_ms\":%.4f,"
                "\"input_to_present_p99_ms\":%.4f,\"timing_queue_full\":%llu}\n",
                dev.c_str(), backend.present_mode_str().c_str(), modos.c_str(),
                (int)backend.swapchain_format(), (int)backend.extent().width,
                (int)backend.extent().height, o.frames, o.warmup, host.size(),
                quit_early ? "true" : "false",
                backend.present_timing_supported() ? "true" : "false",
                backend.present_timing_active() ? "true" : "false",
                backend.present_id2_enabled() ? "true" : "false",
                backend.display_stage_name(), backend.timing_domain_name(),
                (unsigned long long)backend.timing_domain_id(),
                (unsigned long long)refresh_duration, (unsigned long long)refresh_interval,
                refresh_hz, vrr, vrr_active ? "true" : "false",
                backend.calibrated() ? "true" : "false",
                (unsigned long long)backend.calibration_max_deviation_ns(),
                o.target_fps, media(sub_ms), percentil(sub_ms, 0.95), media(ret_ms), host_fps,
                timing_found, timing_complete, timing_stage_missing, pres_ms.size(),
                pres_mean, pres_p50, pres_p95, pres_p99, pres_min, pres_max,
                pres_fps, media(submit_a_present_ms), percentil(submit_a_present_ms, 0.95),
                ratio_refresh, pres_below_refresh, pres_below_half, pres_near_refresh,
                paced_med, paced_err, paced_within,
                o.input_test ? "true" : "false", input_enviados, input_entregados,
                o.input_focus_loss_frame, foco_perdido ? "true" : "false",
                teclas_ajenas,
                media(in_sub_ms), percentil(in_sub_ms, 0.95),
                in_pres_ms.size(), media(in_pres_ms), percentil(in_pres_ms, 0.50),
                percentil(in_pres_ms, 0.95), percentil(in_pres_ms, 0.99),
                (unsigned long long)backend.timing_queue_full());
    if (quit_early) return 4;
    return 0;
}
