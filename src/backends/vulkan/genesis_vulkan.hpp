// GENESIS - backend grafico Vulkan (fase 2 inicial).
//
// Ventana Win32 real + swapchain Vulkan + pipeline grafico con shaders propios.
// Usa VK_EXT_present_timing (si el driver y la superficie lo permiten) para
// obtener marcas reales de presentacion, propiedades de refresco (FRR/VRR) y
// calibrar el reloj de presentacion con QueryPerformanceCounter.
//
// No es un motor de renderizado completo: dibuja un triangulo animado y expone
// las medidas necesarias para V-Sync, VRR, presente sin sincronizacion y
// latencia de entrada. No asume que VRR o tearing esten activos.
#pragma once

#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#ifndef VK_USE_PLATFORM_WIN32_KHR
#define VK_USE_PLATFORM_WIN32_KHR
#endif
#include <vulkan/vulkan.h>

#include <algorithm>
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <map>
#include <string>
#include <vector>

namespace genesis {
namespace vk {

struct BackendOptions {
    int width = 640;
    int height = 360;
    int device_index = -1;
    std::string present_mode = "fifo";
    std::string shader_dir;
    bool topmost = true;
};

struct PresentRecord {
    bool complete = false;
    uint64_t target_time = 0;
    uint64_t time_domain_id = 0;
    uint64_t queue_end = 0;
    uint64_t dequeued = 0;
    uint64_t first_pixel_out = 0;
    uint64_t first_pixel_visible = 0;
};

inline uint64_t qpc_now() {
    LARGE_INTEGER c;
    QueryPerformanceCounter(&c);
    return (uint64_t)c.QuadPart;
}

inline uint64_t qpc_to_ns(uint64_t ticks) {
    static const uint64_t freq = []() {
        LARGE_INTEGER f;
        QueryPerformanceFrequency(&f);
        return (uint64_t)f.QuadPart;
    }();
    if (freq == 0) return 0;
    uint64_t sec = ticks / freq;
    uint64_t rem = ticks % freq;
    return sec * 1000000000ull + (rem * 1000000000ull) / freq;
}

inline const char* present_mode_name(VkPresentModeKHR m) {
    switch (m) {
        case VK_PRESENT_MODE_IMMEDIATE_KHR: return "immediate";
        case VK_PRESENT_MODE_MAILBOX_KHR: return "mailbox";
        case VK_PRESENT_MODE_FIFO_KHR: return "fifo";
        case VK_PRESENT_MODE_FIFO_RELAXED_KHR: return "fifo-relaxed";
        case VK_PRESENT_MODE_FIFO_LATEST_READY_KHR: return "fifo-latest-ready";
        default: return "unknown";
    }
}

class Backend {
public:
    explicit Backend(const BackendOptions& opt) : opt_(opt) {}
    ~Backend() { shutdown(); }
    Backend(const Backend&) = delete;
    Backend& operator=(const Backend&) = delete;

    bool init(std::string& error) {
        error.clear();
        bool dbg = getenv("GENESIS_VK_DEBUG") != nullptr;
        auto paso = [&](const char* s) { if (dbg) std::fprintf(stderr, "[vk] init: %s\n", s); };
        paso("window"); if (!create_window(error)) return false;
        paso("instance"); if (!create_instance(error)) return false;
        paso("surface"); if (!create_surface(error)) return false;
        paso("pick_device"); if (!pick_device(error)) return false;
        paso("device"); if (!create_device(error)) return false;
        paso("extensions"); if (!load_extension_functions(error)) return false;
        paso("swapchain"); if (!create_swapchain(error)) return false;
        paso("present_timing"); if (!setup_present_timing(error)) return false;
        paso("pipeline"); if (!create_pipeline(error)) return false;
        paso("frames"); if (!create_frame_resources(error)) return false;
        paso("done");
        initialized_ = true;
        return true;
    }

    void shutdown() {
        if (!initialized_ && device_ == VK_NULL_HANDLE) {
            if (hwnd_) { DestroyWindow(hwnd_); hwnd_ = nullptr; }
            return;
        }
        if (device_ != VK_NULL_HANDLE) vkDeviceWaitIdle(device_);
        for (auto& fr : frames_) {
            if (fr.acquire_sem) vkDestroySemaphore(device_, fr.acquire_sem, nullptr);
            if (fr.fence) vkDestroyFence(device_, fr.fence, nullptr);
            if (fr.cmd_pool) vkDestroyCommandPool(device_, fr.cmd_pool, nullptr);
        }
        frames_.clear();
        for (auto sem : image_semaphores_) {
            if (sem) vkDestroySemaphore(device_, sem, nullptr);
        }
        image_semaphores_.clear();
        for (auto v : image_views_) {
            if (v) vkDestroyImageView(device_, v, nullptr);
        }
        image_views_.clear();
        images_.clear();
        if (pipeline_) { vkDestroyPipeline(device_, pipeline_, nullptr); pipeline_ = VK_NULL_HANDLE; }
        if (pipeline_layout_) { vkDestroyPipelineLayout(device_, pipeline_layout_, nullptr); pipeline_layout_ = VK_NULL_HANDLE; }
        if (vert_module_) { vkDestroyShaderModule(device_, vert_module_, nullptr); vert_module_ = VK_NULL_HANDLE; }
        if (frag_module_) { vkDestroyShaderModule(device_, frag_module_, nullptr); frag_module_ = VK_NULL_HANDLE; }
        if (swapchain_) { vkDestroySwapchainKHR(device_, swapchain_, nullptr); swapchain_ = VK_NULL_HANDLE; }
        if (device_) { vkDestroyDevice(device_, nullptr); device_ = VK_NULL_HANDLE; }
        if (surface_) { vkDestroySurfaceKHR(instance_, surface_, nullptr); surface_ = VK_NULL_HANDLE; }
        if (instance_) { vkDestroyInstance(instance_, nullptr); instance_ = VK_NULL_HANDLE; }
        if (hwnd_) {
            SetWindowLongPtrW(hwnd_, GWLP_USERDATA, 0);
            DestroyWindow(hwnd_);
            hwnd_ = nullptr;
        }
        initialized_ = false;
    }

    void pump_events() {
        if (!hwnd_) return;
        MSG msg;
        while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) {
            if (msg.message == WM_QUIT) { quit_ = true; continue; }
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
    }

    bool quit_requested() const { return quit_.load(); }

    bool draw_frame(uint64_t& out_present_id, uint64_t& out_submit_qpc, uint64_t& out_return_qpc,
                    std::string& error) {
        error.clear();
        if (!initialized_ || quit_.load()) return false;
        Frame& fr = frames_[frame_index_ % frames_.size()];
        vkWaitForFences(device_, 1, &fr.fence, VK_TRUE, UINT64_MAX);
        vkResetFences(device_, 1, &fr.fence);
        vkResetCommandPool(device_, fr.cmd_pool, 0);

        uint32_t image_index = 0;
        VkResult ar = vkAcquireNextImageKHR(device_, swapchain_, UINT64_MAX,
                                            fr.acquire_sem, VK_NULL_HANDLE, &image_index);
        if (ar == VK_ERROR_OUT_OF_DATE_KHR) {
            error = "swapchain out of date (la ventana se redimensiono o cerro)";
            return false;
        }
        if (ar != VK_SUCCESS && ar != VK_SUBOPTIMAL_KHR) {
            error = "vkAcquireNextImageKHR fallo: " + std::to_string((int)ar);
            return false;
        }

        VkCommandBuffer cb = fr.cmd_buf;
        VkCommandBufferBeginInfo bi{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        bi.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
        if (vkBeginCommandBuffer(cb, &bi) != VK_SUCCESS) {
            error = "vkBeginCommandBuffer fallo";
            return false;
        }

        VkImageMemoryBarrier barrier{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};
        barrier.srcAccessMask = 0;
        barrier.dstAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT;
        barrier.oldLayout = VK_IMAGE_LAYOUT_UNDEFINED;
        barrier.newLayout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL;
        barrier.srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
        barrier.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
        barrier.image = images_[image_index];
        barrier.subresourceRange.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
        barrier.subresourceRange.baseMipLevel = 0;
        barrier.subresourceRange.levelCount = 1;
        barrier.subresourceRange.baseArrayLayer = 0;
        barrier.subresourceRange.layerCount = 1;
        vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,
                             VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT, 0,
                             0, nullptr, 0, nullptr, 1, &barrier);

        VkClearValue clear{};
        clear.color.float32[0] = 0.03f;
        clear.color.float32[1] = 0.04f;
        clear.color.float32[2] = 0.07f;
        clear.color.float32[3] = 1.0f;
        VkRenderingAttachmentInfo att{VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INFO};
        att.imageView = image_views_[image_index];
        att.imageLayout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL;
        att.loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR;
        att.storeOp = VK_ATTACHMENT_STORE_OP_STORE;
        att.clearValue = clear;
        VkRenderingInfo ri{VK_STRUCTURE_TYPE_RENDERING_INFO};
        ri.renderArea.offset = {0, 0};
        ri.renderArea.extent = extent_;
        ri.layerCount = 1;
        ri.colorAttachmentCount = 1;
        ri.pColorAttachments = &att;
        vkCmdBeginRendering(cb, &ri);
        vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, pipeline_);
        float phase = (float)(frame_count_ % 100000) * 0.05f;
        vkCmdPushConstants(cb, pipeline_layout_, VK_SHADER_STAGE_FRAGMENT_BIT, 0, sizeof(float), &phase);
        VkViewport vp{0.0f, 0.0f, (float)extent_.width, (float)extent_.height, 0.0f, 1.0f};
        VkRect2D sc{{0, 0}, extent_};
        vkCmdSetViewport(cb, 0, 1, &vp);
        vkCmdSetScissor(cb, 0, 1, &sc);
        vkCmdDraw(cb, 3, 1, 0, 0);
        vkCmdEndRendering(cb);

        barrier.srcAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT;
        barrier.dstAccessMask = 0;
        barrier.oldLayout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL;
        barrier.newLayout = VK_IMAGE_LAYOUT_PRESENT_SRC_KHR;
        vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,
                             VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, 0,
                             0, nullptr, 0, nullptr, 1, &barrier);

        if (vkEndCommandBuffer(cb) != VK_SUCCESS) {
            error = "vkEndCommandBuffer fallo";
            return false;
        }

        VkPipelineStageFlags wait_stage = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT;
        VkSubmitInfo si{VK_STRUCTURE_TYPE_SUBMIT_INFO};
        si.waitSemaphoreCount = 1;
        si.pWaitSemaphores = &fr.acquire_sem;
        si.pWaitDstStageMask = &wait_stage;
        si.commandBufferCount = 1;
        si.pCommandBuffers = &cb;
        si.signalSemaphoreCount = 1;
        si.pSignalSemaphores = &image_semaphores_[image_index];
        out_submit_qpc = qpc_now();
        VkResult sr = vkQueueSubmit(queue_, 1, &si, fr.fence);
        if (sr != VK_SUCCESS) {
            error = "vkQueueSubmit fallo: " + std::to_string((int)sr);
            return false;
        }

        uint64_t present_id = next_present_id_++;
        VkPresentInfoKHR pi{VK_STRUCTURE_TYPE_PRESENT_INFO_KHR};
        pi.waitSemaphoreCount = 1;
        pi.pWaitSemaphores = &image_semaphores_[image_index];
        pi.swapchainCount = 1;
        pi.pSwapchains = &swapchain_;
        pi.pImageIndices = &image_index;
        VkPresentId2KHR pid{VK_STRUCTURE_TYPE_PRESENT_ID_2_KHR};
        pid.swapchainCount = 1;
        pid.pPresentIds = &present_id;
        pi.pNext = (present_timing_active_ && present_id2_enabled_) ? &pid : nullptr;
        VkPresentTimingInfoEXT ti{VK_STRUCTURE_TYPE_PRESENT_TIMING_INFO_EXT};
        VkPresentTimingsInfoEXT tis{VK_STRUCTURE_TYPE_PRESENT_TIMINGS_INFO_EXT};
        if (present_timing_active_) {
            ti.flags = 0;
            ti.targetTime = 0;
            ti.timeDomainId = timing_domain_id_;
            ti.presentStageQueries = stage_queries_;
            ti.targetTimeDomainPresentStage = display_stage_;
            tis.swapchainCount = 1;
            tis.pTimingInfos = &ti;
            pid.pNext = &tis;
        }
        VkResult pr = vkQueuePresentKHR(queue_, &pi);
        if (pr == VK_ERROR_PRESENT_TIMING_QUEUE_FULL_EXT) {
            timing_queue_full_++;
            query_present_timing();
            ti.presentStageQueries = 0;
            pr = vkQueuePresentKHR(queue_, &pi);
        }
        if (pr == VK_ERROR_OUT_OF_DATE_KHR) {
            error = "swapchain out of date en present";
            return false;
        }
        if (pr != VK_SUCCESS && pr != VK_SUBOPTIMAL_KHR) {
            error = "vkQueuePresentKHR fallo: " + std::to_string((int)pr);
            return false;
        }
        out_return_qpc = qpc_now();
        out_present_id = present_id;
        frame_count_++;
        frame_index_++;
        if (present_timing_active_) {
            query_present_timing();
            if (!calib_ok_ || (frame_count_ % 60 == 0)) calibrate_clock();
        }
        return true;
    }

    void query_present_timing() {
        if (!present_timing_active_ || !pGetPastTiming_) return;
        const uint32_t cap_timings = 64;
        const uint32_t cap_stages = 4;
        VkPastPresentationTimingEXT timings[cap_timings];
        VkPresentStageTimeEXT stages[cap_timings][cap_stages];
        std::memset(stages, 0, sizeof(stages));
        for (uint32_t i = 0; i < cap_timings; ++i) {
            std::memset(&timings[i], 0, sizeof(timings[i]));
            timings[i].sType = VK_STRUCTURE_TYPE_PAST_PRESENTATION_TIMING_EXT;
            timings[i].presentStageCount = cap_stages;
            timings[i].pPresentStages = stages[i];
        }
        VkPastPresentationTimingPropertiesEXT props{VK_STRUCTURE_TYPE_PAST_PRESENTATION_TIMING_PROPERTIES_EXT};
        props.presentationTimingCount = cap_timings;
        props.pPresentationTimings = timings;
        VkPastPresentationTimingInfoEXT info{VK_STRUCTURE_TYPE_PAST_PRESENTATION_TIMING_INFO_EXT};
        info.flags = 0;
        info.swapchain = swapchain_;
        VkResult r = pGetPastTiming_(device_, &info, &props);
        if (r != VK_SUCCESS && r != VK_INCOMPLETE) return;
        for (uint32_t i = 0; i < props.presentationTimingCount; ++i) {
            VkPastPresentationTimingEXT& t = timings[i];
            PresentRecord& rec = timing_records_[t.presentId];
            rec.complete = t.reportComplete == VK_TRUE;
            rec.target_time = t.targetTime;
            rec.time_domain_id = t.timeDomainId;
            for (uint32_t j = 0; j < t.presentStageCount; ++j) {
                const VkPresentStageTimeEXT& st = t.pPresentStages[j];
                if (st.stage == VK_PRESENT_STAGE_QUEUE_OPERATIONS_END_BIT_EXT) rec.queue_end = st.time;
                else if (st.stage == VK_PRESENT_STAGE_REQUEST_DEQUEUED_BIT_EXT) rec.dequeued = st.time;
                else if (st.stage == VK_PRESENT_STAGE_IMAGE_FIRST_PIXEL_OUT_BIT_EXT) rec.first_pixel_out = st.time;
                else if (st.stage == VK_PRESENT_STAGE_IMAGE_FIRST_PIXEL_VISIBLE_BIT_EXT) rec.first_pixel_visible = st.time;
            }
        }
        if (props.timingPropertiesCounter != timing_props_counter_) query_timing_properties();
        if (props.timeDomainsCounter != time_domains_counter_) {
            VkTimeDomainKHR old_type = timing_domain_type_;
            uint64_t old_id = timing_domain_id_;
            query_time_domains();
            if (old_id != timing_domain_id_ || old_type != timing_domain_type_) {
                calib_ok_ = false;
                calibrate_clock();
            }
        }
    }

    void drain_present_timing(int timeout_ms) {
        if (!present_timing_active_) return;
        const uint64_t start = qpc_now();
        const uint64_t limit = (uint64_t)timeout_ms * ([]() {
            LARGE_INTEGER f; QueryPerformanceFrequency(&f); return (uint64_t)f.QuadPart;
        }()) / 1000ull;
        // Las ultimas presentaciones suelen tardar uno o dos frames en informar.
        while (qpc_now() - start < limit) {
            query_present_timing();
            Sleep(1);
        }
        query_present_timing();
        query_timing_properties();
        calibrate_clock();
    }

    bool calibrate_clock() {
        if (!present_timing_active_ || !pGetCalibrated_) { calib_ok_ = false; return false; }
        VkSwapchainCalibratedTimestampInfoEXT sw{VK_STRUCTURE_TYPE_SWAPCHAIN_CALIBRATED_TIMESTAMP_INFO_EXT};
        sw.swapchain = swapchain_;
        sw.presentStage = (timing_domain_type_ == VK_TIME_DOMAIN_PRESENT_STAGE_LOCAL_EXT)
                              ? display_stage_ : 0;
        sw.timeDomainId = timing_domain_id_;
        VkCalibratedTimestampInfoKHR infos[2];
        std::memset(infos, 0, sizeof(infos));
        infos[0].sType = VK_STRUCTURE_TYPE_CALIBRATED_TIMESTAMP_INFO_KHR;
        infos[0].timeDomain = timing_domain_type_;
        infos[0].pNext = &sw;
        infos[1].sType = VK_STRUCTURE_TYPE_CALIBRATED_TIMESTAMP_INFO_KHR;
        infos[1].timeDomain = VK_TIME_DOMAIN_QUERY_PERFORMANCE_COUNTER_KHR;
        uint64_t ts[2] = {0, 0};
        uint64_t max_dev = 0;
        VkResult r = pGetCalibrated_(device_, 2, infos, ts, &max_dev);
        if (getenv("GENESIS_VK_DEBUG"))
            std::fprintf(stderr, "[vk] calibrate r=%d ts0=%llu ts1=%llu maxdev=%llu\n",
                         (int)r, (unsigned long long)ts[0], (unsigned long long)ts[1],
                         (unsigned long long)max_dev);
        if (r != VK_SUCCESS) { calib_ok_ = false; return false; }
        uint64_t qpc_ns = qpc_to_ns(ts[1]);
        calib_offset_ns_ = (int64_t)qpc_ns - (int64_t)ts[0];
        calib_max_dev_ns_ = max_dev;
        calib_ok_ = true;
        return true;
    }

    void query_timing_properties() {
        if (!present_timing_active_ || !pGetTimingProps_) return;
        VkSwapchainTimingPropertiesEXT tp{VK_STRUCTURE_TYPE_SWAPCHAIN_TIMING_PROPERTIES_EXT};
        uint64_t counter = 0;
        VkResult r = pGetTimingProps_(device_, swapchain_, &tp, &counter);
        if (r == VK_SUCCESS) {
            refresh_duration_ns_ = tp.refreshDuration;
            refresh_interval_ns_ = tp.refreshInterval;
            timing_props_counter_ = counter;
        }
    }

    bool swapchain_ns_to_qpc_ns(uint64_t swap_ns, uint64_t& qpc_ns) const {
        if (!calib_ok_) return false;
        qpc_ns = (uint64_t)((int64_t)swap_ns + calib_offset_ns_);
        return true;
    }

    bool stage_time(const PresentRecord& rec, uint64_t& out_ns) const {
        // Usar solo la etapa elegida: mezclar queue_end (otra etapa/dominio)
        // con first_pixel_out produce saltos de tiempo falsos.
        if (display_stage_ == VK_PRESENT_STAGE_IMAGE_FIRST_PIXEL_VISIBLE_BIT_EXT) {
            if (!rec.first_pixel_visible) return false;
            out_ns = rec.first_pixel_visible; return true;
        }
        if (display_stage_ == VK_PRESENT_STAGE_IMAGE_FIRST_PIXEL_OUT_BIT_EXT) {
            if (!rec.first_pixel_out) return false;
            out_ns = rec.first_pixel_out; return true;
        }
        if (display_stage_ == VK_PRESENT_STAGE_REQUEST_DEQUEUED_BIT_EXT) {
            if (!rec.dequeued) return false;
            out_ns = rec.dequeued; return true;
        }
        if (!rec.queue_end) return false;
        out_ns = rec.queue_end; return true;
    }

    void enable_input_test_mode() {
        input_test_mode_ = true;
        input_test_focus_.store(true);
    }

    void drop_input_focus_for_test() {
        if (input_test_mode_) input_test_focus_.store(false);
    }

    bool has_input_focus() const {
        if (input_test_mode_) return input_test_focus_.load();
        return hwnd_ && GetForegroundWindow() == hwnd_ && GetFocus() == hwnd_;
    }

    void focus_for_input() {
        if (!hwnd_ || has_input_focus()) return;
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
        if (IsIconic(hwnd_)) ShowWindow(hwnd_, SW_RESTORE);
        ShowWindow(hwnd_, SW_SHOW);
        BringWindowToTop(hwnd_);
        SetForegroundWindow(hwnd_);
        SetFocus(hwnd_);
        if (!has_input_focus() && switch_to) {
            switch_to(hwnd_, TRUE);
            SetFocus(hwnd_);
        }
        if (adjunto) AttachThreadInput(cur_tid, fg_tid, FALSE);
    }

    bool wait_for_input_focus(int timeout_ms) {
        if (!hwnd_) return false;
        if (input_test_mode_) {
            pump_events();
            return has_input_focus();
        }
        const uint64_t limit = GetTickCount64() + (uint64_t)(timeout_ms > 0 ? timeout_ms : 0);
        for (;;) {
            pump_events();
            if (has_input_focus()) return true;
            if (GetTickCount64() >= limit) return false;
            focus_for_input();
            Sleep(1);
        }
    }

    bool send_synthetic_key(uint64_t& inject_qpc) {
        if (!has_input_focus()) return false;
        inject_qpc = qpc_now();
        if (input_test_mode_) {
            if (!PostMessageW(hwnd_, WM_KEYDOWN, VK_F13, 0)) return false;
            PostMessageW(hwnd_, WM_KEYUP, VK_F13, 0);
            return true;
        }
        INPUT in[2];
        std::memset(in, 0, sizeof(in));
        in[0].type = INPUT_KEYBOARD;
        in[0].ki.wVk = VK_F13;
        in[0].ki.wScan = (WORD)MapVirtualKeyW(VK_F13, MAPVK_VK_TO_VSC);
        in[1] = in[0];
        in[1].ki.dwFlags = KEYEVENTF_KEYUP;
        UINT sent = SendInput(2, in, sizeof(INPUT));
        return sent == 2;
    }

    HWND hwnd() const { return hwnd_; }
    const std::string& device_name() const { return device_name_; }
    const std::string& error_detail() const { return detail_; }
    const std::string& present_mode_str() const { return present_mode_str_; }
    bool present_timing_supported() const { return present_timing_supported_; }
    bool present_timing_active() const { return present_timing_active_; }
    bool present_id2_enabled() const { return present_id2_enabled_; }
    bool calibrated() const { return calib_ok_; }
    uint64_t calibration_max_deviation_ns() const { return calib_max_dev_ns_; }
    uint64_t refresh_duration_ns() const { return refresh_duration_ns_; }
    uint64_t refresh_interval_ns() const { return refresh_interval_ns_; }
    VkPresentStageFlagsEXT display_stage() const { return display_stage_; }
    const char* display_stage_name() const {
        if (display_stage_ == VK_PRESENT_STAGE_IMAGE_FIRST_PIXEL_VISIBLE_BIT_EXT) return "image_first_pixel_visible";
        if (display_stage_ == VK_PRESENT_STAGE_IMAGE_FIRST_PIXEL_OUT_BIT_EXT) return "image_first_pixel_out";
        if (display_stage_ == VK_PRESENT_STAGE_REQUEST_DEQUEUED_BIT_EXT) return "request_dequeued";
        if (display_stage_ == VK_PRESENT_STAGE_QUEUE_OPERATIONS_END_BIT_EXT) return "queue_operations_end";
        return "none";
    }
    const char* timing_domain_name() const {
        if (timing_domain_type_ == VK_TIME_DOMAIN_SWAPCHAIN_LOCAL_EXT) return "swapchain_local";
        if (timing_domain_type_ == VK_TIME_DOMAIN_PRESENT_STAGE_LOCAL_EXT) return "present_stage_local";
        if (timing_domain_type_ == VK_TIME_DOMAIN_DEVICE_KHR) return "device";
        if (timing_domain_type_ == VK_TIME_DOMAIN_QUERY_PERFORMANCE_COUNTER_KHR) return "qpc";
        return "none";
    }
    uint64_t timing_domain_id() const { return timing_domain_id_; }
    const std::vector<std::string>& supported_present_modes() const { return supported_modes_str_; }
    const std::map<uint64_t, PresentRecord>& timing_records() const { return timing_records_; }
    uint64_t timing_queue_full() const { return timing_queue_full_; }
    uint64_t next_present_id() const { return next_present_id_; }
    uint64_t input_count() const { return input_count_.load(); }
    VkFormat swapchain_format() const { return format_; }
    VkExtent2D extent() const { return extent_; }

    static const char* vrr_status_for(uint64_t duration_ns, uint64_t interval_ns) {
        if (duration_ns == 0 && interval_ns == 0) return "unknown";
        if (interval_ns == UINT64_MAX) return "vrr_active";
        if (duration_ns == 0 || interval_ns == 0) return "unknown";
        if (duration_ns == interval_ns) return "fixed_refresh";
        return "adaptive_interval";
    }

private:
    struct Frame {
        VkCommandPool cmd_pool = VK_NULL_HANDLE;
        VkCommandBuffer cmd_buf = VK_NULL_HANDLE;
        VkSemaphore acquire_sem = VK_NULL_HANDLE;
        VkFence fence = VK_NULL_HANDLE;
    };

    static LRESULT CALLBACK wnd_proc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
        Backend* self = nullptr;
        if (msg == WM_NCCREATE) {
            CREATESTRUCTW* cs = reinterpret_cast<CREATESTRUCTW*>(lp);
            self = reinterpret_cast<Backend*>(cs->lpCreateParams);
            SetWindowLongPtrW(hwnd, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(self));
        } else {
            self = reinterpret_cast<Backend*>(GetWindowLongPtrW(hwnd, GWLP_USERDATA));
        }
        if (self) {
            if (msg == WM_CLOSE) {
                self->quit_.store(true);
                return 0;
            }
            if (msg == WM_KEYDOWN && wp == VK_F13) {
                self->input_count_.fetch_add(1);
            }
        }
        return DefWindowProcW(hwnd, msg, wp, lp);
    }

    bool create_window(std::string& error) {
        HINSTANCE hinst = GetModuleHandleW(nullptr);
        WNDCLASSEXW wc;
        std::memset(&wc, 0, sizeof(wc));
        wc.cbSize = sizeof(wc);
        wc.style = CS_OWNDC;
        wc.lpfnWndProc = wnd_proc;
        wc.hInstance = hinst;
        wc.hCursor = LoadCursorW(nullptr, MAKEINTRESOURCEW(32512));
        wc.hbrBackground = (HBRUSH)GetStockObject(BLACK_BRUSH);
        wc.lpszClassName = L"GenesisVulkanWindow";
        RegisterClassExW(&wc);
        DWORD style = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX;
        RECT r{0, 0, opt_.width, opt_.height};
        AdjustWindowRect(&r, style, FALSE);
        hwnd_ = CreateWindowExW(0, wc.lpszClassName, L"GENESIS Vulkan - fase 2",
                                style, CW_USEDEFAULT, CW_USEDEFAULT,
                                r.right - r.left, r.bottom - r.top,
                                nullptr, nullptr, hinst, this);
        if (!hwnd_) {
            error = "CreateWindowExW fallo";
            return false;
        }
        ShowWindow(hwnd_, SW_SHOW);
        UpdateWindow(hwnd_);
        if (opt_.topmost) {
            SetWindowPos(hwnd_, HWND_TOPMOST, 0, 0, 0, 0,
                         SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
        }
        return true;
    }

    static bool has_instance_ext(const char* name) {
        uint32_t n = 0;
        vkEnumerateInstanceExtensionProperties(nullptr, &n, nullptr);
        std::vector<VkExtensionProperties> exts(n);
        vkEnumerateInstanceExtensionProperties(nullptr, &n, exts.data());
        for (auto& e : exts) if (std::strcmp(e.extensionName, name) == 0) return true;
        return false;
    }

    bool create_instance(std::string& error) {
        std::vector<const char*> exts;
        const char* req[] = {VK_KHR_SURFACE_EXTENSION_NAME, VK_KHR_WIN32_SURFACE_EXTENSION_NAME};
        for (auto e : req) {
            if (!has_instance_ext(e)) {
                error = std::string("falta extension de instancia: ") + e;
                return false;
            }
            exts.push_back(e);
        }
        if (has_instance_ext(VK_KHR_GET_SURFACE_CAPABILITIES_2_EXTENSION_NAME))
            exts.push_back(VK_KHR_GET_SURFACE_CAPABILITIES_2_EXTENSION_NAME);
        VkApplicationInfo ai{VK_STRUCTURE_TYPE_APPLICATION_INFO};
        ai.pApplicationName = "GENESIS Vulkan backend";
        ai.applicationVersion = VK_MAKE_VERSION(0, 1, 0);
        ai.pEngineName = "GENESIS";
        ai.engineVersion = VK_MAKE_VERSION(0, 1, 0);
        ai.apiVersion = VK_API_VERSION_1_3;
        VkInstanceCreateInfo ci{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
        ci.pApplicationInfo = &ai;
        ci.enabledExtensionCount = (uint32_t)exts.size();
        ci.ppEnabledExtensionNames = exts.data();
        VkResult r = vkCreateInstance(&ci, nullptr, &instance_);
        if (r != VK_SUCCESS) {
            error = "vkCreateInstance fallo: " + std::to_string((int)r);
            return false;
        }
        return true;
    }

    bool create_surface(std::string& error) {
        VkWin32SurfaceCreateInfoKHR ci{VK_STRUCTURE_TYPE_WIN32_SURFACE_CREATE_INFO_KHR};
        ci.hinstance = GetModuleHandleW(nullptr);
        ci.hwnd = hwnd_;
        VkResult r = vkCreateWin32SurfaceKHR(instance_, &ci, nullptr, &surface_);
        if (r != VK_SUCCESS) {
            error = "vkCreateWin32SurfaceKHR fallo: " + std::to_string((int)r);
            return false;
        }
        return true;
    }

    static bool device_has_ext(VkPhysicalDevice phys, const char* name) {
        uint32_t n = 0;
        vkEnumerateDeviceExtensionProperties(phys, nullptr, &n, nullptr);
        std::vector<VkExtensionProperties> exts(n);
        vkEnumerateDeviceExtensionProperties(phys, nullptr, &n, exts.data());
        for (auto& e : exts) if (std::strcmp(e.extensionName, name) == 0) return true;
        return false;
    }

    bool pick_device(std::string& error) {
        uint32_t n = 0;
        vkEnumeratePhysicalDevices(instance_, &n, nullptr);
        std::vector<VkPhysicalDevice> devs(n);
        vkEnumeratePhysicalDevices(instance_, &n, devs.data());
        if (devs.empty()) {
            error = "no hay dispositivos Vulkan";
            return false;
        }
        for (uint32_t i = 0; i < devs.size(); ++i) {
            if (opt_.device_index >= 0 && (uint32_t)opt_.device_index != i) continue;
            VkPhysicalDeviceProperties props;
            vkGetPhysicalDeviceProperties(devs[i], &props);
            if (props.apiVersion < VK_API_VERSION_1_3) continue;
            uint32_t qn = 0;
            vkGetPhysicalDeviceQueueFamilyProperties(devs[i], &qn, nullptr);
            std::vector<VkQueueFamilyProperties> qs(qn);
            vkGetPhysicalDeviceQueueFamilyProperties(devs[i], &qn, qs.data());
            int chosen = -1;
            for (uint32_t q = 0; q < qn; ++q) {
                VkBool32 present = VK_FALSE;
                vkGetPhysicalDeviceSurfaceSupportKHR(devs[i], q, surface_, &present);
                if ((qs[q].queueFlags & VK_QUEUE_GRAPHICS_BIT) && present) { chosen = (int)q; break; }
            }
            if (chosen < 0) continue;
            if (!device_has_ext(devs[i], VK_KHR_SWAPCHAIN_EXTENSION_NAME)) continue;
            phys_ = devs[i];
            queue_family_ = (uint32_t)chosen;
            device_name_ = props.deviceName;
            has_present_timing_ext_ = device_has_ext(devs[i], VK_EXT_PRESENT_TIMING_EXTENSION_NAME) &&
                                      device_has_ext(devs[i], VK_KHR_PRESENT_ID_2_EXTENSION_NAME);
            has_dynamic_rendering_ = true;
            return true;
        }
        error = "no hay GPU Vulkan con graphics+present y swapchain";
        return false;
    }

    bool create_device(std::string& error) {
        std::vector<const char*> exts = {VK_KHR_SWAPCHAIN_EXTENSION_NAME};
        VkPhysicalDevicePresentTimingFeaturesEXT pt{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PRESENT_TIMING_FEATURES_EXT};
        VkPhysicalDevicePresentId2FeaturesKHR pid2{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PRESENT_ID_2_FEATURES_KHR};
        VkPhysicalDeviceDynamicRenderingFeatures dyn{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DYNAMIC_RENDERING_FEATURES};
        if (has_present_timing_ext_) {
            VkPhysicalDeviceFeatures2 f2{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2};
            pt.pNext = &pid2;
            pid2.pNext = &dyn;
            f2.pNext = &pt;
            vkGetPhysicalDeviceFeatures2(phys_, &f2);
            if (pt.presentTiming && pid2.presentId2 && dyn.dynamicRendering) {
                present_id2_enabled_ = true;
                present_timing_supported_ = true;
                exts.push_back(VK_EXT_PRESENT_TIMING_EXTENSION_NAME);
                exts.push_back(VK_KHR_PRESENT_ID_2_EXTENSION_NAME);
            } else {
                present_timing_supported_ = false;
                dyn.dynamicRendering = VK_TRUE;
                // Si dynamic rendering no estaba soportado no se puede continuar.
                VkPhysicalDeviceFeatures2 f2b{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2};
                f2b.pNext = &dyn;
                vkGetPhysicalDeviceFeatures2(phys_, &f2b);
                if (!dyn.dynamicRendering) {
                    error = "falta dynamic rendering (Vulkan 1.3)";
                    return false;
                }
            }
        } else {
            VkPhysicalDeviceFeatures2 f2b{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2};
            f2b.pNext = &dyn;
            vkGetPhysicalDeviceFeatures2(phys_, &f2b);
            if (!dyn.dynamicRendering) {
                error = "falta dynamic rendering (Vulkan 1.3)";
                return false;
            }
        }
        bool has_calib_khr = device_has_ext(phys_, VK_KHR_CALIBRATED_TIMESTAMPS_EXTENSION_NAME);
        bool has_calib_ext = device_has_ext(phys_, VK_EXT_CALIBRATED_TIMESTAMPS_EXTENSION_NAME);
        if (has_calib_khr) exts.push_back(VK_KHR_CALIBRATED_TIMESTAMPS_EXTENSION_NAME);
        else if (has_calib_ext) exts.push_back(VK_EXT_CALIBRATED_TIMESTAMPS_EXTENSION_NAME);

        VkPhysicalDevicePresentTimingFeaturesEXT enable_pt{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PRESENT_TIMING_FEATURES_EXT};
        VkPhysicalDevicePresentId2FeaturesKHR enable_pid2{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PRESENT_ID_2_FEATURES_KHR};
        VkPhysicalDeviceDynamicRenderingFeatures enable_dyn{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DYNAMIC_RENDERING_FEATURES};
        enable_pt.presentTiming = VK_TRUE;
        enable_pt.presentAtAbsoluteTime = pt.presentAtAbsoluteTime;
        enable_pt.presentAtRelativeTime = pt.presentAtRelativeTime;
        enable_pid2.presentId2 = VK_TRUE;
        enable_dyn.dynamicRendering = VK_TRUE;
        if (present_timing_supported_) {
            enable_pt.pNext = &enable_pid2;
            enable_pid2.pNext = &enable_dyn;
        }
        VkDeviceQueueCreateInfo qci{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};
        float prio = 1.0f;
        qci.queueFamilyIndex = queue_family_;
        qci.queueCount = 1;
        qci.pQueuePriorities = &prio;
        VkDeviceCreateInfo dci{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO};
        dci.queueCreateInfoCount = 1;
        dci.pQueueCreateInfos = &qci;
        dci.enabledExtensionCount = (uint32_t)exts.size();
        dci.ppEnabledExtensionNames = exts.data();
        if (present_timing_supported_) dci.pNext = &enable_pt;
        else dci.pNext = &enable_dyn;
        VkResult r = vkCreateDevice(phys_, &dci, nullptr, &device_);
        if (r != VK_SUCCESS) {
            error = "vkCreateDevice fallo: " + std::to_string((int)r);
            return false;
        }
        vkGetDeviceQueue(device_, queue_family_, 0, &queue_);
        return true;
    }

    bool load_extension_functions(std::string& error) {
        pGetSurfaceCaps2_ = reinterpret_cast<PFN_vkGetPhysicalDeviceSurfaceCapabilities2KHR>(
            vkGetInstanceProcAddr(instance_, "vkGetPhysicalDeviceSurfaceCapabilities2KHR"));
        pSetTimingQueue_ = reinterpret_cast<PFN_vkSetSwapchainPresentTimingQueueSizeEXT>(
            vkGetDeviceProcAddr(device_, "vkSetSwapchainPresentTimingQueueSizeEXT"));
        pGetTimingProps_ = reinterpret_cast<PFN_vkGetSwapchainTimingPropertiesEXT>(
            vkGetDeviceProcAddr(device_, "vkGetSwapchainTimingPropertiesEXT"));
        pGetTimeDomains_ = reinterpret_cast<PFN_vkGetSwapchainTimeDomainPropertiesEXT>(
            vkGetDeviceProcAddr(device_, "vkGetSwapchainTimeDomainPropertiesEXT"));
        pGetPastTiming_ = reinterpret_cast<PFN_vkGetPastPresentationTimingEXT>(
            vkGetDeviceProcAddr(device_, "vkGetPastPresentationTimingEXT"));
        pGetCalibrated_ = reinterpret_cast<PFN_vkGetCalibratedTimestampsKHR>(
            vkGetDeviceProcAddr(device_, "vkGetCalibratedTimestampsKHR"));
        if (!pGetCalibrated_) {
            pGetCalibrated_ = reinterpret_cast<PFN_vkGetCalibratedTimestampsKHR>(
                vkGetDeviceProcAddr(device_, "vkGetCalibratedTimestampsEXT"));
        }
        if (present_timing_supported_ && pGetSurfaceCaps2_) {
            VkPhysicalDeviceSurfaceInfo2KHR si{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SURFACE_INFO_2_KHR};
            si.surface = surface_;
            VkPresentTimingSurfaceCapabilitiesEXT ptc{VK_STRUCTURE_TYPE_PRESENT_TIMING_SURFACE_CAPABILITIES_EXT};
            VkSurfaceCapabilities2KHR caps{VK_STRUCTURE_TYPE_SURFACE_CAPABILITIES_2_KHR};
            caps.pNext = &ptc;
            VkResult r = pGetSurfaceCaps2_(phys_, &si, &caps);
            if (r != VK_SUCCESS || !ptc.presentTimingSupported) {
                present_timing_supported_ = false;
            } else {
                stage_queries_supported_ = ptc.presentStageQueries;
            }
        } else {
            present_timing_supported_ = false;
        }
        if (present_timing_supported_ &&
            (!pSetTimingQueue_ || !pGetTimingProps_ || !pGetTimeDomains_ || !pGetPastTiming_)) {
            present_timing_supported_ = false;
        }
        (void)error;
        return true;
    }

    VkPresentModeKHR requested_present_mode() const {
        if (opt_.present_mode == "fifo") return VK_PRESENT_MODE_FIFO_KHR;
        if (opt_.present_mode == "fifo-relaxed") return VK_PRESENT_MODE_FIFO_RELAXED_KHR;
        if (opt_.present_mode == "mailbox") return VK_PRESENT_MODE_MAILBOX_KHR;
        if (opt_.present_mode == "immediate") return VK_PRESENT_MODE_IMMEDIATE_KHR;
        if (opt_.present_mode == "fifo-latest-ready") return VK_PRESENT_MODE_FIFO_LATEST_READY_KHR;
        return VK_PRESENT_MODE_MAX_ENUM_KHR;
    }

    bool create_swapchain(std::string& error) {
        VkSurfaceCapabilitiesKHR caps;
        VkResult r = vkGetPhysicalDeviceSurfaceCapabilitiesKHR(phys_, surface_, &caps);
        if (r != VK_SUCCESS) { error = "surface capabilities fallo"; return false; }
        uint32_t fn = 0;
        vkGetPhysicalDeviceSurfaceFormatsKHR(phys_, surface_, &fn, nullptr);
        std::vector<VkSurfaceFormatKHR> formats(fn);
        vkGetPhysicalDeviceSurfaceFormatsKHR(phys_, surface_, &fn, formats.data());
        if (formats.empty()) { error = "sin formatos de superficie"; return false; }
        VkSurfaceFormatKHR sf = formats[0];
        for (auto& f : formats) {
            if ((f.format == VK_FORMAT_B8G8R8A8_UNORM || f.format == VK_FORMAT_B8G8R8A8_SRGB) &&
                f.colorSpace == VK_COLOR_SPACE_SRGB_NONLINEAR_KHR) { sf = f; break; }
        }
        format_ = sf.format;
        uint32_t pn = 0;
        vkGetPhysicalDeviceSurfacePresentModesKHR(phys_, surface_, &pn, nullptr);
        std::vector<VkPresentModeKHR> modes(pn);
        vkGetPhysicalDeviceSurfacePresentModesKHR(phys_, surface_, &pn, modes.data());
        supported_modes_str_.clear();
        for (auto m : modes) supported_modes_str_.push_back(present_mode_name(m));
        VkPresentModeKHR want = requested_present_mode();
        bool found = false;
        for (auto m : modes) if (m == want) { found = true; break; }
        if (!found) {
            std::string list;
            for (auto& s : supported_modes_str_) { if (!list.empty()) list += ","; list += s; }
            error = "modo de presentacion no soportado: " + opt_.present_mode + " (disponibles: " + list + ")";
            return false;
        }
        present_mode_ = want;
        present_mode_str_ = present_mode_name(want);
        extent_ = caps.currentExtent;
        if (extent_.width == 0xFFFFFFFF || extent_.height == 0xFFFFFFFF) {
            extent_.width = (uint32_t)opt_.width;
            extent_.height = (uint32_t)opt_.height;
        }
        uint32_t image_count = std::max<uint32_t>(caps.minImageCount, 3);
        if (caps.maxImageCount > 0 && image_count > caps.maxImageCount) image_count = caps.maxImageCount;
        VkCompositeAlphaFlagBitsKHR composite = VK_COMPOSITE_ALPHA_OPAQUE_BIT_KHR;
        if (!(caps.supportedCompositeAlpha & composite)) {
            if (caps.supportedCompositeAlpha & VK_COMPOSITE_ALPHA_PRE_MULTIPLIED_BIT_KHR)
                composite = VK_COMPOSITE_ALPHA_PRE_MULTIPLIED_BIT_KHR;
            else if (caps.supportedCompositeAlpha & VK_COMPOSITE_ALPHA_POST_MULTIPLIED_BIT_KHR)
                composite = VK_COMPOSITE_ALPHA_POST_MULTIPLIED_BIT_KHR;
            else composite = (VkCompositeAlphaFlagBitsKHR)(caps.supportedCompositeAlpha & -caps.supportedCompositeAlpha);
        }
        VkSwapchainCreateInfoKHR ci{VK_STRUCTURE_TYPE_SWAPCHAIN_CREATE_INFO_KHR};
        ci.flags = 0;
        if (present_timing_supported_) {
            ci.flags |= VK_SWAPCHAIN_CREATE_PRESENT_TIMING_BIT_EXT;
            if (present_id2_enabled_) ci.flags |= VK_SWAPCHAIN_CREATE_PRESENT_ID_2_BIT_KHR;
        }
        ci.surface = surface_;
        ci.minImageCount = image_count;
        ci.imageFormat = sf.format;
        ci.imageColorSpace = sf.colorSpace;
        ci.imageExtent = extent_;
        ci.imageArrayLayers = 1;
        ci.imageUsage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT;
        ci.imageSharingMode = VK_SHARING_MODE_EXCLUSIVE;
        ci.queueFamilyIndexCount = 0;
        ci.pQueueFamilyIndices = nullptr;
        ci.preTransform = caps.currentTransform;
        ci.compositeAlpha = composite;
        ci.presentMode = present_mode_;
        ci.clipped = VK_TRUE;
        ci.oldSwapchain = VK_NULL_HANDLE;
        r = vkCreateSwapchainKHR(device_, &ci, nullptr, &swapchain_);
        if (r != VK_SUCCESS && present_timing_supported_) {
            // Si el driver rechaza las banderas de timing, reintenta sin ellas
            // y deja claro que no hay marcas reales de presentacion.
            present_timing_supported_ = false;
            present_timing_active_ = false;
            ci.flags = 0;
            r = vkCreateSwapchainKHR(device_, &ci, nullptr, &swapchain_);
        }
        if (r != VK_SUCCESS) {
            error = "vkCreateSwapchainKHR fallo: " + std::to_string((int)r);
            return false;
        }
        uint32_t n = 0;
        vkGetSwapchainImagesKHR(device_, swapchain_, &n, nullptr);
        images_.resize(n);
        vkGetSwapchainImagesKHR(device_, swapchain_, &n, images_.data());
        image_views_.resize(n, VK_NULL_HANDLE);
        image_semaphores_.resize(n, VK_NULL_HANDLE);
        for (uint32_t i = 0; i < n; ++i) {
            VkImageViewCreateInfo vi{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};
            vi.image = images_[i];
            vi.viewType = VK_IMAGE_VIEW_TYPE_2D;
            vi.format = sf.format;
            vi.components.r = VK_COMPONENT_SWIZZLE_IDENTITY;
            vi.components.g = VK_COMPONENT_SWIZZLE_IDENTITY;
            vi.components.b = VK_COMPONENT_SWIZZLE_IDENTITY;
            vi.components.a = VK_COMPONENT_SWIZZLE_IDENTITY;
            vi.subresourceRange.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
            vi.subresourceRange.baseMipLevel = 0;
            vi.subresourceRange.levelCount = 1;
            vi.subresourceRange.baseArrayLayer = 0;
            vi.subresourceRange.layerCount = 1;
            r = vkCreateImageView(device_, &vi, nullptr, &image_views_[i]);
            if (r != VK_SUCCESS) { error = "vkCreateImageView fallo"; return false; }
            VkSemaphoreCreateInfo sci{VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO};
            r = vkCreateSemaphore(device_, &sci, nullptr, &image_semaphores_[i]);
            if (r != VK_SUCCESS) { error = "vkCreateSemaphore fallo"; return false; }
        }
        return true;
    }

    void query_time_domains() {
        if (!pGetTimeDomains_) return;
        bool dbg = getenv("GENESIS_VK_DEBUG") != nullptr;
        VkSwapchainTimeDomainPropertiesEXT td{VK_STRUCTURE_TYPE_SWAPCHAIN_TIME_DOMAIN_PROPERTIES_EXT};
        uint64_t counter = 0;
        VkResult r1 = pGetTimeDomains_(device_, swapchain_, &td, &counter);
        if (dbg) std::fprintf(stderr, "[vk] time_domains count r=%d count=%u counter=%llu\n",
                              (int)r1, td.timeDomainCount, (unsigned long long)counter);
        if (r1 != VK_SUCCESS) return;
        uint32_t count = td.timeDomainCount;
        if (count == 0) return;
        std::vector<VkTimeDomainKHR> domains(count);
        std::vector<uint64_t> ids(count);
        td.pTimeDomains = domains.data();
        td.pTimeDomainIds = ids.data();
        VkResult r2 = pGetTimeDomains_(device_, swapchain_, &td, &counter);
        if (dbg) {
            std::fprintf(stderr, "[vk] time_domains fill r=%d count=%u\n", (int)r2, td.timeDomainCount);
            for (uint32_t k = 0; k < td.timeDomainCount && k < count; ++k)
                std::fprintf(stderr, "[vk]   domain[%u]=%d id=%llu\n", k, (int)domains[k],
                             (unsigned long long)ids[k]);
        }
        if (r2 != VK_SUCCESS) return;
        time_domains_counter_ = counter;
        timing_domain_type_ = VK_TIME_DOMAIN_MAX_ENUM_KHR;
        timing_domain_id_ = 0;
        for (uint32_t i = 0; i < count; ++i) {
            if (domains[i] == VK_TIME_DOMAIN_SWAPCHAIN_LOCAL_EXT) {
                timing_domain_type_ = domains[i];
                timing_domain_id_ = ids[i];
                break;
            }
            if (domains[i] == VK_TIME_DOMAIN_PRESENT_STAGE_LOCAL_EXT &&
                timing_domain_type_ == VK_TIME_DOMAIN_MAX_ENUM_KHR) {
                timing_domain_type_ = domains[i];
                timing_domain_id_ = ids[i];
            }
        }
    }

    bool setup_present_timing(std::string& error) {
        (void)error;
        if (!present_timing_supported_) return true;
        present_timing_active_ = false;
        VkResult r = pSetTimingQueue_(device_, swapchain_, 128);
        if (r != VK_SUCCESS) {
            if (getenv("GENESIS_VK_DEBUG")) std::fprintf(stderr, "[vk] set queue fallo r=%d\n", (int)r);
            present_timing_active_ = false;
            return true;
        }
        display_stage_ = 0;
        if (stage_queries_supported_ & VK_PRESENT_STAGE_IMAGE_FIRST_PIXEL_VISIBLE_BIT_EXT)
            display_stage_ = VK_PRESENT_STAGE_IMAGE_FIRST_PIXEL_VISIBLE_BIT_EXT;
        else if (stage_queries_supported_ & VK_PRESENT_STAGE_IMAGE_FIRST_PIXEL_OUT_BIT_EXT)
            display_stage_ = VK_PRESENT_STAGE_IMAGE_FIRST_PIXEL_OUT_BIT_EXT;
        else if (stage_queries_supported_ & VK_PRESENT_STAGE_REQUEST_DEQUEUED_BIT_EXT)
            display_stage_ = VK_PRESENT_STAGE_REQUEST_DEQUEUED_BIT_EXT;
        else display_stage_ = VK_PRESENT_STAGE_QUEUE_OPERATIONS_END_BIT_EXT;
        stage_queries_ = display_stage_ |
                         (stage_queries_supported_ & VK_PRESENT_STAGE_QUEUE_OPERATIONS_END_BIT_EXT) |
                         (stage_queries_supported_ & VK_PRESENT_STAGE_REQUEST_DEQUEUED_BIT_EXT);
        timing_domain_type_ = VK_TIME_DOMAIN_MAX_ENUM_KHR;
        timing_domain_id_ = 0;
        query_time_domains();
        if (timing_domain_type_ == VK_TIME_DOMAIN_MAX_ENUM_KHR) {
            present_timing_active_ = false;
            return true;
        }
        present_timing_active_ = true;
        query_timing_properties();
        calibrate_clock();
        return true;
    }

    static std::vector<char> read_file(const std::string& path, bool& ok) {
        ok = false;
        std::FILE* f = std::fopen(path.c_str(), "rb");
        if (!f) return {};
        if (std::fseek(f, 0, SEEK_END) != 0) { std::fclose(f); return {}; }
        long sz = std::ftell(f);
        if (sz < 0) { std::fclose(f); return {}; }
        std::rewind(f);
        std::vector<char> data((size_t)sz);
        size_t leido = sz > 0 ? std::fread(data.data(), 1, (size_t)sz, f) : 0;
        std::fclose(f);
        if (leido != (size_t)sz) return {};
        ok = true;
        return data;
    }

    bool create_pipeline(std::string& error) {
        if (getenv("GENESIS_VK_DEBUG")) std::fprintf(stderr, "[vk] create_pipeline begin opt=%s\n", opt_.shader_dir.c_str());
        std::string base = opt_.shader_dir.empty() ? "." : opt_.shader_dir;
        std::string vpath = base + "/triangle.vert.spv";
        std::string fpath = base + "/triangle.frag.spv";
        bool dbg = getenv("GENESIS_VK_DEBUG") != nullptr;
        bool okv = false, okf = false;
        std::vector<char> vcode = read_file(vpath, okv);
        std::vector<char> fcode = read_file(fpath, okf);
        if (dbg) std::fprintf(stderr, "[vk] shaders v=%s(%zu) f=%s(%zu)\n", vpath.c_str(), vcode.size(), fpath.c_str(), fcode.size());
        if (!okv || !okf) {
            error = "no puedo leer shaders en " + base;
            return false;
        }
        VkShaderModuleCreateInfo vci{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
        vci.codeSize = vcode.size();
        vci.pCode = reinterpret_cast<const uint32_t*>(vcode.data());
        if (dbg) std::fprintf(stderr, "[vk] crear vert module\n");
        VkResult r = vkCreateShaderModule(device_, &vci, nullptr, &vert_module_);
        if (dbg) std::fprintf(stderr, "[vk] vert r=%d\n", (int)r);
        if (r != VK_SUCCESS) { error = "shader vert fallo"; return false; }
        VkShaderModuleCreateInfo fci{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
        fci.codeSize = fcode.size();
        fci.pCode = reinterpret_cast<const uint32_t*>(fcode.data());
        if (dbg) std::fprintf(stderr, "[vk] crear frag module\n");
        r = vkCreateShaderModule(device_, &fci, nullptr, &frag_module_);
        if (dbg) std::fprintf(stderr, "[vk] frag r=%d\n", (int)r);
        if (r != VK_SUCCESS) { error = "shader frag fallo"; return false; }
        if (dbg) std::fprintf(stderr, "[vk] layout\n");

        VkPushConstantRange pcr{};
        pcr.stageFlags = VK_SHADER_STAGE_FRAGMENT_BIT;
        pcr.offset = 0;
        pcr.size = sizeof(float);
        VkPipelineLayoutCreateInfo plci{VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
        plci.pushConstantRangeCount = 1;
        plci.pPushConstantRanges = &pcr;
        r = vkCreatePipelineLayout(device_, &plci, nullptr, &pipeline_layout_);
        if (r != VK_SUCCESS) { error = "pipeline layout fallo"; return false; }

        VkPipelineShaderStageCreateInfo stages[2];
        std::memset(stages, 0, sizeof(stages));
        stages[0].sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
        stages[0].stage = VK_SHADER_STAGE_VERTEX_BIT;
        stages[0].module = vert_module_;
        stages[0].pName = "main";
        stages[1].sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
        stages[1].stage = VK_SHADER_STAGE_FRAGMENT_BIT;
        stages[1].module = frag_module_;
        stages[1].pName = "main";
        VkPipelineVertexInputStateCreateInfo vi{VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO};
        VkPipelineInputAssemblyStateCreateInfo ia{VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO};
        ia.topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST;
        VkViewport vp{0.0f, 0.0f, (float)extent_.width, (float)extent_.height, 0.0f, 1.0f};
        VkRect2D sc{{0, 0}, extent_};
        VkPipelineViewportStateCreateInfo vps{VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO};
        vps.viewportCount = 1;
        vps.pViewports = &vp;
        vps.scissorCount = 1;
        vps.pScissors = &sc;
        VkPipelineRasterizationStateCreateInfo rs{VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO};
        rs.polygonMode = VK_POLYGON_MODE_FILL;
        rs.cullMode = VK_CULL_MODE_NONE;
        rs.frontFace = VK_FRONT_FACE_COUNTER_CLOCKWISE;
        rs.lineWidth = 1.0f;
        VkPipelineMultisampleStateCreateInfo ms{VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO};
        ms.rasterizationSamples = VK_SAMPLE_COUNT_1_BIT;
        VkPipelineColorBlendAttachmentState cba{};
        cba.colorWriteMask = VK_COLOR_COMPONENT_R_BIT | VK_COLOR_COMPONENT_G_BIT |
                             VK_COLOR_COMPONENT_B_BIT | VK_COLOR_COMPONENT_A_BIT;
        VkPipelineColorBlendStateCreateInfo cbs{VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO};
        cbs.attachmentCount = 1;
        cbs.pAttachments = &cba;
        VkPipelineRenderingCreateInfo ri{VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO};
        ri.colorAttachmentCount = 1;
        ri.pColorAttachmentFormats = &format_;
        VkGraphicsPipelineCreateInfo gp{VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO};
        gp.pNext = &ri;
        gp.stageCount = 2;
        gp.pStages = stages;
        gp.pVertexInputState = &vi;
        gp.pInputAssemblyState = &ia;
        gp.pViewportState = &vps;
        gp.pRasterizationState = &rs;
        gp.pMultisampleState = &ms;
        gp.pColorBlendState = &cbs;
        gp.layout = pipeline_layout_;
        if (dbg) std::fprintf(stderr, "[vk] crear graphics pipeline\n");
        r = vkCreateGraphicsPipelines(device_, VK_NULL_HANDLE, 1, &gp, nullptr, &pipeline_);
        if (dbg) std::fprintf(stderr, "[vk] pipeline r=%d\n", (int)r);
        if (r != VK_SUCCESS) { error = "vkCreateGraphicsPipelines fallo"; return false; }
        return true;
    }

    bool create_frame_resources(std::string& error) {
        const size_t count = 2;
        frames_.resize(count);
        for (size_t i = 0; i < count; ++i) {
            Frame& fr = frames_[i];
            VkCommandPoolCreateInfo cpi{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO};
            cpi.flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT;
            cpi.queueFamilyIndex = queue_family_;
            VkResult r = vkCreateCommandPool(device_, &cpi, nullptr, &fr.cmd_pool);
            if (r != VK_SUCCESS) { error = "command pool fallo"; return false; }
            VkCommandBufferAllocateInfo cbi{VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO};
            cbi.commandPool = fr.cmd_pool;
            cbi.level = VK_COMMAND_BUFFER_LEVEL_PRIMARY;
            cbi.commandBufferCount = 1;
            r = vkAllocateCommandBuffers(device_, &cbi, &fr.cmd_buf);
            if (r != VK_SUCCESS) { error = "command buffer fallo"; return false; }
            VkFenceCreateInfo fci{VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
            fci.flags = VK_FENCE_CREATE_SIGNALED_BIT;
            r = vkCreateFence(device_, &fci, nullptr, &fr.fence);
            if (r != VK_SUCCESS) { error = "fence fallo"; return false; }
            VkSemaphoreCreateInfo sci{VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO};
            r = vkCreateSemaphore(device_, &sci, nullptr, &fr.acquire_sem);
            if (r != VK_SUCCESS) { error = "semaphore fallo"; return false; }
        }
        return true;
    }

    BackendOptions opt_;
    HWND hwnd_ = nullptr;
    VkInstance instance_ = VK_NULL_HANDLE;
    VkSurfaceKHR surface_ = VK_NULL_HANDLE;
    VkPhysicalDevice phys_ = VK_NULL_HANDLE;
    VkDevice device_ = VK_NULL_HANDLE;
    VkQueue queue_ = VK_NULL_HANDLE;
    uint32_t queue_family_ = 0;
    VkSwapchainKHR swapchain_ = VK_NULL_HANDLE;
    VkFormat format_ = VK_FORMAT_UNDEFINED;
    VkExtent2D extent_{0, 0};
    VkPresentModeKHR present_mode_ = VK_PRESENT_MODE_FIFO_KHR;
    std::string present_mode_str_ = "fifo";
    std::string device_name_;
    std::string detail_;
    std::vector<std::string> supported_modes_str_;
    std::vector<VkImage> images_;
    std::vector<VkImageView> image_views_;
    std::vector<VkSemaphore> image_semaphores_;
    std::vector<Frame> frames_;
    VkShaderModule vert_module_ = VK_NULL_HANDLE;
    VkShaderModule frag_module_ = VK_NULL_HANDLE;
    VkPipelineLayout pipeline_layout_ = VK_NULL_HANDLE;
    VkPipeline pipeline_ = VK_NULL_HANDLE;

    PFN_vkGetPhysicalDeviceSurfaceCapabilities2KHR pGetSurfaceCaps2_ = nullptr;
    PFN_vkSetSwapchainPresentTimingQueueSizeEXT pSetTimingQueue_ = nullptr;
    PFN_vkGetSwapchainTimingPropertiesEXT pGetTimingProps_ = nullptr;
    PFN_vkGetSwapchainTimeDomainPropertiesEXT pGetTimeDomains_ = nullptr;
    PFN_vkGetPastPresentationTimingEXT pGetPastTiming_ = nullptr;
    PFN_vkGetCalibratedTimestampsKHR pGetCalibrated_ = nullptr;

    bool initialized_ = false;
    bool has_present_timing_ext_ = false;
    bool has_dynamic_rendering_ = false;
    bool present_timing_supported_ = false;
    bool present_timing_active_ = false;
    bool present_id2_enabled_ = false;
    VkPresentStageFlagsEXT stage_queries_supported_ = 0;
    VkPresentStageFlagsEXT stage_queries_ = 0;
    VkPresentStageFlagsEXT display_stage_ = 0;
    VkTimeDomainKHR timing_domain_type_ = VK_TIME_DOMAIN_MAX_ENUM_KHR;
    uint64_t timing_domain_id_ = 0;
    uint64_t timing_props_counter_ = 0;
    uint64_t time_domains_counter_ = 0;
    uint64_t refresh_duration_ns_ = 0;
    uint64_t refresh_interval_ns_ = 0;
    uint64_t next_present_id_ = 1;
    uint64_t frame_count_ = 0;
    size_t frame_index_ = 0;
    uint64_t timing_queue_full_ = 0;
    std::map<uint64_t, PresentRecord> timing_records_;
    bool calib_ok_ = false;
    int64_t calib_offset_ns_ = 0;
    uint64_t calib_max_dev_ns_ = 0;
    std::atomic<bool> quit_{false};
    std::atomic<uint64_t> input_count_{0};
    bool input_test_mode_ = false;
    std::atomic<bool> input_test_focus_{false};
};

} // namespace vk
} // namespace genesis
