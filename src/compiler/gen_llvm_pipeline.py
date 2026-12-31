# -*- coding: utf-8 -*-
"""GENESIS - pipeline LLVM avanzado y deteccion de herramientas.

Incluye:
  - optimizacion textual de LLVM IR (plegado de constantes enteras y DCE puro
    dentro de funciones `define`);
  - uso opcional de `opt`/`llc`/`llvm-as` si existen en el entorno;
  - compilacion con clang a `.ll`, `.s`, `.o` o ejecutable, con nivel -O0..-O3,
    info de depuracion `-g`, soporte PGO (`-fprofile-generate`/`-fprofile-use`)
    cuando el backend lo permite y LTO con `-flto -fuse-ld=lld` usando el lld
    de LLVM si esta instalado.

No requiere que `opt`/`llc`/`mlir-opt` existan: si faltan, lo informa y usa
clang directamente. `herramientas()` devuelve el estado medido del entorno.
"""
import os
import re
import shutil
import subprocess
import tempfile

RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(RAIZ, '..')
for _sub in ('', 'parser', 'semantica', 'ir', 'compiler'):
    _ruta = os.path.join(SRC, _sub)
    if _ruta not in __import__('sys').path:
        __import__('sys').path.insert(0, _ruta)
from diagnostico import ErrorBackendParametros, ErrorBackendRuntime  # noqa: E402

_CLANG_CANDIDATOS = [
    r'C:\Program Files\LLVM\bin\clang.exe',
    r'C:\Program Files\LLVM\bin\clang',
    '/usr/bin/clang', '/usr/local/bin/clang',
]
_GCC_CANDIDATOS = [
    r'C:\msys64\mingw64\bin\gcc.exe',
    '/usr/bin/gcc', '/usr/local/bin/gcc',
]
_OPT_CANDIDATOS = [
    r'C:\Program Files\LLVM\bin\opt.exe',
    '/usr/bin/opt', '/usr/local/bin/opt',
    '/usr/lib/llvm/bin/opt',
]
_LLC_CANDIDATOS = [
    r'C:\Program Files\LLVM\bin\llc.exe',
    '/usr/bin/llc', '/usr/local/bin/llc',
]
_MLIR_CANDIDATOS = [
    r'C:\Program Files\LLVM\bin\mlir-opt.exe',
    '/usr/bin/mlir-opt', '/usr/local/bin/mlir-opt',
]
_LLD_CANDIDATOS = [
    r'C:\Program Files\LLVM\bin\ld.lld.exe',
    r'C:\Program Files\LLVM\bin\lld-link.exe',
    r'C:\Program Files\LLVM\bin\lld.exe',
    '/usr/bin/ld.lld', '/usr/local/bin/ld.lld',
    '/usr/bin/lld', '/usr/local/bin/lld',
    '/usr/lib/llvm/bin/ld.lld',
]


def _busca(nombres, candidatos):
    for n in nombres:
        r = shutil.which(n)
        if r:
            return r
    for c in candidatos:
        if os.path.isfile(c):
            return c
    return None


def herramientas():
    return {
        'clang': _busca(['clang'], _CLANG_CANDIDATOS),
        'gcc': _busca(['gcc'], _GCC_CANDIDATOS),
        'opt': _busca(['opt'], _OPT_CANDIDATOS),
        'llc': _busca(['llc'], _LLC_CANDIDATOS),
        'llvm-as': _busca(['llvm-as'], []),
        'llvm-config': _busca(['llvm-config'], []),
        'mlir-opt': _busca(['mlir-opt'], _MLIR_CANDIDATOS),
        'lld': _busca(['ld.lld', 'lld-link', 'lld'], _LLD_CANDIDATOS),
        'gdb': _busca(['gdb'], []),
        'lldb': _busca(['lldb'], []),
    }


def _wrap32(v):
    v &= 0xFFFFFFFF
    return v - 0x100000000 if v & 0x80000000 else v


_LL_BIN = re.compile(
    r'^(\s*)(%[\w.]+)\s*=\s*(add|sub|mul|and|or|xor|shl|ashr|lshr)\s+i32\s+(-?\d+|%[\w.]+),\s*(-?\d+|%[\w.]+)\s*$')
_LL_CMP = re.compile(
    r'^(\s*)(%[\w.]+)\s*=\s*icmp\s+(eq|ne|slt|sgt|sle|sge|ult|ugt|ule|uge)\s+i32\s+(-?\d+|%[\w.]+),\s*(-?\d+|%[\w.]+)\s*$')
_LL_CONST = re.compile(r'^\s*(%[\w.]+)\s*=\s*add\s+i32\s+0,\s*(-?\d+)\s*$')
_LL_DEF = re.compile(r'^\s*(%[\w.]+)\s*=\s*(.*)$')
_LL_EFECTO = ('call ', 'load ', 'store ', 'alloca ', 'getelementptr ', 'atomicrmw ',
              'cmpxchg ', 'fence ', 'invoke ', 'resume ', 'va_arg ')


def _val_llvm(v, valores):
    if re.match(r'^-?\d+$', v):
        return int(v)
    return valores.get(v)


def optimiza_llvm_textual(texto):
    """Plegado y DCE seguros sobre LLVM IR textual generada por GENESIS."""
    lineas = texto.splitlines()
    cambios = 0
    en_define = False
    usados = set()
    for l in lineas:
        s = l.strip()
        if s.startswith('define '):
            en_define = True
            continue
        if s == '}':
            en_define = False
            continue
        if not en_define:
            continue
        m = _LL_DEF.match(l)
        texto_op = m.group(2) if m else s
        usados.update(re.findall(r'%[\w.]+', texto_op))
    salida = []
    en_define = False
    valores = {}
    for l in lineas:
        s = l.strip()
        if s.startswith('define '):
            en_define = True
            valores = {}
            salida.append(l)
            continue
        if s == '}':
            en_define = False
            valores = {}
            salida.append(l)
            continue
        if not en_define:
            salida.append(l)
            continue
        if s.endswith(':') and not s.startswith(';'):
            valores = {}
            salida.append(l)
            continue
        m = _LL_CMP.match(l)
        if m:
            ind, d, pred, ta, tb = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5)
            a, b = _val_llvm(ta, valores), _val_llvm(tb, valores)
            if a is not None and b is not None:
                ops = {'eq': a == b, 'ne': a != b, 'slt': a < b, 'sgt': a > b,
                       'sle': a <= b, 'sge': a >= b,
                       'ult': (a & 0xFFFFFFFF) < (b & 0xFFFFFFFF),
                       'ugt': (a & 0xFFFFFFFF) > (b & 0xFFFFFFFF),
                       'ule': (a & 0xFFFFFFFF) <= (b & 0xFFFFFFFF),
                       'uge': (a & 0xFFFFFFFF) >= (b & 0xFFFFFFFF)}
                r = 1 if ops[pred] else 0
                valores[d] = r
                if d in usados:
                    salida.append('%s%s = icmp eq i32 0, %d' % (ind, d, 1 - r))
                cambios += 1
                continue
            valores.pop(d, None)
            salida.append(l)
            continue
        m = _LL_BIN.match(l)
        if m:
            ind, d, op = m.group(1), m.group(2), m.group(3)
            ta, tb = m.group(4), m.group(5)
            a, b = _val_llvm(ta, valores), _val_llvm(tb, valores)
            r = None
            if a is not None and b is not None:
                if op == 'add':
                    r = _wrap32(a + b)
                elif op == 'sub':
                    r = _wrap32(a - b)
                elif op == 'mul':
                    r = _wrap32(a * b)
                elif op == 'and':
                    r = a & b
                elif op == 'or':
                    r = a | b
                elif op == 'xor':
                    r = a ^ b
                elif op in ('shl', 'ashr', 'lshr') and 0 <= (b & 31) < 32:
                    sh = b & 31
                    if op == 'shl':
                        r = _wrap32((a & 0xFFFFFFFF) << sh)
                    elif op == 'ashr':
                        r = a >> sh
                    else:
                        r = _wrap32((a & 0xFFFFFFFF) >> sh)
            if r is not None:
                valores[d] = r
                if d in usados:
                    salida.append('%s%s = add i32 0, %d' % (ind, d, r))
                cambios += 1
                continue
            valores.pop(d, None)
            salida.append(l)
            continue
        mc = _LL_CONST.match(l)
        if mc:
            valores[mc.group(1)] = int(mc.group(2))
            salida.append(l)
            continue
        md = _LL_DEF.match(l)
        if md and md.group(1) not in usados:
            op = md.group(2).strip()
            if not any(op.startswith(e) for e in _LL_EFECTO) and not op.startswith('phi '):
                cambios += 1
                continue
        if md:
            valores.pop(md.group(1), None)
        salida.append(l)
    return '\n'.join(salida) + ('\n' if texto.endswith('\n') else ''), cambios


def _ejecuta(cmd, env=None):
    r = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if r.returncode != 0:
        raise ErrorBackendRuntime(
            'fallo %s: %s' % (cmd[0], (r.stderr or r.stdout or '')[:800]),
            codigo='LLVM002', fase='backend_llvm')
    return r


def emite_llvm(ir_texto, ssa=False, optimizar_ssa=False, efectos=None, debug_ssa=False):
    """Convierte IR de GENESIS a LLVM IR, opcionalmente con SSA y optimizador SSA."""
    from gen_ssa import a_ssa
    from gen_verificador import exige_ir_valida
    from gen_llvm import llvm_de_ir
    texto = ir_texto
    if ssa or optimizar_ssa:
        texto = a_ssa(texto)
        exige_ir_valida(texto, exigir_ssa=True, efectos=efectos)
        if optimizar_ssa:
            from gen_opt_ssa import optimiza_ssa
            texto = optimiza_ssa(texto, efectos=efectos)
            exige_ir_valida(texto, exigir_ssa=True, efectos=efectos)
    elif efectos is not None:
        exige_ir_valida(texto, efectos=efectos)
    return llvm_de_ir(texto)


def compila_llvm(ir_texto, salida, opt=2, ssa=False, optimizar_ssa=False,
                 efectos=None, formato='exe', debug=False, pgo=None,
                 lto=False, optimiza_textual=True):
    """Compila IR de GENESIS con el pipeline LLVM y devuelve un informe."""
    if opt not in (0, 1, 2, 3):
        raise ErrorBackendParametros('nivel -O invalido: %r' % (opt,),
                                     codigo='LLVM003', fase='backend_llvm')
    if formato not in ('exe', 'obj', 'asm', 'll'):
        raise ErrorBackendParametros('formato invalido: %r' % (formato,),
                                     codigo='LLVM003', fase='backend_llvm')
    tools = herramientas()
    ll = emite_llvm(ir_texto, ssa=ssa, optimizar_ssa=optimizar_ssa, efectos=efectos)
    informe = {'optimizaciones_textuales': 0, 'opt_llvm': False, 'llc': False,
               'clang': tools.get('clang'), 'formato': formato, 'opt': opt}
    if optimiza_textual:
        ll, c = optimiza_llvm_textual(ll)
        informe['optimizaciones_textuales'] = c
    d = tempfile.mkdtemp(prefix='genesis_llvm_')
    try:
        ruta_ll = os.path.join(d, 'prog.ll')
        with open(ruta_ll, 'w', encoding='utf-8') as f:
            f.write(ll)
        if formato == 'll':
            with open(salida, 'w', encoding='utf-8') as f:
                f.write(ll)
            return informe
        # opt/llc opcionales
        if tools.get('opt') and opt > 0:
            ruta_opt = os.path.join(d, 'opt.ll')
            try:
                _ejecuta([tools['opt'], '-S', '-O%d' % opt, ruta_ll, '-o', ruta_opt])
                ruta_ll = ruta_opt
                informe['opt_llvm'] = True
            except RuntimeError:
                pass
        clang = tools.get('clang')
        if not clang:
            raise ErrorBackendRuntime(
                'no hay clang disponible para el pipeline LLVM',
                codigo='LLVM002', fase='backend_llvm')
        if formato == 'exe' and tools.get('llc') and not debug and pgo is None:
            ruta_o = os.path.join(d, 'prog.o')
            try:
                _ejecuta([tools['llc'], '-O%d' % opt, '-filetype=obj',
                          ruta_ll, '-o', ruta_o])
                _ejecuta([clang, ruta_o, '-o', salida])
                informe['llc'] = True
                return informe
            except RuntimeError:
                pass
        cmd = [clang, '-O%d' % opt, ruta_ll, '-o', salida]
        if formato == 'obj':
            cmd.insert(2, '-c')
        elif formato == 'asm':
            cmd.insert(2, '-S')
        if debug:
            cmd.insert(2, '-g')
        if pgo == 'generate':
            cmd.insert(2, '-fprofile-generate')
        elif pgo == 'use':
            cmd.insert(2, '-fprofile-use')
        if lto:
            cmd.insert(2, '-flto')
            if formato == 'exe':
                cmd.insert(2, '-fuse-ld=lld')
        env = None
        if lto:
            env = dict(os.environ)
            dirs = []
            for ruta_tool in (clang, tools.get('lld')):
                if ruta_tool:
                    d_bin = os.path.dirname(ruta_tool)
                    if d_bin not in dirs:
                        dirs.append(d_bin)
            if dirs:
                env['PATH'] = os.pathsep.join(dirs) + os.pathsep + env.get('PATH', '')
        _ejecuta(cmd, env=env)
        return informe
    finally:
        shutil.rmtree(d, ignore_errors=True)


def pipeline_info():
    return herramientas()
