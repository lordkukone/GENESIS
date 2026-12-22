# -*- coding: utf-8 -*-
"""GENESIS - bateria de tests por la via SSA + LLVM (clang).
Para cada programa .gen: AST -> tipos -> IR -> SSA con phi -> verificador (modo SSA)
-> LLVM -> clang -> ejecutar y comprobar el resultado esperado.
Uso: python correr_tests_ssa.py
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
from gen_parser import parsear, parsear_archivo  # noqa: E402
from gen_tipos import ErrorTipos, analiza  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_ssa import a_ssa  # noqa: E402
from gen_verificador import verificar_ir  # noqa: E402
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


def corre_uno(ruta):
    texto = open(ruta, encoding='utf-8').read()
    if 'fn main' not in texto:
        return 'OK', 'biblioteca (sin main): se salta', 0
    tipo, valor = esperado(texto)
    if tipo == 'error':
        try:
            analiza(parsear(texto))
            return 'FALLO', 'debia fallar y no fallo', 0
        except ErrorTipos as e:
            return 'OK', 'fallo correcto: ' + str(e)[:60], 0
    try:
        ast = parsear_archivo(ruta)
        analiza(ast)
        ir = a_ir(ast)
        ssa = a_ssa(ir)
        diags = verificar_ir(ssa, exigir_ssa=True)
        if diags:
            return 'FALLO', 'IR SSA invalida: ' + str(diags[0])[:120], 0
        nphis = len(re.findall(r'= phi ', ssa))
        ll = llvm_de_ir(ssa)
    except Exception as e:
        return 'FALLO', 'generacion: ' + type(e).__name__ + ': ' + str(e)[:100], 0
    d = tempfile.mkdtemp(prefix='genesis_ssa_')
    src = os.path.join(d, 'p.ll')
    exe = os.path.join(d, 'p.exe')
    open(src, 'w', encoding='utf-8').write(ll)
    env = dict(os.environ)
    env['PATH'] = r'C:\Program Files\LLVM\bin;' + env.get('PATH', '')
    r = subprocess.run([CLANG, src, '-o', exe], capture_output=True, text=True, env=env)
    if r.returncode != 0:
        motivo = [l for l in (r.stderr or '').splitlines() if 'error' in l]
        return 'FALLO', 'clang: ' + (motivo[0] if motivo else (r.stderr or 'fallo')[:100]), nphis
    r = subprocess.run([exe], capture_output=True, text=True)
    if r.returncode != valor:
        return 'FALLO', 'devolvio %s, esperaba %d' % (r.returncode, valor), nphis
    return 'OK', 'devuelve %d' % r.returncode, nphis


def main():
    fallos = 0
    total = 0
    phis = 0
    for n in sorted(os.listdir(CARPETA)):
        if not n.endswith('.gen'):
            continue
        total += 1
        estado, detalle, nphi = corre_uno(os.path.join(CARPETA, n))
        phis += nphi
        if estado != 'OK':
            fallos += 1
        print('%-13s %-26s %s%s' % (estado, n, detalle, ('  [%d phi]' % nphi) if nphi else ''))
    print()
    print('SSA+LLVM: %d OK · %d FALLO · %d nodos phi generados' % (total - fallos, fallos, phis))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
