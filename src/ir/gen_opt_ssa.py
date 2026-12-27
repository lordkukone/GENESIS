# -*- coding: utf-8 -*-
"""GENESIS - optimizador textual de IR SSA.

Pases seguros sobre la IR SSA propia (sin slots/load/store):
  - plegado de constantes i32/bool con division truncada hacia cero y sin
    plegar division por cero, INT_MIN / -1 ni overflow;
  - SCCP: propagacion de constantes a traves de phi y ramas, plegado de
    brfalse constante y eliminacion de bloques inalcanzables;
  - propagacion de alias y de phi triviales;
  - CSE/GVN sobre el arbol dominador;
  - eliminacion de codigo muerto puro (conserva efectos y getindex);
  - inlining de funciones pequenas de un solo bloque sin recursion.

No cambia la IR normal ni la salida de los backends; se ofrece como pase
opcional del pipeline (`gen_llvm_pipeline` y `gen_cli`). Verifica la IR
resultante con el verificador estricto SSA cuando se ejecuta `optimiza_ssa`.
"""
import math
import re
import struct

try:
    from gen_tipos_ir import I32_MIN, I32_MAX, cabe_i32, div_entera
    from gen_opt import (OPS_ARIT_PANICO as _OPS_ARIT_PANICO,
                         _funciones_descartables, _mapa_funciones_efectos)
except ImportError:  # ejecucion directa
    import os
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from gen_tipos_ir import I32_MIN, I32_MAX, cabe_i32, div_entera
    from gen_opt import (OPS_ARIT_PANICO as _OPS_ARIT_PANICO,
                         _funciones_descartables, _mapa_funciones_efectos)
from gen_pases_ssa import (sccp_ssa, propaga_constantes_ssa, cse_ssa,
                           resumen_ssa)

_RE_TEMP = re.compile(r'%t(\d+)')
_RE_CONST = re.compile(r'^\s*%t(\d+)\s*=\s*const\s+(-?\d+)\s*$')
_RE_BOOL = re.compile(r'^\s*%t(\d+)\s*=\s*boolconst\s+([01])\s*$')
_RE_BIN = re.compile(
    r'^\s*%t(\d+)\s*=\s*(\S+)\s+(-?\d+|%t\d+),\s*(-?\d+|%t\d+)\s*$')
_RE_UN = re.compile(r'^\s*%t(\d+)\s*=\s*(-|!|~)%t(\d+)\s*$')
_RE_ALIAS = re.compile(r'^\s*%t(\d+)\s*=\s*alias\s+(%[\w]+)\s*$')
_RE_PHI = re.compile(r'^\s*%t(\d+)\s*=\s*phi\s+\S+\s+(.+?)\s*$')
_RE_CONST_DEF = re.compile(
    r'^\s*%t(\d+)\s*=\s*(const|boolconst|fconst|dconst)\s+(.+?)\s*$')
_RE_FCONST = re.compile(
    r'^\s*%t(\d+)\s*=\s*(fconst|dconst)\s+(-?\d+\.\d+(?:[eE][+-]?\d+)?)\s*$')
_RE_FBIN = re.compile(
    r'^\s*%t(\d+)\s*=\s*([fd])(add|sub|mul|div)\s+([^,]+),\s*(.+?)\s*$')
_RE_FUN = re.compile(r'^\s*%t(\d+)\s*=\s*(fneg|dneg)\s+(.+?)\s*$')
_RE_FCMP = re.compile(
    r'^\s*%t(\d+)\s*=\s*([fd])cmp_(\w+)\s+([^,]+),\s*(.+?)\s*$')
_RE_CAST = re.compile(
    r'^\s*%t(\d+)\s*=\s*(sitofp_f32|sitofp_f64|fptosi_f32|fptosi_f64|fpext|fptrunc)\s+(.+?)\s*$')
_RE_FLOAT_LIT = re.compile(r'^-?\d+\.\d+(?:[eE][+-]?\d+)?$')
_RE_CALL = re.compile(r'^(\s*)(%t\d+)?\s*=?\s*call\s+(\w+)\((.*)\)\s*$')
_RE_CADENA = re.compile(r'"(?:\\.|[^"\\])*"')


def _sin_cadenas(texto):
    return _RE_CADENA.sub('""', texto)


def _sustituye_fuera_cadenas(texto, patron, repl):
    """Aplica re.sub solo al codigo, sin tocar literales de cadena IR."""
    partes = re.split(r'("(?:\\.|[^"\\])*")', texto)
    for i in range(0, len(partes), 2):
        partes[i] = re.sub(patron, repl, partes[i])
    return ''.join(partes)

_OPS_PURAS = {
    '+', '-', '*', '/', '%', '<<', '>>', '&', '|', '^', '&&', '||',
    '==', '!=', '<', '>', '<=', '>=', 'add', 'sub', 'mul', 'div', 'mod',
    'f+', 'f-', 'f*', 'f/', 'fcmp==', 'fcmp!=', 'fcmp<', 'fcmp>',
    'fcmp<=', 'fcmp>=', 'd+', 'd-', 'd*', 'd/', 'dcmp==', 'dcmp!=',
    'dcmp<', 'dcmp>', 'dcmp<=', 'dcmp>=', 'fconst', 'dconst', 'const',
    'boolconst', 'fneg', 'dneg', 'cast', 'cast_i32_f32', 'cast_i32_f64',
    'cast_f32_i32', 'cast_f64_i32', 'cast_f32_f64', 'cast_f64_f32',
    'sitofp_f32', 'sitofp_f64', 'fptosi_f32', 'fptosi_f64', 'fpext',
    'fptrunc', 'bitcast', 'zero', 'alias', 'phi', 'streq',
    'fadd', 'fsub', 'fmul', 'fdiv', 'dadd', 'dsub', 'dmul', 'ddiv',
    'fcmp_eq', 'fcmp_ne', 'fcmp_lt', 'fcmp_gt', 'fcmp_le', 'fcmp_ge',
    'dcmp_eq', 'dcmp_ne', 'dcmp_lt', 'dcmp_gt', 'dcmp_le', 'dcmp_ge',
}
_OPS_ARIT_PANICO_SSA = set(_OPS_ARIT_PANICO) | {
    'fadd', 'fsub', 'fmul', 'fdiv', 'dadd', 'dsub', 'dmul', 'ddiv',
    'fneg', 'dneg', 'f+', 'f-', 'f*', 'f/', 'd+', 'd-', 'd*', 'd/',
}


def _funciones_con_panico_aritmetico(efectos):
    """Funciones con panico aritmetico propio o por llamada directa."""
    if not isinstance(efectos, dict):
        return set(), set()
    funciones = efectos.get('funciones', efectos)
    if not isinstance(funciones, dict):
        return set(), set()
    memo = {}

    def tiene(nombre, pila):
        if nombre in memo:
            return memo[nombre]
        info = funciones.get(nombre)
        if not isinstance(info, dict):
            return False
        if info.get('panico_aritmetico'):
            memo[nombre] = True
            return True
        if nombre in pila:
            return False
        pila = pila | {nombre}
        for callee in info.get('llamadas') or ():
            if callee in funciones and tiene(callee, pila):
                memo[nombre] = True
                return True
        memo[nombre] = False
        return False

    return ({n for n in funciones if tiene(n, frozenset())}, set(funciones))


def _max_temp(texto):
    valores = [int(x) for x in _RE_TEMP.findall(_sin_cadenas(texto))]
    return max(valores) if valores else 0


def _eval_bin(op, a, b):
    if op in ('+', 'add'):
        r = a + b
    elif op in ('-', 'sub'):
        r = a - b
    elif op in ('*', 'mul'):
        r = a * b
    elif op in ('/', 'div'):
        if b == 0 or (a == I32_MIN and b == -1):
            return None
        r = div_entera(a, b)
    elif op in ('%', 'mod'):
        if b == 0 or (a == I32_MIN and b == -1):
            return None
        r = a - div_entera(a, b) * b
    elif op in ('<<', 'shl'):
        if not 0 <= b <= 31:
            return None
        r = a << b
    elif op in ('>>', 'ashr'):
        if not 0 <= b <= 31:
            return None
        r = a >> b
    elif op == '&':
        r = a & b
    elif op == '|':
        r = a | b
    elif op == '^':
        r = a ^ b
    elif op == '&&':
        return 1 if (a and b) else 0
    elif op == '||':
        return 1 if (a or b) else 0
    elif op == '==':
        return 1 if a == b else 0
    elif op == '!=':
        return 1 if a != b else 0
    elif op == '<':
        return 1 if a < b else 0
    elif op == '>':
        return 1 if a > b else 0
    elif op == '<=':
        return 1 if a <= b else 0
    elif op == '>=':
        return 1 if a >= b else 0
    else:
        return None
    return r if cabe_i32(r) else None


def _a_f32(valor):
    try:
        r = struct.unpack('<f', struct.pack('<f', valor))[0]
    except (OverflowError, struct.error):
        return None
    return r if math.isfinite(r) else None


def _formatea_flotante(valor, tipo):
    if not math.isfinite(valor):
        return None
    if valor == 0.0:
        return '-0.0' if math.copysign(1.0, valor) < 0 else '0.0'
    txt = ('%.9g' % valor) if tipo == 'f32' else repr(float(valor))
    if 'e' in txt or 'E' in txt:
        mant, exp = re.split('[eE]', txt, 1)
        if '.' not in mant:
            mant += '.0'
        txt = mant + 'e' + exp
    elif '.' not in txt:
        txt += '.0'
    return txt if _RE_FLOAT_LIT.match(txt) else None


def _flotante_ref(ref, tipo, flotantes):
    ref = ref.strip()
    if _RE_FLOAT_LIT.match(ref):
        v = float(ref)
        if tipo == 'f32':
            return _a_f32(v)
        return v if math.isfinite(v) else None
    info = flotantes.get(ref)
    if info and info[0] == tipo:
        return info[1]
    return None


def _eval_flotante_bin(op, a, b, tipo):
    try:
        if op == 'add':
            r = a + b
        elif op == 'sub':
            r = a - b
        elif op == 'mul':
            r = a * b
        elif op == 'div':
            if b == 0.0:
                return None
            r = a / b
        else:
            return None
    except (ZeroDivisionError, OverflowError):
        return None
    if tipo == 'f32':
        return _a_f32(r)
    return r if math.isfinite(r) else None


def pliega_ssa(texto):
    """Pliega constantes enteras, booleanas y flotantes en la IR SSA."""
    valores = {}
    es_bool = set()
    flotantes = {}
    lineas = texto.splitlines()
    salida = []
    cambios = 0

    def borra(t):
        valores.pop(t, None)
        es_bool.discard(t)
        flotantes.pop(t, None)

    def valor_entero(ref):
        ref = ref.strip()
        if re.match(r'^-?\d+$', ref):
            return int(ref)
        if ref in es_bool:
            return None
        return valores.get(ref)

    for l in lineas:
        s = l.strip()
        if s.startswith('fn ') or s == '}' or (s.endswith(':') and not s.startswith('.')):
            valores.clear()
            es_bool.clear()
            flotantes.clear()
            salida.append(l)
            continue
        m = _RE_CONST.match(l)
        if m:
            t = '%t' + m.group(1)
            borra(t)
            valores[t] = int(m.group(2))
            salida.append(l)
            continue
        m = _RE_BOOL.match(l)
        if m:
            t = '%t' + m.group(1)
            borra(t)
            valores[t] = int(m.group(2))
            es_bool.add(t)
            salida.append(l)
            continue
        m = _RE_FCONST.match(l)
        if m:
            t = '%t' + m.group(1)
            tipo = 'f32' if m.group(2) == 'fconst' else 'f64'
            v = float(m.group(3))
            if tipo == 'f32':
                v = _a_f32(v)
            elif not math.isfinite(v):
                v = None
            borra(t)
            if v is not None and math.isfinite(v):
                flotantes[t] = (tipo, v)
            salida.append(l)
            continue
        m = _RE_FUN.match(l)
        if m:
            t = '%t' + m.group(1)
            op, ref = m.group(2), m.group(3)
            tipo = 'f32' if op == 'fneg' else 'f64'
            v = _flotante_ref(ref, tipo, flotantes)
            borra(t)
            if v is not None:
                r = -v
                if tipo == 'f32':
                    r = _a_f32(r)
                txt = _formatea_flotante(r, tipo) if r is not None else None
                if txt is not None:
                    salida.append('    %s = %s %s' % (
                        t, 'fconst' if tipo == 'f32' else 'dconst', txt))
                    flotantes[t] = (tipo, r)
                    cambios += 1
                    continue
            salida.append(l)
            continue
        m = _RE_UN.match(l)
        if m:
            t, op, src = '%t' + m.group(1), m.group(2), '%t' + m.group(3)
            if src in valores:
                v = valores[src]
                if op == '-' and src not in es_bool and cabe_i32(-v):
                    linea = '    %s = const %d' % (t, -v)
                    res, bool_res = -v, False
                elif op == '!' and src in es_bool:
                    res = 0 if v else 1
                    linea = '    %s = boolconst %d' % (t, res)
                    bool_res = True
                elif op == '~' and src not in es_bool and cabe_i32(~v):
                    res = ~v
                    linea = '    %s = const %d' % (t, res)
                    bool_res = False
                else:
                    borra(t)
                    salida.append(l)
                    continue
                borra(t)
                salida.append(linea)
                valores[t] = res
                if bool_res:
                    es_bool.add(t)
                cambios += 1
            else:
                borra(t)
                salida.append(l)
            continue
        m = _RE_FBIN.match(l)
        if m:
            t = '%t' + m.group(1)
            pref, op, ta, tb = m.group(2), m.group(3), m.group(4), m.group(5)
            tipo = 'f32' if pref == 'f' else 'f64'
            va = _flotante_ref(ta, tipo, flotantes)
            vb = _flotante_ref(tb, tipo, flotantes)
            borra(t)
            if va is not None and vb is not None:
                r = _eval_flotante_bin(op, va, vb, tipo)
                txt = _formatea_flotante(r, tipo) if r is not None else None
                if txt is not None:
                    salida.append('    %s = %s %s' % (
                        t, 'fconst' if tipo == 'f32' else 'dconst', txt))
                    flotantes[t] = (tipo, r)
                    cambios += 1
                    continue
            salida.append(l)
            continue
        m = _RE_FCMP.match(l)
        if m:
            t = '%t' + m.group(1)
            pref, pred, ta, tb = m.group(2), m.group(3), m.group(4), m.group(5)
            tipo = 'f32' if pref == 'f' else 'f64'
            va = _flotante_ref(ta, tipo, flotantes)
            vb = _flotante_ref(tb, tipo, flotantes)
            borra(t)
            if va is not None and vb is not None and pred in (
                    'eq', 'ne', 'lt', 'gt', 'le', 'ge'):
                if pred == 'eq':
                    r = va == vb
                elif pred == 'ne':
                    r = va != vb
                elif pred == 'lt':
                    r = va < vb
                elif pred == 'gt':
                    r = va > vb
                elif pred == 'le':
                    r = va <= vb
                else:
                    r = va >= vb
                salida.append('    %s = boolconst %d' % (t, 1 if r else 0))
                valores[t] = 1 if r else 0
                es_bool.add(t)
                cambios += 1
                continue
            salida.append(l)
            continue
        m = _RE_CAST.match(l)
        if m:
            t = '%t' + m.group(1)
            op, ref = m.group(2), m.group(3)
            borra(t)
            if op in ('sitofp_f32', 'sitofp_f64'):
                v = valor_entero(ref)
                if v is not None:
                    tipo = 'f32' if op == 'sitofp_f32' else 'f64'
                    r = _a_f32(float(v)) if tipo == 'f32' else float(v)
                    txt = _formatea_flotante(r, tipo) if r is not None else None
                    if txt is not None:
                        salida.append('    %s = %s %s' % (
                            t, 'fconst' if tipo == 'f32' else 'dconst', txt))
                        flotantes[t] = (tipo, r)
                        cambios += 1
                        continue
            elif op in ('fptosi_f32', 'fptosi_f64'):
                tipo = 'f32' if op == 'fptosi_f32' else 'f64'
                v = _flotante_ref(ref, tipo, flotantes)
                if v is not None and -2147483648.0 <= v <= 2147483647.0:
                    r = int(v)
                    if cabe_i32(r):
                        salida.append('    %s = const %d' % (t, r))
                        valores[t] = r
                        cambios += 1
                        continue
            elif op == 'fpext':
                v = _flotante_ref(ref, 'f32', flotantes)
                txt = _formatea_flotante(v, 'f64') if v is not None else None
                if txt is not None:
                    salida.append('    %s = dconst %s' % (t, txt))
                    flotantes[t] = ('f64', v)
                    cambios += 1
                    continue
            elif op == 'fptrunc':
                v = _flotante_ref(ref, 'f64', flotantes)
                r = _a_f32(v) if v is not None else None
                txt = _formatea_flotante(r, 'f32') if r is not None else None
                if txt is not None:
                    salida.append('    %s = fconst %s' % (t, txt))
                    flotantes[t] = ('f32', r)
                    cambios += 1
                    continue
            salida.append(l)
            continue
        m = _RE_BIN.match(l)
        if m:
            t, op, ta, tb = '%t' + m.group(1), m.group(2), m.group(3), m.group(4)
            if op in ('&&', '||'):
                if ta in es_bool and tb in es_bool:
                    a, b = valores.get(ta), valores.get(tb)
                else:
                    a = b = None
            else:
                a, b = valor_entero(ta), valor_entero(tb)
            borra(t)
            if a is not None and b is not None:
                r = _eval_bin(op, a, b)
                if r is not None:
                    if op in ('==', '!=', '<', '>', '<=', '>=', '&&', '||'):
                        salida.append('    %s = boolconst %d' % (t, 1 if r else 0))
                        es_bool.add(t)
                    else:
                        salida.append('    %s = const %d' % (t, r))
                    valores[t] = r
                    cambios += 1
                    continue
            salida.append(l)
            continue
        # cualquier otra definicion invalida el conocimiento previo del destino
        mt = re.match(r'\s*(%t\d+)\s*=', l)
        if mt:
            borra(mt.group(1))
        salida.append(l)
    return '\n'.join(salida), cambios


def _clave_constante(op, valor):
    valor = valor.strip()
    if op in ('const', 'boolconst'):
        try:
            return (op, int(valor))
        except ValueError:
            return (op, valor)
    try:
        if op == 'fconst':
            return (op, struct.pack('<f', float(valor)))
        return (op, struct.pack('<d', float(valor)))
    except (ValueError, OverflowError):
        return (op, valor)


def propaga_alias_ssa(texto):
    """Propaga copias SSA: alias encadenados y `phi` con valores iguales.

    Sustituye `%t = alias %u`, colapsa `phi` cuyos predecesores aportan el
    mismo valor resuelto o constantes equivalentes en temporales distintos, y
    elimina las definiciones de copia. Tambien actualiza las lineas
    `firma_fn tN:` cuando el temporal era una copia.
    """
    lineas = texto.splitlines()
    salida = []
    cambios = 0
    i = 0
    while i < len(lineas):
        l = lineas[i]
        if not l.strip().startswith('fn '):
            salida.append(l)
            i += 1
            continue
        fin = i
        while fin < len(lineas) and lineas[fin].strip() != '}':
            fin += 1
        bloque = lineas[i:fin + 1]
        alias = {}
        constantes = {}
        eliminadas = set()
        for idx, bl in enumerate(bloque[1:-1], 1):
            mc = _RE_CONST_DEF.match(bl)
            if mc:
                dest = '%t' + mc.group(1)
                op, valor = mc.group(2), mc.group(3).strip()
                constantes[dest] = (
                    _clave_constante(op, valor), '%s %s' % (op, valor))
            m = _RE_ALIAS.match(bl)
            if m:
                dest, origen = '%t' + m.group(1), m.group(2)
                if dest != origen:
                    alias[dest] = origen
                    eliminadas.add(idx)

        def resuelve(nombre):
            vistos = set()
            while nombre in alias and nombre not in vistos:
                vistos.add(nombre)
                nombre = alias[nombre]
            return nombre

        cambio_phi = True
        while cambio_phi:
            cambio_phi = False
            for idx, bl in enumerate(bloque[1:-1], 1):
                if idx in eliminadas:
                    continue
                mp = _RE_PHI.match(bl)
                if not mp:
                    continue
                dest = '%t' + mp.group(1)
                entradas = []
                for par in mp.group(2).split(','):
                    if ':' not in par:
                        entradas = None
                        break
                    _, valor = par.split(':', 1)
                    valor = valor.strip()
                    if not valor:
                        entradas = None
                        break
                    entradas.append(resuelve(valor))
                if entradas and len(set(entradas)) == 1:
                    valor = entradas[0]
                    if valor != dest:
                        alias[dest] = valor
                        eliminadas.add(idx)
                        cambio_phi = True
                elif entradas:
                    claves = []
                    for valor in entradas:
                        info = constantes.get(valor)
                        if info is None:
                            break
                        claves.append(info[0])
                    if len(claves) == len(entradas) and len(set(claves)) == 1:
                        sangria = bl[:len(bl) - len(bl.lstrip())]
                        texto = constantes[entradas[0]][1]
                        bloque[idx] = '%s%s = %s' % (sangria, dest, texto)
                        constantes[dest] = (claves[0], texto)
                        cambios += 1
                        cambio_phi = True

        vistas_firma = set()
        salida.append(bloque[0])
        for idx, bl in enumerate(bloque[1:-1], 1):
            if idx in eliminadas:
                cambios += 1
                continue
            mf = re.match(r'^(\s*)firma_fn (\w+):(.*)$', bl)
            if mf:
                clave = '%' + mf.group(2)
                nombre = (resuelve(clave).lstrip('%') if clave in alias
                          else mf.group(2))
                if nombre in vistas_firma:
                    continue
                vistas_firma.add(nombre)
                salida.append('%sfirma_fn %s:%s' % (mf.group(1), nombre, mf.group(3)))
                continue
            if alias:
                def repl(mm):
                    return resuelve(mm.group(0))
                bl = _sustituye_fuera_cadenas(bl, r'%t\d+', repl)
            salida.append(bl)
        if fin < len(lineas):
            salida.append(lineas[fin])
        i = fin + 1
    return '\n'.join(salida), cambios


def elimina_muertos_ssa(texto, funciones_puras=None, efectos=None):
    """Elimina definiciones %tN puras que nadie usa hasta punto fijo.

    Incluye `phi`, `alias`, constantes, conversiones y operaciones puras; conserva
    efectos y llamadas no descartables. Con `efectos` (resultado de
    `analiza_efectos`) tambien retira llamadas directas no usadas a funciones
    descartables y conserva las operaciones aritmeticas que pueden lanzar panico
    en funciones con `panico_aritmetico` propio o por llamada directa. Los
    temporales se analizan por funcion y la DCE itera hasta que no quedan
    definiciones muertas en cadena.
    """
    efectos_info = None
    con_panico = set()
    conocidas = set()
    if efectos is not None:
        efectos_info = _mapa_funciones_efectos(efectos) or {}
        con_panico, conocidas = _funciones_con_panico_aritmetico(efectos)
        if funciones_puras is None:
            funciones_puras = _funciones_descartables(efectos)
    lineas = texto.splitlines()
    salida = []
    cambios = 0
    i = 0
    while i < len(lineas):
        l = lineas[i]
        s = l.strip()
        if not s.startswith('fn '):
            salida.append(l)
            i += 1
            continue
        mf = re.match(r'fn\s+(\w+)\(', s)
        actual_fn = mf.group(1) if mf else None
        j = i + 1
        cuerpo = []
        while j < len(lineas) and lineas[j].strip() != '}':
            cuerpo.append(lineas[j])
            j += 1
        eliminados = set()
        while True:
            usados = set()
            for bl in cuerpo:
                sb = bl.strip()
                mt = re.match(r'%t\d+\s*=\s*(.*)', sb)
                resto = _sin_cadenas(mt.group(1) if mt else sb)
                usados.update('%t' + t for t in _RE_TEMP.findall(resto))
            a_quitar = set()
            for idx, bl in enumerate(cuerpo):
                sb = bl.strip()
                m = re.match(r'(%t\d+)\s*=\s*(\S+)(.*)$', sb)
                if m:
                    dest = m.group(1)
                    if dest in usados:
                        continue
                    op = m.group(2)
                    op_base = (op[0] if op[:1] in ('-', '!', '~') and len(op) > 1
                               else op)
                    if op_base in _OPS_PURAS:
                        conserva = (efectos_info is not None
                                    and op_base in _OPS_ARIT_PANICO_SSA
                                    and (actual_fn not in conocidas
                                         or actual_fn in con_panico))
                        if not conserva:
                            a_quitar.add(idx)
                            eliminados.add(dest)
                    elif op_base == 'call':
                        mc = re.match(r'%t\d+\s*=\s*call\s+(\w+)\(', sb)
                        if (mc and funciones_puras
                                and mc.group(1) in funciones_puras):
                            a_quitar.add(idx)
                            eliminados.add(dest)
                    continue
                mc = re.match(r'call\s+(\w+)\(', sb)
                if mc and funciones_puras and mc.group(1) in funciones_puras:
                    a_quitar.add(idx)
            if not a_quitar:
                break
            cambios += len(a_quitar)
            cuerpo = [bl for idx, bl in enumerate(cuerpo)
                      if idx not in a_quitar]
        cuerpo_limpio = []
        for bl in cuerpo:
            sb = bl.strip()
            mfirma = re.match(r'firma_fn\s+(\w+):', sb)
            if mfirma and ('%' + mfirma.group(1)) in eliminados:
                cambios += 1
                continue
            cuerpo_limpio.append(bl)
        salida.append(l)
        salida.extend(cuerpo_limpio)
        if j < len(lineas):
            salida.append(lineas[j])
        i = j + 1
    return '\n'.join(salida), cambios


def _parte_funciones(texto):
    """Divide el texto en cabecera (tipos/declaraciones) y funciones."""
    lineas = texto.splitlines()
    cabecera = []
    funciones = []
    actual = None
    for l in lineas:
        s = l.strip()
        if actual is None:
            if s.startswith('fn '):
                actual = {'cabecera': l, 'cuerpo': []}
            else:
                cabecera.append(l)
            continue
        if s == '}':
            funciones.append(actual)
            actual = None
        else:
            actual['cuerpo'].append(l)
    if actual is not None:
        funciones.append(actual)
    return cabecera, funciones


def _firma_fn(cabecera):
    """Devuelve (retorno, params) de una cabecera `fn n(a: t, ...) -> r {`."""
    m = re.match(r'\s*fn\s+(\w+)\((.*?)\)\s*->\s*([^\s{]+)\s*\{', cabecera)
    if not m:
        return None
    params = []
    if m.group(2).strip():
        for p in m.group(2).split(','):
            pn, pt = p.split(':', 1)
            params.append((pn.strip(), pt.strip()))
    return m.group(1), m.group(3).strip(), params


def inline_ssa(texto, max_instr=24):
    """Inlines funciones de un solo bloque y sin recursion en llamadas directas."""
    cabecera, funciones = _parte_funciones(texto)
    info = {}
    for f in funciones:
        firma = _firma_fn(f['cabecera'])
        if firma:
            info[firma[0]] = firma
    fragiles = set()
    for f in funciones:
        nombre = _firma_fn(f['cabecera'])[0]
        if nombre == 'main' or any(l.strip().endswith(':') for l in f['cuerpo']):
            fragiles.add(nombre)
            continue
        if any(re.match(r'\s*slot\b', l) for l in f['cuerpo']):
            fragiles.add(nombre)
            continue
        rets = [l for l in f['cuerpo'] if l.strip().startswith('ret')]
        if len(rets) != 1:
            fragiles.add(nombre)
        cuerpo_no_vacio = [l.strip() for l in f['cuerpo'] if l.strip()]
        if not cuerpo_no_vacio or not cuerpo_no_vacio[-1].startswith('ret '):
            fragiles.add(nombre)
        if any('phi ' in l for l in f['cuerpo']):
            fragiles.add(nombre)
    # recursividad directa o mutua
    llamadas = {}
    for f in funciones:
        nombre = _firma_fn(f['cabecera'])[0]
        llamadas[nombre] = set(re.findall(r'\bcall\s+(\w+)\(', '\n'.join(f['cuerpo'])))

    def recursiva(n, pila):
        if n in pila:
            return True
        for c in llamadas.get(n, ()):
            if c in llamadas and recursiva(c, pila | {n}):
                return True
        return False

    inlinables = {}
    for f in funciones:
        nombre = _firma_fn(f['cabecera'])[0]
        if nombre in fragiles or recursiva(nombre, frozenset()):
            continue
        cuerpo = [l.strip() for l in f['cuerpo'] if l.strip()]
        if len(cuerpo) > max_instr:
            continue
        if any(not re.match(r'^%t\d+\s*=\s*\S+', l)
               and not l.startswith('ret ') for l in cuerpo):
            continue
        inlinables[nombre] = (f, info[nombre], cuerpo)
    if not inlinables:
        return texto, 0

    contador = _max_temp(texto) + 1
    cambios = 0

    def renombra_cuerpo(cuerpo, mapa_params, indent):
        nonlocal contador
        texto_c = '\n'.join(cuerpo)
        mapa_t = {}
        params_ref = {'%' + p for p in mapa_params}
        def repl(m):
            nonlocal contador
            orig = m.group(0)
            if orig in params_ref:
                return orig
            if orig not in mapa_t:
                mapa_t[orig] = '%%t%d' % contador
                contador += 1
            return mapa_t[orig]
        texto_c = _sustituye_fuera_cadenas(texto_c, r'%t\d+', repl)
        for p, arg in mapa_params.items():
            texto_c = _sustituye_fuera_cadenas(
                texto_c, r'%' + re.escape(p) + r'\b', lambda _m, a=arg: a)
        return [indent + l.strip() for l in texto_c.splitlines()]

    # expande iterativamente las llamadas dentro de cada funcion
    nuevas = []
    for f in funciones:
        nombre = _firma_fn(f['cabecera'])[0]
        cuerpo = f['cuerpo']
        for _ in range(16):
            salida = []
            local_cambios = 0
            for l in cuerpo:
                m = _RE_CALL.match(l)
                if not m:
                    salida.append(l)
                    continue
                indent, dest, callee, args_txt = m.group(1), m.group(2), m.group(3), m.group(4)
                if callee not in inlinables or callee == nombre:
                    salida.append(l)
                    continue
                f_in, firma, cuerpo_in = inlinables[callee]
                _, ret, params = firma
                args = [a.strip() for a in args_txt.split(',')] if args_txt.strip() else []
                if len(args) != len(params):
                    salida.append(l)
                    continue
                mapa = {params[i][0]: args[i] for i in range(len(params))}
                copia = renombra_cuerpo(cuerpo_in, mapa, indent)
                if not copia:
                    salida.append(l)
                    continue
                ret_linea = copia[-1].strip()
                if not ret_linea.startswith('ret'):
                    salida.append(l)
                    continue
                mret = re.match(r'ret\s+(%\w+)\s*$', ret_linea)
                mretc = re.match(r'ret\s+(-?\d+)\s*$', ret_linea)
                mbool = re.match(r'ret\s+(true|false)\s*$', ret_linea)
                mflt = re.match(
                    r'ret\s+(-?\d+\.\d+(?:[eE][+-]?\d+)?)\s*$', ret_linea)
                mstr = re.match(r'ret\s+("(?:\\.|[^"\\])*")\s*$', ret_linea)
                if dest is None and ret_linea != 'ret void':
                    salida.append(l)
                    continue
                if dest is not None and ret == 'void':
                    salida.append(l)
                    continue
                if ret_linea == 'ret void':
                    if ret != 'void':
                        salida.append(l)
                        continue
                    salida.extend(copia[:-1])
                elif dest is not None and mret:
                    salida.extend(copia[:-1])
                    salida.append('%s%s = alias %s' % (indent, dest, mret.group(1)))
                elif dest is not None and mretc:
                    salida.extend(copia[:-1])
                    salida.append('%s%s = const %s' % (indent, dest, mretc.group(1)))
                elif dest is not None and mbool:
                    salida.extend(copia[:-1])
                    salida.append('%s%s = boolconst %d' % (
                        indent, dest, 1 if mbool.group(1) == 'true' else 0))
                elif dest is not None and mflt and ret in ('f32', 'f64'):
                    salida.extend(copia[:-1])
                    salida.append('%s%s = %s %s' % (
                        indent, dest, 'fconst' if ret == 'f32' else 'dconst',
                        mflt.group(1)))
                elif dest is not None and mstr:
                    salida.extend(copia[:-1])
                    salida.append('%s%s = const %s' % (indent, dest, mstr.group(1)))
                else:
                    salida.append(l)
                    continue
                local_cambios += 1
                cambios += 1
            cuerpo = salida
            if not local_cambios:
                break
        nuevas.append({'cabecera': f['cabecera'], 'cuerpo': cuerpo})
    lineas = list(cabecera)
    for f in nuevas:
        lineas.append(f['cabecera'])
        lineas.extend(f['cuerpo'])
        lineas.append('}')
        lineas.append('')
    return '\n'.join(lineas).rstrip() + '\n', cambios


def aplica_egraph_ssa(texto):
    """Usa el mini e-graph para simplificar x+0, x*1, x*0 y x-0 en IR SSA."""
    try:
        import mini_egraph
    except ImportError:
        return texto, 0

    def alias_o_const(dest, ref):
        if re.match(r'^%[\w]+$', ref):
            return '    %s = alias %s' % (dest, ref)
        return '    %s = const %s' % (dest, ref)

    valores = {}
    salida = []
    cambios = 0
    for l in texto.splitlines():
        s = l.strip()
        if s.startswith('fn ') or s == '}' or s.endswith(':'):
            valores.clear()
            salida.append(l)
            continue
        m = re.match(r'^(%t\d+) = const (-?\d+)$', s)
        if m:
            valores[m.group(1)] = int(m.group(2))
            salida.append(l)
            continue
        m = re.match(r'^(%t\d+) = (\+|\*|-) (-?\d+|%[\w]+), (-?\d+|%[\w]+)$', s)
        if m:
            d, op, a, b = m.group(1), m.group(2), m.group(3), m.group(4)
            va = int(a) if re.match(r'^-?\d+$', a) else valores.get(a)
            vb = int(b) if re.match(r'^-?\d+$', b) else valores.get(b)
            op_eg = {'+': '+', '*': '*', '-': '-'}.get(op)
            if op_eg:
                # FIX: solo se simplifica si el operando ES una constante CONOCIDA.
                # (antes: operandos desconocidos/phi se sustituian por 0 -> x+phi => x)
                if op == '+' and vb is not None and vb == 0:
                    salida.append(alias_o_const(d, a))
                    cambios += 1
                    continue
                if op == '+' and va is not None and va == 0:
                    salida.append(alias_o_const(d, b))
                    cambios += 1
                    continue
                if op == '*' and ((vb is not None and vb == 0) or (va is not None and va == 0)):
                    salida.append('    %s = const 0' % d)
                    cambios += 1
                    continue
                if op == '*' and vb is not None and vb == 1:
                    salida.append(alias_o_const(d, a))
                    cambios += 1
                    continue
                if op == '*' and va is not None and va == 1:
                    salida.append(alias_o_const(d, b))
                    cambios += 1
                    continue
                if op == '-' and vb is not None and vb == 0:
                    salida.append(alias_o_const(d, a))
                    cambios += 1
                    continue
        salida.append(l)
    return '\n'.join(salida), cambios


def optimiza_ssa(texto, efectos=None, inline=True, max_vueltas=6, usar_ia=True,
                 pruebas_internas=False):
    """Aplica plegado, SCCP, alias, CSE, IA verificada, e-graph, inlining y DCE.

    Con `efectos` la DCE usa pureza/escrituras/panico aritmetico y se verifica
    al final que la SSA conserva los efectos esperados (IR108/IR109 si no).
    """
    from gen_ia_loop import aplica_ia_ssa
    funciones_puras = (_funciones_descartables(efectos)
                       if isinstance(efectos, dict) else None)
    actual = texto
    total = 0
    for _ in range(max_vueltas):
        cambios = 0
        actual, c = pliega_ssa(actual)
        cambios += c
        actual, c = sccp_ssa(actual)
        cambios += c
        actual, c = propaga_alias_ssa(actual)
        cambios += c
        actual, c = cse_ssa(actual)
        cambios += c
        actual, c = propaga_alias_ssa(actual)
        cambios += c
        if usar_ia:
            actual, c = aplica_ia_ssa(actual)
            cambios += c
        actual, c = aplica_egraph_ssa(actual)
        cambios += c
        if inline:
            actual, c = inline_ssa(actual)
            cambios += c
        actual, c = elimina_muertos_ssa(actual, funciones_puras, efectos=efectos)
        cambios += c
        total += cambios
        if not cambios:
            break
    if total:
        actual = '; opt-ssa: %d cambios\n' % total + actual
    if isinstance(efectos, dict):
        from gen_verificador import exige_ir_valida
        exige_ir_valida(actual, exigir_ssa=True, efectos=efectos,
                        pruebas_internas=pruebas_internas)
    return actual
