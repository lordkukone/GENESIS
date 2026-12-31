# -*- coding: utf-8 -*-
"""Paridad de la Fase 2 de stage1/semantica.gen contra gen_tipos.py.

Casos: stage1/casos_semantica/_indice.txt. El oraculo Python ejecuta
`parsear` + `analiza`; en positivos compara las declaraciones inferidas
(nombre, tipo, mutabilidad) observadas en `Ambito.declara`, y en negativos
compara codigo, linea, columna y mensaje exactos de `ErrorTipos`. El prefijo
`pos_`/`neg_` del fichero debe coincidir con el resultado del oraculo.

Cobertura de esta fase: funciones libres, locales, parametros, structs y
structs genericos, campos, llamadas, literales, operadores, if/while/for, if de
expresion, break/continue, return, assert/panic, casts numericos `as` con
constantes comprobadas, arrays fijos (literal, indice con cotas constantes,
asignacion a elemento, anotacion fija o abierta en let, parametros, retorno y
campos), metodos concretos y metodos genericos (`fn T.m`, `impl T`, `impl T<U>`,
`self`/`mut self`, llamadas y asignacion a campos), traits basicos y metodos
genericos de traits (validacion de metodos/firmas y metodos por defecto), enums
(unit/tupla/struct) y enums genericos, tipos y constructores
basicos Option/Result, `match` de sentencia sobre escalares, enums, tuplas y
structs (literales, comodin `_`, variantes y ligado de campos, patrones de
struct con `..`, variantes de struct de enum con campos abreviados,
renombrados, `..` y subpatrones anidados, constructores `E::V { campo: valor }`
y subpatrones anidados de struct/tupla/enum/Option/Result con `_` y `..`) y
tuplas con literales,
tipos `(T, U)`, acceso `.0`/`.1` y destructuring en `let` (anidado, `_`, `..`,
anotacion y `mut`), y constantes globales `const` escalares (`i32`, `f32`,
`f64`, `bool`, `str`) y arrays fijos `[T; N]` con referencias cruzadas,
evaluacion de operadores y deteccion de duplicados, colisiones, ciclos, tipos
no soportados y modificacion, funciones genericas libres y metodos genericos
monomorfizados por llamada (inferencia con tipos escalares, structs, arrays
fijos y tuplas, cache de especializaciones, recursion, `void` y anotaciones
locales con el parametro de tipo), y structs genericos (literal, inferencia,
anotacion, acceso a campos, match), enums genericos (constructores unit/tupla/
struct, inferencia, anotacion, match exhaustivo y recursion) y metodos
genericos en `impl` y traits, arrays de longitud abierta en parametros/retorno
(especializacion por longitud), tipos `fn(...) -> ...` y callbacks con arrays
abiertos, y funciones genericas con retorno inferido en cuerpo de expresion.
No incluye traits genericos de tipo, referencias, ownership, prestamos,
lifetimes ni closures.

Estado: TOTAL=355 FALLOS=0 POSITIVOS=126 NEGATIVAS=229.

Comando exacto: PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_semantica.py
"""
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(RAIZ, 'src')
CASOS = os.path.join(RAIZ, 'stage1', 'casos_semantica')
sys.path.insert(0, os.path.join(SRC, 'parser'))
sys.path.insert(0, os.path.join(SRC, 'semantica'))

from gen_parser import parsear  # noqa: E402
import gen_tipos  # noqa: E402


def _indice():
    with open(os.path.join(CASOS, '_indice.txt'), encoding='utf-8') as f:
        return [l.strip() for l in f.read().splitlines()
                if l.strip() and not l.strip().startswith(';')]


_ORIG_DECLARA = gen_tipos.Ambito.declara
_LOG = []


def _declara(self, nombre, tipo, mutable=False, nodo=None):
    _LOG.append((nombre, gen_tipos._nombre_tipo(tipo), 1 if mutable else 0))
    return _ORIG_DECLARA(self, nombre, tipo, mutable=mutable, nodo=nodo)


gen_tipos.Ambito.declara = _declara


def oraculo(nombre):
    ruta = os.path.join(CASOS, nombre)
    with open(ruta, encoding='utf-8') as f:
        fuente = f.read()
    _LOG.clear()
    try:
        ast = parsear(fuente)
        gen_tipos.analiza(ast)
    except gen_tipos.ErrorTipos as e:
        return ('ERR', e.codigo, e.linea or 0, e.columna or 0, e.mensaje), []
    return ('OK',), list(_LOG)


def parsea_salida(texto):
    casos = {}
    actual = None
    for linea in texto.splitlines():
        if not linea.startswith('SEM|'):
            continue
        p = linea.split('|')
        if len(p) >= 3 and p[1] == 'CASO':
            actual = p[2]
            casos[actual] = {'res': None, 'vars': []}
        elif actual is None:
            continue
        elif len(p) >= 3 and p[1] == 'RES':
            if p[2] == 'OK':
                casos[actual]['res'] = ('OK',)
            elif p[2] == 'ERR' and len(p) >= 7:
                casos[actual]['res'] = ('ERR', p[3], int(p[4]), int(p[5]),
                                        '|'.join(p[6:]))
        elif len(p) >= 5 and p[1] == 'VAR':
            casos[actual]['vars'].append((p[2], p[3], int(p[4])))
    return casos


def main():
    cli = os.path.join(RAIZ, 'src', 'tools', 'gen_cli.py')
    sem = os.path.join(RAIZ, 'stage1', 'semantica.gen')
    r = subprocess.run([sys.executable, cli, 'run', '--via', 'c', sem],
                       cwd=RAIZ, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=600)
    if r.returncode != 0:
        print('FALLA semantica.gen rc=%d' % r.returncode)
        print((r.stderr or '').strip())
        return 1
    salida = parsea_salida(r.stdout or '')
    nombres = _indice()
    fallos = 0
    pos_ok = 0
    neg_ok = 0
    if len(salida) != len(nombres):
        print('FALLA casos: salida=%d indice=%d' % (len(salida), len(nombres)))
        fallos += 1
    for nombre in nombres:
        exp_res, exp_vars = oraculo(nombre)
        es_pos = nombre.startswith('pos_')
        es_neg = nombre.startswith('neg_')
        if es_pos and exp_res[0] != 'OK':
            print('FALLA caso positivo %s: oraculo=%r' % (nombre, exp_res))
            fallos += 1
            continue
        if es_neg and exp_res[0] != 'ERR':
            print('FALLA caso negativo %s: oraculo=%r' % (nombre, exp_res))
            fallos += 1
            continue
        got = salida.get(nombre)
        if got is None:
            print('FALLA %-26s falta en la salida de semantica.gen' % nombre)
            fallos += 1
            continue
        if got['res'] != exp_res:
            print('FALLA %-26s esperado=%r obtenido=%r'
                  % (nombre, exp_res, got['res']))
            fallos += 1
            continue
        if es_pos:
            if got['vars'] != exp_vars:
                print('FALLA %-26s vars esperadas=%r obtenidas=%r'
                      % (nombre, exp_vars, got['vars']))
                fallos += 1
                continue
            pos_ok += 1
        else:
            neg_ok += 1
        print('OK    %-26s %s' % (nombre, exp_res[0]))
    print('TOTAL=%d FALLOS=%d POSITIVOS=%d NEGATIVAS=%d'
          % (len(nombres), fallos, pos_ok, neg_ok))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
