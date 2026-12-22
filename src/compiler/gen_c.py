# -*- coding: utf-8 -*-
"""GENESIS - generador de codigo C desde la IR (FASE 5, prototipo).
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
from gen_parser import parsear  # noqa: E402
from gen_tipos import analiza  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_opt import optimiza  # noqa: E402

OPS = {
    'add': '+', '+': '+', 'sub': '-', '-': '-', 'mul': '*', '*': '*', 'div': '/', '/': '/',
    'lt': '<', '<': '<', 'gt': '>', '>': '>', 'le': '<=', '<=': '<=', 'ge': '>=', '>=': '>=',
    'eq': '==', '==': '==', 'ne': '!=', '!=': '!=',
    '&&': '&&', '||': '||',
    '%': '%', '<<': '<<', '>>': '>>', '&': '&', '|': '|', '^': '^', '~': '~',
    'srem': '%', 'shl': '<<', 'ashr': '>>', 'and': '&', 'or': '|', 'xor': '^',
}

TIPO_C = {'i32': 'int32_t', 'void': 'void', 'str': 'const char*', 'bool': 'bool', 'f32': 'float'}


def c_de_ir(ir_texto):
    lineas_c = ['#include <stdint.h>', '#include <stdbool.h>', '#include <stdio.h>', '#include <stdlib.h>', '']
    declaradas = set()
    flotantes = set()
    cadenas_c = set()
    tipos_slot = {}
    nombres_struct = set()
    lineas_ir = ir_texto.splitlines()

    for linea in lineas_ir:
        ms = re.match(r'struct (\w+) \{', linea.strip())
        if ms:
            nombres_struct.add(ms.group(1))

    def tipo_c(t):
        return TIPO_C.get(t, t if t in nombres_struct else 'int32_t')

    firmas_c = {}
    firmas_fn = {}
    actual = None
    for linea in lineas_ir:
        s = linea.strip()
        mf = re.match(r'fn (\w+)\((.*?)\) -> (\w+) \{', s)
        if mf:
            actual = mf.group(1)
            params_c = []
            if mf.group(2).strip():
                for p in mf.group(2).split(','):
                    _, pt = [x.strip() for x in p.split(':')]
                    params_c.append(tipo_c(pt))
            firmas_c[actual] = (tipo_c(mf.group(3)), params_c)
            continue
        if s == '}':
            actual = None
            continue
        mfs = re.match(r'firma_fn (\w+): (\w+)\((.*)\)', s)
        if mfs and actual is not None:
            params_fn = [tipo_c(p.strip()) for p in mfs.group(3).split(',') if p.strip()]
            firmas_fn[(actual, mfs.group(1))] = (tipo_c(mfs.group(2)), params_fn)

    def decl_fn(sig, nombre, contexto):
        if sig is None:
            raise NotImplementedError('falta la firma de fn %s en %s' % (nombre, contexto))
        ret_c, params_c = sig
        return '%s (*%s)(%s)' % (ret_c, nombre, ', '.join(params_c) or 'void')

    def firma_local(nombre):
        sig = firmas_fn.get((fn_actual, nombre))
        if sig is None and nombre.startswith('p_'):
            sig = firmas_fn.get((fn_actual, nombre[2:]))
        return sig

    en_fn = False
    fn_actual = None
    for linea in lineas_ir:
        s = linea.strip()
        if not s:
            continue
        m = re.match(r'fn (\w+)\((.*?)\) -> (\w+) \{', s)
        if m:
            nombre, params, ret = m.group(1), m.group(2), m.group(3)
            plist = []
            if params.strip():
                for p in params.split(','):
                    pn, pt = [x.strip() for x in p.split(':')]
                    if pt == 'fn':
                        tipos_slot[pn] = 'fn'
                        sig = firmas_fn.get((nombre, pn))
                        plist.append(decl_fn(sig, pn, nombre))
                    else:
                        tipo_param = tipo_c(pt)
                        tipos_slot[pn] = tipo_param
                        plist.append('%s %s' % (tipo_param, pn))
            declaradas.add(nombre)
            if nombre == 'main' and not plist:
                plist = ['int k_argc', 'char** k_argv']
            lineas_c.append('%s %s(%s) {' % (TIPO_C.get(ret, 'int32_t'), nombre, ', '.join(plist) or 'void'))
            en_fn = True
            fn_actual = nombre
            continue
        if s == '}':
            if en_fn:
                lineas_c.append('}')
                lineas_c.append('')
            en_fn = False
            fn_actual = None
            continue
        if s.startswith('firma_fn '):
            continue
        if s.endswith(':') and s.startswith('.'):
            lineas_c.append(s[:-1].lstrip('.') + ':;')
            continue
        m = re.match(r'(%t\d+) = fconst (.+)', s)
        if m:
            nombre = m.group(1).replace('%', '')
            flotantes.add(nombre)
            lineas_c.append('    float %s = %sf;' % (nombre, m.group(2)))
            continue
        m = re.match(r'(%t\d+) = f(add|sub|mul|div) (.+), (.+)', s)
        if m:
            op = {'add': '+', 'sub': '-', 'mul': '*', 'div': '/'}[m.group(2)]
            a = m.group(3).replace('%t', 't').replace('%', '')
            b = m.group(4).replace('%t', 't').replace('%', '')
            nombre = m.group(1).replace('%', '')
            flotantes.add(nombre)
            lineas_c.append('    float %s = %s %s %s;' % (nombre, a, op, b))
            continue
        m = re.match(r'(%t\d+) = fcmp_(\w+) (.+), (.+)', s)
        if m:
            op = {'lt': '<', 'gt': '>', 'eq': '==', 'ne': '!=', 'le': '<=', 'ge': '>='}.get(m.group(2), '==')
            a = m.group(3).replace('%t', 't').replace('%', '')
            b = m.group(4).replace('%t', 't').replace('%', '')
            lineas_c.append('    bool %s = %s %s %s;' % (m.group(1).replace('%', ''), a, op, b))
            continue
        m = re.match(r'(%t\d+) = boolconst ([01])', s)
        if m:
            lineas_c.append('    bool %s = %s;' % (m.group(1).replace('%', ''), 'true' if m.group(2) == '1' else 'false'))
            continue
        m = re.match(r'(%t\d+) = (!|-|~)(%\w+)', s)
        if m:
            v = m.group(3).replace('%t', 't').replace('%', '')
            lineas_c.append('    int32_t %s = %s%s;' % (m.group(1).replace('%', ''), m.group(2), v))
            continue
        m = re.match(r'(%t\d+) = alias (.+)', s)
        if m:
            nombre = m.group(1).replace('%', '')
            v = m.group(2).replace('%t', 't').replace('%', '')
            if v in flotantes:
                tipo = 'float'
                flotantes.add(nombre)
            elif v in cadenas_c:
                tipo = 'const char*'
                cadenas_c.add(nombre)
            else:
                tipo = 'int32_t'
            lineas_c.append('    %s %s = %s;' % (tipo, nombre, v))
            continue
        m = re.match(r'slot array (\w+)\[(\d+)\] %(\w+)', s)
        if m:
            lineas_c.append('    %s %s[%s] = {0};' % (TIPO_C.get(m.group(1), 'int32_t'), m.group(3), m.group(2)))
            continue
        m = re.match(r'setindex %(\w+), (\d+), (.+)', s)
        if m:
            v = m.group(3).replace('%t', 't').replace('%', '')
            lineas_c.append('    %s[%s] = %s;' % (m.group(1), m.group(2), v))
            continue
        m = re.match(r'(%t\d+) = getindex %(\w+), (.+)', s)
        if m:
            idx = m.group(3).replace('%t', 't').replace('%', '')
            lineas_c.append('    int32_t %s = %s[%s];' % (m.group(1).replace('%', ''), m.group(2), idx))
            continue
        m = re.match(r'struct (\w+) \{ (.*) \}$', s)
        if m:
            nombre, campos = m.group(1), m.group(2)
            nombres_struct.add(nombre)
            lineas_c.append('typedef struct {')
            for campo in campos.split(','):
                cn, ct = [x.strip() for x in campo.split(':')]
                lineas_c.append('    %s %s;' % (TIPO_C.get(ct, 'int32_t'), cn))
            lineas_c.append('} %s;' % nombre)
            lineas_c.append('')
            continue
        m = re.match(r'setfield %(\w+), (\w+), (.+)', s)
        if m:
            v = m.group(3).replace('%t', 't').replace('%', '')
            lineas_c.append('    %s.%s = %s;' % (m.group(1), m.group(2), v))
            continue
        m = re.match(r'(%t\d+) = getfield %(\w+), (\w+)', s)
        if m:
            lineas_c.append('    int32_t %s = %s.%s;' % (m.group(1).replace('%', ''), m.group(2), m.group(3)))
            continue
        m = re.match(r'slot (\w+) %(\w+)', s)
        if m:
            tipo, nombre = m.group(1), m.group(2)
            if tipo == 'fn':
                tipos_slot[nombre] = 'fn'
                sig = firma_local(nombre)
                lineas_c.append('    %s = NULL;' % decl_fn(sig, nombre, fn_actual))
                continue
            tipos_slot[nombre] = TIPO_C.get(tipo, tipo if tipo in nombres_struct else 'int32_t')
            if tipo in TIPO_C:
                lineas_c.append('    %s %s = 0;' % (TIPO_C[tipo], nombre))
            else:
                lineas_c.append('    %s %s = {0};' % (tipo if tipo in nombres_struct else 'int32_t', nombre))
            continue
        m = re.match(r'store %(\w+), (.+)', s)
        if m:
            linea = '    %s = %s;' % (m.group(1), m.group(2))
            lineas_c.append(linea.replace('%t', 't').replace('%p_', 'p_').replace('%', ''))
            continue
        m = re.match(r'(%t\d+) = load %(\w+)', s)
        if m:
            nombre = m.group(2)
            tipo = tipos_slot.get(nombre, 'int32_t')
            destino = m.group(1).replace('%', '')
            if tipo == 'fn':
                sig = firma_local(nombre)
                lineas_c.append('    %s = %s;' % (decl_fn(sig, destino, fn_actual), nombre))
                continue
            if tipo == 'float':
                flotantes.add(destino)
            lineas_c.append('    %s %s = %s;' % (tipo, destino, nombre))
            continue
        m = re.match(r'(%t\d+) = const (".*"|\d+)$', s)
        if m:
            val = m.group(2)
            tipo = 'const char*' if val.startswith('"') else 'int32_t'
            nombre = m.group(1).replace('%', '')
            if val.startswith('"'):
                cadenas_c.add(nombre)
            lineas_c.append('    %s %s = %s;' % (tipo, nombre, val))
            continue
        m = re.match(r'(%t\d+) = (\S+) (.+)$', s)
        if m and m.group(2) in OPS:
            destino, op, args = m.group(1).replace('%', ''), OPS[m.group(2)], m.group(3)
            args = args.replace('%t', 't').replace('%', '')
            lineas_c.append('    int32_t %s = %s %s;' % (destino, args.rsplit(',', 1)[0] if ',' in args else args.split()[0], op) if False else
                            '    int32_t %s = %s;' % (destino, args.replace(', ', ' %s ' % op)))
            continue
        m = re.match(r'(%t\d+) = call (\w+)\((.*)\)', s)
        if m:
            destino = m.group(1).replace('%', '')
            callee = m.group(2)
            args_c = m.group(3).replace('%t', 't').replace('%', '')
            if callee in firmas_c:
                ret_c = firmas_c[callee][0]
            else:
                sig = firma_local(callee)
                if sig is None:
                    raise NotImplementedError('falta la firma de fn %s en %s' % (callee, fn_actual))
                ret_c = sig[0]
            if ret_c == 'void':
                lineas_c.append('    %s(%s);' % (callee, args_c))
            else:
                if ret_c == 'float':
                    flotantes.add(destino)
                lineas_c.append('    %s %s = %s(%s);' % (ret_c, destino, callee, args_c))
            continue
        m = re.match(r'argv (.+)', s)
        if m:
            idx = m.group(1).replace('%t', 't').replace('%', '')
            lineas_c.append('    int32_t k_arg = %s;' % idx)
            lineas_c.append('    int32_t k_avl = (k_arg >= 0 && k_arg < k_argc) ? k_arg : 0;')
            continue
        m = re.match(r'(%t\d+) = loadarg', s)
        if m:
            lineas_c.append('    int32_t %s = (k_argc > k_avl) ? atoi(k_argv[k_avl]) : 0;' % m.group(1).replace('%', ''))
            continue
        m = re.match(r'(%t\d+) = global %(\w+)', s)
        if m:
            destino, objetivo = m.group(1).replace('%', ''), m.group(2)
            sig = firmas_c.get(objetivo)
            lineas_c.append('    %s = %s;' % (decl_fn(sig, destino, fn_actual), objetivo))
            continue
        m = re.match(r'(%t\d+) = lee', s)
        if m:
            lineas_c.append('    int32_t %s = getchar();' % m.group(1).replace('%', ''))
            continue
        m = re.match(r'assert (.+)', s)
        if m:
            v = m.group(1).replace('%t', 't').replace('%', '')
            lineas_c.append('    if (!(%s)) { printf("ASSERT FALLIDO\\n"); exit(1); }' % v)
            continue
        m = re.match(r'panic (.+)', s)
        if m:
            v = m.group(1).replace('%t', 't').replace('%', '')
            lineas_c.append('    printf("PANIC: %%s\\n", %s); exit(1);' % v)
            continue
        m = re.match(r'printf (.+)', s)
        if m:
            args = m.group(1).replace('%t', 't').replace('%', '')
            lineas_c.append('    printf(%s);' % args)
            continue
        m = re.match(r'println (.+)', s)
        if m:
            v = m.group(1).replace('%t', 't').replace('%', '')
            lineas_c.append('    printf("%%s\\n", %s);' % v)
            continue
        m = re.match(r'brfalse (.+), (\.L\d+)', s)
        if m:
            lineas_c.append('    if (!(%s)) goto %s;' % (m.group(1).replace('%t', 't').replace('%', ''), m.group(2).lstrip('.')))
            continue
        m = re.match(r'jump (\.L\d+)', s)
        if m:
            lineas_c.append('    goto %s;' % m.group(1).lstrip('.'))
            continue
        m = re.match(r'ret (.+)', s)
        if m:
            v = m.group(1).replace('%t', 't').replace('%', '')
            lineas_c.append('    return %s;' % v if v != 'void' else '    return;')
            continue
        lineas_c.append('    /* no bajado: %s */' % s)
    return '\n'.join(lineas_c)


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
        texto = open(sys.argv[1], encoding='utf-8').read()
    else:
        texto = PROGRAMA
    ast = parsear(texto)
    analiza(ast)
    ir = optimiza(a_ir(ast))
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

