# -*- coding: utf-8 -*-
"""Paridad directa AST tipado -> IR del port `stage1/gen_ir.gen`.

Esta bateria exercita UNICAMENTE el frente gen_ir: el corpus propio
`stage1/casos_gen_ir/` contiene, por caso, el fuente `.gen` que alimenta al
oraculo Python (`parsear` + `analiza` + `a_ir`) y el AST tipado `.ast` en el
formato `AST|...` que consume `stage1/gen_ir.gen`. No depende de
`stage1/semantica.gen` ni de sus indices, para poder medir gen_ir aunque otro
frente este en WIP.

Comando exacto: PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_gen_ir.py
"""
import os
import shutil
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(RAIZ, 'src')
CASOS = os.path.join(RAIZ, 'stage1', 'casos_gen_ir')
sys.path.insert(0, os.path.join(SRC, 'parser'))
sys.path.insert(0, os.path.join(SRC, 'semantica'))
sys.path.insert(0, os.path.join(SRC, 'ir'))

from gen_parser import parsear  # noqa: E402
from gen_tipos import analiza  # noqa: E402
from gen_ir import a_ir  # noqa: E402


CASOS_REALES = os.path.join(RAIZ, 'stage1', 'casos_ir')
CASOS_AST_REALES = os.path.join(RAIZ, 'stage1', 'casos_ir_ast')


def _indice(dir_casos=CASOS):
    with open(os.path.join(dir_casos, '_indice.txt'), encoding='utf-8') as f:
        return [l.strip() for l in f.read().splitlines()
                if l.strip() and not l.strip().startswith(';')]


def oraculo(nombre, dir_casos=CASOS):
    with open(os.path.join(dir_casos, nombre), encoding='utf-8') as f:
        fuente = f.read()
    ast = parsear(fuente)
    analiza(ast)
    return a_ir(ast).split('\n')


def parsea_salida(texto):
    casos = {}
    actual = None
    for linea in texto.splitlines():
        if linea.startswith('IR|CASO|'):
            actual = linea[len('IR|CASO|'):]
            casos[actual] = []
        elif actual is not None and linea.startswith('IR|L|'):
            casos[actual].append(linea[len('IR|L|'):])
    return casos


def ejecuta_port(nombres, dir_ast=CASOS):
    """Aisla el port en un sandbox con el indice que pide gen_ir.gen."""
    cli = os.path.join(SRC, 'tools', 'gen_cli.py')
    with tempfile.TemporaryDirectory(prefix='gen_ir_paridad_') as tmp:
        sandbox_stage1 = os.path.join(tmp, 'stage1')
        sandbox_casos = os.path.join(sandbox_stage1, 'casos_ir_ast')
        os.makedirs(sandbox_casos)
        shutil.copy2(os.path.join(RAIZ, 'stage1', 'gen_ir.gen'),
                     os.path.join(sandbox_stage1, 'gen_ir.gen'))
        with open(os.path.join(sandbox_casos, '_indice.txt'), 'w',
                  encoding='utf-8', newline='\n') as f:
            for nombre in nombres:
                f.write(nombre + '\n')
        for nombre in nombres:
            ast_path = os.path.join(dir_ast, os.path.splitext(nombre)[0] + '.ast')
            if not os.path.isfile(ast_path):
                ast_path = os.path.join(dir_ast, nombre)
            with open(ast_path, encoding='utf-8') as f:
                ast_txt = f.read()
            with open(os.path.join(sandbox_casos, nombre), 'w',
                      encoding='utf-8', newline='\n') as f:
                f.write(ast_txt)
        r = subprocess.run([sys.executable, cli, 'run', '--via', 'c',
                            os.path.join(sandbox_stage1, 'gen_ir.gen')],
                           cwd=tmp, capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        if r.returncode != 0:
            return None, 'rc=%d %s' % (r.returncode, r.stderr.strip()[:1500])
        return parsea_salida(r.stdout), ''


def corre_bloque(nombres, dir_casos, dir_ast, etiqueta):
    obtenido, err = ejecuta_port(nombres, dir_ast=dir_ast)
    if obtenido is None:
        print('FALLA %-12s gen_ir.gen %s' % (etiqueta, err))
        return len(nombres), 1, 0
    fallos = 0
    lineas = 0
    for nombre in nombres:
        esperado = oraculo(nombre, dir_casos=dir_casos)
        lineas += len(esperado)
        if nombre not in obtenido:
            print('FALLA %-34s falta en la salida del port' % nombre)
            fallos += 1
            continue
        real = obtenido[nombre]
        if real == esperado:
            print('OK    %-34s %d lineas IR' % (nombre, len(esperado)))
            continue
        fallos += 1
        for i in range(max(len(real), len(esperado))):
            e = esperado[i] if i < len(esperado) else '<falta esperado>'
            o = real[i] if i < len(real) else '<falta salida>'
            if e != o:
                print('FALLA %-34s linea %d' % (nombre, i + 1))
                print('  py : %r' % e)
                print('  gen: %r' % o)
                break
    for nombre in sorted(obtenido):
        if nombre not in nombres:
            print('FALLA %-34s sobra en la salida del port' % nombre)
            fallos += 1
    print('BLOQUE=%s TOTAL=%d FALLOS=%d LINEAS_IR=%d' % (etiqueta, len(nombres), fallos, lineas))
    return len(nombres), fallos, lineas


def main():
    total = fallos = lineas = 0
    n, f, l = corre_bloque(_indice(CASOS), CASOS, CASOS, 'propio')
    total += n; fallos += f; lineas += l
    if os.path.isdir(CASOS_REALES) and os.path.isdir(CASOS_AST_REALES):
        n, f, l = corre_bloque(_indice(CASOS_REALES), CASOS_REALES, CASOS_AST_REALES, 'casos_ir_ast')
        total += n; fallos += f; lineas += l
    print('TOTAL=%d FALLOS=%d LINEAS_IR=%d' % (total, fallos, lineas))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
