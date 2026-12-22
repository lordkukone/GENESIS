# -*- coding: utf-8 -*-
"""GENESIS - bateria de tests por la via LLVM (clang).
Mismos programas que correr_tests.py, pero compilados con gen_llvm + clang.
Uso: python correr_tests_llvm.py

Modo estricto: un fallo de generacion, de clang o de resultado cuenta como FALLO.
Solo NotImplementedError se cuenta como NO-SOPORTADO, y tambien hace fallar la bateria.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(RAIZ, '..', 'src')
sys.path.insert(0, os.path.join(SRC, 'parser'))
sys.path.insert(0, os.path.join(SRC, 'semantica'))
sys.path.insert(0, os.path.join(SRC, 'ir'))
sys.path.insert(0, os.path.join(SRC, 'compiler'))
from gen_parser import parsear_archivo  # noqa: E402
from gen_tipos import ErrorTipos, analiza  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_llvm import llvm_de_ir  # noqa: E402

CLANG = r'C:\Program Files\LLVM\bin\clang.exe'
CARPETA = os.path.join(RAIZ, 'programas')


def esperado(texto):
    m = re.search(r'//\s*esperado:\s*(-?\d+)', texto)
    if m:
        return ('valor', int(m.group(1)))
    m = re.search(r'//\s*error:\s*(\w+)', texto)
    if m:
        return ('error', m.group(1))
    return (None, None)


def argumentos(texto):
    m = re.search(r'//\s*argv:\s*(.*)', texto)
    return m.group(1).split() if m else []


def tiene_main(ast):
    return any(d.kind == 'fn' and d.attrs['nombre'] == 'main' for d in ast.attrs['decls'])


def ejecuta_llvm(ll, prefijo, args=()):
    d = tempfile.mkdtemp(prefix=prefijo)
    try:
        src = os.path.join(d, 'p.ll')
        exe = os.path.join(d, 'p.exe')
        open(src, 'w', encoding='utf-8').write(ll)
        env = dict(os.environ)
        env['PATH'] = r'C:\Program Files\LLVM\bin;' + env.get('PATH', '')
        r = subprocess.run([CLANG, src, '-o', exe], capture_output=True, text=True, env=env)
        if r.returncode != 0:
            motivo = [l for l in (r.stderr or '').splitlines() if 'error' in l]
            return None, 'clang: ' + (motivo[0] if motivo else (r.stderr or 'fallo')[:100])
        r = subprocess.run([exe] + list(args), capture_output=True, text=True)
        return r.returncode, None
    finally:
        shutil.rmtree(d, ignore_errors=True)


def corre_uno(ruta):
    texto = open(ruta, encoding='utf-8').read()
    tipo, valor = esperado(texto)
    if tipo == 'error':
        try:
            analiza(parsear_archivo(ruta))
            return 'FALLO', 'debia fallar y no fallo'
        except ErrorTipos as e:
            return 'OK', 'fallo correcto: ' + str(e)[:60]
        except Exception as e:
            return 'FALLO', 'excepcion inesperada: ' + str(e)[:60]
    try:
        ast = parsear_archivo(ruta)
        if not tiene_main(ast):
            return 'OK', 'biblioteca (sin main): se salta'
        analiza(ast)
        ll = llvm_de_ir(a_ir(ast))
    except NotImplementedError as e:
        return 'NO-SOPORTADO', str(e)[:80]
    except Exception as e:
        return 'FALLO', 'generacion: ' + type(e).__name__ + ': ' + str(e)[:80]
    rc, error = ejecuta_llvm(ll, 'genesis_llvm_', argumentos(texto))
    if error:
        return 'FALLO', error
    if rc != valor:
        return 'FALLO', 'devolvio %s, esperaba %d' % (rc, valor)
    return 'OK', 'devuelve %d' % rc


def main():
    cuenta = {'OK': 0, 'FALLO': 0, 'NO-SOPORTADO': 0}
    for n in sorted(os.listdir(CARPETA)):
        if not n.endswith('.gen'):
            continue
        estado, detalle = corre_uno(os.path.join(CARPETA, n))
        cuenta[estado] += 1
        print('%-13s %-26s %s' % (estado, n, detalle))
    print()
    print('LLVM: %d OK · %d FALLO · %d no soportados' % (cuenta['OK'], cuenta['FALLO'], cuenta['NO-SOPORTADO']))
    return 1 if (cuenta['FALLO'] or cuenta['NO-SOPORTADO']) else 0


if __name__ == '__main__':
    sys.exit(main())
