# -*- coding: utf-8 -*-
"""Paridad de stage1/gen_tipos_ir.gen contra src/ir/gen_tipos_ir.py.

Comando: PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_tipos_ir.py
"""
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, 'src', 'ir'))
import gen_tipos_ir as ti  # noqa: E402

VECTORES = [
    ('i32', 'i32'),
    ('f64', 'f64'),
    ('bool', 'bool'),
    ('str', 'str'),
    ('void', 'void'),
    ('fn', 'fn'),
    ('Option<i32>', ('option', 'i32')),
    ('Result<i32, str>', ('result', 'i32', 'str')),
    ('Caja<Option<i32>, i32>', ('struct', 'Caja', (('option', 'i32'), 'i32'))),
    ('fn(i32, bool) -> i32', ('fn', 'i32', ('i32', 'bool'))),
    ('(i32, str)', ('struct', '__tupla2', ('i32', 'str'))),
    ('(i32,)', ('struct', '__tupla1', ('i32',))),
    ('[Option<i32>; 3]', {'array': ('option', 'i32'), 'n': 3}),
    ('[[Option<i32>; 3]; 4]', {'array': {'array': ('option', 'i32'), 'n': 3}, 'n': 4}),
    ('[i32]', {'array': 'i32', 'n': None}),
    ('&i32', ('ref', False, 'i32')),
    ('&mut Caja<i32>', ('ref', True, ('struct', 'Caja', ('i32',)))),
    ('Mapa<i32>', ('struct', 'Mapa', ('i32', 'i32'))),
    ('Result<Option<i32>, [str; 2]>',
     ('result', ('option', 'i32'), {'array': 'str', 'n': 2})),
    ('fn([i32; 2], &str) -> Option<f64>',
     ('fn', ('option', 'f64'),
      ({'array': 'i32', 'n': 2}, ('ref', False, 'str')))),
]

ARRAYS_MALOS = [
    'array__i32', 'array__i32__x', 'array____2', 'array:i32:3',
    'array__i32__0', 'array__array__i32__2__4', 'array:i32:3:extra',
]


def b(x):
    return '1' if x else '0'


def seguro(fn):
    try:
        r = fn()
        return '' if r is None else str(r)
    except Exception:
        return ''


def err(fn):
    try:
        fn()
        return 'SIN ERROR'
    except Exception as e:
        return str(e)


def esperado():
    out = []
    for src, py in VECTORES:
        campos = [
            src, ti.nombre_tipo(py), b(ti.es_option(py)), b(ti.es_result(py)),
            b(ti.es_struct_generico(py)), b(ti.es_tipo_fn(py)),
            b(ti.es_array(py)), b(ti.es_tupla(py)), b(ti.es_ref(py)),
            b(ti.es_primitivo(py, False)), b(ti.es_primitivo(py, True)),
            b(py in ti.TIPOS_ESCALARES), ti.mangle_tipo(py),
            seguro(lambda p=py: ti.componente_ir(p)),
            seguro(lambda p=py: ti.nombre_ir_tipo(p)),
            str(ti.clave_tipo(py))]
        out.append('T|' + '|'.join(campos))
    out.append('E|Option<void>|%s' % err(
        lambda: ti.normaliza_tipo(('option', 'void'))))
    out.append('E|Result<i32>|%s' % err(
        lambda: ti.normaliza_tipo({'base': 'Result', 'generico': ['i32']})))
    out.append('E|Result<void, i32>|%s' % err(
        lambda: ti.normaliza_tipo(('result', 'void', 'i32'))))
    out.append('E|&void|%s' % err(
        lambda: ti.normaliza_tipo({'ref': 'void', 'mut': False})))
    out.append('E|& &i32|%s' % err(
        lambda: ti.normaliza_tipo(
            {'ref': {'ref': 'i32', 'mut': False}, 'mut': False})))
    out.append('E|[i32; 0]|%s' % err(
        lambda: ti.normaliza_tipo({'array': 'i32', 'n': 0})))
    out.append('E|Option<void>|ir=%s' % err(
        lambda: ti.nombre_ir_tipo(('option', 'void'))))
    out.append('E|[i32]|ir=%s' % err(
        lambda: ti.nombre_ir_tipo({'array': 'i32', 'n': None})))
    for nm in ARRAYS_MALOS:
        a1 = ti.info_array_ir(nm)
        out.append('A|%s|%s|%s|%s' % (
            nm, b(a1 is not None), a1[0] if a1 else '', a1[1] if a1 else 0))
        a2 = ti.info_array_tipo(nm, True)
        a3 = ti.info_array_tipo(nm, False)
        out.append('AL|%s|%s|%s|%s|%s' % (
            nm, b(a2 is not None), a2[0] if a2 else '', a2[1] if a2 else 0,
            b(a3 is not None)))
    arrays, orden = {}, []
    r1 = ti.registra_array_ir('array__array__i32__2__4', arrays, orden)
    out.append('R|%s|%s' % (b(r1 is not None), r1 or ''))
    r2 = ti.registra_array_ir('array__i32__2', arrays, orden)
    out.append('R2|%s|%s|%d' % (b(r2 is not None), r2 or '', len(orden)))
    r3 = ti.registra_array_ir('array__malo', arrays, orden)
    out.append('R3|%s|%d' % (b(r3 is not None), len(orden)))
    out.append('ORD|%s' % ','.join(orden))
    arrays_ir, orden_ir = {}, []
    ti.registra_arrays_ir(
        'slot array i32[2] %a\n%t1 = getfield %p, x ; array__array__i32__2__4\n'
        '; ref__array__i32__9__1', arrays_ir, orden_ir)
    out.append('ORDIR|%s' % ','.join(orden_ir))
    structs = ('Caja',)
    ars = ('array__i32__2',)
    tipos = ['i32', 'str', 'Caja', 'array__i32__2', 'Desconocido', 'bool',
             'f16', 'u8', 'fn', 'array__f64__7', 'f64', 'void']
    for t in tipos:
        out.append('TC|%s|%s|%s' % (
            t, ti.tipo_a_c(t, structs, ars), ti.tipo_a_llvm(t, structs, ars)))
    out.append('FMT|%s|%s|%s|%s|%s' % (
        ti.CONV_FORMATO.get('str', ''), ti.CONV_FORMATO.get('f32', ''),
        ti.CONV_FORMATO.get('f64', ''), ti.CONV_FORMATO.get('bool', ''),
        ti.CONV_FORMATO.get('i32', '')))
    out.append('I32|%s|%s|%d|%d' % (
        b(ti.cabe_i32(ti.I32_MIN)), b(ti.cabe_i32(ti.I32_MAX)),
        ti.div_entera(7, 3), ti.div_entera(-7, 3)))
    out.append('I32B|%d|%d|%s|%s' % (
        ti.div_entera(7, -3), ti.div_entera(-7, -3),
        b(ti.desplazamiento_valido(0)), b(ti.desplazamiento_valido(32))))
    vals = [ti.valor_desplazamiento('<<', 1, 30),
            ti.valor_desplazamiento('<<', 1, 31),
            ti.valor_desplazamiento('>>', -8, 1),
            ti.valor_desplazamiento('<<', -1, 31)]
    campos = []
    for v in vals:
        campos.append(b(v is not None))
        campos.append(str(v if v is not None else 0))
    out.append('VD|%s' % '|'.join(campos))
    return out


def main():
    cli = os.path.join(RAIZ, 'src', 'tools', 'gen_cli.py')
    prog = os.path.join(RAIZ, 'stage1', 'gen_tipos_ir.gen')
    r = subprocess.run([sys.executable, cli, 'run', '--via', 'c', prog],
                       cwd=RAIZ, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if r.returncode != 0:
        print('FALLA gen_tipos_ir.gen rc=%d' % r.returncode)
        print(r.stderr.strip()[:1000])
        return 1
    obtenido = [l.rstrip('\r') for l in r.stdout.splitlines() if l.strip()]
    esperado_l = esperado()
    fallos = 0
    maxn = max(len(esperado_l), len(obtenido))
    for i in range(maxn):
        e = esperado_l[i] if i < len(esperado_l) else '<falta esperado>'
        o = obtenido[i] if i < len(obtenido) else '<falta salida>'
        if e != o:
            print('FALLA linea %d' % (i + 1))
            print('  py : %s' % e)
            print('  gen: %s' % o)
            fallos = fallos + 1
            if fallos >= 8:
                break
    if fallos == 0:
        print('PARIDAD EXACTA en %d lineas de tipos/arrays/mapas/i32' % len(esperado_l))
    print('TOTAL=%d FALLOS=%d' % (len(esperado_l), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
