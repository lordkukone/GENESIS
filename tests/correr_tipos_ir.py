# -*- coding: utf-8 -*-
"""GENESIS - pruebas de mapas de tipos unificados en gen_tipos_ir.

Comprueba la API comun y compara las huellas SHA-256 y longitudes de la IR,
el C y el LLVM generados para los programas validos contra la linea base
guardada en tests/golden_tipos_ir.json.

Uso:
  python correr_tipos_ir.py                  # pruebas y comparacion
  python correr_tipos_ir.py --comparar-golden # diff detallado sin escribir
  python correr_tipos_ir.py --regenerar-golden # escribe ...nuevo.json + diff
  python correr_tipos_ir.py --revisar-golden  # revisa el candidato vs golden
  python correr_tipos_ir.py --aplicar-golden  # aplica el candidato revisado
"""
import difflib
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
CANDIDATO = os.path.join(RAIZ, 'golden_tipos_ir.nuevo.json')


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
        salidas = {'ir': ir, 'c': c_de_ir(ir),
                   'llvm': llvm_de_ir(ir, posix=False),
                   'llvm_posix': llvm_de_ir(ir, posix=True)}
        actual[nombre] = {
            k: {'sha256': hashlib.sha256(v.encode('utf-8')).hexdigest(),
                'len': len(v)}
            for k, v in salidas.items()
        }
    return actual


def _compara_salida(kind, actual, golden):
    malos = []
    campos = ('llvm', 'llvm_posix') if kind == 'llvm' else (kind,)
    for nombre in sorted(golden):
        if nombre not in actual:
            malos.append('%s: falta' % nombre)
            continue
        for campo in campos:
            if actual[nombre].get(campo) != golden[nombre].get(campo):
                etiqueta = nombre if campo == 'llvm' else '%s [%s]' % (
                    nombre, campo)
                malos.append('%s: %r != %r' % (
                    etiqueta, actual[nombre].get(campo),
                    golden[nombre].get(campo)))
    return malos


def _serializa(datos):
    return json.dumps(datos, indent=2, sort_keys=True,
                      ensure_ascii=False) + '\n'


def _lee_json(ruta):
    with open(ruta, encoding='utf-8') as f:
        return json.load(f)


def _escribe_json(ruta, datos):
    with open(ruta, 'w', encoding='utf-8', newline='\n') as f:
        f.write(_serializa(datos))


def _diffs(actual, golden):
    cambios = []
    for nombre in sorted(set(actual) | set(golden)):
        if nombre not in golden:
            cambios.append('%s: anadido' % nombre)
            continue
        if nombre not in actual:
            cambios.append('%s: eliminado' % nombre)
            continue
        for kind in ('ir', 'c', 'llvm', 'llvm_posix'):
            viejo = golden[nombre].get(kind)
            nuevo = actual[nombre].get(kind)
            if viejo != nuevo:
                cambios.append('%s %s: len %s -> %s, sha256 %s -> %s' % (
                    nombre, kind,
                    viejo.get('len') if viejo else None,
                    nuevo.get('len') if nuevo else None,
                    viejo.get('sha256') if viejo else None,
                    nuevo.get('sha256') if nuevo else None))
    return cambios


def _imprime_diff(golden, datos):
    viejo = _serializa(golden).splitlines()
    nuevo = _serializa(datos).splitlines()
    lineas = list(difflib.unified_diff(
        viejo, nuevo, fromfile='tests/golden_tipos_ir.json',
        tofile='tests/golden_tipos_ir.nuevo.json', lineterm=''))
    if not lineas:
        print('Diff vacio: el golden no cambia.')
        return
    for linea in lineas:
        print(linea)


def _gestiona_golden(accion):
    actual = _huellas_actuales()
    golden = _lee_json(GOLDEN) if os.path.exists(GOLDEN) else {}
    if accion == 'comparar':
        cambios = _diffs(actual, golden)
        if not cambios:
            print('Golden identico: %d programas, IR/C/LLVM sin cambios.'
                  % len(actual))
            return 0
        print('Golden distinto: %d programas en la generacion actual.'
              % len(actual))
        for cambio in cambios:
            print('CAMBIO %s' % cambio)
        return 1
    if accion == 'regenerar':
        _escribe_json(CANDIDATO, actual)
        print('Candidato escrito: tests/golden_tipos_ir.nuevo.json '
              '(%d programas)' % len(actual))
        print('El golden actual NO se ha modificado.')
        _imprime_diff(golden, actual)
        return 0
    if accion == 'revisar':
        if not os.path.exists(CANDIDATO):
            print('FALLA: no existe tests/golden_tipos_ir.nuevo.json; '
                  'ejecuta primero --regenerar-golden.')
            return 1
        _imprime_diff(golden, _lee_json(CANDIDATO))
        return 0
    if accion == 'aplicar':
        if not os.path.exists(CANDIDATO):
            print('FALLA: no existe tests/golden_tipos_ir.nuevo.json; '
                  'ejecuta primero --regenerar-golden y revisa el diff.')
            return 1
        candidato = _lee_json(CANDIDATO)
        if candidato != actual:
            print('FALLA: el candidato no coincide con la generacion actual; '
                  'vuelve a ejecutar --regenerar-golden y revisa el diff.')
            return 1
        cambios = _diffs(actual, golden)
        if not cambios:
            os.remove(CANDIDATO)
            print('Sin cambios: tests/golden_tipos_ir.json ya es identico; '
                  'candidato eliminado.')
            return 0
        _escribe_json(GOLDEN, candidato)
        os.remove(CANDIDATO)
        print('Golden actualizado: tests/golden_tipos_ir.json (%d programas, '
              '%d cambios).' % (len(actual), len(cambios)))
        return 0
    raise ValueError(accion)


def main():
    opciones = {
        '--comparar-golden': 'comparar',
        '--regenerar-golden': 'regenerar',
        '--revisar-golden': 'revisar',
        '--aplicar-golden': 'aplicar',
    }
    argumentos = sys.argv[1:]
    acciones = [opciones[a] for a in argumentos if a in opciones]
    desconocidos = [a for a in argumentos if a not in opciones]
    if desconocidos:
        print('Argumentos no reconocidos: %s' % ' '.join(desconocidos))
        print('Uso: python correr_tipos_ir.py [--comparar-golden | '
              '--regenerar-golden | --revisar-golden | --aplicar-golden]')
        return 2
    if len(acciones) > 1:
        print('Elige solo una accion de golden.')
        return 2
    if acciones:
        return _gestiona_golden(acciones[0])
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

    golden = _lee_json(GOLDEN)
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
