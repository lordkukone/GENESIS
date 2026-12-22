# -*- coding: utf-8 -*-
"""GENESIS - backend LLVM: baja la IR de GENESIS a LLVM IR textual (.ll).
Cuando clang este instalado: clang prog.ll -o prog.exe

Uso: python gen_llvm.py [archivo.gen]
"""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'parser'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'semantica'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'ir'))
from gen_parser import parsear, parsear_archivo  # noqa: E402
from gen_tipos import analiza  # noqa: E402
from gen_ir import a_ir  # noqa: E402

TIPO = {'i32': 'i32', 'void': 'void', 'bool': 'i1', 'str': 'ptr', 'f32': 'float', 'fn': 'ptr'}

BIN = {'+': 'add', 'add': 'add', '-': 'sub', 'sub': 'sub', '*': 'mul', 'mul': 'mul', '/': 'sdiv', 'div': 'sdiv', '%': 'srem', 'srem': 'srem', '<<': 'shl', 'shl': 'shl', '>>': 'ashr', 'ashr': 'ashr', '&': 'and', 'and': 'and', '|': 'or', 'or': 'or', '^': 'xor', 'xor': 'xor'}
CMP = {'<': 'icmp slt', '>': 'icmp sgt', '==': 'icmp eq', '!=': 'icmp ne', '<=': 'icmp sle', '>=': 'icmp sge'}
LLVM_OP = {'add': 'add', 'lt': 'icmp slt', 'gt': 'icmp sgt', 'le': 'icmp sle', 'ge': 'icmp sge', 'eq': 'icmp eq', 'ne': 'icmp ne'}


def llvm_de_ir(ir_texto):
    out = ['; generado por GENESIS', 'declare i32 @printf(ptr, ...)', 'declare void @abort()',
           'declare i32 @atoi(ptr)',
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
           '}']
    cadenas = []
    contador = [0]
    ret_actual = 'i32'
    structs = {}      # nombre -> [campos en orden]
    for linea in ir_texto.splitlines():
        ms = re.match(r'\s*struct (\w+) \{ (.*) \}$', linea.strip())
        if ms:
            structs[ms.group(1)] = [x.split(':')[0].strip() for x in ms.group(2).split(',')]

    def tipo_llvm(t):
        if t in TIPO:
            return TIPO[t]
        return '%' + t if t in structs else 'i32'

    firmas = {}       # nombre -> tipo llvm de retorno
    firmas_args = {}  # nombre -> [tipos llvm de parametros]
    fn_params = {}    # nombre -> [(indice, nombre del parametro)] para parametros fn
    for linea in ir_texto.splitlines():
        mf = re.match(r'\s*fn (\w+)\((.*?)\) -> ([^\s{]+) \{', linea)
        if mf:
            firmas[mf.group(1)] = tipo_llvm(mf.group(3))
            args = []
            params_ir = []
            if mf.group(2).strip():
                for p in mf.group(2).split(','):
                    pn, pt = [x.strip() for x in p.split(':')]
                    params_ir.append((pn, pt))
                    args.append(tipo_llvm(pt))
            firmas_args[mf.group(1)] = args
            fn_params[mf.group(1)] = [(i, pn) for i, (pn, pt) in enumerate(params_ir) if pt == 'fn']

    bloques_ir = {}
    actual = None
    for linea in ir_texto.splitlines():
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
    for linea in ir_texto.splitlines():
        mg = re.match(r'(%t\d+) = global %(\w+)', linea.strip())
        if mg:
            global_fn[mg.group(1)] = mg.group(2)

    firma_fn_var = {}  # (funcion, parametro fn) -> (ret llvm, [args llvm])
    for _ in range(3):
        cambio = False
        for caller, cuerpo in bloques_ir.items():
            for s in cuerpo:
                mc = re.match(r'(%t\d+) = call (\w+)\((.*)\)', s)
                if not mc:
                    continue
                callee = mc.group(2)
                if callee not in firmas:
                    continue
                args = [x.strip() for x in mc.group(3).split(',') if x.strip()]
                for idx, pn in fn_params.get(callee, []):
                    if idx >= len(args):
                        continue
                    v = args[idx]
                    objetivo = global_fn.get(v)
                    if objetivo in firmas:
                        sig = (firmas[objetivo], firmas_args[objetivo])
                    else:
                        sig = firma_fn_var.get((caller, v.lstrip('%')))
                    if sig and firma_fn_var.get((callee, pn)) != sig:
                        firma_fn_var[(callee, pn)] = sig
                        cambio = True
        if not cambio:
            break

    firma_fn_slot = {}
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
                if objetivo in firmas:
                    sig = (firmas[objetivo], firmas_args[objetivo])
                else:
                    sig = firma_fn_var.get((fn_name, v.lstrip('%')))
                if sig:
                    firma_fn_slot[(fn_name, slot)] = sig
                    break

    slots = {}        # nombre -> tipo llvm (i32, %Punto, [N x i32])
    params_tipo = {}  # nombre -> tipo llvm del parametro
    en_fn = False
    nombre_fn = None
    for linea in ir_texto.splitlines():
        s = linea.strip()
        if not s:
            continue
        m = re.match(r'fn (\w+)\((.*?)\) -> ([^\s{]+) \{', s)
        if m:
            nombre_fn, params, ret = m.group(1), m.group(2), m.group(3)
            ret_actual = tipo_llvm(ret)
            slots.clear()
            params_tipo.clear()
            params_fn = set()
            plist = []
            if params.strip():
                for p in params.split(','):
                    pn, pt = [x.strip() for x in p.split(':')]
                    params_fn.add(pn)
                    params_tipo[pn] = tipo_llvm(pt)
                    plist.append('%s %%%s' % (tipo_llvm(pt), pn))
            es_main = nombre_fn == 'main' and not plist
            if es_main:
                out.append('define %s @main(i32 %%__gen_argc_in, ptr %%__gen_argv_in) {' % tipo_llvm(ret))
            else:
                out.append('define %s @%s(%s) {' % (tipo_llvm(ret), nombre_fn, ', '.join(plist) or ''))
            out.append('entry:')
            if es_main:
                out.append('  store i32 %__gen_argc_in, ptr @__gen_argc')
                out.append('  store ptr %__gen_argv_in, ptr @__gen_argv')
            en_fn = True
            continue
        if s == '}':
            if en_fn:
                out.append('}')
                out.append('')
            en_fn = False
            continue
        if s.endswith(':') and s.startswith('.'):
            etiqueta = s[1:-1]
            if out and not re.match(r'\s+(br|ret)\b', out[-1]):
                out.append('  br label %%%s' % etiqueta)
            out.append(etiqueta + ':')
            continue
        m = re.match(r'struct (\w+) \{ (.*) \}$', s)
        if m:
            nombre, campos = m.group(1), m.group(2)
            lista = [x.split(':')[0].strip() for x in campos.split(',')]
            structs[nombre] = lista
            out.append('%%%s = type { %s }' % (nombre, ', '.join('i32' for _ in lista)))
            continue
        m = re.match(r'slot array (\w+)\[(\d+)\] %(\w+)', s)
        if m:
            tipo = '[%s x %s]' % (m.group(2), TIPO.get(m.group(1), 'i32'))
            slots[m.group(3)] = tipo
            out.append('  %%%s = alloca %s' % (m.group(3), tipo))
            continue
        m = re.match(r'setindex %(\w+), (\d+), (.+)', s)
        if m:
            base, idx, v = m.group(1), m.group(2), m.group(3)
            if not v.startswith('%'):
                v = '%' + v
            tipo = slots.get(base, '[1 x i32]')
            contador[0] += 1
            gep = 'g%d' % contador[0]
            out.append('  %%%s = getelementptr %s, ptr %%%s, i32 0, i32 %s' % (gep, tipo, base, idx))
            out.append('  store i32 %s, ptr %%%s' % (v, gep))
            continue
        m = re.match(r'(%t\d+) = getindex %(\w+), (.+)', s)
        if m:
            destino, base, idx = m.group(1), m.group(2), m.group(3)
            idx = idx if idx.startswith('%') or idx.isdigit() else '%' + idx
            tipo = slots.get(base, '[1 x i32]')
            contador[0] += 1
            gep = 'g%d' % contador[0]
            out.append('  %%%s = getelementptr %s, ptr %%%s, i32 0, i32 %s' % (gep, tipo, base, idx))
            out.append('  %s = load i32, ptr %%%s' % (destino, gep))
            continue
        m = re.match(r'setfield %(\w+), (\w+), (.+)', s)
        if m:
            base, campo, v = m.group(1), m.group(2), m.group(3)
            if not v.startswith('%'):
                v = '%' + v
            tipo = slots.get(base, '%desconocido').lstrip('%')
            idx = structs.get(tipo, []).index(campo) if campo in structs.get(tipo, []) else 0
            contador[0] += 1
            gep = 'g%d' % contador[0]
            out.append('  %%%s = getelementptr %%%s, ptr %%%s, i32 0, i32 %d' % (gep, tipo, base, idx))
            out.append('  store i32 %s, ptr %%%s' % (v, gep))
            continue
        m = re.match(r'(%t\d+) = getfield %(\w+), (\w+)', s)
        if m:
            destino, base, campo = m.group(1), m.group(2), m.group(3)
            tipo_base = slots.get(base) or params_tipo.get(base) or '%desconocido'
            tipo = tipo_base.lstrip('%')
            idx = structs.get(tipo, []).index(campo) if campo in structs.get(tipo, []) else 0
            if tipo_base.startswith('%') and base in params_fn and ('p_' + base) not in slots:
                out.append('  %s = extractvalue %s %%%s, %d' % (destino, tipo_base, base, idx))
                continue
            ptr = ('%p_' + base) if (base in params_fn and ('p_' + base) in slots) else ('%' + base)
            contador[0] += 1
            gep = 'g%d' % contador[0]
            out.append('  %%%s = getelementptr %s, ptr %s, i32 0, i32 %d' % (gep, tipo_base, ptr, idx))
            out.append('  %s = load i32, ptr %%%s' % (destino, gep))
            continue
        m = re.match(r'slot (\w+) %(\w+)', s)
        if m:
            tipo_ir, nombre = m.group(1), m.group(2)
            tipo = tipo_llvm(tipo_ir)
            slots[nombre] = tipo
            out.append('  %%%s = alloca %s' % (nombre, tipo))
            continue
        m = re.match(r'store %(\w+), (.+)', s)
        if m:
            v = m.group(2).replace('%t', '%t').replace('%p_', '%p_')
            if not (v.startswith('%') or v.lstrip('-').isdigit()):
                v = '%' + v
            tipo_val = slots.get(m.group(1), 'i32')
            out.append('  store %s %s, ptr %%%s' % (tipo_val, v, m.group(1)))
            continue
        m = re.match(r'(%t\d+) = load %(\w+)', s)
        if m:
            nombre = m.group(2)
            ref = '%%p_%s' % nombre if nombre in params_fn else '%%%s' % nombre
            tipo = slots.get(nombre, 'i32')
            out.append('  %s = load %s, ptr %s' % (m.group(1), tipo, ref))
            continue
        m = re.match(r'(%t\d+) = boolconst ([01])', s)
        if m:
            out.append('  %s = add i1 0, %s' % (m.group(1), m.group(2)))
            continue
        m = re.match(r'(%t\d+) = const (".*"|\d+)', s)
        if m:
            val = m.group(2)
            if val.startswith('"'):
                txt = val[1:-1] + '\x00'
                idx = len(cadenas)
                cadenas.append('@.str%d = private constant [%d x i8] c"%s"' % (idx, len(txt.encode('utf-8')), ''.join('\\%02X' % b for b in txt.encode('utf-8'))))
                out.append('  %s = getelementptr [%d x i8], ptr @.str%d, i64 0, i64 0' % (m.group(1), len(txt.encode('utf-8')), idx))
            else:
                out.append('  %s = add i32 0, %s' % (m.group(1), val))
            continue
        m = re.match(r'(%t\d+) = (\S+) (.+)', s)
        if m and (m.group(2) in BIN or m.group(2) in CMP or m.group(2) in LLVM_OP or m.group(2) in ('&&', '||')):
            destino, op, args = m.group(1), m.group(2), m.group(3)
            a, b = [x.strip() for x in args.split(',')]
            a = a if a.startswith('%') or a.isdigit() else '%' + a
            b = b if b.startswith('%') or b.isdigit() else '%' + b
            if op in BIN:
                out.append('  %s = %s i32 %s, %s' % (destino, BIN[op], a, b))
            elif op in CMP or op in LLVM_OP:
                instr = CMP.get(op) or LLVM_OP[op]
                out.append('  %s = %s i32 %s, %s' % (destino, instr, a, b))
            elif op in ('&&', '||'):
                out.append('  %s = %s i1 %s, %s' % (destino, 'and' if op == '&&' else 'or', a, b))
            else:
                out.append('  %s = %s i32 %s, %s' % (destino, LLVM_OP[op], a, b))
            continue
        m = re.match(r'(%t\d+) = (!|-|~)(.+)', s)
        if m:
            v = m.group(3)
            if not v.startswith('%'):
                v = '%' + v
            if m.group(2) == '!':
                out.append('  %s = xor i1 %s, true' % (m.group(1), v))
            elif m.group(2) == '~':
                out.append('  %s = xor i32 %s, -1' % (m.group(1), v))
            else:
                out.append('  %s = sub i32 0, %s' % (m.group(1), v))
            continue
        m = re.match(r'(%t\d+) = call (\w+)\((.*)\)', s)
        if m:
            callee = m.group(2)
            args = [x.strip() for x in m.group(3).split(',') if x.strip()]
            args = [x if x.startswith('%') or x.isdigit() else '%' + x for x in args]
            if callee in firmas:
                tipos_args = firmas_args.get(callee, [])
                args = ['%s %s' % (tipos_args[i] if i < len(tipos_args) else 'i32', x) for i, x in enumerate(args)]
                tipo_ret = firmas.get(callee, 'i32')
                if tipo_ret == 'void':
                    out.append('  call void @%s(%s)' % (callee, ', '.join(args)))
                else:
                    out.append('  %s = call %s @%s(%s)' % (m.group(1), tipo_ret, callee, ', '.join(args)))
            else:
                sig = firma_fn_var.get((nombre_fn, callee)) or firma_fn_slot.get((nombre_fn, callee))
                if sig:
                    tipo_ret, tipos_args = sig
                    args = ['%s %s' % (tipos_args[i] if i < len(tipos_args) else 'i32', x) for i, x in enumerate(args)]
                    if tipo_ret == 'void':
                        out.append('  call void %%%s(%s)' % (callee, ', '.join(args)))
                    else:
                        out.append('  %s = call %s %%%s(%s)' % (m.group(1), tipo_ret, callee, ', '.join(args)))
                else:
                    args = ['i32 %s' % x for x in args]
                    out.append('  %s = call %s %%%s(%s)' % (m.group(1), ret_actual, callee, ', '.join(args)))
            continue
        m = re.match(r'(%t\d+) = global %(\w+)', s)
        if m:
            out.append('  %s = getelementptr i8, ptr @%s, i64 0' % (m.group(1), m.group(2)))
            continue
        m = re.match(r'argv (.+)', s)
        if m:
            v = m.group(1).strip()
            if not v.startswith('%') and not v.isdigit():
                v = '%' + v
            out.append('  store i32 %s, ptr @__gen_argi' % v)
            continue
        m = re.match(r'(%t\d+) = loadarg', s)
        if m:
            out.append('  %s = call i32 @__gen_readarg()' % m.group(1))
            continue
        m = re.match(r'(%t\d+) = fconst (.+)', s)
        if m:
            out.append('  %s = fadd float 0.0, %s' % (m.group(1), m.group(2)))
            continue
        m = re.match(r'(%t\d+) = f(add|sub|mul|div) (.+), (.+)', s)
        if m:
            out.append('  %s = f%s float %s, %s' % (m.group(1), m.group(2), m.group(3), m.group(4)))
            continue
        m = re.match(r'(%t\d+) = fcmp_(\w+) (.+), (.+)', s)
        if m:
            op = {'lt': 'olt', 'gt': 'ogt', 'eq': 'oeq', 'ne': 'one', 'le': 'ole', 'ge': 'oge'}.get(m.group(2), 'oeq')
            out.append('  %s = fcmp %s float %s, %s' % (m.group(1), op, m.group(3), m.group(4)))
            continue
        m = re.match(r'assert (.+)', s)
        if m:
            v = m.group(1)
            if not v.startswith('%'):
                v = '%' + v
            contador[0] += 1
            ok = 'OK%d' % contador[0]
            fallo = 'FALLO%d' % contador[0]
            out.append('  br i1 %s, label %%%s, label %%%s' % (v, ok, fallo))
            out.append(fallo + ':')
            out.append('  call void @abort()')
            out.append('  unreachable')
            out.append(ok + ':')
            continue
        m = re.match(r'panic (.+)', s)
        if m:
            out.append('  call void @abort()')
            out.append('  unreachable')
            continue
        m = re.match(r'println (.+)', s)
        if m:
            v = m.group(1).strip()
            if not v.startswith('%'):
                v = '%' + v
            out.append('  call i32 (ptr, ...) @printf(ptr @.fmt, ptr %s)' % v)
            continue
        m = re.match(r'brfalse (.+), (\.L\d+)', s)
        if m:
            cond = m.group(1)
            if not cond.startswith('%'):
                cond = '%' + cond
            contador[0] += 1
            nombre = 'B%d' % contador[0]
            out.append('  br i1 %s, label %%%s, label %%%s' % (cond, nombre, m.group(2)[1:]))
            out.append(nombre + ':')
            continue
        m = re.match(r'jump (\.L\d+)', s)
        if m:
            out.append('  br label %%%s' % m.group(1)[1:])
            continue
        m = re.match(r'ret (.+)', s)
        if m:
            v = m.group(1)
            if v == 'void':
                out.append('  ret void')
            else:
                if not (v.startswith('%') or v.lstrip('-').isdigit()):
                    v = '%' + v
                if ret_actual in ('i1', 'float', 'ptr'):
                    out.append('  ret %s %s' % (ret_actual, v))
                else:
                    out.append('  ret i32 %s' % v)
            continue
        out.append('  ; no bajado: ' + s)
    # nada que insertar: los bloques de continuacion ya se emiten al vuelo
    resultado = out
    cabecera = ['@.fmt = private constant [4 x i8] c"%s\\0A\\00"' % '%s']
    return '\n'.join(cabecera + cadenas + [''] + resultado)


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
    ast = parsear_archivo(sys.argv[1]) if len(sys.argv) > 1 else parsear(PROGRAMA)
    analiza(ast)
    print(llvm_de_ir(a_ir(ast)))
