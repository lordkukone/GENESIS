# -*- coding: utf-8 -*-
"""GENESIS - backend LLVM (v0.2): baja la IR tipada de GENESIS a LLVM IR textual (.ll).
Soporta i32, bool, str, f32, f64, structs, arrays, casts, printf y nodos phi.
Cuando clang este instalado: clang prog.ll -o prog.exe

Uso: python gen_llvm.py [archivo.gen]
"""
import os
import re
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'parser'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'semantica'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'ir'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from diagnostico import ErrorBackendNoSoportado  # noqa: E402
from gen_parser import parsear, parsear_archivo  # noqa: E402
from gen_tipos import analiza  # noqa: E402
from gen_tipos_ir import (  # noqa: E402
    DESPLAZAMIENTO_MAX, TIPO_LLVM as TIPO, info_array_ir, registra_array_ir,
    registra_arrays_ir, tipo_a_llvm)
from gen_ir import a_ir  # noqa: E402
from gen_stdlib_rt import (RT_FIRMAS_TODAS, usa_runtime, rt_llvm_code,  # noqa: E402
                           mem_llvm_code, tareas_llvm_code, _mapa_llvm_variantes)

BIN_INT = {'+': 'add', '-': 'sub', '*': 'mul', '/': 'sdiv', '%': 'srem',
           '<<': 'shl', '>>': 'ashr', '&': 'and', '|': 'or', '^': 'xor'}
CMP_INT = {'<': 'slt', '>': 'sgt', '==': 'eq', '!=': 'ne', '<=': 'sle', '>=': 'sge'}
CMP_PTR = {'<': 'ult', '>': 'ugt', '==': 'eq', '!=': 'ne', '<=': 'ule', '>=': 'uge'}
CMP_FLT = {'lt': 'olt', 'gt': 'ogt', 'eq': 'oeq', 'ne': 'une', 'le': 'ole', 'ge': 'oge'}


def _fmt_float(v, es_float=False):
    try:
        x = float(v)
    except (ValueError, TypeError):
        return str(v)
    if es_float:
        try:
            x = struct.unpack('<f', struct.pack('<f', x))[0]
        except OverflowError:
            x = float('-inf') if x < 0 else float('inf')
    return '0x%016X' % struct.unpack('<Q', struct.pack('<d', x))[0]


ESCAPES = {'n': '\n', 't': '\t', 'r': '\r', '\\': '\\', '"': '"', "'": "'", '0': '\x00'}


def _decodifica_cadena(txt):
    res = []
    i = 0
    while i < len(txt):
        if txt[i] == '\\' and i + 1 < len(txt) and txt[i + 1] in ESCAPES:
            res.append(ESCAPES[txt[i + 1]])
            i += 2
            continue
        res.append(txt[i])
        i += 1
    return ''.join(res)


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


def llvm_de_ir(ir_texto, posix=None):
    lineas = ir_texto.splitlines()
    sin_cadenas = re.sub(r'"(?:\\.|[^"\\])*"', '""', ir_texto)
    reservados_llvm = set(re.findall(r'%([A-Za-z_]\w*)', sin_cadenas))
    reservados_llvm.update(('__r', '__env', '__envp', '__envcopy'))
    modo_closures = _usa_closures(ir_texto)
    usa_mem = bool('make_closure ' in ir_texto or ' = alloc ' in ir_texto
                   or '__rt_memoria_' in ir_texto)
    structs = {}       # nombre -> [(campo, tipo genesis)]
    orden_structs = []
    firmas = {}        # nombre -> tipo llvm retorno
    fns_info = []
    for linea in lineas:
        s = linea.strip()
        ms = re.match(r'struct (\w+) \{ (.*) \}$', s)
        if ms:
            campos = []
            if ms.group(2).strip():
                for par in ms.group(2).split(','):
                    if ':' in par:
                        cn, ct = [x.strip() for x in par.split(':', 1)]
                        campos.append((cn, ct))
            structs[ms.group(1)] = campos
            orden_structs.append(ms.group(1))
            continue
        mf = re.match(r'fn (\w+)\((.*?)\) -> ([^\s{]+) \{', s)
        if mf:
            args_tipos = []
            args_nombres = []
            if mf.group(2).strip():
                for p in mf.group(2).split(','):
                    pn, pt = [x.strip() for x in p.split(':', 1)]
                    args_tipos.append(pt)
                    args_nombres.append((pn, pt))
            firmas[mf.group(1)] = (mf.group(3), args_tipos)
            fns_info.append((mf.group(1), mf.group(3), args_nombres))

    usa_rt = usa_runtime(ir_texto)
    if usa_rt:
        for n_rt, (r_rt, ps_rt) in RT_FIRMAS_TODAS.items():
            firmas[n_rt] = (r_rt, list(ps_rt))

    arrays = {}
    orden_arrays = []

    def registra_array(nombre):
        return registra_array_ir(nombre, arrays, orden_arrays)

    registra_arrays_ir(ir_texto, arrays, orden_arrays)

    def tipo_llvm(t):
        if t.startswith('ref__'):
            return 'ptr'
        if modo_closures and t == 'fn':
            return '{ ptr, ptr }'
        return tipo_a_llvm(t, structs, arrays)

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
            args_fn = [tipo_llvm(p.strip()) for p in mfs.group(3).split(',') if p.strip()]
            firmas_fn[(actual, mfs.group(1))] = (tipo_llvm(mfs.group(2)), args_fn)

    def _msg(nombre, texto):
        datos = (texto + chr(10)).encode('utf-8') + b'\x00'
        esc = ''.join(chr(92) + '%02X' % b for b in datos)
        return '@%s = private constant [%d x i8] c"%s"' % (nombre, len(datos), esc)

    msg_bounds = 'PANIC: indice fuera de limites' + chr(10)
    datos_bounds = msg_bounds.encode('utf-8') + b'\x00'
    esc_bounds = ''.join(chr(92) + '%02X' % b for b in datos_bounds)
    cabecera = ['; generado por GENESIS', 'declare i32 @printf(ptr, ...)',
                'declare ptr @malloc(i64)',
                'declare void @exit(i32)', 'declare i32 @getchar()',
                'declare i32 @atoi(ptr)',
                '@.msg_bounds = private constant [%d x i8] c"%s"' % (len(datos_bounds), esc_bounds),
                _msg('.msg_div_cero', 'PANIC: division por cero'),
                _msg('.msg_mod_cero', 'PANIC: modulo por cero'),
                _msg('.msg_div_over', 'PANIC: desbordamiento en division'),
                _msg('.msg_mod_over', 'PANIC: desbordamiento en modulo'),
                _msg('.msg_suma_over', 'PANIC: desbordamiento en suma'),
                _msg('.msg_resta_over', 'PANIC: desbordamiento en resta'),
                _msg('.msg_mul_over', 'PANIC: desbordamiento en multiplicacion'),
                _msg('.msg_neg_over', 'PANIC: desbordamiento en negacion'),
                _msg('.msg_cast_nan', 'PANIC: cast a i32 con NaN'),
                _msg('.msg_cast_inf', 'PANIC: cast a i32 con infinito'),
                _msg('.msg_cast_range', 'PANIC: cast a i32 fuera de rango'),
                _msg('.msg_shift_range', 'PANIC: desplazamiento fuera de rango'),
                'define void @__genesis_check_bounds(i32 %idx, i32 %len) {',
                'entry:',
                '  %ok = icmp ult i32 %idx, %len',
                '  br i1 %ok, label %cont, label %bad',
                'bad:',
                '  %%p = getelementptr [%d x i8], ptr @.msg_bounds, i64 0, i64 0' % len(datos_bounds),
                '  %r = call i32 (ptr, ...) @printf(ptr %p)',
                '  call void @exit(i32 1)',
                '  unreachable',
                'cont:',
                '  ret void',
                '}',
                'define void @__genesis_check_div(i32 %a, i32 %b, i32 %es_mod) {',
                'entry:',
                '  %cero = icmp eq i32 %b, 0',
                '  br i1 %cero, label %div_cero, label %no_cero',
                'div_cero:',
                '  %m0 = icmp ne i32 %es_mod, 0',
                '  %msg0 = select i1 %m0, ptr @.msg_mod_cero, ptr @.msg_div_cero',
                '  %r0 = call i32 (ptr, ...) @printf(ptr %msg0)',
                '  call void @exit(i32 1)',
                '  unreachable',
                'no_cero:',
                '  %min = icmp eq i32 %a, -2147483648',
                '  %menos_uno = icmp eq i32 %b, -1',
                '  %over = and i1 %min, %menos_uno',
                '  br i1 %over, label %desborda, label %ok',
                'desborda:',
                '  %m1 = icmp ne i32 %es_mod, 0',
                '  %msg1 = select i1 %m1, ptr @.msg_mod_over, ptr @.msg_div_over',
                '  %r1 = call i32 (ptr, ...) @printf(ptr %msg1)',
                '  call void @exit(i32 1)',
                '  unreachable',
                'ok:',
                '  ret void',
                '}',
                'define void @__genesis_check_arith(i32 %a, i32 %b, i32 %op) {',
                'entry:',
                '  %ea = sext i32 %a to i64',
                '  %eb = sext i32 %b to i64',
                '  %es_suma = icmp eq i32 %op, 0',
                '  br i1 %es_suma, label %suma, label %no_suma',
                'suma:',
                '  %r_suma = add i64 %ea, %eb',
                '  br label %revisa',
                'no_suma:',
                '  %es_resta = icmp eq i32 %op, 1',
                '  br i1 %es_resta, label %resta, label %mul',
                'resta:',
                '  %r_resta = sub i64 %ea, %eb',
                '  br label %revisa',
                'mul:',
                '  %r_mul = mul i64 %ea, %eb',
                '  br label %revisa',
                'revisa:',
                '  %r = phi i64 [ %r_suma, %suma ], [ %r_resta, %resta ], [ %r_mul, %mul ]',
                '  %bajo = icmp slt i64 %r, -2147483648',
                '  %alto = icmp sgt i64 %r, 2147483647',
                '  %over = or i1 %bajo, %alto',
                '  br i1 %over, label %desborda, label %ok',
                'desborda:',
                '  %m0 = icmp eq i32 %op, 0',
                '  %m1 = icmp eq i32 %op, 1',
                '  %msg_sr = select i1 %m1, ptr @.msg_resta_over, ptr @.msg_mul_over',
                '  %msg = select i1 %m0, ptr @.msg_suma_over, ptr %msg_sr',
                '  %r1 = call i32 (ptr, ...) @printf(ptr %msg)',
                '  call void @exit(i32 1)',
                '  unreachable',
                'ok:',
                '  ret void',
                '}',
                'define void @__genesis_check_neg(i32 %a) {',
                'entry:',
                '  %min = icmp eq i32 %a, -2147483648',
                '  br i1 %min, label %desborda, label %ok',
                'desborda:',
                '  %r = call i32 (ptr, ...) @printf(ptr @.msg_neg_over)',
                '  call void @exit(i32 1)',
                '  unreachable',
                'ok:',
                '  ret void',
                '}',
                'define void @__genesis_check_shift(i32 %b) {',
                'entry:',
                '  %%ok = icmp ult i32 %%b, %d' % (DESPLAZAMIENTO_MAX + 1),
                '  br i1 %ok, label %valido, label %invalido',
                'invalido:',
                '  %r = call i32 (ptr, ...) @printf(ptr @.msg_shift_range)',
                '  call void @exit(i32 1)',
                '  unreachable',
                'valido:',
                '  ret void',
                '}',
                'define i32 @__genesis_check_fptosi(double %v) {'
                'entry:',
                '  %es_nan = fcmp uno double %v, %v',
                '  br i1 %es_nan, label %c_nan, label %c_no_nan',
                'c_nan:',
                '  %rn = call i32 (ptr, ...) @printf(ptr @.msg_cast_nan)',
                '  call void @exit(i32 1)',
                '  unreachable',
                'c_no_nan:',
                '  %pos_inf = fdiv double 1.0, 0.0',
                '  %neg_inf = fdiv double -1.0, 0.0',
                '  %es_pinf = fcmp oeq double %v, %pos_inf',
                '  %es_ninf = fcmp oeq double %v, %neg_inf',
                '  %es_inf = or i1 %es_pinf, %es_ninf',
                '  br i1 %es_inf, label %c_inf, label %c_no_inf',
                'c_inf:',
                '  %ri = call i32 (ptr, ...) @printf(ptr @.msg_cast_inf)',
                '  call void @exit(i32 1)',
                '  unreachable',
                'c_no_inf:',
                '  %alto = fcmp ogt double %v, 2147483647.0',
                '  %bajo = fcmp olt double %v, -2147483648.0',
                '  %fuera = or i1 %alto, %bajo',
                '  br i1 %fuera, label %c_rango, label %c_ok',
                'c_rango:',
                '  %rr = call i32 (ptr, ...) @printf(ptr @.msg_cast_range)',
                '  call void @exit(i32 1)',
                '  unreachable',
                'c_ok:',
                '  %res = fptosi double %v to i32',
                '  ret i32 %res',
                '}',
                '@__gen_argc = internal global i32 0',
                '@__gen_argv = internal global ptr null',
                '@__gen_argi = internal global i32 0',
                'define internal i32 @__gen_readarg() {',
                'entry:',
                '  %idx = load i32, ptr @__gen_argi',
                '  %argc = load i32, ptr @__gen_argc',
                '  %lo = icmp sge i32 %idx, 0',
                '  %hi = icmp slt i32 %idx, %argc',
                '  %ok = and i1 %lo, %hi',
                '  br i1 %ok, label %val, label %nada',
                'val:',
                '  %argv = load ptr, ptr @__gen_argv',
                '  %p = getelementptr ptr, ptr %argv, i32 %idx',
                '  %s = load ptr, ptr %p',
                '  %v = call i32 @atoi(ptr %s)',
                '  ret i32 %v',
                'nada:',
                '  ret i32 0',
                '}', '']
    if 'loadargstr' in ir_texto:
        cabecera.extend([
            '@__gen_empty_str = internal constant [1 x i8] zeroinitializer',
            'define internal ptr @__gen_readargstr() {',
            'entry:',
            '  %idx = load i32, ptr @__gen_argi',
            '  %argc = load i32, ptr @__gen_argc',
            '  %lo = icmp sge i32 %idx, 0',
            '  %hi = icmp slt i32 %idx, %argc',
            '  %ok = and i1 %lo, %hi',
            '  br i1 %ok, label %val, label %nada',
            'val:',
            '  %argv = load ptr, ptr @__gen_argv',
            '  %p = getelementptr ptr, ptr %argv, i32 %idx',
            '  %s = load ptr, ptr %p',
            '  ret ptr %s',
            'nada:',
            '  ret ptr @__gen_empty_str',
            '}', ''])
    if usa_mem:
        cabecera.insert(5, 'declare ptr @calloc(i64, i64)')
        cabecera.insert(5, 'declare i32 @atexit(ptr)')
        if not usa_rt:
            cabecera.insert(5, 'declare void @free(ptr)')
            cabecera.insert(5, 'declare ptr @realloc(ptr, i64)')
    if 'streq' in ir_texto and not usa_rt:
        cabecera.insert(5, 'declare i32 @strcmp(ptr, ptr)')
    def emite_tipo(nombre, vistos):
        if nombre in vistos:
            return
        vistos.add(nombre)
        if nombre in arrays:
            elem, n = arrays[nombre]
            if elem in arrays or elem in structs:
                emite_tipo(elem, vistos)
            cabecera.append('%%%s = type [%d x %s]' % (nombre, n, tipo_llvm(elem)))
        elif nombre in structs:
            for _, ct in structs[nombre]:
                ct_base = ct[5:] if ct.startswith('ref__') else ct
                if ct_base in structs or ct_base in arrays:
                    emite_tipo(ct_base, vistos)
            campos = ', '.join(tipo_llvm(ct) for _, ct in structs[nombre]) or ''
            cabecera.append('%%%s = type { %s }' % (nombre, campos))

    vistos_tipos = set()
    for nombre in orden_structs:
        emite_tipo(nombre, vistos_tipos)
    for nombre in orden_arrays:
        emite_tipo(nombre, vistos_tipos)
    usa_tareas = '__rt_tarea_' in ir_texto
    if usa_rt:
        cabecera.extend(rt_llvm_code(ir_texto, posix=posix).splitlines())
    if usa_mem:
        cabecera.extend(mem_llvm_code(con_tareas=usa_tareas).strip('\n').splitlines())
    if usa_rt or usa_mem:
        cabecera.extend(tareas_llvm_code(con_tareas=usa_tareas,
                                          posix=posix).strip('\n').splitlines())
    if usa_rt:
        cabecera.extend(_mapa_llvm_variantes())
    cabecera.append('')

    out = []
    cadenas = []
    contador = [0]
    usa_assert = False

    def nuevo(prefijo):
        while True:
            contador[0] += 1
            nombre = '%s%d' % (prefijo, contador[0])
            if nombre not in reservados_llvm:
                reservados_llvm.add(nombre)
                return nombre

    def val_llvm(v):
        v = v.strip()
        if v.startswith('%'):
            return v
        if v in ('true', 'false', 'null'):
            return v
        if re.match(r'^-?\d+(\.\d+)?([eE][+-]?\d+)?$', v):
            return v
        return '%' + v

    # estado por funcion
    slots = {}
    params_tipo = {}
    params_fn = set()
    tipos_temp = {}
    tipos_ref = {}
    ret_actual = 'i32'
    terminado = False
    allocas = []
    punto_allocas = 0

    def tipo_valor(v):
        v = v.strip()
        if v in tipos_temp:
            return tipos_temp[v]
        if v in ('true', 'false'):
            return 'i1'
        if re.match(r'^-?\d+\.\d+', v):
            return 'double'
        return 'i32'

    def tipo_slot_base(base):
        if base in params_fn:
            return params_tipo.get(base, 'i32')
        if base in slots:
            return slots[base]
        return 'i32'

    def tipo_valor_base(base):
        if base in params_tipo:
            return params_tipo[base]
        clave = '%' + base
        if clave in tipos_temp:
            return tipos_temp[clave]
        if base in slots:
            return slots[base]
        return 'i32'

    def es_base_ssa(base):
        return ('%' + base) in tipos_temp or (
            base in params_fn and ('p_' + base) not in slots)

    def ptr_base(base):
        if base in params_fn and ('p_' + base) in slots:
            return '%p_' + base
        return '%' + base

    def info_base_array(base):
        if base in params_fn and ('p_' + base) in slots:
            return '%p_' + base, slots['p_' + base]
        return '%' + base, slots.get(base, '%array__i32__0')

    def datos_array(tipo_arr):
        info = info_array_ir(tipo_arr.lstrip('%'))
        if info:
            elem, n = info
            return n, tipo_llvm(elem)
        return None, 'i32'

    def info_campo(tb, campo):
        campos = structs.get(tb.lstrip('%'), [])
        for i, (cn, ct) in enumerate(campos):
            if cn == campo:
                return i, tipo_llvm(ct)
        return 0, 'i32'

    def busca_campo(base, campo):
        return info_campo(tipo_slot_base(base), campo)

    def indice_siguiente(i):
        j = i + 1
        while j < len(lineas):
            sj = lineas[j].strip()
            if sj and not sj.startswith((';', '#')):
                return sj
            j += 1
        return ''

    if modo_closures:
        for nombre, ret, params in fns_info:
            if nombre == 'main':
                continue
            ret_ll = tipo_llvm(ret)
            es_lam_cap = nombre.startswith('__gen_lam') and params and params[0][0] == '__env'
            if not es_lam_cap:
                plist = ['ptr %__env'] + ['%s %%%s' % (tipo_llvm(pt), pn) for pn, pt in params]
                args = ', '.join('%s %%%s' % (tipo_llvm(pt), pn) for pn, pt in params)
                out.append('define %s @__gen_wrap_%s(%s) {' % (ret_ll, nombre, ', '.join(plist)))
                out.append('entry:')
                if ret == 'void':
                    out.append('  call void @%s(%s)' % (nombre, args))
                    out.append('  ret void')
                else:
                    out.append('  %%__r = call %s @%s(%s)' % (ret_ll, nombre, args))
                    out.append('  ret %s %%__r' % ret_ll)
                out.append('}')
                out.append('')
            if es_lam_cap:
                env_t = params[0][1]
                env_ll = tipo_llvm(env_t)
                plist = ['ptr %__envp'] + ['%s %%%s' % (tipo_llvm(pt), pn) for pn, pt in params[1:]]
                args = ['%s %%__envcopy' % env_ll] + ['%s %%%s' % (tipo_llvm(pt), pn) for pn, pt in params[1:]]
                out.append('define %s @__gen_thunk_%s(%s) {' % (ret_ll, nombre, ', '.join(plist)))
                out.append('entry:')
                out.append('  %%__envcopy = load %s, ptr %%__envp' % env_ll)
                if ret == 'void':
                    out.append('  call void @%s(%s)' % (nombre, ', '.join(args)))
                    out.append('  ret void')
                else:
                    out.append('  %%__r = call %s @%s(%s)' % (ret_ll, nombre, ', '.join(args)))
                    out.append('  ret %s %%__r' % ret_ll)
                out.append('}')
                out.append('')
    i = 0
    while i < len(lineas):
        s = lineas[i].strip()
        i += 1
        if not s or s.startswith(';') or s.startswith('#'):
            continue
        if re.match(r'struct \w+ \{', s):
            continue
        m = re.match(r'fn (\w+)\((.*?)\) -> ([^\s{]+) \{', s)
        if m:
            nombre_fn, params, ret = m.group(1), m.group(2), m.group(3)
            ret_actual = tipo_llvm(ret)
            slots = {}
            params_tipo = {}
            params_fn = set()
            tipos_temp = {}
            tipos_ref = {}
            tipos_ref_slot = {}
            params_ref = {}
            terminado = False
            allocas = []
            punto_allocas = 0
            mapa_bloque = {'entry': 'entry'}
            bloque_ssa = 'entry'
            phis_pend = []
            plist = []
            if params.strip():
                for p in params.split(','):
                    pn, pt = [x.strip() for x in p.split(':', 1)]
                    params_fn.add(pn)
                    params_tipo[pn] = tipo_llvm(pt)
                    if pt.startswith('ref__'):
                        params_ref[pn] = pt[5:]
                        tipos_ref['%' + pn] = pt[5:]
                    plist.append('%s %%%s' % (tipo_llvm(pt), pn))
            es_main = nombre_fn == 'main' and not plist
            if es_main:
                out.append('define %s @main(i32 %%__gen_argc_in, ptr %%__gen_argv_in) {' % ret_actual)
            else:
                out.append('define %s @%s(%s) {' % (ret_actual, nombre_fn, ', '.join(plist)))
            out.append('entry:')
            if es_main:
                out.append('  store i32 %__gen_argc_in, ptr @__gen_argc')
                out.append('  store ptr %__gen_argv_in, ptr @__gen_argv')
            punto_allocas = len(out)
            continue
        if s == '}':
            # Resuelve los phi con las etiquetas LLVM reales: assert/brfalse
            # pueden crear bloques nuevos (__gen_ok, __gen_bt) que sustituyen
            # a la etiqueta SSA de origen.
            for idx_out, destino, tl, entradas in phis_pend:
                reales = ['[ %s, %%%s ]' % (val, mapa_bloque.get(pred, pred))
                          for val, pred in entradas]
                out[idx_out] = '  %s = phi %s %s' % (destino, tl, ', '.join(reales))
            phis_pend = []
            mapa_bloque = {}
            # Todos los alloca van al bloque entry; si se emiten dentro de un
            # bucle, -O0 reserva pila en cada iteracion hasta desbordarla.
            if allocas:
                out[punto_allocas:punto_allocas] = allocas
                allocas = []
            if not terminado:
                if nombre_fn == 'main' and usa_mem:
                    out.append('  call void @__gen_mem_liberar_todo()')
                out.append('  ret void' if ret_actual == 'void' else '  unreachable')
            out.append('}')
            out.append('')
            continue
        if s.startswith('firma_fn '):
            continue
        if s.endswith(':') and s.startswith('.'):
            etiqueta = s[1:-1]
            if not terminado:
                out.append('  br label %%%s' % etiqueta)
            out.append(etiqueta + ':')
            bloque_ssa = etiqueta
            mapa_bloque[etiqueta] = etiqueta
            terminado = False
            continue
        if terminado:
            continue  # codigo muerto tras un terminador hasta la siguiente etiqueta

        # --- phi
        mp = re.match(r'(%t\d+) = phi (\S+) (.+)$', s)
        if mp:
            destino, t_ir, resto = mp.group(1), mp.group(2), mp.group(3)
            tl = tipo_llvm(t_ir)
            entradas = []
            for par in re.findall(r'([\w.]+):\s*([^,]+)', resto):
                pred, val = par[0].strip(), par[1].strip()
                if pred.startswith('.'):
                    pred = pred[1:]
                entradas.append((val_llvm(val), pred))
            out.append('')  # se completa al cerrar la funcion
            phis_pend.append((len(out) - 1, destino, tl, entradas))
            tipos_temp[destino] = tl
            continue

        # --- SSA funcional de agregados
        m = re.match(r'(%t\d+) = zero (\S+)', s)
        if m:
            destino, t_ir = m.group(1), m.group(2)
            tl = tipo_llvm(t_ir)
            if modo_closures and t_ir == 'fn':
                z = 'zeroinitializer'
            elif tl == 'ptr' or t_ir == 'fn':
                z = 'null'
            elif t_ir in structs or t_ir in arrays or t_ir.startswith('array__'):
                z = 'zeroinitializer'
            elif tl == 'i1':
                z = 'false'
            elif tl in ('float', 'double'):
                z = '0.0'
            else:
                z = '0'
            out.append('  %s = freeze %s %s' % (destino, tl, z))
            tipos_temp[destino] = tl
            continue
        m = re.match(r'(%t\d+) = setfield %(\w+), (\w+), (.+)', s)
        if m:
            destino, base, campo, v = m.group(1), m.group(2), m.group(3), val_llvm(m.group(4))
            tb = tipo_valor_base(base)
            idx, ft = info_campo(tb, campo)
            out.append('  %s = insertvalue %s %%%s, %s %s, %d' % (
                destino, tb, base, ft, v, idx))
            tipos_temp[destino] = tb
            continue
        m = re.match(r'(%t\d+) = setindex %(\w+), ([^,]+), (.+)', s)
        if m:
            destino, base = m.group(1), m.group(2)
            idx_txt = m.group(3).strip()
            val = val_llvm(m.group(4))
            tl = tipo_valor_base(base)
            n, elem = datos_array(tl)
            lit = '[%d x %s]' % (n, elem) if n is not None else tl
            if re.match(r'^\d+$', idx_txt):
                out.append('  %s = insertvalue %s %%%s, %s %s, %s' % (
                    destino, tl, base, elem, val, idx_txt))
            else:
                idx_ll = val_llvm(idx_txt)
                if n is not None:
                    out.append('  call void @__genesis_check_bounds(i32 %s, i32 %d)' % (idx_ll, n))
                tmp = nuevo('ai')
                allocas.append('  %%%s = alloca %s' % (tmp, tl))
                out.append('  store %s %%%s, ptr %%%s' % (tl, base, tmp))
                gep = nuevo('g')
                out.append('  %%%s = getelementptr %s, ptr %%%s, i32 0, i32 %s' % (
                    gep, lit, tmp, idx_ll))
                out.append('  store %s %s, ptr %%%s' % (elem, val, gep))
                out.append('  %s = load %s, ptr %%%s' % (destino, tl, tmp))
            tipos_temp[destino] = tl
            continue

        m = re.match(r'slot array (\w+)\[(\d+)\] %(\w+)', s)
        if m:
            canon = registra_array('array__%s__%s' % (m.group(1), m.group(2)))
            tipo = '%' + canon
            slots[m.group(3)] = tipo
            allocas.append('  %%%s = alloca %s' % (m.group(3), tipo))
            continue
        m = re.match(r'slot (\w+) %(\w+)', s)
        if m:
            tipo_ir, nombre = m.group(1), m.group(2)
            tipo = tipo_llvm(tipo_ir)
            slots[nombre] = tipo
            if tipo_ir.startswith('ref__'):
                tipos_ref_slot[nombre] = tipo_ir[5:]
            allocas.append('  %%%s = alloca %s' % (nombre, tipo))
            continue

        m = re.match(r'store %(\w+), (.+)', s)
        if m:
            var, v = m.group(1), val_llvm(m.group(2))
            tipo_val = slots.get(var, 'i32')
            out.append('  store %s %s, ptr %%%s' % (tipo_val, v, var))
            continue
        m = re.match(r'(%t\d+) = load %(\w+)', s)
        if m:
            destino, nombre = m.group(1), m.group(2)
            if nombre in params_fn and ('p_' + nombre) in slots:
                ref = '%p_' + nombre
                tipo = slots['p_' + nombre]
            elif nombre in params_fn:
                tipo = params_tipo.get(nombre, 'i32')
                tmp = nuevo('sc')
                allocas.append('  %%%s = alloca %s' % (tmp, tipo))
                out.append('  store %s %%%s, ptr %%%s' % (tipo, nombre, tmp))
                out.append('  %s = load %s, ptr %%%s' % (destino, tipo, tmp))
                tipos_temp[destino] = tipo
                if nombre in params_ref:
                    tipos_ref[destino] = params_ref[nombre]
                continue
            else:
                ref = '%' + nombre
                tipo = slots.get(nombre) or params_tipo.get(nombre, 'i32')
            out.append('  %s = load %s, ptr %s' % (destino, tipo, ref))
            tipos_temp[destino] = tipo
            if nombre in tipos_ref_slot:
                tipos_ref[destino] = tipos_ref_slot[nombre]
            continue

        m = re.match(r'setindex %(\w+), (\d+), (.+)', s)
        if m:
            base, idx, v = m.group(1), m.group(2), val_llvm(m.group(3))
            ptr_arr, tipo_arr = info_base_array(base)
            n, elem = datos_array(tipo_arr)
            lit = '[%d x %s]' % (n, elem) if n is not None else tipo_arr
            gep = nuevo('g')
            out.append('  %%%s = getelementptr %s, ptr %s, i32 0, i32 %s' % (gep, lit, ptr_arr, idx))
            out.append('  store %s %s, ptr %%%s' % (elem, v, gep))
            continue
        m = re.match(r'setindex %(\w+), (%\w+), (.+)', s)
        if m:
            base, idx, v = m.group(1), val_llvm(m.group(2)), val_llvm(m.group(3))
            ptr_arr, tipo_arr = info_base_array(base)
            n, elem = datos_array(tipo_arr)
            lit = '[%d x %s]' % (n, elem) if n is not None else tipo_arr
            if n is not None:
                out.append('  call void @__genesis_check_bounds(i32 %s, i32 %d)' % (idx, n))
            gep = nuevo('g')
            out.append('  %%%s = getelementptr %s, ptr %s, i32 0, i32 %s' % (gep, lit, ptr_arr, idx))
            out.append('  store %s %s, ptr %%%s' % (elem, v, gep))
            continue
        m = re.match(r'(%t\d+) = getindex %(\w+), (.+)', s)
        if m:
            destino, base = m.group(1), m.group(2)
            idx_txt = m.group(3).strip()
            if es_base_ssa(base):
                tl = tipo_valor_base(base)
                n, elem = datos_array(tl)
                lit = '[%d x %s]' % (n, elem) if n is not None else tl
                if re.match(r'^\d+$', idx_txt):
                    out.append('  %s = extractvalue %s %%%s, %s' % (
                        destino, tl, base, idx_txt))
                else:
                    idx = val_llvm(idx_txt)
                    if n is not None:
                        out.append('  call void @__genesis_check_bounds(i32 %s, i32 %d)' % (idx, n))
                    tmp = nuevo('ai')
                    allocas.append('  %%%s = alloca %s' % (tmp, tl))
                    out.append('  store %s %%%s, ptr %%%s' % (tl, base, tmp))
                    gep = nuevo('g')
                    out.append('  %%%s = getelementptr %s, ptr %%%s, i32 0, i32 %s' % (
                        gep, lit, tmp, idx))
                    out.append('  %s = load %s, ptr %%%s' % (destino, elem, gep))
                tipos_temp[destino] = elem
                continue
            idx = val_llvm(idx_txt)
            ptr_arr, tipo_arr = info_base_array(base)
            n, elem = datos_array(tipo_arr)
            lit = '[%d x %s]' % (n, elem) if n is not None else tipo_arr
            if n is not None:
                out.append('  call void @__genesis_check_bounds(i32 %s, i32 %d)' % (idx, n))
            gep = nuevo('g')
            out.append('  %%%s = getelementptr %s, ptr %s, i32 0, i32 %s' % (gep, lit, ptr_arr, idx))
            out.append('  %s = load %s, ptr %%%s' % (destino, elem, gep))
            tipos_temp[destino] = elem
            continue
        m = re.match(r'setfield %(\w+), (\w+), (.+)', s)
        if m:
            base, campo, v = m.group(1), m.group(2), val_llvm(m.group(3))
            tb = tipo_slot_base(base)
            idx, _ = busca_campo(base, campo)
            nombre_struct = tb.lstrip('%')
            if base in params_fn and ('p_' + base) not in slots:
                # parametro struct sin alloca: copiar a un slot local y modificar
                ref = 'p_' + base
                allocas.append('  %%%s = alloca %s' % (ref, tb))
                out.append('  store %s %%%s, ptr %%%s' % (tb, base, ref))
                slots[ref] = tb
                base_ptr = '%' + ref
            else:
                base_ptr = ptr_base(base)
            gep = nuevo('g')
            out.append('  %%%s = getelementptr %%%s, ptr %s, i32 0, i32 %d' % (
                gep, nombre_struct, base_ptr, idx))
            campos_struct = dict(structs.get(nombre_struct, []))
            ft = tipo_llvm(campos_struct[campo]) if campo in campos_struct else 'i32'
            out.append('  store %s %s, ptr %%%s' % (ft, v, gep))
            continue
        m = re.match(r'(%t\d+) = getfield %(\w+), (\w+)', s)
        if m:
            destino, base, campo = m.group(1), m.group(2), m.group(3)
            if es_base_ssa(base):
                tb = tipo_valor_base(base)
                idx, ft = info_campo(tb, campo)
                out.append('  %s = extractvalue %s %%%s, %d' % (destino, tb, base, idx))
                tipos_temp[destino] = ft
                ft_ir = dict(structs.get(tb.lstrip('%'), [])).get(campo, 'i32')
                if ft_ir.startswith('ref__'):
                    tipos_ref[destino] = ft_ir[5:]
                continue
            tb = tipo_slot_base(base)
            idx, ft = busca_campo(base, campo)
            nombre_struct = tb.lstrip('%')
            gep = nuevo('g')
            out.append('  %%%s = getelementptr %%%s, ptr %s, i32 0, i32 %d' % (
                gep, nombre_struct, ptr_base(base), idx))
            out.append('  %s = load %s, ptr %%%s' % (destino, ft, gep))
            tipos_temp[destino] = ft
            ft_ir = dict(structs.get(nombre_struct, [])).get(campo, 'i32')
            if ft_ir.startswith('ref__'):
                tipos_ref[destino] = ft_ir[5:]
            continue

        # --- referencias a celdas
        m = re.match(r'liberar (%\w+)$', s)
        if m:
            fuente = m.group(1)
            v = val_llvm(fuente)
            if tipos_temp.get(fuente) == '{ ptr, ptr }':
                envf = nuevo('envf')
                out.append('  %%%s = extractvalue { ptr, ptr } %s, 1' % (envf, v))
                out.append('  call void @__gen_mem_free_ptr(ptr %%%s)' % envf)
            else:
                out.append('  call void @__gen_mem_free_ptr(ptr %s)' % v)
            continue
        m = re.match(r'(%t\d+) = alloc (\w+)$', s)
        if m:
            destino, base = m.group(1), m.group(2)
            tll = tipo_llvm(base)
            gep = nuevo('az')
            sz = nuevo('asz')
            out.append('  %%%s = getelementptr %s, ptr null, i32 1' % (gep, tll))
            out.append('  %%%s = ptrtoint ptr %%%s to i64' % (sz, gep))
            out.append('  %s = call ptr @__gen_mem_alloc(i64 %%%s)' % (destino, sz))
            tipos_temp[destino] = 'ptr'
            tipos_ref[destino] = base
            continue
        m = re.match(r'(%t\d+) = deref (%\w+)$', s)
        if m:
            destino, fuente = m.group(1), m.group(2)
            base = tipos_ref.get(fuente, 'i32')
            tll = tipo_llvm(base)
            out.append('  %s = load %s, ptr %s' % (destino, tll, val_llvm(fuente)))
            tipos_temp[destino] = tll
            continue
        m = re.match(r'deref_store (%\w+), (.+)$', s)
        if m:
            fuente, valor = m.group(1), m.group(2).strip()
            base = tipos_ref.get(fuente, 'i32')
            tll = tipo_llvm(base)
            out.append('  store %s %s, ptr %s' % (tll, val_llvm(valor), val_llvm(fuente)))
            continue
        m = re.match(r'(%t\d+) = ref_field (%\w+), (\w+)$', s)
        if m:
            destino, fuente, campo = m.group(1), m.group(2), m.group(3)
            base = tipos_ref.get(fuente, '')
            campos = dict(structs.get(base, []))
            idx = 0
            for j, (cn, _ct) in enumerate(structs.get(base, [])):
                if cn == campo:
                    idx = j
                    break
            ft_ir = campos.get(campo, 'i32')
            out.append('  %s = getelementptr %%%s, ptr %s, i32 0, i32 %d' % (
                destino, base, val_llvm(fuente), idx))
            tipos_temp[destino] = 'ptr'
            tipos_ref[destino] = ft_ir
            continue
        m = re.match(r'(%t\d+) = ref_index (%\w+), (.+)$', s)
        if m:
            destino, fuente = m.group(1), m.group(2)
            idx_txt = m.group(3).strip()
            base = tipos_ref.get(fuente, '')
            info = info_array_ir(base)
            elem_ir, n = info if info else ('i32', None)
            elem_ll = tipo_llvm(elem_ir)
            lit = '[%d x %s]' % (n, elem_ll) if n is not None else tipo_llvm(base)
            idx = val_llvm(idx_txt)
            if n is not None:
                out.append('  call void @__genesis_check_bounds(i32 %s, i32 %d)' % (idx, n))
            out.append('  %s = getelementptr %s, ptr %s, i32 0, i32 %s' % (
                destino, lit, val_llvm(fuente), idx))
            tipos_temp[destino] = 'ptr'
            tipos_ref[destino] = elem_ir
            continue

        m = re.match(r'(%t\d+) = streq ([^,]+), (.+)$', s)
        if m:
            destino = m.group(1)
            a = val_llvm(m.group(2).strip())
            b = val_llvm(m.group(3).strip())
            tmp = nuevo('sc')
            out.append('  %%%s = call i32 @strcmp(ptr %s, ptr %s)' % (tmp, a, b))
            out.append('  %s = icmp eq i32 %%%s, 0' % (destino, tmp))
            tipos_temp[destino] = 'i1'
            continue

        # --- constantes
        m = re.match(r'(%t\d+) = fconst (.+)', s)
        if m:
            out.append('  %s = fadd float 0.0, %s' % (m.group(1), _fmt_float(m.group(2), True)))
            tipos_temp[m.group(1)] = 'float'
            continue
        m = re.match(r'(%t\d+) = dconst (.+)', s)
        if m:
            out.append('  %s = fadd double 0.0, %s' % (m.group(1), _fmt_float(m.group(2))))
            tipos_temp[m.group(1)] = 'double'
            continue
        m = re.match(r'(%t\d+) = boolconst ([01])', s)
        if m:
            out.append('  %s = add i1 0, %s' % (m.group(1), m.group(2)))
            tipos_temp[m.group(1)] = 'i1'
            continue
        m = re.match(r'(%t\d+) = const (".*"|-?\d+)\s*$', s)
        if m:
            val = m.group(2)
            if val.startswith('"'):
                txt = _decodifica_cadena(val[1:-1]) + '\x00'
                datos = txt.encode('utf-8')
                idx = len(cadenas)
                cadenas.append('@.str%d = private constant [%d x i8] c"%s"' % (
                    idx, len(datos), ''.join('\\%02X' % b for b in datos)))
                out.append('  %s = getelementptr [%d x i8], ptr @.str%d, i64 0, i64 0' % (
                    m.group(1), len(datos), idx))
                tipos_temp[m.group(1)] = 'ptr'
            else:
                out.append('  %s = add i32 0, %s' % (m.group(1), val))
                tipos_temp[m.group(1)] = 'i32'
            continue

        # --- flotantes
        m = re.match(r'(%t\d+) = ([fd])(add|sub|mul|div) (.+), (.+)', s)
        if m:
            tipo = 'float' if m.group(2) == 'f' else 'double'
            op = {'add': 'fadd', 'sub': 'fsub', 'mul': 'fmul', 'div': 'fdiv'}[m.group(3)]
            out.append('  %s = %s %s %s, %s' % (m.group(1), op, tipo, val_llvm(m.group(4)), val_llvm(m.group(5))))
            tipos_temp[m.group(1)] = tipo
            continue
        m = re.match(r'(%t\d+) = (fneg|dneg) (.+)', s)
        if m:
            tipo = 'float' if m.group(2) == 'fneg' else 'double'
            out.append('  %s = fneg %s %s' % (m.group(1), tipo, val_llvm(m.group(3))))
            tipos_temp[m.group(1)] = tipo
            continue
        m = re.match(r'(%t\d+) = ([fd])cmp_(\w+) (.+), (.+)', s)
        if m:
            tipo = 'float' if m.group(2) == 'f' else 'double'
            op = CMP_FLT.get(m.group(3), 'oeq')
            out.append('  %s = fcmp %s %s %s, %s' % (m.group(1), op, tipo, val_llvm(m.group(4)), val_llvm(m.group(5))))
            tipos_temp[m.group(1)] = 'i1'
            continue
        m = re.match(r'(%t\d+) = global %(\w+)', s)
        if m:
            destino, objetivo = m.group(1), m.group(2)
            if modo_closures:
                gv = nuevo('gv')
                out.append('  %%%s = insertvalue { ptr, ptr } poison, ptr @__gen_wrap_%s, 0' % (gv, objetivo))
                out.append('  %s = insertvalue { ptr, ptr } %%%s, ptr null, 1' % (destino, gv))
                tipos_temp[destino] = '{ ptr, ptr }'
                continue
            out.append('  %s = getelementptr i8, ptr @%s, i64 0' % (destino, objetivo))
            tipos_temp[destino] = 'ptr'
            continue
        m = re.match(r'(%t\d+) = make_closure %(\w+), (%\w+)', s)
        if m and modo_closures:
            destino, lam, envv = m.group(1), m.group(2), m.group(3)
            env_ll = tipo_valor(envv)
            gep = nuevo('szg')
            sz = nuevo('sz')
            mem = nuevo('mem')
            cv = nuevo('cl')
            out.append('  %%%s = getelementptr %s, ptr null, i32 1' % (gep, env_ll))
            out.append('  %%%s = ptrtoint ptr %%%s to i64' % (sz, gep))
            out.append('  %%%s = call ptr @__gen_mem_alloc(i64 %%%s)' % (mem, sz))
            out.append('  store %s %s, ptr %%%s' % (env_ll, val_llvm(envv), mem))
            out.append('  %%%s = insertvalue { ptr, ptr } poison, ptr @__gen_thunk_%s, 0' % (cv, lam))
            out.append('  %s = insertvalue { ptr, ptr } %%%s, ptr %%%s, 1' % (destino, cv, mem))
            tipos_temp[destino] = '{ ptr, ptr }'
            continue

        # --- conversiones
        m = re.match(r'(%t\d+) = (sitofp_f32|sitofp_f64|fptosi_f32|fptosi_f64|fpext|fptrunc|bitcast) (.+)', s)
        if m:
            destino, op, v = m.group(1), m.group(2), val_llvm(m.group(3))
            if op == 'sitofp_f32':
                out.append('  %s = sitofp i32 %s to float' % (destino, v)); tipos_temp[destino] = 'float'
            elif op == 'sitofp_f64':
                out.append('  %s = sitofp i32 %s to double' % (destino, v)); tipos_temp[destino] = 'double'
            elif op == 'fptosi_f32':
                ext = nuevo('fc')
                out.append('  %%%s = fpext float %s to double' % (ext, v))
                out.append('  %s = call i32 @__genesis_check_fptosi(double %%%s)' % (destino, ext))
                tipos_temp[destino] = 'i32'
            elif op == 'fptosi_f64':
                out.append('  %s = call i32 @__genesis_check_fptosi(double %s)' % (destino, v))
                tipos_temp[destino] = 'i32'
            elif op == 'fpext':
                out.append('  %s = fpext float %s to double' % (destino, v)); tipos_temp[destino] = 'double'
            elif op == 'fptrunc':
                out.append('  %s = fptrunc double %s to float' % (destino, v)); tipos_temp[destino] = 'float'
            else:
                t = tipo_valor(m.group(3))
                if t in ('i32', 'i1'):
                    out.append('  %s = add %s 0, %s' % (destino, t, v))
                elif t in ('float', 'double'):
                    out.append('  %s = fadd %s 0.0, %s' % (destino, t, v))
                elif t == 'ptr':
                    out.append('  %s = getelementptr i8, ptr %s, i64 0' % (destino, v))
                else:
                    out.append('  ; bitcast no bajado: ' + s)
                    continue
                tipos_temp[destino] = t
            continue
        m = re.match(r'(%t\d+) = alias (.+)', s)
        if m:
            v = val_llvm(m.group(2))
            t = tipo_valor(m.group(2))
            destino = m.group(1)
            if t == 'float':
                out.append('  %s = fadd float 0.0, %s' % (destino, v))
            elif t == 'double':
                out.append('  %s = fadd double 0.0, %s' % (destino, v))
            elif t == 'i1':
                out.append('  %s = or i1 %s, false' % (destino, v))
            elif t == 'ptr':
                out.append('  %s = getelementptr i8, ptr %s, i64 0' % (destino, v))
            elif t == 'i32':
                out.append('  %s = add i32 0, %s' % (destino, v))
            else:
                tmp = nuevo('al')
                allocas.append('  %%%s = alloca %s' % (tmp, t))
                out.append('  store %s %s, ptr %%%s' % (t, v, tmp))
                out.append('  %s = load %s, ptr %%%s' % (destino, t, tmp))
            fuente_al = m.group(2).strip()
            if fuente_al in tipos_ref:
                tipos_ref[destino] = tipos_ref[fuente_al]
            tipos_temp[destino] = t
            continue

        # --- unarios
        m = re.match(r'(%t\d+) = (!|~|-)(%\w+)', s)
        if m:
            destino, op, v = m.group(1), m.group(2), m.group(3)
            tv = tipos_temp.get(v, 'i32')
            if op == '!':
                out.append('  %s = xor i1 %s, true' % (destino, v))
                tipos_temp[destino] = 'i1'
            elif op == '~':
                out.append('  %s = xor i32 %s, -1' % (destino, v))
                tipos_temp[destino] = 'i32'
            elif tv in ('float', 'double'):
                out.append('  %s = fneg %s %s' % (destino, tv, v))
                tipos_temp[destino] = tv
            else:
                out.append('  call void @__genesis_check_neg(i32 %s)' % v)
                out.append('  %s = sub i32 0, %s' % (destino, v))
                tipos_temp[destino] = 'i32'
            continue

        # --- binarios enteros / booleanos
        m = re.match(r'(%t\d+) = (\S+) (.+)$', s)
        if m and (m.group(2) in BIN_INT or m.group(2) in CMP_INT or m.group(2) in ('&&', '||')):
            destino, op, args = m.group(1), m.group(2), m.group(3)
            a, b = [x.strip() for x in args.split(',', 1)]
            a, b = val_llvm(a), val_llvm(b)
            ta = tipos_temp.get(a, 'i32')
            tb = tipos_temp.get(b, 'i32')
            if op in BIN_INT:
                t = ta if ta in ('i8', 'i16', 'i32', 'i64') else 'i32'
                if t == 'i32' and op in ('+', '-', '*'):
                    out.append('  call void @__genesis_check_arith(i32 %s, i32 %s, i32 %d)' % (
                        a, b, {'+': 0, '-': 1, '*': 2}[op]))
                elif op in ('/', '%') and t == 'i32':
                    out.append('  call void @__genesis_check_div(i32 %s, i32 %s, i32 %d)' % (
                        a, b, 1 if op == '%' else 0))
                elif op in ('<<', '>>') and t == 'i32':
                    out.append('  call void @__genesis_check_shift(i32 %s)' % b)
                out.append('  %s = %s %s %s, %s' % (destino, BIN_INT[op], t, a, b))
                tipos_temp[destino] = t
            elif op in ('&&', '||'):
                out.append('  %s = %s i1 %s, %s' % (destino, 'and' if op == '&&' else 'or', a, b))
                tipos_temp[destino] = 'i1'
            elif ta in ('float', 'double') or tb in ('float', 'double'):
                t = ta if ta in ('float', 'double') else tb
                out.append('  %s = fcmp %s %s %s, %s' % (destino, CMP_FLT.get(op, 'oeq'), t, a, b))
                tipos_temp[destino] = 'i1'
            elif ta == 'ptr' or tb == 'ptr':
                out.append('  %s = icmp %s ptr %s, %s' % (destino, CMP_PTR.get(op, 'eq'), a, b))
                tipos_temp[destino] = 'i1'
            elif ta == 'i1' or tb == 'i1':
                out.append('  %s = icmp %s i1 %s, %s' % (destino, CMP_INT.get(op, 'eq'), a, b))
                tipos_temp[destino] = 'i1'
            else:
                out.append('  %s = icmp %s i32 %s, %s' % (destino, CMP_INT.get(op, 'eq'), a, b))
                tipos_temp[destino] = 'i1'
            continue

        nro_actual = i
        # --- llamadas e IO
        m = re.match(r'(%t\d+) = call (%?\w+)\((.*)\)', s)
        if m:
            destino, nombre, args_txt = m.group(1), m.group(2), m.group(3)
            args = [x.strip() for x in args_txt.split(',') if x.strip()]
            if not nombre.startswith('%') and nombre in firmas:
                tipo_ret, tipos_args = firmas[nombre]
                piezas = []
                for k, x in enumerate(args):
                    tt = tipo_llvm(tipos_args[k])
                    piezas.append('%s %s' % (tt, val_llvm(x)))
                if tipo_ret == 'void':
                    out.append('  call void @%s(%s)' % (nombre, ', '.join(piezas)))
                else:
                    out.append('  %s = call %s @%s(%s)' % (destino, tipo_llvm(tipo_ret), nombre, ', '.join(piezas)))
                    tipos_temp[destino] = tipo_llvm(tipo_ret)
                    if tipo_ret.startswith('ref__'):
                        tipos_ref[destino] = tipo_ret[5:]
            else:
                clave = nombre.lstrip('%') if nombre.startswith('%') else nombre
                sig = firmas_fn.get((nombre_fn, clave))
                if sig is None:
                    raise ErrorBackendNoSoportado(
                        'falta la firma de fn %s en %s' % (nombre, nombre_fn),
                        linea=nro_actual, columna=1, codigo='LLVM001',
                        fase='backend_llvm')
                tipo_ret_ll, tipos_args_ll = sig
                piezas = []
                for k, x in enumerate(args):
                    tt = tipos_args_ll[k]
                    piezas.append('%s %s' % (tt, val_llvm(x)))
                if modo_closures:
                    if nombre.startswith('%'):
                        objeto = nombre
                    else:
                        objv = nuevo('fo')
                        out.append('  %%%s = load { ptr, ptr }, ptr %s' % (objv, ptr_base(nombre)))
                        objeto = '%' + objv
                    code = nuevo('fc')
                    envp = nuevo('fe')
                    out.append('  %%%s = extractvalue { ptr, ptr } %s, 0' % (code, objeto))
                    out.append('  %%%s = extractvalue { ptr, ptr } %s, 1' % (envp, objeto))
                    env_arg = ['ptr %%%s' % envp] + piezas
                    if tipo_ret_ll == 'void':
                        out.append('  call void %%%s(%s)' % (code, ', '.join(env_arg)))
                    else:
                        out.append('  %s = call %s %%%s(%s)' % (destino, tipo_ret_ll, code, ', '.join(env_arg)))
                        tipos_temp[destino] = tipo_ret_ll
                    continue
                if nombre.startswith('%'):
                    operando = nombre
                else:
                    ptr_fn = nuevo('fp')
                    out.append('  %%%s = load ptr, ptr %s' % (ptr_fn, ptr_base(nombre)))
                    operando = '%' + ptr_fn
                if tipo_ret_ll == 'void':
                    out.append('  call void %s(%s)' % (operando, ', '.join(piezas)))
                else:
                    out.append('  %s = call %s %s(%s)' % (destino, tipo_ret_ll, operando, ', '.join(piezas)))
                    tipos_temp[destino] = tipo_ret_ll
            continue
        m = re.match(r'call (%?\w+)\((.*)\)', s)
        if m:
            nombre, args_txt = m.group(1), m.group(2)
            args = [x.strip() for x in args_txt.split(',') if x.strip()]
            if not nombre.startswith('%') and nombre in firmas:
                tipo_ret, tipos_args = firmas[nombre]
                piezas = []
                for k, x in enumerate(args):
                    tt = tipo_llvm(tipos_args[k])
                    piezas.append('%s %s' % (tt, val_llvm(x)))
                out.append('  call %s @%s(%s)' % (tipo_llvm(tipo_ret), nombre, ', '.join(piezas)))
            else:
                clave = nombre.lstrip('%') if nombre.startswith('%') else nombre
                sig = firmas_fn.get((nombre_fn, clave))
                if sig is None:
                    raise ErrorBackendNoSoportado(
                        'falta la firma de fn %s en %s' % (nombre, nombre_fn),
                        linea=nro_actual, columna=1, codigo='LLVM001',
                        fase='backend_llvm')
                tipo_ret_ll, tipos_args_ll = sig
                piezas = []
                for k, x in enumerate(args):
                    tt = tipos_args_ll[k]
                    piezas.append('%s %s' % (tt, val_llvm(x)))
                if modo_closures:
                    if nombre.startswith('%'):
                        objeto = nombre
                    else:
                        objv = nuevo('fo')
                        out.append('  %%%s = load { ptr, ptr }, ptr %s' % (objv, ptr_base(nombre)))
                        objeto = '%' + objv
                    code = nuevo('fc')
                    envp = nuevo('fe')
                    out.append('  %%%s = extractvalue { ptr, ptr } %s, 0' % (code, objeto))
                    out.append('  %%%s = extractvalue { ptr, ptr } %s, 1' % (envp, objeto))
                    env_arg = ['ptr %%%s' % envp] + piezas
                    out.append('  call void %%%s(%s)' % (code, ', '.join(env_arg)))
                    continue
                if nombre.startswith('%'):
                    operando = nombre
                else:
                    ptr_fn = nuevo('fp')
                    out.append('  %%%s = load ptr, ptr %s' % (ptr_fn, ptr_base(nombre)))
                    operando = '%' + ptr_fn
                out.append('  call %s %s(%s)' % (tipo_ret_ll, operando, ', '.join(piezas)))
            continue
        m = re.match(r'argv (.+)', s)
        if m:
            out.append('  store i32 %s, ptr @__gen_argi' % val_llvm(m.group(1)))
            continue
        m = re.match(r'(%t\d+) = loadarg\s*$', s)
        if m:
            destino = m.group(1)
            out.append('  %s = call i32 @__gen_readarg()' % destino)
            tipos_temp[destino] = 'i32'
            continue
        m = re.match(r'(%t\d+) = loadargstr\s*$', s)
        if m:
            destino = m.group(1)
            out.append('  %s = call ptr @__gen_readargstr()' % destino)
            tipos_temp[destino] = 'ptr'
            continue
        m = re.match(r'(%t\d+) = lee', s)
        if m:
            out.append('  %s = call i32 @getchar()' % m.group(1))
            tipos_temp[m.group(1)] = 'i32'
            continue
        m = re.match(r'printf (.+)', s)
        if m:
            partes = [x.strip() for x in m.group(1).split(',')]
            fmt = val_llvm(partes[0])
            piezas = ['ptr %s' % fmt]
            for x in partes[1:]:
                t = tipo_valor(x)
                v = val_llvm(x)
                if t == 'i1':
                    z = nuevo('z')
                    out.append('  %%%s = zext i1 %s to i32' % (z, v))
                    piezas.append('i32 %%%s' % z)
                elif t == 'float':
                    f = nuevo('f')
                    out.append('  %%%s = fpext float %s to double' % (f, v))
                    piezas.append('double %%%s' % f)
                elif t == 'double':
                    piezas.append('double %s' % v)
                elif t == 'ptr':
                    piezas.append('ptr %s' % v)
                else:
                    piezas.append('i32 %s' % v)
            out.append('  call i32 (ptr, ...) @printf(%s)' % ', '.join(piezas))
            continue
        m = re.match(r'println (.+)', s)
        if m:
            v = val_llvm(m.group(1))
            out.append('  call i32 (ptr, ...) @printf(ptr @.fmt, ptr %s)' % v)
            continue

        # --- control de flujo
        m = re.match(r'assert (.+)', s)
        if m:
            usa_assert = True
            v = val_llvm(m.group(1))
            ok = nuevo('__gen_ok')
            fallo = nuevo('__gen_fallo')
            out.append('  br i1 %s, label %%%s, label %%%s' % (v, ok, fallo))
            out.append('%s:' % fallo)
            out.append('  call i32 (ptr, ...) @printf(ptr @.fmt_assert)')
            out.append('  call void @exit(i32 1)')
            out.append('  unreachable')
            out.append('%s:' % ok)
            mapa_bloque[bloque_ssa] = ok
            terminado = False
            continue
        m = re.match(r'panic (.+)', s)
        if m:
            v = val_llvm(m.group(1))
            r = nuevo('pn')
            out.append('  %%%s = call i32 (ptr, ...) @printf(ptr @.fmt_panico, ptr %s)' % (r, v))
            out.append('  call void @exit(i32 1)')
            out.append('  unreachable')
            terminado = True
            continue
        m = re.match(r'brfalse (.+), (\.\w+)', s)
        if m:
            cond = val_llvm(m.group(1))
            destino = m.group(2)[1:]
            siguiente = indice_siguiente(i - 1)
            ml = re.match(r'^\.(\w+):$', siguiente)
            if ml:
                fall = ml.group(1)
                out.append('  br i1 %s, label %%%s, label %%%s' % (cond, fall, destino))
            else:
                fall = nuevo('__gen_bt')
                out.append('  br i1 %s, label %%%s, label %%%s' % (cond, fall, destino))
                out.append('%s:' % fall)
                mapa_bloque[bloque_ssa] = fall
            terminado = True if ml else False
            continue
        m = re.match(r'jump (\.\w+)', s)
        if m:
            out.append('  br label %%%s' % m.group(1)[1:])
            terminado = True
            continue
        m = re.match(r'ret(?:\s+(.+))?$', s)
        if m:
            v = (m.group(1) or '').strip()
            if nombre_fn == 'main' and usa_mem:
                out.append('  call void @__gen_mem_liberar_todo()')
            if v in ('', 'void'):
                out.append('  ret void')
            else:
                out.append('  ret %s %s' % (ret_actual, val_llvm(v)))
            terminado = True
            continue
        if s.startswith('gpu_'):
            out.append('  ; GPU IR (sin ejecucion CUDA en host): ' + s)
        else:
            out.append('  ; no bajado: ' + s)

    resultado = out
    fmt = ['@.fmt = private constant [4 x i8] c"%s\\0A\\00"' % '%s',
           '@.fmt_panico = private constant [11 x i8] c"PANIC: %s\\0A\\00"']
    if usa_assert:
        fmt.append(_msg('.fmt_assert', 'ASSERT FALLIDO'))
    return '\n'.join(cabecera + fmt + cadenas + [''] + resultado)


PROGRAMA = '''
module demo;
fn suma(a: i32, b: i32) -> i32 = a + b
fn main() -> i32 {
    mut total = 0;
    for i in 0..10 {
        total += suma(i, 2);
    }
    if total > 20 {
        total = 0;
    }
    return total;
}
'''

if __name__ == '__main__':
    from gen_ssa import a_ssa
    from gen_verificador import ErrorIR, exige_ir_valida
    from gen_efectos import analiza_efectos
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    ast = parsear_archivo(args[0]) if args else parsear(PROGRAMA)
    analiza(ast)
    efectos = analiza_efectos(ast)
    ir = a_ir(ast)
    try:
        if '--ssa' in sys.argv:
            ir = a_ssa(ir)
            exige_ir_valida(ir, exigir_ssa=True, efectos=efectos)
        else:
            exige_ir_valida(ir, efectos=efectos)
    except ErrorIR as e:
        print('IR INVALIDA:', e, file=sys.stderr)
        raise SystemExit(2)
    print(llvm_de_ir(ir))
