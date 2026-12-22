# -*- coding: utf-8 -*-
"""GENESIS - bateria de tests por la via SSA + LLVM (clang).
Para cada programa .gen: AST -> tipos -> IR -> SSA con phi -> verificador (modo SSA)
-> LLVM -> clang -> ejecutar y comprobar el resultado esperado.
Uso: python correr_tests_ssa.py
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
from gen_parser import parsear, parsear_archivo, tiene_main  # noqa: E402
from gen_tipos import ErrorTipos, analiza  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_ssa import a_ssa  # noqa: E402
from gen_verificador import verificar_ir  # noqa: E402
from gen_llvm import llvm_de_ir  # noqa: E402

CLANG = r'C:\Program Files\LLVM\bin\clang.exe'
CARPETA = os.path.join(RAIZ, 'programas')

REGRESIONES = [
    {'nombre': 'ssa_token_en_cadena',
     'ir': '''fn main() -> i32 {
    slot i32 %i
    %t1 = const 0
    store %i, %t1
.L1:
    %t2 = load %i
    %t3 = const 3
    %t4 = < %t2, %t3
    brfalse %t4, .L2
    %t5 = load %i
    %t6 = const 1
    %t7 = + %t5, %t6
    store %i, %t7
    %t8 = const "%t999"
    println %t8
    jump .L1
.L2:
    %t9 = load %i
    ret %t9
}''',
     'rc': 3, 'contiene': ['const "%t999"', '= phi i32'], 'no_contiene': ['%t1000'],
     'salida': '%t999'},
    {'nombre': 'ssa_bool_cero_false',
     'ir': '''fn main() -> i32 {
    slot bool %b
    %t1 = boolconst 1
    brfalse %t1, .L2
.L1:
    %t2 = boolconst 1
    store %b, %t2
    jump .L3
.L2:
    jump .L3
.L3:
    %t3 = load %b
    brfalse %t3, .L4
    %t4 = const 1
    ret %t4
.L4:
    %t5 = const 0
    ret %t5
}''',
     'rc': 1, 'contiene': ['= phi bool', 'false'], 'no_contiene': []},
    {'nombre': 'ssa_preheader',
     'ir': '''fn main() -> i32 {
.L1:
    %t1 = const 5
    ret %t1
}''',
     'rc': 5, 'contiene': ['jump .L1', '.L1:'], 'no_contiene': []},
    {'nombre': 'ssa_entry_explicito',
     'ir': '''fn main() -> i32 {
entry:
    %t1 = const 6
    ret %t1
}''',
     'rc': 6, 'contiene': ['ret %t1'], 'no_contiene': ['jump entry']},
]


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
            return 'FALLO', 'debia fallar y no fallo (%s)' % codigo, 0
        except ErrorTipos as e:
            if linea is not None and (e.linea != linea or e.columna != columna):
                return 'FALLO', 'error en %s:%s, esperaba %s:%s (%s)' % (
                    e.linea, e.columna, linea, columna, str(e)[:80]), 0
            return 'OK', 'fallo correcto: ' + str(e)[:60], 0
    try:
        ast = parsear_archivo(ruta)
        if not tiene_main(ast):
            return 'OK', 'biblioteca (sin main): se salta', 0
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
    r = subprocess.run([exe] + argumentos(texto), capture_output=True, text=True)
    if tipo == 'panico':
        salida = (r.stdout or '') + (r.stderr or '')
        if r.returncode == 0 or valor not in salida:
            return 'FALLO', 'no hubo panico esperado (rc=%s, salida=%r)' % (r.returncode, salida[:120]), nphis
        return 'OK', 'panico correcto: ' + valor, nphis
    if r.returncode != valor:
        return 'FALLO', 'devolvio %s, esperaba %d' % (r.returncode, valor), nphis
    return 'OK', 'devuelve %d' % r.returncode, nphis


def corre_regresion(caso):
    try:
        ssa = a_ssa(caso['ir'])
        diags = verificar_ir(ssa, exigir_ssa=True)
        if diags:
            return 'FALLO', 'IR SSA invalida: ' + str(diags[0])[:120]
        for texto in caso.get('contiene', []):
            if texto not in ssa:
                return 'FALLO', 'falta en SSA: ' + texto
        for texto in caso.get('no_contiene', []):
            if texto in ssa:
                return 'FALLO', 'no deberia estar en SSA: ' + texto
        ll = llvm_de_ir(ssa)
        d = tempfile.mkdtemp(prefix='genesis_ssa_reg_')
        try:
            src = os.path.join(d, 'p.ll')
            exe = os.path.join(d, 'p.exe')
            open(src, 'w', encoding='utf-8').write(ll)
            env = dict(os.environ)
            env['PATH'] = r'C:\Program Files\LLVM\bin;' + env.get('PATH', '')
            r = subprocess.run([CLANG, src, '-o', exe], capture_output=True, text=True, env=env)
            if r.returncode != 0:
                motivo = [l for l in (r.stderr or '').splitlines() if 'error' in l]
                return 'FALLO', 'clang: ' + (motivo[0] if motivo else (r.stderr or 'fallo')[:100])
            r = subprocess.run([exe], capture_output=True, text=True)
            if r.returncode != caso['rc']:
                return 'FALLO', 'devolvio %s, esperaba %d' % (r.returncode, caso['rc'])
            if caso.get('salida') is not None and caso['salida'] not in r.stdout:
                return 'FALLO', 'salida sin %r: %r' % (caso['salida'], r.stdout[:80])
            return 'OK', 'devuelve %d' % r.returncode
        finally:
            shutil.rmtree(d, ignore_errors=True)
    except Exception as e:
        return 'FALLO', 'generacion: ' + type(e).__name__ + ': ' + str(e)[:100]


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
    fallos_reg = 0
    print()
    for caso in REGRESIONES:
        estado, detalle = corre_regresion(caso)
        if estado != 'OK':
            fallos_reg += 1
        print('%-13s regresion %-24s %s' % (estado, caso['nombre'], detalle))
    print()
    print('SSA+LLVM: %d OK · %d FALLO · %d nodos phi generados' % (total - fallos, fallos, phis))
    print('Regresiones SSA: %d/%d OK' % (len(REGRESIONES) - fallos_reg, len(REGRESIONES)))
    return 1 if (fallos or fallos_reg) else 0


if __name__ == '__main__':
    sys.exit(main())
