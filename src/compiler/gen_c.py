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
    fn_params = {}
    for linea in lineas_ir:
        mf = re.match(r'fn (\w+)\((.*?)\) -> (\w+) \{', linea.strip())
        if not mf:
            continue
        nombre, params, ret = mf.group(1), mf.group(2), mf.group(3)
        params_ir = []
        for p in params.split(','):
            if p.strip():
                pn, pt = [x.strip() for x in p.split(':')]
                params_ir.append((pn, pt))
        firmas_c[nombre] = (tipo_c(ret), [tipo_c(pt) for _, pt in params_ir])
        fn_params[nombre] = [(i, pn) for i, (pn, pt) in enumerate(params_ir) if pt == 'fn']

    bloques_ir = {}
    actual = None
    for linea in lineas_ir:
        s = linea.strip()
        mf = re.match(r'fn (\w+)\(', s)
        if mf:
            actual = mf.group(1)
            bloques_ir[actual] = []
            continue
        if s == '}':
            actual = None
            continue
        if actual is not None:
            bloques_ir[actual].append(s)

    global_fn = {}
    for linea in lineas_ir:
        mg = re.match(r'(%t\d+) = global %(\w+)', linea.strip())
        if mg:
            global_fn[mg.group(1)] = mg.group(2)

    firma_por_valor = {}
    for _ in range(3):
        cambio = False
        for caller, cuerpo in bloques_ir.items():
            for s in cuerpo:
                mc = re.match(r'(%t\d+) = call (\w+)\((.*)\)', s)
                if not mc:
                    continue
                callee = mc.group(2)
                if callee not in firmas_c:
                    continue
                args = [x.strip() for x in mc.group(3).split(',') if x.strip()]
                for idx, pn in fn_params.get(callee, []):
                    if idx >= len(args):
                        continue
                    v = args[idx]
                    objetivo = global_fn.get(v)
                    if objetivo in firmas_c:
                        sig = firmas_c[objetivo]
                    else:
                        sig = firma_por_valor.get((caller, v.lstrip('%')))
                    if sig and firma_por_valor.get((callee, pn)) != sig:
                        firma_por_valor[(callee, pn)] = sig
                        cambio = True
        if not cambio:
            break

    firma_slot = {}
    for fn_name, cuerpo in bloques_ir.items():
        for s in cuerpo:
            ms = re.match(r'slot fn %(\w+)', s)
            if not ms:
                continue
            slot = ms.group(1)
            for otra in cuerpo:
                mst = re.match(r'store %%%s, (.+)' % re.escape(slot), otra)
                if not mst:
                    continue
                v = mst.group(1).strip()
                objetivo = global_fn.get(v)
                if objetivo in firmas_c:
                    sig = firmas_c[objetivo]
                else:
                    sig = firma_por_valor.get((fn_name, v.lstrip('%')))
                if sig:
                    firma_slot[(fn_name, slot)] = sig
                    break

    firma_defecto = ('int32_t', ['int32_t'])

    def decl_fn(sig, nombre):
        ret_c, params_c = sig
        return '%s (*%s)(%s)' % (ret_c, nombre, ', '.join(params_c) or 'void')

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
                        sig = firma_por_valor.get((nombre, pn), firma_defecto)
                        plist.append(decl_fn(sig, pn))
                    else:
                        plist.append('%s %s' % (tipo_c(pt), pn))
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
            v = m.group(2).replace('%t', 't').replace('%', '')
            if v in flotantes:
                tipo = 'float'
                flotantes.add(nombre)
            elif v in cadenas_c:
                tipo = 'const char*'
                cadenas_c.add(nombre)
            else:
                tipo = 'int32_t'
            nombre = m.group(1).replace('%', '')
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
                sig = firma_slot.get((fn_actual, nombre), firma_defecto)
                lineas_c.append('    %s = NULL;' % decl_fn(sig, nombre))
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
                sig = firma_slot.get((fn_actual, nombre), firma_defecto)
                lineas_c.append('    %s = %s;' % (decl_fn(sig, destino), nombre))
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
            lineas_c.append('    int32_t %s = %s(%s);' % (m.group(1).replace('%', ''), m.group(2),
                                                         m.group(3).replace('%t', 't').replace('%', '')))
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
            sig = firmas_c.get(objetivo, firma_defecto)
            lineas_c.append('    %s = %s;' % (decl_fn(sig, destino), objetivo))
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

