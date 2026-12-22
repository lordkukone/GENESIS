# -*- coding: utf-8 -*-
"""GENESIS - bateria de tests: compila y ejecuta cada programa y comprueba el resultado.
Formato de los programas (comentario en la primera linea):
   // esperado: 42      -> el programa debe compilar y devolver 42
   // error: tipos     -> debe fallar en el analisis de tipos
Uso: python correr_tests.py
"""
import os
import re
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(RAIZ, '..', 'src')
sys.path.insert(0, os.path.join(SRC, 'parser'))
sys.path.insert(0, os.path.join(SRC, 'semantica'))
sys.path.insert(0, os.path.join(SRC, 'ir'))
sys.path.insert(0, os.path.join(SRC, 'compiler'))
from gen_parser import parsear, parsear_archivo, tiene_main  # noqa: E402
from gen_tipos import ErrorTipos, analiza  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_c import c_de_ir  # noqa: E402

GCC = r'C:\msys64\mingw64\bin\gcc.exe'
CARPETA = os.path.join(RAIZ, 'programas')


def esperado(texto):
    m = re.search(r'//\s*esperado:\s*(-?\d+)', texto)
    if m:
        return ('valor', int(m.group(1)))
    m = re.search(r'//\s*error:\s*(\w+)(?:\s+linea\s+(\d+)\s+columna\s+(\d+))?', texto)
    if m:
        linea = int(m.group(2)) if m.group(2) else None
        columna = int(m.group(3)) if m.group(3) else None
        return ('error', (m.group(1), linea, columna))
    m = re.search(r'//\s*panico:\s*(.+)', texto)
    if m:
        return ('panico', m.group(1).strip())
    return (None, None)


def argumentos(texto):
    m = re.search(r'//\s*argv:\s*(.*)', texto)
    return m.group(1).split() if m else []


def corre_uno(ruta):
    texto = open(ruta, encoding='utf-8').read()
    tipo, valor = esperado(texto)
    if tipo == 'error':
        codigo, linea, columna = valor
        try:
            analiza(parsear(texto))
            return False, 'debia fallar (%s) y no fallo' % codigo
        except ErrorTipos as e:
            if linea is not None and (e.linea != linea or e.columna != columna):
                return False, 'error en %s:%s, esperaba %s:%s (%s)' % (
                    e.linea, e.columna, linea, columna, str(e))
            return True, 'fallo correcto: ' + str(e)
    ast = parsear_archivo(ruta)
    if not tiene_main(ast):
        return True, 'biblioteca (sin main): se salta'
    analiza(ast)
    c = c_de_ir(a_ir(ast))
    d = tempfile.mkdtemp(prefix='genesis_test_')
    src = os.path.join(d, 'p.c')
    exe = os.path.join(d, 'p.exe')
    open(src, 'w', encoding='utf-8').write(c)
    env = dict(os.environ)
    env['PATH'] = r'C:\msys64\mingw64\bin;' + env.get('PATH', '')
    r = subprocess.run([GCC, src, '-o', exe], capture_output=True, text=True, env=env)
    if r.returncode != 0:
        return False, 'gcc: ' + (r.stderr or '')[:300]
    r = subprocess.run([exe] + argumentos(texto), capture_output=True, text=True)
    if tipo == 'panico':
        salida = (r.stdout or '') + (r.stderr or '')
        if r.returncode == 0 or valor not in salida:
            return False, 'no hubo panico esperado (rc=%s, salida=%r)' % (r.returncode, salida[:120])
        return True, 'panico correcto: ' + valor
    if r.returncode != valor:
        return False, 'devolvio %s, esperaba %d' % (r.returncode, valor)
    if '// gpu:' in texto:
        return True, 'devuelve %d (SOLO CPU: el kernel GPU lo prueba genesis_build.py)' % r.returncode
    return True, 'devuelve %d' % r.returncode


def main():
    fallos = 0
    total = 0
    for n in sorted(os.listdir(CARPETA)):
        if not n.endswith('.gen'):
            continue
        total += 1
        ok, detalle = corre_uno(os.path.join(CARPETA, n))
        print('%-6s %-26s %s' % ('OK' if ok else 'FALLO', n, detalle))
        if not ok:
            fallos += 1
    print()
    print('%d tests Â· %d fallos' % (total, fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
