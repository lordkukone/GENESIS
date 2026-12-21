# -*- coding: utf-8 -*-
"""GENESIS - pase de optimizacion de la IR (primer paso hacia SSA).
Regla segura 1: un slot de parametro que solo recibe UN store inicial y nunca mas
se reescribe -> sus loads se sustituyen por el parametro y se elimina el slot.

Entrada/salida: texto de la IR.
"""
import re


def pliega_constantes(lineas):
    """%t = add 2, 3  ->  %t = const 5  (solo con numeros)"""
    valores = {}
    salida = []
    cambios = 0
    for l in lineas:
        m = re.match(r'\s*(%t\d+) = (\S+) (-?\d+), (-?\d+)\s*$', l)
        if m:
            destino, op, a, b = m.group(1), m.group(2), int(m.group(3)), int(m.group(4))
            if op == 'add':
                valores[destino] = a + b
            elif op == 'sub':
                valores[destino] = a - b
            elif op == 'mul':
                valores[destino] = a * b
            elif op == 'div' and b != 0:
                valores[destino] = a // b
            if destino in valores:
                salida.append('    %s = const %d' % (destino, valores[destino]))
                cambios += 1
                continue
        salida.append(l)
    return salida, cambios


def elimina_muertos(lineas):
    """Quita definiciones %tN que nadie usa (sin efectos secundarios)."""
    usados = set()
    for l in lineas:
        for u in re.findall(r'%t\d+', l.split('=')[-1] if '=' in l else l):
            usados.add(u)
    salida = []
    cambios = 0
    for l in lineas:
        m = re.match(r'\s*(%t\d+) = (\S+)', l)
        if m and m.group(1) not in usados and m.group(2) not in ('call', 'println'):
            cambios += 1
            continue
        salida.append(l)
    return salida, cambios


def propaga_copias(lineas):
    """store %x, %v ... %t = load %x  ->  %t = alias %v  (sin stores en medio)."""
    ultimo = {}
    salida = []
    cambios = 0
    for l in lineas:
        s = l.strip()
        if s.endswith(':') or s.startswith('fn ') or s == '}':
            ultimo.clear()  # conservador: en saltos/etiquetas se olvida
        m = re.match(r'store %(\w+), (.+)', s)
        if m:
            ultimo[m.group(1)] = m.group(2).strip()
        m = re.match(r'(%t\d+) = load %(\w+)', s)
        if m and m.group(2) in ultimo:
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
    while i < len(lineas):
        l = lineas[i]
        m = re.match(r'\s*slot (\w+) %p_(\w+)\s*$', l)
        if m and i + 1 < len(lineas):
            tipo, nombre = m.group(1), m.group(2)
            siguiente = lineas[i + 1]
            ms = re.match(r'\s*store %%p_%s, %%(\w+)\s*$' % nombre, siguiente)
            if ms:
                origen = ms.group(1)
                # ¿se vuelve a escribir ese slot en el resto de la funcion?
                resto = lineas[i + 2:]
                # solo miramos hasta el final de la funcion
                fin = len(resto)
                for j, r in enumerate(resto):
                    if r.strip() == '}':
                        fin = j
                        break
                cuerpo = resto[:fin]
                reescrito = any(re.match(r'\s*store %%p_%s,' % nombre, r) for r in cuerpo)
                if not reescrito:
                    salida.append('    ; SSA: %s (param) -> %%%s' % (nombre, origen))
                    for r in cuerpo:
                        r = re.sub(r'load %%p_%s\b' % nombre, '%%' + origen, r)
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
