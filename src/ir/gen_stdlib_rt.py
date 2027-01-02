# -*- coding: utf-8 -*-
"""GENESIS - runtime minimo de la biblioteca estandar.

Contiene:
  - firmas IR de las funciones internas `__rt_*` compartidas por semantica,
    IR, verificador y backends;
  - tablas de metodos de los tipos integrados String, Buffer y Vec<T>;
  - implementacion C y LLVM IR de los helpers dinamicos (buffers, vectores y
    ficheros) que usan los backends cuando la IR contiene `__rt_`.
"""
import os

# Metodos de String/Buffer: alias -> (canonico, retorno, params sin self)
BUF_METODOS = {
    'push_str': ('push_str', 'void', ['str']),
    'append': ('push_str', 'void', ['str']),
    'agregar': ('push_str', 'void', ['str']),
    'push': ('push', 'void', ['i32']),
    'push_char': ('push', 'void', ['i32']),
    'len': ('len', 'i32', []),
    'longitud': ('len', 'i32', []),
    'is_empty': ('is_empty', 'bool', []),
    'vacio': ('is_empty', 'bool', []),
    'clear': ('clear', 'void', []),
    'limpiar': ('clear', 'void', []),
    'set_str': ('set_str', 'void', ['str']),
    'poner': ('set_str', 'void', ['str']),
    'asignar': ('set_str', 'void', ['str']),
    'to_str': ('to_str', 'str', []),
    'a_str': ('to_str', 'str', []),
    'contains': ('contains', 'bool', ['str']),
    'contiene': ('contains', 'bool', ['str']),
    'equals': ('equals', 'bool', ['str']),
    'igual_a': ('equals', 'bool', ['str']),
    'igual': ('equals', 'bool', ['str']),
    'char_at': ('char_at', 'str', ['i32']),
    'starts_with': ('starts_with', 'bool', ['str']),
    'empieza_con': ('starts_with', 'bool', ['str']),
    'ends_with': ('ends_with', 'bool', ['str']),
    'termina_con': ('ends_with', 'bool', ['str']),
    'index_of': ('index_of', 'i32', ['str']),
    'replace': ('replace', 'str', ['str', 'str']),
    'reemplazar': ('replace', 'str', ['str', 'str']),
    'to_upper': ('to_upper', 'str', []),
    'a_mayusculas': ('to_upper', 'str', []),
    'to_lower': ('to_lower', 'str', []),
    'a_minusculas': ('to_lower', 'str', []),
    'indice_de': ('index_of', 'i32', ['str']),
    'char_en': ('char_at', 'str', ['i32']),
    'substr': ('substr', 'str', ['i32', 'i32']),
    'subcadena': ('substr', 'str', ['i32', 'i32']),
    'trim': ('trim', 'str', []),
    'recortar': ('trim', 'str', []),
    'clonar': ('clone', 'B', []),
    'clone': ('clone', 'B', []),
    'liberar': ('free', 'void', []),
    'libre': ('free', 'void', []),
    'free': ('free', 'void', []),
}

BUF_CONSTRUCTORES = {
    'nuevo': 'nuevo',
    'vacio': 'nuevo',
    'desde': 'desde',
}

# Metodos de Vec<T>: alias -> (canonico, retorno, params sin self)
# 'T' representa el tipo de elemento del vector.
VEC_METODOS = {
    'push': ('push', 'void', ['T']),
    'append': ('push', 'void', ['T']),
    'agregar': ('push', 'void', ['T']),
    'pop': ('pop', 'T', []),
    'sacar': ('pop', 'T', []),
    'get': ('get', 'T', ['i32']),
    'obtener': ('get', 'T', ['i32']),
    'set': ('set', 'void', ['i32', 'T']),
    'poner': ('set', 'void', ['i32', 'T']),
    'len': ('len', 'i32', []),
    'longitud': ('len', 'i32', []),
    'is_empty': ('is_empty', 'bool', []),
    'vacio': ('is_empty', 'bool', []),
    'clear': ('clear', 'void', []),
    'limpiar': ('clear', 'void', []),
    'contains': ('contains', 'bool', ['T']),
    'contiene': ('contains', 'bool', ['T']),
    'reverse': ('reverse', 'void', []),
    'invertir': ('reverse', 'void', []),
    'first': ('first', 'T', []),
    'primero': ('first', 'T', []),
    'last': ('last', 'T', []),
    'ultimo': ('last', 'T', []),
    'sort': ('sort', 'void', []),
    'ordenar': ('sort', 'void', []),
    'sort_by': ('sort_by', 'void', ['CMP']),
    'ordenar_por': ('sort_by', 'void', ['CMP']),
    'map': ('map', 'VO', ['MAPFN']),
    'mapear': ('map', 'VO', ['MAPFN']),
    'filter': ('filter', 'V', ['PREDFN']),
    'filtrar': ('filter', 'V', ['PREDFN']),
    'sum': ('sum', 'T', []),
    'sumar': ('sum', 'T', []),
    'any': ('any', 'bool', ['PREDFN']),
    'cualquiera': ('any', 'bool', ['PREDFN']),
    'all': ('all', 'bool', ['PREDFN']),
    'todos': ('all', 'bool', ['PREDFN']),
    'count': ('count', 'i32', ['PREDFN']),
    'contar': ('count', 'i32', ['PREDFN']),
    'retain': ('retain', 'void', ['PREDFN']),
    'retener': ('retain', 'void', ['PREDFN']),
    'index_of': ('index_of', 'i32', ['T']),
    'indice_de': ('index_of', 'i32', ['T']),
    'insert': ('insert', 'void', ['i32', 'T']),
    'insertar': ('insert', 'void', ['i32', 'T']),
    'remove': ('remove', 'T', ['i32']),
    'quitar': ('remove', 'T', ['i32']),
    'extend': ('extend', 'void', ['V']),
    'extender': ('extend', 'void', ['V']),
    'join': ('join', 'str', ['str']),
    'unir': ('join', 'str', ['str']),
    'clonar': ('clone', 'V', []),
    'clone': ('clone', 'V', []),
    'liberar': ('free', 'void', []),
    'libre': ('free', 'void', []),
    'free': ('free', 'void', []),
}

ELEM_SFX = {'i32': 'i32', 'str': 'str', 'f64': 'f64', 'f32': 'f32'}


def _firmas():
    f = {
        '__rt_buf_nuevo': ('str', ()),
        '__rt_buf_desde': ('str', ('str',)),
        '__rt_buf_clone': ('str', ('str',)),
        '__rt_buf_push_str': ('void', ('str', 'str')),
        '__rt_buf_push_char': ('void', ('str', 'i32')),
        '__rt_buf_len': ('i32', ('str',)),
        '__rt_buf_limpiar': ('void', ('str',)),
        '__rt_buf_pon': ('void', ('str', 'str')),
        '__rt_buf_a_str': ('str', ('str',)),
        '__rt_buf_char_en': ('str', ('str', 'i32')),
        '__rt_buf_substr': ('str', ('str', 'i32', 'i32')),
        '__rt_buf_trim': ('str', ('str',)),
        '__rt_buf_empieza': ('bool', ('str', 'str')),
        '__rt_buf_termina': ('bool', ('str', 'str')),
        '__rt_buf_indice': ('i32', ('str', 'str')),
        '__rt_buf_reemplaza': ('str', ('str', 'str', 'str')),
        '__rt_buf_mayus': ('str', ('str',)),
        '__rt_buf_minus': ('str', ('str',)),
        '__rt_tarea_lanzar_i32': ('str', ('fn',)),
        '__rt_tarea_lanzar_arg_i32': ('str', ('fn', 'i32')),
        '__rt_tarea_esperar_i32': ('i32', ('str',)),
        '__rt_mutex_nuevo_i32': ('str', ('i32',)),
        '__rt_mutex_cargar_i32': ('i32', ('str',)),
        '__rt_mapa_nuevo': ('str', ()),
        '__rt_mapa_insertar_i32': ('void', ('str', 'i32', 'i32')),
        '__rt_mapa_obtener_i32': ('i32', ('str', 'i32')),
        '__rt_mapa_contiene_i32': ('bool', ('str', 'i32')),
        '__rt_mapa_quitar_i32': ('i32', ('str', 'i32')),
        '__rt_mapa_len_i32': ('i32', ('str',)),
        '__rt_mapa_insertar_str_i32': ('void', ('str', 'str', 'i32')),
        '__rt_mapa_obtener_str_i32': ('i32', ('str', 'str')),
        '__rt_mapa_contiene_str_i32': ('bool', ('str', 'str')),
        '__rt_mapa_quitar_str_i32': ('i32', ('str', 'str')),
        '__rt_mapa_len_str_i32': ('i32', ('str',)),
        '__rt_mapa_insertar_str_str': ('void', ('str', 'str', 'str')),
        '__rt_mapa_obtener_str_str': ('str', ('str', 'str')),
        '__rt_mapa_contiene_str_str': ('bool', ('str', 'str')),
        '__rt_mapa_quitar_str_str': ('str', ('str', 'str')),
        '__rt_mapa_len_str_str': ('i32', ('str',)),
        '__rt_mapa_insertar_i32_str': ('void', ('str', 'i32', 'str')),
        '__rt_mapa_obtener_i32_str': ('str', ('str', 'i32')),
        '__rt_mapa_contiene_i32_str': ('bool', ('str', 'i32')),
        '__rt_mapa_quitar_i32_str': ('str', ('str', 'i32')),
        '__rt_mapa_len_i32_str': ('i32', ('str',)),
        '__rt_mutex_guardar_i32': ('void', ('str', 'i32')),
        '__rt_str_concat': ('str', ('str', 'str')),
        '__rt_i32_a_str': ('str', ('i32',)),
        '__rt_i32_a_f64': ('f64', ('i32',)),
        '__rt_i32_a_f32': ('f32', ('i32',)),
        '__rt_f64_a_i32': ('i32', ('f64',)),
        '__rt_buf_contiene': ('bool', ('str', 'str')),
        '__rt_buf_igual': ('bool', ('str', 'str')),
        '__rt_buf_vacio': ('bool', ('str',)),
        '__rt_buf_libre': ('void', ('str',)),
        '__rt_str_eq': ('bool', ('str', 'str')),
        '__rt_str_len': ('i32', ('str',)),
        '__rt_str_indice': ('i32', ('str', 'str')),
        '__rt_str_contiene': ('bool', ('str', 'str')),
        '__rt_str_empieza': ('bool', ('str', 'str')),
        '__rt_str_termina': ('bool', ('str', 'str')),
        '__rt_str_parse_i32': ('i32', ('str',)),
        '__rt_str_parse_f64': ('f64', ('str',)),
        '__rt_vec_rev': ('void', ('str',)),
        '__rt_vec_join_str': ('str', ('str', 'str')),
        '__rt_vec_extend': ('void', ('str', 'str')),
        '__rt_u32_add': ('i32', ('i32', 'i32')),
        '__rt_u32_shr': ('i32', ('i32', 'i32')),
        '__rt_u32_shl': ('i32', ('i32', 'i32')),
        '__rt_u32_rotr': ('i32', ('i32', 'i32')),
        '__rt_ord': ('i32', ('str',)),
        '__rt_str_char_at': ('str', ('str', 'i32')),
        '__rt_str_split': ('str', ('str', 'str')),
        '__rt_vec_nuevo': ('str', ()),
        '__rt_vec_clone': ('str', ('str',)),
        '__rt_vec_len': ('i32', ('str',)),
        '__rt_vec_limpiar': ('void', ('str',)),
        '__rt_vec_libre': ('void', ('str',)),
        '__rt_canal_nuevo': ('str', ()),
        '__rt_canal_enviar_i32': ('void', ('str', 'i32')),
        '__rt_canal_recibir_i32': ('i32', ('str',)),
        '__rt_canal_enviar_str': ('void', ('str', 'str')),
        '__rt_canal_recibir_str': ('str', ('str',)),
        '__rt_canal_enviar_f64': ('void', ('str', 'f64')),
        '__rt_canal_recibir_f64': ('f64', ('str',)),
        '__rt_canal_enviar_f32': ('void', ('str', 'f32')),
        '__rt_canal_recibir_f32': ('f32', ('str',)),
        '__rt_atomico_nuevo_i32': ('str', ('i32',)),
        '__rt_atomico_sumar_i32': ('void', ('str', 'i32')),
        '__rt_atomico_cargar_i32': ('i32', ('str',)),
        '__rt_atomico_cargar_relajado_i32': ('i32', ('str',)),
        '__rt_atomico_cargar_adquirir_i32': ('i32', ('str',)),
        '__rt_atomico_guardar_i32': ('void', ('str', 'i32')),
        '__rt_atomico_guardar_liberar_i32': ('void', ('str', 'i32')),
        '__rt_atomico_sumar_relajado_i32': ('void', ('str', 'i32')),
        '__rt_math_abs_i32': ('i32', ('i32',)),
        '__rt_math_abs_f32': ('f32', ('f32',)),
        '__rt_math_abs_f64': ('f64', ('f64',)),
        '__rt_math_min_i32': ('i32', ('i32', 'i32')),
        '__rt_math_min_f32': ('f32', ('f32', 'f32')),
        '__rt_math_min_f64': ('f64', ('f64', 'f64')),
        '__rt_math_max_i32': ('i32', ('i32', 'i32')),
        '__rt_math_max_f32': ('f32', ('f32', 'f32')),
        '__rt_math_max_f64': ('f64', ('f64', 'f64')),
        '__rt_math_clamp_i32': ('i32', ('i32', 'i32', 'i32')),
        '__rt_math_clamp_f32': ('f32', ('f32', 'f32', 'f32')),
        '__rt_math_clamp_f64': ('f64', ('f64', 'f64', 'f64')),
        '__rt_math_sqrt_f32': ('f32', ('f32',)),
        '__rt_math_sqrt_f64': ('f64', ('f64',)),
        '__rt_math_floor_f32': ('f32', ('f32',)),
        '__rt_math_floor_f64': ('f64', ('f64',)),
        '__rt_math_ceil_f32': ('f32', ('f32',)),
        '__rt_math_ceil_f64': ('f64', ('f64',)),
        '__rt_math_pow_f32': ('f32', ('f32', 'f32')),
        '__rt_math_pow_f64': ('f64', ('f64', 'f64')),
        '__rt_fs_leer': ('str', ('str',)),
        '__rt_fs_escribir': ('i32', ('str', 'str')),
        '__rt_fs_anexar': ('i32', ('str', 'str')),
        '__rt_fs_existe': ('bool', ('str',)),
        '__rt_fs_borrar': ('i32', ('str',)),
        '__rt_fs_error': ('i32', ()),
        # GFX (runtime grafico, stub Win32/software)
        'ventana_abrir': ('i32', ('i32','i32','str')),
        'frame_limpiar': ('void', ('i32','i32','i32')),
        'dibujar_rectangulo': ('void', ('i32','i32','i32','i32','i32','i32','i32')),
        'dibujar_circulo': ('void', ('i32','i32','i32','i32','i32','i32')),
        'presentar': ('i32', ()),
        'tiempo_ms': ('i32', ()),
        'tecla_pulsada': ('i32', ('i32',)),
        'raton_x': ('i32', ()),
        'raton_y': ('i32', ()),
        'raton_boton': ('i32', ('i32',)),
        'buffer_crear': ('i32', ('i32','i32')),
        'buffer_escribir': ('void', ('i32','i32','i32','i32','i32','i32')),
        'instancias_dibujar': ('void', ('i32','i32')),
        'compute_lanzar': ('void', ('i32','i32','i32','i32')),
        'indirect_dibujar': ('void', ('i32','i32')),
        'gfx_fps': ('f32', ()),
        'gpu_vram_mb': ('i32', ()),
        'gpu_uso_pct': ('i32', ()),
    }
    for sfx in ELEM_SFX.values():
        f['__rt_vec_push_' + sfx] = ('void', ('str', sfx if sfx != 'str' else 'str'))
        f['__rt_vec_contiene_' + sfx] = ('bool', ('str', sfx if sfx != 'str' else 'str'))
        f['__rt_vec_sort_' + sfx] = ('void', ('str',))
        f['__rt_vec_insert_' + sfx] = ('void', ('str', 'i32', sfx if sfx != 'str' else 'str'))
        f['__rt_vec_remove_' + sfx] = (sfx if sfx != 'str' else 'str', ('str', 'i32'))
        f['__rt_vec_get_' + sfx] = (sfx, ('str', 'i32'))
        f['__rt_vec_set_' + sfx] = ('void', ('str', 'i32', sfx))
        f['__rt_vec_pop_' + sfx] = (sfx, ('str',))
    return f


RT_FIRMAS = _firmas()
# Helpers de contadores y liberacion manual: solo pruebas internas, no se
# registran como funciones del lenguaje.
RT_FIRMAS_PRUEBAS = {
    '__rt_memoria_viva': ('i32', ()),
    '__rt_memoria_liberar': ('void', ()),
}
RT_FIRMAS_TODAS = dict(RT_FIRMAS)
RT_FIRMAS_TODAS.update(RT_FIRMAS_PRUEBAS)


def usa_runtime(ir_texto):
    return '__rt_' in ir_texto


def _cstr_llvm(nombre, texto):
    datos = (texto + chr(10)).encode('utf-8') + b'\x00'
    esc = ''.join('\\%02X' % b for b in datos)
    return '@%s = private constant [%d x i8] c"%s"' % (nombre, len(datos), esc)


def _at_c_code():
    return r'''#ifndef __GEN_AT_HELPERS
#define __GEN_AT_HELPERS
#ifdef _MSC_VER
#include <windows.h>
#include <intrin.h>
static int32_t __gen_at_load_seq(int32_t* p) { return (int32_t)InterlockedCompareExchange((volatile LONG*)p, 0, 0); }
static int32_t __gen_at_load_acq(int32_t* p) { return (int32_t)InterlockedCompareExchange((volatile LONG*)p, 0, 0); }
static int32_t __gen_at_load_rel(int32_t* p) { return *p; }
static void __gen_at_store_seq(int32_t* p, int32_t v) { InterlockedExchange((volatile LONG*)p, (LONG)v); }
static void __gen_at_store_rel(volatile int32_t* p, int32_t v) { _ReadWriteBarrier(); *p = v; }
static int32_t __gen_at_add_seq(int32_t* p, int32_t v) { return (int32_t)InterlockedExchangeAdd((volatile LONG*)p, (LONG)v); }
static int32_t __gen_at_add_rel(int32_t* p, int32_t v) { return (int32_t)InterlockedExchangeAdd((volatile LONG*)p, (LONG)v); }
static int32_t __gen_at_xchg_acq(volatile int32_t* p, int32_t v) { return (int32_t)InterlockedExchange((volatile LONG*)p, (LONG)v); }
#else
static int32_t __gen_at_load_seq(int32_t* p) { return __atomic_load_n(p, __ATOMIC_SEQ_CST); }
static int32_t __gen_at_load_acq(int32_t* p) { return __atomic_load_n(p, __ATOMIC_ACQUIRE); }
static int32_t __gen_at_load_rel(int32_t* p) { return __atomic_load_n(p, __ATOMIC_RELAXED); }
static void __gen_at_store_seq(int32_t* p, int32_t v) { __atomic_store_n(p, v, __ATOMIC_SEQ_CST); }
static void __gen_at_store_rel(volatile int32_t* p, int32_t v) { __atomic_store_n(p, v, __ATOMIC_RELEASE); }
static int32_t __gen_at_add_seq(int32_t* p, int32_t v) { return __atomic_fetch_add(p, v, __ATOMIC_SEQ_CST); }
static int32_t __gen_at_add_rel(int32_t* p, int32_t v) { return __atomic_fetch_add(p, v, __ATOMIC_RELAXED); }
static int32_t __gen_at_xchg_acq(volatile int32_t* p, int32_t v) { return __atomic_exchange_n(p, v, __ATOMIC_ACQUIRE); }
#endif
#endif
'''


def rt_c_code():
    """Definiciones C de los helpers __rt_* (se insertan solo si se usan)."""
    return _at_c_code() + r'''
#include <string.h>
#include <errno.h>
#include <math.h>
#ifdef _WIN32
#include <windows.h>
#else
#include <pthread.h>
#include <unistd.h>
#endif

typedef struct { char* data; int32_t len; int32_t cap; } __gen_rt_buf;
typedef struct { int64_t* data; int32_t len; int32_t cap; } __gen_rt_vec;

static int32_t __gen_rt_error = 0;

static void __gen_rt_panic(const char* msg) {
    puts(msg);
    exit(1);
}

static char* __gen_rt_strdup(const char* s) {
    size_t n;
    char* p;
    if (!s) s = "";
    n = strlen(s);
    p = (char*)malloc(n + 1);
    if (!p) __gen_rt_panic("PANIC: sin memoria");
    memcpy(p, s, n + 1);
    return p;
}

static int32_t __gen_rt_errno_a_codigo(int err) {
    if (err == ENOENT) return 1;
    if (err == EACCES || err == EPERM) return 2;
    if (err == EEXIST) return 3;
    if (err == EINVAL) return 5;
    if (err == ENOMEM) return 6;
    return 4;
}

/* ---- buffers / strings mutables ---- */
static void __gen_rt_buf_ensure(__gen_rt_buf* b, int32_t need) {
    int32_t cap;
    char* nd;
    if (need <= b->cap) return;
    cap = b->cap ? b->cap : 8;
    while (cap < need) {
        if (cap > 1073741823) __gen_rt_panic("PANIC: sin memoria");
        cap *= 2;
    }
    nd = (char*)realloc(b->data, (size_t)cap);
    if (!nd) __gen_rt_panic("PANIC: sin memoria");
    b->data = nd;
    b->cap = cap;
}

static const char* __rt_buf_nuevo(void) {
    __gen_rt_buf* b = (__gen_rt_buf*)malloc(sizeof(__gen_rt_buf));
    if (!b) __gen_rt_panic("PANIC: sin memoria");
    b->cap = 8;
    b->len = 0;
    b->data = (char*)malloc(8);
    if (!b->data) __gen_rt_panic("PANIC: sin memoria");
    b->data[0] = 0;
    return (const char*)b;
}

static void __rt_buf_push_str(const char* h, const char* s) {
    __gen_rt_buf* b = (__gen_rt_buf*)(void*)h;
    int32_t n;
    if (!s) return;
    n = (int32_t)strlen(s);
    __gen_rt_buf_ensure(b, b->len + n + 1);
    memcpy(b->data + b->len, s, (size_t)n);
    b->len += n;
    b->data[b->len] = 0;
}

static void __rt_buf_push_char(const char* h, int32_t c) {
    __gen_rt_buf* b = (__gen_rt_buf*)(void*)h;
    __gen_rt_buf_ensure(b, b->len + 2);
    b->data[b->len] = (char)(c & 0xFF);
    b->len += 1;
    b->data[b->len] = 0;
}

static const char* __rt_buf_desde(const char* s) {
    const char* h = __rt_buf_nuevo();
    __rt_buf_push_str(h, s);
    return h;
}

static const char* __rt_buf_clone(const char* h) {
    __gen_rt_buf* b = (__gen_rt_buf*)(void*)h;
    __gen_rt_buf* r = (__gen_rt_buf*)(void*)__rt_buf_nuevo();
    if (b && b->len > 0) {
        __gen_rt_buf_ensure(r, b->len + 1);
        memcpy(r->data, b->data, (size_t)b->len);
        r->len = b->len;
        r->data[r->len] = 0;
    }
    return (const char*)r;
}

static int32_t __rt_buf_len(const char* h) {
    __gen_rt_buf* b = (__gen_rt_buf*)(void*)h;
    return b->len;
}

static void __rt_buf_limpiar(const char* h) {
    __gen_rt_buf* b = (__gen_rt_buf*)(void*)h;
    b->len = 0;
    if (b->data) b->data[0] = 0;
}

static void __rt_buf_pon(const char* h, const char* s) {
    __rt_buf_limpiar(h);
    __rt_buf_push_str(h, s);
}

static const char* __rt_buf_a_str(const char* h) {
    __gen_rt_buf* b = (__gen_rt_buf*)(void*)h;
    return __gen_rt_strdup(b->data ? b->data : "");
}

static bool __rt_buf_contiene(const char* h, const char* s) {
    __gen_rt_buf* b = (__gen_rt_buf*)(void*)h;
    if (!b->data || !s) return false;
    return strstr(b->data, s) != NULL;
}

static bool __rt_buf_igual(const char* h, const char* s) {
    __gen_rt_buf* b = (__gen_rt_buf*)(void*)h;
    if (!s) return false;
    return strcmp(b->data ? b->data : "", s) == 0;
}

static bool __rt_buf_vacio(const char* h) {
    __gen_rt_buf* b = (__gen_rt_buf*)(void*)h;
    return b->len == 0;
}

static const char* __rt_buf_char_en(const char* h, int32_t i) {
    __gen_rt_buf* b = (__gen_rt_buf*)(void*)h;
    char* r;
    if (i < 0 || i >= b->len) __gen_rt_panic("PANIC: indice fuera de limites");
    r = (char*)malloc(2);
    if (!r) __gen_rt_panic("PANIC: sin memoria");
    r[0] = b->data[i];
    r[1] = 0;
    return r;
}

static void __rt_buf_libre(const char* h) {
    __gen_rt_buf* b = (__gen_rt_buf*)(void*)h;
    if (b) {
        free(b->data);
        free(b);
    }
}

static bool __rt_str_eq(const char* a, const char* b) {
    if (a == b) return true;
    if (!a || !b) return false;
    return strcmp(a, b) == 0;
}

static int32_t __rt_str_len(const char* s) {
    return s ? (int32_t)strlen(s) : 0;
}

static int32_t __rt_str_indice(const char* s, const char* a) {
    const char* p;
    if (!s || !a) return -1;
    p = strstr(s, a);
    if (!p) return -1;
    return (int32_t)(p - s);
}
static bool __rt_str_contiene(const char* s, const char* a) {
    if (!s || !a) return false;
    return strstr(s, a) != NULL;
}
static bool __rt_str_empieza(const char* s, const char* a) {
    size_t n;
    if (!s || !a) return false;
    n = strlen(a);
    return strncmp(s, a, n) == 0;
}
static bool __rt_str_termina(const char* s, const char* a) {
    size_t ls, la;
    if (!s || !a) return false;
    ls = strlen(s);
    la = strlen(a);
    if (la > ls) return false;
    return strcmp(s + (ls - la), a) == 0;
}

static int32_t __rt_str_parse_i32(const char* s) {
    if (!s) return 0;
    return (int32_t)strtol(s, 0, 10);
}
static double __rt_str_parse_f64(const char* s) {
    if (!s) return 0.0;
    return strtod(s, 0);
}

static int32_t __rt_u32_add(int32_t a, int32_t b) {
    return (int32_t)((uint32_t)a + (uint32_t)b);
}
static int32_t __rt_u32_shr(int32_t a, int32_t n) {
    return (int32_t)((uint32_t)a >> (n & 31));
}
static int32_t __rt_u32_shl(int32_t a, int32_t n) {
    return (int32_t)((uint32_t)a << (n & 31));
}
static int32_t __rt_u32_rotr(int32_t a, int32_t n) {
    uint32_t x = (uint32_t)a;
    n &= 31;
    if (n == 0) return (int32_t)x;
    return (int32_t)((x >> n) | (x << (32 - n)));
}

static int32_t __rt_ord(const char* s) {
    if (!s) return 0;
    return (int32_t)(unsigned char)s[0];
}
static const char* __rt_str_char_at(const char* s, int32_t i) {
    size_t n;
    char* r;
    if (!s) __gen_rt_panic("PANIC: indice fuera de limites");
    n = strlen(s);
    if (i < 0 || (size_t)i >= n) __gen_rt_panic("PANIC: indice fuera de limites");
    r = (char*)malloc(2);
    if (!r) __gen_rt_panic("PANIC: sin memoria");
    r[0] = s[i];
    r[1] = 0;
    return r;
}

static const char* __rt_vec_nuevo(void);
static void __rt_vec_push_str(const char* h, const char* x);
static const char* __rt_str_split(const char* s, const char* sep) {
    const char* v = __rt_vec_nuevo();
    const char* p = s;
    size_t n;
    if (!s) return v;
    if (!sep || !sep[0]) { __rt_vec_push_str((const char*)v, s); return v; }
    n = strlen(sep);
    while (1) {
        const char* q = strstr(p, sep);
        size_t len;
        char* parte;
        if (!q) { __rt_vec_push_str((const char*)v, p); break; }
        len = (size_t)(q - p);
        parte = (char*)malloc(len + 1);
        if (!parte) __gen_rt_panic("PANIC: sin memoria");
        memcpy(parte, p, len); parte[len] = 0;
        __rt_vec_push_str((const char*)v, parte);
        p = q + n;
    }
    return v;
}

static bool __gen_rt_es_espacio(char c) {
    return c == ' ' || c == '\t' || c == '\n' || c == '\r' || c == '\v' || c == '\f';
}

static const char* __rt_buf_substr(const char* h, int32_t ini, int32_t largo) {
    __gen_rt_buf* b = (__gen_rt_buf*)(void*)h;
    char* r;
    if (ini < 0 || largo < 0 || ini > b->len || largo > b->len - ini)
        __gen_rt_panic("PANIC: indice fuera de limites");
    r = (char*)malloc((size_t)largo + 1);
    if (!r) __gen_rt_panic("PANIC: sin memoria");
    memcpy(r, b->data + ini, (size_t)largo);
    r[largo] = 0;
    return r;
}

static const char* __rt_buf_trim(const char* h) {
    __gen_rt_buf* b = (__gen_rt_buf*)(void*)h;
    int32_t i = 0;
    int32_t j = b->len;
    char* r;
    while (i < j && __gen_rt_es_espacio(b->data[i])) i++;
    while (j > i && __gen_rt_es_espacio(b->data[j - 1])) j--;
    r = (char*)malloc((size_t)(j - i) + 1);
    if (!r) __gen_rt_panic("PANIC: sin memoria");
    memcpy(r, b->data + i, (size_t)(j - i));
    r[j - i] = 0;
    return r;
}

static bool __rt_buf_empieza(const char* h, const char* s) {
    __gen_rt_buf* b = (__gen_rt_buf*)(void*)h;
    size_t n;
    if (!s) return false;
    n = strlen(s);
    if (n > (size_t)b->len) return false;
    return memcmp(b->data ? b->data : "", s, n) == 0;
}
static bool __rt_buf_termina(const char* h, const char* s) {
    __gen_rt_buf* b = (__gen_rt_buf*)(void*)h;
    size_t n;
    if (!s) return false;
    n = strlen(s);
    if (n > (size_t)b->len) return false;
    return memcmp((b->data ? b->data : "") + ((size_t)b->len - n), s, n) == 0;
}
static int32_t __rt_buf_indice(const char* h, const char* s) {
    __gen_rt_buf* b = (__gen_rt_buf*)(void*)h;
    const char* base = b->data ? b->data : "";
    const char* p;
    if (!s) return -1;
    p = strstr(base, s);
    if (!p) return -1;
    return (int32_t)(p - base);
}

static void __rt_buf_anade_n(const char* h, const char* s, int32_t n) {
    __gen_rt_buf* b = (__gen_rt_buf*)(void*)h;
    if (!s || n <= 0) return;
    __gen_rt_buf_ensure(b, b->len + n + 1);
    memcpy(b->data + b->len, s, (size_t)n);
    b->len += n;
    b->data[b->len] = 0;
}
static const char* __rt_buf_reemplaza(const char* h, const char* viejo, const char* nuevo) {
    __gen_rt_buf* b = (__gen_rt_buf*)(void*)h;
    const char* cur;
    const char* out;
    size_t lv;
    int32_t ln;
    if (!viejo || !*viejo) return __rt_buf_a_str(h);
    lv = strlen(viejo);
    ln = nuevo ? (int32_t)strlen(nuevo) : 0;
    out = __rt_buf_nuevo();
    cur = b->data ? b->data : "";
    for (;;) {
        const char* p = strstr(cur, viejo);
        if (!p) break;
        __rt_buf_anade_n(out, cur, (int32_t)(p - cur));
        __rt_buf_anade_n(out, nuevo, ln);
        cur = p + lv;
    }
    __rt_buf_push_str(out, cur);
    return __rt_buf_a_str(out);
}
static const char* __rt_buf_mayus(const char* h) {
    __gen_rt_buf* b = (__gen_rt_buf*)(void*)h;
    const char* r = __rt_buf_nuevo();
    int32_t i;
    for (i = 0; i < b->len; i++) {
        unsigned char c = (unsigned char)b->data[i];
        if (c >= 'a' && c <= 'z') c = (unsigned char)(c - 32);
        __rt_buf_push_char(r, (int32_t)c);
    }
    return __rt_buf_a_str(r);
}
static const char* __rt_buf_minus(const char* h) {
    __gen_rt_buf* b = (__gen_rt_buf*)(void*)h;
    const char* r = __rt_buf_nuevo();
    int32_t i;
    for (i = 0; i < b->len; i++) {
        unsigned char c = (unsigned char)b->data[i];
        if (c >= 'A' && c <= 'Z') c = (unsigned char)(c + 32);
        __rt_buf_push_char(r, (int32_t)c);
    }
    return __rt_buf_a_str(r);
}

/* ---- tareas (hilos reales: Win32 o POSIX) ---- */
#ifdef _WIN32
typedef HANDLE __gen_hilo_t;
static void __gen_hilo_esperar(__gen_hilo_t h) { WaitForSingleObject(h, INFINITE); }
static void __gen_hilo_cerrar(__gen_hilo_t h) { CloseHandle(h); }
#else
typedef pthread_t __gen_hilo_t;
static void __gen_hilo_esperar(__gen_hilo_t h) { pthread_join(h, NULL); }
static void __gen_hilo_cerrar(__gen_hilo_t h) { (void)h; }
#endif
static void (*__gen_tareas_wait_fn)(void);
#ifndef __GEN_TAREAS_VIVAS
#define __GEN_TAREAS_VIVAS
static int __gen_tareas_vivas = 0;
#endif
static __gen_hilo_t __gen_tareas_h[4096];
static int __gen_tareas_n = 0;
static void __gen_tareas_esperar(void) { int i; for (i = 0; i < __gen_tareas_n; i++) __gen_hilo_esperar(__gen_tareas_h[i]); __gen_tareas_n = 0; __gen_tareas_vivas = 0; }
static void __gen_tareas_apunta(__gen_hilo_t h) { if (__gen_tareas_n < 4096) __gen_tareas_h[__gen_tareas_n++] = h; __gen_tareas_wait_fn = __gen_tareas_esperar; __gen_tareas_vivas += 1; }
static void __gen_tareas_quita(__gen_hilo_t h) { int i; for (i = 0; i < __gen_tareas_n; i++) if (__gen_tareas_h[i] == h) { __gen_tareas_h[i] = __gen_tareas_h[--__gen_tareas_n]; __gen_tareas_vivas -= 1; return; } }
typedef int32_t (*__gen_rt_tarea_fn)(void);
typedef struct { __gen_hilo_t h; __gen_rt_tarea_fn fn; int32_t res; } __gen_rt_tarea;
#ifdef _WIN32
static DWORD WINAPI __gen_rt_tarea_proc(LPVOID p) {
    __gen_rt_tarea* t = (__gen_rt_tarea*)p;
    t->res = t->fn();
    return 0;
}
#else
static void* __gen_rt_tarea_proc(void* p) {
    __gen_rt_tarea* t = (__gen_rt_tarea*)p;
    t->res = t->fn();
    return NULL;
}
#endif
static const char* __rt_tarea_lanzar_i32(__gen_rt_tarea_fn fnp) {
    __gen_rt_tarea* t = (__gen_rt_tarea*)malloc(sizeof(__gen_rt_tarea));
    if (!t) __gen_rt_panic("PANIC: sin memoria");
    t->fn = fnp;
    t->res = 0;
#ifdef _WIN32
    t->h = CreateThread(0, 0, __gen_rt_tarea_proc, (LPVOID)t, 0, 0);
    if (!t->h) __gen_rt_panic("PANIC: no se pudo crear el hilo");
#else
    if (pthread_create(&t->h, NULL, __gen_rt_tarea_proc, t) != 0) __gen_rt_panic("PANIC: no se pudo crear el hilo");
#endif
    __gen_tareas_apunta(t->h);
    return (const char*)t;
}
static int32_t __rt_tarea_esperar_i32(const char* h) {
    __gen_rt_tarea* t = (__gen_rt_tarea*)(void*)h;
    int32_t r;
    __gen_tareas_quita(t->h);
    __gen_hilo_esperar(t->h);
    __gen_hilo_cerrar(t->h);
    r = t->res;
    free(t);
    return r;
}

typedef int32_t (*__gen_rt_tarea_fn1)(int32_t);
typedef struct { __gen_hilo_t h; __gen_rt_tarea_fn1 fn; int32_t res; int32_t arg; } __gen_rt_tarea1;
#ifdef _WIN32
static DWORD WINAPI __gen_rt_tarea_proc1(LPVOID p) {
    __gen_rt_tarea1* t = (__gen_rt_tarea1*)p;
    t->res = t->fn(t->arg);
    return 0;
}
#else
static void* __gen_rt_tarea_proc1(void* p) {
    __gen_rt_tarea1* t = (__gen_rt_tarea1*)p;
    t->res = t->fn(t->arg);
    return NULL;
}
#endif
static const char* __rt_tarea_lanzar_arg_i32(__gen_rt_tarea_fn1 fnp, int32_t arg) {
    __gen_rt_tarea1* t = (__gen_rt_tarea1*)malloc(sizeof(__gen_rt_tarea1));
    if (!t) __gen_rt_panic("PANIC: sin memoria");
    t->fn = fnp;
    t->res = 0;
    t->arg = arg;
#ifdef _WIN32
    t->h = CreateThread(0, 0, __gen_rt_tarea_proc1, (LPVOID)t, 0, 0);
    if (!t->h) __gen_rt_panic("PANIC: no se pudo crear el hilo");
#else
    if (pthread_create(&t->h, NULL, __gen_rt_tarea_proc1, t) != 0) __gen_rt_panic("PANIC: no se pudo crear el hilo");
#endif
    __gen_tareas_apunta(t->h);
    return (const char*)t;
}

/* ---- mutex i32 (Win32 SRWLock o pthread_mutex) ---- */
#ifdef _WIN32
typedef struct { SRWLOCK lock; int32_t v; } __gen_rt_mutex;
static void __gen_mutex_init(__gen_rt_mutex* m) { InitializeSRWLock(&m->lock); }
static void __gen_mutex_lock(__gen_rt_mutex* m) { AcquireSRWLockExclusive(&m->lock); }
static void __gen_mutex_unlock(__gen_rt_mutex* m) { ReleaseSRWLockExclusive(&m->lock); }
#else
typedef struct { pthread_mutex_t lock; int32_t v; } __gen_rt_mutex;
static void __gen_mutex_init(__gen_rt_mutex* m) { pthread_mutex_init(&m->lock, NULL); }
static void __gen_mutex_lock(__gen_rt_mutex* m) { pthread_mutex_lock(&m->lock); }
static void __gen_mutex_unlock(__gen_rt_mutex* m) { pthread_mutex_unlock(&m->lock); }
#endif
static const char* __rt_mutex_nuevo_i32(int32_t v) {
    __gen_rt_mutex* m = (__gen_rt_mutex*)malloc(sizeof(__gen_rt_mutex));
    if (!m) __gen_rt_panic("PANIC: sin memoria");
    __gen_mutex_init(m);
    m->v = v;
    return (const char*)m;
}
static int32_t __rt_mutex_cargar_i32(const char* h) {
    __gen_rt_mutex* m = (__gen_rt_mutex*)(void*)h;
    int32_t r;
    __gen_mutex_lock(m);
    r = m->v;
    __gen_mutex_unlock(m);
    return r;
}

/* ---- mapa: HashMap i32 -> i32 (open addressing, FNV) ---- */
typedef struct { int32_t* ks; int32_t* vs; unsigned char* us; int32_t cap; int32_t len; } __gen_rt_mapa;
static uint32_t __gen_rt_mapa_hash(int32_t k) { return (uint32_t)k * 2654435761u; }
static const char* __rt_mapa_nuevo(void) {
    __gen_rt_mapa* m = (__gen_rt_mapa*)malloc(sizeof(__gen_rt_mapa));
    if (!m) __gen_rt_panic("PANIC: sin memoria");
    m->cap = 16; m->len = 0;
    /* 8 bytes por casilla: vale para clave/valor i32 (4) y str (puntero, 8) */
    m->ks = (int32_t*)calloc((size_t)m->cap, 8);
    m->vs = (int32_t*)calloc((size_t)m->cap, 8);
    m->us = (unsigned char*)calloc((size_t)m->cap, 1);
    if (!m->ks || !m->vs || !m->us) __gen_rt_panic("PANIC: sin memoria");
    return (const char*)m;
}
static void __gen_rt_mapa_pon(__gen_rt_mapa* m, int32_t k, int32_t v) {
    uint32_t h = __gen_rt_mapa_hash(k) & (uint32_t)(m->cap - 1);
    while (m->us[h] == 1 && m->ks[h] != k) h = (h + 1) & (uint32_t)(m->cap - 1);
    if (m->us[h] != 1) { m->us[h] = 1; m->ks[h] = k; m->len += 1; }
    m->vs[h] = v;
}
static void __gen_rt_mapa_crece(const char* h) {
    __gen_rt_mapa* m = (__gen_rt_mapa*)(void*)h;
    int32_t ocap = m->cap, i;
    int32_t* oks = m->ks; int32_t* ovs = m->vs; unsigned char* ous = m->us;
    m->cap = ocap * 2; m->len = 0;
    m->ks = (int32_t*)calloc((size_t)m->cap, sizeof(int32_t));
    m->vs = (int32_t*)calloc((size_t)m->cap, sizeof(int32_t));
    m->us = (unsigned char*)calloc((size_t)m->cap, 1);
    if (!m->ks || !m->vs || !m->us) __gen_rt_panic("PANIC: sin memoria");
    for (i = 0; i < ocap; i++) if (ous[i] == 1) __gen_rt_mapa_pon(m, oks[i], ovs[i]);
    free(oks); free(ovs); free(ous);
}
static void __rt_mapa_insertar_i32(const char* h, int32_t k, int32_t v) {
    __gen_rt_mapa* m = (__gen_rt_mapa*)(void*)h;
    if ((m->len + 1) * 10 >= m->cap * 7) __gen_rt_mapa_crece(h);
    __gen_rt_mapa_pon(m, k, v);
}
static int32_t __rt_mapa_obtener_i32(const char* h, int32_t k) {
    __gen_rt_mapa* m = (__gen_rt_mapa*)(void*)h;
    uint32_t mask = (uint32_t)(m->cap - 1), i = __gen_rt_mapa_hash(k) & mask;
    while (m->us[i] != 0) {
        if (m->us[i] == 1 && m->ks[i] == k) return m->vs[i];
        i = (i + 1) & mask;
    }
    return 0;
}
static bool __rt_mapa_contiene_i32(const char* h, int32_t k) {
    __gen_rt_mapa* m = (__gen_rt_mapa*)(void*)h;
    uint32_t mask = (uint32_t)(m->cap - 1), i = __gen_rt_mapa_hash(k) & mask;
    while (m->us[i] != 0) {
        if (m->us[i] == 1 && m->ks[i] == k) return true;
        i = (i + 1) & mask;
    }
    return false;
}
static int32_t __rt_mapa_quitar_i32(const char* h, int32_t k) {
    __gen_rt_mapa* m = (__gen_rt_mapa*)(void*)h;
    uint32_t mask = (uint32_t)(m->cap - 1), i = __gen_rt_mapa_hash(k) & mask;
    while (m->us[i] != 0) {
        if (m->us[i] == 1 && m->ks[i] == k) {
            int32_t v = m->vs[i];
            m->us[i] = 2; m->len -= 1;
            return v;
        }
        i = (i + 1) & mask;
    }
    return 0;
}
static int32_t __rt_mapa_len_i32(const char* h) {
    return ((__gen_rt_mapa*)(void*)h)->len;
}
static void __rt_mutex_guardar_i32(const char* h, int32_t v) {
    __gen_rt_mutex* m = (__gen_rt_mutex*)(void*)h;
    __gen_mutex_lock(m);
    m->v = v;
    __gen_mutex_unlock(m);
}

static const char* __rt_str_concat(const char* a, const char* b) {
    size_t na, nb;
    char* r;
    if (!a) a = "";
    if (!b) b = "";
    na = strlen(a);
    nb = strlen(b);
    r = (char*)malloc(na + nb + 1);
    if (!r) __gen_rt_panic("PANIC: sin memoria");
    memcpy(r, a, na);
    memcpy(r + na, b, nb);
    r[na + nb] = 0;
    return r;
}

static const char* __rt_i32_a_str(int32_t x) {
    char* r = (char*)malloc(16);
    if (!r) __gen_rt_panic("PANIC: sin memoria");
    snprintf(r, 16, "%d", x);
    return r;
}

static double __rt_i32_a_f64(int32_t x) { return (double)x; }
static float __rt_i32_a_f32(int32_t x) { return (float)x; }
static int32_t __rt_f64_a_i32(double x) { return (int32_t)x; }

/* ---- vectores dinamicos ---- */
static void __gen_rt_vec_ensure(__gen_rt_vec* v, int32_t need) {
    int32_t cap;
    int64_t* nd;
    if (need <= v->cap) return;
    cap = v->cap ? v->cap : 4;
    while (cap < need) {
        if (cap > 268435455) __gen_rt_panic("PANIC: sin memoria");
        cap *= 2;
    }
    nd = (int64_t*)realloc(v->data, (size_t)cap * sizeof(int64_t));
    if (!nd) __gen_rt_panic("PANIC: sin memoria");
    v->data = nd;
    v->cap = cap;
}

static void __gen_rt_vec_check(__gen_rt_vec* v, int32_t i) {
    if (i < 0 || i >= v->len) __gen_rt_panic("PANIC: indice fuera de limites");
}

static int32_t __gen_rt_vec_pop_prep(__gen_rt_vec* v) {
    if (v->len <= 0) __gen_rt_panic("PANIC: vector vacio");
    v->len -= 1;
    return v->len;
}

static const char* __rt_vec_nuevo(void) {
    __gen_rt_vec* v = (__gen_rt_vec*)malloc(sizeof(__gen_rt_vec));
    if (!v) __gen_rt_panic("PANIC: sin memoria");
    v->data = NULL;
    v->len = 0;
    v->cap = 0;
    return (const char*)v;
}

static int32_t __rt_vec_len(const char* h) {
    return ((__gen_rt_vec*)(void*)h)->len;
}

static void __rt_vec_limpiar(const char* h) {
    ((__gen_rt_vec*)(void*)h)->len = 0;
}

static void __rt_vec_libre(const char* h) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    if (v) {
        free(v->data);
        free(v);
    }
}

static const char* __rt_vec_clone(const char* h) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    const char* r = __rt_vec_nuevo();
    __gen_rt_vec* nv = (__gen_rt_vec*)(void*)r;
    if (v && v->len > 0) {
        size_t bytes = sizeof(int64_t) * (size_t)v->len;
        nv->data = (int64_t*)malloc(bytes);
        if (!nv->data) __gen_rt_panic("PANIC: sin memoria");
        memcpy(nv->data, v->data, bytes);
        nv->len = v->len;
        nv->cap = v->len;
    }
    return r;
}

static void __rt_vec_push_i32(const char* h, int32_t x) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    __gen_rt_vec_ensure(v, v->len + 1);
    v->data[v->len++] = (int64_t)x;
}

static int32_t __rt_vec_get_i32(const char* h, int32_t i) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    __gen_rt_vec_check(v, i);
    return (int32_t)v->data[i];
}

static void __rt_vec_set_i32(const char* h, int32_t i, int32_t x) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    __gen_rt_vec_check(v, i);
    v->data[i] = (int64_t)x;
}

static int32_t __rt_vec_pop_i32(const char* h) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    int32_t i = __gen_rt_vec_pop_prep(v);
    return (int32_t)v->data[i];
}

static void __rt_vec_push_str(const char* h, const char* x) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    __gen_rt_vec_ensure(v, v->len + 1);
    v->data[v->len++] = (int64_t)(intptr_t)x;
}

static const char* __rt_vec_get_str(const char* h, int32_t i) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    __gen_rt_vec_check(v, i);
    return (const char*)(intptr_t)v->data[i];
}

static void __rt_vec_set_str(const char* h, int32_t i, const char* x) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    __gen_rt_vec_check(v, i);
    v->data[i] = (int64_t)(intptr_t)x;
}

static bool __rt_vec_contiene_i32(const char* h, int32_t x) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    int32_t i;
    for (i = 0; i < v->len; i++) if ((int32_t)v->data[i] == x) return true;
    return false;
}
static bool __rt_vec_contiene_str(const char* h, const char* x) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    int32_t i;
    for (i = 0; i < v->len; i++) {
        const char* s = (const char*)(intptr_t)v->data[i];
        if (s && x && strcmp(s, x) == 0) return true;
    }
    return false;
}
static bool __rt_vec_contiene_f64(const char* h, double x) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    int32_t i;
    for (i = 0; i < v->len; i++) { double d; memcpy(&d, &v->data[i], sizeof(d)); if (d == x) return true; }
    return false;
}
static bool __rt_vec_contiene_f32(const char* h, float x) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    int32_t i;
    for (i = 0; i < v->len; i++) { double d; memcpy(&d, &v->data[i], sizeof(d)); if ((float)d == x) return true; }
    return false;
}
static void __rt_vec_rev(const char* h) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    int32_t i = 0, j = v->len - 1;
    while (i < j) {
        int64_t t = v->data[i];
        v->data[i] = v->data[j];
        v->data[j] = t;
        i += 1; j -= 1;
    }
}

static const char* __rt_vec_join_str(const char* h, const char* sep) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    const char* out = __rt_buf_nuevo();
    int32_t i;
    for (i = 0; i < v->len; i++) {
        const char* s = (const char*)(intptr_t)v->data[i];
        if (i > 0 && sep) __rt_buf_push_str(out, sep);
        if (s) __rt_buf_push_str(out, s);
    }
    return __rt_buf_a_str(out);
}

static void __gen_rt_vec_insert_bits(__gen_rt_vec* v, int32_t i, int64_t bits) {
    if (i < 0 || i > v->len) __gen_rt_panic("PANIC: indice fuera de limites");
    __gen_rt_vec_ensure(v, v->len + 1);
    if (i < v->len) memmove(&v->data[i + 1], &v->data[i], (size_t)(v->len - i) * sizeof(int64_t));
    v->data[i] = bits;
    v->len += 1;
}
static int64_t __gen_rt_vec_remove_bits(__gen_rt_vec* v, int32_t i) {
    int64_t x;
    __gen_rt_vec_check(v, i);
    x = v->data[i];
    if (i < v->len - 1) memmove(&v->data[i], &v->data[i + 1], (size_t)(v->len - i - 1) * sizeof(int64_t));
    v->len -= 1;
    return x;
}
static void __rt_vec_insert_i32(const char* h, int32_t i, int32_t x) { __gen_rt_vec_insert_bits((__gen_rt_vec*)(void*)h, i, (int64_t)x); }
static void __rt_vec_insert_str(const char* h, int32_t i, const char* x) { __gen_rt_vec_insert_bits((__gen_rt_vec*)(void*)h, i, (int64_t)(intptr_t)x); }
static void __rt_vec_insert_f64(const char* h, int32_t i, double x) { int64_t b; memcpy(&b, &x, sizeof(b)); __gen_rt_vec_insert_bits((__gen_rt_vec*)(void*)h, i, b); }
static void __rt_vec_insert_f32(const char* h, int32_t i, float x) { double d = (double)x; int64_t b; memcpy(&b, &d, sizeof(b)); __gen_rt_vec_insert_bits((__gen_rt_vec*)(void*)h, i, b); }
static int32_t __rt_vec_remove_i32(const char* h, int32_t i) { return (int32_t)__gen_rt_vec_remove_bits((__gen_rt_vec*)(void*)h, i); }
static const char* __rt_vec_remove_str(const char* h, int32_t i) { return (const char*)(intptr_t)__gen_rt_vec_remove_bits((__gen_rt_vec*)(void*)h, i); }
static double __rt_vec_remove_f64(const char* h, int32_t i) { int64_t b = __gen_rt_vec_remove_bits((__gen_rt_vec*)(void*)h, i); double d; memcpy(&d, &b, sizeof(d)); return d; }
static float __rt_vec_remove_f32(const char* h, int32_t i) { int64_t b = __gen_rt_vec_remove_bits((__gen_rt_vec*)(void*)h, i); double d; memcpy(&d, &b, sizeof(d)); return (float)d; }
static void __rt_vec_extend(const char* h, const char* oh) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    __gen_rt_vec* o = (__gen_rt_vec*)(void*)oh;
    int32_t i;
    __gen_rt_vec_ensure(v, v->len + o->len);
    for (i = 0; i < o->len; i++) v->data[v->len + i] = o->data[i];
    v->len += o->len;
}
static void __rt_vec_sort_i32(const char* h) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    int32_t i, j;
    for (i = 1; i < v->len; i++) {
        int64_t cur = v->data[i];
        int32_t cv = (int32_t)cur;
        j = i - 1;
        while (j >= 0 && (int32_t)v->data[j] > cv) { v->data[j + 1] = v->data[j]; j -= 1; }
        v->data[j + 1] = cur;
    }
}
static void __rt_vec_sort_str(const char* h) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    int32_t i, j;
    for (i = 1; i < v->len; i++) {
        int64_t cur = v->data[i];
        const char* cs = (const char*)(intptr_t)cur;
        j = i - 1;
        while (j >= 0 && strcmp((const char*)(intptr_t)v->data[j], cs) > 0) { v->data[j + 1] = v->data[j]; j -= 1; }
        v->data[j + 1] = cur;
    }
}
static void __rt_vec_sort_f64(const char* h) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    int32_t i, j;
    for (i = 1; i < v->len; i++) {
        int64_t cur = v->data[i];
        double cd; memcpy(&cd, &cur, sizeof(cd));
        j = i - 1;
        while (j >= 0) {
            double dj; memcpy(&dj, &v->data[j], sizeof(dj));
            if (!(dj > cd)) break;
            v->data[j + 1] = v->data[j];
            j -= 1;
        }
        v->data[j + 1] = cur;
    }
}
static void __rt_vec_sort_f32(const char* h) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    int32_t i, j;
    for (i = 1; i < v->len; i++) {
        int64_t cur = v->data[i];
        double cd; memcpy(&cd, &cur, sizeof(cd));
        float cf = (float)cd;
        j = i - 1;
        while (j >= 0) {
            double dj; memcpy(&dj, &v->data[j], sizeof(dj));
            if (!((float)dj > cf)) break;
            v->data[j + 1] = v->data[j];
            j -= 1;
        }
        v->data[j + 1] = cur;
    }
}

static const char* __rt_vec_pop_str(const char* h) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    int32_t i = __gen_rt_vec_pop_prep(v);
    return (const char*)(intptr_t)v->data[i];
}

static void __rt_vec_push_f64(const char* h, double x) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    int64_t bits;
    memcpy(&bits, &x, sizeof(bits));
    __gen_rt_vec_ensure(v, v->len + 1);
    v->data[v->len++] = bits;
}

static double __rt_vec_get_f64(const char* h, int32_t i) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    double x;
    __gen_rt_vec_check(v, i);
    memcpy(&x, &v->data[i], sizeof(x));
    return x;
}

static void __rt_vec_set_f64(const char* h, int32_t i, double x) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    int64_t bits;
    memcpy(&bits, &x, sizeof(bits));
    __gen_rt_vec_check(v, i);
    v->data[i] = bits;
}

static double __rt_vec_pop_f64(const char* h) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    int32_t i = __gen_rt_vec_pop_prep(v);
    double x;
    memcpy(&x, &v->data[i], sizeof(x));
    return x;
}

/* f32: se guarda como double en el slot de 8 bytes (fpext/fptrunc, sin perdida) */
static void __rt_vec_push_f32(const char* h, float x) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    double d = (double)x;
    int64_t bits;
    memcpy(&bits, &d, sizeof(bits));
    __gen_rt_vec_ensure(v, v->len + 1);
    v->data[v->len++] = bits;
}

static float __rt_vec_get_f32(const char* h, int32_t i) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    double d;
    __gen_rt_vec_check(v, i);
    memcpy(&d, &v->data[i], sizeof(d));
    return (float)d;
}

static void __rt_vec_set_f32(const char* h, int32_t i, float x) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    double d = (double)x;
    int64_t bits;
    memcpy(&bits, &d, sizeof(bits));
    __gen_rt_vec_check(v, i);
    v->data[i] = bits;
}

static float __rt_vec_pop_f32(const char* h) {
    __gen_rt_vec* v = (__gen_rt_vec*)(void*)h;
    int32_t i = __gen_rt_vec_pop_prep(v);
    double d;
    memcpy(&d, &v->data[i], sizeof(d));
    return (float)d;
}

/* ---- ficheros ---- */
static int32_t __rt_fs_error(void) {
    return __gen_rt_error;
}

static bool __rt_fs_existe(const char* ruta) {
    FILE* f;
    if (!ruta) return false;
    f = fopen(ruta, "rb");
    if (!f) return false;
    fclose(f);
    return true;
}

static const char* __rt_fs_leer(const char* ruta) {
    FILE* f;
    long n;
    char* buf;
    size_t got;
    __gen_rt_error = 0;
    if (!ruta) {
        __gen_rt_error = 5;
        return __gen_rt_strdup("");
    }
    errno = 0;
    f = fopen(ruta, "rb");
    if (!f) {
        __gen_rt_error = __gen_rt_errno_a_codigo(errno ? errno : ENOENT);
        return __gen_rt_strdup("");
    }
    if (fseek(f, 0, SEEK_END) != 0) {
        fclose(f);
        __gen_rt_error = 4;
        return __gen_rt_strdup("");
    }
    n = ftell(f);
    if (n < 0) {
        fclose(f);
        __gen_rt_error = 4;
        return __gen_rt_strdup("");
    }
    rewind(f);
    buf = (char*)malloc((size_t)n + 1);
    if (!buf) {
        fclose(f);
        __gen_rt_error = 6;
        return __gen_rt_strdup("");
    }
    got = fread(buf, 1, (size_t)n, f);
    fclose(f);
    buf[got] = 0;
    return (const char*)buf;
}

static int32_t __rt_fs_escribir(const char* ruta, const char* datos) {
    FILE* f;
    size_t n, wr;
    __gen_rt_error = 0;
    if (!ruta) {
        __gen_rt_error = 5;
        return -1;
    }
    if (!datos) datos = "";
    n = strlen(datos);
    errno = 0;
    f = fopen(ruta, "wb");
    if (!f) {
        __gen_rt_error = __rt_fs_existe(ruta) ? 2 : __gen_rt_errno_a_codigo(errno ? errno : ENOENT);
        return -1;
    }
    wr = fwrite(datos, 1, n, f);
    fclose(f);
    if (wr != n) {
        __gen_rt_error = 4;
        return -1;
    }
    return (int32_t)n;
}

static int32_t __rt_fs_anexar(const char* ruta, const char* datos) {
    FILE* f;
    size_t n, wr;
    __gen_rt_error = 0;
    if (!ruta) {
        __gen_rt_error = 5;
        return -1;
    }
    if (!datos) datos = "";
    n = strlen(datos);
    errno = 0;
    f = fopen(ruta, "ab");
    if (!f) {
        __gen_rt_error = __rt_fs_existe(ruta) ? 2 : __gen_rt_errno_a_codigo(errno ? errno : ENOENT);
        return -1;
    }
    wr = fwrite(datos, 1, n, f);
    fclose(f);
    if (wr != n) {
        __gen_rt_error = 4;
        return -1;
    }
    return (int32_t)n;
}

static int32_t __rt_fs_borrar(const char* ruta) {
    __gen_rt_error = 0;
    if (!ruta) {
        __gen_rt_error = 5;
        return -1;
    }
    if (remove(ruta) == 0) return 0;
    __gen_rt_error = __rt_fs_existe(ruta) ? 4 : 1;
    return -1;
}

/* ---- canal (cola FIFO, BLOQUEANTE: Win32 SRWLock/condvar o POSIX) ---- */
typedef struct __gen_rt_cnodo { int64_t v; struct __gen_rt_cnodo* next; } __gen_rt_cnodo;
#ifdef _WIN32
typedef struct { __gen_rt_cnodo* head; __gen_rt_cnodo* tail; int32_t n; SRWLOCK lock; CONDITION_VARIABLE cv; } __gen_rt_canal;
static void __gen_canal_init(__gen_rt_canal* c) { InitializeSRWLock(&c->lock); InitializeConditionVariable(&c->cv); }
static void __gen_canal_lock(__gen_rt_canal* c) { AcquireSRWLockExclusive(&c->lock); }
static void __gen_canal_unlock(__gen_rt_canal* c) { ReleaseSRWLockExclusive(&c->lock); }
static void __gen_canal_wake(__gen_rt_canal* c) { WakeConditionVariable(&c->cv); }
static void __gen_canal_wait(__gen_rt_canal* c) { SleepConditionVariableSRW(&c->cv, &c->lock, INFINITE, 0); }
#else
typedef struct { __gen_rt_cnodo* head; __gen_rt_cnodo* tail; int32_t n; pthread_mutex_t lock; pthread_cond_t cv; } __gen_rt_canal;
static void __gen_canal_init(__gen_rt_canal* c) { pthread_mutex_init(&c->lock, NULL); pthread_cond_init(&c->cv, NULL); }
static void __gen_canal_lock(__gen_rt_canal* c) { pthread_mutex_lock(&c->lock); }
static void __gen_canal_unlock(__gen_rt_canal* c) { pthread_mutex_unlock(&c->lock); }
static void __gen_canal_wake(__gen_rt_canal* c) { pthread_cond_signal(&c->cv); }
static void __gen_canal_wait(__gen_rt_canal* c) { pthread_cond_wait(&c->cv, &c->lock); }
#endif

static const char* __rt_canal_nuevo(void) {
    __gen_rt_canal* c = (__gen_rt_canal*)malloc(sizeof(__gen_rt_canal));
    if (!c) __gen_rt_panic("PANIC: sin memoria");
    c->head = 0; c->tail = 0; c->n = 0;
    __gen_canal_init(c);
    return (const char*)c;
}
static void __rt_canal_enviar_b64(const char* h, int64_t v) {
    __gen_rt_canal* c = (__gen_rt_canal*)(void*)h;
    __gen_rt_cnodo* nd = (__gen_rt_cnodo*)malloc(sizeof(__gen_rt_cnodo));
    if (!nd) __gen_rt_panic("PANIC: sin memoria");
    nd->v = v; nd->next = 0;
    __gen_canal_lock(c);
    if (c->tail) c->tail->next = nd; else c->head = nd;
    c->tail = nd;
    c->n += 1;
    __gen_canal_unlock(c);
    __gen_canal_wake(c);
}
static int64_t __rt_canal_recibir_b64(const char* h) {
    __gen_rt_canal* c = (__gen_rt_canal*)(void*)h;
    __gen_rt_cnodo* nd;
    int64_t v;
    __gen_canal_lock(c);
    while (!c->head) {
        __gen_canal_wait(c);
    }
    nd = c->head;
    v = nd->v;
    c->head = nd->next;
    if (!c->head) c->tail = 0;
    c->n -= 1;
    __gen_canal_unlock(c);
    free(nd);
    return v;
}
static void __rt_canal_enviar_i32(const char* h, int32_t v) { __rt_canal_enviar_b64(h, (int64_t)v); }
static int32_t __rt_canal_recibir_i32(const char* h) { return (int32_t)__rt_canal_recibir_b64(h); }
static void __rt_canal_enviar_str(const char* h, const char* x) { __rt_canal_enviar_b64(h, (int64_t)(intptr_t)x); }
static const char* __rt_canal_recibir_str(const char* h) { return (const char*)(intptr_t)__rt_canal_recibir_b64(h); }
static void __rt_canal_enviar_f64(const char* h, double x) { int64_t b; memcpy(&b, &x, sizeof(b)); __rt_canal_enviar_b64(h, b); }
static double __rt_canal_recibir_f64(const char* h) { int64_t b = __rt_canal_recibir_b64(h); double d; memcpy(&d, &b, sizeof(d)); return d; }
static void __rt_canal_enviar_f32(const char* h, float x) { double d = (double)x; int64_t b; memcpy(&b, &d, sizeof(b)); __rt_canal_enviar_b64(h, b); }
static float __rt_canal_recibir_f32(const char* h) { int64_t b = __rt_canal_recibir_b64(h); double d; memcpy(&d, &b, sizeof(d)); return (float)d; }


/* ---- atomico i32 ---- */
static const char* __rt_atomico_nuevo_i32(int32_t v) {
    int32_t* p = (int32_t*)malloc(4);
    if (!p) __gen_rt_panic("PANIC: sin memoria");
    __gen_at_store_seq(p, v);
    return (const char*)p;
}
static void __rt_atomico_sumar_i32(const char* h, int32_t v) {
    int32_t* p = (int32_t*)(void*)h;
    __gen_at_add_seq(p, v);
}
static int32_t __rt_atomico_cargar_i32(const char* h) {
    int32_t* p = (int32_t*)(void*)h;
    return __gen_at_load_seq(p);
}
static int32_t __rt_atomico_cargar_relajado_i32(const char* h) {
    int32_t* p = (int32_t*)(void*)h;
    return __gen_at_load_rel(p);
}
static int32_t __rt_atomico_cargar_adquirir_i32(const char* h) {
    int32_t* p = (int32_t*)(void*)h;
    return __gen_at_load_acq(p);
}
static void __rt_atomico_guardar_i32(const char* h, int32_t v) {
    int32_t* p = (int32_t*)(void*)h;
    __gen_at_store_seq(p, v);
}
static void __rt_atomico_guardar_liberar_i32(const char* h, int32_t v) {
    int32_t* p = (int32_t*)(void*)h;
    __gen_at_store_rel(p, v);
}
static void __rt_atomico_sumar_relajado_i32(const char* h, int32_t v) {
    int32_t* p = (int32_t*)(void*)h;
    __gen_at_add_rel(p, v);
}

/* ---- math ---- */
static int32_t __rt_math_abs_i32(int32_t x) { return x < 0 ? (int32_t)(0u - (uint32_t)x) : x; }
static float __rt_math_abs_f32(float x) { return x < 0.0f ? -x : x; }
static double __rt_math_abs_f64(double x) { return x < 0.0 ? -x : x; }
static int32_t __rt_math_min_i32(int32_t a, int32_t b) { return a < b ? a : b; }
static float __rt_math_min_f32(float a, float b) { return a < b ? a : b; }
static double __rt_math_min_f64(double a, double b) { return a < b ? a : b; }
static int32_t __rt_math_max_i32(int32_t a, int32_t b) { return a > b ? a : b; }
static float __rt_math_max_f32(float a, float b) { return a > b ? a : b; }
static double __rt_math_max_f64(double a, double b) { return a > b ? a : b; }
static int32_t __rt_math_clamp_i32(int32_t v, int32_t lo, int32_t hi) {
    if (v < lo) return lo; if (v > hi) return hi; return v;
}
static float __rt_math_clamp_f32(float v, float lo, float hi) {
    if (v < lo) return lo; if (v > hi) return hi; return v;
}
static double __rt_math_clamp_f64(double v, double lo, double hi) {
    if (v < lo) return lo; if (v > hi) return hi; return v;
}
static float __rt_math_sqrt_f32(float x) { return sqrtf(x); }
static double __rt_math_sqrt_f64(double x) { return sqrt(x); }
static float __rt_math_floor_f32(float x) { return floorf(x); }
static double __rt_math_floor_f64(double x) { return floor(x); }
static float __rt_math_ceil_f32(float x) { return ceilf(x); }
static double __rt_math_ceil_f64(double x) { return ceil(x); }
static float __rt_math_pow_f32(float a, float b) { return powf(a, b); }
static double __rt_math_pow_f64(double a, double b) { return pow(a, b); }
''' + _mapa_c_variantes()


def tareas_llvm_code(con_tareas=True, posix=None):
    """Helpers LLVM para esperar tareas vivas al liberar memoria y mapa base."""
    if posix is None:
        posix = os.name != 'nt'
    lineas = [
        '@__gen_tareas_h = internal global [4096 x ptr] zeroinitializer',
        '@__gen_tareas_n = internal global i32 0',
        '@__gen_tareas_wait_fn = internal global ptr null',
        '',
        'define void @__gen_tareas_esperar() {',
        'entry:',
        '  br label %loop',
        'loop:',
        '  %i = phi i32 [ 0, %entry ], [ %i1, %next ]',
        '  %n = load i32, ptr @__gen_tareas_n',
        '  %c = icmp slt i32 %i, %n',
        '  br i1 %c, label %body, label %done',
        'body:',
        '  %idx = sext i32 %i to i64',
        '  %p = getelementptr [4096 x ptr], ptr @__gen_tareas_h, i32 0, i64 %idx',
        '  %h = load ptr, ptr %p',
        '  %w = call i32 @WaitForSingleObject(ptr %h, i32 -1)',
        '  br label %next',
        'next:',
        '  %i1 = add i32 %i, 1',
        '  br label %loop',
        'done:',
        '  store i32 0, ptr @__gen_tareas_n',
        '  ret void',
        '}',
        '',
        'define void @__gen_tareas_apunta(ptr %h) {',
        'entry:',
        '  %n = load i32, ptr @__gen_tareas_n',
        '  %ok = icmp slt i32 %n, 4096',
        '  br i1 %ok, label %put, label %fn',
        'put:',
        '  %idx = sext i32 %n to i64',
        '  %p = getelementptr [4096 x ptr], ptr @__gen_tareas_h, i32 0, i64 %idx',
        '  store ptr %h, ptr %p',
        '  %n1 = add i32 %n, 1',
        '  store i32 %n1, ptr @__gen_tareas_n',
        '  br label %fn',
        'fn:',
        '  store ptr @__gen_tareas_esperar, ptr @__gen_tareas_wait_fn',
        '  ret void',
        '}',
        '',
        'define void @__gen_tareas_quita(ptr %h) {',
        'entry:',
        '  %n = load i32, ptr @__gen_tareas_n',
        '  br label %loop',
        'loop:',
        '  %i = phi i32 [ 0, %entry ], [ %i1, %cont ]',
        '  %c = icmp slt i32 %i, %n',
        '  br i1 %c, label %body, label %done',
        'body:',
        '  %idx = sext i32 %i to i64',
        '  %p = getelementptr [4096 x ptr], ptr @__gen_tareas_h, i32 0, i64 %idx',
        '  %v = load ptr, ptr %p',
        '  %eq = icmp eq ptr %v, %h',
        '  br i1 %eq, label %found, label %cont',
        'found:',
        '  %n1 = sub i32 %n, 1',
        '  %idx1 = sext i32 %n1 to i64',
        '  %pl = getelementptr [4096 x ptr], ptr @__gen_tareas_h, i32 0, i64 %idx1',
        '  %last = load ptr, ptr %pl',
        '  store ptr %last, ptr %p',
        '  store i32 %n1, ptr @__gen_tareas_n',
        '  ret void',
        'cont:',
        '  %i1 = add i32 %i, 1',
        '  br label %loop',
        'done:',
        '  ret void',
        '}',
        '%__rt_mapa = type { ptr, ptr, ptr, i32, i32 }',
        'define internal void @__gen_rt_mapa_zero(ptr %p, i64 %n) {',
        'entry:',
        '  br label %loop',
        'loop:',
        '  %i = phi i64 [ 0, %entry ], [ %i1, %body ]',
        '  %c = icmp slt i64 %i, %n',
        '  br i1 %c, label %body, label %done',
        'body:',
        '  %q = getelementptr i8, ptr %p, i64 %i',
        '  store i8 0, ptr %q',
        '  %i1 = add i64 %i, 1',
        '  br label %loop',
        'done:',
        '  ret void',
        '}',
        'define internal i32 @__gen_rt_mapa_hash(i32 %k) {',
        'entry:',
        '  %u = mul i32 %k, -1640531535',
        '  ret i32 %u',
        '}',
        'define ptr @__rt_mapa_nuevo() {',
        'entry:',
        '  %m = call ptr @malloc(i64 32)',
        '  %mn = icmp eq ptr %m, null',
        '  br i1 %mn, label %oom, label %ok',
        'oom:',
        '  call void @exit(i32 1)',
        '  unreachable',
        'ok:',
        '  %pks = getelementptr %__rt_mapa, ptr %m, i32 0, i32 0',
        '  %ks = call ptr @malloc(i64 128)',
        '  store ptr %ks, ptr %pks',
        '  %pvs = getelementptr %__rt_mapa, ptr %m, i32 0, i32 1',
        '  %vs = call ptr @malloc(i64 128)',
        '  store ptr %vs, ptr %pvs',
        '  %pus = getelementptr %__rt_mapa, ptr %m, i32 0, i32 2',
        '  %us = call ptr @malloc(i64 16)',
        '  store ptr %us, ptr %pus',
        '  call void @__gen_rt_mapa_zero(ptr %ks, i64 64)',
        '  call void @__gen_rt_mapa_zero(ptr %vs, i64 64)',
        '  call void @__gen_rt_mapa_zero(ptr %us, i64 16)',
        '  %pcap = getelementptr %__rt_mapa, ptr %m, i32 0, i32 3',
        '  store i32 16, ptr %pcap',
        '  %plen = getelementptr %__rt_mapa, ptr %m, i32 0, i32 4',
        '  store i32 0, ptr %plen',
        '  ret ptr %m',
        '}',
        'define internal void @__gen_rt_mapa_pon(ptr %m, i32 %k, i32 %v) {',
        'entry:',
        '  %pcap = getelementptr %__rt_mapa, ptr %m, i32 0, i32 3',
        '  %cap = load i32, ptr %pcap',
        '  %mask = sub i32 %cap, 1',
        '  %hk = call i32 @__gen_rt_mapa_hash(i32 %k)',
        '  %h0 = and i32 %hk, %mask',
        '  %pks = getelementptr %__rt_mapa, ptr %m, i32 0, i32 0',
        '  %ks = load ptr, ptr %pks',
        '  %pus = getelementptr %__rt_mapa, ptr %m, i32 0, i32 2',
        '  %us = load ptr, ptr %pus',
        '  br label %loop',
        'loop:',
        '  %h = phi i32 [ %h0, %entry ], [ %hnext, %step ]',
        '  %h64 = sext i32 %h to i64',
        '  %pu = getelementptr i8, ptr %us, i64 %h64',
        '  %u = load i8, ptr %pu',
        '  %es1 = icmp eq i8 %u, 1',
        '  br i1 %es1, label %full, label %new',
        'full:',
        '  %pk = getelementptr i32, ptr %ks, i64 %h64',
        '  %k2 = load i32, ptr %pk',
        '  %eq = icmp eq i32 %k2, %k',
        '  br i1 %eq, label %setv, label %step',
        'step:',
        '  %h1 = add i32 %h, 1',
        '  %hnext = and i32 %h1, %mask',
        '  br label %loop',
        'new:',
        '  store i8 1, ptr %pu',
        '  %pkn = getelementptr i32, ptr %ks, i64 %h64',
        '  store i32 %k, ptr %pkn',
        '  %plen = getelementptr %__rt_mapa, ptr %m, i32 0, i32 4',
        '  %ln = load i32, ptr %plen',
        '  %ln1 = add i32 %ln, 1',
        '  store i32 %ln1, ptr %plen',
        '  br label %setv',
        'setv:',
        '  %pvs = getelementptr %__rt_mapa, ptr %m, i32 0, i32 1',
        '  %vs = load ptr, ptr %pvs',
        '  %pv = getelementptr i32, ptr %vs, i64 %h64',
        '  store i32 %v, ptr %pv',
        '  ret void',
        '}',
        'define internal void @__gen_rt_mapa_crece(ptr %m) {',
        'entry:',
        '  %pks0 = getelementptr %__rt_mapa, ptr %m, i32 0, i32 0',
        '  %oks = load ptr, ptr %pks0',
        '  %pvs0 = getelementptr %__rt_mapa, ptr %m, i32 0, i32 1',
        '  %ovs = load ptr, ptr %pvs0',
        '  %pus0 = getelementptr %__rt_mapa, ptr %m, i32 0, i32 2',
        '  %ous = load ptr, ptr %pus0',
        '  %pcap = getelementptr %__rt_mapa, ptr %m, i32 0, i32 3',
        '  %ocap = load i32, ptr %pcap',
        '  %ncap = add i32 %ocap, %ocap',
        '  %ncap64 = sext i32 %ncap to i64',
        '  %nks = mul i64 %ncap64, 4',
        '  %ks = call ptr @malloc(i64 %nks)',
        '  %vs = call ptr @malloc(i64 %nks)',
        '  %us = call ptr @malloc(i64 %ncap64)',
        '  call void @__gen_rt_mapa_zero(ptr %ks, i64 %nks)',
        '  call void @__gen_rt_mapa_zero(ptr %vs, i64 %nks)',
        '  call void @__gen_rt_mapa_zero(ptr %us, i64 %ncap64)',
        '  store ptr %ks, ptr %pks0',
        '  store ptr %vs, ptr %pvs0',
        '  store ptr %us, ptr %pus0',
        '  store i32 %ncap, ptr %pcap',
        '  %plen = getelementptr %__rt_mapa, ptr %m, i32 0, i32 4',
        '  store i32 0, ptr %plen',
        '  br label %loop',
        'loop:',
        '  %i = phi i32 [ 0, %entry ], [ %i1, %cont ]',
        '  %c = icmp slt i32 %i, %ocap',
        '  br i1 %c, label %body, label %done',
        'body:',
        '  %i64 = sext i32 %i to i64',
        '  %pou = getelementptr i8, ptr %ous, i64 %i64',
        '  %u = load i8, ptr %pou',
        '  %es = icmp eq i8 %u, 1',
        '  br i1 %es, label %rehash, label %cont',
        'rehash:',
        '  %pok = getelementptr i32, ptr %oks, i64 %i64',
        '  %kk = load i32, ptr %pok',
        '  %pov = getelementptr i32, ptr %ovs, i64 %i64',
        '  %vv = load i32, ptr %pov',
        '  call void @__gen_rt_mapa_pon(ptr %m, i32 %kk, i32 %vv)',
        '  br label %cont',
        'cont:',
        '  %i1 = add i32 %i, 1',
        '  br label %loop',
        'done:',
        '  call void @free(ptr %oks)',
        '  call void @free(ptr %ovs)',
        '  call void @free(ptr %ous)',
        '  ret void',
        '}',
        'define void @__rt_mapa_insertar_i32(ptr %h, i32 %k, i32 %v) {',
        'entry:',
        '  %plen = getelementptr %__rt_mapa, ptr %h, i32 0, i32 4',
        '  %ln = load i32, ptr %plen',
        '  %ln1 = add i32 %ln, 1',
        '  %a = mul i32 %ln1, 10',
        '  %pcap = getelementptr %__rt_mapa, ptr %h, i32 0, i32 3',
        '  %cap = load i32, ptr %pcap',
        '  %b = mul i32 %cap, 7',
        '  %need = icmp sge i32 %a, %b',
        '  br i1 %need, label %grow, label %go',
        'grow:',
        '  call void @__gen_rt_mapa_crece(ptr %h)',
        '  br label %go',
        'go:',
        '  call void @__gen_rt_mapa_pon(ptr %h, i32 %k, i32 %v)',
        '  ret void',
        '}',
        'define i32 @__rt_mapa_obtener_i32(ptr %h, i32 %k) {',
        'entry:',
        '  %pcap = getelementptr %__rt_mapa, ptr %h, i32 0, i32 3',
        '  %cap = load i32, ptr %pcap',
        '  %mask = sub i32 %cap, 1',
        '  %hk = call i32 @__gen_rt_mapa_hash(i32 %k)',
        '  %h0 = and i32 %hk, %mask',
        '  %pks = getelementptr %__rt_mapa, ptr %h, i32 0, i32 0',
        '  %ks = load ptr, ptr %pks',
        '  %pus = getelementptr %__rt_mapa, ptr %h, i32 0, i32 2',
        '  %us = load ptr, ptr %pus',
        '  %pvs = getelementptr %__rt_mapa, ptr %h, i32 0, i32 1',
        '  %vs = load ptr, ptr %pvs',
        '  br label %loop',
        'loop:',
        '  %i = phi i32 [ %h0, %entry ], [ %inext, %step ]',
        '  %i64 = sext i32 %i to i64',
        '  %pu = getelementptr i8, ptr %us, i64 %i64',
        '  %u = load i8, ptr %pu',
        '  %emp = icmp eq i8 %u, 0',
        '  br i1 %emp, label %no, label %chk',
        'chk:',
        '  %es1 = icmp eq i8 %u, 1',
        '  br i1 %es1, label %full, label %step',
        'full:',
        '  %pk = getelementptr i32, ptr %ks, i64 %i64',
        '  %k2 = load i32, ptr %pk',
        '  %eq = icmp eq i32 %k2, %k',
        '  br i1 %eq, label %yes, label %step',
        'step:',
        '  %i1 = add i32 %i, 1',
        '  %inext = and i32 %i1, %mask',
        '  br label %loop',
        'yes:',
        '  %pv = getelementptr i32, ptr %vs, i64 %i64',
        '  %vv = load i32, ptr %pv',
        '  ret i32 %vv',
        'no:',
        '  ret i32 0',
        '}',
        'define i1 @__rt_mapa_contiene_i32(ptr %h, i32 %k) {',
        'entry:',
        '  %pcap = getelementptr %__rt_mapa, ptr %h, i32 0, i32 3',
        '  %cap = load i32, ptr %pcap',
        '  %mask = sub i32 %cap, 1',
        '  %hk = call i32 @__gen_rt_mapa_hash(i32 %k)',
        '  %h0 = and i32 %hk, %mask',
        '  %pks = getelementptr %__rt_mapa, ptr %h, i32 0, i32 0',
        '  %ks = load ptr, ptr %pks',
        '  %pus = getelementptr %__rt_mapa, ptr %h, i32 0, i32 2',
        '  %us = load ptr, ptr %pus',
        '  br label %loop',
        'loop:',
        '  %i = phi i32 [ %h0, %entry ], [ %inext, %step ]',
        '  %i64 = sext i32 %i to i64',
        '  %pu = getelementptr i8, ptr %us, i64 %i64',
        '  %u = load i8, ptr %pu',
        '  %emp = icmp eq i8 %u, 0',
        '  br i1 %emp, label %no, label %chk',
        'chk:',
        '  %es1 = icmp eq i8 %u, 1',
        '  br i1 %es1, label %full, label %step',
        'full:',
        '  %pk = getelementptr i32, ptr %ks, i64 %i64',
        '  %k2 = load i32, ptr %pk',
        '  %eq = icmp eq i32 %k2, %k',
        '  br i1 %eq, label %yes, label %step',
        'step:',
        '  %i1 = add i32 %i, 1',
        '  %inext = and i32 %i1, %mask',
        '  br label %loop',
        'yes:',
        '  ret i1 true',
        'no:',
        '  ret i1 false',
        '}',
        'define i32 @__rt_mapa_quitar_i32(ptr %h, i32 %k) {',
        'entry:',
        '  %pcap = getelementptr %__rt_mapa, ptr %h, i32 0, i32 3',
        '  %cap = load i32, ptr %pcap',
        '  %mask = sub i32 %cap, 1',
        '  %hk = call i32 @__gen_rt_mapa_hash(i32 %k)',
        '  %h0 = and i32 %hk, %mask',
        '  %pks = getelementptr %__rt_mapa, ptr %h, i32 0, i32 0',
        '  %ks = load ptr, ptr %pks',
        '  %pus = getelementptr %__rt_mapa, ptr %h, i32 0, i32 2',
        '  %us = load ptr, ptr %pus',
        '  %pvs = getelementptr %__rt_mapa, ptr %h, i32 0, i32 1',
        '  %vs = load ptr, ptr %pvs',
        '  br label %loop',
        'loop:',
        '  %i = phi i32 [ %h0, %entry ], [ %inext, %step ]',
        '  %i64 = sext i32 %i to i64',
        '  %pu = getelementptr i8, ptr %us, i64 %i64',
        '  %u = load i8, ptr %pu',
        '  %emp = icmp eq i8 %u, 0',
        '  br i1 %emp, label %no, label %chk',
        'chk:',
        '  %es1 = icmp eq i8 %u, 1',
        '  br i1 %es1, label %full, label %step',
        'full:',
        '  %pk = getelementptr i32, ptr %ks, i64 %i64',
        '  %k2 = load i32, ptr %pk',
        '  %eq = icmp eq i32 %k2, %k',
        '  br i1 %eq, label %yes, label %step',
        'step:',
        '  %i1 = add i32 %i, 1',
        '  %inext = and i32 %i1, %mask',
        '  br label %loop',
        'yes:',
        '  store i8 2, ptr %pu',
        '  %plen = getelementptr %__rt_mapa, ptr %h, i32 0, i32 4',
        '  %ln = load i32, ptr %plen',
        '  %ln1 = sub i32 %ln, 1',
        '  store i32 %ln1, ptr %plen',
        '  %pv = getelementptr i32, ptr %vs, i64 %i64',
        '  %vv = load i32, ptr %pv',
        '  ret i32 %vv',
        'no:',
        '  ret i32 0',
        '}',
        'define i32 @__rt_mapa_len_i32(ptr %h) {',
        'entry:',
        '  %pl = getelementptr %__rt_mapa, ptr %h, i32 0, i32 4',
        '  %l = load i32, ptr %pl',
        '  ret i32 %l',
        '}',
    ]
    texto = '\n'.join(lineas) + '\n'
    if posix and con_tareas:
        viejo = ('  %h = load ptr, ptr %p\n'
                 '  %w = call i32 @WaitForSingleObject(ptr %h, i32 -1)\n'
                 '  br label %next')
        nuevo = ('  %h = load ptr, ptr %p\n'
                 '  %tid = load i64, ptr %h\n'
                 '  %w = call i32 @pthread_join(i64 %tid, ptr null)\n'
                 '  call void @free(ptr %h)\n'
                 '  br label %next')
        texto = texto.replace(viejo, nuevo)
    if not con_tareas:
        texto = _filtra_llvm_runtime(texto, False, True, True)
    return texto


def _filtra_llvm_runtime(texto, usa_tareas, usa_canal, usa_mutex):
    """Quita funciones/tipos de runtime que el programa no usa."""
    salida = []
    lineas = texto.splitlines()
    i = 0
    while i < len(lineas):
        l = lineas[i]
        if l.startswith('%__rt_tarea') and not usa_tareas:
            i += 1
            continue
        if not usa_tareas and '@__gen_tareas' in l and not l.startswith('define '):
            i += 1
            continue
        if (l.startswith('%__rt_canal') or l.startswith('%__rt_cnodo')) and not usa_canal:
            i += 1
            continue
        if l.startswith('define '):
            bloque = [l]
            i += 1
            while i < len(lineas):
                bloque.append(lineas[i])
                if lineas[i] == '}':
                    i += 1
                    break
                i += 1
            hdr = bloque[0]
            quitar = False
            if not usa_tareas and 'tarea' in hdr:
                quitar = True
            if not usa_canal and '__rt_canal' in hdr:
                quitar = True
            if not usa_mutex and '__rt_mutex' in hdr:
                quitar = True
            if not quitar:
                salida.extend(bloque)
            continue
        salida.append(l)
        i += 1
    return '\n'.join(salida) + '\n'


_LLVM_BLOQUES_CANAL_MUTEX = {
    'define ptr @__rt_canal_nuevo() {': [
        'define ptr @__rt_canal_nuevo() {', 'entry:',
        '  %c = call ptr @malloc(i64 32)', '  %n = icmp eq ptr %c, null',
        '  br i1 %n, label %oom, label %ok', 'oom:',
        '  call void @__rt_oom_fail()', '  unreachable', 'ok:',
        '  %ph = getelementptr %__rt_canal, ptr %c, i32 0, i32 0',
        '  store ptr null, ptr %ph',
        '  %pt = getelementptr %__rt_canal, ptr %c, i32 0, i32 1',
        '  store ptr null, ptr %pt',
        '  %pn = getelementptr %__rt_canal, ptr %c, i32 0, i32 2',
        '  store i32 0, ptr %pn',
        '  %lk = call ptr @malloc(i64 4)', '  %lkn = icmp eq ptr %lk, null',
        '  br i1 %lkn, label %oom2, label %ok2', 'oom2:',
        '  call void @__rt_oom_fail()', '  unreachable', 'ok2:',
        '  store i32 0, ptr %lk',
        '  %ps = getelementptr %__rt_canal, ptr %c, i32 0, i32 3',
        '  store ptr %lk, ptr %ps', '  ret ptr %c', '}',
    ],
    'define void @__rt_canal_enviar_b64(ptr %c, i64 %v) {': [
        'define void @__rt_canal_enviar_b64(ptr %c, i64 %v) {', 'entry:',
        '  %nd = call ptr @malloc(i64 16)', '  %nul = icmp eq ptr %nd, null',
        '  br i1 %nul, label %oom, label %ok', 'oom:',
        '  call void @__rt_oom_fail()', '  unreachable', 'ok:',
        '  %pv = getelementptr %__rt_cnodo, ptr %nd, i32 0, i32 0',
        '  store i64 %v, ptr %pv',
        '  %pnx0 = getelementptr %__rt_cnodo, ptr %nd, i32 0, i32 1',
        '  store ptr null, ptr %pnx0',
        '  %ps = getelementptr %__rt_canal, ptr %c, i32 0, i32 3',
        '  %lk = load ptr, ptr %ps', '  br label %spin', 'spin:',
        '  %old = atomicrmw xchg ptr %lk, i32 1 seq_cst',
        '  %was = icmp eq i32 %old, 0',
        '  br i1 %was, label %lock, label %spin', 'lock:',
        '  %ptailp = getelementptr %__rt_canal, ptr %c, i32 0, i32 1',
        '  %tail = load ptr, ptr %ptailp', '  %hay = icmp ne ptr %tail, null',
        '  br i1 %hay, label %enlazar, label %primero', 'enlazar:',
        '  %ptailnext = getelementptr %__rt_cnodo, ptr %tail, i32 0, i32 1',
        '  store ptr %nd, ptr %ptailnext', '  br label %fin', 'primero:',
        '  %pheadp = getelementptr %__rt_canal, ptr %c, i32 0, i32 0',
        '  store atomic ptr %nd, ptr %pheadp release, align 8',
        '  br label %fin', 'fin:', '  store ptr %nd, ptr %ptailp',
        '  %pnp = getelementptr %__rt_canal, ptr %c, i32 0, i32 2',
        '  %nn = load i32, ptr %pnp', '  %nn1 = add i32 %nn, 1',
        '  store i32 %nn1, ptr %pnp',
        '  store atomic i32 0, ptr %lk seq_cst, align 4', '  ret void', '}',
    ],
    'define i64 @__rt_canal_recibir_b64(ptr %c) {': [
        'define i64 @__rt_canal_recibir_b64(ptr %c) {', 'entry:',
        '  %ps = getelementptr %__rt_canal, ptr %c, i32 0, i32 3',
        '  %lk = load ptr, ptr %ps',
        '  %pheadp = getelementptr %__rt_canal, ptr %c, i32 0, i32 0',
        '  br label %espera', 'espera:',
        '  %old = atomicrmw xchg ptr %lk, i32 1 seq_cst',
        '  %was = icmp eq i32 %old, 0',
        '  br i1 %was, label %lock, label %espera', 'lock:',
        '  %h = load ptr, ptr %pheadp', '  %vacio = icmp eq ptr %h, null',
        '  br i1 %vacio, label %soltar, label %ok', 'soltar:',
        '  store atomic i32 0, ptr %lk seq_cst, align 4', '  br label %soltar_espera',
        'soltar_espera:',
        '  %hh = load atomic ptr, ptr %pheadp acquire, align 8',
        '  %hv = icmp eq ptr %hh, null',
        '  br i1 %hv, label %soltar_espera, label %espera', 'ok:',
        '  %pv = getelementptr %__rt_cnodo, ptr %h, i32 0, i32 0',
        '  %v = load i64, ptr %pv',
        '  %pnext = getelementptr %__rt_cnodo, ptr %h, i32 0, i32 1',
        '  %nx = load ptr, ptr %pnext',
        '  store atomic ptr %nx, ptr %pheadp release, align 8',
        '  %haymas = icmp ne ptr %nx, null',
        '  br i1 %haymas, label %noreset, label %reset', 'reset:',
        '  %ptailp = getelementptr %__rt_canal, ptr %c, i32 0, i32 1',
        '  store ptr null, ptr %ptailp', '  br label %noreset', 'noreset:',
        '  %pnp = getelementptr %__rt_canal, ptr %c, i32 0, i32 2',
        '  %nn = load i32, ptr %pnp', '  %nn1 = sub i32 %nn, 1',
        '  store i32 %nn1, ptr %pnp',
        '  store atomic i32 0, ptr %lk seq_cst, align 4',
        '  call void @free(ptr %h)', '  ret i64 %v', '}',
    ],
    'define ptr @__rt_mutex_nuevo_i32(i32 %v) {': [
        'define ptr @__rt_mutex_nuevo_i32(i32 %v) {', 'entry:',
        '  %m = call ptr @malloc(i64 16)', '  %n = icmp eq ptr %m, null',
        '  br i1 %n, label %oom, label %ok', 'oom:',
        '  call void @__rt_oom_fail()', '  unreachable', 'ok:',
        '  store i32 0, ptr %m',
        '  %pv = getelementptr i8, ptr %m, i64 8',
        '  store i32 %v, ptr %pv', '  ret ptr %m', '}',
    ],
    'define i32 @__rt_mutex_cargar_i32(ptr %m) {': [
        'define i32 @__rt_mutex_cargar_i32(ptr %m) {', 'entry:',
        '  br label %spin', 'spin:',
        '  %old = atomicrmw xchg ptr %m, i32 1 seq_cst',
        '  %was = icmp eq i32 %old, 0',
        '  br i1 %was, label %lock, label %spin', 'lock:',
        '  %pv = getelementptr i8, ptr %m, i64 8',
        '  %r = load i32, ptr %pv',
        '  store atomic i32 0, ptr %m seq_cst, align 4', '  ret i32 %r', '}',
    ],
    'define void @__rt_mutex_guardar_i32(ptr %m, i32 %v) {': [
        'define void @__rt_mutex_guardar_i32(ptr %m, i32 %v) {', 'entry:',
        '  br label %spin', 'spin:',
        '  %old = atomicrmw xchg ptr %m, i32 1 seq_cst',
        '  %was = icmp eq i32 %old, 0',
        '  br i1 %was, label %lock, label %spin', 'lock:',
        '  %pv = getelementptr i8, ptr %m, i64 8',
        '  store i32 %v, ptr %pv',
        '  store atomic i32 0, ptr %m seq_cst, align 4', '  ret void', '}',
    ],
}

_LLVM_BLOQUES_TAREAS_POSIX = {
    'define i32 @__gen_rt_tarea_proc(ptr %p) {': [
        'define ptr @__gen_rt_tarea_proc(ptr %p) {', 'entry:',
        '  %pfn = getelementptr %__rt_tarea, ptr %p, i32 0, i32 1',
        '  %fn = load ptr, ptr %pfn', '  %r = call i32 %fn()',
        '  %pres = getelementptr %__rt_tarea, ptr %p, i32 0, i32 2',
        '  store i32 %r, ptr %pres', '  ret ptr null', '}',
    ],
    'define i32 @__gen_rt_tarea_proc1(ptr %p) {': [
        'define ptr @__gen_rt_tarea_proc1(ptr %p) {', 'entry:',
        '  %pfn = getelementptr %__rt_tarea1, ptr %p, i32 0, i32 1',
        '  %fn = load ptr, ptr %pfn',
        '  %parg = getelementptr %__rt_tarea1, ptr %p, i32 0, i32 3',
        '  %arg = load i32, ptr %parg', '  %r = call i32 %fn(i32 %arg)',
        '  %pres = getelementptr %__rt_tarea1, ptr %p, i32 0, i32 2',
        '  store i32 %r, ptr %pres', '  ret ptr null', '}',
    ],
    'define ptr @__rt_tarea_lanzar_i32(ptr %fnp) {': [
        'define ptr @__rt_tarea_lanzar_i32(ptr %fnp) {', 'entry:',
        '  %t = call ptr @malloc(i64 24)', '  %tn = icmp eq ptr %t, null',
        '  br i1 %tn, label %oom, label %ok', 'oom:',
        '  call void @__rt_oom_fail()', '  unreachable', 'ok:',
        '  %pf = getelementptr %__rt_tarea, ptr %t, i32 0, i32 1',
        '  store ptr %fnp, ptr %pf',
        '  %pr = getelementptr %__rt_tarea, ptr %t, i32 0, i32 2',
        '  store i32 0, ptr %pr', '  %tidp = call ptr @malloc(i64 8)',
        '  %tidn = icmp eq ptr %tidp, null',
        '  br i1 %tidn, label %oom2, label %ok2', 'oom2:',
        '  call void @__rt_oom_fail()', '  unreachable', 'ok2:',
        '  %rc = call i32 @pthread_create(ptr %tidp, ptr null, ptr @__gen_rt_tarea_proc, ptr %t)',
        '  %rcn = icmp ne i32 %rc, 0',
        '  br i1 %rcn, label %fail, label %ok3', 'fail:',
        '  call void @__rt_oom_fail()', '  unreachable', 'ok3:',
        '  %ph = getelementptr %__rt_tarea, ptr %t, i32 0, i32 0',
        '  store ptr %tidp, ptr %ph',
        '  call void @__gen_tareas_apunta(ptr %tidp)', '  ret ptr %t', '}',
    ],
    'define i32 @__rt_tarea_esperar_i32(ptr %t) {': [
        'define i32 @__rt_tarea_esperar_i32(ptr %t) {', 'entry:',
        '  %ph = getelementptr %__rt_tarea, ptr %t, i32 0, i32 0',
        '  %tidp = load ptr, ptr %ph',
        '  call void @__gen_tareas_quita(ptr %tidp)',
        '  %tid = load i64, ptr %tidp',
        '  %wr = call i32 @pthread_join(i64 %tid, ptr null)',
        '  call void @free(ptr %tidp)',
        '  %pr = getelementptr %__rt_tarea, ptr %t, i32 0, i32 2',
        '  %r = load i32, ptr %pr', '  call void @free(ptr %t)',
        '  ret i32 %r', '}',
    ],
    'define ptr @__rt_tarea_lanzar_arg_i32(ptr %fnp, i32 %arg) {': [
        'define ptr @__rt_tarea_lanzar_arg_i32(ptr %fnp, i32 %arg) {', 'entry:',
        '  %t = call ptr @malloc(i64 24)', '  %tn = icmp eq ptr %t, null',
        '  br i1 %tn, label %oom, label %ok', 'oom:',
        '  call void @__rt_oom_fail()', '  unreachable', 'ok:',
        '  %pf = getelementptr %__rt_tarea1, ptr %t, i32 0, i32 1',
        '  store ptr %fnp, ptr %pf',
        '  %pr = getelementptr %__rt_tarea1, ptr %t, i32 0, i32 2',
        '  store i32 0, ptr %pr',
        '  %pa = getelementptr %__rt_tarea1, ptr %t, i32 0, i32 3',
        '  store i32 %arg, ptr %pa', '  %tidp = call ptr @malloc(i64 8)',
        '  %tidn = icmp eq ptr %tidp, null',
        '  br i1 %tidn, label %oom2, label %ok2', 'oom2:',
        '  call void @__rt_oom_fail()', '  unreachable', 'ok2:',
        '  %rc = call i32 @pthread_create(ptr %tidp, ptr null, ptr @__gen_rt_tarea_proc1, ptr %t)',
        '  %rcn = icmp ne i32 %rc, 0',
        '  br i1 %rcn, label %fail, label %ok3', 'fail:',
        '  call void @__rt_oom_fail()', '  unreachable', 'ok3:',
        '  %ph = getelementptr %__rt_tarea1, ptr %t, i32 0, i32 0',
        '  store ptr %tidp, ptr %ph',
        '  call void @__gen_tareas_apunta(ptr %tidp)', '  ret ptr %t', '}',
    ],
}


def _reemplaza_bloques_llvm(texto, reemplazos):
    salida = []
    lineas = texto.splitlines()
    i = 0
    while i < len(lineas):
        l = lineas[i]
        if l.startswith('define '):
            bloque = [l]
            i += 1
            while i < len(lineas):
                bloque.append(lineas[i])
                if lineas[i] == '}':
                    i += 1
                    break
                i += 1
            hdr = bloque[0]
            nuevo = None
            for clave, bloque_nuevo in reemplazos.items():
                if hdr.startswith(clave):
                    nuevo = bloque_nuevo
                    break
            salida.extend(nuevo if nuevo is not None else bloque)
            continue
        salida.append(l)
        i += 1
    return '\n'.join(salida) + '\n'


def rt_llvm_code(ir_texto=None, posix=None):
    """Declaraciones, tipos y definiciones LLVM IR de los helpers __rt_*."""
    if posix is None:
        posix = os.name != 'nt'
    if ir_texto is None:
        usa_tareas = usa_canal = usa_mutex = True
    else:
        usa_tareas = '__rt_tarea_' in ir_texto
        usa_canal = '__rt_canal_' in ir_texto
        usa_mutex = '__rt_mutex_' in ir_texto
    lineas = [
        '%__rt_buf = type { ptr, i32, i32 }',
        '%__rt_vec = type { ptr, i32, i32 }',
        '%__rt_canal = type { ptr, ptr, i32, ptr }',
        '%__rt_tarea = type { ptr, ptr, i32 }',
        '%__rt_tarea1 = type { ptr, ptr, i32, i32 }',
        '%__rt_cnodo = type { i64, ptr }',
        '@__rt_last_error = global i32 0',
        '@.rt_empty = private constant [1 x i8] c"\\00"',
        '@.rt_mode_rb = private constant [3 x i8] c"rb\\00"',
        '@.rt_mode_wb = private constant [3 x i8] c"wb\\00"',
        '@.rt_mode_ab = private constant [3 x i8] c"ab\\00"',
        _cstr_llvm('.rt_msg_bounds', 'PANIC: indice fuera de limites'),
        _cstr_llvm('.rt_msg_vec_empty', 'PANIC: vector vacio'),
        _cstr_llvm('.rt_msg_canal_empty', 'PANIC: canal vacio'),
        _cstr_llvm('.rt_msg_oom', 'PANIC: sin memoria'),
        '@.rt_fmt_i32 = private constant [3 x i8] c"%d\\00"',
        'declare ptr @realloc(ptr, i64)',
        'declare void @free(ptr)',
        'declare i64 @strlen(ptr)',
        'declare i32 @strcmp(ptr, ptr)',
        'declare i32 @memcmp(ptr, ptr, i64)',
        'declare i64 @strtol(ptr, ptr, i32)',
        'declare i32 @llvm.fshr.i32(i32, i32, i32)',
        'declare double @strtod(ptr, ptr)',
        'declare ptr @strstr(ptr, ptr)',
        'declare ptr @memcpy(ptr, ptr, i64)',
        'declare i32 @snprintf(ptr, i64, ptr, ...)',
        'declare i32 @isspace(i32)',
        'declare ptr @fopen(ptr, ptr)',
        'declare i64 @fread(ptr, i64, i64, ptr)',
        'declare i64 @fwrite(ptr, i64, i64, ptr)',
        'declare i32 @fclose(ptr)',
        'declare i32 @fseek(ptr, i64, i32)',
        'declare i64 @ftell(ptr)',
        'declare i32 @remove(ptr)',
        'define void @__rt_oom_fail() {',
        'entry:',
        '  %r = call i32 (ptr, ...) @printf(ptr @.rt_msg_oom)',
        '  call void @exit(i32 1)',
        '  unreachable',
        '}',
        'define void @__rt_bounds_fail() {',
        'entry:',
        '  %r = call i32 (ptr, ...) @printf(ptr @.rt_msg_bounds)',
        '  call void @exit(i32 1)',
        '  unreachable',
        '}',
        'define void @__rt_empty_fail() {',
        'entry:',
        '  %r = call i32 (ptr, ...) @printf(ptr @.rt_msg_vec_empty)',
        '  call void @exit(i32 1)',
        '  unreachable',
        '}',
        'define void @__rt_canal_empty_fail() {',
        'entry:',
        '  %r = call i32 (ptr, ...) @printf(ptr @.rt_msg_canal_empty)',
        '  call void @exit(i32 1)',
        '  unreachable',
        '}',
        'define ptr @__rt_canal_nuevo() {',
        'entry:',
        '  %c = call ptr @malloc(i64 32)',
        '  %n = icmp eq ptr %c, null',
        '  br i1 %n, label %oom, label %ok',
        'oom:',
        '  call void @__rt_oom_fail()',
        '  unreachable',
        'ok:',
        '  %ph = getelementptr %__rt_canal, ptr %c, i32 0, i32 0',
        '  store ptr null, ptr %ph',
        '  %pt = getelementptr %__rt_canal, ptr %c, i32 0, i32 1',
        '  store ptr null, ptr %pt',
        '  %pn = getelementptr %__rt_canal, ptr %c, i32 0, i32 2',
        '  store i32 0, ptr %pn',
        '  %sy = call ptr @malloc(i64 16)',
        '  %syn = icmp eq ptr %sy, null',
        '  br i1 %syn, label %oom2, label %ok2',
        'oom2:',
        '  call void @__rt_oom_fail()',
        '  unreachable',
        'ok2:',
        '  call void @InitializeSRWLock(ptr %sy)',
        '  %cvp = getelementptr i8, ptr %sy, i64 8',
        '  call void @InitializeConditionVariable(ptr %cvp)',
        '  %ps = getelementptr %__rt_canal, ptr %c, i32 0, i32 3',
        '  store ptr %sy, ptr %ps',
        '  ret ptr %c',
        '}',
        'define void @__rt_canal_enviar_b64(ptr %c, i64 %v) {',
        'entry:',
        '  %nd = call ptr @malloc(i64 16)',
        '  %nul = icmp eq ptr %nd, null',
        '  br i1 %nul, label %oom, label %ok',
        'oom:',
        '  call void @__rt_oom_fail()',
        '  unreachable',
        'ok:',
        '  %pv = getelementptr %__rt_cnodo, ptr %nd, i32 0, i32 0',
        '  store i64 %v, ptr %pv',
        '  %pnx0 = getelementptr %__rt_cnodo, ptr %nd, i32 0, i32 1',
        '  store ptr null, ptr %pnx0',
        '  %ps = getelementptr %__rt_canal, ptr %c, i32 0, i32 3',
        '  %sy = load ptr, ptr %ps',
        '  call void @AcquireSRWLockExclusive(ptr %sy)',
        '  %ptailp = getelementptr %__rt_canal, ptr %c, i32 0, i32 1',
        '  %tail = load ptr, ptr %ptailp',
        '  %hay = icmp ne ptr %tail, null',
        '  br i1 %hay, label %enlazar, label %primero',
        'enlazar:',
        '  %ptailnext = getelementptr %__rt_cnodo, ptr %tail, i32 0, i32 1',
        '  store ptr %nd, ptr %ptailnext',
        '  br label %fin',
        'primero:',
        '  %pheadp = getelementptr %__rt_canal, ptr %c, i32 0, i32 0',
        '  store ptr %nd, ptr %pheadp',
        '  br label %fin',
        'fin:',
        '  store ptr %nd, ptr %ptailp',
        '  %pnp = getelementptr %__rt_canal, ptr %c, i32 0, i32 2',
        '  %nn = load i32, ptr %pnp',
        '  %nn1 = add i32 %nn, 1',
        '  store i32 %nn1, ptr %pnp',
        '  call void @ReleaseSRWLockExclusive(ptr %sy)',
        '  %cvp = getelementptr i8, ptr %sy, i64 8',
        '  call void @WakeConditionVariable(ptr %cvp)',
        '  ret void',
        '}',
        'define i64 @__rt_canal_recibir_b64(ptr %c) {',
        'entry:',
        '  %ps = getelementptr %__rt_canal, ptr %c, i32 0, i32 3',
        '  %sy = load ptr, ptr %ps',
        '  call void @AcquireSRWLockExclusive(ptr %sy)',
        '  %cvp = getelementptr i8, ptr %sy, i64 8',
        '  br label %espera',
        'espera:',
        '  %pheadp = getelementptr %__rt_canal, ptr %c, i32 0, i32 0',
        '  %h = load ptr, ptr %pheadp',
        '  %vacio = icmp eq ptr %h, null',
        '  br i1 %vacio, label %dormir, label %ok',
        'dormir:',
        '  %wr = call i32 @SleepConditionVariableSRW(ptr %cvp, ptr %sy, i32 -1, i32 0)',
        '  br label %espera',
        'ok:',
        '  %pv = getelementptr %__rt_cnodo, ptr %h, i32 0, i32 0',
        '  %v = load i64, ptr %pv',
        '  %pnext = getelementptr %__rt_cnodo, ptr %h, i32 0, i32 1',
        '  %nx = load ptr, ptr %pnext',
        '  store ptr %nx, ptr %pheadp',
        '  %haymas = icmp ne ptr %nx, null',
        '  br i1 %haymas, label %noreset, label %reset',
        'reset:',
        '  %ptailp = getelementptr %__rt_canal, ptr %c, i32 0, i32 1',
        '  store ptr null, ptr %ptailp',
        '  br label %noreset',
        'noreset:',
        '  %pnp = getelementptr %__rt_canal, ptr %c, i32 0, i32 2',
        '  %nn = load i32, ptr %pnp',
        '  %nn1 = sub i32 %nn, 1',
        '  store i32 %nn1, ptr %pnp',
        '  call void @ReleaseSRWLockExclusive(ptr %sy)',
        '  call void @free(ptr %h)',
        '  ret i64 %v',
        '}',
        'define void @__rt_canal_enviar_i32(ptr %c, i32 %v) {',
        'entry:',
        '  %v64 = sext i32 %v to i64',
        '  call void @__rt_canal_enviar_b64(ptr %c, i64 %v64)',
        '  ret void',
        '}',
        'define void @__rt_canal_enviar_str(ptr %c, ptr %v) {',
        'entry:',
        '  %v64 = ptrtoint ptr %v to i64',
        '  call void @__rt_canal_enviar_b64(ptr %c, i64 %v64)',
        '  ret void',
        '}',
        'define void @__rt_canal_enviar_f64(ptr %c, double %v) {',
        'entry:',
        '  %v64 = bitcast double %v to i64',
        '  call void @__rt_canal_enviar_b64(ptr %c, i64 %v64)',
        '  ret void',
        '}',
        'define void @__rt_canal_enviar_f32(ptr %c, float %v) {',
        'entry:',
        '  %vd = fpext float %v to double',
        '  %v64 = bitcast double %vd to i64',
        '  call void @__rt_canal_enviar_b64(ptr %c, i64 %v64)',
        '  ret void',
        '}',
        'define i32 @__rt_canal_recibir_i32(ptr %c) {',
        'entry:',
        '  %r64 = call i64 @__rt_canal_recibir_b64(ptr %c)',
        '  %r = trunc i64 %r64 to i32',
        '  ret i32 %r',
        '}',
        'define ptr @__rt_canal_recibir_str(ptr %c) {',
        'entry:',
        '  %r64 = call i64 @__rt_canal_recibir_b64(ptr %c)',
        '  %r = inttoptr i64 %r64 to ptr',
        '  ret ptr %r',
        '}',
        'define double @__rt_canal_recibir_f64(ptr %c) {',
        'entry:',
        '  %r64 = call i64 @__rt_canal_recibir_b64(ptr %c)',
        '  %r = bitcast i64 %r64 to double',
        '  ret double %r',
        '}',
        'define float @__rt_canal_recibir_f32(ptr %c) {',
        'entry:',
        '  %r64 = call i64 @__rt_canal_recibir_b64(ptr %c)',
        '  %rd = bitcast i64 %r64 to double',
        '  %r = fptrunc double %rd to float',
        '  ret float %r',
        '}',
        'define ptr @__rt_atomico_nuevo_i32(i32 %v) {',
        'entry:',
        '  %p = call ptr @malloc(i64 4)',
        '  %n = icmp eq ptr %p, null',
        '  br i1 %n, label %oom, label %ok',
        'oom:',
        '  call void @__rt_oom_fail()',
        '  unreachable',
        'ok:',
        '  store atomic i32 %v, ptr %p seq_cst, align 4',
        '  ret ptr %p',
        '}',
        'define void @__rt_atomico_sumar_i32(ptr %p, i32 %v) {',
        'entry:',
        '  %old = atomicrmw add ptr %p, i32 %v seq_cst',
        '  ret void',
        '}',
        'define i32 @__rt_atomico_cargar_i32(ptr %p) {',
        'entry:',
        '  %xa = load atomic i32, ptr %p seq_cst, align 4',
        '  ret i32 %xa',
        '}',
        'define i32 @__rt_atomico_cargar_relajado_i32(ptr %p) {',
        'entry:',
        '  %xa = load atomic i32, ptr %p monotonic, align 4',
        '  ret i32 %xa',
        '}',
        'define i32 @__rt_atomico_cargar_adquirir_i32(ptr %p) {',
        'entry:',
        '  %xa = load atomic i32, ptr %p acquire, align 4',
        '  ret i32 %xa',
        '}',
        'define void @__rt_atomico_guardar_i32(ptr %p, i32 %v) {',
        'entry:',
        '  store atomic i32 %v, ptr %p seq_cst, align 4',
        '  ret void',
        '}',
        'define void @__rt_atomico_guardar_liberar_i32(ptr %p, i32 %v) {',
        'entry:',
        '  store atomic i32 %v, ptr %p release, align 4',
        '  ret void',
        '}',
        'define void @__rt_atomico_sumar_relajado_i32(ptr %p, i32 %v) {',
        'entry:',
        '  %old = atomicrmw add ptr %p, i32 %v monotonic',
        '  ret void',
        '}',
        'define ptr @__rt_strdup(ptr %s) {',
        'entry:',
        '  %isnull = icmp eq ptr %s, null',
        '  br i1 %isnull, label %empty, label %copy',
        'empty:',
        '  %ep = getelementptr i8, ptr @.rt_empty, i64 0',
        '  br label %done',
        'copy:',
        '  %n = call i64 @strlen(ptr %s)',
        '  %n1 = add i64 %n, 1',
        '  %mem = call ptr @malloc(i64 %n1)',
        '  %oom = icmp eq ptr %mem, null',
        '  br i1 %oom, label %fail, label %docopy',
        'fail:',
        '  call void @__rt_oom_fail()',
        '  unreachable',
        'docopy:',
        '  %cp = call ptr @memcpy(ptr %mem, ptr %s, i64 %n1)',
        '  br label %done',
        'done:',
        '  %res = phi ptr [ %ep, %empty ], [ %cp, %docopy ]',
        '  ret ptr %res',
        '}',
        # ---- buffer
        'define ptr @__rt_buf_nuevo() {',
        'entry:',
        '  %b = call ptr @malloc(i64 16)',
        '  %bo = icmp eq ptr %b, null',
        '  br i1 %bo, label %fail, label %ok',
        'fail:',
        '  call void @__rt_oom_fail()',
        '  unreachable',
        'ok:',
        '  %d = call ptr @malloc(i64 8)',
        '  %do = icmp eq ptr %d, null',
        '  br i1 %do, label %fail2, label %init',
        'fail2:',
        '  call void @__rt_oom_fail()',
        '  unreachable',
        'init:',
        '  store i8 0, ptr %d',
        '  %p0 = getelementptr %__rt_buf, ptr %b, i32 0, i32 0',
        '  %p1 = getelementptr %__rt_buf, ptr %b, i32 0, i32 1',
        '  %p2 = getelementptr %__rt_buf, ptr %b, i32 0, i32 2',
        '  store ptr %d, ptr %p0',
        '  store i32 0, ptr %p1',
        '  store i32 8, ptr %p2',
        '  ret ptr %b',
        '}',
        'define void @__gen_rt_buf_ensure(ptr %b, i32 %need) {',
        'entry:',
        '  %pcap = getelementptr %__rt_buf, ptr %b, i32 0, i32 2',
        '  %cap = load i32, ptr %pcap',
        '  %ok = icmp sle i32 %need, %cap',
        '  br i1 %ok, label %ret, label %grow',
        'grow:',
        '  %nz = icmp ne i32 %cap, 0',
        '  %base = select i1 %nz, i32 %cap, i32 8',
        '  br label %loop',
        'loop:',
        '  %c = phi i32 [ %base, %grow ], [ %c2, %cont ]',
        '  %enough = icmp sge i32 %c, %need',
        '  br i1 %enough, label %ready, label %next',
        'next:',
        '  %lim = icmp sgt i32 %c, 1073741823',
        '  br i1 %lim, label %fail, label %cont',
        'cont:',
        '  %c2 = add i32 %c, %c',
        '  br label %loop',
        'fail:',
        '  call void @__rt_oom_fail()',
        '  unreachable',
        'ready:',
        '  %pdata = getelementptr %__rt_buf, ptr %b, i32 0, i32 0',
        '  %old = load ptr, ptr %pdata',
        '  %c64 = sext i32 %c to i64',
        '  %nd = call ptr @realloc(ptr %old, i64 %c64)',
        '  %ndo = icmp eq ptr %nd, null',
        '  br i1 %ndo, label %fail2, label %set',
        'fail2:',
        '  call void @__rt_oom_fail()',
        '  unreachable',
        'set:',
        '  store ptr %nd, ptr %pdata',
        '  store i32 %c, ptr %pcap',
        '  br label %ret',
        'ret:',
        '  ret void',
        '}',
        'define void @__rt_buf_push_str(ptr %b, ptr %s) {',
        'entry:',
        '  %sn = icmp eq ptr %s, null',
        '  br i1 %sn, label %ret, label %go',
        'go:',
        '  %plen = getelementptr %__rt_buf, ptr %b, i32 0, i32 1',
        '  %plen2 = getelementptr %__rt_buf, ptr %b, i32 0, i32 1',
        '  %len = load i32, ptr %plen',
        '  %sl64 = call i64 @strlen(ptr %s)',
        '  %sl = trunc i64 %sl64 to i32',
        '  %newlen = add i32 %len, %sl',
        '  %need = add i32 %newlen, 1',
        '  call void @__gen_rt_buf_ensure(ptr %b, i32 %need)',
        '  %pdata = getelementptr %__rt_buf, ptr %b, i32 0, i32 0',
        '  %data = load ptr, ptr %pdata',
        '  %off = sext i32 %len to i64',
        '  %dst = getelementptr i8, ptr %data, i64 %off',
        '  %n64 = zext i32 %sl to i64',
        '  call void @memcpy(ptr %dst, ptr %s, i64 %n64)',
        '  %noff = sext i32 %newlen to i64',
        '  %nul = getelementptr i8, ptr %data, i64 %noff',
        '  store i8 0, ptr %nul',
        '  store i32 %newlen, ptr %plen2',
        '  br label %ret',
        'ret:',
        '  ret void',
        '}',
        'define void @__rt_buf_push_char(ptr %b, i32 %c) {',
        'entry:',
        '  %plen = getelementptr %__rt_buf, ptr %b, i32 0, i32 1',
        '  %len = load i32, ptr %plen',
        '  %need = add i32 %len, 2',
        '  call void @__gen_rt_buf_ensure(ptr %b, i32 %need)',
        '  %pdata = getelementptr %__rt_buf, ptr %b, i32 0, i32 0',
        '  %data = load ptr, ptr %pdata',
        '  %off = sext i32 %len to i64',
        '  %dst = getelementptr i8, ptr %data, i64 %off',
        '  %cb = trunc i32 %c to i8',
        '  store i8 %cb, ptr %dst',
        '  %newlen = add i32 %len, 1',
        '  %noff = sext i32 %newlen to i64',
        '  %nul = getelementptr i8, ptr %data, i64 %noff',
        '  store i8 0, ptr %nul',
        '  store i32 %newlen, ptr %plen',
        '  ret void',
        '}',
        'define ptr @__rt_buf_desde(ptr %s) {',
        'entry:',
        '  %b = call ptr @__rt_buf_nuevo()',
        '  call void @__rt_buf_push_str(ptr %b, ptr %s)',
        '  ret ptr %b',
        '}',
        'define i32 @__rt_buf_len(ptr %b) {',
        'entry:',
        '  %p = getelementptr %__rt_buf, ptr %b, i32 0, i32 1',
        '  %n = load i32, ptr %p',
        '  ret i32 %n',
        '}',
        'define void @__rt_buf_limpiar(ptr %b) {',
        'entry:',
        '  %pdata = getelementptr %__rt_buf, ptr %b, i32 0, i32 0',
        '  %data = load ptr, ptr %pdata',
        '  %nn = icmp ne ptr %data, null',
        '  br i1 %nn, label %clr, label %nolim',
        'clr:',
        '  store i8 0, ptr %data',
        '  br label %nolim',
        'nolim:',
        '  %plen = getelementptr %__rt_buf, ptr %b, i32 0, i32 1',
        '  store i32 0, ptr %plen',
        '  ret void',
        '}',
        'define void @__rt_buf_pon(ptr %b, ptr %s) {',
        'entry:',
        '  call void @__rt_buf_limpiar(ptr %b)',
        '  call void @__rt_buf_push_str(ptr %b, ptr %s)',
        '  ret void',
        '}',
        'define ptr @__rt_buf_a_str(ptr %b) {',
        'entry:',
        '  %pdata = getelementptr %__rt_buf, ptr %b, i32 0, i32 0',
        '  %data = load ptr, ptr %pdata',
        '  %r = call ptr @__rt_strdup(ptr %data)',
        '  ret ptr %r',
        '}',
        'define i1 @__rt_buf_contiene(ptr %b, ptr %s) {',
        'entry:',
        '  %pdata = getelementptr %__rt_buf, ptr %b, i32 0, i32 0',
        '  %data = load ptr, ptr %pdata',
        '  %n1 = icmp eq ptr %data, null',
        '  %n2 = icmp eq ptr %s, null',
        '  %n = or i1 %n1, %n2',
        '  br i1 %n, label %no, label %busc',
        'busc:',
        '  %f = call ptr @strstr(ptr %data, ptr %s)',
        '  %r = icmp ne ptr %f, null',
        '  ret i1 %r',
        'no:',
        '  ret i1 false',
        '}',
        'define i1 @__rt_buf_igual(ptr %b, ptr %s) {',
        'entry:',
        '  %sn = icmp eq ptr %s, null',
        '  br i1 %sn, label %no, label %cmp',
        'cmp:',
        '  %pdata = getelementptr %__rt_buf, ptr %b, i32 0, i32 0',
        '  %data = load ptr, ptr %pdata',
        '  %dn = icmp eq ptr %data, null',
        '  br i1 %dn, label %no, label %real',
        'real:',
        '  %c = call i32 @strcmp(ptr %data, ptr %s)',
        '  %eq = icmp eq i32 %c, 0',
        '  ret i1 %eq',
        'no:',
        '  ret i1 false',
        '}',
        'define i1 @__rt_buf_vacio(ptr %b) {',
        'entry:',
        '  %p = getelementptr %__rt_buf, ptr %b, i32 0, i32 1',
        '  %n = load i32, ptr %p',
        '  %r = icmp eq i32 %n, 0',
        '  ret i1 %r',
        '}',
        'define ptr @__rt_buf_char_en(ptr %b, i32 %i) {',
        'entry:',
        '  %pl = getelementptr %__rt_buf, ptr %b, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %neg = icmp slt i32 %i, 0',
        '  %big = icmp sge i32 %i, %len',
        '  %bad = or i1 %neg, %big',
        '  br i1 %bad, label %fail, label %ok',
        'fail:',
        '  call void @__rt_bounds_fail()',
        '  unreachable',
        'ok:',
        '  %pd = getelementptr %__rt_buf, ptr %b, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %off = sext i32 %i to i64',
        '  %src = getelementptr i8, ptr %data, i64 %off',
        '  %ch = load i8, ptr %src',
        '  %r = call ptr @malloc(i64 2)',
        '  %ro = icmp eq ptr %r, null',
        '  br i1 %ro, label %fail2, label %put',
        'fail2:',
        '  call void @__rt_oom_fail()',
        '  unreachable',
        'put:',
        '  store i8 %ch, ptr %r',
        '  %r1 = getelementptr i8, ptr %r, i64 1',
        '  store i8 0, ptr %r1',
        '  ret ptr %r',
        '}',
        'define void @__rt_buf_libre(ptr %b) {',
        'entry:',
        '  %pn = icmp ne ptr %b, null',
        '  br i1 %pn, label %yes, label %fin',
        'yes:',
        '  %pd = getelementptr %__rt_buf, ptr %b, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  call void @free(ptr %data)',
        '  call void @free(ptr %b)',
        '  br label %fin',
        'fin:',
        '  ret void',
        '}',
        'define ptr @__rt_buf_clone(ptr %b) {',
        'entry:',
        '  %pn = icmp eq ptr %b, null',
        '  br i1 %pn, label %empty, label %go',
        'empty:',
        '  %e = call ptr @__rt_buf_nuevo()',
        '  ret ptr %e',
        'go:',
        '  %pd = getelementptr %__rt_buf, ptr %b, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %dn = icmp eq ptr %data, null',
        '  %src = select i1 %dn, ptr @.rt_empty, ptr %data',
        '  %r = call ptr @__rt_buf_desde(ptr %src)',
        '  ret ptr %r',
        '}',
        'define i1 @__rt_str_eq(ptr %a, ptr %b) {',
        'entry:',
        '  %same = icmp eq ptr %a, %b',
        '  br i1 %same, label %yes, label %differ',
        'differ:',
        '  %na = icmp eq ptr %a, null',
        '  %nb = icmp eq ptr %b, null',
        '  %any = or i1 %na, %nb',
        '  br i1 %any, label %no, label %cmp',
        'cmp:',
        '  %c = call i32 @strcmp(ptr %a, ptr %b)',
        '  %eq = icmp eq i32 %c, 0',
        '  ret i1 %eq',
        'yes:',
        '  ret i1 true',
        'no:',
        '  ret i1 false',
        '}',
        'define i32 @__rt_str_len(ptr %s) {',
        'entry:',
        '  %n = icmp eq ptr %s, null',
        '  br i1 %n, label %zero, label %real',
        'zero:',
        '  ret i32 0',
        'real:',
        '  %l = call i64 @strlen(ptr %s)',
        '  %r = trunc i64 %l to i32',
        '  ret i32 %r',
        '}',
        'define ptr @__rt_buf_substr(ptr %b, i32 %ini, i32 %largo) {',
        'entry:',
        '  %pl = getelementptr %__rt_buf, ptr %b, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %neg1 = icmp slt i32 %ini, 0',
        '  %neg2 = icmp slt i32 %largo, 0',
        '  %big1 = icmp sgt i32 %ini, %len',
        '  %rem = sub i32 %len, %ini',
        '  %big2 = icmp sgt i32 %largo, %rem',
        '  %b1 = or i1 %neg1, %neg2',
        '  %b2 = or i1 %big1, %big2',
        '  %bad = or i1 %b1, %b2',
        '  br i1 %bad, label %fail, label %ok',
        'fail:',
        '  call void @__rt_bounds_fail()',
        '  unreachable',
        'ok:',
        '  %pd = getelementptr %__rt_buf, ptr %b, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %off = sext i32 %ini to i64',
        '  %src = getelementptr i8, ptr %data, i64 %off',
        '  %l64 = sext i32 %largo to i64',
        '  %sz = add i64 %l64, 1',
        '  %r = call ptr @malloc(i64 %sz)',
        '  %ro = icmp eq ptr %r, null',
        '  br i1 %ro, label %fail2, label %copy',
        'fail2:',
        '  call void @__rt_oom_fail()',
        '  unreachable',
        'copy:',
        '  %cp = call ptr @memcpy(ptr %r, ptr %src, i64 %l64)',
        '  %end = getelementptr i8, ptr %r, i64 %l64',
        '  store i8 0, ptr %end',
        '  ret ptr %r',
        '}',
        'define ptr @__rt_buf_trim(ptr %b) {',
        'entry:',
        '  %pd = getelementptr %__rt_buf, ptr %b, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %pl = getelementptr %__rt_buf, ptr %b, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  br label %front',
        'front:',
        '  %i = phi i32 [ 0, %entry ], [ %i2, %fnext ]',
        '  %fcond = icmp slt i32 %i, %len',
        '  br i1 %fcond, label %fcheck, label %backinit',
        'fcheck:',
        '  %foff = sext i32 %i to i64',
        '  %fp = getelementptr i8, ptr %data, i64 %foff',
        '  %fc = load i8, ptr %fp',
        '  %fcz = zext i8 %fc to i32',
        '  %fsp = call i32 @isspace(i32 %fcz)',
        '  %fisws = icmp ne i32 %fsp, 0',
        '  br i1 %fisws, label %fnext, label %backinit',
        'fnext:',
        '  %i2 = add i32 %i, 1',
        '  br label %front',
        'backinit:',
        '  br label %back',
        'back:',
        '  %j = phi i32 [ %len, %backinit ], [ %j2, %bnext ]',
        '  %bcond = icmp sgt i32 %j, %i',
        '  br i1 %bcond, label %bcheck, label %alloc',
        'bcheck:',
        '  %j1 = sub i32 %j, 1',
        '  %boff = sext i32 %j1 to i64',
        '  %bp = getelementptr i8, ptr %data, i64 %boff',
        '  %bc = load i8, ptr %bp',
        '  %bcz = zext i8 %bc to i32',
        '  %bsp = call i32 @isspace(i32 %bcz)',
        '  %bisws = icmp ne i32 %bsp, 0',
        '  br i1 %bisws, label %bnext, label %alloc',
        'bnext:',
        '  %j2 = sub i32 %j, 1',
        '  br label %back',
        'alloc:',
        '  %n = sub i32 %j, %i',
        '  %n64 = sext i32 %n to i64',
        '  %size = add i64 %n64, 1',
        '  %r = call ptr @malloc(i64 %size)',
        '  %ro = icmp eq ptr %r, null',
        '  br i1 %ro, label %fail, label %copy',
        'fail:',
        '  call void @__rt_oom_fail()',
        '  unreachable',
        'copy:',
        '  %ioff = sext i32 %i to i64',
        '  %src = getelementptr i8, ptr %data, i64 %ioff',
        '  %cp = call ptr @memcpy(ptr %r, ptr %src, i64 %n64)',
        '  %end = getelementptr i8, ptr %r, i64 %n64',
        '  store i8 0, ptr %end',
        '  ret ptr %r',
        '}',
        'define i1 @__rt_buf_empieza(ptr %b, ptr %s) {',
        'entry:',
        '  %sn = icmp eq ptr %s, null',
        '  br i1 %sn, label %no, label %real',
        'real:',
        '  %pl = getelementptr %__rt_buf, ptr %b, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %sl = call i64 @strlen(ptr %s)',
        '  %sl32 = trunc i64 %sl to i32',
        '  %tobig = icmp sgt i32 %sl32, %len',
        '  br i1 %tobig, label %no, label %cmp',
        'cmp:',
        '  %pd = getelementptr %__rt_buf, ptr %b, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %dn = icmp eq ptr %data, null',
        '  %base = select i1 %dn, ptr @.rt_empty, ptr %data',
        '  %r = call i32 @memcmp(ptr %base, ptr %s, i64 %sl)',
        '  %eq = icmp eq i32 %r, 0',
        '  ret i1 %eq',
        'no:',
        '  ret i1 false',
        '}',
        'define i1 @__rt_buf_termina(ptr %b, ptr %s) {',
        'entry:',
        '  %sn = icmp eq ptr %s, null',
        '  br i1 %sn, label %no, label %real',
        'real:',
        '  %pl = getelementptr %__rt_buf, ptr %b, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %sl = call i64 @strlen(ptr %s)',
        '  %sl32 = trunc i64 %sl to i32',
        '  %tobig = icmp sgt i32 %sl32, %len',
        '  br i1 %tobig, label %no, label %cmp',
        'cmp:',
        '  %pd = getelementptr %__rt_buf, ptr %b, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %off = sub i32 %len, %sl32',
        '  %off64 = sext i32 %off to i64',
        '  %tail = getelementptr i8, ptr %data, i64 %off64',
        '  %r = call i32 @strcmp(ptr %tail, ptr %s)',
        '  %eq = icmp eq i32 %r, 0',
        '  ret i1 %eq',
        'no:',
        '  ret i1 false',
        '}',
        'define i32 @__rt_buf_indice(ptr %b, ptr %s) {',
        'entry:',
        '  %sn = icmp eq ptr %s, null',
        '  br i1 %sn, label %none, label %real',
        'real:',
        '  %pd = getelementptr %__rt_buf, ptr %b, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %dn = icmp eq ptr %data, null',
        '  %base = select i1 %dn, ptr @.rt_empty, ptr %data',
        '  %p = call ptr @strstr(ptr %base, ptr %s)',
        '  %pn = icmp eq ptr %p, null',
        '  br i1 %pn, label %none, label %found',
        'found:',
        '  %pi = ptrtoint ptr %p to i64',
        '  %bi = ptrtoint ptr %base to i64',
        '  %dd = sub i64 %pi, %bi',
        '  %r = trunc i64 %dd to i32',
        '  ret i32 %r',
        'none:',
        '  ret i32 -1',
        '}',
        'define void @__rt_buf_anade_n(ptr %b, ptr %s, i32 %n) {',
        'entry:',
        '  %sn = icmp eq ptr %s, null',
        '  %le0 = icmp sle i32 %n, 0',
        '  %bad = or i1 %sn, %le0',
        '  br i1 %bad, label %ret, label %go',
        'go:',
        '  %plen = getelementptr %__rt_buf, ptr %b, i32 0, i32 1',
        '  %len = load i32, ptr %plen',
        '  %newlen = add i32 %len, %n',
        '  %need = add i32 %newlen, 1',
        '  call void @__gen_rt_buf_ensure(ptr %b, i32 %need)',
        '  %pdata = getelementptr %__rt_buf, ptr %b, i32 0, i32 0',
        '  %data = load ptr, ptr %pdata',
        '  %off = sext i32 %len to i64',
        '  %dst = getelementptr i8, ptr %data, i64 %off',
        '  %n64 = zext i32 %n to i64',
        '  call ptr @memcpy(ptr %dst, ptr %s, i64 %n64)',
        '  %noff = sext i32 %newlen to i64',
        '  %nul = getelementptr i8, ptr %data, i64 %noff',
        '  store i8 0, ptr %nul',
        '  store i32 %newlen, ptr %plen',
        '  br label %ret',
        'ret:',
        '  ret void',
        '}',
        'define ptr @__rt_buf_reemplaza(ptr %b, ptr %viejo, ptr %nuevo) {',
        'entry:',
        '  %vn = icmp eq ptr %viejo, null',
        '  br i1 %vn, label %copy_self, label %chk',
        'chk:',
        '  %f8 = load i8, ptr %viejo',
        '  %empty = icmp eq i8 %f8, 0',
        '  br i1 %empty, label %copy_self, label %go',
        'copy_self:',
        '  %r0 = call ptr @__rt_buf_a_str(ptr %b)',
        '  ret ptr %r0',
        'go:',
        '  %out = call ptr @__rt_buf_nuevo()',
        '  %pd = getelementptr %__rt_buf, ptr %b, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %dn = icmp eq ptr %data, null',
        '  %base0 = select i1 %dn, ptr @.rt_empty, ptr %data',
        '  %lv64 = call i64 @strlen(ptr %viejo)',
        '  %nn = icmp eq ptr %nuevo, null',
        '  %nsel = select i1 %nn, ptr @.rt_empty, ptr %nuevo',
        '  %ln64 = call i64 @strlen(ptr %nsel)',
        '  %ln32 = trunc i64 %ln64 to i32',
        '  br label %loop',
        'loop:',
        '  %cur = phi ptr [ %base0, %go ], [ %cur2, %cont ]',
        '  %p = call ptr @strstr(ptr %cur, ptr %viejo)',
        '  %pn = icmp eq ptr %p, null',
        '  br i1 %pn, label %tail, label %found',
        'found:',
        '  %pi = ptrtoint ptr %p to i64',
        '  %ci = ptrtoint ptr %cur to i64',
        '  %k64 = sub i64 %pi, %ci',
        '  %k32 = trunc i64 %k64 to i32',
        '  call void @__rt_buf_anade_n(ptr %out, ptr %cur, i32 %k32)',
        '  call void @__rt_buf_anade_n(ptr %out, ptr %nsel, i32 %ln32)',
        '  %cur2 = getelementptr i8, ptr %p, i64 %lv64',
        '  br label %cont',
        'cont:',
        '  br label %loop',
        'tail:',
        '  call void @__rt_buf_push_str(ptr %out, ptr %cur)',
        '  %res = call ptr @__rt_buf_a_str(ptr %out)',
        '  ret ptr %res',
        '}',
        'define ptr @__rt_buf_mayus(ptr %b) {',
        'entry:',
        '  %out = call ptr @__rt_buf_nuevo()',
        '  %pl = getelementptr %__rt_buf, ptr %b, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %pd = getelementptr %__rt_buf, ptr %b, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  br label %loop',
        'loop:',
        '  %i = phi i32 [ 0, %entry ], [ %i2, %next ]',
        '  %cond = icmp slt i32 %i, %len',
        '  br i1 %cond, label %body, label %done',
        'body:',
        '  %ii = sext i32 %i to i64',
        '  %pp = getelementptr i8, ptr %data, i64 %ii',
        '  %c8 = load i8, ptr %pp',
        '  %c = zext i8 %c8 to i32',
        '  %ge = icmp sge i32 %c, 97',
        '  %le = icmp sle i32 %c, 122',
        '  %up = and i1 %ge, %le',
        '  %cm = sub i32 %c, 32',
        '  %r = select i1 %up, i32 %cm, i32 %c',
        '  call void @__rt_buf_push_char(ptr %out, i32 %r)',
        '  br label %next',
        'next:',
        '  %i2 = add i32 %i, 1',
        '  br label %loop',
        'done:',
        '  %res = call ptr @__rt_buf_a_str(ptr %out)',
        '  ret ptr %res',
        '}',
        'define ptr @__rt_buf_minus(ptr %b) {',
        'entry:',
        '  %out = call ptr @__rt_buf_nuevo()',
        '  %pl = getelementptr %__rt_buf, ptr %b, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %pd = getelementptr %__rt_buf, ptr %b, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  br label %loop',
        'loop:',
        '  %i = phi i32 [ 0, %entry ], [ %i2, %next ]',
        '  %cond = icmp slt i32 %i, %len',
        '  br i1 %cond, label %body, label %done',
        'body:',
        '  %ii = sext i32 %i to i64',
        '  %pp = getelementptr i8, ptr %data, i64 %ii',
        '  %c8 = load i8, ptr %pp',
        '  %c = zext i8 %c8 to i32',
        '  %ge = icmp sge i32 %c, 65',
        '  %le = icmp sle i32 %c, 90',
        '  %up = and i1 %ge, %le',
        '  %cm = add i32 %c, 32',
        '  %r = select i1 %up, i32 %cm, i32 %c',
        '  call void @__rt_buf_push_char(ptr %out, i32 %r)',
        '  br label %next',
        'next:',
        '  %i2 = add i32 %i, 1',
        '  br label %loop',
        'done:',
        '  %res = call ptr @__rt_buf_a_str(ptr %out)',
        '  ret ptr %res',
        '}',
        'define ptr @__rt_str_concat(ptr %a, ptr %b) {',
        'entry:',
        '  %an = icmp eq ptr %a, null',
        '  %a2 = select i1 %an, ptr @.rt_empty, ptr %a',
        '  %bn = icmp eq ptr %b, null',
        '  %b2 = select i1 %bn, ptr @.rt_empty, ptr %b',
        '  %la = call i64 @strlen(ptr %a2)',
        '  %lb = call i64 @strlen(ptr %b2)',
        '  %tot = add i64 %la, %lb',
        '  %sz = add i64 %tot, 1',
        '  %r = call ptr @malloc(i64 %sz)',
        '  %ro = icmp eq ptr %r, null',
        '  br i1 %ro, label %fail, label %copy',
        'fail:',
        '  call void @__rt_oom_fail()',
        '  unreachable',
        'copy:',
        '  %c1 = call ptr @memcpy(ptr %r, ptr %a2, i64 %la)',
        '  %r2 = getelementptr i8, ptr %r, i64 %la',
        '  %c2 = call ptr @memcpy(ptr %r2, ptr %b2, i64 %lb)',
        '  %end = getelementptr i8, ptr %r2, i64 %lb',
        '  store i8 0, ptr %end',
        '  ret ptr %r',
        '}',
        'define ptr @__rt_i32_a_str(i32 %x) {',
        'entry:',
        '  %r = call ptr @malloc(i64 16)',
        '  %ro = icmp eq ptr %r, null',
        '  br i1 %ro, label %fail, label %fmt',
        'fail:',
        '  call void @__rt_oom_fail()',
        '  unreachable',
        'fmt:',
        '  %n = call i32 (ptr, i64, ptr, ...) @snprintf(ptr %r, i64 16, ptr @.rt_fmt_i32, i32 %x)',
        '  ret ptr %r',
        '}',
        'define double @__rt_i32_a_f64(i32 %x) {',
        'entry:',
        '  %r = sitofp i32 %x to double',
        '  ret double %r',
        '}',
        'define float @__rt_i32_a_f32(i32 %x) {',
        'entry:',
        '  %r = sitofp i32 %x to float',
        '  ret float %r',
        '}',
        'define i32 @__rt_f64_a_i32(double %x) {',
        'entry:',
        '  %r = fptosi double %x to i32',
        '  ret i32 %r',
        '}',
        # ---- vec
        'define ptr @__rt_vec_nuevo() {',
        'entry:',
        '  %v = call ptr @malloc(i64 16)',
        '  %vo = icmp eq ptr %v, null',
        '  br i1 %vo, label %fail, label %ok',
        'fail:',
        '  call void @__rt_oom_fail()',
        '  unreachable',
        'ok:',
        '  %p0 = getelementptr %__rt_vec, ptr %v, i32 0, i32 0',
        '  %p1 = getelementptr %__rt_vec, ptr %v, i32 0, i32 1',
        '  %p2 = getelementptr %__rt_vec, ptr %v, i32 0, i32 2',
        '  store ptr null, ptr %p0',
        '  store i32 0, ptr %p1',
        '  store i32 0, ptr %p2',
        '  ret ptr %v',
        '}',
        'define void @__gen_rt_vec_ensure(ptr %v, i32 %need) {',
        'entry:',
        '  %pcap = getelementptr %__rt_vec, ptr %v, i32 0, i32 2',
        '  %cap = load i32, ptr %pcap',
        '  %ok = icmp sle i32 %need, %cap',
        '  br i1 %ok, label %ret, label %grow',
        'grow:',
        '  %nz = icmp ne i32 %cap, 0',
        '  %base = select i1 %nz, i32 %cap, i32 4',
        '  br label %loop',
        'loop:',
        '  %c = phi i32 [ %base, %grow ], [ %c2, %cont ]',
        '  %enough = icmp sge i32 %c, %need',
        '  br i1 %enough, label %ready, label %next',
        'next:',
        '  %lim = icmp sgt i32 %c, 268435455',
        '  br i1 %lim, label %fail, label %cont',
        'cont:',
        '  %c2 = add i32 %c, %c',
        '  br label %loop',
        'fail:',
        '  call void @__rt_oom_fail()',
        '  unreachable',
        'ready:',
        '  %pdata = getelementptr %__rt_vec, ptr %v, i32 0, i32 0',
        '  %old = load ptr, ptr %pdata',
        '  %c64 = sext i32 %c to i64',
        '  %bytes = mul i64 %c64, 8',
        '  %nd = call ptr @realloc(ptr %old, i64 %bytes)',
        '  %ndo = icmp eq ptr %nd, null',
        '  br i1 %ndo, label %fail2, label %set',
        'fail2:',
        '  call void @__rt_oom_fail()',
        '  unreachable',
        'set:',
        '  store ptr %nd, ptr %pdata',
        '  store i32 %c, ptr %pcap',
        '  br label %ret',
        'ret:',
        '  ret void',
        '}',
        'define void @__gen_rt_vec_check(ptr %v, i32 %i) {',
        'entry:',
        '  %pl = getelementptr %__rt_vec, ptr %v, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %neg = icmp slt i32 %i, 0',
        '  %big = icmp sge i32 %i, %len',
        '  %bad = or i1 %neg, %big',
        '  br i1 %bad, label %fail, label %ok',
        'fail:',
        '  call void @__rt_bounds_fail()',
        '  unreachable',
        'ok:',
        '  ret void',
        '}',
        'define i32 @__gen_rt_vec_pop_prep(ptr %v) {',
        'entry:',
        '  %pl = getelementptr %__rt_vec, ptr %v, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %empty = icmp sle i32 %len, 0',
        '  br i1 %empty, label %fail, label %ok',
        'fail:',
        '  call void @__rt_empty_fail()',
        '  unreachable',
        'ok:',
        '  %n = sub i32 %len, 1',
        '  store i32 %n, ptr %pl',
        '  ret i32 %n',
        '}',
        'define i32 @__rt_vec_len(ptr %v) {',
        'entry:',
        '  %p = getelementptr %__rt_vec, ptr %v, i32 0, i32 1',
        '  %n = load i32, ptr %p',
        '  ret i32 %n',
        '}',
        'define void @__rt_vec_limpiar(ptr %v) {',
        'entry:',
        '  %p = getelementptr %__rt_vec, ptr %v, i32 0, i32 1',
        '  store i32 0, ptr %p',
        '  ret void',
        '}',
        'define void @__rt_vec_libre(ptr %v) {',
        'entry:',
        '  %vn = icmp ne ptr %v, null',
        '  br i1 %vn, label %yes, label %fin',
        'yes:',
        '  %pd = getelementptr %__rt_vec, ptr %v, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  call void @free(ptr %data)',
        '  call void @free(ptr %v)',
        '  br label %fin',
        'fin:',
        '  ret void',
        '}',
        'define ptr @__rt_vec_clone(ptr %v) {',
        'entry:',
        '  %r = call ptr @__rt_vec_nuevo()',
        '  %vn = icmp eq ptr %v, null',
        '  br i1 %vn, label %done, label %check',
        'check:',
        '  %pl = getelementptr %__rt_vec, ptr %v, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %nz = icmp sgt i32 %len, 0',
        '  br i1 %nz, label %copy, label %done',
        'copy:',
        '  %pd = getelementptr %__rt_vec, ptr %v, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %n64 = sext i32 %len to i64',
        '  %bytes = mul i64 %n64, 8',
        '  %nd = call ptr @malloc(i64 %bytes)',
        '  %ndo = icmp eq ptr %nd, null',
        '  br i1 %ndo, label %fail, label %ok',
        'fail:',
        '  call void @__rt_oom_fail()',
        '  unreachable',
        'ok:',
        '  %cp = call ptr @memcpy(ptr %nd, ptr %data, i64 %bytes)',
        '  %prd = getelementptr %__rt_vec, ptr %r, i32 0, i32 0',
        '  store ptr %nd, ptr %prd',
        '  %prl = getelementptr %__rt_vec, ptr %r, i32 0, i32 1',
        '  store i32 %len, ptr %prl',
        '  %prc = getelementptr %__rt_vec, ptr %r, i32 0, i32 2',
        '  store i32 %len, ptr %prc',
        '  br label %done',
        'done:',
        '  ret ptr %r',
        '}',
        # push/get/set/pop i32
        'define void @__rt_vec_push_i32(ptr %v, i32 %x) {',
        'entry:',
        '  %pl = getelementptr %__rt_vec, ptr %v, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %need = add i32 %len, 1',
        '  call void @__gen_rt_vec_ensure(ptr %v, i32 %need)',
        '  %pd = getelementptr %__rt_vec, ptr %v, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %slot = getelementptr i64, ptr %data, i32 %len',
        '  %x64 = sext i32 %x to i64',
        '  store i64 %x64, ptr %slot',
        '  store i32 %need, ptr %pl',
        '  ret void',
        '}',
        'define i32 @__rt_vec_get_i32(ptr %v, i32 %i) {',
        'entry:',
        '  call void @__gen_rt_vec_check(ptr %v, i32 %i)',
        '  %pd = getelementptr %__rt_vec, ptr %v, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %slot = getelementptr i64, ptr %data, i32 %i',
        '  %raw = load i64, ptr %slot',
        '  %r = trunc i64 %raw to i32',
        '  ret i32 %r',
        '}',
        'define void @__rt_vec_set_i32(ptr %v, i32 %i, i32 %x) {',
        'entry:',
        '  call void @__gen_rt_vec_check(ptr %v, i32 %i)',
        '  %pd = getelementptr %__rt_vec, ptr %v, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %slot = getelementptr i64, ptr %data, i32 %i',
        '  %x64 = sext i32 %x to i64',
        '  store i64 %x64, ptr %slot',
        '  ret void',
        '}',
        'define i32 @__rt_vec_pop_i32(ptr %v) {',
        'entry:',
        '  %i = call i32 @__gen_rt_vec_pop_prep(ptr %v)',
        '  %pd = getelementptr %__rt_vec, ptr %v, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %slot = getelementptr i64, ptr %data, i32 %i',
        '  %raw = load i64, ptr %slot',
        '  %r = trunc i64 %raw to i32',
        '  ret i32 %r',
        '}',
        # str
        'define void @__rt_vec_push_str(ptr %v, ptr %x) {',
        'entry:',
        '  %pl = getelementptr %__rt_vec, ptr %v, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %need = add i32 %len, 1',
        '  call void @__gen_rt_vec_ensure(ptr %v, i32 %need)',
        '  %pd = getelementptr %__rt_vec, ptr %v, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %slot = getelementptr i64, ptr %data, i32 %len',
        '  %x64 = ptrtoint ptr %x to i64',
        '  store i64 %x64, ptr %slot',
        '  store i32 %need, ptr %pl',
        '  ret void',
        '}',
        'define ptr @__rt_vec_get_str(ptr %v, i32 %i) {',
        'entry:',
        '  call void @__gen_rt_vec_check(ptr %v, i32 %i)',
        '  %pd = getelementptr %__rt_vec, ptr %v, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %slot = getelementptr i64, ptr %data, i32 %i',
        '  %raw = load i64, ptr %slot',
        '  %r = inttoptr i64 %raw to ptr',
        '  ret ptr %r',
        '}',
        'define void @__rt_vec_set_str(ptr %v, i32 %i, ptr %x) {',
        'entry:',
        '  call void @__gen_rt_vec_check(ptr %v, i32 %i)',
        '  %pd = getelementptr %__rt_vec, ptr %v, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %slot = getelementptr i64, ptr %data, i32 %i',
        '  %x64 = ptrtoint ptr %x to i64',
        '  store i64 %x64, ptr %slot',
        '  ret void',
        '}',
        'define ptr @__rt_vec_pop_str(ptr %v) {',
        'entry:',
        '  %i = call i32 @__gen_rt_vec_pop_prep(ptr %v)',
        '  %pd = getelementptr %__rt_vec, ptr %v, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %slot = getelementptr i64, ptr %data, i32 %i',
        '  %raw = load i64, ptr %slot',
        '  %r = inttoptr i64 %raw to ptr',
        '  ret ptr %r',
        '}',
        # f64
        'define void @__rt_vec_push_f64(ptr %v, double %x) {',
        'entry:',
        '  %pl = getelementptr %__rt_vec, ptr %v, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %need = add i32 %len, 1',
        '  call void @__gen_rt_vec_ensure(ptr %v, i32 %need)',
        '  %pd = getelementptr %__rt_vec, ptr %v, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %slot = getelementptr i64, ptr %data, i32 %len',
        '  %x64 = bitcast double %x to i64',
        '  store i64 %x64, ptr %slot',
        '  store i32 %need, ptr %pl',
        '  ret void',
        '}',
        'define double @__rt_vec_get_f64(ptr %v, i32 %i) {',
        'entry:',
        '  call void @__gen_rt_vec_check(ptr %v, i32 %i)',
        '  %pd = getelementptr %__rt_vec, ptr %v, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %slot = getelementptr i64, ptr %data, i32 %i',
        '  %raw = load i64, ptr %slot',
        '  %r = bitcast i64 %raw to double',
        '  ret double %r',
        '}',
        'define void @__rt_vec_set_f64(ptr %v, i32 %i, double %x) {',
        'entry:',
        '  call void @__gen_rt_vec_check(ptr %v, i32 %i)',
        '  %pd = getelementptr %__rt_vec, ptr %v, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %slot = getelementptr i64, ptr %data, i32 %i',
        '  %x64 = bitcast double %x to i64',
        '  store i64 %x64, ptr %slot',
        '  ret void',
        '}',
        'define double @__rt_vec_pop_f64(ptr %v) {',
        'entry:',
        '  %i = call i32 @__gen_rt_vec_pop_prep(ptr %v)',
        '  %pd = getelementptr %__rt_vec, ptr %v, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %slot = getelementptr i64, ptr %data, i32 %i',
        '  %raw = load i64, ptr %slot',
        '  %r = bitcast i64 %raw to double',
        '  ret double %r',
        '}',
        # f32 (se guarda como double en el slot i64: fpext al guardar, fptrunc al leer)
        'define void @__rt_vec_push_f32(ptr %v, float %x) {',
        'entry:',
        '  %pl = getelementptr %__rt_vec, ptr %v, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %need = add i32 %len, 1',
        '  call void @__gen_rt_vec_ensure(ptr %v, i32 %need)',
        '  %pd = getelementptr %__rt_vec, ptr %v, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %slot = getelementptr i64, ptr %data, i32 %len',
        '  %xd = fpext float %x to double',
        '  %x64 = bitcast double %xd to i64',
        '  store i64 %x64, ptr %slot',
        '  store i32 %need, ptr %pl',
        '  ret void',
        '}',
        'define float @__rt_vec_get_f32(ptr %v, i32 %i) {',
        'entry:',
        '  call void @__gen_rt_vec_check(ptr %v, i32 %i)',
        '  %pd = getelementptr %__rt_vec, ptr %v, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %slot = getelementptr i64, ptr %data, i32 %i',
        '  %raw = load i64, ptr %slot',
        '  %r = bitcast i64 %raw to double',
        '  %rf = fptrunc double %r to float',
        '  ret float %rf',
        '}',
        'define void @__rt_vec_set_f32(ptr %v, i32 %i, float %x) {',
        'entry:',
        '  call void @__gen_rt_vec_check(ptr %v, i32 %i)',
        '  %pd = getelementptr %__rt_vec, ptr %v, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %slot = getelementptr i64, ptr %data, i32 %i',
        '  %xd = fpext float %x to double',
        '  %x64 = bitcast double %xd to i64',
        '  store i64 %x64, ptr %slot',
        '  ret void',
        '}',
        'define float @__rt_vec_pop_f32(ptr %v) {',
        'entry:',
        '  %i = call i32 @__gen_rt_vec_pop_prep(ptr %v)',
        '  %pd = getelementptr %__rt_vec, ptr %v, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %slot = getelementptr i64, ptr %data, i32 %i',
        '  %raw = load i64, ptr %slot',
        '  %r = bitcast i64 %raw to double',
        '  %rf = fptrunc double %r to float',
        '  ret float %rf',
        '}',
        # fs
        'define i32 @__rt_fs_error() {',
        'entry:',
        '  %e = load i32, ptr @__rt_last_error',
        '  ret i32 %e',
        '}',
        'define i1 @__rt_fs_existe(ptr %ruta) {',
        'entry:',
        '  %n = icmp eq ptr %ruta, null',
        '  br i1 %n, label %no, label %open',
        'open:',
        '  %f = call ptr @fopen(ptr %ruta, ptr @.rt_mode_rb)',
        '  %ok = icmp ne ptr %f, null',
        '  br i1 %ok, label %close, label %no',
        'close:',
        '  %c = call i32 @fclose(ptr %f)',
        '  ret i1 true',
        'no:',
        '  ret i1 false',
        '}',
        'define ptr @__rt_fs_leer(ptr %ruta) {',
        'entry:',
        '  store i32 0, ptr @__rt_last_error',
        '  %n = icmp eq ptr %ruta, null',
        '  br i1 %n, label %badpath, label %open',
        'badpath:',
        '  store i32 5, ptr @__rt_last_error',
        '  %e0 = call ptr @__rt_strdup(ptr null)',
        '  ret ptr %e0',
        'open:',
        '  %f = call ptr @fopen(ptr %ruta, ptr @.rt_mode_rb)',
        '  %fail = icmp eq ptr %f, null',
        '  br i1 %fail, label %failopen, label %seek',
        'failopen:',
        '  store i32 1, ptr @__rt_last_error',
        '  %e1 = call ptr @__rt_strdup(ptr null)',
        '  ret ptr %e1',
        'seek:',
        '  %s0 = call i32 @fseek(ptr %f, i64 0, i32 2)',
        '  %tam = call i64 @ftell(ptr %f)',
        '  %neg = icmp slt i64 %tam, 0',
        '  br i1 %neg, label %failseek, label %read',
        'failseek:',
        '  %c0 = call i32 @fclose(ptr %f)',
        '  store i32 4, ptr @__rt_last_error',
        '  %e2 = call ptr @__rt_strdup(ptr null)',
        '  ret ptr %e2',
        'read:',
        '  %s1 = call i32 @fseek(ptr %f, i64 0, i32 0)',
        '  %n1 = add i64 %tam, 1',
        '  %buf = call ptr @malloc(i64 %n1)',
        '  %bo = icmp eq ptr %buf, null',
        '  br i1 %bo, label %failoom, label %copy',
        'failoom:',
        '  %c1 = call i32 @fclose(ptr %f)',
        '  store i32 6, ptr @__rt_last_error',
        '  %e3 = call ptr @__rt_strdup(ptr null)',
        '  ret ptr %e3',
        'copy:',
        '  %got = call i64 @fread(ptr %buf, i64 1, i64 %tam, ptr %f)',
        '  %c2 = call i32 @fclose(ptr %f)',
        '  %nul = getelementptr i8, ptr %buf, i64 %got',
        '  store i8 0, ptr %nul',
        '  ret ptr %buf',
        '}',
        'define i32 @__rt_fs_escribir(ptr %ruta, ptr %datos) {',
        'entry:',
        '  store i32 0, ptr @__rt_last_error',
        '  %n = icmp eq ptr %ruta, null',
        '  br i1 %n, label %badpath, label %open',
        'badpath:',
        '  store i32 5, ptr @__rt_last_error',
        '  ret i32 -1',
        'open:',
        '  %dn = icmp eq ptr %datos, null',
        '  %txt = select i1 %dn, ptr @.rt_empty, ptr %datos',
        '  %f = call ptr @fopen(ptr %ruta, ptr @.rt_mode_wb)',
        '  %fail = icmp eq ptr %f, null',
        '  br i1 %fail, label %failopen, label %write',
        'failopen:',
        '  call void @__gen_rt_fs_set_open_error(ptr %ruta)',
        '  ret i32 -1',
        'write:',
        '  %len64 = call i64 @strlen(ptr %txt)',
        '  %wr = call i64 @fwrite(ptr %txt, i64 1, i64 %len64, ptr %f)',
        '  %c = call i32 @fclose(ptr %f)',
        '  %short = icmp ne i64 %wr, %len64',
        '  br i1 %short, label %failw, label %ok',
        'failw:',
        '  store i32 4, ptr @__rt_last_error',
        '  ret i32 -1',
        'ok:',
        '  %r32 = trunc i64 %wr to i32',
        '  ret i32 %r32',
        '}',
        'define i32 @__rt_fs_anexar(ptr %ruta, ptr %datos) {',
        'entry:',
        '  store i32 0, ptr @__rt_last_error',
        '  %n = icmp eq ptr %ruta, null',
        '  br i1 %n, label %badpath, label %open',
        'badpath:',
        '  store i32 5, ptr @__rt_last_error',
        '  ret i32 -1',
        'open:',
        '  %dn = icmp eq ptr %datos, null',
        '  %txt = select i1 %dn, ptr @.rt_empty, ptr %datos',
        '  %f = call ptr @fopen(ptr %ruta, ptr @.rt_mode_ab)',
        '  %fail = icmp eq ptr %f, null',
        '  br i1 %fail, label %failopen, label %write',
        'failopen:',
        '  call void @__gen_rt_fs_set_open_error(ptr %ruta)',
        '  ret i32 -1',
        'write:',
        '  %len64 = call i64 @strlen(ptr %txt)',
        '  %wr = call i64 @fwrite(ptr %txt, i64 1, i64 %len64, ptr %f)',
        '  %c = call i32 @fclose(ptr %f)',
        '  %short = icmp ne i64 %wr, %len64',
        '  br i1 %short, label %failw, label %ok',
        'failw:',
        '  store i32 4, ptr @__rt_last_error',
        '  ret i32 -1',
        'ok:',
        '  %r32 = trunc i64 %wr to i32',
        '  ret i32 %r32',
        '}',
        'define void @__gen_rt_fs_set_open_error(ptr %ruta) {',
        'entry:',
        '  %e = call i1 @__rt_fs_existe(ptr %ruta)',
        '  br i1 %e, label %perm, label %noent',
        'perm:',
        '  store i32 2, ptr @__rt_last_error',
        '  br label %fin',
        'noent:',
        '  store i32 1, ptr @__rt_last_error',
        '  br label %fin',
        'fin:',
        '  ret void',
        '}',
        'define i32 @__rt_fs_borrar(ptr %ruta) {',
        'entry:',
        '  store i32 0, ptr @__rt_last_error',
        '  %n = icmp eq ptr %ruta, null',
        '  br i1 %n, label %badpath, label %del',
        'badpath:',
        '  store i32 5, ptr @__rt_last_error',
        '  ret i32 -1',
        'del:',
        '  %rc = call i32 @remove(ptr %ruta)',
        '  %ok = icmp eq i32 %rc, 0',
        '  br i1 %ok, label %ret0, label %fail',
        'ret0:',
        '  ret i32 0',
        'fail:',
        '  %e = call i1 @__rt_fs_existe(ptr %ruta)',
        '  br i1 %e, label %eio, label %enoent',
        'eio:',
        '  store i32 4, ptr @__rt_last_error',
        '  ret i32 -1',
        'enoent:',
        '  store i32 1, ptr @__rt_last_error',
        '  ret i32 -1',
        '}',
        'define i32 @__rt_math_abs_i32(i32 %x) {',
        'entry:',
        '  %c = icmp slt i32 %x, 0',
        '  %n = sub i32 0, %x',
        '  %r = select i1 %c, i32 %n, i32 %x',
        '  ret i32 %r',
        '}',
        'define i32 @__rt_math_min_i32(i32 %a, i32 %b) {',
        'entry:',
        '  %c = icmp slt i32 %a, %b',
        '  %r = select i1 %c, i32 %a, i32 %b',
        '  ret i32 %r',
        '}',
        'define i32 @__rt_math_max_i32(i32 %a, i32 %b) {',
        'entry:',
        '  %c = icmp sgt i32 %a, %b',
        '  %r = select i1 %c, i32 %a, i32 %b',
        '  ret i32 %r',
        '}',
        'define i32 @__rt_math_clamp_i32(i32 %v, i32 %lo, i32 %hi) {',
        'entry:',
        '  %c1 = icmp slt i32 %v, %lo',
        '  %t1 = select i1 %c1, i32 %lo, i32 %v',
        '  %c2 = icmp sgt i32 %t1, %hi',
        '  %r = select i1 %c2, i32 %hi, i32 %t1',
        '  ret i32 %r',
        '}',
        'define float @__rt_math_abs_f32(float %x) {',
        'entry:',
        '  %c = fcmp olt float %x, 0.000000e+00',
        '  %n = fneg float %x',
        '  %r = select i1 %c, float %n, float %x',
        '  ret float %r',
        '}',
        'define float @__rt_math_min_f32(float %a, float %b) {',
        'entry:',
        '  %c = fcmp olt float %a, %b',
        '  %r = select i1 %c, float %a, float %b',
        '  ret float %r',
        '}',
        'define float @__rt_math_max_f32(float %a, float %b) {',
        'entry:',
        '  %c = fcmp ogt float %a, %b',
        '  %r = select i1 %c, float %a, float %b',
        '  ret float %r',
        '}',
        'define float @__rt_math_clamp_f32(float %v, float %lo, float %hi) {',
        'entry:',
        '  %c1 = fcmp olt float %v, %lo',
        '  %t1 = select i1 %c1, float %lo, float %v',
        '  %c2 = fcmp ogt float %t1, %hi',
        '  %r = select i1 %c2, float %hi, float %t1',
        '  ret float %r',
        '}',
        'define double @__rt_math_abs_f64(double %x) {',
        'entry:',
        '  %c = fcmp olt double %x, 0.000000e+00',
        '  %n = fneg double %x',
        '  %r = select i1 %c, double %n, double %x',
        '  ret double %r',
        '}',
        'define double @__rt_math_min_f64(double %a, double %b) {',
        'entry:',
        '  %c = fcmp olt double %a, %b',
        '  %r = select i1 %c, double %a, double %b',
        '  ret double %r',
        '}',
        'define double @__rt_math_max_f64(double %a, double %b) {',
        'entry:',
        '  %c = fcmp ogt double %a, %b',
        '  %r = select i1 %c, double %a, double %b',
        '  ret double %r',
        '}',
        'define double @__rt_math_clamp_f64(double %v, double %lo, double %hi) {',
        'entry:',
        '  %c1 = fcmp olt double %v, %lo',
        '  %t1 = select i1 %c1, double %lo, double %v',
        '  %c2 = fcmp ogt double %t1, %hi',
        '  %r = select i1 %c2, double %hi, double %t1',
        '  ret double %r',
        '}',
        'define float @__rt_math_sqrt_f32(float %x) {',
        'entry:',
        '  %r = call float @llvm.sqrt.f32(float %x)',
        '  ret float %r',
        '}',
        'define double @__rt_math_sqrt_f64(double %x) {',
        'entry:',
        '  %r = call double @llvm.sqrt.f64(double %x)',
        '  ret double %r',
        '}',
        'define float @__rt_math_floor_f32(float %x) {',
        'entry:',
        '  %r = call float @llvm.floor.f32(float %x)',
        '  ret float %r',
        '}',
        'define double @__rt_math_floor_f64(double %x) {',
        'entry:',
        '  %r = call double @llvm.floor.f64(double %x)',
        '  ret double %r',
        '}',
        'define float @__rt_math_ceil_f32(float %x) {',
        'entry:',
        '  %r = call float @llvm.ceil.f32(float %x)',
        '  ret float %r',
        '}',
        'define double @__rt_math_ceil_f64(double %x) {',
        'entry:',
        '  %r = call double @llvm.ceil.f64(double %x)',
        '  ret double %r',
        '}',
        'define float @__rt_math_pow_f32(float %a, float %b) {',
        'entry:',
        '  %r = call float @llvm.pow.f32(float %a, float %b)',
        '  ret float %r',
        '}',
        'define double @__rt_math_pow_f64(double %a, double %b) {',
        'entry:',
        '  %r = call double @llvm.pow.f64(double %a, double %b)',
        '  ret double %r',
        '}',
        'define i32 @__gen_rt_tarea_proc(ptr %p) {',
        'entry:',
        '  %pfn = getelementptr %__rt_tarea, ptr %p, i32 0, i32 1',
        '  %fn = load ptr, ptr %pfn',
        '  %r = call i32 %fn()',
        '  %pres = getelementptr %__rt_tarea, ptr %p, i32 0, i32 2',
        '  store i32 %r, ptr %pres',
        '  ret i32 0',
        '}',
        'define ptr @__rt_tarea_lanzar_i32(ptr %fnp) {',
        'entry:',
        '  %t = call ptr @malloc(i64 24)',
        '  %tn = icmp eq ptr %t, null',
        '  br i1 %tn, label %oom, label %ok',
        'oom:',
        '  call void @__rt_oom_fail()',
        '  unreachable',
        'ok:',
        '  %pf = getelementptr %__rt_tarea, ptr %t, i32 0, i32 1',
        '  store ptr %fnp, ptr %pf',
        '  %pr = getelementptr %__rt_tarea, ptr %t, i32 0, i32 2',
        '  store i32 0, ptr %pr',
        '  %h = call ptr @CreateThread(ptr null, i64 0, ptr @__gen_rt_tarea_proc, ptr %t, i32 0, ptr null)',
        '  %hn = icmp eq ptr %h, null',
        '  br i1 %hn, label %fail, label %ok2',
        'fail:',
        '  call void @__rt_oom_fail()',
        '  unreachable',
        'ok2:',
        '  %ph = getelementptr %__rt_tarea, ptr %t, i32 0, i32 0',
        '  store ptr %h, ptr %ph',
        '  call void @__gen_tareas_apunta(ptr %h)',
        '  ret ptr %t',
        '}',
        'define i32 @__rt_tarea_esperar_i32(ptr %t) {',
        'entry:',
        '  %ph = getelementptr %__rt_tarea, ptr %t, i32 0, i32 0',
        '  %h = load ptr, ptr %ph',
        '  call void @__gen_tareas_quita(ptr %h)',
        '  %wr = call i32 @WaitForSingleObject(ptr %h, i32 -1)',
        '  %cr = call i32 @CloseHandle(ptr %h)',
        '  %pr = getelementptr %__rt_tarea, ptr %t, i32 0, i32 2',
        '  %r = load i32, ptr %pr',
        '  call void @free(ptr %t)',
        '  ret i32 %r',
        '}',
        'define i32 @__gen_rt_tarea_proc1(ptr %p) {',
        'entry:',
        '  %pfn = getelementptr %__rt_tarea1, ptr %p, i32 0, i32 1',
        '  %fn = load ptr, ptr %pfn',
        '  %parg = getelementptr %__rt_tarea1, ptr %p, i32 0, i32 3',
        '  %arg = load i32, ptr %parg',
        '  %r = call i32 %fn(i32 %arg)',
        '  %pres = getelementptr %__rt_tarea1, ptr %p, i32 0, i32 2',
        '  store i32 %r, ptr %pres',
        '  ret i32 0',
        '}',
        'define ptr @__rt_tarea_lanzar_arg_i32(ptr %fnp, i32 %arg) {',
        'entry:',
        '  %t = call ptr @malloc(i64 24)',
        '  %tn = icmp eq ptr %t, null',
        '  br i1 %tn, label %oom, label %ok',
        'oom:',
        '  call void @__rt_oom_fail()',
        '  unreachable',
        'ok:',
        '  %pf = getelementptr %__rt_tarea1, ptr %t, i32 0, i32 1',
        '  store ptr %fnp, ptr %pf',
        '  %pr = getelementptr %__rt_tarea1, ptr %t, i32 0, i32 2',
        '  store i32 0, ptr %pr',
        '  %pa = getelementptr %__rt_tarea1, ptr %t, i32 0, i32 3',
        '  store i32 %arg, ptr %pa',
        '  %h = call ptr @CreateThread(ptr null, i64 0, ptr @__gen_rt_tarea_proc1, ptr %t, i32 0, ptr null)',
        '  %hn = icmp eq ptr %h, null',
        '  br i1 %hn, label %fail, label %ok2',
        'fail:',
        '  call void @__rt_oom_fail()',
        '  unreachable',
        'ok2:',
        '  %ph = getelementptr %__rt_tarea1, ptr %t, i32 0, i32 0',
        '  store ptr %h, ptr %ph',
        '  call void @__gen_tareas_apunta(ptr %h)',
        '  ret ptr %t',
        '}',
        'define i32 @__rt_str_indice(ptr %s, ptr %a) {',
        'entry:',
        '  %sn = icmp eq ptr %s, null',
        '  %an = icmp eq ptr %a, null',
        '  %bad = or i1 %sn, %an',
        '  br i1 %bad, label %none, label %go',
        'go:',
        '  %p = call ptr @strstr(ptr %s, ptr %a)',
        '  %pn = icmp eq ptr %p, null',
        '  br i1 %pn, label %none, label %found',
        'found:',
        '  %pi = ptrtoint ptr %p to i64',
        '  %si = ptrtoint ptr %s to i64',
        '  %d = sub i64 %pi, %si',
        '  %r = trunc i64 %d to i32',
        '  ret i32 %r',
        'none:',
        '  ret i32 -1',
        '}',
        'define i1 @__rt_str_contiene(ptr %s, ptr %a) {',
        'entry:',
        '  %sn = icmp eq ptr %s, null',
        '  %an = icmp eq ptr %a, null',
        '  %bad = or i1 %sn, %an',
        '  br i1 %bad, label %no, label %go',
        'go:',
        '  %p = call ptr @strstr(ptr %s, ptr %a)',
        '  %pn = icmp eq ptr %p, null',
        '  br i1 %pn, label %no, label %yes',
        'yes:',
        '  ret i1 true',
        'no:',
        '  ret i1 false',
        '}',
        'define i1 @__rt_str_empieza(ptr %s, ptr %a) {',
        'entry:',
        '  %sn = icmp eq ptr %s, null',
        '  %an = icmp eq ptr %a, null',
        '  %bad = or i1 %sn, %an',
        '  br i1 %bad, label %no, label %go',
        'go:',
        '  %ls = call i64 @strlen(ptr %s)',
        '  %la = call i64 @strlen(ptr %a)',
        '  %big = icmp ugt i64 %la, %ls',
        '  br i1 %big, label %no, label %cmp',
        'cmp:',
        '  %r = call i32 @memcmp(ptr %s, ptr %a, i64 %la)',
        '  %eq = icmp eq i32 %r, 0',
        '  ret i1 %eq',
        'no:',
        '  ret i1 false',
        '}',
        'define i1 @__rt_str_termina(ptr %s, ptr %a) {',
        'entry:',
        '  %sn = icmp eq ptr %s, null',
        '  %an = icmp eq ptr %a, null',
        '  %bad = or i1 %sn, %an',
        '  br i1 %bad, label %no, label %go',
        'go:',
        '  %ls = call i64 @strlen(ptr %s)',
        '  %la = call i64 @strlen(ptr %a)',
        '  %big = icmp ugt i64 %la, %ls',
        '  br i1 %big, label %no, label %cmp',
        'cmp:',
        '  %off = sub i64 %ls, %la',
        '  %tail = getelementptr i8, ptr %s, i64 %off',
        '  %r = call i32 @strcmp(ptr %tail, ptr %a)',
        '  %eq = icmp eq i32 %r, 0',
        '  ret i1 %eq',
        'no:',
        '  ret i1 false',
        '}',
        'define ptr @__rt_mutex_nuevo_i32(i32 %v) {',
        'entry:',
        '  %m = call ptr @malloc(i64 16)',
        '  %n = icmp eq ptr %m, null',
        '  br i1 %n, label %oom, label %ok',
        'oom:',
        '  call void @__rt_oom_fail()',
        '  unreachable',
        'ok:',
        '  call void @InitializeSRWLock(ptr %m)',
        '  %pv = getelementptr i8, ptr %m, i64 8',
        '  store i32 %v, ptr %pv',
        '  ret ptr %m',
        '}',
        'define i32 @__rt_mutex_cargar_i32(ptr %m) {',
        'entry:',
        '  call void @AcquireSRWLockExclusive(ptr %m)',
        '  %pv = getelementptr i8, ptr %m, i64 8',
        '  %r = load i32, ptr %pv',
        '  call void @ReleaseSRWLockExclusive(ptr %m)',
        '  ret i32 %r',
        '}',
        'define void @__rt_mutex_guardar_i32(ptr %m, i32 %v) {',
        'entry:',
        '  call void @AcquireSRWLockExclusive(ptr %m)',
        '  %pv = getelementptr i8, ptr %m, i64 8',
        '  store i32 %v, ptr %pv',
        '  call void @ReleaseSRWLockExclusive(ptr %m)',
        '  ret void',
        '}',
        'define i32 @__rt_str_parse_i32(ptr %s) {',
        'entry:',
        '  %n = icmp eq ptr %s, null',
        '  br i1 %n, label %zero, label %go',
        'go:',
        '  %r = call i64 @strtol(ptr %s, ptr null, i32 10)',
        '  %r32 = trunc i64 %r to i32',
        '  ret i32 %r32',
        'zero:',
        '  ret i32 0',
        '}',
        'define double @__rt_str_parse_f64(ptr %s) {',
        'entry:',
        '  %n = icmp eq ptr %s, null',
        '  br i1 %n, label %zero, label %go',
        'go:',
        '  %r = call double @strtod(ptr %s, ptr null)',
        '  ret double %r',
        'zero:',
        '  ret double 0.000000e+00',
        '}',
        'define i32 @__rt_u32_add(i32 %a, i32 %b) {',
        'entry:',
        '  %r = add i32 %a, %b',
        '  ret i32 %r',
        '}',
        'define i32 @__rt_u32_shr(i32 %a, i32 %n) {',
        'entry:',
        '  %r = lshr i32 %a, %n',
        '  ret i32 %r',
        '}',
        'define i32 @__rt_u32_shl(i32 %a, i32 %n) {',
        'entry:',
        '  %r = shl i32 %a, %n',
        '  ret i32 %r',
        '}',
        'define i32 @__rt_u32_rotr(i32 %a, i32 %n) {',
        'entry:',
        '  %r = call i32 @llvm.fshr.i32(i32 %a, i32 %a, i32 %n)',
        '  ret i32 %r',
        '}',
        'define i32 @__rt_ord(ptr %s) {',
        'entry:',
        '  %n = icmp eq ptr %s, null',
        '  br i1 %n, label %zero, label %go',
        'go:',
        '  %c = load i8, ptr %s',
        '  %r = zext i8 %c to i32',
        '  ret i32 %r',
        'zero:',
        '  ret i32 0',
        '}',
        'define ptr @__rt_str_char_at(ptr %s, i32 %i) {',
        'entry:',
        '  %sn = icmp eq ptr %s, null',
        '  br i1 %sn, label %fail, label %go',
        'go:',
        '  %l64 = call i64 @strlen(ptr %s)',
        '  %l32 = trunc i64 %l64 to i32',
        '  %neg = icmp slt i32 %i, 0',
        '  %big = icmp sge i32 %i, %l32',
        '  %bad = or i1 %neg, %big',
        '  br i1 %bad, label %fail, label %ok',
        'fail:',
        '  call void @__rt_bounds_fail()',
        '  unreachable',
        'ok:',
        '  %off = sext i32 %i to i64',
        '  %pp = getelementptr i8, ptr %s, i64 %off',
        '  %ch = load i8, ptr %pp',
        '  %r = call ptr @malloc(i64 2)',
        '  %rn = icmp eq ptr %r, null',
        '  br i1 %rn, label %oom, label %put',
        'oom:',
        '  call void @__rt_oom_fail()',
        '  unreachable',
        'put:',
        '  store i8 %ch, ptr %r',
        '  %r1 = getelementptr i8, ptr %r, i64 1',
        '  store i8 0, ptr %r1',
        '  ret ptr %r',
        '}',
        'define i1 @__rt_vec_contiene_i32(ptr %h, i32 %x) {',
        'entry:',
        '  %pl = getelementptr %__rt_vec, ptr %h, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %pd = getelementptr %__rt_vec, ptr %h, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  br label %loop',
        'loop:',
        '  %i = phi i32 [ 0, %entry ], [ %i1, %next ]',
        '  %cond = icmp slt i32 %i, %len',
        '  br i1 %cond, label %body, label %no',
        'body:',
        '  %ii = sext i32 %i to i64',
        '  %pp = getelementptr i64, ptr %data, i64 %ii',
        '  %e64 = load i64, ptr %pp',
        '  %e32 = trunc i64 %e64 to i32',
        '  %eq = icmp eq i32 %e32, %x',
        '  br i1 %eq, label %yes, label %next',
        'yes:',
        '  ret i1 true',
        'next:',
        '  %i1 = add i32 %i, 1',
        '  br label %loop',
        'no:',
        '  ret i1 false',
        '}',
        'define i1 @__rt_vec_contiene_str(ptr %h, ptr %x) {',
        'entry:',
        '  %pl = getelementptr %__rt_vec, ptr %h, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %pd = getelementptr %__rt_vec, ptr %h, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  br label %loop',
        'loop:',
        '  %i = phi i32 [ 0, %entry ], [ %i1, %next ]',
        '  %cond = icmp slt i32 %i, %len',
        '  br i1 %cond, label %body, label %no',
        'body:',
        '  %ii = sext i32 %i to i64',
        '  %pp = getelementptr i64, ptr %data, i64 %ii',
        '  %e64 = load i64, ptr %pp',
        '  %sp = inttoptr i64 %e64 to ptr',
        '  %cc = call i32 @strcmp(ptr %sp, ptr %x)',
        '  %eq = icmp eq i32 %cc, 0',
        '  br i1 %eq, label %yes, label %next',
        'yes:',
        '  ret i1 true',
        'next:',
        '  %i1 = add i32 %i, 1',
        '  br label %loop',
        'no:',
        '  ret i1 false',
        '}',
        'define i1 @__rt_vec_contiene_f64(ptr %h, double %x) {',
        'entry:',
        '  %pl = getelementptr %__rt_vec, ptr %h, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %pd = getelementptr %__rt_vec, ptr %h, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  br label %loop',
        'loop:',
        '  %i = phi i32 [ 0, %entry ], [ %i1, %next ]',
        '  %cond = icmp slt i32 %i, %len',
        '  br i1 %cond, label %body, label %no',
        'body:',
        '  %ii = sext i32 %i to i64',
        '  %pp = getelementptr i64, ptr %data, i64 %ii',
        '  %e64 = load i64, ptr %pp',
        '  %d = bitcast i64 %e64 to double',
        '  %eq = fcmp oeq double %d, %x',
        '  br i1 %eq, label %yes, label %next',
        'yes:',
        '  ret i1 true',
        'next:',
        '  %i1 = add i32 %i, 1',
        '  br label %loop',
        'no:',
        '  ret i1 false',
        '}',
        'define i1 @__rt_vec_contiene_f32(ptr %h, float %x) {',
        'entry:',
        '  %pl = getelementptr %__rt_vec, ptr %h, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %pd = getelementptr %__rt_vec, ptr %h, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  br label %loop',
        'loop:',
        '  %i = phi i32 [ 0, %entry ], [ %i1, %next ]',
        '  %cond = icmp slt i32 %i, %len',
        '  br i1 %cond, label %body, label %no',
        'body:',
        '  %ii = sext i32 %i to i64',
        '  %pp = getelementptr i64, ptr %data, i64 %ii',
        '  %e64 = load i64, ptr %pp',
        '  %d = bitcast i64 %e64 to double',
        '  %f = fptrunc double %d to float',
        '  %eq = fcmp oeq float %f, %x',
        '  br i1 %eq, label %yes, label %next',
        'yes:',
        '  ret i1 true',
        'next:',
        '  %i1 = add i32 %i, 1',
        '  br label %loop',
        'no:',
        '  ret i1 false',
        '}',
        'define void @__rt_vec_rev(ptr %h) {',
        'entry:',
        '  %pl = getelementptr %__rt_vec, ptr %h, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %pd = getelementptr %__rt_vec, ptr %h, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %len1 = sub i32 %len, 1',
        '  br label %loop',
        'loop:',
        '  %i = phi i32 [ 0, %entry ], [ %i1, %cont ]',
        '  %j = phi i32 [ %len1, %entry ], [ %j1, %cont ]',
        '  %cond = icmp slt i32 %i, %j',
        '  br i1 %cond, label %body, label %done',
        'body:',
        '  %ii = sext i32 %i to i64',
        '  %jj = sext i32 %j to i64',
        '  %pi = getelementptr i64, ptr %data, i64 %ii',
        '  %pj = getelementptr i64, ptr %data, i64 %jj',
        '  %va = load i64, ptr %pi',
        '  %vb = load i64, ptr %pj',
        '  store i64 %vb, ptr %pi',
        '  store i64 %va, ptr %pj',
        '  br label %cont',
        'cont:',
        '  %i1 = add i32 %i, 1',
        '  %j1 = sub i32 %j, 1',
        '  br label %loop',
        'done:',
        '  ret void',
        '}',
        'define ptr @__rt_vec_join_str(ptr %h, ptr %sep) {',
        'entry:',
        '  %out = call ptr @__rt_buf_nuevo()',
        '  %pl = getelementptr %__rt_vec, ptr %h, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %pd = getelementptr %__rt_vec, ptr %h, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  br label %loop',
        'loop:',
        '  %i = phi i32 [ 0, %entry ], [ %i2, %cont ]',
        '  %c = icmp slt i32 %i, %len',
        '  br i1 %c, label %body, label %done',
        'body:',
        '  %pos = icmp sgt i32 %i, 0',
        '  %sn0 = icmp ne ptr %sep, null',
        '  %both = and i1 %pos, %sn0',
        '  br i1 %both, label %pushsep, label %nosep',
        'pushsep:',
        '  call void @__rt_buf_push_str(ptr %out, ptr %sep)',
        '  br label %nosep',
        'nosep:',
        '  %ii = sext i32 %i to i64',
        '  %pp = getelementptr i64, ptr %data, i64 %ii',
        '  %e64 = load i64, ptr %pp',
        '  %sp = inttoptr i64 %e64 to ptr',
        '  %spn = icmp ne ptr %sp, null',
        '  br i1 %spn, label %pushe, label %cont',
        'pushe:',
        '  call void @__rt_buf_push_str(ptr %out, ptr %sp)',
        '  br label %cont',
        'cont:',
        '  %i2 = add i32 %i, 1',
        '  br label %loop',
        'done:',
        '  %res = call ptr @__rt_buf_a_str(ptr %out)',
        '  ret ptr %res',
        '}',
        'define void @__rt_vec_insert_i32(ptr %h, i32 %i, i32 %x) {',
        'entry:',
        '  %pl = getelementptr %__rt_vec, ptr %h, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %neg = icmp slt i32 %i, 0',
        '  %over = icmp sgt i32 %i, %len',
        '  %bad = or i1 %neg, %over',
        '  br i1 %bad, label %fail, label %ok',
        'fail:',
        '  call void @__rt_bounds_fail()',
        '  unreachable',
        'ok:',
        '  %need = add i32 %len, 1',
        '  call void @__gen_rt_vec_ensure(ptr %h, i32 %need)',
        '  %pd = getelementptr %__rt_vec, ptr %h, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %start = sub i32 %len, 1',
        '  br label %loop',
        'loop:',
        '  %k = phi i32 [ %start, %ok ], [ %k1, %body ]',
        '  %go = icmp sge i32 %k, %i',
        '  br i1 %go, label %body, label %after',
        'body:',
        '  %kp = add i32 %k, 1',
        '  %pk = getelementptr i64, ptr %data, i32 %k',
        '  %pk1 = getelementptr i64, ptr %data, i32 %kp',
        '  %val = load i64, ptr %pk',
        '  store i64 %val, ptr %pk1',
        '  %k1 = sub i32 %k, 1',
        '  br label %loop',
        'after:',
        '  %x64 = sext i32 %x to i64',
        '  %slot = getelementptr i64, ptr %data, i32 %i',
        '  store i64 %x64, ptr %slot',
        '  store i32 %need, ptr %pl',
        '  ret void',
        '}',
        'define i32 @__rt_vec_remove_i32(ptr %h, i32 %i) {',
        'entry:',
        '  call void @__gen_rt_vec_check(ptr %h, i32 %i)',
        '  %pl = getelementptr %__rt_vec, ptr %h, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %pd = getelementptr %__rt_vec, ptr %h, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %slot = getelementptr i64, ptr %data, i32 %i',
        '  %raw = load i64, ptr %slot',
        '  %newlen = sub i32 %len, 1',
        '  %next = add i32 %i, 1',
        '  br label %loop',
        'loop:',
        '  %k = phi i32 [ %next, %entry ], [ %k1, %body ]',
        '  %go = icmp slt i32 %k, %len',
        '  br i1 %go, label %body, label %after',
        'body:',
        '  %pk = getelementptr i64, ptr %data, i32 %k',
        '  %v = load i64, ptr %pk',
        '  %km1 = sub i32 %k, 1',
        '  %pk1 = getelementptr i64, ptr %data, i32 %km1',
        '  store i64 %v, ptr %pk1',
        '  %k1 = add i32 %k, 1',
        '  br label %loop',
        'after:',
        '  store i32 %newlen, ptr %pl',
        '  %r = trunc i64 %raw to i32',
        '  ret i32 %r',
        '}',
        'define void @__rt_vec_insert_str(ptr %h, i32 %i, ptr %x) {',
        'entry:',
        '  %pl = getelementptr %__rt_vec, ptr %h, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %neg = icmp slt i32 %i, 0',
        '  %over = icmp sgt i32 %i, %len',
        '  %bad = or i1 %neg, %over',
        '  br i1 %bad, label %fail, label %ok',
        'fail:',
        '  call void @__rt_bounds_fail()',
        '  unreachable',
        'ok:',
        '  %need = add i32 %len, 1',
        '  call void @__gen_rt_vec_ensure(ptr %h, i32 %need)',
        '  %pd = getelementptr %__rt_vec, ptr %h, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %start = sub i32 %len, 1',
        '  br label %loop',
        'loop:',
        '  %k = phi i32 [ %start, %ok ], [ %k1, %body ]',
        '  %go = icmp sge i32 %k, %i',
        '  br i1 %go, label %body, label %after',
        'body:',
        '  %kp = add i32 %k, 1',
        '  %pk = getelementptr i64, ptr %data, i32 %k',
        '  %pk1 = getelementptr i64, ptr %data, i32 %kp',
        '  %val = load i64, ptr %pk',
        '  store i64 %val, ptr %pk1',
        '  %k1 = sub i32 %k, 1',
        '  br label %loop',
        'after:',
        '  %x64 = ptrtoint ptr %x to i64',
        '  %slot = getelementptr i64, ptr %data, i32 %i',
        '  store i64 %x64, ptr %slot',
        '  store i32 %need, ptr %pl',
        '  ret void',
        '}',
        'define ptr @__rt_vec_remove_str(ptr %h, i32 %i) {',
        'entry:',
        '  call void @__gen_rt_vec_check(ptr %h, i32 %i)',
        '  %pl = getelementptr %__rt_vec, ptr %h, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %pd = getelementptr %__rt_vec, ptr %h, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %slot = getelementptr i64, ptr %data, i32 %i',
        '  %raw = load i64, ptr %slot',
        '  %newlen = sub i32 %len, 1',
        '  %next = add i32 %i, 1',
        '  br label %loop',
        'loop:',
        '  %k = phi i32 [ %next, %entry ], [ %k1, %body ]',
        '  %go = icmp slt i32 %k, %len',
        '  br i1 %go, label %body, label %after',
        'body:',
        '  %pk = getelementptr i64, ptr %data, i32 %k',
        '  %v = load i64, ptr %pk',
        '  %km1 = sub i32 %k, 1',
        '  %pk1 = getelementptr i64, ptr %data, i32 %km1',
        '  store i64 %v, ptr %pk1',
        '  %k1 = add i32 %k, 1',
        '  br label %loop',
        'after:',
        '  store i32 %newlen, ptr %pl',
        '  %r = inttoptr i64 %raw to ptr',
        '  ret ptr %r',
        '}',
        'define void @__rt_vec_insert_f64(ptr %h, i32 %i, double %x) {',
        'entry:',
        '  %pl = getelementptr %__rt_vec, ptr %h, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %neg = icmp slt i32 %i, 0',
        '  %over = icmp sgt i32 %i, %len',
        '  %bad = or i1 %neg, %over',
        '  br i1 %bad, label %fail, label %ok',
        'fail:',
        '  call void @__rt_bounds_fail()',
        '  unreachable',
        'ok:',
        '  %need = add i32 %len, 1',
        '  call void @__gen_rt_vec_ensure(ptr %h, i32 %need)',
        '  %pd = getelementptr %__rt_vec, ptr %h, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %start = sub i32 %len, 1',
        '  br label %loop',
        'loop:',
        '  %k = phi i32 [ %start, %ok ], [ %k1, %body ]',
        '  %go = icmp sge i32 %k, %i',
        '  br i1 %go, label %body, label %after',
        'body:',
        '  %kp = add i32 %k, 1',
        '  %pk = getelementptr i64, ptr %data, i32 %k',
        '  %pk1 = getelementptr i64, ptr %data, i32 %kp',
        '  %val = load i64, ptr %pk',
        '  store i64 %val, ptr %pk1',
        '  %k1 = sub i32 %k, 1',
        '  br label %loop',
        'after:',
        '  %x64 = bitcast double %x to i64',
        '  %slot = getelementptr i64, ptr %data, i32 %i',
        '  store i64 %x64, ptr %slot',
        '  store i32 %need, ptr %pl',
        '  ret void',
        '}',
        'define double @__rt_vec_remove_f64(ptr %h, i32 %i) {',
        'entry:',
        '  call void @__gen_rt_vec_check(ptr %h, i32 %i)',
        '  %pl = getelementptr %__rt_vec, ptr %h, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %pd = getelementptr %__rt_vec, ptr %h, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %slot = getelementptr i64, ptr %data, i32 %i',
        '  %raw = load i64, ptr %slot',
        '  %newlen = sub i32 %len, 1',
        '  %next = add i32 %i, 1',
        '  br label %loop',
        'loop:',
        '  %k = phi i32 [ %next, %entry ], [ %k1, %body ]',
        '  %go = icmp slt i32 %k, %len',
        '  br i1 %go, label %body, label %after',
        'body:',
        '  %pk = getelementptr i64, ptr %data, i32 %k',
        '  %v = load i64, ptr %pk',
        '  %km1 = sub i32 %k, 1',
        '  %pk1 = getelementptr i64, ptr %data, i32 %km1',
        '  store i64 %v, ptr %pk1',
        '  %k1 = add i32 %k, 1',
        '  br label %loop',
        'after:',
        '  store i32 %newlen, ptr %pl',
        '  %r = bitcast i64 %raw to double',
        '  ret double %r',
        '}',
        'define void @__rt_vec_insert_f32(ptr %h, i32 %i, float %x) {',
        'entry:',
        '  %pl = getelementptr %__rt_vec, ptr %h, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %neg = icmp slt i32 %i, 0',
        '  %over = icmp sgt i32 %i, %len',
        '  %bad = or i1 %neg, %over',
        '  br i1 %bad, label %fail, label %ok',
        'fail:',
        '  call void @__rt_bounds_fail()',
        '  unreachable',
        'ok:',
        '  %need = add i32 %len, 1',
        '  call void @__gen_rt_vec_ensure(ptr %h, i32 %need)',
        '  %pd = getelementptr %__rt_vec, ptr %h, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %start = sub i32 %len, 1',
        '  br label %loop',
        'loop:',
        '  %k = phi i32 [ %start, %ok ], [ %k1, %body ]',
        '  %go = icmp sge i32 %k, %i',
        '  br i1 %go, label %body, label %after',
        'body:',
        '  %kp = add i32 %k, 1',
        '  %pk = getelementptr i64, ptr %data, i32 %k',
        '  %pk1 = getelementptr i64, ptr %data, i32 %kp',
        '  %val = load i64, ptr %pk',
        '  store i64 %val, ptr %pk1',
        '  %k1 = sub i32 %k, 1',
        '  br label %loop',
        'after:',
        '  %xd = fpext float %x to double',
        '  %x64 = bitcast double %xd to i64',
        '  %slot = getelementptr i64, ptr %data, i32 %i',
        '  store i64 %x64, ptr %slot',
        '  store i32 %need, ptr %pl',
        '  ret void',
        '}',
        'define float @__rt_vec_remove_f32(ptr %h, i32 %i) {',
        'entry:',
        '  call void @__gen_rt_vec_check(ptr %h, i32 %i)',
        '  %pl = getelementptr %__rt_vec, ptr %h, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %pd = getelementptr %__rt_vec, ptr %h, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %slot = getelementptr i64, ptr %data, i32 %i',
        '  %raw = load i64, ptr %slot',
        '  %newlen = sub i32 %len, 1',
        '  %next = add i32 %i, 1',
        '  br label %loop',
        'loop:',
        '  %k = phi i32 [ %next, %entry ], [ %k1, %body ]',
        '  %go = icmp slt i32 %k, %len',
        '  br i1 %go, label %body, label %after',
        'body:',
        '  %pk = getelementptr i64, ptr %data, i32 %k',
        '  %v = load i64, ptr %pk',
        '  %km1 = sub i32 %k, 1',
        '  %pk1 = getelementptr i64, ptr %data, i32 %km1',
        '  store i64 %v, ptr %pk1',
        '  %k1 = add i32 %k, 1',
        '  br label %loop',
        'after:',
        '  store i32 %newlen, ptr %pl',
        '  %rd = bitcast i64 %raw to double',
        '  %r = fptrunc double %rd to float',
        '  ret float %r',
        '}',
        'define void @__rt_vec_extend(ptr %h, ptr %oh) {',
        'entry:',
        '  %pl = getelementptr %__rt_vec, ptr %h, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %opl = getelementptr %__rt_vec, ptr %oh, i32 0, i32 1',
        '  %olen = load i32, ptr %opl',
        '  %need = add i32 %len, %olen',
        '  call void @__gen_rt_vec_ensure(ptr %h, i32 %need)',
        '  %pd = getelementptr %__rt_vec, ptr %h, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  %opd = getelementptr %__rt_vec, ptr %oh, i32 0, i32 0',
        '  %odata = load ptr, ptr %opd',
        '  br label %loop',
        'loop:',
        '  %k = phi i32 [ 0, %entry ], [ %k1, %body ]',
        '  %go = icmp slt i32 %k, %olen',
        '  br i1 %go, label %body, label %after',
        'body:',
        '  %ps = getelementptr i64, ptr %odata, i32 %k',
        '  %val = load i64, ptr %ps',
        '  %pos = add i32 %len, %k',
        '  %pdst = getelementptr i64, ptr %data, i32 %pos',
        '  store i64 %val, ptr %pdst',
        '  %k1 = add i32 %k, 1',
        '  br label %loop',
        'after:',
        '  store i32 %need, ptr %pl',
        '  ret void',
        '}',
        'define void @__rt_vec_sort_i32(ptr %h) {',
        'entry:',
        '  %pl = getelementptr %__rt_vec, ptr %h, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %pd = getelementptr %__rt_vec, ptr %h, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  br label %outer',
        'outer:',
        '  %i = phi i32 [ 0, %entry ], [ %i2, %ocont ]',
        '  %ic = icmp slt i32 %i, %len',
        '  br i1 %ic, label %iinit, label %done',
        'iinit:',
        '  %i1 = add i32 %i, 1',
        '  br label %inner',
        'inner:',
        '  %j = phi i32 [ %i1, %iinit ], [ %j2, %inext ]',
        '  %jc = icmp slt i32 %j, %len',
        '  br i1 %jc, label %cmp, label %ocont',
        'cmp:',
        '  %pi = getelementptr i64, ptr %data, i32 %i',
        '  %pj = getelementptr i64, ptr %data, i32 %j',
        '  %va = load i64, ptr %pi',
        '  %vb = load i64, ptr %pj',
        '  %ea = trunc i64 %va to i32',
        '  %eb = trunc i64 %vb to i32',
        '  %gt = icmp sgt i32 %ea, %eb',
        '  br i1 %gt, label %swap, label %inext',
        'swap:',
        '  store i64 %vb, ptr %pi',
        '  store i64 %va, ptr %pj',
        '  br label %inext',
        'inext:',
        '  %j2 = add i32 %j, 1',
        '  br label %inner',
        'ocont:',
        '  %i2 = add i32 %i, 1',
        '  br label %outer',
        'done:',
        '  ret void',
        '}',
        'define void @__rt_vec_sort_str(ptr %h) {',
        'entry:',
        '  %pl = getelementptr %__rt_vec, ptr %h, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %pd = getelementptr %__rt_vec, ptr %h, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  br label %outer',
        'outer:',
        '  %i = phi i32 [ 0, %entry ], [ %i2, %ocont ]',
        '  %ic = icmp slt i32 %i, %len',
        '  br i1 %ic, label %iinit, label %done',
        'iinit:',
        '  %i1 = add i32 %i, 1',
        '  br label %inner',
        'inner:',
        '  %j = phi i32 [ %i1, %iinit ], [ %j2, %inext ]',
        '  %jc = icmp slt i32 %j, %len',
        '  br i1 %jc, label %cmp, label %ocont',
        'cmp:',
        '  %pi = getelementptr i64, ptr %data, i32 %i',
        '  %pj = getelementptr i64, ptr %data, i32 %j',
        '  %va = load i64, ptr %pi',
        '  %vb = load i64, ptr %pj',
        '  %sa = inttoptr i64 %va to ptr',
        '  %sb = inttoptr i64 %vb to ptr',
        '  %cc = call i32 @strcmp(ptr %sa, ptr %sb)',
        '  %gt = icmp sgt i32 %cc, 0',
        '  br i1 %gt, label %swap, label %inext',
        'swap:',
        '  store i64 %vb, ptr %pi',
        '  store i64 %va, ptr %pj',
        '  br label %inext',
        'inext:',
        '  %j2 = add i32 %j, 1',
        '  br label %inner',
        'ocont:',
        '  %i2 = add i32 %i, 1',
        '  br label %outer',
        'done:',
        '  ret void',
        '}',
        'define void @__rt_vec_sort_f64(ptr %h) {',
        'entry:',
        '  %pl = getelementptr %__rt_vec, ptr %h, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %pd = getelementptr %__rt_vec, ptr %h, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  br label %outer',
        'outer:',
        '  %i = phi i32 [ 0, %entry ], [ %i2, %ocont ]',
        '  %ic = icmp slt i32 %i, %len',
        '  br i1 %ic, label %iinit, label %done',
        'iinit:',
        '  %i1 = add i32 %i, 1',
        '  br label %inner',
        'inner:',
        '  %j = phi i32 [ %i1, %iinit ], [ %j2, %inext ]',
        '  %jc = icmp slt i32 %j, %len',
        '  br i1 %jc, label %cmp, label %ocont',
        'cmp:',
        '  %pi = getelementptr i64, ptr %data, i32 %i',
        '  %pj = getelementptr i64, ptr %data, i32 %j',
        '  %va = load i64, ptr %pi',
        '  %vb = load i64, ptr %pj',
        '  %ea = bitcast i64 %va to double',
        '  %eb = bitcast i64 %vb to double',
        '  %gt = fcmp ogt double %ea, %eb',
        '  br i1 %gt, label %swap, label %inext',
        'swap:',
        '  store i64 %vb, ptr %pi',
        '  store i64 %va, ptr %pj',
        '  br label %inext',
        'inext:',
        '  %j2 = add i32 %j, 1',
        '  br label %inner',
        'ocont:',
        '  %i2 = add i32 %i, 1',
        '  br label %outer',
        'done:',
        '  ret void',
        '}',
        'define void @__rt_vec_sort_f32(ptr %h) {',
        'entry:',
        '  %pl = getelementptr %__rt_vec, ptr %h, i32 0, i32 1',
        '  %len = load i32, ptr %pl',
        '  %pd = getelementptr %__rt_vec, ptr %h, i32 0, i32 0',
        '  %data = load ptr, ptr %pd',
        '  br label %outer',
        'outer:',
        '  %i = phi i32 [ 0, %entry ], [ %i2, %ocont ]',
        '  %ic = icmp slt i32 %i, %len',
        '  br i1 %ic, label %iinit, label %done',
        'iinit:',
        '  %i1 = add i32 %i, 1',
        '  br label %inner',
        'inner:',
        '  %j = phi i32 [ %i1, %iinit ], [ %j2, %inext ]',
        '  %jc = icmp slt i32 %j, %len',
        '  br i1 %jc, label %cmp, label %ocont',
        'cmp:',
        '  %pi = getelementptr i64, ptr %data, i32 %i',
        '  %pj = getelementptr i64, ptr %data, i32 %j',
        '  %va = load i64, ptr %pi',
        '  %vb = load i64, ptr %pj',
        '  %ea = bitcast i64 %va to double',
        '  %eb = bitcast i64 %vb to double',
        '  %fa = fptrunc double %ea to float',
        '  %fb = fptrunc double %eb to float',
        '  %gt = fcmp ogt float %fa, %fb',
        '  br i1 %gt, label %swap, label %inext',
        'swap:',
        '  store i64 %vb, ptr %pi',
        '  store i64 %va, ptr %pj',
        '  br label %inext',
        'inext:',
        '  %j2 = add i32 %j, 1',
        '  br label %inner',
        'ocont:',
        '  %i2 = add i32 %i, 1',
        '  br label %outer',
        'done:',
        '  ret void',
        '}',
        'define ptr @__rt_str_split(ptr %s, ptr %sep) {',
        'entry:',
        '  %v = call ptr @__rt_vec_nuevo()',
        '  %sn = icmp eq ptr %s, null',
        '  br i1 %sn, label %done, label %chksep',
        'chksep:',
        '  %sepn = icmp eq ptr %sep, null',
        '  br i1 %sepn, label %unesc, label %seplen0',
        'seplen0:',
        '  %sl = call i64 @strlen(ptr %sep)',
        '  %slen0 = icmp eq i64 %sl, 0',
        '  br i1 %slen0, label %unesc, label %go',
        'unesc:',
        '  call void @__rt_vec_push_str(ptr %v, ptr %s)',
        '  br label %done',
        'go:',
        '  %seplen = call i64 @strlen(ptr %sep)',
        '  br label %loop',
        'loop:',
        '  %p = phi ptr [ %s, %go ], [ %next, %copydone ]',
        '  %q = call ptr @strstr(ptr %p, ptr %sep)',
        '  %qn = icmp eq ptr %q, null',
        '  br i1 %qn, label %last, label %part',
        'last:',
        '  call void @__rt_vec_push_str(ptr %v, ptr %p)',
        '  br label %done',
        'part:',
        '  %pint = ptrtoint ptr %p to i64',
        '  %qint = ptrtoint ptr %q to i64',
        '  %d64 = sub i64 %qint, %pint',
        '  %d1 = add i64 %d64, 1',
        '  %buf = call ptr @malloc(i64 %d1)',
        '  %next = getelementptr i8, ptr %q, i64 %seplen',
        '  br label %copy',
        'copy:',
        '  %k = phi i64 [ 0, %part ], [ %k1, %copybody ]',
        '  %kc = icmp slt i64 %k, %d64',
        '  br i1 %kc, label %copybody, label %copydone',
        'copybody:',
        '  %srcp = getelementptr i8, ptr %p, i64 %k',
        '  %ch = load i8, ptr %srcp',
        '  %dstp = getelementptr i8, ptr %buf, i64 %k',
        '  store i8 %ch, ptr %dstp',
        '  %k1 = add i64 %k, 1',
        '  br label %copy',
        'copydone:',
        '  %z = getelementptr i8, ptr %buf, i64 %d64',
        '  store i8 0, ptr %z',
        '  call void @__rt_vec_push_str(ptr %v, ptr %buf)',
        '  br label %loop',
        'done:',
        '  ret ptr %v',
        '}',
    ]
    if usa_tareas:
        if posix:
            lineas.extend([
                'declare i32 @pthread_create(ptr, ptr, ptr, ptr)',
                'declare i32 @pthread_join(i64, ptr)',
            ])
        else:
            lineas.extend([
                'declare ptr @CreateThread(ptr, i64, ptr, ptr, i32, ptr)',
                'declare i32 @WaitForSingleObject(ptr, i32)',
                'declare i32 @CloseHandle(ptr)',
            ])
    texto = _filtra_llvm_runtime('\n'.join(lineas) + '\n',
                                 usa_tareas, usa_canal, usa_mutex)
    if usa_canal or usa_mutex:
        texto = _reemplaza_bloques_llvm(texto, _LLVM_BLOQUES_CANAL_MUTEX)
    if usa_tareas and posix:
        texto = _reemplaza_bloques_llvm(texto, _LLVM_BLOQUES_TAREAS_POSIX)
    return texto


def mem_c_code():
    """Gestor C de entornos de closure y celdas (registro + liberacion)."""
    return _at_c_code() + r'''
static void** __gen_mem_ptrs = NULL;
static size_t __gen_mem_n = 0;
static size_t __gen_mem_cap = 0;
static int __gen_mem_atexit = 0;
static void (*__gen_tareas_wait_fn)(void);
#ifndef __GEN_TAREAS_VIVAS
#define __GEN_TAREAS_VIVAS
static int __gen_tareas_vivas = 0;
#endif
static volatile int __gen_mem_lock_v = 0;
static void __gen_mem_lock(void) { while (__gen_at_xchg_acq(&__gen_mem_lock_v, 1)) { while (__gen_mem_lock_v) { } } }
static void __gen_mem_unlock(void) { __gen_at_store_rel(&__gen_mem_lock_v, 0); }

static void __gen_mem_liberar_todo(void) {
    size_t i;
    if (__gen_tareas_wait_fn) __gen_tareas_wait_fn();
    __gen_mem_lock();
    for (i = 0; i < __gen_mem_n; i++) {
        free(__gen_mem_ptrs[i]);
    }
    free(__gen_mem_ptrs);
    __gen_mem_ptrs = NULL;
    __gen_mem_n = 0;
    __gen_mem_cap = 0;
    __gen_mem_unlock();
}

static void* __gen_mem_alloc(size_t n) {
    void* p;
    __gen_mem_lock();
    if (!__gen_mem_atexit) {
        __gen_mem_atexit = 1;
        atexit(__gen_mem_liberar_todo);
    }
    p = calloc(1, n ? n : 1);
    if (!p) {
        puts("PANIC: sin memoria");
        exit(1);
    }
    if (__gen_mem_n == __gen_mem_cap) {
        size_t nc = __gen_mem_cap ? __gen_mem_cap * 2 : 16;
        void** np = (void**)realloc(__gen_mem_ptrs, nc * sizeof(void*));
        if (!np) {
            free(p);
            puts("PANIC: sin memoria");
            exit(1);
        }
        __gen_mem_ptrs = np;
        __gen_mem_cap = nc;
    }
    __gen_mem_ptrs[__gen_mem_n++] = p;
    __gen_mem_unlock();
    return p;
}

static void __gen_mem_free_ptr(void* p) {
    size_t i;
    if (!p) return;
    __gen_mem_lock();
    for (i = 0; i < __gen_mem_n; i++) {
        if (__gen_mem_ptrs[i] == p) {
            free(__gen_mem_ptrs[i]);
            __gen_mem_n--;
            __gen_mem_ptrs[i] = __gen_mem_ptrs[__gen_mem_n];
            break;
        }
    }
    __gen_mem_unlock();
}

static int32_t __rt_memoria_viva(void) {
    int32_t r;
    __gen_mem_lock();
    r = (int32_t)__gen_mem_n;
    __gen_mem_unlock();
    return r;
}

static void __rt_memoria_liberar(void) {
    if (__gen_tareas_vivas == 0) __gen_mem_liberar_todo();
}
'''


def mem_llvm_code(con_tareas=False):
    """Gestor LLVM de entornos de closure y celdas (registro + liberacion)."""
    texto = r'''
@__gen_mem_ptrs = internal global ptr null
@__gen_mem_n = internal global i64 0
@__gen_mem_cap = internal global i64 0
@__gen_mem_atexit = internal global i32 0
@__gen_mem_lock_v = internal global i32 0

define internal void @__gen_mem_liberar_todo_body() {
entry:
  %n = load i64, ptr @__gen_mem_n
  %ptrs = load ptr, ptr @__gen_mem_ptrs
  br label %loop
loop:
  %i = phi i64 [ 0, %entry ], [ %inext, %body ]
  %cond = icmp ult i64 %i, %n
  br i1 %cond, label %body, label %done
body:
  %slot = getelementptr ptr, ptr %ptrs, i64 %i
  %p = load ptr, ptr %slot
  call void @free(ptr %p)
  %inext = add i64 %i, 1
  br label %loop
done:
  %has = icmp ne ptr %ptrs, null
  br i1 %has, label %free_arr, label %reset
free_arr:
  call void @free(ptr %ptrs)
  br label %reset
reset:
  store ptr null, ptr @__gen_mem_ptrs
  store i64 0, ptr @__gen_mem_n
  store i64 0, ptr @__gen_mem_cap
  ret void
}

define internal ptr @__gen_mem_alloc_body(i64 %size) {
entry:
  %esz = icmp eq i64 %size, 0
  %sz = select i1 %esz, i64 1, i64 %size
  %p = call ptr @calloc(i64 1, i64 %sz)
  %isnull = icmp eq ptr %p, null
  br i1 %isnull, label %fail, label %ok
fail:
  call void @exit(i32 1)
  unreachable
ok:
  %flag = load i32, ptr @__gen_mem_atexit
  %need = icmp eq i32 %flag, 0
  br i1 %need, label %reg, label %prep
reg:
  store i32 1, ptr @__gen_mem_atexit
  %ar = call i32 @atexit(ptr @__gen_mem_liberar_todo)
  br label %prep
prep:
  %n = load i64, ptr @__gen_mem_n
  %cap = load i64, ptr @__gen_mem_cap
  %full = icmp eq i64 %n, %cap
  br i1 %full, label %grow, label %store
grow:
  %c0 = icmp eq i64 %cap, 0
  %cap2 = mul i64 %cap, 2
  %newcap = select i1 %c0, i64 16, i64 %cap2
  %bytes = mul i64 %newcap, 8
  %old = load ptr, ptr @__gen_mem_ptrs
  %np = call ptr @realloc(ptr %old, i64 %bytes)
  %nnull = icmp eq ptr %np, null
  br i1 %nnull, label %fail2, label %grow_ok
fail2:
  call void @exit(i32 1)
  unreachable
grow_ok:
  store ptr %np, ptr @__gen_mem_ptrs
  store i64 %newcap, ptr @__gen_mem_cap
  br label %store
store:
  %arr = load ptr, ptr @__gen_mem_ptrs
  %slot2 = getelementptr ptr, ptr %arr, i64 %n
  store ptr %p, ptr %slot2
  %n1 = add i64 %n, 1
  store i64 %n1, ptr @__gen_mem_n
  ret ptr %p
}

define internal void @__gen_mem_free_ptr_body(ptr %p) {
entry:
  %isnull = icmp eq ptr %p, null
  br i1 %isnull, label %done, label %search
search:
  %n = load i64, ptr @__gen_mem_n
  %ptrs = load ptr, ptr @__gen_mem_ptrs
  br label %loop
loop:
  %i = phi i64 [ 0, %search ], [ %inext, %next ]
  %cond = icmp ult i64 %i, %n
  br i1 %cond, label %check, label %done
check:
  %slot = getelementptr ptr, ptr %ptrs, i64 %i
  %cur = load ptr, ptr %slot
  %eq = icmp eq ptr %cur, %p
  br i1 %eq, label %found, label %next
found:
  call void @free(ptr %cur)
  %n1 = sub i64 %n, 1
  %lastslot = getelementptr ptr, ptr %ptrs, i64 %n1
  %last = load ptr, ptr %lastslot
  store ptr %last, ptr %slot
  store i64 %n1, ptr @__gen_mem_n
  br label %done
next:
  %inext = add i64 %i, 1
  br label %loop
done:
  ret void
}

define internal i32 @__rt_memoria_viva_body() {
entry:
  %n = load i64, ptr @__gen_mem_n
  %v = trunc i64 %n to i32
  ret i32 %v
}

define internal void @__rt_memoria_liberar_body() {
entry:
  %tv = load i32, ptr @__gen_tareas_n
  %hay = icmp ne i32 %tv, 0
  br i1 %hay, label %skip, label %go
go:
  call void @__gen_mem_liberar_todo_body()
  br label %skip
skip:
  ret void
}

define internal void @__gen_mem_liberar_todo() {
entry:
  %wf = load ptr, ptr @__gen_tareas_wait_fn
  %wfn = icmp ne ptr %wf, null
  br i1 %wfn, label %waiti, label %spin
waiti:
  call void @__gen_tareas_esperar()
  br label %spin
spin:
  %old = atomicrmw xchg ptr @__gen_mem_lock_v, i32 1 acquire
  %was = icmp eq i32 %old, 0
  br i1 %was, label %lock, label %wait
wait:
  %w = load atomic volatile i32, ptr @__gen_mem_lock_v monotonic, align 4
  %wz = icmp eq i32 %w, 0
  br i1 %wz, label %spin, label %wait
lock:
  call void @__gen_mem_liberar_todo_body()
  store atomic i32 0, ptr @__gen_mem_lock_v release, align 4
  ret void
}
define internal ptr @__gen_mem_alloc(i64 %size) {
entry:
  br label %spin
spin:
  %old = atomicrmw xchg ptr @__gen_mem_lock_v, i32 1 acquire
  %was = icmp eq i32 %old, 0
  br i1 %was, label %lock, label %wait
wait:
  %w = load atomic volatile i32, ptr @__gen_mem_lock_v monotonic, align 4
  %wz = icmp eq i32 %w, 0
  br i1 %wz, label %spin, label %wait
lock:
  %r = call ptr @__gen_mem_alloc_body(i64 %size)
  store atomic i32 0, ptr @__gen_mem_lock_v release, align 4
  ret ptr %r
}
define internal i32 @__rt_memoria_viva() {
entry:
  br label %spin
spin:
  %old = atomicrmw xchg ptr @__gen_mem_lock_v, i32 1 acquire
  %was = icmp eq i32 %old, 0
  br i1 %was, label %lock, label %wait
wait:
  %w = load atomic volatile i32, ptr @__gen_mem_lock_v monotonic, align 4
  %wz = icmp eq i32 %w, 0
  br i1 %wz, label %spin, label %wait
lock:
  %r = call i32 @__rt_memoria_viva_body()
  store atomic i32 0, ptr @__gen_mem_lock_v release, align 4
  ret i32 %r
}
define internal void @__gen_mem_free_ptr(ptr %p) {
entry:
  br label %spin
spin:
  %old = atomicrmw xchg ptr @__gen_mem_lock_v, i32 1 acquire
  %was = icmp eq i32 %old, 0
  br i1 %was, label %lock, label %wait
wait:
  %w = load atomic volatile i32, ptr @__gen_mem_lock_v monotonic, align 4
  %wz = icmp eq i32 %w, 0
  br i1 %wz, label %spin, label %wait
lock:
  call void @__gen_mem_free_ptr_body(ptr %p)
  store atomic i32 0, ptr @__gen_mem_lock_v release, align 4
  ret void
}
define internal void @__rt_memoria_liberar() {
entry:
  br label %spin
spin:
  %old = atomicrmw xchg ptr @__gen_mem_lock_v, i32 1 acquire
  %was = icmp eq i32 %old, 0
  br i1 %was, label %lock, label %wait
wait:
  %w = load atomic volatile i32, ptr @__gen_mem_lock_v monotonic, align 4
  %wz = icmp eq i32 %w, 0
  br i1 %wz, label %spin, label %wait
lock:
  call void @__rt_memoria_liberar_body()
  store atomic i32 0, ptr @__gen_mem_lock_v release, align 4
  ret void
}
'''
    if not con_tareas:
        viejo = '''define internal void @__rt_memoria_liberar_body() {
entry:
  %tv = load i32, ptr @__gen_tareas_n
  %hay = icmp ne i32 %tv, 0
  br i1 %hay, label %skip, label %go
go:
  call void @__gen_mem_liberar_todo_body()
  br label %skip
skip:
  ret void
}

define internal void @__gen_mem_liberar_todo() {
entry:
  %wf = load ptr, ptr @__gen_tareas_wait_fn
  %wfn = icmp ne ptr %wf, null
  br i1 %wfn, label %waiti, label %spin
waiti:
  call void @__gen_tareas_esperar()
  br label %spin
spin:'''
        nuevo = '''define internal void @__rt_memoria_liberar_body() {
entry:
  call void @__gen_mem_liberar_todo_body()
  ret void
}

define internal void @__gen_mem_liberar_todo() {
entry:
  br label %spin
spin:'''
        texto = texto.replace(viejo, nuevo)
    return texto



# ---- mapa<K, V> con clave str / valor str: C y LLVM generados ----
_MAPA_VARIANTES_EXTRA = (('str', 'i32'), ('str', 'str'), ('i32', 'str'))


def _mapa_c_variantes():
    """Codigo C de las variantes de Mapa<K, V> distintas de i32->i32."""
    out = ["""
/* ---- mapa con clave str y/o valor str (variantes K, V) ---- */
static uint32_t __gen_rt_mapa_hash_str(const char* s) {
    uint32_t h = 2166136261u;
    if (!s) return h;
    while (*s) { h ^= (unsigned char)*s++; h *= 16777619u; }
    return h;
}
"""]
    for ks, vs in _MAPA_VARIANTES_EXTRA:
        suf = '%s_%s' % (ks, vs)
        kc = 'int32_t' if ks == 'i32' else 'const char*'
        vc = 'int32_t' if vs == 'i32' else 'const char*'
        zv = '0' if vs == 'i32' else '""'
        if ks == 'i32':
            hk = '(uint32_t)k * 2654435761u'
            keq_h = '(m->ks[h] == k)'
            keq_i = '(m->ks[i] == k)'
        else:
            hk = '__gen_rt_mapa_hash_str(k)'
            keq_h = '(strcmp(m->ks[h] ? m->ks[h] : "", k ? k : "") == 0)'
            keq_i = '(strcmp(m->ks[i] ? m->ks[i] : "", k ? k : "") == 0)'
        tpl = """
typedef struct { %KC%* ks; %VC%* vs; unsigned char* us; int32_t cap; int32_t len; } __gen_rt_mapa_%SUF%;
static void __gen_rt_mapa_pon_%SUF%(__gen_rt_mapa_%SUF%* m, %KC% k, %VC% v) {
    uint32_t h = %HASHK% & (uint32_t)(m->cap - 1);
    while (m->us[h] == 1 && !%KEQH%) h = (h + 1) & (uint32_t)(m->cap - 1);
    if (m->us[h] != 1) { m->us[h] = 1; m->ks[h] = k; m->len += 1; }
    m->vs[h] = v;
}
static void __gen_rt_mapa_crece_%SUF%(const char* h) {
    __gen_rt_mapa_%SUF%* m = (__gen_rt_mapa_%SUF%*)(void*)h;
    int32_t ocap = m->cap, i;
    %KC%* oks = m->ks; %VC%* ovs = m->vs; unsigned char* ous = m->us;
    m->cap = ocap * 2; m->len = 0;
    m->ks = (%KC%*)calloc((size_t)m->cap, sizeof(%KC%));
    m->vs = (%VC%*)calloc((size_t)m->cap, sizeof(%VC%));
    m->us = (unsigned char*)calloc((size_t)m->cap, 1);
    if (!m->ks || !m->vs || !m->us) __gen_rt_panic("PANIC: sin memoria");
    for (i = 0; i < ocap; i++) if (ous[i] == 1) __gen_rt_mapa_pon_%SUF%(m, oks[i], ovs[i]);
    free(oks); free(ovs); free(ous);
}
static void __rt_mapa_insertar_%SUF%(const char* h, %KC% k, %VC% v) {
    __gen_rt_mapa_%SUF%* m = (__gen_rt_mapa_%SUF%*)(void*)h;
    if ((m->len + 1) * 10 >= m->cap * 7) __gen_rt_mapa_crece_%SUF%(h);
    __gen_rt_mapa_pon_%SUF%(m, k, v);
}
static %VC% __rt_mapa_obtener_%SUF%(const char* h, %KC% k) {
    __gen_rt_mapa_%SUF%* m = (__gen_rt_mapa_%SUF%*)(void*)h;
    uint32_t mask = (uint32_t)(m->cap - 1), i = %HASHK% & mask;
    while (m->us[i] != 0) {
        if (m->us[i] == 1 && %KEQI%) return m->vs[i];
        i = (i + 1) & mask;
    }
    return %ZV%;
}
static bool __rt_mapa_contiene_%SUF%(const char* h, %KC% k) {
    __gen_rt_mapa_%SUF%* m = (__gen_rt_mapa_%SUF%*)(void*)h;
    uint32_t mask = (uint32_t)(m->cap - 1), i = %HASHK% & mask;
    while (m->us[i] != 0) {
        if (m->us[i] == 1 && %KEQI%) return true;
        i = (i + 1) & mask;
    }
    return false;
}
static %VC% __rt_mapa_quitar_%SUF%(const char* h, %KC% k) {
    __gen_rt_mapa_%SUF%* m = (__gen_rt_mapa_%SUF%*)(void*)h;
    uint32_t mask = (uint32_t)(m->cap - 1), i = %HASHK% & mask;
    while (m->us[i] != 0) {
        if (m->us[i] == 1 && %KEQI%) {
            %VC% v = m->vs[i];
            m->us[i] = 2; m->len -= 1;
            return v;
        }
        i = (i + 1) & mask;
    }
    return %ZV%;
}
static int32_t __rt_mapa_len_%SUF%(const char* h) {
    return ((__gen_rt_mapa_%SUF%*)(void*)h)->len;
}
"""
        tpl = tpl.replace('%SUF%', suf).replace('%KC%', kc).replace('%VC%', vc)
        tpl = tpl.replace('%HASHK%', hk).replace('%KEQH%', keq_h)
        tpl = tpl.replace('%KEQI%', keq_i).replace('%ZV%', zv)
        out.append(tpl)
    return ''.join(out)


def _mapa_llvm_variantes():
    """LLVM IR de las variantes de Mapa<K, V> distintas de i32->i32."""
    L = [
        'define internal i32 @__gen_rt_mapa_hash_str(ptr %s) {',
        'entry:',
        '  %esn = icmp eq ptr %s, null',
        '  %s2 = select i1 %esn, ptr @.rt_empty, ptr %s',
        '  br label %loop',
        'loop:',
        '  %i = phi i64 [ 0, %entry ], [ %i1, %body ]',
        '  %h = phi i32 [ -2128831035, %entry ], [ %h1, %body ]',
        '  %p = getelementptr i8, ptr %s2, i64 %i',
        '  %c = load i8, ptr %p',
        '  %fin = icmp eq i8 %c, 0',
        '  br i1 %fin, label %done, label %body',
        'body:',
        '  %c32 = zext i8 %c to i32',
        '  %x = xor i32 %h, %c32',
        '  %h1 = mul i32 %x, 16777619',
        '  %i1 = add i64 %i, 1',
        '  br label %loop',
        'done:',
        '  ret i32 %h',
        '}',
    ]
    for ks, vs in _MAPA_VARIANTES_EXTRA:
        suf = f'{ks}_{vs}'
        kir = 'i32' if ks == 'i32' else 'ptr'
        vir = 'i32' if vs == 'i32' else 'ptr'
        kbs = '4' if ks == 'i32' else '8'
        vbs = '4' if vs == 'i32' else '8'
        v0 = 'ret i32 0' if vs == 'i32' else 'ret ptr @.rt_empty'
        hk = ('call i32 @__gen_rt_mapa_hash(i32 %k)' if ks == 'i32'
              else 'call i32 @__gen_rt_mapa_hash_str(ptr %k)')

        def cmp_k(idx):
            ls = [
                f'  %pk = getelementptr {kir}, ptr %ks, i64 %{idx}',
                f'  %k2 = load {kir}, ptr %pk',
            ]
            if ks == 'i32':
                ls.append('  %eq = icmp eq i32 %k2, %k')
            else:
                ls.append('  %eq = call i1 @__rt_str_eq(ptr %k2, ptr %k)')
            return ls

        L += [
            f'define internal void @__gen_rt_mapa_pon_{suf}(ptr %m, {kir} %k, {vir} %v) {{',
            'entry:',
            '  %pcap = getelementptr %__rt_mapa, ptr %m, i32 0, i32 3',
            '  %cap = load i32, ptr %pcap',
            '  %mask = sub i32 %cap, 1',
            f'  %hk = {hk}',
            '  %h0 = and i32 %hk, %mask',
            '  %pks = getelementptr %__rt_mapa, ptr %m, i32 0, i32 0',
            '  %ks = load ptr, ptr %pks',
            '  %pus = getelementptr %__rt_mapa, ptr %m, i32 0, i32 2',
            '  %us = load ptr, ptr %pus',
            '  br label %loop',
            'loop:',
            '  %h = phi i32 [ %h0, %entry ], [ %hnext, %step ]',
            '  %h64 = sext i32 %h to i64',
            '  %pu = getelementptr i8, ptr %us, i64 %h64',
            '  %u = load i8, ptr %pu',
            '  %es1 = icmp eq i8 %u, 1',
            '  br i1 %es1, label %full, label %new',
            'full:',
        ] + cmp_k('h64') + [
            '  br i1 %eq, label %setv, label %step',
            'step:',
            '  %h1 = add i32 %h, 1',
            '  %hnext = and i32 %h1, %mask',
            '  br label %loop',
            'new:',
            '  store i8 1, ptr %pu',
            f'  %pkn = getelementptr {kir}, ptr %ks, i64 %h64',
            f'  store {kir} %k, ptr %pkn',
            '  %plen = getelementptr %__rt_mapa, ptr %m, i32 0, i32 4',
            '  %ln = load i32, ptr %plen',
            '  %ln1 = add i32 %ln, 1',
            '  store i32 %ln1, ptr %plen',
            '  br label %setv',
            'setv:',
            '  %pvs = getelementptr %__rt_mapa, ptr %m, i32 0, i32 1',
            '  %vs = load ptr, ptr %pvs',
            f'  %pv = getelementptr {vir}, ptr %vs, i64 %h64',
            f'  store {vir} %v, ptr %pv',
            '  ret void',
            '}',
        ]
        L += [
            f'define internal void @__gen_rt_mapa_crece_{suf}(ptr %m) {{',
            'entry:',
            '  %pks0 = getelementptr %__rt_mapa, ptr %m, i32 0, i32 0',
            '  %oks = load ptr, ptr %pks0',
            '  %pvs0 = getelementptr %__rt_mapa, ptr %m, i32 0, i32 1',
            '  %ovs = load ptr, ptr %pvs0',
            '  %pus0 = getelementptr %__rt_mapa, ptr %m, i32 0, i32 2',
            '  %ous = load ptr, ptr %pus0',
            '  %pcap = getelementptr %__rt_mapa, ptr %m, i32 0, i32 3',
            '  %ocap = load i32, ptr %pcap',
            '  %ncap = add i32 %ocap, %ocap',
            '  %ncap64 = sext i32 %ncap to i64',
            f'  %nks = mul i64 %ncap64, {kbs}',
            f'  %nvs = mul i64 %ncap64, {vbs}',
            '  %ks = call ptr @malloc(i64 %nks)',
            '  %vs = call ptr @malloc(i64 %nvs)',
            '  %us = call ptr @malloc(i64 %ncap64)',
            '  call void @__gen_rt_mapa_zero(ptr %ks, i64 %nks)',
            '  call void @__gen_rt_mapa_zero(ptr %vs, i64 %nvs)',
            '  call void @__gen_rt_mapa_zero(ptr %us, i64 %ncap64)',
            '  store ptr %ks, ptr %pks0',
            '  store ptr %vs, ptr %pvs0',
            '  store ptr %us, ptr %pus0',
            '  store i32 %ncap, ptr %pcap',
            '  %plen = getelementptr %__rt_mapa, ptr %m, i32 0, i32 4',
            '  store i32 0, ptr %plen',
            '  br label %loop',
            'loop:',
            '  %i = phi i32 [ 0, %entry ], [ %i1, %cont ]',
            '  %c = icmp slt i32 %i, %ocap',
            '  br i1 %c, label %body, label %done',
            'body:',
            '  %i64 = sext i32 %i to i64',
            '  %pou = getelementptr i8, ptr %ous, i64 %i64',
            '  %u = load i8, ptr %pou',
            '  %es = icmp eq i8 %u, 1',
            '  br i1 %es, label %rehash, label %cont',
            'rehash:',
            f'  %pok = getelementptr {kir}, ptr %oks, i64 %i64',
            f'  %kk = load {kir}, ptr %pok',
            f'  %pov = getelementptr {vir}, ptr %ovs, i64 %i64',
            f'  %vv = load {vir}, ptr %pov',
            f'  call void @__gen_rt_mapa_pon_{suf}(ptr %m, {kir} %kk, {vir} %vv)',
            '  br label %cont',
            'cont:',
            '  %i1 = add i32 %i, 1',
            '  br label %loop',
            'done:',
            '  call void @free(ptr %oks)',
            '  call void @free(ptr %ovs)',
            '  call void @free(ptr %ous)',
            '  ret void',
            '}',
        ]
        L += [
            f'define void @__rt_mapa_insertar_{suf}(ptr %h, {kir} %k, {vir} %v) {{',
            'entry:',
            '  %plen = getelementptr %__rt_mapa, ptr %h, i32 0, i32 4',
            '  %ln = load i32, ptr %plen',
            '  %ln1 = add i32 %ln, 1',
            '  %a = mul i32 %ln1, 10',
            '  %pcap = getelementptr %__rt_mapa, ptr %h, i32 0, i32 3',
            '  %cap = load i32, ptr %pcap',
            '  %b = mul i32 %cap, 7',
            '  %need = icmp sge i32 %a, %b',
            '  br i1 %need, label %grow, label %go',
            'grow:',
            f'  call void @__gen_rt_mapa_crece_{suf}(ptr %h)',
            '  br label %go',
            'go:',
            f'  call void @__gen_rt_mapa_pon_{suf}(ptr %h, {kir} %k, {vir} %v)',
            '  ret void',
            '}',
        ]
        for op, rt in (('obtener', vir), ('contiene', 'i1'), ('quitar', vir)):
            L += [
                f'define {rt} @__rt_mapa_{op}_{suf}(ptr %h, {kir} %k) {{',
                'entry:',
                '  %pcap = getelementptr %__rt_mapa, ptr %h, i32 0, i32 3',
                '  %cap = load i32, ptr %pcap',
                '  %mask = sub i32 %cap, 1',
                f'  %hk = {hk}',
                '  %h0 = and i32 %hk, %mask',
                '  %pks = getelementptr %__rt_mapa, ptr %h, i32 0, i32 0',
                '  %ks = load ptr, ptr %pks',
                '  %pus = getelementptr %__rt_mapa, ptr %h, i32 0, i32 2',
                '  %us = load ptr, ptr %pus',
            ]
            if op != 'contiene':
                L += [
                    '  %pvs = getelementptr %__rt_mapa, ptr %h, i32 0, i32 1',
                    '  %vs = load ptr, ptr %pvs',
                ]
            L += [
                '  br label %loop',
                'loop:',
                '  %i = phi i32 [ %h0, %entry ], [ %inext, %step ]',
                '  %i64 = sext i32 %i to i64',
                '  %pu = getelementptr i8, ptr %us, i64 %i64',
                '  %u = load i8, ptr %pu',
                '  %emp = icmp eq i8 %u, 0',
                '  br i1 %emp, label %no, label %chk',
                'chk:',
                '  %es1 = icmp eq i8 %u, 1',
                '  br i1 %es1, label %full, label %step',
                'full:',
            ] + cmp_k('i64') + [
                '  br i1 %eq, label %yes, label %step',
                'step:',
                '  %i1 = add i32 %i, 1',
                '  %inext = and i32 %i1, %mask',
                '  br label %loop',
                'yes:',
            ]
            if op == 'contiene':
                L += ['  ret i1 true', 'no:', '  ret i1 false']
            elif op == 'obtener':
                L += [
                    f'  %pv = getelementptr {vir}, ptr %vs, i64 %i64',
                    f'  %vv = load {vir}, ptr %pv',
                    f'  ret {vir} %vv',
                    'no:',
                    f'  {v0}',
                ]
            else:
                L += [
                    '  store i8 2, ptr %pu',
                    '  %plen = getelementptr %__rt_mapa, ptr %h, i32 0, i32 4',
                    '  %ln = load i32, ptr %plen',
                    '  %ln1 = sub i32 %ln, 1',
                    '  store i32 %ln1, ptr %plen',
                    f'  %pv = getelementptr {vir}, ptr %vs, i64 %i64',
                    f'  %vv = load {vir}, ptr %pv',
                    f'  ret {vir} %vv',
                    'no:',
                    f'  {v0}',
                ]
            L.append('}')
        L += [
            f'define i32 @__rt_mapa_len_{suf}(ptr %h) {{',
            'entry:',
            '  %pl = getelementptr %__rt_mapa, ptr %h, i32 0, i32 4',
            '  %l = load i32, ptr %pl',
            '  ret i32 %l',
            '}',
        ]
    return L
