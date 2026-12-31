# -*- coding: utf-8 -*-
# GENESIS - backend Vulkan compute (v0): gpu(cuda) for simple -> GLSL -> SPIR-V -> host C++
import os, re, shutil, subprocess, sys, tempfile
_SRC = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)
from gen_entorno import gxx_path, entorno_con  # noqa: E402

SHADER = '''#version 450
layout(local_size_x = 64) in;
layout(set=0, binding=0) buffer A { float a[]; };
layout(set=0, binding=1) buffer B { float b[]; };
layout(set=0, binding=2) buffer C { float c[]; };
void main() {
    uint i = gl_GlobalInvocationID.x;
    if (i < a.length()) c[i] = a[i] @OP@ b[i];
}
'''

HOST = r'''#include <vulkan/vulkan.h>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include <windows.h>

static uint32_t tipo_mem(VkPhysicalDevice pd, uint32_t bits, VkMemoryPropertyFlags props) {
    VkPhysicalDeviceMemoryProperties mp; vkGetPhysicalDeviceMemoryProperties(pd, &mp);
    for (uint32_t i = 0; i < mp.memoryTypeCount; i++)
        if ((bits & (1u << i)) && (mp.memoryTypes[i].propertyFlags & props) == props) return i;
    return 0;
}
int main(int argc, char** argv) {
    const uint32_t N = @N@;
    size_t bytes = (size_t)N * 4;
    FILE* f = fopen(argv[1], "rb");
    if (!f) { printf("no spv\n"); return 1; }
    fseek(f, 0, SEEK_END); long sz = ftell(f); fseek(f, 0, SEEK_SET);
    std::vector<char> spv(sz); fread(spv.data(), 1, sz, f); fclose(f);

    VkApplicationInfo ai{VK_STRUCTURE_TYPE_APPLICATION_INFO}; ai.apiVersion = VK_API_VERSION_1_0;
    VkInstanceCreateInfo ici{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO}; ici.pApplicationInfo = &ai;
    VkInstance inst; vkCreateInstance(&ici, 0, &inst);
    uint32_t np = 0; vkEnumeratePhysicalDevices(inst, &np, 0);
    std::vector<VkPhysicalDevice> pds(np); vkEnumeratePhysicalDevices(inst, &np, pds.data());
    VkPhysicalDevice pd = VK_NULL_HANDLE; uint32_t qf = 0;
    for (auto& cand : pds) {
        uint32_t nq = 0; vkGetPhysicalDeviceQueueFamilyProperties(cand, &nq, 0);
        std::vector<VkQueueFamilyProperties> qp(nq); vkGetPhysicalDeviceQueueFamilyProperties(cand, &nq, qp.data());
        for (uint32_t i = 0; i < nq; i++) if (qp[i].queueFlags & VK_QUEUE_COMPUTE_BIT) { pd = cand; qf = i; break; }
        if (pd) break;
    }
    if (!pd) { printf("VULKAN: sin GPU compute\n"); return 1; }
    float prio = 1.0f;
    VkDeviceQueueCreateInfo qci{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO}; qci.queueFamilyIndex = qf; qci.queueCount = 1; qci.pQueuePriorities = &prio;
    VkDeviceCreateInfo dci{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO}; dci.queueCreateInfoCount = 1; dci.pQueueCreateInfos = &qci;
    VkDevice dev; if (vkCreateDevice(pd, &dci, 0, &dev) != VK_SUCCESS) { printf("VULKAN: device fail\n"); return 1; }
    VkQueue q; vkGetDeviceQueue(dev, qf, 0, &q);

    VkBuffer buf[3]; VkDeviceMemory mem[3]; void* map[3];
    VkMemoryPropertyFlags props = VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
    for (int i = 0; i < 3; i++) {
        VkBufferCreateInfo bci{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO}; bci.size = bytes; bci.usage = VK_BUFFER_USAGE_STORAGE_BUFFER_BIT; bci.sharingMode = VK_SHARING_MODE_EXCLUSIVE;
        vkCreateBuffer(dev, &bci, 0, &buf[i]);
        VkMemoryRequirements mr; vkGetBufferMemoryRequirements(dev, buf[i], &mr);
        VkMemoryAllocateInfo mai{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO}; mai.allocationSize = mr.size; mai.memoryTypeIndex = tipo_mem(pd, mr.memoryTypeBits, props);
        vkAllocateMemory(dev, &mai, 0, &mem[i]);
        vkBindBufferMemory(dev, buf[i], mem[i], 0);
        vkMapMemory(dev, mem[i], 0, bytes, 0, &map[i]);
    }
    float* a = (float*)map[0]; float* b = (float*)map[1]; float* c = (float*)map[2];
    for (uint32_t i = 0; i < N; i++) { a[i] = 1.0f; b[i] = 2.0f; }

    VkDescriptorSetLayoutBinding bl[3] = {};
    for (int i = 0; i < 3; i++) { bl[i].binding = i; bl[i].descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER; bl[i].descriptorCount = 1; bl[i].stageFlags = VK_SHADER_STAGE_COMPUTE_BIT; }
    VkDescriptorSetLayoutCreateInfo dl{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO}; dl.bindingCount = 3; dl.pBindings = bl;
    VkDescriptorSetLayout dsl; vkCreateDescriptorSetLayout(dev, &dl, 0, &dsl);
    VkDescriptorPoolSize psz{VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 3};
    VkDescriptorPoolCreateInfo dpc{VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO}; dpc.maxSets = 1; dpc.poolSizeCount = 1; dpc.pPoolSizes = &psz;
    VkDescriptorPool dp; vkCreateDescriptorPool(dev, &dpc, 0, &dp);
    VkDescriptorSetAllocateInfo dai{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO}; dai.descriptorPool = dp; dai.descriptorSetCount = 1; dai.pSetLayouts = &dsl;
    VkDescriptorSet ds; vkAllocateDescriptorSets(dev, &dai, &ds);
    VkDescriptorBufferInfo dbi[3];
    VkWriteDescriptorSet wds[3] = {};
    for (int i = 0; i < 3; i++) {
        dbi[i].buffer = buf[i]; dbi[i].offset = 0; dbi[i].range = VK_WHOLE_SIZE;
        wds[i].sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET; wds[i].dstSet = ds; wds[i].dstBinding = i; wds[i].descriptorCount = 1; wds[i].descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER; wds[i].pBufferInfo = &dbi[i];
    }
    vkUpdateDescriptorSets(dev, 3, wds, 0, 0);

    VkShaderModuleCreateInfo smci{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO}; smci.codeSize = sz; smci.pCode = (const uint32_t*)spv.data();
    VkShaderModule sm; vkCreateShaderModule(dev, &smci, 0, &sm);
    VkPipelineLayoutCreateInfo plci{VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO}; plci.setLayoutCount = 1; plci.pSetLayouts = &dsl;
    VkPipelineLayout pl; vkCreatePipelineLayout(dev, &plci, 0, &pl);
    VkComputePipelineCreateInfo cp{VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO};
    cp.stage.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO; cp.stage.stage = VK_SHADER_STAGE_COMPUTE_BIT; cp.stage.module = sm; cp.stage.pName = "main"; cp.layout = pl;
    VkPipeline pipe; if (vkCreateComputePipelines(dev, 0, 1, &cp, 0, &pipe) != VK_SUCCESS) { printf("VULKAN: pipeline fail\n"); return 1; }

    VkCommandPoolCreateInfo cpi{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO}; cpi.queueFamilyIndex = qf;
    VkCommandPool cpool; vkCreateCommandPool(dev, &cpi, 0, &cpool);
    VkCommandBufferAllocateInfo cba{VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO}; cba.commandPool = cpool; cba.level = VK_COMMAND_BUFFER_LEVEL_PRIMARY; cba.commandBufferCount = 1;
    VkCommandBuffer cb; vkAllocateCommandBuffers(dev, &cba, &cb);
    VkCommandBufferBeginInfo cbe{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO}; cbe.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
    for (int rep = 0; rep < 2; rep++) {
        vkResetCommandBuffer(cb, 0); vkBeginCommandBuffer(cb, &cbe);
        vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_COMPUTE, pipe);
        vkCmdBindDescriptorSets(cb, VK_PIPELINE_BIND_POINT_COMPUTE, pl, 0, 1, &ds, 0, 0);
        vkCmdDispatch(cb, (N + 63) / 64, 1, 1);
        vkEndCommandBuffer(cb);
        VkSubmitInfo si{VK_STRUCTURE_TYPE_SUBMIT_INFO}; si.commandBufferCount = 1; si.pCommandBuffers = &cb;
        LARGE_INTEGER fr, t0, t1; QueryPerformanceFrequency(&fr);
        QueryPerformanceCounter(&t0);
        vkQueueSubmit(q, 1, &si, VK_NULL_HANDLE); vkQueueWaitIdle(q);
        QueryPerformanceCounter(&t1);
        if (rep == 1) {
            double ms = (double)(t1.QuadPart - t0.QuadPart) * 1000.0 / (double)fr.QuadPart;
            int ok = 1; for (uint32_t i = 0; i < N; i++) if (c[i] != 3.0f) { ok = 0; break; }
            printf("Vulkan compute add N=%u: %.3f ms, %.1f GB/s, correcto=%d\n", N, ms, (3.0 * (double)bytes) / (ms / 1000.0) / 1e9, ok);
            return ok ? 0 : 2;
        }
    }
    return 0;
}
'''


VC = os.environ.get('VULKAN_SDK') or os.environ.get('VK_SDK_PATH') or ''
GXX = gxx_path()

def genera_vulkan_de_fuente(texto, desc=None):
    n = 16777216
    op = '+'
    if desc:
        n = int(desc.get('n') or n)
        op = desc.get('op') or op
    else:
        m = re.search(r"for\s+\w+\s+in\s+0\.\.(\d+)", texto)
        n = int(m.group(1)) if m else 16777216
        mo = re.search(r"=\s*\w+\[i\]\s*([+\-*])\s*\w+\[i\]", texto)
        if mo: op = mo.group(1)
    return SHADER.replace("@OP@", op), HOST.replace("@N@", str(n))

def main(argv):
    if len(argv) < 2:
        print("uso: gen_vulkan.py prog.gen"); return 2
    texto = open(argv[1], encoding="utf-8").read()
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
        import gpu_desc
        desc = gpu_desc.desc_de_archivo(argv[1])
    except Exception:
        desc = None
    sh, ho = genera_vulkan_de_fuente(texto, desc)
    d = tempfile.mkdtemp(prefix="genesis_vk_")
    sc = os.path.join(d, "k.comp"); spv = os.path.join(d, "k.spv")
    hc = os.path.join(d, "host.cpp"); exe = os.path.join(d, "vk.exe")
    open(sc, "w", encoding="utf-8").write(sh)
    open(hc, "w", encoding="utf-8").write(ho)
    env = entorno_con(GXX)
    glslc = shutil.which('glslc') or os.path.join(VC, 'Bin', 'glslc.exe')
    r = subprocess.run([glslc, sc, "-o", spv], capture_output=True, text=True, env=env)
    if r.returncode != 0:
        sys.stderr.write((r.stderr or "")[-400:]); return 1
    r = subprocess.run([GXX, "-O2", "-I" + os.path.join(VC, "Include"), hc, "-o", exe,
                        "-L" + os.path.join(VC, "Lib"), "-lvulkan-1"], capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    if r.returncode != 0:
        sys.stderr.write((r.stderr or "")[-600:]); return 1
    return subprocess.run([exe, spv]).returncode

if __name__ == "__main__":
    sys.exit(main(sys.argv))
