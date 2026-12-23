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
from gen_parser import parsear, parsear_archivo  # noqa: E402
from gen_tipos import analiza  # noqa: E402
from gen_tipos_ir import (  # noqa: E402
    DESPLAZAMIENTO_MAX, DESPLAZAMIENTO_MIN,
    TIPO_C, info_array_ir, registra_array_ir, tipo_a_c)
from gen_ir import a_ir  # noqa: E402
from gen_opt import optimiza  # noqa: E402

CMP_OPS = ('==', '!=', '<', '>', '<=', '>=', '&&', '||')


def _lit_float(valor, sufijo='f'):
    txt = str(valor)
    if '.' not in txt and 'e' not in txt and 'E' not in txt:
        txt += '.0'
    return txt + sufijo


def _ref(x):
    return x.replace('%', '')


def c_de_ir(ir_texto):
    lineas = ir_texto.splitlines()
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

    for linea in lineas:
        msa = re.match(r'slot array (\w+)\[(\d+)\] %(\w+)', linea.strip())
        if msa:
            registra_array('array__%s__%s' % (msa.group(1), msa.group(2)))
    for tok in re.findall(r'\barray__\w+', ir_texto):
        registra_array(tok)

    def tc(tipo):
        return tipo_a_c(tipo, structs, arrays)

    firmas_c = {n: (tc(r), [tc(pt) for _, pt in ps]) for n, r, ps in fns}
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

    def decl_fn(sig, nombre, contexto):
        if sig is None:
            raise NotImplementedError('falta la firma de fn %s en %s' % (nombre, contexto))
        ret_c, params_c = sig
        return '%s (*%s)(%s)' % (ret_c, nombre, ', '.join(params_c) or 'void')

    def firma_local(nombre):
        return firmas_fn.get((fn_actual, nombre))

    out = ['#include <stdint.h>', '#include <stdbool.h>', '#include <stdio.h>',
           '#include <stdlib.h>', '',
           'static int k_argc = 0;', 'static char** k_argv = NULL;',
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
           '}', '']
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
            out.append('} %s;' % nombre)
            out.append('')
        elif nombre in structs:
            for cn, ct in structs[nombre]:
                if ct in structs or ct in arrays:
                    emite_tipo(ct, vistos)
            out.append('typedef struct {')
            for cn, ct in structs[nombre]:
                out.append('    %s %s;' % (tc(ct), cn))
            out.append('} %s;' % nombre)
            out.append('')

    vistos_tipos = set()
    for nombre in orden_structs:
        emite_tipo(nombre, vistos_tipos)
    for nombre in orden_arrays:
        emite_tipo(nombre, vistos_tipos)
    for nombre, ret, params in fns:
        partes = []
        for pn, pt in params:
            if pt == 'fn':
                partes.append(decl_fn(firmas_fn.get((nombre, pn)), pn, nombre))
            else:
                partes.append('%s %s' % (tc(pt), pn))
        plist = ', '.join(partes) or 'void'
        if nombre == 'main' and not params:
            plist = 'int argc, char** argv'
        out.append('%s %s(%s);' % (tc(ret), nombre, plist))
    out.append('')

    en_fn = False
    tipos_temp = {}       # '%tN' -> tipo C
    tipos_slot = {}       # slot -> tipo C
    tipos_param = {}      # parametro -> tipo C
    fn_actual = None

    for linea in lineas:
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
            tipos_slot.clear()
            if params.strip():
                for p in params.split(','):
                    pn, pt = [x.strip() for x in p.split(':', 1)]
                    if pt == 'fn':
                        plist.append(decl_fn(firmas_fn.get((nombre, pn)), pn, nombre))
                        tipos_param[pn] = 'fn'
                    else:
                        ctype = tc(pt)
                        plist.append('%s %s' % (ctype, pn))
                        tipos_param[pn] = ctype
            es_main = nombre == 'main' and not plist
            if es_main:
                plist = ['int argc', 'char** argv']
            out.append('%s %s(%s) {' % (tc(ret), nombre, ', '.join(plist) or 'void'))
            if es_main:
                out.append('    k_argc = argc;')
                out.append('    k_argv = argv;')
            en_fn = True
            continue
        if s == '}':
            if en_fn:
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
            tipo = tipos_temp.get(fuente, 'int32_t')
            destino = _ref(m.group(1))
            out.append('    %s %s = %s;' % (tipo, destino, v))
            tipos_temp[m.group(1)] = tipo
            continue

        # --- arrays y structs
        m = re.match(r'slot array (\w+)\[(\d+)\] %(\w+)', s)
        if m:
            elem_ir, n, nombre = m.group(1), int(m.group(2)), m.group(3)
            canon = registra_array('array__%s__%d' % (elem_ir, n))
            tipos_slot[nombre] = canon
            out.append('    %s %s = {0};' % (canon, nombre))
            continue
        m = re.match(r'setindex %(\w+), (\d+), (.+)', s)
        if m:
            out.append('    %s.d[%s] = %s;' % (m.group(1), m.group(2), _ref(m.group(3).strip())))
            continue
        m = re.match(r'setindex %(\w+), (%\w+), (.+)', s)
        if m:
            base = m.group(1)
            idx = _ref(m.group(2))
            tipo_base = tipos_slot.get(base) or tipos_param.get(base, 'int32_t')
            elem_ir, n = arrays.get(tipo_base, ('i32', None))
            if n is not None:
                out.append('    __genesis_check_bounds(%s, %d);' % (idx, n))
            out.append('    %s.d[%s] = %s;' % (base, idx, _ref(m.group(3).strip())))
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
            out.append('    %s %s = %s.d[%s];' % (elem, destino, base, idx))
            tipos_temp[m.group(1)] = elem
            continue
        m = re.match(r'setfield %(\w+), (\w+), (.+)', s)
        if m:
            out.append('    %s.%s = %s;' % (m.group(1), m.group(2), _ref(m.group(3).strip())))
            continue
        m = re.match(r'(%t\d+) = getfield %(\w+), (\w+)', s)
        if m:
            base, campo = m.group(2), m.group(3)
            tipo_base = tipos_slot.get(base) or tipos_param.get(base, 'int32_t')
            ft = 'int32_t'
            for n, campos in structs.items():
                if tipo_base == n:
                    ft = tc(dict(campos).get(campo, 'i32'))
                    break
            destino = _ref(m.group(1))
            out.append('    %s %s = %s.%s;' % (ft, destino, base, campo))
            tipos_temp[m.group(1)] = ft
            continue

        # --- slots, load y store
        m = re.match(r'slot (\w+) %(\w+)', s)
        if m:
            tipo, nombre = m.group(1), m.group(2)
            if tipo == 'fn':
                sig = firma_local(nombre)
                out.append('    %s = NULL;' % decl_fn(sig, nombre, fn_actual))
                tipos_slot[nombre] = 'fn'
                continue
            ctype = tc(tipo)
            tipos_slot[nombre] = ctype
            if tipo in TIPO_C:
                out.append('    %s %s = 0;' % (ctype, nombre))
            else:
                out.append('    %s %s = {0};' % (ctype, nombre))
            continue
        m = re.match(r'store %(\w+), (.+)', s)
        if m:
            out.append('    %s = %s;' % (m.group(1), _ref(m.group(2).strip())))
            continue
        m = re.match(r'(%t\d+) = load %(\w+)', s)
        if m:
            nombre = m.group(2)
            ctype = tipos_slot.get(nombre) or tipos_param.get(nombre, 'int32_t')
            destino = _ref(m.group(1))
            if ctype == 'fn':
                sig = firma_local(nombre)
                out.append('    %s = %s;' % (decl_fn(sig, destino, fn_actual), nombre))
                tipos_temp[m.group(1)] = 'fn'
                continue
            out.append('    %s %s = %s;' % (ctype, destino, nombre))
            tipos_temp[m.group(1)] = ctype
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
        m = re.match(r'(%t\d+) = call (\w+)\((.*)\)', s)
        if m:
            nombre = m.group(2)
            args = _ref(m.group(3))
            if nombre in firmas_c:
                ret = firmas_c[nombre][0]
            else:
                sig_actual = firma_local(nombre)
                if sig_actual is None:
                    raise NotImplementedError('falta la firma de fn %s en %s' % (nombre, fn_actual))
                ret = sig_actual[0]
            out.append('    %s %s = %s(%s);' % (ret, _ref(m.group(1)), nombre, args))
            tipos_temp[m.group(1)] = ret
            continue
        m = re.match(r'call (\w+)\((.*)\)', s)
        if m:
            out.append('    %s(%s);' % (m.group(1), _ref(m.group(2))))
            continue
        m = re.match(r'argv (.+)', s)
        if m:
            out.append('    k_arg = %s;' % _ref(m.group(1).strip()))
            continue
        m = re.match(r'(%t\d+) = loadarg', s)
        if m:
            out.append('    int32_t %s = (k_arg >= 0 && k_arg < k_argc) ? atoi(k_argv[k_arg]) : 0;' % _ref(m.group(1)))
            tipos_temp[m.group(1)] = 'int32_t'
            continue
        m = re.match(r'(%t\d+) = global %(\w+)', s)
        if m:
            destino, objetivo = _ref(m.group(1)), m.group(2)
            sig = firmas_c.get(objetivo)
            out.append('    %s = %s;' % (decl_fn(sig, destino, fn_actual), objetivo))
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
            out.append('    return;' if v in ('', 'void') else '    return %s;' % _ref(v))
            continue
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
        exige_ir_valida(ir)
        ir = optimiza(ir, efectos=efectos)
        exige_ir_valida(ir)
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
        gcc = r'C:\msys64\mingw64\bin\gcc.exe'
        env = dict(os.environ)
        env['PATH'] = r'C:\msys64\mingw64\bin;' + env.get('PATH', '')
        r = subprocess.run([gcc, src, '-O3', '-march=native', '-o', exe], capture_output=True, text=True, env=env)
        if r.returncode != 0:
            print('GCC FALLO:', r.stderr[:800])
            raise SystemExit(1)
        r = subprocess.run([exe], capture_output=True, text=True)
        print()
        print('EJECUTADO -> codigo de salida: %d   (salida: %r)' % (r.returncode, r.stdout[:200]))
