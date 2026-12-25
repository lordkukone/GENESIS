# -*- coding: utf-8 -*-
"""GENESIS - pruebas de mapas de tipos unificados en gen_tipos_ir.

Comprueba la API comun y compara las huellas SHA-256 y longitudes de la IR,
el C y el LLVM generados para los programas validos contra la linea base
guardada en tests/golden_tipos_ir.json.
Uso: python correr_tipos_ir.py
"""
import hashlib
import json
import os
import sys

RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(RAIZ, '..', 'src')
sys.path.insert(0, os.path.join(SRC, 'parser'))
sys.path.insert(0, os.path.join(SRC, 'semantica'))
sys.path.insert(0, os.path.join(SRC, 'ir'))
sys.path.insert(0, os.path.join(SRC, 'compiler'))
sys.path.insert(0, os.path.join(SRC, 'tipos'))
from gen_parser import parsear_archivo, tiene_main  # noqa: E402
from gen_tipos import analiza  # noqa: E402
import gen_ir  # noqa: E402
import gen_c  # noqa: E402
import gen_llvm  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_c import c_de_ir  # noqa: E402
from gen_llvm import llvm_de_ir  # noqa: E402
import gen_tipos_ir  # noqa: E402
import gen_tipos_comun  # noqa: E402
import gen_verificador  # noqa: E402
import gen_opt  # noqa: E402
from arnes import esperado  # noqa: E402

CARPETA = os.path.join(RAIZ, 'programas')
GOLDEN = os.path.join(RAIZ, 'golden_tipos_ir.json')


def _huellas_actuales():
    actual = {}
    for nombre in sorted(os.listdir(CARPETA)):
        if not nombre.endswith('.gen'):
            continue
        ruta = os.path.join(CARPETA, nombre)
        texto = open(ruta, encoding='utf-8').read()
        tipo, _ = esperado(texto)
        if tipo == 'error' or not tiene_main(parsear_archivo(ruta)):
            continue
        ast = parsear_archivo(ruta)
        analiza(ast)
        ir = a_ir(ast)
        salidas = {'ir': ir, 'c': c_de_ir(ir), 'llvm': llvm_de_ir(ir)}
        actual[nombre] = {
            k: {'sha256': hashlib.sha256(v.encode('utf-8')).hexdigest(),
                'len': len(v)}
            for k, v in salidas.items()
        }
    return actual


def _compara_salida(kind, actual, golden):
    malos = []
    for nombre in sorted(golden):
        if nombre not in actual:
            malos.append('%s: falta' % nombre)
            continue
        if actual[nombre].get(kind) != golden[nombre][kind]:
            malos.append('%s: %r != %r' % (
                nombre, actual[nombre].get(kind), golden[nombre][kind]))
    return malos


def main():
    pruebas = []
    pruebas.append((gen_tipos_ir.TIPO_C ==
                    {'i32': 'int32_t', 'void': 'void', 'str': 'const char*',
                     'bool': 'bool', 'f32': 'float', 'f64': 'double'},
                    'TIPO_C exacto'))
    pruebas.append((gen_tipos_ir.PRIMITIVOS_BASE ==
                    ('i32', 'f32', 'f64', 'bool', 'str', 'void') and
                    gen_tipos_ir.PRIMITIVOS_IR ==
                    ('i32', 'f32', 'f64', 'bool', 'str', 'void', 'fn'),
                    'primitivos base e IR exactos'))
    pruebas.append((gen_tipos_ir.TIPO_LLVM.get('f16') == 'half' and
                    gen_tipos_ir.TIPO_LLVM.get('u8') == 'i8' and
                    gen_tipos_ir.TIPO_LLVM.get('fn') == 'ptr' and
                    gen_tipos_ir.TIPO_LLVM.get('i32') == 'i32',
                    'tipos LLVM y GPU/cuantizacion exactos'))
    pruebas.append((gen_tipos_ir.nombre_ir_tipo(('option', 'i32')) ==
                    'Option__i32' and
                    gen_tipos_ir.nombre_ir_tipo(('result', 'i32', 'str')) ==
                    'Result__i32__str' and
                    gen_tipos_ir.info_array_ir('array__array__i32__2__4') ==
                    ('array__i32__2', 4) and
                    gen_tipos_ir.info_array_tipo('array:i32:3',
                                                 permitir_legado=True) ==
                    ('i32', 3) and
                    gen_tipos_ir.tipo_a_c('Caja', {'Caja': []}) == 'Caja' and
                    gen_tipos_ir.tipo_a_llvm('Caja', {'Caja': []}) == '%Caja',
                    'helpers de nombres, arrays y traduccion'))
    abierto = {'array': 'i32', 'n': None}
    abierto_anid = {'array': {'array': 'i32', 'n': 2}, 'n': None}
    fijo_de_abierto = {'array': {'array': 'i32', 'n': None}, 'n': 2}
    err_ir = False
    try:
        gen_tipos_ir.nombre_ir_tipo(abierto)
    except gen_tipos_ir.ErrorTipoInvalido as e:
        err_ir = 'longitud fija' in str(e)
    err_arr = False
    try:
        gen_tipos_ir.nombre_array_ir('i32', None)
    except gen_tipos_ir.ErrorTipoInvalido:
        err_arr = True
    pruebas.append((gen_tipos_ir.nombre_tipo(abierto) == '[i32]' and
                    gen_tipos_ir.mangle_tipo(abierto) == 'array_i32_open' and
                    gen_tipos_ir.mangle_tipo(abierto_anid) ==
                    'array_array_i32_2_open' and
                    gen_tipos_ir.mangle_tipo(abierto_anid) !=
                    gen_tipos_ir.mangle_tipo(fijo_de_abierto) and err_ir and err_arr,
                    'arrays abiertos sin __None ni colisiones de mangle'))
    pruebas.append((gen_c.TIPO_C is gen_tipos_ir.TIPO_C and
                    gen_llvm.TIPO is gen_tipos_ir.TIPO_LLVM and
                    gen_ir.PRIMITIVOS == gen_tipos_ir.PRIMITIVOS_BASE and
                    gen_verificador.PRIMITIVOS == gen_tipos_ir.PRIMITIVOS_IR and
                    gen_opt._cabe_i32 is gen_tipos_ir.cabe_i32 and
                    gen_tipos_comun.TIPO_C is gen_tipos_ir.TIPO_C and
                    gen_tipos_comun.info_array_ir is gen_tipos_ir.info_array_ir,
                    'consumidores y compatibilidad usan la fuente unica'))

    golden = json.load(open(GOLDEN, encoding='utf-8'))
    actual = _huellas_actuales()
    pruebas.append((sorted(actual) == sorted(golden),
                    'mismos %d programas validos en la linea base' % len(golden)))
    for kind, etiqueta in (('ir', 'IR'), ('c', 'C'), ('llvm', 'LLVM')):
        malos = _compara_salida(kind, actual, golden)
        pruebas.append((not malos,
                        'salida %s identica en %d/%d programas (sha256 y longitud)%s'
                        % (etiqueta, len(golden) - len(malos), len(golden),
                           ('; ' + malos[0]) if malos else '')))

    fallos = 0
    for ok, detalle in pruebas:
        if ok:
            print('OK     %s' % detalle)
        else:
            fallos += 1
            print('FALLO  %s' % detalle)
    print()
    print('Tipos IR: %d pruebas · %d fallos' % (len(pruebas), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
