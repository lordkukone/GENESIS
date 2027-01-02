#include "genesis_gfx_api.h"
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
#include <stdlib.h>
static HWND g_hwnd = NULL;
static HDC g_hdc = NULL;
static HDC g_mem = NULL;
static HBITMAP g_bmp = NULL;
static HBITMAP g_old = NULL;
static int g_w = 0, g_h = 0;
static uint32_t* g_pixels = NULL;
static LARGE_INTEGER g_freq, g_start;
static int g_frame_count = 0; static int32_t g_last_fps_ms = 0; static float g_fps = 0.0f;

static void ensure_timer(){ static int init=0; if(!init){ QueryPerformanceFrequency(&g_freq); QueryPerformanceCounter(&g_start); g_last_fps_ms = 0; init=1; } }
static void put_px(int x,int y,uint32_t c){ if(x>=0&&x<g_w&&y>=0&&y<g_h) g_pixels[y*g_w+x]=c; }
static uint32_t rgb(int r,int g,int b){ if(r<0)r=0;if(r>255)r=255;if(g<0)g=0;if(g>255)g=255;if(b<0)b=0;if(b>255)b=255; return (uint32_t)((b) | (g<<8) | (r<<16)); }

int32_t genesis_gfx_ventana_abrir(int32_t ancho, int32_t alto, const char* titulo){
    g_w=ancho; g_h=alto; ensure_timer();
    WNDCLASSA wc={0}; wc.lpfnWndProc=DefWindowProcA; wc.hInstance=GetModuleHandleA(NULL); wc.lpszClassName="GenesisGfx"; wc.hCursor=LoadCursor(NULL, IDC_ARROW);
    RegisterClassA(&wc);
    RECT r={0,0,g_w,g_h}; AdjustWindowRect(&r, WS_OVERLAPPEDWINDOW, FALSE);
    g_hwnd=CreateWindowA("GenesisGfx", titulo?titulo:"GENESIS", WS_OVERLAPPEDWINDOW|WS_VISIBLE, CW_USEDEFAULT,CW_USEDEFAULT, r.right-r.left,r.bottom-r.top, NULL,NULL,wc.hInstance,NULL);
    g_hdc=GetDC(g_hwnd); g_mem=CreateCompatibleDC(g_hdc);
    BITMAPINFO bi={0}; bi.bmiHeader.biSize=sizeof(BITMAPINFOHEADER); bi.bmiHeader.biWidth=g_w; bi.bmiHeader.biHeight=-g_h; bi.bmiHeader.biPlanes=1; bi.bmiHeader.biBitCount=32; bi.bmiHeader.biCompression=BI_RGB;
    g_bmp=CreateDIBSection(g_hdc,&bi,DIB_RGB_COLORS,(void**)&g_pixels,NULL,0); g_old=(HBITMAP)SelectObject(g_mem,g_bmp);
    return g_hwnd?1:0;
}
void genesis_gfx_frame_limpiar(int32_t r,int32_t g,int32_t b){ uint32_t c=rgb(r,g,b); for(int i=0;i<g_w*g_h;i++) g_pixels[i]=c; }
void genesis_gfx_dibujar_rectangulo(int32_t x,int32_t y,int32_t ancho,int32_t alto,int32_t r,int32_t g,int32_t b){ uint32_t c=rgb(r,g,b); for(int yy=y; yy<y+alto; yy++) for(int xx=x; xx<x+ancho; xx++) put_px(xx,yy,c); }
void genesis_gfx_dibujar_circulo(int32_t x,int32_t y,int32_t radio,int32_t r,int32_t g,int32_t b){ uint32_t c=rgb(r,g,b); int rr=radio*radio; for(int yy=-radio; yy<=radio; yy++) for(int xx=-radio; xx<=radio; xx++) if(xx*xx+yy*yy<=rr) put_px(x+xx,y+yy,c); }
int32_t genesis_gfx_presentar(void){
    MSG msg; while(PeekMessageA(&msg,NULL,0,0,PM_REMOVE)){ if(msg.message==WM_QUIT) return 0; TranslateMessage(&msg); DispatchMessageA(&msg);} 
    BitBlt(g_hdc,0,0,g_w,g_h,g_mem,0,0,SRCCOPY); 
    g_frame_count++;
    int32_t now = genesis_gfx_tiempo_ms();
    if(g_last_fps_ms==0) g_last_fps_ms = now;
    if(now - g_last_fps_ms >= 1000){ g_fps = (float)g_frame_count * 1000.0f / (float)(now - g_last_fps_ms); g_frame_count=0; g_last_fps_ms=now; }
    return 1;
}
int32_t genesis_gfx_tiempo_ms(void){ ensure_timer(); LARGE_INTEGER now; QueryPerformanceCounter(&now); return (int32_t)(((now.QuadPart-g_start.QuadPart)*1000)/g_freq.QuadPart); }
int32_t genesis_gfx_tecla_pulsada(int32_t codigo){ return (GetAsyncKeyState(codigo)&0x8000)?1:0; }
int32_t genesis_gfx_raton_x(void){ POINT p; GetCursorPos(&p); if(g_hwnd) ScreenToClient(g_hwnd,&p); return (int32_t)p.x; }
int32_t genesis_gfx_raton_y(void){ POINT p; GetCursorPos(&p); if(g_hwnd) ScreenToClient(g_hwnd,&p); return (int32_t)p.y; }
int32_t genesis_gfx_raton_boton(int32_t boton){ int vk = (boton==1)?VK_LBUTTON:(boton==2)?VK_RBUTTON:VK_MBUTTON; return (GetAsyncKeyState(vk)&0x8000)?1:0; }
typedef struct { float *data; int32_t n; int32_t stride; } GfxBuf;
static GfxBuf g_bufs[256]; static int g_nbufs=0;
int32_t genesis_gfx_buffer_crear(int32_t elementos, int32_t stride){ if(g_nbufs>=256) return -1; int id=g_nbufs++; g_bufs[id].data=(float*)calloc((size_t)elementos*4, sizeof(float)); g_bufs[id].n=elementos; g_bufs[id].stride=stride; return id; }
void genesis_gfx_buffer_escribir(int32_t buffer, int32_t indice, int32_t x, int32_t y, int32_t z, int32_t w){ if(buffer<0||buffer>=g_nbufs) return; if(indice<0||indice>=g_bufs[buffer].n) return; float* p=g_bufs[buffer].data + indice*4; p[0]=(float)x; p[1]=(float)y; p[2]=(float)z; p[3]=(float)w; }
void genesis_gfx_instancias_dibujar(int32_t buffer, int32_t cantidad){ if(buffer<0||buffer>=g_nbufs) return; int n=cantidad<g_bufs[buffer].n?cantidad:g_bufs[buffer].n; for(int i=0;i<n;i++){ float* p=g_bufs[buffer].data+i*4; genesis_gfx_dibujar_rectangulo((int)p[0],(int)p[1],2,2,(int)p[2],(int)p[3],128);} }
void genesis_gfx_compute_lanzar(int32_t kernel, int32_t grupos_x, int32_t grupos_y, int32_t grupos_z){ (void)kernel; (void)grupos_x; (void)grupos_y; (void)grupos_z; }
void genesis_gfx_indirect_dibujar(int32_t buffer_cmd, int32_t offset){ (void)buffer_cmd; (void)offset; }
float genesis_gfx_fps(void){ return g_fps; }
int32_t genesis_gfx_gpu_vram_mb(void){ return 0; }
int32_t genesis_gfx_gpu_uso_pct(void){ return 0; }
