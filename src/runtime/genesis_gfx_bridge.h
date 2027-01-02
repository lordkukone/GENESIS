#pragma once
#include "genesis_gfx_api.h"

static inline int32_t ventana_abrir(int32_t ancho, int32_t alto, const char* titulo) {
    return genesis_gfx_ventana_abrir(ancho, alto, titulo);
}
static inline void frame_limpiar(int32_t r, int32_t g, int32_t b) { genesis_gfx_frame_limpiar(r, g, b); }
static inline void dibujar_rectangulo(int32_t x, int32_t y, int32_t ancho, int32_t alto, int32_t r, int32_t g, int32_t b) {
    genesis_gfx_dibujar_rectangulo(x, y, ancho, alto, r, g, b);
}
static inline void dibujar_circulo(int32_t x, int32_t y, int32_t radio, int32_t r, int32_t g, int32_t b) {
    genesis_gfx_dibujar_circulo(x, y, radio, r, g, b);
}
static inline int32_t presentar(void) { return genesis_gfx_presentar(); }
static inline int32_t tiempo_ms(void) { return genesis_gfx_tiempo_ms(); }
static inline int32_t tecla_pulsada(int32_t codigo) { return genesis_gfx_tecla_pulsada(codigo); }
static inline int32_t raton_x(void) { return genesis_gfx_raton_x(); }
static inline int32_t raton_y(void) { return genesis_gfx_raton_y(); }
static inline int32_t raton_boton(int32_t boton) { return genesis_gfx_raton_boton(boton); }
static inline int32_t buffer_crear(int32_t elementos, int32_t stride) { return genesis_gfx_buffer_crear(elementos, stride); }
static inline void buffer_escribir(int32_t buffer, int32_t indice, int32_t x, int32_t y, int32_t z, int32_t w) { genesis_gfx_buffer_escribir(buffer, indice, x, y, z, w); }
static inline void instancias_dibujar(int32_t buffer, int32_t cantidad) { genesis_gfx_instancias_dibujar(buffer, cantidad); }
static inline void compute_lanzar(int32_t kernel, int32_t grupos_x, int32_t grupos_y, int32_t grupos_z) { genesis_gfx_compute_lanzar(kernel, grupos_x, grupos_y, grupos_z); }
static inline void indirect_dibujar(int32_t buffer_cmd, int32_t offset) { genesis_gfx_indirect_dibujar(buffer_cmd, offset); }
static inline float gfx_fps(void) { return genesis_gfx_fps(); }
static inline int32_t gpu_vram_mb(void) { return genesis_gfx_gpu_vram_mb(); }
static inline int32_t gpu_uso_pct(void) { return genesis_gfx_gpu_uso_pct(); }
