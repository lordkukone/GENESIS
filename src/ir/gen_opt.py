# -*- coding: utf-8 -*-
"""GENESIS - pase de optimizacion de la IR (primer paso hacia SSA).
Regla segura 1: un slot de parametro que solo recibe UN store inicial y nunca mas
se reescribe -> sus loads se sustituyen por el parametro y se elimina el slot.

Entrada/salida: texto de la IR.
"""
import re


I32_MIN = -2147483648
I32_MAX = 2147483647


def _cabe_i32(v):
    return I32_MIN <= v <= I32_MAX


def _div_entera(a, b):
    """Division truncada hacia cero, como C y LLVM sdiv."""
    q = abs(a) // abs(b)
    return -q if (a < 0) != (b < 0) else q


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


def elimina_muertos(lineas):
    """Quita definiciones %tN que nadie usa y que no tienen efectos."""
    usados = set()
    for l in lineas:
        s = l.strip()
        m = re.match(r'%t\d+\s*=\s*(.*)', s)
        for u in re.findall(r'%t\d+', m.group(1) if m else s):
            usados.add(u)
    efectos = ('call', 'println', 'printf', 'lee', 'getindex')
    salida = []
    cambios = 0
    for l in lineas:
        m = re.match(r'\s*(%t\d+) = (\S+)', l)
        if m and m.group(1) not in usados and m.group(2) not in efectos:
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
                and (tipo_s is None or tipo_s in ('i32', 'f32', 'f64', 'bool', 'str'))):
            salida.append('    %s = alias %s' % (m.group(1), ultimo[m.group(2)]))
            cambios += 1
            continue
        salida.append(l)
    return salida, cambios


def optimiza(ir_texto):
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
            if ms and es_param and ms.group(1) == nombre and tipo in ('i32', 'f32', 'f64', 'bool', 'str'):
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
    lineas4, c3 = elimina_muertos(lineas3)
    if c1 or c2 or c3:
        lineas4.insert(0, '; opt: %d plegados · %d copias · %d muertos' % (c1, c2, c3))
    return '\n'.join(lineas4)


if __name__ == '__main__':
    import sys
    texto = sys.stdin.read()
    sys.stdout.write(optimiza(texto))
