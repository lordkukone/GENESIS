# -*- coding: utf-8 -*-
"""Paridad de stage1/gen_stdlib_rt.gen contra Python.

Compara los bloques C del subconjunto minimo de runtime contra
src/ir/gen_stdlib_rt.py y los helpers de argv/impresion/panic contra el C
generado por src/compiler/gen_c.py para casos del corpus.

Comando: PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_stdlib_rt.py
"""
import os
import re
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _sub in ('parser', 'semantica', 'ir', 'compiler'):
    _p = os.path.join(RAIZ, 'src', _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)
if os.path.join(RAIZ, 'src') not in sys.path:
    sys.path.insert(0, os.path.join(RAIZ, 'src'))

import gen_stdlib_rt as rt  # noqa: E402
from gen_parser import parsear_archivo  # noqa: E402
from gen_tipos import analiza  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_c import c_de_ir  # noqa: E402


def _c_py(nombre):
    ruta = os.path.join(RAIZ, 'tests', 'programas', nombre)
    ast = parsear_archivo(ruta)
    analiza(ast)
    ir = a_ir(ast)
    return c_de_ir(ir)


def _bloque_py(nombre):
    c = rt.rt_c_code()
    m = re.search(r'^static [^\n]*\b' + re.escape(nombre) + r'\(', c, re.M)
    if not m:
        return ''
    e = c.find('\n}\n', m.end())
    return c[m.start():e + 3]


def _bloque_c(c, firma):
    m = re.search(r'^' + re.escape(firma) + r'$', c, re.M)
    if not m:
        return ''
    e = c.find('\n}\n', m.end())
    return c[m.start():e + 3]


def _linea_con(c, sub):
    for linea in c.splitlines():
        if sub in linea:
            return linea + '\n'
    return ''


def _esperado():
    c_argv = _c_py('argv_test.gen')
    c_fmt = _c_py('formato.gen')
    c_cad = _c_py('cadena.gen')
    c_pan = _c_py('panico_en_funcion.gen')
    c_arr = _c_py('panico_array_indice_dinamico.gen')

    ls = c_argv.splitlines()
    decls = ''
    for i, linea in enumerate(ls):
        if linea == 'static int k_argc = 0;':
            decls = '\n'.join(ls[i:i + 3]) + '\n'
            break
    captura = ''
    for i, linea in enumerate(ls):
        if linea == '    k_argc = argc;' and i + 1 < len(ls):
            captura = '\n'.join(ls[i:i + 2]) + '\n'
            break

    block_names = [
        ('panic', '__gen_rt_panic'),
        ('str_eq', '__rt_str_eq'),
        ('str_len', '__rt_str_len'),
        ('str_indice', '__rt_str_indice'),
        ('str_contiene', '__rt_str_contiene'),
        ('str_empieza', '__rt_str_empieza'),
        ('str_termina', '__rt_str_termina'),
        ('str_parse_i32', '__rt_str_parse_i32'),
        ('ord', '__rt_ord'),
        ('str_char_at', '__rt_str_char_at'),
        ('str_concat', '__rt_str_concat'),
        ('i32_a_str', '__rt_i32_a_str'),
    ]
    res = {}
    for clave, fn in block_names:
        res[clave] = _bloque_py(fn)
    res['argv_decls'] = decls
    res['argv_captura'] = captura
    res['argv_loadarg'] = _linea_con(
        c_argv, 'int32_t t2 = (k_arg >= 0 && k_arg < k_argc)')
    res['panic_stmt'] = _linea_con(c_pan, 'PANIC: %s')
    res['println_stmt'] = _linea_con(c_cad, 'printf("%s')
    res['printf_stmt'] = _linea_con(c_fmt, 'printf(t5, t3, t4);')
    res['check_bounds'] = _bloque_c(
        c_argv, 'static void __genesis_check_bounds(int32_t idx, int32_t len) {')
    res['check_bounds_stmt'] = _linea_con(
        c_arr, '__genesis_check_bounds(t5, 3);')
    res['rt_code_vacio'] = ''
    res['rt_code_streq'] = '#include <string.h>\n\n'
    res['rt_code_concat'] = (
        '#include <string.h>\n\n' + _bloque_py('__gen_rt_panic')
        + _bloque_py('__rt_str_concat'))
    return res


def _lee_secciones(texto):
    res = {}
    actual = None
    buf = []
    for raw in texto.splitlines():
        line = raw.rstrip('\r')
        if line.startswith('@@@') and line != '@@@FIN':
            actual = line[3:]
            buf = []
        elif line == '@@@FIN':
            if actual is not None:
                vals = [l[1:] for l in buf if l.startswith('|')]
                res[actual] = '\n'.join(vals)
            actual = None
        elif actual is not None:
            buf.append(line)
    return res


def main():
    cli = os.path.join(RAIZ, 'src', 'tools', 'gen_cli.py')
    prog = os.path.join(RAIZ, 'stage1', 'gen_stdlib_rt.gen')
    r = subprocess.run(
        [sys.executable, cli, 'run', '--via', 'c', prog],
        cwd=RAIZ, capture_output=True, text=True,
        encoding='utf-8', errors='replace')
    if r.returncode != 0:
        print('FALLA gen_stdlib_rt.gen rc=%d' % r.returncode)
        print((r.stderr or r.stdout).strip()[:1000])
        return 1
    obtenido = _lee_secciones(r.stdout)
    esperado = _esperado()
    fallos = 0
    total = 0
    for nombre in sorted(esperado):
        total += 1
        e = esperado[nombre]
        o = obtenido.get(nombre)
        if o is None:
            print('FALLA %s ausente' % nombre)
            fallos += 1
        elif o != e:
            print('FALLA %s' % nombre)
            print('  py : %r' % e)
            print('  gen: %r' % o)
            fallos += 1
    if fallos == 0:
        print('PARIDAD EXACTA en %d bloques/helpers de runtime' % total)
    print('TOTAL=%d FALLOS=%d' % (total, fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
