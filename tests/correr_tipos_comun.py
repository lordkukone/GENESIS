# -*- coding: utf-8 -*-
"""GENESIS - pruebas de los tipos y mapas de tipos compartidos.

Comprueba que semantica, IR, verificador, optimizador y backends C/LLVM usan
la misma fuente de tipos y que las APIs historicas conservan su comportamiento.
Uso: python correr_tipos_comun.py
"""
import os
import sys

RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(RAIZ, '..', 'src')
sys.path.insert(0, os.path.join(SRC, 'parser'))
sys.path.insert(0, os.path.join(SRC, 'semantica'))
sys.path.insert(0, os.path.join(SRC, 'ir'))
sys.path.insert(0, os.path.join(SRC, 'compiler'))
sys.path.insert(0, os.path.join(SRC, 'tipos'))
import gen_tipos_comun as comun  # noqa: E402
import gen_tipos  # noqa: E402
import gen_ir  # noqa: E402
import gen_verificador  # noqa: E402
import gen_opt  # noqa: E402
import gen_c  # noqa: E402
import gen_llvm  # noqa: E402


def main():
    pruebas = []

    # Mapas y conjuntos exactos, sin perder entradas de ningun consumidor.
    pruebas.append((comun.PRIMITIVOS_BASE ==
                    ('i32', 'f32', 'f64', 'bool', 'str', 'void'),
                    'primitivos base exactos'))
    pruebas.append((comun.PRIMITIVOS_IR ==
                    ('i32', 'f32', 'f64', 'bool', 'str', 'void', 'fn'),
                    'primitivos IR con fn'))
    pruebas.append((comun.TIPOS_ESCALARES ==
                    ('i32', 'f32', 'f64', 'bool', 'str'),
                    'escalares exactos'))
    pruebas.append((comun.CONV_FORMATO ==
                    {'str': '%s', 'f32': '%f', 'f64': '%f', 'bool': '%d'},
                    'formatos de println exactos'))
    esperado_c = {'i32': 'int32_t', 'void': 'void', 'str': 'const char*',
                  'bool': 'bool', 'f32': 'float', 'f64': 'double'}
    pruebas.append((comun.TIPO_C == esperado_c,
                    'mapa TIPO_C exacto'))
    esperado_llvm = {
        'i32': 'i32', 'void': 'void', 'bool': 'i1', 'str': 'ptr',
        'f32': 'float', 'f64': 'double', 'fn': 'ptr', 'f16': 'half',
        'bf16': 'bfloat', 'int8': 'i8', 'u8': 'i8', 'int4': 'i8',
        'fp8': 'i8', 'nvfp4': 'i8', 'b1': 'i8', 'i3': 'i8',
    }
    pruebas.append((comun.TIPO_LLVM == esperado_llvm,
                    'mapa TIPO_LLVM exacto con tipos GPU/cuantizacion'))

    # Los modulos consumidores reexportan la misma fuente comun.
    pruebas.append((gen_c.TIPO_C is comun.TIPO_C and
                    gen_llvm.TIPO is comun.TIPO_LLVM,
                    'C y LLVM usan los mapas comunes'))
    pruebas.append((gen_ir.PRIMITIVOS == comun.PRIMITIVOS_BASE and
                    gen_ir.CONV_FORMATO is comun.CONV_FORMATO and
                    gen_verificador.PRIMITIVOS == comun.PRIMITIVOS_IR,
                    'IR y verificador usan los primitivos comunes'))
    pruebas.append((gen_tipos.info_array_ir is comun.info_array_ir and
                    gen_tipos.nombre_array_ir is comun.nombre_array_ir and
                    gen_c.info_array_ir is comun.info_array_ir and
                    gen_llvm.info_array_ir is comun.info_array_ir and
                    gen_c.registra_arrays_ir is comun.registra_arrays_ir and
                    gen_llvm.registra_arrays_ir is comun.registra_arrays_ir,
                    'helpers de arrays compartidos y reexportados'))

    # Predicados y nombres legibles/canonicos de la semantica.
    t_option = ('option', 'i32')
    t_result = ('result', 'i32', 'str')
    t_struct = ('struct', 'Caja', (t_option, 'i32'))
    t_fn = ('fn', 'i32', ('i32', 'bool'))
    t_arr = {'array': t_option, 'n': 3}
    t_arr2 = {'array': t_arr, 'n': 4}
    pruebas.append((gen_tipos._es_option(t_option) and
                    gen_tipos._es_result(t_result) and
                    gen_tipos._es_struct_generico(t_struct) and
                    gen_tipos._es_tipo_fn(t_fn) and
                    gen_tipos._es_tipo_fn('fn') and
                    gen_tipos._es_array(t_arr),
                    'predicados de tipos canonicos'))
    pruebas.append((gen_tipos._nombre_tipo(t_option) == 'Option<i32>' and
                    gen_tipos._nombre_tipo(t_result) == 'Result<i32, str>' and
                    gen_tipos._nombre_tipo(t_struct) == 'Caja<Option<i32>, i32>' and
                    gen_tipos._nombre_tipo(t_fn) == 'fn(i32, bool) -> i32' and
                    gen_tipos._nombre_tipo(t_arr) == '[Option<i32>; 3]',
                    'nombres legibles de tipos'))
    pruebas.append((gen_tipos.nombre_ir_tipo(t_option) == 'Option__i32' and
                    gen_tipos.nombre_ir_tipo(t_result) == 'Result__i32__str' and
                    gen_tipos.nombre_ir_tipo(t_struct) == 'Caja__Option__i32__i32' and
                    gen_tipos.nombre_ir_tipo(t_fn) == 'fn' and
                    gen_tipos.nombre_ir_tipo(t_arr) == 'array__Option__i32__3' and
                    gen_tipos.nombre_ir_tipo(t_arr2) ==
                    'array__array__Option__i32__3__4',
                    'nombres canonicos IR de Option/Result/structs/fn/arrays'))
    pruebas.append((gen_tipos._componente_ir('a-b c') == 'a_b_c' and
                    gen_tipos._mangle_tipo(t_option) == 'Option_i32' and
                    gen_tipos._mangle_tipo(t_arr2) ==
                    'array_array_Option_i32_3_4' and
                    gen_tipos._clave_tipo(t_arr2) ==
                    ('array', ('array', ('option', 'i32'), 3), 4),
                    'mangle, componente y clave hashable'))

    # Normalizacion de anotaciones del parser y errores de payload.
    crudo = {
        'base': 'Result',
        'generico': [{'base': 'Option', 'generico': ['i32']},
                     {'array': 'str', 'n': 2}],
    }
    pruebas.append((gen_tipos.normaliza_tipo(crudo) ==
                    ('result', ('option', 'i32'),
                     {'array': 'str', 'n': 2}),
                    'normaliza Option/Result/arrays anidados'))
    pruebas.append((gen_tipos.normaliza_tipo(
                    {'base': 'Caja', 'generico': [{'base': 'Option',
                                                   'generico': ['f64']}]}) ==
                    ('struct', 'Caja', (('option', 'f64'),)),
                    'normaliza struct generico'))
    err_void = False
    try:
        gen_tipos.normaliza_tipo(('option', 'void'))
    except gen_tipos.ErrorTipos as e:
        err_void = str(e) == 'Option no admite void como tipo interno'
    pruebas.append((err_void, 'Option rechaza void con mensaje de semantica'))
    opt_fn = gen_tipos.normaliza_tipo(('option', t_fn))
    pruebas.append((opt_fn == ('option', t_fn),
                    'Option conserva payload fn normalizado'))
    res_fn = gen_tipos.normaliza_tipo(('result', t_fn, 'str'))
    pruebas.append((res_fn == ('result', t_fn, 'str'),
                    'Result conserva payload fn normalizado'))
    err_arity = False
    try:
        gen_tipos.normaliza_tipo({'base': 'Result', 'generico': ['i32']})
    except gen_tipos.ErrorTipos as e:
        err_arity = str(e) == 'Result necesita 2 argumentos de tipo (Ok, Err)'
    pruebas.append((err_arity, 'Result conserva error de aridad'))
    err_comun = False
    try:
        comun.normaliza_tipo(('option', 'void'))
    except comun.ErrorTipoInvalido:
        err_comun = True
    pruebas.append((err_comun, 'normalizador comun rechaza payload invalido'))
    err_void = False
    try:
        gen_tipos._valida_tipo_concreto('void', None, 'prueba')
    except gen_tipos.ErrorTipos:
        err_void = True
    ok_fn = gen_tipos._valida_tipo_concreto('fn', None, 'prueba') is None
    pruebas.append((err_void and ok_fn,
                    'tipo concreto sigue rechazando void y aceptando fn'))

    # Parseo/formateo de arrays y compatibilidad con el formato heredado.
    pruebas.append((comun.nombre_array_ir('i32', 3) == 'array__i32__3' and
                    comun.info_array_ir('array__i32__0') == ('i32', 0) and
                    comun.info_array_ir('array__array__i32__2__4') ==
                    ('array__i32__2', 4),
                    'array canonico ida y vuelta'))
    invalidos = ['array__i32', 'array__i32__x', 'array____2', 'array:i32:3',
                 None, 3]
    pruebas.append((all(comun.info_array_ir(x) is None for x in invalidos),
                    'info_array_ir rechaza formas no canonicas'))
    pruebas.append((comun.info_array_tipo('array:i32:3',
                                          permitir_legado=True) == ('i32', 3) and
                    comun.info_array_tipo('array:i32:3') is None and
                    comun.info_array_tipo('array:i32', permitir_legado=True) is None and
                    gen_verificador._info_array_tipo('array:i32:3') == ('i32', 3) and
                    gen_verificador._longitud_array('array__i32__7') == 7 and
                    gen_verificador._elem_array('array__i32__7') == 'i32',
                    'verificador acepta array__ y array: heredado'))
    arrays = {}
    orden = []
    nombre = comun.registra_array_ir('array__array__i32__2__4', arrays, orden)
    pruebas.append((nombre == 'array__array__i32__2__4' and
                    orden == ['array__i32__2', 'array__array__i32__2__4'] and
                    arrays['array__array__i32__2__4'] == ('array__i32__2', 4),
                    'registro de arrays anidados en orden C/LLVM'))
    pruebas.append((comun.registra_array_ir('array__i32__2', arrays, orden) ==
                    'array__i32__2' and len(orden) == 2 and
                    comun.registra_array_ir('array__malo', arrays, orden) is None
                    and len(orden) == 2,
                    'registro de arrays idempotente y seguro'))
    arrays_ir = {}
    orden_ir = []
    comun.registra_arrays_ir(
        'slot array i32[2] %a\n%t1 = getfield %p, x ; array__array__i32__2__4',
        arrays_ir, orden_ir)
    pruebas.append((orden_ir == ['array__i32__2', 'array__array__i32__2__4'] and
                    arrays_ir['array__array__i32__2__4'] == ('array__i32__2', 4),
                    'registro de arrays desde texto IR compartido'))

    # Traduccion a C/LLVM con los mismos fallbacks que antes.
    structs = {'Caja': [('x', 'i32')]}
    pruebas.append((comun.tipo_a_c('i32') == 'int32_t' and
                    comun.tipo_a_c('str') == 'const char*' and
                    comun.tipo_a_c('Caja', structs) == 'Caja' and
                    comun.tipo_a_c('array__i32__2') == 'array__i32__2' and
                    comun.tipo_a_c('Desconocido') == 'int32_t',
                    'traduccion C y fallback identicos'))
    pruebas.append((comun.tipo_a_llvm('bool') == 'i1' and
                    comun.tipo_a_llvm('f16') == 'half' and
                    comun.tipo_a_llvm('u8') == 'i8' and
                    comun.tipo_a_llvm('fn') == 'ptr' and
                    comun.tipo_a_llvm('Caja', structs) == '%Caja' and
                    comun.tipo_a_llvm('array__i32__2') == '%array__i32__2' and
                    comun.tipo_a_llvm('Desconocido') == 'i32',
                    'traduccion LLVM y fallback identicos'))

    # Constantes y operaciones i32 compartidas por semantica, optimizador y verificador.
    pruebas.append((comun.I32_MIN == -2147483648 and
                    comun.I32_MAX == 2147483647 and
                    comun.cabe_i32(comun.I32_MIN) and
                    comun.cabe_i32(comun.I32_MAX) and
                    not comun.cabe_i32(comun.I32_MIN - 1) and
                    not comun.cabe_i32(comun.I32_MAX + 1),
                    'limites i32 exactos'))
    pruebas.append((comun.div_entera(7, 3) == 2 and
                    comun.div_entera(-7, 3) == -2 and
                    comun.div_entera(7, -3) == -2 and
                    comun.div_entera(-7, -3) == 2,
                    'division entera truncada hacia cero'))
    modulos = (gen_tipos, gen_opt, gen_verificador)
    pruebas.append((all(m.I32_MIN == comun.I32_MIN and
                        m.I32_MAX == comun.I32_MAX and
                        m._cabe_i32 is comun.cabe_i32 and
                        m._div_entera is comun.div_entera for m in modulos),
                    'semantica, optimizador y verificador comparten helpers i32'))

    fallos = 0
    for ok, detalle in pruebas:
        if ok:
            print('OK     %s' % detalle)
        else:
            fallos += 1
            print('FALLO  %s' % detalle)
    print()
    print('Tipos comunes: %d pruebas · %d fallos' % (len(pruebas), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
