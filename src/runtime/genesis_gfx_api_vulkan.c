#include "genesis_gfx_api.h"
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#define VK_USE_PLATFORM_WIN32_KHR
#include <vulkan/vulkan.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "vk_shaders.h"

static HWND g_hwnd;
static int g_w=1280,g_h=720;
static LARGE_INTEGER g_freq,g_start; static int g_timer=0; static int g_frame_count=0; static int32_t g_last_fps_ms=0; static float g_fps=0.0f;
static void ensure_timer(){ if(!g_timer){ QueryPerformanceFrequency(&g_freq); QueryPerformanceCounter(&g_start); g_timer=1; g_last_fps_ms=0; } }
int32_t genesis_gfx_tiempo_ms(void){ ensure_timer(); LARGE_INTEGER now; QueryPerformanceCounter(&now); return (int32_t)(((now.QuadPart-g_start.QuadPart)*1000)/g_freq.QuadPart); }

static VkInstance g_instance; static VkPhysicalDevice g_phys; static VkDevice g_dev; static VkQueue g_queue; static uint32_t g_qfam;
static VkSurfaceKHR g_surface; static VkSwapchainKHR g_swap; static VkFormat g_format=VK_FORMAT_B8G8R8A8_UNORM; static VkExtent2D g_extent;
static uint32_t g_imgCount; static VkImage g_images[8]; static VkImageView g_views[8]; static VkFramebuffer g_fbs[8];
static VkRenderPass g_rp; static VkPipelineLayout g_pl; static VkPipeline g_pipe;
static VkCommandPool g_pool; static VkCommandBuffer g_cmd;
static VkSemaphore g_semImg,g_semDraw; static VkFence g_fence;
static VkBuffer g_vb; static VkDeviceMemory g_vbmem; static void* g_vbMap; static uint32_t g_vbCap=0;
static int g_inited=0;

static uint32_t find_mem(uint32_t typeBits, VkMemoryPropertyFlags flags){
    VkPhysicalDeviceMemoryProperties mp; vkGetPhysicalDeviceMemoryProperties(g_phys,&mp);
    for(uint32_t i=0;i<mp.memoryTypeCount;i++) if((typeBits&(1u<<i)) && (mp.memoryTypes[i].propertyFlags&flags)==flags) return i;
    return 0;
}
static void die(const char* m){ printf("VK_ERR: %s\n", m); ExitProcess(1); }
static VkShaderModule mk_shader(const uint32_t* code,size_t words){
    VkShaderModuleCreateInfo ci={VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO}; ci.codeSize=words*4; ci.pCode=code;
    VkShaderModule m; if(vkCreateShaderModule(g_dev,&ci,NULL,&m)!=VK_SUCCESS) die("shader"); return m;
}

static LRESULT CALLBACK WndProc(HWND h, UINT msg, WPARAM w, LPARAM l){ if(msg==WM_DESTROY){PostQuitMessage(0); return 0;} return DefWindowProcA(h,msg,w,l); }

int32_t genesis_gfx_ventana_abrir(int32_t ancho, int32_t alto, const char* titulo){
    g_w=ancho; g_h=alto; ensure_timer();
    HINSTANCE hi=GetModuleHandleA(NULL);
    WNDCLASSA wc={0}; wc.lpfnWndProc=WndProc; wc.hInstance=hi; wc.lpszClassName="GenesisVk"; wc.hCursor=LoadCursor(NULL,IDC_ARROW);
    RegisterClassA(&wc);
    RECT r={0,0,g_w,g_h}; AdjustWindowRect(&r, WS_OVERLAPPEDWINDOW, FALSE);
    g_hwnd=CreateWindowA("GenesisVk", titulo?titulo:"GENESIS VK", WS_OVERLAPPEDWINDOW|WS_VISIBLE, CW_USEDEFAULT,CW_USEDEFAULT,r.right-r.left,r.bottom-r.top,NULL,NULL,hi,NULL);

    VkApplicationInfo app={VK_STRUCTURE_TYPE_APPLICATION_INFO}; app.pApplicationName="GenesisGL3"; app.apiVersion=VK_API_VERSION_1_1;
    const char* exts[] = {VK_KHR_SURFACE_EXTENSION_NAME, "VK_KHR_win32_surface"};
    VkInstanceCreateInfo ici={VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO}; ici.pApplicationInfo=&app; ici.enabledExtensionCount=2; ici.ppEnabledExtensionNames=exts;
    if(vkCreateInstance(&ici,NULL,&g_instance)!=VK_SUCCESS) die("instance");

    VkWin32SurfaceCreateInfoKHR sci={VK_STRUCTURE_TYPE_WIN32_SURFACE_CREATE_INFO_KHR}; sci.hinstance=hi; sci.hwnd=g_hwnd;
    PFN_vkCreateWin32SurfaceKHR fnCreateWin32SurfaceKHR=(PFN_vkCreateWin32SurfaceKHR)vkGetInstanceProcAddr(g_instance,"vkCreateWin32SurfaceKHR");
    if(!fnCreateWin32SurfaceKHR || fnCreateWin32SurfaceKHR(g_instance,&sci,NULL,&g_surface)!=VK_SUCCESS) die("surface");

    uint32_t n=0; vkEnumeratePhysicalDevices(g_instance,&n,NULL); if(n==0) die("no gpu");
    VkPhysicalDevice* pds=(VkPhysicalDevice*)malloc(sizeof(VkPhysicalDevice)*n); vkEnumeratePhysicalDevices(g_instance,&n,pds);
    g_phys=pds[0];
    // prefer discrete 5070-like (device type 2)
    for(uint32_t i=0;i<n;i++){ VkPhysicalDeviceProperties pr; vkGetPhysicalDeviceProperties(pds[i],&pr); if(pr.deviceType==VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU){ g_phys=pds[i]; break; } }
    free(pds);

    uint32_t qn=0; vkGetPhysicalDeviceQueueFamilyProperties(g_phys,&qn,NULL); VkQueueFamilyProperties* qps=(VkQueueFamilyProperties*)malloc(sizeof(VkQueueFamilyProperties)*qn); vkGetPhysicalDeviceQueueFamilyProperties(g_phys,&qn,qps);
    g_qfam=0; for(uint32_t i=0;i<qn;i++){ VkBool32 pres=0; vkGetPhysicalDeviceSurfaceSupportKHR(g_phys,i,g_surface,&pres); if((qps[i].queueFlags&VK_QUEUE_GRAPHICS_BIT)&&pres){ g_qfam=i; break; } }
    free(qps);
    float prio=1.0f; VkDeviceQueueCreateInfo qci={VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO}; qci.queueFamilyIndex=g_qfam; qci.queueCount=1; qci.pQueuePriorities=&prio;
    const char* dexts[] = {VK_KHR_SWAPCHAIN_EXTENSION_NAME};
    VkDeviceCreateInfo dci={VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO}; dci.queueCreateInfoCount=1; dci.pQueueCreateInfos=&qci; dci.enabledExtensionCount=1; dci.ppEnabledExtensionNames=dexts;
    if(vkCreateDevice(g_phys,&dci,NULL,&g_dev)!=VK_SUCCESS) die("device");
    vkGetDeviceQueue(g_dev,g_qfam,0,&g_queue);

    VkSurfaceCapabilitiesKHR caps; vkGetPhysicalDeviceSurfaceCapabilitiesKHR(g_phys,g_surface,&caps);
    g_extent.width=g_w; g_extent.height=g_h;
    VkSwapchainCreateInfoKHR sw={VK_STRUCTURE_TYPE_SWAPCHAIN_CREATE_INFO_KHR}; sw.surface=g_surface; sw.minImageCount=caps.minImageCount<2?2:caps.minImageCount;
    sw.imageFormat=g_format; sw.imageColorSpace=VK_COLOR_SPACE_SRGB_NONLINEAR_KHR; sw.imageExtent=g_extent; sw.imageArrayLayers=1;
    sw.imageUsage=VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT; sw.imageSharingMode=VK_SHARING_MODE_EXCLUSIVE; sw.preTransform=caps.currentTransform; sw.compositeAlpha=VK_COMPOSITE_ALPHA_OPAQUE_BIT_KHR;
    sw.presentMode=VK_PRESENT_MODE_IMMEDIATE_KHR; sw.clipped=VK_TRUE;
    if(vkCreateSwapchainKHR(g_dev,&sw,NULL,&g_swap)!=VK_SUCCESS) die("swapchain");
    vkGetSwapchainImagesKHR(g_dev,g_swap,&g_imgCount,NULL); if(g_imgCount>8) g_imgCount=8; vkGetSwapchainImagesKHR(g_dev,g_swap,&g_imgCount,g_images);
    for(uint32_t i=0;i<g_imgCount;i++){
        VkImageViewCreateInfo iv={VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO}; iv.image=g_images[i]; iv.viewType=VK_IMAGE_VIEW_TYPE_2D; iv.format=g_format;
        iv.subresourceRange.aspectMask=VK_IMAGE_ASPECT_COLOR_BIT; iv.subresourceRange.levelCount=1; iv.subresourceRange.layerCount=1;
        if(vkCreateImageView(g_dev,&iv,NULL,&g_views[i])!=VK_SUCCESS) die("view");
    }

    VkAttachmentDescription att={0}; att.format=g_format; att.samples=VK_SAMPLE_COUNT_1_BIT; att.loadOp=VK_ATTACHMENT_LOAD_OP_CLEAR; att.storeOp=VK_ATTACHMENT_STORE_OP_STORE;
    att.initialLayout=VK_IMAGE_LAYOUT_UNDEFINED; att.finalLayout=VK_IMAGE_LAYOUT_PRESENT_SRC_KHR;
    VkAttachmentReference ref={0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL};
    VkSubpassDescription sub={0}; sub.pipelineBindPoint=VK_PIPELINE_BIND_POINT_GRAPHICS; sub.colorAttachmentCount=1; sub.pColorAttachments=&ref;
    VkRenderPassCreateInfo rpi={VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO}; rpi.attachmentCount=1; rpi.pAttachments=&att; rpi.subpassCount=1; rpi.pSubpasses=&sub;
    if(vkCreateRenderPass(g_dev,&rpi,NULL,&g_rp)!=VK_SUCCESS) die("rp");

    VkShaderModule vs=mk_shader(vk_inst_vert,vk_inst_vert_words); VkShaderModule fs=mk_shader(vk_inst_frag,vk_inst_frag_words);
    VkPipelineShaderStageCreateInfo stages[2]={{VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO},{VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO}};
    stages[0].stage=VK_SHADER_STAGE_VERTEX_BIT; stages[0].module=vs; stages[0].pName="main";
    stages[1].stage=VK_SHADER_STAGE_FRAGMENT_BIT; stages[1].module=fs; stages[1].pName="main";
    VkVertexInputBindingDescription bind={0, sizeof(float)*8, VK_VERTEX_INPUT_RATE_INSTANCE};
    VkVertexInputAttributeDescription attrs[2]={{0,0,VK_FORMAT_R32G32B32A32_SFLOAT,0},{1,0,VK_FORMAT_R32G32B32A32_SFLOAT,16}};
    VkPipelineVertexInputStateCreateInfo vi={VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO}; vi.vertexBindingDescriptionCount=1; vi.pVertexBindingDescriptions=&bind; vi.vertexAttributeDescriptionCount=2; vi.pVertexAttributeDescriptions=attrs;
    VkPipelineInputAssemblyStateCreateInfo ia={VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO}; ia.topology=VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST;
    VkViewport vp={0,0,(float)g_w,(float)g_h,0,1}; VkRect2D sc={{0,0},{(uint32_t)g_w,(uint32_t)g_h}};
    VkPipelineViewportStateCreateInfo vps={VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO}; vps.viewportCount=1; vps.pViewports=&vp; vps.scissorCount=1; vps.pScissors=&sc;
    VkPipelineRasterizationStateCreateInfo rs={VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO}; rs.polygonMode=VK_POLYGON_MODE_FILL; rs.cullMode=VK_CULL_MODE_NONE; rs.lineWidth=1.0f;
    VkPipelineMultisampleStateCreateInfo ms={VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO}; ms.rasterizationSamples=VK_SAMPLE_COUNT_1_BIT;
    VkPipelineColorBlendAttachmentState cba={0}; cba.colorWriteMask=0xF;
    VkPipelineColorBlendStateCreateInfo cb={VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO}; cb.attachmentCount=1; cb.pAttachments=&cba;
    VkPushConstantRange pcr={VK_SHADER_STAGE_VERTEX_BIT,0,sizeof(float)*2};
    VkPipelineLayoutCreateInfo pli={VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO}; pli.pushConstantRangeCount=1; pli.pPushConstantRanges=&pcr;
    if(vkCreatePipelineLayout(g_dev,&pli,NULL,&g_pl)!=VK_SUCCESS) die("pl");
    VkGraphicsPipelineCreateInfo gp={VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO}; gp.stageCount=2; gp.pStages=stages; gp.pVertexInputState=&vi; gp.pInputAssemblyState=&ia; gp.pViewportState=&vps; gp.pRasterizationState=&rs; gp.pMultisampleState=&ms; gp.pColorBlendState=&cb; gp.layout=g_pl; gp.renderPass=g_rp;
    if(vkCreateGraphicsPipelines(g_dev,VK_NULL_HANDLE,1,&gp,NULL,&g_pipe)!=VK_SUCCESS) die("pipe");
    vkDestroyShaderModule(g_dev,vs,NULL); vkDestroyShaderModule(g_dev,fs,NULL);

    for(uint32_t i=0;i<g_imgCount;i++){
        VkFramebufferCreateInfo fci={VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO}; fci.renderPass=g_rp; fci.attachmentCount=1; fci.pAttachments=&g_views[i]; fci.width=g_w; fci.height=g_h; fci.layers=1;
        if(vkCreateFramebuffer(g_dev,&fci,NULL,&g_fbs[i])!=VK_SUCCESS) die("fb");
    }

    VkCommandPoolCreateInfo pci={VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO}; pci.queueFamilyIndex=g_qfam; pci.flags=VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT;
    if(vkCreateCommandPool(g_dev,&pci,NULL,&g_pool)!=VK_SUCCESS) die("pool");
    VkCommandBufferAllocateInfo ai={VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO}; ai.commandPool=g_pool; ai.level=VK_COMMAND_BUFFER_LEVEL_PRIMARY; ai.commandBufferCount=1;
    if(vkAllocateCommandBuffers(g_dev,&ai,&g_cmd)!=VK_SUCCESS) die("cmd");

    VkSemaphoreCreateInfo si={VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO};
    VkFenceCreateInfo fi={VK_STRUCTURE_TYPE_FENCE_CREATE_INFO}; fi.flags=VK_FENCE_CREATE_SIGNALED_BIT;
    vkCreateSemaphore(g_dev,&si,NULL,&g_semImg); vkCreateSemaphore(g_dev,&si,NULL,&g_semDraw); vkCreateFence(g_dev,&fi,NULL,&g_fence);
    g_inited=1;
    return 1;
}

static void ensure_vb(uint32_t count){
    if(count <= g_vbCap) return;
    if(g_vb){ vkDeviceWaitIdle(g_dev); vkUnmapMemory(g_dev,g_vbmem); vkDestroyBuffer(g_dev,g_vb,NULL); vkFreeMemory(g_dev,g_vbmem,NULL); }
    g_vbCap = count;
    VkDeviceSize sz = (VkDeviceSize)count * sizeof(float) * 8;
    VkBufferCreateInfo bi={VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO}; bi.size=sz; bi.usage=VK_BUFFER_USAGE_VERTEX_BUFFER_BIT; bi.sharingMode=VK_SHARING_MODE_EXCLUSIVE;
    if(vkCreateBuffer(g_dev,&bi,NULL,&g_vb)!=VK_SUCCESS) die("vb");
    VkMemoryRequirements mr; vkGetBufferMemoryRequirements(g_dev,g_vb,&mr);
    VkMemoryAllocateInfo mai={VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO}; mai.allocationSize=mr.size; mai.memoryTypeIndex=find_mem(mr.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
    if(vkAllocateMemory(g_dev,&mai,NULL,&g_vbmem)!=VK_SUCCESS) die("vbmem");
    vkBindBufferMemory(g_dev,g_vb,g_vbmem,0);
    vkMapMemory(g_dev,g_vbmem,0,sz,0,&g_vbMap);
}

typedef struct { float data[8]; } Inst;
static Inst* g_cpuBuf = NULL; static uint32_t g_cpuCap = 0;

int32_t genesis_gfx_buffer_crear(int32_t elementos, int32_t stride){ (void)stride; g_cpuCap = (uint32_t)elementos; g_cpuBuf = (Inst*)calloc((size_t)g_cpuCap, sizeof(Inst)); ensure_vb((uint32_t)elementos); return 1; }
void genesis_gfx_buffer_escribir(int32_t buffer, int32_t indice, int32_t x, int32_t y, int32_t z, int32_t w){ (void)buffer; if(indice<0 || (uint32_t)indice>=g_cpuCap) return; Inst* it=&g_cpuBuf[indice]; it->data[0]=(float)x; it->data[1]=(float)y; it->data[2]=2.0f; it->data[3]=2.0f; it->data[4]=(float)z; it->data[5]=(float)w; it->data[6]=128.0f; it->data[7]=255.0f; }

static uint32_t g_drawCount=0;
void genesis_gfx_instancias_dibujar(int32_t buffer, int32_t cantidad){ (void)buffer; g_drawCount = (uint32_t)cantidad; if(g_drawCount>g_cpuCap) g_drawCount=g_cpuCap; ensure_vb(g_drawCount); memcpy(g_vbMap, g_cpuBuf, (size_t)g_drawCount*sizeof(Inst)); }

void genesis_gfx_frame_limpiar(int32_t r,int32_t g,int32_t b){ (void)r;(void)g;(void)b; /* clear via render pass */ }

int32_t genesis_gfx_presentar(void){
    if(!g_inited) return 0;
    MSG msg; while(PeekMessageA(&msg,NULL,0,0,PM_REMOVE)){ if(msg.message==WM_QUIT) return 0; TranslateMessage(&msg); DispatchMessageA(&msg);} 
    vkWaitForFences(g_dev,1,&g_fence,VK_TRUE,UINT64_MAX); vkResetFences(g_dev,1,&g_fence);
    uint32_t img=0; VkResult ar = vkAcquireNextImageKHR(g_dev,g_swap,UINT64_MAX,g_semImg,VK_NULL_HANDLE,&img); if(ar!=VK_SUCCESS) return 0;
    vkResetCommandBuffer(g_cmd,0);
    VkCommandBufferBeginInfo bi={VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO}; vkBeginCommandBuffer(g_cmd,&bi);
    VkClearValue cv; cv.color.float32[0]=5.0f/255.0f; cv.color.float32[1]=5.0f/255.0f; cv.color.float32[2]=16.0f/255.0f; cv.color.float32[3]=1.0f;
    VkRenderPassBeginInfo rpbi={VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO}; rpbi.renderPass=g_rp; rpbi.framebuffer=g_fbs[img]; rpbi.renderArea.extent=g_extent; rpbi.clearValueCount=1; rpbi.pClearValues=&cv;
    vkCmdBeginRenderPass(g_cmd,&rpbi,VK_SUBPASS_CONTENTS_INLINE);
    vkCmdBindPipeline(g_cmd,VK_PIPELINE_BIND_POINT_GRAPHICS,g_pipe);
    float pc[2]={(float)g_w,(float)g_h}; vkCmdPushConstants(g_cmd,g_pl,VK_SHADER_STAGE_VERTEX_BIT,0,sizeof(pc),pc);
    VkDeviceSize off=0; vkCmdBindVertexBuffers(g_cmd,0,1,&g_vb,&off);
    vkCmdDraw(g_cmd,6,g_drawCount,0,0);
    vkCmdEndRenderPass(g_cmd);
    vkEndCommandBuffer(g_cmd);

    VkPipelineStageFlags waitStage=VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT;
    VkSubmitInfo si={VK_STRUCTURE_TYPE_SUBMIT_INFO}; si.waitSemaphoreCount=1; si.pWaitSemaphores=&g_semImg; si.pWaitDstStageMask=&waitStage; si.commandBufferCount=1; si.pCommandBuffers=&g_cmd; si.signalSemaphoreCount=1; si.pSignalSemaphores=&g_semDraw;
    vkQueueSubmit(g_queue,1,&si,g_fence);
    VkPresentInfoKHR pi={VK_STRUCTURE_TYPE_PRESENT_INFO_KHR}; pi.waitSemaphoreCount=1; pi.pWaitSemaphores=&g_semDraw; pi.swapchainCount=1; pi.pSwapchains=&g_swap; pi.pImageIndices=&img;
    vkQueuePresentKHR(g_queue,&pi);
    g_frame_count++;
    int32_t now = genesis_gfx_tiempo_ms();
    if(g_last_fps_ms==0) g_last_fps_ms=now;
    if(now-g_last_fps_ms>=1000){ g_fps=(float)g_frame_count*1000.0f/(float)(now-g_last_fps_ms); g_frame_count=0; g_last_fps_ms=now; }
    return 1;
}

int32_t genesis_gfx_tecla_pulsada(int32_t codigo){ return (GetAsyncKeyState(codigo)&0x8000)?1:0; }
int32_t genesis_gfx_raton_x(void){ POINT p; GetCursorPos(&p); if(g_hwnd) ScreenToClient(g_hwnd,&p); return (int32_t)p.x; }
int32_t genesis_gfx_raton_y(void){ POINT p; GetCursorPos(&p); if(g_hwnd) ScreenToClient(g_hwnd,&p); return (int32_t)p.y; }
int32_t genesis_gfx_raton_boton(int32_t boton){ int vk=(boton==1)?VK_LBUTTON:(boton==2)?VK_RBUTTON:VK_MBUTTON; return (GetAsyncKeyState(vk)&0x8000)?1:0; }
void genesis_gfx_dibujar_rectangulo(int32_t x,int32_t y,int32_t ancho,int32_t alto,int32_t r,int32_t g,int32_t b){ (void)x;(void)y;(void)ancho;(void)alto;(void)r;(void)g;(void)b; }
void genesis_gfx_dibujar_circulo(int32_t x,int32_t y,int32_t radio,int32_t r,int32_t g,int32_t b){ (void)x;(void)y;(void)radio;(void)r;(void)g;(void)b; }
void genesis_gfx_compute_lanzar(int32_t kernel,int32_t gx,int32_t gy,int32_t gz){ (void)kernel;(void)gx;(void)gy;(void)gz; }
void genesis_gfx_indirect_dibujar(int32_t buffer_cmd,int32_t offset){ (void)buffer_cmd;(void)offset; }
float genesis_gfx_fps(void){ return g_fps; }
int32_t genesis_gfx_gpu_vram_mb(void){ return 0; }
int32_t genesis_gfx_gpu_uso_pct(void){ return 0; }
