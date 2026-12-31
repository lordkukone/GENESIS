# -*- coding: utf-8 -*-
"""Paridad de la cadena semantica.gen -> AST tipado -> gen_ir.gen.

Subconjunto minimo: funciones libres con parametros/retorno i32, bool o void,
locales (`let`/`let mut`/`mut`), asignacion y asignacion compuesta, llamadas a
funciones libres, aritmetica y comparaciones i32, operadores de bits,
booleanos (`true`/`false`, `!`, `&&`, `||`), `return`, `if`/`else`, `while`,
`break`, `continue`, `for`, structs no genericos (declaracion, literal,
lectura/escritura de campo, parametros y anidados), structs genericos
monomorfizados, funciones libres y metodos de `impl` (incluidas
instanciaciones genericas monomorfizadas), arrays fijos (literal, indice,
asignacion, parametros), strings, `assert`, `panic`, `ifexpr` y `match` de
literales/comodin. No incluye tuplas, enums/`match` de patrones, referencias,
casts, floats ni closures.

El oraculo Python ejecuta `parsear` + `analiza` + `a_ir` (y
`parsear_archivo` + `analiza` + `a_ir` para los casos `enlace_*` de
`stage1/casos_enlace_ast/`); el port Stage1 debe emitir exactamente las mismas
lineas IR, incluidos espacios, etiquetas, temporales y lineas en blanco.
Tambien se verifica que los AST tipados que emite `stage1/semantica.gen`
coinciden con los guardados en `stage1/casos_ir_ast/`, que es lo que consume
`stage1/gen_ir.gen`.

Comando exacto: PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_ir.py
"""
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(RAIZ, 'src')
CASOS = os.path.join(RAIZ, 'stage1', 'casos_ir')
CASOS_AST = os.path.join(RAIZ, 'stage1', 'casos_ir_ast')
CASOS_ENLACE = os.path.join(RAIZ, 'stage1', 'casos_enlace_ast')
MODULOS = os.path.join(RAIZ, 'stage1', 'casos_modulos')
sys.path.insert(0, os.path.join(SRC, 'parser'))
sys.path.insert(0, os.path.join(SRC, 'semantica'))
sys.path.insert(0, os.path.join(SRC, 'ir'))

from gen_parser import parsear, parsear_archivo  # noqa: E402
from gen_tipos import analiza  # noqa: E402
from gen_ir import a_ir  # noqa: E402


def _indice():
    with open(os.path.join(CASOS, '_indice.txt'), encoding='utf-8') as f:
        return [l.strip() for l in f.read().splitlines()
                if l.strip() and not l.strip().startswith(';')]


def _indice_enlace():
    with open(os.path.join(CASOS_ENLACE, '_indice.txt'), encoding='utf-8') as f:
        return [l.strip() for l in f.read().splitlines()
                if l.strip() and not l.strip().startswith(';')]


def oraculo(nombre):
    ruta = os.path.join(CASOS, nombre)
    with open(ruta, encoding='utf-8') as f:
        fuente = f.read()
    ast = parsear(fuente)
    analiza(ast)
    return a_ir(ast).split('\n')


def oraculo_enlace(nombre):
    ruta = os.path.join(MODULOS, nombre, 'entrada.gen')
    ast = parsear_archivo(ruta)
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


def parsea_ast_salida(texto):
    casos = {}
    actual = None
    for linea in texto.splitlines():
        if linea.startswith('AST|CASE|'):
            actual = linea[len('AST|CASE|'):]
            casos[actual] = [linea]
        elif actual is not None and linea.startswith('AST|'):
            casos[actual].append(linea)
        else:
            actual = None
    return casos


def _ast_guardado(nombre):
    ruta = os.path.join(CASOS_AST, nombre)
    if not os.path.isfile(ruta):
        return None
    with open(ruta, encoding='utf-8') as f:
        return f.read().splitlines()


def main():
    cli = os.path.join(RAIZ, 'src', 'tools', 'gen_cli.py')
    prog_sem = os.path.join(RAIZ, 'stage1', 'semantica.gen')
    prog = os.path.join(RAIZ, 'stage1', 'gen_ir.gen')
    nombres = _indice()
    nombres_enlace = _indice_enlace()
    todos = nombres + nombres_enlace
    fallos = 0
    rs = subprocess.run([sys.executable, cli, 'run', '--via', 'c', prog_sem],
                        cwd=RAIZ, capture_output=True, text=True,
                        encoding='utf-8', errors='replace')
    if rs.returncode != 0:
        print('FALLA semantica.gen rc=%d' % rs.returncode)
        print(rs.stderr.strip()[:1500])
        fallos += 1
        ast_gen = {}
    else:
        ast_gen = parsea_ast_salida(rs.stdout)
    for nombre in nombres:
        guardado = _ast_guardado(nombre)
        generado = ast_gen.get(nombre)
        if generado is None:
            print('FALLA %-28s falta AST en la salida de semantica.gen' % nombre)
            fallos += 1
        elif guardado is None:
            print('FALLA %-28s falta AST guardado en stage1/casos_ir_ast' % nombre)
            fallos += 1
        elif guardado != generado:
            print('FALLA %-28s AST guardado no coincide con semantica.gen' % nombre)
            fallos += 1
    for nombre in sorted(ast_gen):
        if nombre not in nombres:
            print('FALLA %-28s AST sobra en la salida de semantica.gen' % nombre)
            fallos += 1
    r = subprocess.run([sys.executable, cli, 'run', '--via', 'c', prog],
                       cwd=RAIZ, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if r.returncode != 0:
        print('FALLA gen_ir.gen rc=%d' % r.returncode)
        print(r.stderr.strip()[:1500])
        return 1
    obtenido = parsea_salida(r.stdout)
    lineas = 0
    for nombre in todos:
        esperado = oraculo(nombre) if nombre in nombres else oraculo_enlace(nombre)
        lineas += len(esperado)
        if nombre not in obtenido:
            print('FALLA %-28s falta en la salida del port' % nombre)
            fallos += 1
            continue
        real = obtenido[nombre]
        if real == esperado:
            print('OK    %-28s %d lineas IR' % (nombre, len(esperado)))
            continue
        fallos += 1
        maxn = max(len(real), len(esperado))
        for i in range(maxn):
            e = esperado[i] if i < len(esperado) else '<falta esperado>'
            o = real[i] if i < len(real) else '<falta salida>'
            if e != o:
                print('FALLA %-28s linea %d' % (nombre, i + 1))
                print('  py : %r' % e)
                print('  gen: %r' % o)
                break
    for nombre in sorted(obtenido):
        if nombre not in todos:
            print('FALLA %-28s sobra en la salida del port' % nombre)
            fallos += 1
    print('TOTAL=%d FALLOS=%d LINEAS_IR=%d' % (len(todos), fallos, lineas))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
