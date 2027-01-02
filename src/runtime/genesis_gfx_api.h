#pragma once
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
// ventana / frame
int32_t genesis_gfx_ventana_abrir(int32_t ancho, int32_t alto, const char* titulo);
void    genesis_gfx_frame_limpiar(int32_t r, int32_t g, int32_t b);
int32_t genesis_gfx_presentar(void);
int32_t genesis_gfx_tiempo_ms(void);
int32_t genesis_gfx_tecla_pulsada(int32_t codigo);
int32_t genesis_gfx_raton_x(void);
int32_t genesis_gfx_raton_y(void);
int32_t genesis_gfx_raton_boton(int32_t boton);
// dibujo inmediato (base)
void genesis_gfx_dibujar_rectangulo(int32_t x, int32_t y, int32_t ancho, int32_t alto, int32_t r, int32_t g, int32_t b);
void genesis_gfx_dibujar_circulo(int32_t x, int32_t y, int32_t radio, int32_t r, int32_t g, int32_t b);
// instancing / compute / indirect
int32_t genesis_gfx_buffer_crear(int32_t elementos, int32_t stride);
void    genesis_gfx_buffer_escribir(int32_t buffer, int32_t indice, int32_t x, int32_t y, int32_t z, int32_t w);
void    genesis_gfx_instancias_dibujar(int32_t buffer, int32_t cantidad);
void    genesis_gfx_compute_lanzar(int32_t kernel, int32_t grupos_x, int32_t grupos_y, int32_t grupos_z);
void    genesis_gfx_indirect_dibujar(int32_t buffer_cmd, int32_t offset);
// metricas
float   genesis_gfx_fps(void);
int32_t genesis_gfx_gpu_vram_mb(void);
int32_t genesis_gfx_gpu_uso_pct(void);
#ifdef __cplusplus
}
#endif
