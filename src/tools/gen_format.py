#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GENESIS - formateador: normaliza la indentacion a 4 espacios por llave."""
import sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

def formatea(texto):
    nivel = 0
    salida = []
    for bruta in texto.splitlines():
        linea = bruta.strip()
        if not linea:
            salida.append('')
            continue
        cierres = 0
        for ch in linea:
            if ch == '}':
                cierres += 1
            else:
                break
        n = max(0, nivel - cierres)
        normal = ' '.join(linea.split())
        salida.append('    ' * n + normal)
        nivel = max(0, n + normal.count('{') - normal.count('}'))
    return '\n'.join(salida) + '\n'

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print('uso: python gen_format.py archivo.gen [--en-sitio]')
        sys.exit(1)
    ruta = sys.argv[1]
    hecho = formatea(open(ruta, encoding='utf-8').read())
    if '--en-sitio' in sys.argv:
        open(ruta, 'w', encoding='utf-8').write(hecho)
        print('formateado en sitio:', ruta)
    else:
        salida = ruta.replace('.gen', '_formateado.gen')
        open(salida, 'w', encoding='utf-8').write(hecho)
        print(hecho)
