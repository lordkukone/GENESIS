# -*- coding: utf-8 -*-
"""GENESIS - emisor de MLIR textual desde la IR SSA de GENESIS.

Genera un subconjunto verificable con `mlir-opt` (si esta disponible en el
entorno): `builtin.module`, `func.func`, `arith`, `cf` y `func.call` para
funciones escalares sin agregados ni cadenas. Las operaciones fuera de ese
subconjunto devuelven `ErrorMLIR` con linea, en lugar de emitir texto invalido.

Uso:
    python gen_mlir.py programa.gen [--salida prog.mlir]
    python gen_mlir.py --ir prog.ir
"""
import os
import re
import sys

RAIZ = os.path.dirname(os.path.abspath(__file__))
for _sub in ('', 'parser', 'semantica', 'ir'):
    _ruta = os.path.join(RAIZ, '..', _sub)
    if _ruta not in sys.path:
        sys.path.insert(0, _ruta)
from diagnostico import ErrorBackend  # noqa: E402


class ErrorMLIR(ErrorBackend):
    fase = 'mlir'
    codigo_defecto = 'MLIR001'


_TIPOS = {'i32': 'i32', 'bool': 'i1', 'f32': 'f32', 'f64': 'f64'}
_BIN = {
    '+': 'arith.addi', '-': 'arith.subi', '*': 'arith.muli',
    '/': 'arith.divsi', '%': 'arith.remsi', '<<': 'arith.shli',
    '>>': 'arith.shrsi', '&': 'arith.andi', '|': 'arith.ori',
    '^': 'arith.xori',
}
_CMP = {'==': 'eq', '!=': 'ne', '<': 'slt', '>': 'sgt',
        '<=': 'sle', '>=': 'sge'}
_FBIN = {'f+': 'arith.addf', 'f-': 'arith.subf', 'f*': 'arith.mulf',
         'f/': 'arith.divf', 'd+': 'arith.addf', 'd-': 'arith.subf',
         'd*': 'arith.mulf', 'd/': 'arith.divf'}
_FCMP = {'==': 'oeq', '!=': 'une', '<': 'olt', '>': 'ogt',
         '<=': 'ole', '>=': 'oge'}


def _tipo_mlir(t, structs, linea=None):
    if t in _TIPOS:
        return _TIPOS[t]
    if t in structs or t.startswith('array__') or t in ('str', 'fn'):
        raise ErrorMLIR('tipo no soportado por el emisor MLIR escalar: %s' % t,
                        linea=linea)
    raise ErrorMLIR('tipo desconocido para MLIR: %s' % t, linea=linea)


def _es_const(v):
    return re.match(r'^-?\d+$', v) is not None


def mlir_de_ir(ir_texto, exigir_ssa=True):
    """Convierte IR SSA escalar a MLIR textual; lanza ErrorMLIR si no aplica."""
    lineas = ir_texto.splitlines()
    structs = {}
    firmas = {}
    for l in lineas:
        s = l.strip()
        ms = re.match(r'struct (\w+) \{', s)
        if ms:
            structs[ms.group(1)] = True
        mf = re.match(r'fn (\w+)\((.*?)\) -> ([^\s{]+) \{', s)
        if mf:
            params = []
            if mf.group(2).strip():
                for p in mf.group(2).split(','):
                    pn, pt = p.split(':', 1)
                    params.append((pn.strip(), pt.strip()))
            firmas[mf.group(1)] = (mf.group(3).strip(), params)

    # separa funciones
    funcs = []
    actual = None
    for n, l in enumerate(lineas, 1):
        s = l.strip()
        if s.startswith('fn '):
            actual = {'linea': n, 'cabecera': s, 'cuerpo': []}
            continue
        if actual is not None:
            if s == '}':
                funcs.append(actual)
                actual = None
            elif s and not s.startswith(';') and not s.startswith('#'):
                actual['cuerpo'].append((n, s))
    out = ['module {']
    for f in funcs:
        mf = re.match(r'fn (\w+)\((.*?)\) -> ([^\s{]+) \{', f['cabecera'])
        if not mf:
            raise ErrorMLIR('cabecera de funcion no reconocida', f['linea'])
        nombre, ret, params = mf.group(1), mf.group(3), []
        if mf.group(2).strip():
            for p in mf.group(2).split(','):
                pn, pt = p.split(':', 1)
                params.append(('%%%s' % pn.strip(), pt.strip()))
        tipos = {}
        for pn, pt in params:
            tipos[pn] = _tipo_mlir(pt, structs, f['linea'])
        ret_mlir = _tipo_mlir(ret, structs, f['linea'])
        args_txt = ', '.join('%s: %s' % (pn, tipos[pn]) for pn, _ in params)
        firma = '@%s(%s) -> %s' % (nombre, args_txt, ret_mlir)
        out.append('  func.func %s {' % firma)
        cuerpo = f['cuerpo']
        etiquetas = []
        for i, (ln, s) in enumerate(cuerpo):
            m = re.match(r'^\.(\w+):$', s)
            if m:
                etiquetas.append((i, m.group(1)))
        etiquetas_por_linea = {i: n for i, n in etiquetas}
        primera = etiquetas[0][1] if etiquetas and etiquetas[0][0] == 0 else 'entry'
        if primera == 'entry':
            out.append('  ^entry:')
        mapa_alias = {}

        def ref(v):
            v = v.strip()
            return mapa_alias.get(v, v)

        def tipo_de(v):
            v = ref(v)
            if v in tipos:
                return tipos[v]
            if _es_const(v):
                return 'i32'
            raise ErrorMLIR('temporal sin tipo: %s' % v, ln)

        def next_label(idx):
            for j in range(idx + 1, len(cuerpo)):
                m = re.match(r'^\.(\w+):$', cuerpo[j][1])
                if m:
                    return m.group(1)
            return None

        for idx, (ln, s) in enumerate(cuerpo):
            if idx == 0 and s == '.%s:' % primera:
                continue
            m = re.match(r'^\.(\w+):$', s)
            if m:
                out.append('  ^%s:' % m.group(1))
                continue
            if s.startswith('firma_fn ') or s.startswith(';') or s.startswith('#'):
                continue
            if s.startswith('slot ') or s.startswith('store ') or s.startswith('load '):
                raise ErrorMLIR('operacion de slots no soportada; usa IR SSA', ln)
            m = re.match(r'^(%t\d+) = const (-?\d+)$', s)
            if m:
                tipos[m.group(1)] = 'i32'
                out.append('    %s = arith.constant %s : i32' % (m.group(1), m.group(2)))
                continue
            m = re.match(r'^(%t\d+) = boolconst ([01])$', s)
            if m:
                tipos[m.group(1)] = 'i1'
                out.append('    %s = arith.constant %s : i1' % (
                    m.group(1), 'true' if m.group(2) == '1' else 'false'))
                continue
            m = re.match(r'^(%t\d+) = fconst (.+)$', s)
            if m:
                tipos[m.group(1)] = 'f32'
                out.append('    %s = arith.constant %s : f32' % (m.group(1), m.group(2)))
                continue
            m = re.match(r'^(%t\d+) = dconst (.+)$', s)
            if m:
                tipos[m.group(1)] = 'f64'
                out.append('    %s = arith.constant %s : f64' % (m.group(1), m.group(2)))
                continue
            m = re.match(r'^(%t\d+) = alias (%[\w]+)$', s)
            if m:
                mapa_alias[m.group(1)] = ref(m.group(2))
                tipos[m.group(1)] = tipo_de(m.group(2))
                continue
            m = re.match(r'^(%t\d+) = (!|~|-)(%[\w]+)$', s)
            if m:
                d, op, a = m.group(1), m.group(2), ref(m.group(3))
                ta = tipo_de(a)
                if op == '-':
                    if ta == 'f32':
                        out.append('    %s = arith.negf %s : f32' % (d, a))
                    elif ta == 'f64':
                        out.append('    %s = arith.negf %s : f64' % (d, a))
                    else:
                        out.append('    %%t_cero_%s = arith.constant 0 : i32' % d[2:])
                        out.append('    %s = arith.subi %%t_cero_%s, %s : i32' % (d, d[2:], a))
                else:
                    c = 'true' if op == '!' else '-1'
                    tmp = '%%t_%s_%s' % ('not' if op == '!' else 'inv', d[2:])
                    out.append('    %s = arith.constant %s : %s' % (tmp, c, ta))
                    out.append('    %s = arith.xori %s, %s : %s' % (d, a, tmp, ta))
                tipos[d] = ta
                continue
            m = re.match(r'^(%t\d+) = (\S+) (-?\d+|%[\w]+), (-?\d+|%[\w]+)$', s)
            if m:
                d, op, a0, b0 = m.group(1), m.group(2), ref(m.group(3)), ref(m.group(4))
                ta, tb = tipo_de(a0), tipo_de(b0)
                if op in _BIN:
                    if ta != tb:
                        raise ErrorMLIR('tipos distintos en %s: %s y %s' % (op, ta, tb), ln)
                    if op in ('/', '%') and _es_const(a0) and _es_const(b0):
                        if int(b0) == 0 or (int(a0) == -2147483648 and int(b0) == -1):
                            raise ErrorMLIR('division constante invalida no representable', ln)
                    out.append('    %s = %s %s, %s : %s' % (d, _BIN[op], a0, b0, ta))
                    tipos[d] = ta
                elif op in _CMP:
                    out.append('    %s = arith.cmpi %s, %s, %s : %s' % (
                        d, _CMP[op], a0, b0, ta))
                    tipos[d] = 'i1'
                elif op in ('&&', '||'):
                    out.append('    %s = %s %s, %s : i1' % (
                        d, 'arith.andi' if op == '&&' else 'arith.ori', a0, b0))
                    tipos[d] = 'i1'
                elif op in _FBIN:
                    out.append('    %s = %s %s, %s : %s' % (d, _FBIN[op], a0, b0, ta))
                    tipos[d] = ta
                elif op in ('fcmp' + x for x in _FCMP) or op in ('dcmp' + x for x in _FCMP):
                    pred = op[4:]
                    out.append('    %s = arith.cmpf %s, %s, %s : %s' % (
                        d, _FCMP[pred], a0, b0, ta))
                    tipos[d] = 'i1'
                else:
                    raise ErrorMLIR('operacion no soportada: %s' % op, ln)
                continue
            m = re.match(r'^(%t\d+) = (fneg|dneg) (%[\w]+)$', s)
            if m:
                a = ref(m.group(3))
                ta = tipo_de(a)
                out.append('    %s = arith.negf %s : %s' % (m.group(1), a, ta))
                tipos[m.group(1)] = ta
                continue
            m = re.match(r'^(%t\d+) = (sitofp_f32|sitofp_f64) (.+)$', s)
            if m:
                a = ref(m.group(3))
                td = 'f32' if m.group(2).endswith('f32') else 'f64'
                out.append('    %s = arith.sitofp %s : %s to %s' % (
                    m.group(1), a, tipo_de(a), td))
                tipos[m.group(1)] = td
                continue
            m = re.match(r'^(%t\d+) = (fptosi_f32|fptosi_f64) (.+)$', s)
            if m:
                a = ref(m.group(3))
                out.append('    %s = arith.fptosi %s : %s to i32' % (
                    m.group(1), a, tipo_de(a)))
                tipos[m.group(1)] = 'i32'
                continue
            m = re.match(r'^(%t\d+) = (fpext|fptrunc) (.+)$', s)
            if m:
                a = ref(m.group(3))
                ta = tipo_de(a)
                td = 'f64' if m.group(2) == 'fpext' else 'f32'
                out.append('    %s = arith.%s %s : %s to %s' % (
                    m.group(1), 'extf' if m.group(2) == 'fpext' else 'truncf',
                    a, ta, td))
                tipos[m.group(1)] = td
                continue
            m = re.match(r'^(%t\d+) = zero (\w+)$', s)
            if m:
                t = m.group(2)
                tm = _tipo_mlir(t, structs, ln)
                if tm in ('i32', 'i1'):
                    val = '0' if tm == 'i32' else 'false'
                else:
                    val = '0.0'
                out.append('    %s = arith.constant %s : %s' % (m.group(1), val, tm))
                tipos[m.group(1)] = tm
                continue
            m = re.match(r'^(%t\d+)?\s*=?\s*call (\w+)\((.*)\)$', s)
            if m:
                dest, callee, args_txt = m.group(1), m.group(2), m.group(3)
                if callee not in firmas:
                    raise ErrorMLIR('llamada a funcion desconocida: %s' % callee, ln)
                fret, fparams = firmas[callee]
                args = [ref(a.strip()) for a in args_txt.split(',')] if args_txt.strip() else []
                if len(args) != len(fparams):
                    raise ErrorMLIR('aridad incorrecta en llamada a %s' % callee, ln)
                ats = ', '.join(tipo_de(a) for a in args)
                rtm = _tipo_mlir(fret, structs, ln)
                if dest:
                    tipos[dest] = rtm
                    out.append('    %s = func.call @%s(%s) : (%s) -> %s' % (
                        dest, callee, ', '.join(args), ats, rtm))
                else:
                    out.append('    func.call @%s(%s) : (%s) -> %s' % (
                        callee, ', '.join(args), ats, rtm))
                continue
            m = re.match(r'^ret (.+)$', s)
            if m:
                v = ref(m.group(1))
                if v == 'void':
                    out.append('    return')
                else:
                    out.append('    return %s : %s' % (v, tipo_de(v)))
                continue
            m = re.match(r'^jump \.(\w+)$', s)
            if m:
                out.append('    cf.br ^%s' % m.group(1))
                continue
            m = re.match(r'^brfalse (%t\d+), \.(\w+)$', s)
            if m:
                cond = ref(m.group(1))
                sig = next_label(idx)
                if not sig:
                    raise ErrorMLIR('brfalse sin bloque siguiente', ln)
                out.append('    cf.cond_br %s, ^%s, ^%s' % (cond, sig, m.group(2)))
                continue
            raise ErrorMLIR('instruccion no soportada por el emisor MLIR: %s' % s, ln)
        out.append('  }')
    out.append('}')
    return '\n'.join(out) + '\n'


def mlir_de_fuente(texto):
    from gen_parser import parsear
    from gen_tipos import analiza
    from gen_ir import a_ir
    from gen_ssa import a_ssa
    ast = parsear(texto)
    analiza(ast)
    ir = a_ir(ast)
    return mlir_de_ir(a_ssa(ir))


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print('uso: python gen_mlir.py archivo.gen | --ir archivo.ir')
        sys.exit(1)
    if sys.argv[1] == '--ir':
        texto = open(sys.argv[2], encoding='utf-8').read()
        print(mlir_de_ir(texto), end='')
    else:
        print(mlir_de_fuente(open(sys.argv[1], encoding='utf-8').read()), end='')
