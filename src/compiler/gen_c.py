# -*- coding: utf-8 -*-
"""GENESIS - generador de codigo C desde la IR tipada.
Cadena completa: texto GENESIS -> AST -> tipos -> IR -> C -> gcc -> ejecutable.

Uso:
   python gen_c.py [archivo.gen]         imprime el C generado
   python gen_c.py archivo.gen --run     compila con gcc y lo ejecuta
"""
import os
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'parser'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'semantica'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'ir'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from diagnostico import ErrorBackendNoSoportado  # noqa: E402
from gen_parser import parsear, parsear_archivo  # noqa: E402
from gen_tipos import analiza  # noqa: E402
from gen_tipos_ir import (  # noqa: E402
    DESPLAZAMIENTO_MAX, DESPLAZAMIENTO_MIN,
    TIPO_C, info_array_ir, registra_array_ir, registra_arrays_ir, tipo_a_c)
from gen_ir import a_ir  # noqa: E402
from gen_opt import optimiza  # noqa: E402
from gen_stdlib_rt import RT_FIRMAS_TODAS, usa_runtime, rt_c_code, mem_c_code  # noqa: E402
from gen_entorno import gcc_path, entorno_con, flags_libm  # noqa: E402

CMP_OPS = ('==', '!=', '<', '>', '<=', '>=', '&&', '||')


def _lit_float(valor, sufijo='f'):
    txt = str(valor)
    if '.' not in txt and 'e' not in txt and 'E' not in txt:
        txt += '.0'
    return txt + sufijo


C_RESERVADAS = set(['auto', 'break', 'case', 'char', 'const', 'continue', 'default', 'do', 'double', 'else', 'enum', 'extern', 'float', 'for', 'goto', 'if', 'inline', 'int', 'long', 'register', 'restrict', 'return', 'short', 'signed', 'sizeof', 'static', 'struct', 'switch', 'typedef', 'union', 'unsigned', 'void', 'volatile', 'while', '_Alignas', '_Alignof', '_Atomic', '_Bool', '_Complex', '_Generic', '_Imaginary', '_Noreturn', '_Static_assert', '_Thread_local', 'asm', 'typeof', 'bool', 'true', 'false', 'NULL'])


def _id(n):
    return '__gen_id_' + n if n in C_RESERVADAS else n


def _ref(x):
    return _id(x.replace('%', ''))


def _usa_closures(ir_texto):
    if 'make_closure ' in ir_texto:
        return True
    if re.search(r'fn \w+\(.*?\) -> fn \{', ir_texto):
        return True
    if re.search(r'struct \w+ \{[^}]*: fn[ ,}]', ir_texto):
        return True
    if 'array__fn' in ir_texto or re.search(r'\bslot array fn\[', ir_texto):
        return True
    if re.search(r'__fn\b', ir_texto):
        return True
    return False


def c_de_ir(ir_texto):
    lineas = ir_texto.splitlines()
    sin_cadenas = re.sub(r'"(?:\\.|[^"\\])*"', '""', ir_texto)
    reservados_c = set(re.findall(r'%([A-Za-z_]\w*)', sin_cadenas))
    modo_closures = _usa_closures(ir_texto)
    usa_mem = bool('make_closure ' in ir_texto or ' = alloc ' in ir_texto
                   or '__rt_memoria_' in ir_texto)
    structs = {}
    orden_structs = []
    fns = []
    for linea in lineas:
        s = linea.strip()
        m = re.match(r'struct (\w+) \{ (.*) \}$', s)
        if m:
            campos = []
            for par in m.group(2).split(','):
                if ':' in par:
                    cn, ct = [x.strip() for x in par.split(':', 1)]
                    campos.append((cn, ct))
            structs[m.group(1)] = campos
            orden_structs.append(m.group(1))
            continue
        m = re.match(r'fn (\w+)\((.*?)\) -> ([^\s{]+) \{', s)
        if m:
            params = []
            if m.group(2).strip():
                for p in m.group(2).split(','):
                    pn, pt = [x.strip() for x in p.split(':', 1)]
                    params.append((pn, pt))
            fns.append((m.group(1), m.group(3), params))

    arrays = {}
    orden_arrays = []

    def registra_array(nombre):
        return registra_array_ir(nombre, arrays, orden_arrays)

    registra_arrays_ir(ir_texto, arrays, orden_arrays)

    def tc(tipo):
        if tipo.startswith('ref__'):
            return tc(tipo[5:]) + '*'
        if modo_closures and tipo == 'fn':
            return '__gen_fn'
        c = tipo_a_c(tipo, structs, arrays)
        if c in structs:
            return _id(c)
        return c

    firmas_c = {n: (tc(r), [tc(pt) for _, pt in ps]) for n, r, ps in fns}
    ret_ref_ir = {n: r[5:] for n, r, _ps in fns if r.startswith('ref__')}
    usa_rt = usa_runtime(ir_texto)
    if usa_rt:
        for n_rt, (r_rt, ps_rt) in RT_FIRMAS_TODAS.items():
            firmas_c[n_rt] = (tc(r_rt), [tc(pt) for pt in ps_rt])
    # gfx/api externas (nombres sin __rt_)
    _gfx_firmas = {
        'ventana_abrir': ('i32', ['i32','i32','str']),
        'frame_limpiar': ('void', ['i32','i32','i32']),
        'dibujar_rectangulo': ('void', ['i32','i32','i32','i32','i32','i32','i32']),
        'dibujar_circulo': ('void', ['i32','i32','i32','i32','i32','i32']),
        'presentar': ('i32', []),
        'tiempo_ms': ('i32', []),
        'tecla_pulsada': ('i32', ['i32']),
        'raton_x': ('i32', []),
        'raton_y': ('i32', []),
        'raton_boton': ('i32', ['i32']),
        'buffer_crear': ('i32', ['i32','i32']),
        'buffer_escribir': ('void', ['i32','i32','i32','i32','i32','i32']),
        'instancias_dibujar': ('void', ['i32','i32']),
        'compute_lanzar': ('void', ['i32','i32','i32','i32']),
        'indirect_dibujar': ('void', ['i32','i32']),
        'gfx_fps': ('f32', []),
        'gpu_vram_mb': ('i32', []),
        'gpu_uso_pct': ('i32', []),
    }
    for n_rt, (r_rt, ps_rt) in _gfx_firmas.items():
        if n_rt in ir_texto:
            firmas_c[n_rt] = (tc(r_rt), [tc(pt) for pt in ps_rt])
    firmas_fn = {}
    actual = None
    for linea in lineas:
        s = linea.strip()
        mf = re.match(r'fn (\w+)\(', s)
        if mf:
            actual = mf.group(1)
            continue
        if s == '}':
            actual = None
            continue
        mfs = re.match(r'firma_fn (\w+): (\w+)\((.*)\)', s)
        if mfs and actual is not None:
            params_fn = [tc(p.strip()) for p in mfs.group(3).split(',') if p.strip()]
            firmas_fn[(actual, mfs.group(1))] = (tc(mfs.group(2)), params_fn)

    linea_actual = 1

    def decl_fn(sig, nombre, contexto):
        if sig is None:
            raise ErrorBackendNoSoportado(
                'falta la firma de fn %s en %s' % (nombre, contexto),
                linea=linea_actual, columna=1, codigo='C001', fase='backend_c')
        ret_c, params_c = sig
        return '%s (*%s)(%s)' % (ret_c, _id(nombre), ', '.join(params_c) or 'void')

    def firma_local(nombre):
        return firmas_fn.get((fn_actual, nombre))

    gfx_names = ('ventana_abrir','frame_limpiar','dibujar_rectangulo','dibujar_circulo','presentar','tiempo_ms','tecla_pulsada','raton_x','raton_y','raton_boton','buffer_crear','buffer_escribir','instancias_dibujar','compute_lanzar','indirect_dibujar','gfx_fps','gpu_vram_mb','gpu_uso_pct')
    usa_gfx = any(n in ir_texto for n in gfx_names)
    out = ['#include <stdint.h>', '#include <stdbool.h>', '#include <stdio.h>',
           '#include <stdlib.h>', '']
    if usa_rt or 'streq' in ir_texto:
        out.insert(4, '#include <string.h>')
    if usa_gfx:
        out.append('#include "genesis_gfx_bridge.h"')
    if usa_mem:
        out.extend(mem_c_code().strip('\n').splitlines())
        out.append('')
    if usa_rt:
        out.extend(rt_c_code().strip('\n').splitlines())
        out.append('')
    if modo_closures:
        out.extend(['typedef struct { void *code; void *env; } __gen_fn;', ''])
    out.extend(['static int k_argc = 0;', 'static char** k_argv = NULL;',
           'static int k_arg = 0;', '',
           'static void __genesis_check_bounds(int32_t idx, int32_t len) {',
           '    if ((uint32_t)idx >= (uint32_t)len) {',
           '        puts("PANIC: indice fuera de limites");',
           '        exit(1);',
           '    }',
           '}', '',
           'static void __genesis_check_div(int32_t a, int32_t b, int32_t es_mod) {',
           '    if (b == 0) {',
           '        puts(es_mod ? "PANIC: modulo por cero" : "PANIC: division por cero");',
           '        exit(1);',
           '    }',
           '    if (a == INT32_MIN && b == -1) {',
           '        puts(es_mod ? "PANIC: desbordamiento en modulo" : "PANIC: desbordamiento en division");',
           '        exit(1);',
           '    }',
           '}', '',
           'static void __genesis_check_arith(int32_t a, int32_t b, int32_t op) {',
           '    int64_t r;',
           '    const char* msg;',
           '    if (op == 0) {',
           '        r = (int64_t)a + (int64_t)b;',
           '        msg = "PANIC: desbordamiento en suma";',
           '    } else if (op == 1) {',
           '        r = (int64_t)a - (int64_t)b;',
           '        msg = "PANIC: desbordamiento en resta";',
           '    } else {',
           '        r = (int64_t)a * (int64_t)b;',
           '        msg = "PANIC: desbordamiento en multiplicacion";',
           '    }',
           '    if (r < INT32_MIN || r > INT32_MAX) {',
           '        puts(msg);',
           '        exit(1);',
           '    }',
           '}', '',
           'static void __genesis_check_neg(int32_t a) {',
           '    if (a == INT32_MIN) {',
           '        puts("PANIC: desbordamiento en negacion");',
           '        exit(1);',
           '    }',
           '}', '',
           'static void __genesis_check_shift(int32_t b) {',
           '    if (b < %d || b > %d) {' % (DESPLAZAMIENTO_MIN, DESPLAZAMIENTO_MAX),
           '        puts("PANIC: desplazamiento fuera de rango");',
           '        exit(1);',
           '    }',
           '}', '',
           'static int32_t __genesis_check_fptosi(double v) {'
           '    if (v != v) {',
           '        puts("PANIC: cast a i32 con NaN");',
           '        exit(1);',
           '    }',
           '    if (v > 1.7976931348623157e308 || v < -1.7976931348623157e308) {',
           '        puts("PANIC: cast a i32 con infinito");',
           '        exit(1);',
           '    }',
           '    if (v > 2147483647.0 || v < -2147483648.0) {',
           '        puts("PANIC: cast a i32 fuera de rango");',
           '        exit(1);',
           '    }',
           '    return (int32_t)v;',
           '}', ''])
    if re.search(r'^\s*%t\d+\s*=\s*(?:<<|>>)\s', ir_texto, re.M):
        out.extend([
            'static int32_t __genesis_shift_left(int32_t a, int32_t b) {',
            '    __genesis_check_shift(b);',
            '    uint32_t r = (uint32_t)a << (uint32_t)b;',
            '    if (r <= 2147483647u) {',
            '        return (int32_t)r;',
            '    }',
            '    return -1 - (int32_t)(~r);',
            '}', '',
            'static int32_t __genesis_shift_right(int32_t a, int32_t b) {',
            '    __genesis_check_shift(b);',
            '    if (b == 0) {',
            '        return a;',
            '    }',
            '    if (a >= 0) {',
            '        return (int32_t)((uint32_t)a >> (uint32_t)b);',
            '    }',
            '    return ~((int32_t)(~((uint32_t)a)) >> b);',
            '}', ''])

    def emite_tipo(nombre, vistos):
        if nombre in vistos:
            return
        vistos.add(nombre)
        if nombre in arrays:
            elem, n = arrays[nombre]
            if elem in arrays or elem in structs:
                emite_tipo(elem, vistos)
            out.append('typedef struct {')
            out.append('    %s d[%d];' % (tc(elem), n))
            out.append('} %s;' % _id(nombre))
            out.append('')
        elif nombre in structs:
            for cn, ct in structs[nombre]:
                ct_base = ct[5:] if ct.startswith('ref__') else ct
                if ct_base in structs or ct_base in arrays:
                    emite_tipo(ct_base, vistos)
            out.append('typedef struct {')
            for cn, ct in structs[nombre]:
                out.append('    %s %s;' % (tc(ct), _id(cn)))
            out.append('} %s;' % _id(nombre))
            out.append('')

    vistos_tipos = set()
    for nombre in orden_structs:
        emite_tipo(nombre, vistos_tipos)
    for nombre in orden_arrays:
        emite_tipo(nombre, vistos_tipos)
    for nombre, ret, params in fns:
        partes = []
        for pn, pt in params:
            if pt == 'fn' and not modo_closures:
                partes.append(decl_fn(firmas_fn.get((nombre, pn)), pn, nombre))
            else:
                partes.append('%s %s' % (tc(pt), _id(pn)))
        plist = ', '.join(partes) or 'void'
        if nombre == 'main' and not params:
            plist = 'int argc, char** argv'
        out.append('%s %s(%s);' % (tc(ret), _id(nombre), plist))
    out.append('')
    if modo_closures:
        def _params_c(ps):
            return ', '.join('%s %s' % (tc(pt), _id(pn)) for pn, pt in ps)
        for nombre, ret, params in fns:
            if nombre == 'main':
                continue
            ret_c = tc(ret)
            es_lam_cap = nombre.startswith('__gen_lam') and params and params[0][0] == '__env'
            if not es_lam_cap:
                pc = _params_c(params)
                pre = 'void* __env' + ((', ' + pc) if pc else '')
                out.append('%s __gen_wrap_%s(%s);' % (ret_c, _id(nombre), pre))
            if es_lam_cap:
                th_params = _params_c(params[1:])
                th_pre = 'void* __envp' + ((', ' + th_params) if th_params else '')
                out.append('%s __gen_thunk_%s(%s);' % (ret_c, _id(nombre), th_pre))
        out.append('')
        for nombre, ret, params in fns:
            if nombre == 'main':
                continue
            ret_c = tc(ret)
            es_lam_cap = nombre.startswith('__gen_lam') and params and params[0][0] == '__env'
            if not es_lam_cap:
                pc = _params_c(params)
                pre = 'void* __env' + ((', ' + pc) if pc else '')
                argn = ', '.join(_id(pn) for pn, _ in params)
                out.append('%s __gen_wrap_%s(%s) {' % (ret_c, _id(nombre), pre))
                out.append('    (void)__env;')
                if ret == 'void':
                    out.append('    %s(%s);' % (_id(nombre), argn))
                else:
                    out.append('    return %s(%s);' % (_id(nombre), argn))
                out.append('}')
            if es_lam_cap:
                env_t = params[0][1]
                th_params = _params_c(params[1:])
                th_pre = 'void* __envp' + ((', ' + th_params) if th_params else '')
                argn2 = ', '.join(_id(pn) for pn, _ in params[1:])
                out.append('%s __gen_thunk_%s(%s) {' % (ret_c, _id(nombre), th_pre))
                call_args = ('*((%s*)__envp)' % tc(env_t)) + ((', ' + argn2) if argn2 else '')
                if ret == 'void':
                    out.append('    %s(%s);' % (_id(nombre), call_args))
                else:
                    out.append('    return %s(%s);' % (_id(nombre), call_args))
                out.append('}')
        out.append('')

    en_fn = False
    contador_calls = [0]

    def nuevo_call():
        while True:
            contador_calls[0] += 1
            cv = '__gen_call%d' % contador_calls[0]
            if cv not in reservados_c:
                reservados_c.add(cv)
                return cv

    tipos_temp = {}       # '%tN' -> tipo C
    tipos_ref = {}        # '%tN' -> tipo IR base de referencia
    tipos_slot = {}       # slot -> tipo C
    tipos_ref_slot = {}   # slot ref__T -> tipo IR base T
    tipos_param = {}      # parametro -> tipo C
    fn_actual = None

    for nro, linea in enumerate(lineas, 1):
        linea_actual = nro
        s = linea.strip()
        if not s or s.startswith(';') or s.startswith('#'):
            continue
        if re.match(r'struct \w+ \{', s):
            continue
        m = re.match(r'fn (\w+)\((.*?)\) -> ([^\s{]+) \{', s)
        if m:
            nombre, params, ret = m.group(1), m.group(2), m.group(3)
            plist = []
            tipos_param = {}
            fn_actual = nombre
            tipos_temp.clear()
            tipos_ref.clear()
            tipos_slot.clear()
            tipos_ref_slot.clear()
            if params.strip():
                for p in params.split(','):
                    pn, pt = [x.strip() for x in p.split(':', 1)]
                    if pt == 'fn':
                        if modo_closures:
                            plist.append('__gen_fn %s' % _id(pn))
                        else:
                            plist.append(decl_fn(firmas_fn.get((nombre, pn)), pn, nombre))
                        tipos_param[pn] = 'fn'
                    else:
                        ctype = tc(pt)
                        plist.append('%s %s' % (ctype, _id(pn)))
                        tipos_param[pn] = ctype
            es_main = nombre == 'main' and not plist
            if es_main:
                plist = ['int argc', 'char** argv']
            out.append('%s %s(%s) {' % (tc(ret), _id(nombre), ', '.join(plist) or 'void'))
            if es_main:
                out.append('    k_argc = argc;')
                out.append('    k_argv = argv;')
            en_fn = True
            continue
        if s == '}':
            if en_fn:
                if fn_actual == 'main' and usa_mem:
                    out.append('    __gen_mem_liberar_todo();')
                out.append('}')
                out.append('')
            en_fn = False
            fn_actual = None
            continue
        if s.startswith('firma_fn '):
            continue
        if s.endswith(':') and s.startswith('.'):
            out.append(s[:-1].lstrip('.') + ':;')
            continue

        # --- igualdad de cadenas por contenido
        m = re.match(r'(%t\d+) = streq ([^,]+), (.+)$', s)
        if m:
            destino = _ref(m.group(1))
            out.append('    bool %s = strcmp(%s, %s) == 0;' % (
                destino, _ref(m.group(2).strip()), _ref(m.group(3).strip())))
            tipos_temp[m.group(1)] = 'bool'
            continue

        # --- constantes y flotantes
        m = re.match(r'(%t\d+) = fconst (.+)', s)
        if m:
            nombre = _ref(m.group(1))
            out.append('    float %s = %s;' % (nombre, _lit_float(m.group(2), 'f')))
            tipos_temp[m.group(1)] = 'float'
            continue
        m = re.match(r'(%t\d+) = dconst (.+)', s)
        if m:
            nombre = _ref(m.group(1))
            out.append('    double %s = %s;' % (nombre, _lit_float(m.group(2), '')))
            tipos_temp[m.group(1)] = 'double'
            continue
        m = re.match(r'(%t\d+) = ([fd])(add|sub|mul|div) (.+), (.+)', s)
        if m:
            tipo = 'float' if m.group(2) == 'f' else 'double'
            op = {'add': '+', 'sub': '-', 'mul': '*', 'div': '/'}[m.group(3)]
            destino = _ref(m.group(1))
            out.append('    %s %s = %s %s %s;' % (tipo, destino, _ref(m.group(4)), op, _ref(m.group(5))))
            tipos_temp[m.group(1)] = tipo
            continue
        m = re.match(r'(%t\d+) = (fneg|dneg) (%\w+)', s)
        if m:
            tipo = 'float' if m.group(2) == 'fneg' else 'double'
            destino = _ref(m.group(1))
            out.append('    %s %s = -(%s);' % (tipo, destino, _ref(m.group(3))))
            tipos_temp[m.group(1)] = tipo
            continue
        m = re.match(r'(%t\d+) = ([fd])cmp_(\w+) (.+), (.+)', s)
        if m:
            op = {'lt': '<', 'gt': '>', 'eq': '==', 'ne': '!=', 'le': '<=', 'ge': '>='}.get(m.group(3), '==')
            destino = _ref(m.group(1))
            out.append('    bool %s = %s %s %s;' % (destino, _ref(m.group(4)), op, _ref(m.group(5))))
            tipos_temp[m.group(1)] = 'bool'
            continue
        m = re.match(r'(%t\d+) = boolconst ([01])', s)
        if m:
            nombre = _ref(m.group(1))
            out.append('    bool %s = %s;' % (nombre, 'true' if m.group(2) == '1' else 'false'))
            tipos_temp[m.group(1)] = 'bool'
            continue
        m = re.match(r'(%t\d+) = const (".*"|-?\d+)\s*$', s)
        if m:
            val = m.group(2)
            nombre = _ref(m.group(1))
            if val.startswith('"'):
                out.append('    const char* %s = %s;' % (nombre, val))
                tipos_temp[m.group(1)] = 'const char*'
            else:
                out.append('    int32_t %s = %s;' % (nombre, val))
                tipos_temp[m.group(1)] = 'int32_t'
            continue

        m = re.match(r'(%t\d+) = zero (\w+)$', s)
        if m:
            destino, t = m.group(1), m.group(2)
            nombre = _ref(destino)
            if t == 'fn':
                if modo_closures:
                    out.append('    __gen_fn %s = {NULL, NULL};' % _id(nombre))
                    tipos_temp[destino] = 'fn'
                else:
                    out.append('    void* %s = NULL;' % nombre)
                    tipos_temp[destino] = 'void*'
                continue
            if t.startswith('ref__'):
                ctype = tc(t)
                out.append('    %s %s = NULL;' % (ctype, nombre))
                tipos_temp[destino] = ctype
                tipos_ref[destino] = t[5:]
                continue
            ctype = tc(t)
            if t in TIPO_C:
                out.append('    %s %s = 0;' % (ctype, _id(nombre)))
            else:
                out.append('    %s %s = {0};' % (ctype, _id(nombre)))
            tipos_temp[destino] = ctype
            continue

        # --- conversiones
        m = re.match(r'(%t\d+) = (sitofp_f32|sitofp_f64|fptosi_f32|fptosi_f64|fpext|fptrunc|bitcast) (.+)', s)
        if m:
            op = m.group(2)
            destino = _ref(m.group(1))
            v = _ref(m.group(3).strip())
            if op == 'sitofp_f32':
                tipo, expr = 'float', '(float)(%s)' % v
            elif op == 'sitofp_f64':
                tipo, expr = 'double', '(double)(%s)' % v
            elif op in ('fptosi_f32', 'fptosi_f64'):
                tipo, expr = 'int32_t', '__genesis_check_fptosi((double)(%s))' % v
            elif op == 'fpext':
                tipo, expr = 'double', '(double)(%s)' % v
            elif op == 'fptrunc':
                tipo, expr = 'float', '(float)(%s)' % v
            else:
                tipo, expr = tipos_temp.get(m.group(3).strip(), 'int32_t'), v
            out.append('    %s %s = %s;' % (tipo, destino, expr))
            tipos_temp[m.group(1)] = tipo
            continue
        m = re.match(r'(%t\d+) = alias (.+)', s)
        if m:
            fuente = m.group(2).strip()
            v = _ref(fuente)
            tipo = tipos_temp.get(fuente)
            if tipo is None and fuente.startswith('%'):
                clave = fuente[1:]
                tipo = tipos_slot.get(clave) or tipos_param.get(clave)
            tipo = tipo or 'int32_t'
            destino = _ref(m.group(1))
            out.append('    %s %s = %s;' % (tipo, destino, v))
            tipos_temp[m.group(1)] = tipo
            if fuente in tipos_ref:
                tipos_ref[m.group(1)] = tipos_ref[fuente]
            continue

        # --- referencias a celdas
        m = re.match(r'liberar (%\w+)$', s)
        if m:
            fuente = m.group(1)
            ref = _ref(fuente)
            if tipos_temp.get(fuente) == 'fn':
                out.append('    __gen_mem_free_ptr(%s.env);' % ref)
            else:
                out.append('    __gen_mem_free_ptr(%s);' % ref)
            continue
        m = re.match(r'(%t\d+) = alloc (\w+)$', s)
        if m:
            destino, base = _ref(m.group(1)), m.group(2)
            cb = tc(base)
            out.append('    %s* %s = (%s*)__gen_mem_alloc(sizeof(%s));' % (cb, destino, cb, cb))
            tipos_temp[m.group(1)] = cb + '*'
            tipos_ref[m.group(1)] = base
            continue
        m = re.match(r'(%t\d+) = deref (%\w+)$', s)
        if m:
            fuente = m.group(2)
            base = tipos_ref.get(fuente, 'i32')
            cb = tc(base)
            destino = _ref(m.group(1))
            out.append('    %s %s = *%s;' % (cb, destino, _ref(fuente)))
            tipos_temp[m.group(1)] = cb
            continue
        m = re.match(r'deref_store (%\w+), (.+)$', s)
        if m:
            out.append('    *%s = %s;' % (_ref(m.group(1)), _ref(m.group(2).strip())))
            continue
        m = re.match(r'(%t\d+) = ref_field (%\w+), (\w+)$', s)
        if m:
            fuente, campo = m.group(2), m.group(3)
            base = tipos_ref.get(fuente, 'i32')
            ft_ir = dict(structs.get(base, [])).get(campo, 'i32')
            cft = tc(ft_ir)
            destino = _ref(m.group(1))
            out.append('    %s* %s = &(%s)->%s;' % (cft, destino, _ref(fuente), _id(campo)))
            tipos_temp[m.group(1)] = cft + '*'
            tipos_ref[m.group(1)] = ft_ir
            continue
        m = re.match(r'(%t\d+) = ref_index (%\w+), (.+)$', s)
        if m:
            fuente = m.group(2)
            base = tipos_ref.get(fuente, 'i32')
            elem_ir, n = arrays.get(base, ('i32', None))
            ce = tc(elem_ir)
            idx = _ref(m.group(3).strip())
            if n is not None:
                out.append('    __genesis_check_bounds(%s, %d);' % (idx, n))
            destino = _ref(m.group(1))
            out.append('    %s* %s = &(%s)->d[%s];' % (ce, destino, _ref(fuente), idx))
            tipos_temp[m.group(1)] = ce + '*'
            tipos_ref[m.group(1)] = elem_ir
            continue

        # --- arrays y structs
        m = re.match(r'slot array (\w+)\[(\d+)\] %(\w+)', s)
        if m:
            elem_ir, n, nombre = m.group(1), int(m.group(2)), m.group(3)
            canon = registra_array('array__%s__%d' % (elem_ir, n))
            tipos_slot[nombre] = canon
            out.append('    %s %s = {0};' % (canon, _id(nombre)))
            continue
        m = re.match(r'setindex %(\w+), ([^,]+), (.+)', s)
        if m:
            base = m.group(1)
            idx_raw = m.group(2).strip()
            idx = _ref(idx_raw)
            tipo_base = tipos_slot.get(base) or tipos_param.get(base, 'int32_t')
            elem_ir, n = arrays.get(tipo_base, ('i32', None))
            if n is not None and not idx_raw.isdigit():
                out.append('    __genesis_check_bounds(%s, %d);' % (idx, n))
            out.append('    %s.d[%s] = %s;' % (_id(base), idx, _ref(m.group(3).strip())))
            continue
        m = re.match(r'(%t\d+) = getindex %(\w+), (.+)', s)
        if m:
            base = m.group(2)
            tipo_base = tipos_slot.get(base) or tipos_param.get(base, 'int32_t')
            elem_ir, n = arrays.get(tipo_base, ('i32', None))
            elem = tc(elem_ir)
            idx = _ref(m.group(3).strip())
            if n is not None:
                out.append('    __genesis_check_bounds(%s, %d);' % (idx, n))
            destino = _ref(m.group(1))
            out.append('    %s %s = %s.d[%s];' % (elem, destino, _id(base), idx))
            tipos_temp[m.group(1)] = 'fn' if elem == '__gen_fn' else elem
            continue
        m = re.match(r'setfield %(\w+), (\w+), (.+)', s)
        if m:
            out.append('    %s.%s = %s;' % (_id(m.group(1)), _id(m.group(2)), _ref(m.group(3).strip())))
            continue
        m = re.match(r'(%t\d+) = getfield %(\w+), (\w+)', s)
        if m:
            base, campo = m.group(2), m.group(3)
            tipo_base = tipos_slot.get(base) or tipos_param.get(base, 'int32_t')
            ft = 'int32_t'
            ft_ir = None
            for n, campos in structs.items():
                if tipo_base == n:
                    ft_ir = dict(campos).get(campo, 'i32')
                    ft = tc(ft_ir)
                    break
            destino = _ref(m.group(1))
            out.append('    %s %s = %s.%s;' % (ft, destino, _id(base), _id(campo)))
            if ft_ir is not None and ft_ir.startswith('ref__'):
                tipos_ref[m.group(1)] = ft_ir[5:]
            tipos_temp[m.group(1)] = 'fn' if ft == '__gen_fn' else ft
            continue

        # --- slots, load y store
        m = re.match(r'slot (\w+) %(\w+)', s)
        if m:
            tipo, nombre = m.group(1), m.group(2)
            if tipo == 'fn':
                if modo_closures:
                    out.append('    __gen_fn %s = {NULL, NULL};' % _id(nombre))
                else:
                    sig = firma_local(nombre)
                    out.append('    %s = NULL;' % decl_fn(sig, nombre, fn_actual))
                tipos_slot[nombre] = 'fn'
                continue
            ctype = tc(tipo)
            tipos_slot[nombre] = ctype
            if tipo.startswith('ref__'):
                tipos_ref_slot[nombre] = tipo[5:]
                out.append('    %s %s = 0;' % (ctype, _id(nombre)))
            elif tipo in TIPO_C:
                out.append('    %s %s = 0;' % (ctype, _id(nombre)))
            else:
                out.append('    %s %s = {0};' % (ctype, _id(nombre)))
            continue
        m = re.match(r'store %(\w+), (.+)', s)
        if m:
            out.append('    %s = %s;' % (_id(m.group(1)), _ref(m.group(2).strip())))
            continue
        m = re.match(r'(%t\d+) = load %(\w+)', s)
        if m:
            nombre = m.group(2)
            ctype = tipos_slot.get(nombre) or tipos_param.get(nombre, 'int32_t')
            destino = _ref(m.group(1))
            if ctype == 'fn':
                if modo_closures:
                    out.append('    __gen_fn %s = %s;' % (destino, _id(nombre)))
                else:
                    sig = firma_local(nombre)
                    out.append('    %s = %s;' % (decl_fn(sig, destino, fn_actual), _id(nombre)))
                tipos_temp[m.group(1)] = 'fn'
                continue
            out.append('    %s %s = %s;' % (ctype, destino, _id(nombre)))
            tipos_temp[m.group(1)] = ctype
            if nombre in tipos_ref_slot:
                tipos_ref[m.group(1)] = tipos_ref_slot[nombre]
            continue

        # --- unarios y binarios enteros
        m = re.match(r'(%t\d+) = (!|~|-)(%\w+)', s)
        if m:
            destino = _ref(m.group(1))
            v = _ref(m.group(3))
            if m.group(2) == '!':
                out.append('    bool %s = !(%s);' % (destino, v))
                tipos_temp[m.group(1)] = 'bool'
            else:
                if m.group(2) == '-':
                    out.append('    __genesis_check_neg(%s);' % v)
                out.append('    int32_t %s = %s%s;' % (destino, m.group(2), v))
                tipos_temp[m.group(1)] = 'int32_t'
            continue
        m = re.match(r'(%t\d+) = (\S+) (.+)$', s)
        if m and m.group(2) in ('+', '-', '*', '/', '%', '<<', '>>', '&', '|', '^',
                                '==', '!=', '<', '>', '<=', '>=', '&&', '||'):
            op = m.group(2)
            destino = _ref(m.group(1))
            args = m.group(3)
            a, b = [x.strip() for x in args.split(',', 1)]
            expr = '%s %s %s' % (_ref(a), op, _ref(b))
            if op in ('/', '%'):
                out.append('    __genesis_check_div(%s, %s, %d);' % (
                    _ref(a), _ref(b), 1 if op == '%' else 0))
            elif op in ('+', '-', '*'):
                out.append('    __genesis_check_arith(%s, %s, %d);' % (
                    _ref(a), _ref(b), {'+': 0, '-': 1, '*': 2}[op]))
            elif op == '<<':
                expr = '__genesis_shift_left(%s, %s)' % (_ref(a), _ref(b))
            elif op == '>>':
                expr = '__genesis_shift_right(%s, %s)' % (_ref(a), _ref(b))
            if op in CMP_OPS:
                out.append('    bool %s = %s;' % (destino, expr))
                tipos_temp[m.group(1)] = 'bool'
            else:
                out.append('    int32_t %s = %s;' % (destino, expr))
                tipos_temp[m.group(1)] = 'int32_t'
            continue

        # --- llamadas e IO
        m = re.match(r'(%t\d+) = call (%?\w+)\((.*)\)', s)
        if m:
            nombre = m.group(2)
            args = _ref(m.group(3))
            if nombre == '__rt_tarea_lanzar_i32' and modo_closures:
                _mm = re.match(r'%t\d+', m.group(3).strip())
                if _mm and tipos_temp.get(_mm.group(0)) == 'fn':
                    args = '(__gen_rt_tarea_fn)(%s.code)' % _ref(_mm.group(0))
            if nombre in firmas_c:
                ret = firmas_c[nombre][0]
                out.append('    %s %s = %s(%s);' % (ret, _ref(m.group(1)), _id(nombre), args))
                tipos_temp[m.group(1)] = 'fn' if ret == '__gen_fn' else ret
                if nombre in ret_ref_ir:
                    tipos_ref[m.group(1)] = ret_ref_ir[nombre]
                continue
            sig_actual = firma_local(nombre.lstrip('%'))
            if sig_actual is None:
                raise ErrorBackendNoSoportado(
                    'falta la firma de fn %s en %s' % (nombre, fn_actual),
                    linea=nro, columna=1, codigo='C001', fase='backend_c')
            ret = sig_actual[0]
            if modo_closures:
                obj = _ref(nombre)
                params_fn = ', '.join(sig_actual[1])
                cast = '%s (*)(void*%s)' % (ret, (', ' + params_fn) if params_fn else '')
                cv = nuevo_call()
                out.append('    __gen_fn %s = %s;' % (cv, obj))
                out.append('    %s %s = ((%s)%s.code)(%s.env%s);' % (
                    ret, _ref(m.group(1)), cast, cv, cv, (', ' + args) if args else ''))
                tipos_temp[m.group(1)] = 'fn' if ret == '__gen_fn' else ret
                continue
            out.append('    %s %s = %s(%s);' % (ret, _ref(m.group(1)), _ref(nombre), args))
            tipos_temp[m.group(1)] = ret
            continue
        m = re.match(r'call (%?\w+)\((.*)\)', s)
        if m:
            nombre = m.group(1)
            if modo_closures and nombre not in firmas_c:
                sig_actual = firma_local(nombre.lstrip('%'))
                if sig_actual is None:
                    raise ErrorBackendNoSoportado(
                        'falta la firma de fn %s en %s' % (nombre, fn_actual),
                        linea=nro, columna=1, codigo='C001', fase='backend_c')
                ret, params_fn = sig_actual
                obj = _ref(nombre)
                cast = '%s (*)(void*%s)' % (ret, (', ' + ', '.join(params_fn)) if params_fn else '')
                args = _ref(m.group(2))
                cv = nuevo_call()
                out.append('    __gen_fn %s = %s;' % (cv, obj))
                out.append('    ((%s)%s.code)(%s.env%s);' % (
                    cast, cv, cv, (', ' + args) if args else ''))
                continue
            out.append('    %s(%s);' % (_ref(nombre), _ref(m.group(2))))
            continue
        m = re.match(r'argv (.+)', s)
        if m:
            out.append('    k_arg = %s;' % _ref(m.group(1).strip()))
            continue
        m = re.match(r'(%t\d+) = loadarg\s*$', s)
        if m:
            out.append('    int32_t %s = (k_arg >= 0 && k_arg < k_argc) ? atoi(k_argv[k_arg]) : 0;' % _ref(m.group(1)))
            tipos_temp[m.group(1)] = 'int32_t'
            continue
        m = re.match(r'(%t\d+) = loadargstr\s*$', s)
        if m:
            out.append('    const char *%s = (k_arg >= 0 && k_arg < k_argc) ? k_argv[k_arg] : "";' % _ref(m.group(1)))
            tipos_temp[m.group(1)] = 'const char*'
            continue
        m = re.match(r'(%t\d+) = global %(\w+)', s)
        if m:
            destino, objetivo = _ref(m.group(1)), m.group(2)
            if modo_closures:
                out.append('    __gen_fn %s = { (void*)__gen_wrap_%s, NULL };' % (destino, _id(objetivo)))
                tipos_temp[m.group(1)] = 'fn'
                continue
            sig = firmas_c.get(objetivo)
            out.append('    %s = %s;' % (decl_fn(sig, destino, fn_actual), _id(objetivo)))
            tipos_temp[m.group(1)] = 'fn'
            continue
        m = re.match(r'(%t\d+) = make_closure %(\w+), (%\w+)', s)
        if m and modo_closures:
            destino, lam, envv = _ref(m.group(1)), m.group(2), _ref(m.group(3))
            env_t = tipos_temp.get(m.group(3), 'int32_t')
            out.append('    __gen_fn %s;' % destino)
            out.append('    %s.code = (void*)__gen_thunk_%s;' % (destino, _id(lam)))
            out.append('    %s.env = __gen_mem_alloc(sizeof(%s));' % (destino, env_t))
            out.append('    *((%s*)%s.env) = %s;' % (env_t, destino, envv))
            tipos_temp[m.group(1)] = 'fn'
            continue
        m = re.match(r'(%t\d+) = lee', s)
        if m:
            out.append('    int32_t %s = getchar();' % _ref(m.group(1)))
            tipos_temp[m.group(1)] = 'int32_t'
            continue
        m = re.match(r'assert (.+)', s)
        if m:
            out.append('    if (!(%s)) { printf("ASSERT FALLIDO\\n"); exit(1); }' % _ref(m.group(1)))
            continue
        m = re.match(r'panic (.+)', s)
        if m:
            out.append('    printf("PANIC: %%s\\n", %s); exit(1);' % _ref(m.group(1)))
            continue
        m = re.match(r'printf (.+)', s)
        if m:
            args = re.sub(r'%(\w+)', r'\1', m.group(1))
            out.append('    printf(%s);' % args)
            continue
        m = re.match(r'println (.+)', s)
        if m:
            out.append('    printf("%%s\\n", %s);' % _ref(m.group(1)))
            continue
        m = re.match(r'brfalse (.+), (\.\w+)', s)
        if m:
            out.append('    if (!(%s)) goto %s;' % (_ref(m.group(1)), m.group(2).lstrip('.')))
            continue
        m = re.match(r'jump (\.\w+)', s)
        if m:
            out.append('    goto %s;' % m.group(1).lstrip('.'))
            continue
        m = re.match(r'ret(?:\s+(.+))?$', s)
        if m:
            v = (m.group(1) or '').strip()
            if fn_actual == 'main' and usa_mem:
                out.append('    __gen_mem_liberar_todo();')
            out.append('    return;' if v in ('', 'void') else '    return %s;' % _ref(v))
            continue
        if s.startswith('gpu_'):
            out.append('    /* GPU IR (sin ejecucion CUDA en host): %s */' % s)
        else:
            out.append('    /* no bajado: %s */' % s)
    return '\n'.join(out)


PROGRAMA = '''
module demo;
fn suma(a: i32, b: i32) -> i32 = a + b
fn main() -> i32 {
    mut total = 0;
    for i in 0..10 {
        total += suma(i, 2);
    }
    return total;
}
'''

if __name__ == '__main__':
    if len(sys.argv) > 1 and not sys.argv[1].startswith('--'):
        ruta = sys.argv[1]
        ast = parsear_archivo(ruta)
    else:
        ast = parsear(PROGRAMA)
    from gen_verificador import ErrorIR, exige_ir_valida
    from gen_efectos import analiza_efectos
    analiza(ast)
    efectos = analiza_efectos(ast)
    ir = a_ir(ast)
    try:
        exige_ir_valida(ir, efectos=efectos)
        ir = optimiza(ir, efectos=efectos)
        exige_ir_valida(ir, efectos=efectos)
    except ErrorIR as e:
        print('IR INVALIDA:', e, file=sys.stderr)
        raise SystemExit(2)
    c = c_de_ir(ir)
    print(c)
    if '--run' in sys.argv:
        d = tempfile.mkdtemp(prefix='genesis_')
        src = os.path.join(d, 'prog.c')
        exe = os.path.join(d, 'prog.exe')
        open(src, 'w', encoding='utf-8').write(c)
        gcc = gcc_path()
        env = entorno_con(gcc)
        gfx_names = ('ventana_abrir','frame_limpiar','dibujar_rectangulo','dibujar_circulo','presentar','tiempo_ms','tecla_pulsada','raton_x','raton_y','raton_boton','buffer_crear','buffer_escribir','instancias_dibujar','compute_lanzar','indirect_dibujar','gfx_fps','gpu_vram_mb','gpu_uso_pct')
        usa_gfx = any(n in c for n in gfx_names)
        extra = []
        if usa_gfx:
            rt_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'runtime')
            gfx_backend = os.environ.get('GENESIS_GFX', 'software')
            if '--gfx-vulkan' in sys.argv:
                gfx_backend = 'vulkan'
            if gfx_backend == 'vulkan':
                gfx_c = os.path.join(rt_dir, 'genesis_gfx_api_vulkan.c')
                vk_sdk = os.environ.get('VULKAN_SDK', 'C:/VulkanSDK/1.4.363.0')
                extra = ['-I' + rt_dir, gfx_c, '-I' + vk_sdk + '/Include', '-L' + vk_sdk + '/Lib', '-lvulkan-1', '-lgdi32', '-luser32']
            else:
                gfx_c = os.path.join(rt_dir, 'genesis_gfx_api.c')
                extra = ['-I' + rt_dir, gfx_c, '-lgdi32', '-luser32']
        r = subprocess.run([gcc, src, '-O3', '-march=native', '-o', exe] + extra + flags_libm(), capture_output=True, text=True, env=env)
        if r.returncode != 0:
            print('GCC FALLO:', r.stderr[:800])
            raise SystemExit(1)
        r = subprocess.run([exe], capture_output=True, text=True)
        print()
        print('EJECUTADO -> codigo de salida: %d   (salida: %r)' % (r.returncode, r.stdout[:200]))
