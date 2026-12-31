#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GENESIS - formateador: normaliza indentacion a 4 espacios por llave.

Respeta cadenas y comentarios `//` (no cuenta llaves dentro de ellos) y
conserva lineas en blanco. La salida es idempotente.
"""
import sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')


def _procesa_linea(linea):
    """Normaliza espacios fuera de cadenas/comentarios y cuenta llaves."""
    salida = []
    i = 0
    n = len(linea)
    abre = 0
    cierra = 0
    en_cadena = False
    while i < n:
        c = linea[i]
        if en_cadena:
            salida.append(c)
            if c == '\\' and i + 1 < n:
                salida.append(linea[i + 1])
                i += 2
                continue
            if c == '"':
                en_cadena = False
            i += 1
            continue
        if c == '"':
            en_cadena = True
            salida.append(c)
            i += 1
            continue
        if c == '/' and i + 1 < n and linea[i + 1] == '/':
            comentario = linea[i:].rstrip()
            if salida and not salida[-1].endswith(' '):
                salida.append(' ')
            salida.append(comentario)
            break
        if c.isspace():
            if salida and not salida[-1].endswith(' '):
                salida.append(' ')
            i += 1
            continue
        if c == '{':
            abre += 1
        elif c == '}':
            cierra += 1
        salida.append(c)
        i += 1
    return ''.join(salida).strip(), abre, cierra


def formatea(texto):
    nivel = 0
    salida = []
    for bruta in texto.splitlines():
        linea = bruta.strip()
        if not linea:
            salida.append('')
            continue
        normal, abre, cierra = _procesa_linea(linea)
        # llaves de cierre al inicio reducen el nivel antes de indentar
        cierres_inicio = 0
        k = 0
        while k < len(normal) and normal[k] == '}':
            cierres_inicio += 1
            k += 1
        n = max(0, nivel - cierres_inicio)
        salida.append('    ' * n + normal)
        nivel = max(0, n + abre - cierra + cierres_inicio)
    return '\n'.join(salida) + '\n'


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print('uso: python gen_format.py archivo.gen [--en-sitio]')
        sys.exit(1)
    ruta = sys.argv[1]
    with open(ruta, encoding='utf-8') as f:
        original = f.read()
    hecho = formatea(original)
    if '--en-sitio' in sys.argv:
        with open(ruta, 'w', encoding='utf-8') as f:
            f.write(hecho)
        print('formateado en sitio:', ruta)
    else:
        print(hecho)
