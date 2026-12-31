# -*- coding: utf-8 -*-
"""GENESIS - pase de optimizacion de la IR (primer paso hacia SSA).
Regla segura 1: un slot de parametro que solo recibe UN store inicial y nunca mas
se reescribe -> sus loads se sustituyen por el parametro y se elimina el slot.

La DCE acepta opcionalmente el resultado de `gen_efectos.analiza_efectos`:
con esa informacion puede retirar llamadas directas no usadas a funciones puras,
sin escrituras y sin panico aritmetico potencial. Sin efectos mantiene el
comportamiento conservador historico.

Entrada/salida: texto de la IR.
"""
import re

from gen_tipos_ir import (  # noqa: E402
    I32_MIN, I32_MAX, TIPOS_ESCALARES, cabe_i32 as _cabe_i32,
    div_entera as _div_entera)


def pliega_constantes(lineas):
    """Pliega operaciones enteras con operandos constantes.

    Acepta la IR actual (`+ - * / %` y temporales `const`) y los alias
    historicos `add/sub/mul/div`. La division y el resto truncan hacia cero;
    no pliega division por cero, INT_MIN / -1 ni resultados fuera de i32.
    """
    valores = {}
    salida = []
    cambios = 0
    for l in lineas:
        s = l.strip()
        if s.startswith('fn ') or s == '}' or s.endswith(':'):
            valores.clear()
            salida.append(l)
            continue
        m = re.match(r'\s*(%t\d+)\s*=\s*const\s+(-?\d+)\s*$', l)
        if m:
            v = int(m.group(2))
            if _cabe_i32(v):
                valores[m.group(1)] = v
            salida.append(l)
            continue
        m = re.match(r'\s*(%t\d+)\s*=\s*-\s*(%t\d+)\s*$', l)
        if m:
            v = valores.get(m.group(2))
            if v is not None and _cabe_i32(-v):
                valores[m.group(1)] = -v
                salida.append('    %s = const %d' % (m.group(1), -v))
                cambios += 1
            else:
                salida.append(l)
            continue
        m = re.match(r'\s*(%t\d+)\s*=\s*(\S+)\s+(-?\d+|%t\d+)\s*,\s*(-?\d+|%t\d+)\s*$', l)
        if m:
            destino, op, ta, tb = m.groups()
            a = int(ta) if re.match(r'^-?\d+$', ta) else valores.get(ta)
            b = int(tb) if re.match(r'^-?\d+$', tb) else valores.get(tb)
            res = None
            if a is not None and b is not None:
                if op in ('+', 'add'):
                    res = a + b
                elif op in ('-', 'sub'):
                    res = a - b
                elif op in ('*', 'mul'):
                    res = a * b
                elif op in ('/', 'div') and b != 0 and not (a == I32_MIN and b == -1):
                    res = _div_entera(a, b)
                elif op in ('%', 'mod') and b != 0 and not (a == I32_MIN and b == -1):
                    res = a - _div_entera(a, b) * b
            if res is not None and _cabe_i32(res):
                valores[destino] = res
                salida.append('    %s = const %d' % (destino, res))
                cambios += 1
                continue
        salida.append(l)
    return salida, cambios


OPS_ARIT_PANICO = {
    '+', '-', '*', '/', '%', '<<', '>>', 'add', 'sub', 'mul', 'div', 'mod',
    'shl', 'ashr', 'cast', 'cast_i32_f32', 'cast_i32_f64', 'cast_f32_i32',
    'cast_f64_i32', 'cast_f32_f64', 'cast_f64_f32', 'sitofp_f32',
    'sitofp_f64', 'fptosi_f32', 'fptosi_f64', 'fpext', 'fptrunc', 'bitcast',
}


def _mapa_funciones_efectos(efectos):
    if not isinstance(efectos, dict):
        return None
    funciones = efectos.get('funciones', efectos)
    return funciones if isinstance(funciones, dict) else None


def _funciones_descartables(efectos):
    """Funciones cuyas llamadas directas sin resultado se pueden eliminar.

    Acepta el resultado de `gen_efectos.analiza_efectos` o su mapa
    `funciones`. Exige pureza, ausencia de escrituras y de panico aritmetico
    potencial, y que las llamadas directas encadenadas tampoco tengan efectos.
    Las funciones recursivas, las que pueden fallar por indice y las que
    contienen un `while` (pueden no terminar) se conservan por seguridad.
    """
    funciones = _mapa_funciones_efectos(efectos)
    if not funciones:
        return set()
    con_while = {n for n, info in funciones.items()
                 if isinstance(info, dict) and info.get('bucle_while')}
    if isinstance(efectos, dict):
        bucles = efectos.get('bucles')
        if isinstance(bucles, list):
            con_while.update(b.get('funcion') for b in bucles
                             if isinstance(b, dict) and b.get('tipo') == 'while')
    memo = {}

    def segura(nombre, pila):
        if nombre in memo:
            return memo[nombre]
        info = funciones.get(nombre)
        if not isinstance(info, dict):
            return False
        if (not info.get('pura') or info.get('escrituras')
                or info.get('panico_aritmetico') or info.get('panico_indice')
                or info.get('io') or info.get('entorno') or info.get('panico')
                or info.get('gpu') or info.get('llamada_indirecta')
                or nombre in con_while):
            return False
        if nombre in pila:
            return False
        pila = pila | {nombre}
        for c in info.get('llamadas') or ():
            if c in ('println', 'lee', 'argv', 'argv_str'):
                return False
            if not segura(c, pila):
                return False
        memo[nombre] = True
        return True

    return {nombre for nombre in funciones if segura(nombre, frozenset())}


def elimina_muertos(lineas, efectos=None):
    """Quita definiciones %tN que nadie usa y que no tienen efectos.

    Sin `efectos` conserva todas las llamadas como antes. Con el resultado de
    `analiza_efectos` puede quitar llamadas directas no usadas a funciones
    puras, sin escrituras y sin panico aritmetico potencial; ademas conserva
    las operaciones aritmeticas que pueden lanzar panico en funciones con
    `panico_aritmetico`.
    """
    usados = set()
    declaradas = set()
    for l in lineas:
        s = l.strip()
        mf = re.match(r'fn (\w+)\(', s)
        if mf:
            declaradas.add(mf.group(1))
        m = re.match(r'%t\d+\s*=\s*(.*)', s)
        for u in re.findall(r'%t\d+', m.group(1) if m else s):
            usados.add(u)
    ops_con_efectos = ('call', 'println', 'printf', 'lee', 'getindex',
                       'setfield', 'setindex', 'phi', 'alloc')
    descartables = _funciones_descartables(efectos) & declaradas
    funciones_ef = _mapa_funciones_efectos(efectos) if efectos is not None else None
    salida = []
    cambios = 0
    actual_fn = None
    for l in lineas:
        s = l.strip()
        mf = re.match(r'fn (\w+)\(', s)
        if mf:
            actual_fn = mf.group(1)
        elif s == '}':
            actual_fn = None
        m = re.match(r'(%t\d+) = (\S+)', s)
        if m and m.group(1) not in usados:
            op = m.group(2)
            if op not in ops_con_efectos:
                op_arit = op
                if op.startswith('-') and len(op) > 1:
                    op_arit = '-'
                if funciones_ef is not None and op_arit in OPS_ARIT_PANICO:
                    info = funciones_ef.get(actual_fn)
                    if not isinstance(info, dict) or info.get('panico_aritmetico'):
                        salida.append(l)
                        continue
                cambios += 1
                continue
            if m.group(2) == 'call':
                mc = re.match(r'%t\d+ = call (\w+)\(', s)
                if mc and mc.group(1) in descartables:
                    cambios += 1
                    continue
        mb = re.match(r'call (\w+)\(', s)
        if mb and mb.group(1) in descartables:
            cambios += 1
            continue
        salida.append(l)
    return salida, cambios


def propaga_copias(lineas):
    """store %x, %v ... %t = load %x  ->  %t = alias %v.

    Es conservador: olvida el ultimo valor en etiquetas, cambios de funcion y
    terminadores de bloque; no propaga a traves de control de flujo.
    """
    ultimo = {}
    slots_fn = set()
    tipos_slot = {}
    salida = []
    cambios = 0
    for l in lineas:
        s = l.strip()
        if s.startswith('fn ') or s == '}':
            ultimo.clear()
            slots_fn.clear()
            tipos_slot.clear()
        elif (s.endswith(':')
                or re.match(r'^(call |jump |brfalse |ret\b|panic |assert |%t\d+ = call )', s)):
            ultimo.clear()
        m = re.match(r'slot fn %(\w+)', s)
        if m:
            slots_fn.add(m.group(1))
        m = re.match(r'slot (\w+) %(\w+)', s)
        if m:
            tipos_slot[m.group(2)] = m.group(1)
        m = re.match(r'store %(\w+), (.+)', s)
        if m:
            ultimo[m.group(1)] = m.group(2).strip()
        m = re.match(r'(%t\d+) = load %(\w+)', s)
        # los temporales fn y los structs/arrays no se copian como alias simples;
        # si no hay declaracion de slot visible (fragmentos sueltos), se conserva
        # el comportamiento historico para slots escalares.
        tipo_s = tipos_slot.get(m.group(2)) if m else None
        if (m and m.group(2) in ultimo and m.group(2) not in slots_fn
                and (tipo_s is None or tipo_s in TIPOS_ESCALARES)):
            salida.append('    %s = alias %s' % (m.group(1), ultimo[m.group(2)]))
            cambios += 1
            continue
        salida.append(l)
    return salida, cambios


def optimiza(ir_texto, efectos=None):
    """Optimiza la IR; `efectos` es el resultado opcional de analiza_efectos."""
    lineas = ir_texto.splitlines()
    salida = []
    i = 0
    cambios = 0
    cabecera_fn = ''
    while i < len(lineas):
        l = lineas[i]
        if l.strip().startswith('fn '):
            cabecera_fn = l.strip()
        m = re.match(r'\s*slot (\w+) %p_(\w+)\s*$', l)
        if m and i + 1 < len(lineas):
            tipo, nombre = m.group(1), m.group(2)
            siguiente = lineas[i + 1]
            ms = re.match(r'\s*store %%p_%s, %%(\w+)\s*$' % re.escape(nombre), siguiente)
            es_param = re.search(r'(?:\(|,)\s*%s\s*:' % re.escape(nombre), cabecera_fn)
            if ms and es_param and ms.group(1) == nombre and tipo in TIPOS_ESCALARES:
                origen = ms.group(1)
                # solo miramos hasta el final de la funcion
                resto = lineas[i + 2:]
                fin = len(resto)
                for j, r in enumerate(resto):
                    if r.strip() == '}':
                        fin = j
                        break
                cuerpo = resto[:fin]
                patron_p = re.compile(r'%%p_%s\b' % re.escape(nombre))
                permitido = re.compile(r'^\s*%%t\d+ = load %%p_%s\s*$' % re.escape(nombre))
                reescrito = any(re.match(r'\s*store %%p_%s,' % re.escape(nombre), r) for r in cuerpo)
                # cualquier otro uso directo del slot impediria promocionarlo
                otro_uso = any(patron_p.search(r) and not permitido.match(r) for r in cuerpo)
                if not reescrito and not otro_uso:
                    salida.append('    ; SSA: %s (param) -> %%%s' % (nombre, origen))
                    for r in cuerpo:
                        if re.match(r'\s*firma_fn p_%s:' % re.escape(nombre), r):
                            continue
                        r = re.sub(r'load %%p_%s\b' % re.escape(nombre), 'alias %' + origen, r)
                        salida.append(r)
                    i += 2 + fin
                    cambios += 1
                    continue
        salida.append(l)
        i += 1
    if cambios:
        salida.insert(0, '; pase de optimizacion aplicado: %d promociones' % cambios)
    # cadena de optimizaciones
    lineas2, c1 = pliega_constantes(salida)
    lineas3, c2 = propaga_copias(lineas2)
    lineas4, c3 = elimina_muertos(lineas3, efectos=efectos)
    if c1 or c2 or c3:
        lineas4.insert(0, '; opt: %d plegados · %d copias · %d muertos' % (c1, c2, c3))
    return '\n'.join(lineas4)


if __name__ == '__main__':
    import sys
    texto = sys.stdin.read()
    sys.stdout.write(optimiza(texto))
