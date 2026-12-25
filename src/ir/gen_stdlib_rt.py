# -*- coding: utf-8 -*-
"""GENESIS - runtime minimo de la biblioteca estandar.

Contiene:
  - firmas IR de las funciones internas `__rt_*` compartidas por semantica,
    IR, verificador y backends;
  - tablas de metodos de los tipos integrados String, Buffer y Vec<T>;
  - implementacion C y LLVM IR de los helpers dinamicos (buffers, vectores y
    ficheros) que usan los backends cuando la IR contiene `__rt_`.
"""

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
    'indice_de': ('index_of', 'i32', ['str']),
    'char_en': ('char_at', 'str', ['i32']),
    'substr': ('substr', 'str', ['i32', 'i32']),
    'subcadena': ('substr', 'str', ['i32', 'i32']),
    'trim': ('trim', 'str', []),
    'recortar': ('trim', 'str', []),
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
}

ELEM_SFX = {'i32': 'i32', 'str': 'str', 'f64': 'f64', 'f32': 'f32'}


def _firmas():
    f = {
        '__rt_buf_nuevo': ('str', ()),
        '__rt_buf_desde': ('str', ('str',)),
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
        '__rt_str_concat': ('str', ('str', 'str')),
        '__rt_i32_a_str': ('str', ('i32',)),
        '__rt_buf_contiene': ('bool', ('str', 'str')),
        '__rt_buf_igual': ('bool', ('str', 'str')),
        '__rt_buf_vacio': ('bool', ('str',)),
        '__rt_buf_libre': ('void', ('str',)),
        '__rt_str_eq': ('bool', ('str', 'str')),
        '__rt_str_len': ('i32', ('str',)),
        '__rt_vec_nuevo': ('str', ()),
        '__rt_vec_len': ('i32', ('str',)),
        '__rt_vec_limpiar': ('void', ('str',)),
        '__rt_vec_libre': ('void', ('str',)),
        '__rt_canal_nuevo': ('str', ()),
        '__rt_canal_enviar_i32': ('void', ('str', 'i32')),
        '__rt_canal_recibir_i32': ('i32', ('str',)),
        '__rt_atomico_nuevo_i32': ('str', ('i32',)),
        '__rt_atomico_sumar_i32': ('void', ('str', 'i32')),
        '__rt_atomico_cargar_i32': ('i32', ('str',)),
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
        '__rt_memoria_viva': ('i32', ()),
        '__rt_memoria_liberar': ('void', ()),
    }
    for sfx in ELEM_SFX.values():
        f['__rt_vec_push_' + sfx] = ('void', ('str', sfx if sfx != 'str' else 'str'))
        f['__rt_vec_get_' + sfx] = (sfx, ('str', 'i32'))
        f['__rt_vec_set_' + sfx] = ('void', ('str', 'i32', sfx))
        f['__rt_vec_pop_' + sfx] = (sfx, ('str',))
    return f


RT_FIRMAS = _firmas()


def usa_runtime(ir_texto):
    return '__rt_' in ir_texto


def _cstr_llvm(nombre, texto):
    datos = (texto + chr(10)).encode('utf-8') + b'\x00'
    esc = ''.join('\\%02X' % b for b in datos)
    return '@%s = private constant [%d x i8] c"%s"' % (nombre, len(datos), esc)


def rt_c_code():
    """Definiciones C de los helpers __rt_* (se insertan solo si se usan)."""
    return r'''
#include <string.h>
#include <errno.h>
#include <math.h>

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

/* ---- canal (cola FIFO de i32) ---- */
typedef struct __gen_rt_cnodo { int32_t v; struct __gen_rt_cnodo* next; } __gen_rt_cnodo;
typedef struct { __gen_rt_cnodo* head; __gen_rt_cnodo* tail; int32_t n; } __gen_rt_canal;

static const char* __rt_canal_nuevo(void) {
    __gen_rt_canal* c = (__gen_rt_canal*)malloc(sizeof(__gen_rt_canal));
    if (!c) __gen_rt_panic("PANIC: sin memoria");
    c->head = 0; c->tail = 0; c->n = 0;
    return (const char*)c;
}
static void __rt_canal_enviar_i32(const char* h, int32_t v) {
    __gen_rt_canal* c = (__gen_rt_canal*)(void*)h;
    __gen_rt_cnodo* nd = (__gen_rt_cnodo*)malloc(sizeof(__gen_rt_cnodo));
    if (!nd) __gen_rt_panic("PANIC: sin memoria");
    nd->v = v; nd->next = 0;
    if (c->tail) c->tail->next = nd; else c->head = nd;
    c->tail = nd;
    c->n += 1;
}
static int32_t __rt_canal_recibir_i32(const char* h) {
    __gen_rt_canal* c = (__gen_rt_canal*)(void*)h;
    __gen_rt_cnodo* nd;
    int32_t v;
    if (!c->head) __gen_rt_panic("PANIC: canal vacio");
    nd = c->head;
    v = nd->v;
    c->head = nd->next;
    if (!c->head) c->tail = 0;
    free(nd);
    c->n -= 1;
    return v;
}

/* ---- atomico i32 ---- */
static const char* __rt_atomico_nuevo_i32(int32_t v) {
    int32_t* p = (int32_t*)malloc(4);
    if (!p) __gen_rt_panic("PANIC: sin memoria");
    __atomic_store_n(p, v, __ATOMIC_SEQ_CST);
    return (const char*)p;
}
static void __rt_atomico_sumar_i32(const char* h, int32_t v) {
    int32_t* p = (int32_t*)(void*)h;
    __atomic_fetch_add(p, v, __ATOMIC_SEQ_CST);
}
static int32_t __rt_atomico_cargar_i32(const char* h) {
    int32_t* p = (int32_t*)(void*)h;
    return __atomic_load_n(p, __ATOMIC_SEQ_CST);
}

/* ---- math ---- */
static int32_t __rt_math_abs_i32(int32_t x) { return x < 0 ? -x : x; }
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
'''


def rt_llvm_code():
    """Declaraciones, tipos y definiciones LLVM IR de los helpers __rt_*."""
    lineas = [
        '%__rt_buf = type { ptr, i32, i32 }',
        '%__rt_vec = type { ptr, i32, i32 }',
        '%__rt_canal = type { ptr, ptr, i32 }',
        '%__rt_cnodo = type { i32, ptr }',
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
        'declare ptr @malloc(i64)',
        'declare ptr @realloc(ptr, i64)',
        'declare void @free(ptr)',
        'declare i64 @strlen(ptr)',
        'declare i32 @strcmp(ptr, ptr)',
        'declare i32 @memcmp(ptr, ptr, i64)',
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
        '  %c = call ptr @malloc(i64 24)',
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
        '  ret ptr %c',
        '}',
        'define void @__rt_canal_enviar_i32(ptr %c, i32 %v) {',
        'entry:',
        '  %nd = call ptr @malloc(i64 16)',
        '  %nul = icmp eq ptr %nd, null',
        '  br i1 %nul, label %oom, label %ok',
        'oom:',
        '  call void @__rt_oom_fail()',
        '  unreachable',
        'ok:',
        '  %pv = getelementptr %__rt_cnodo, ptr %nd, i32 0, i32 0',
        '  store i32 %v, ptr %pv',
        '  %pnx0 = getelementptr %__rt_cnodo, ptr %nd, i32 0, i32 1',
        '  store ptr null, ptr %pnx0',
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
        '  ret void',
        '}',
        'define i32 @__rt_canal_recibir_i32(ptr %c) {',
        'entry:',
        '  %pheadp = getelementptr %__rt_canal, ptr %c, i32 0, i32 0',
        '  %h = load ptr, ptr %pheadp',
        '  %vacio = icmp eq ptr %h, null',
        '  br i1 %vacio, label %fail, label %ok',
        'fail:',
        '  call void @__rt_canal_empty_fail()',
        '  unreachable',
        'ok:',
        '  %pv = getelementptr %__rt_cnodo, ptr %h, i32 0, i32 0',
        '  %v = load i32, ptr %pv',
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
        '  call void @free(ptr %h)',
        '  %pnp = getelementptr %__rt_canal, ptr %c, i32 0, i32 2',
        '  %nn = load i32, ptr %pnp',
        '  %nn1 = sub i32 %nn, 1',
        '  store i32 %nn1, ptr %pnp',
        '  ret i32 %v',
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
    ]
    return '\n'.join(lineas) + '\n'


def mem_c_code():
    """Gestor C de entornos de closure y celdas (registro + liberacion)."""
    return r'''
static void** __gen_mem_ptrs = NULL;
static size_t __gen_mem_n = 0;
static size_t __gen_mem_cap = 0;
static int __gen_mem_atexit = 0;

static void __gen_mem_liberar_todo(void) {
    size_t i;
    for (i = 0; i < __gen_mem_n; i++) {
        free(__gen_mem_ptrs[i]);
    }
    free(__gen_mem_ptrs);
    __gen_mem_ptrs = NULL;
    __gen_mem_n = 0;
    __gen_mem_cap = 0;
}

static void* __gen_mem_alloc(size_t n) {
    void* p;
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
    return p;
}

static int32_t __rt_memoria_viva(void) {
    return (int32_t)__gen_mem_n;
}

static void __rt_memoria_liberar(void) {
    __gen_mem_liberar_todo();
}
'''


def mem_llvm_code():
    """Gestor LLVM de entornos de closure y celdas (registro + liberacion)."""
    return r'''
@__gen_mem_ptrs = internal global ptr null
@__gen_mem_n = internal global i64 0
@__gen_mem_cap = internal global i64 0
@__gen_mem_atexit = internal global i32 0

define internal void @__gen_mem_liberar_todo() {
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

define internal ptr @__gen_mem_alloc(i64 %size) {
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

define internal i32 @__rt_memoria_viva() {
entry:
  %n = load i64, ptr @__gen_mem_n
  %v = trunc i64 %n to i32
  ret i32 %v
}

define internal void @__rt_memoria_liberar() {
entry:
  call void @__gen_mem_liberar_todo()
  ret void
}
'''
