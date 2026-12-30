# -*- coding: utf-8 -*-
"""GENESIS - pruebas de los pases reales sobre SSA (SCCP, CSE/GVN y su integracion).

Cubre:
  - SCCP: propagacion por phi y ramas, plegado de brfalse constante,
    eliminacion de bloques inalcanzables y limpieza de phis huerfanos;
  - CSE/GVN: constantes y expresiones repetidas, conmutatividad, dominancia,
    conservacion de phis/llamadas y de una division con panico dominante;
  - integracion en optimiza_ssa y salida identica C / LLVM / SSA-opt+LLVM.
Uso: PYTHONDONTWRITEBYTECODE=1 python tests/correr_pases_ssa.py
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
from gen_parser import parsear  # noqa: E402
from gen_tipos import analiza  # noqa: E402
from gen_efectos import analiza_efectos  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_ssa import a_ssa  # noqa: E402
from gen_c import c_de_ir  # noqa: E402
from gen_llvm import llvm_de_ir  # noqa: E402
from gen_opt import optimiza  # noqa: E402
from gen_opt_ssa import (  # noqa: E402
    sccp_ssa, propaga_constantes_ssa, cse_ssa, optimiza_ssa,
    propaga_alias_ssa, aplica_egraph_ssa, resumen_ssa)
from gen_verificador import verificar_ir  # noqa: E402

from gen_entorno import gcc_path, clang_path, path_de, path_con, entorno_toolchain, flags_libm  # noqa: E402
GCC = gcc_path()
CLANG = clang_path()
from gen_entorno import entorno_toolchain  # noqa: E402
ENV = entorno_toolchain()


def prepara_ssa(fuente):
    ast = parsear(fuente)
    analiza(ast)
    efectos = analiza_efectos(ast)
    ir = a_ir(ast)
    return ast, efectos, ir, a_ssa(ir)


def compila_ejecuta(codigo, ext, compilador, nombre):
    d = tempfile.mkdtemp(prefix='genesis_pases_')
    try:
        src = os.path.join(d, nombre + ext)
        exe = os.path.join(d, nombre + '.exe')
        with open(src, 'w', encoding='utf-8') as f:
            f.write(codigo)
        r = subprocess.run([compilador, src, '-o', exe] + flags_libm(),
                           capture_output=True, text=True, env=ENV)
        if r.returncode != 0:
            return None, 'compilacion: ' + (r.stderr or '')[:260]
        r = subprocess.run([exe], capture_output=True, text=True)
        return r.returncode, r.stdout
    finally:
        shutil.rmtree(d, ignore_errors=True)


def prueba_sccp():
    ssa = '''fn f(x: i32) -> i32 {
    %t1 = const 0
    %t2 = const 1
    %t3 = > %t1, %t2
    brfalse %t3, .L2
.L1:
    %t4 = + %x, %t2
    jump .L3
.L2:
    %t5 = - %x, %t2
    jump .L3
.L3:
    %t6 = phi i32 .L1: %t4, .L2: %t5
    ret %t6
}'''
    salida, cambios = sccp_ssa(ssa)
    ok = (cambios > 0 and '%t3 = boolconst 0' in salida
          and 'brfalse' not in salida and 'jump .L2' in salida
          and '.L1:' not in salida and '= phi' not in salida
          and '%t6 = alias %t5' in salida
          and verificar_ir(salida, exigir_ssa=True) == [])
    yield ('SCCP pliega brfalse falso y elimina bloque muerto', ok,
           'cambios=%d salida=%r' % (cambios, salida))

    ssa_true = '''fn f(x: i32) -> i32 {
    %t1 = const 2
    %t2 = const 1
    %t3 = > %t1, %t2
    brfalse %t3, .L2
.L1:
    %t4 = + %x, %t2
    jump .L3
.L2:
    %t5 = - %x, %t2
    jump .L3
.L3:
    %t6 = phi i32 .L1: %t4, .L2: %t5
    ret %t6
}'''
    salida_t, cambios_t = sccp_ssa(ssa_true)
    ok_t = (cambios_t > 0 and 'brfalse' not in salida_t
            and 'jump .L1' in salida_t and '.L2:' not in salida_t
            and '%t6 = alias %t4' in salida_t
            and verificar_ir(salida_t, exigir_ssa=True) == [])
    yield ('SCCP pliega brfalse verdadero y conserva el camino', ok_t,
           'cambios=%d salida=%r' % (cambios_t, salida_t))

    ssa_inc = '''fn f(x: i32) -> i32 {
    %t1 = const 0
    %t2 = > %x, %t1
    brfalse %t2, .L2
.L1:
    %t4 = + %x, %t1
    jump .L3
.L2:
    %t5 = - %x, %t1
    jump .L3
.L3:
    %t6 = phi i32 .L1: %t4, .L2: %t5
    ret %t6
}'''
    salida_i, cambios_i = sccp_ssa(ssa_inc)
    ok_i = (cambios_i == 0 and 'brfalse %t2, .L2' in salida_i
            and '.L1:' in salida_i and '.L2:' in salida_i
            and '= phi i32 .L1: %t4, .L2: %t5' in salida_i
            and verificar_ir(salida_i, exigir_ssa=True) == [])
    yield ('SCCP conserva rama con parametro desconocido', ok_i,
           'cambios=%d' % cambios_i)

    ssa_phi = '''fn f(x: i32) -> i32 {
    %t1 = const 5
    %t2 = > %x, %t1
    brfalse %t2, .L2
.L1:
    jump .L3
.L2:
    jump .L3
.L3:
    %t3 = phi i32 .L1: %t1, .L2: %t1
    ret %t3
}'''
    salida_p, cambios_p = sccp_ssa(ssa_phi)
    ok_p = (cambios_p > 0 and '%t3 = const 5' in salida_p
            and '= phi' not in salida_p
            and verificar_ir(salida_p, exigir_ssa=True) == [])
    yield ('SCCP propaga constante a traves de phi', ok_p,
           'cambios=%d salida=%r' % (cambios_p, salida_p))

    ssa_bucle = '''fn colgado() -> i32 {
    jump .L1
.L1:
    %t1 = boolconst 1
    brfalse %t1, .L2
.B1:
    jump .L1
.L2:
    %t2 = const 0
    ret %t2
}'''
    salida_b, cambios_b = sccp_ssa(ssa_bucle)
    ok_b = (cambios_b == 0 and salida_b == ssa_bucle
            and verificar_ir(salida_b, exigir_ssa=True) == [])
    yield ('SCCP no deja funcion no void sin ret (while true)', ok_b,
           'cambios=%d salida=%r' % (cambios_b, salida_b))

    fuente = '''module t;
fn falla() -> i32 { panic("boom"); }
fn main() -> i32 {
    if false { falla(); }
    return 0;
}
'''
    ast, efectos, ir, ssa = prepara_ssa(fuente)
    opt = optimiza_ssa(ssa, efectos=efectos)
    ok_r = ('call falla(' in opt
            and verificar_ir(opt, exigir_ssa=True, efectos=efectos) == [])
    yield ('SCCP conserva llamada con panico en rama constante muerta', ok_r,
           opt)

    ssa_lit = '''fn f(x: i32) -> f32 {
    %t1 = const 0
    %t2 = boolconst 0
    brfalse %t2, .L2
.L1:
    jump .L3
.L2:
    jump .L3
.L3:
    %t4 = phi f32 .L1: 1.5, .L2: 1.5
    ret %t4
}'''
    salida_l, cambios_l = sccp_ssa(ssa_lit)
    ok_l = (cambios_l > 0 and '= phi' not in salida_l
            and '%t4 = fconst 1.5' in salida_l
            and verificar_ir(salida_l, exigir_ssa=True) == [])
    yield ('SCCP limpia phi de literal con predecesor muerto', ok_l,
           'cambios=%d salida=%r' % (cambios_l, salida_l))

    ssa_pan = '''fn f() -> i32 {
    %t1 = boolconst 0
    %t2 = boolconst 1
    brfalse %t1, .D
.L:
    assert %t2
    %t3 = const 1
    ret %t3
.D:
    %t4 = const 2
    ret %t4
}'''
    salida_pan, cambios_pan = sccp_ssa(ssa_pan)
    ok_pan = (cambios_pan == 0 and 'brfalse %t1, .D' in salida_pan
              and 'assert %t2' in salida_pan
              and verificar_ir(salida_pan, exigir_ssa=True) == [])
    yield ('SCCP conserva rama muerta con panico', ok_pan,
           'cambios=%d salida=%r' % (cambios_pan, salida_pan))

    ssa_io = '''fn f() -> i32 {
    %t1 = boolconst 0
    brfalse %t1, .D
.L:
    %t2 = const "muerto"
    println %t2
    %t3 = const 1
    ret %t3
.D:
    %t4 = const 2
    ret %t4
}'''
    salida_io, cambios_io = sccp_ssa(ssa_io)
    ok_io = (cambios_io == 0 and 'brfalse %t1, .D' in salida_io
             and 'println %t2' in salida_io
             and verificar_ir(salida_io, exigir_ssa=True) == [])
    yield ('SCCP conserva rama muerta con efecto IO no presente en la viva',
           ok_io, 'cambios=%d salida=%r' % (cambios_io, salida_io))

    ssa_igual = '''fn f() -> i32 {
    %t1 = boolconst 1
    brfalse %t1, .L
.L:
    %t2 = const 3
    ret %t2
}'''
    salida_ig, cambios_ig = sccp_ssa(ssa_igual)
    ok_ig = (cambios_ig == 1 and 'jump .L' in salida_ig
             and 'brfalse' not in salida_ig
             and verificar_ir(salida_ig, exigir_ssa=True) == [])
    yield ('SCCP pliega brfalse cuyo destino es tambien la caida', ok_ig,
           'cambios=%d salida=%r' % (cambios_ig, salida_ig))

    import gen_pases_ssa as gp
    ssa_sin_rama = '''fn f(x: i32) -> i32 {
    %t1 = const 2
    %t2 = + 2, 3
    %t3 = > %x, %t1
    brfalse %t3, .L2
.L1:
    jump .L3
.L2:
    jump .L3
.L3:
    %t4 = phi i32 .L1: %t1, .L2: %t2
    ret %t4
}'''
    orig_cfg = gp.construir_cfg
    llamadas = [0]

    def cuenta_cfg(*args, **kwargs):
        llamadas[0] += 1
        return orig_cfg(*args, **kwargs)

    gp.construir_cfg = cuenta_cfg
    try:
        llamadas[0] = 0
        salida_sr, cambios_sr = sccp_ssa(ssa_sin_rama)
        cfg_sin_rama = llamadas[0]
        llamadas[0] = 0
        sccp_ssa(ssa)
        cfg_con_rama = llamadas[0]
    finally:
        gp.construir_cfg = orig_cfg
    ok_cfg = (cambios_sr == 1 and cfg_sin_rama == 1 and cfg_con_rama == 2
              and '%t2 = const 5' in salida_sr
              and 'brfalse %t3, .L2' in salida_sr
              and verificar_ir(salida_sr, exigir_ssa=True) == [])
    yield ('SCCP reutiliza el CFG cuando ninguna rama cambia', ok_cfg,
           'cambios=%d cfg_sin_rama=%d cfg_con_rama=%d salida=%r' % (
               cambios_sr, cfg_sin_rama, cfg_con_rama, salida_sr))


def prueba_phi_constantes_equivalentes():
    ssa = '''fn f(x: i32) -> i32 {
    %t1 = const 7
    %t2 = const 7
    %t3 = > %x, %t1
    brfalse %t3, .L2
.L1:
    jump .L3
.L2:
    jump .L3
.L3:
    %t4 = phi i32 .L1: %t1, .L2: %t2
    ret %t4
}'''
    salida, cambios = propaga_alias_ssa(ssa)
    ok = (cambios == 1 and '%t4 = const 7' in salida
          and '= phi' not in salida
          and verificar_ir(salida, exigir_ssa=True) == [])
    yield ('SSA colapsa phi de constantes equivalentes en temporales distintos',
           ok, 'cambios=%d salida=%r' % (cambios, salida))

    ssa_f = '''fn f(x: i32) -> f32 {
    %t1 = fconst 1.0
    %t2 = fconst 1.00
    %t3 = > %x, %x
    brfalse %t3, .L2
.L1:
    jump .L3
.L2:
    jump .L3
.L3:
    %t4 = phi f32 .L1: %t1, .L2: %t2
    ret %t4
}'''
    salida_f, cambios_f = propaga_alias_ssa(ssa_f)
    ok_f = (cambios_f == 1 and '%t4 = fconst 1.0' in salida_f
            and '= phi' not in salida_f
            and verificar_ir(salida_f, exigir_ssa=True) == [])
    yield ('SSA colapsa phi de fconst equivalentes en temporales distintos',
           ok_f, 'cambios=%d salida=%r' % (cambios_f, salida_f))

    ssa_neg = '''fn f(x: i32) -> i32 {
    %t1 = const 7
    %t2 = const 8
    %t3 = > %x, %t1
    brfalse %t3, .L2
.L1:
    jump .L3
.L2:
    jump .L3
.L3:
    %t4 = phi i32 .L1: %t1, .L2: %t2
    ret %t4
}'''
    salida_n, cambios_n = propaga_alias_ssa(ssa_neg)
    ok_n = (cambios_n == 0
            and '%t4 = phi i32 .L1: %t1, .L2: %t2' in salida_n
            and verificar_ir(salida_n, exigir_ssa=True) == [])
    yield ('SSA conserva phi con constantes distintas en temporales',
           ok_n, 'cambios=%d salida=%r' % (cambios_n, salida_n))


def prueba_cse():
    ssa = '''fn h(x: i32) -> i32 {
    %t1 = const 2
    %t2 = + %x, %t1
    %t3 = const 2
    %t4 = + %x, %t3
    %t5 = + %t2, %t4
    ret %t5
}'''
    salida, cambios = cse_ssa(ssa)
    ok = (cambios == 1 and '%t3 = alias %t1' in salida
          and verificar_ir(salida, exigir_ssa=True) == [])
    yield ('CSE elimina constante duplicada en el mismo bloque', ok,
           'cambios=%d salida=%r' % (cambios, salida))

    ssa_com = '''fn h(a: i32, b: i32) -> i32 {
    %t1 = + %a, %b
    %t2 = + %b, %a
    %t3 = + %t1, %t2
    ret %t3
}'''
    salida_c, cambios_c = cse_ssa(ssa_com)
    ok_c = (cambios_c == 1 and '%t2 = alias %t1' in salida_c
            and verificar_ir(salida_c, exigir_ssa=True) == [])
    yield ('CSE reconoce suma conmutativa', ok_c,
           'cambios=%d salida=%r' % (cambios_c, salida_c))

    ssa_dom = '''fn f(x: i32) -> i32 {
    %t1 = const 2
    %t2 = + %x, %t1
    %t3 = > %x, %t1
    brfalse %t3, .L2
.L1:
    %t4 = + %x, %t1
    %t5 = + %t4, %t2
    ret %t5
.L2:
    %t6 = + %x, %t1
    ret %t6
}'''
    salida_d, cambios_d = cse_ssa(ssa_dom)
    ok_d = (cambios_d == 2 and '%t4 = alias %t2' in salida_d
            and '%t6 = alias %t2' in salida_d
            and verificar_ir(salida_d, exigir_ssa=True) == [])
    yield ('CSE reutiliza expresion dominante en dos ramas', ok_d,
           'cambios=%d salida=%r' % (cambios_d, salida_d))

    ssa_herm = '''fn f(x: i32) -> i32 {
    %t1 = const 1
    %t2 = > %x, %t1
    brfalse %t2, .L2
.L1:
    %t3 = + %x, %t1
    jump .L3
.L2:
    %t4 = + %x, %t1
    jump .L3
.L3:
    %t5 = phi i32 .L1: %t3, .L2: %t4
    ret %t5
}'''
    salida_h, cambios_h = cse_ssa(ssa_herm)
    ok_h = (cambios_h == 0 and 'alias' not in salida_h
            and '%t3 = + %x, %t1' in salida_h
            and '%t4 = + %x, %t1' in salida_h
            and verificar_ir(salida_h, exigir_ssa=True) == [])
    yield ('CSE no cruza ramas hermanas sin dominancia', ok_h,
           'cambios=%d salida=%r' % (cambios_h, salida_h))

    ssa_div = '''fn f(a: i32, b: i32) -> i32 {
    %t1 = / %a, %b
    %t2 = / %a, %b
    %t3 = + %t1, %t2
    ret %t3
}'''
    salida_v, cambios_v = cse_ssa(ssa_div)
    ok_v = (cambios_v == 1 and salida_v.count(' = / ') == 1
            and '%t2 = alias %t1' in salida_v
            and verificar_ir(salida_v, exigir_ssa=True) == [])
    yield ('CSE conserva la division dominante y aliasa la repetida', ok_v,
           'cambios=%d salida=%r' % (cambios_v, salida_v))

    ssa_call = '''fn f(x: i32) -> i32 {
    %t1 = call g(%x)
    %t2 = call g(%x)
    %t3 = + %t1, %t2
    ret %t3
}'''
    salida_ll, cambios_ll = cse_ssa(ssa_call)
    ok_ll = (cambios_ll == 0 and salida_ll.count('call g') == 2
             and 'alias' not in salida_ll)
    yield ('CSE no elimina llamadas', ok_ll,
           'cambios=%d salida=%r' % (cambios_ll, salida_ll))


def prueba_integracion_ramas():
    fuente = '''module t;
fn main() -> i32 {
    if 1 + 1 == 2 {
        println("si");
    } else {
        println("no");
    }
    let x = 2;
    if x == 2 { println("x2"); } else { println("x3"); }
    return 0;
}
'''
    ast, efectos, ir, ssa = prepara_ssa(fuente)
    opt = optimiza_ssa(ssa, efectos=efectos)
    ok = (verificar_ir(opt, exigir_ssa=True, efectos=efectos) == []
          and 'brfalse' not in opt and 'const "no"' not in opt
          and 'const "x3"' not in opt and 'const "si"' in opt
          and 'const "x2"' in opt
          and resumen_ssa(opt)['lineas'] < resumen_ssa(ssa)['lineas'])
    yield ('optimiza_ssa pliega ramas constantes reales', ok,
           'ssa=%d opt=%d' % (resumen_ssa(ssa)['lineas'],
                              resumen_ssa(opt)['lineas']))
    codigos = [
        ('C', c_de_ir(optimiza(ir)), '.c', GCC),
        ('LLVM', llvm_de_ir(ssa), '.ll', CLANG),
        ('SSA-opt', llvm_de_ir(opt), '.ll', CLANG),
    ]
    res = []
    for nombre, codigo, ext, comp in codigos:
        res.append((nombre, compila_ejecuta(codigo, ext, comp,
                                            'ramas_' + nombre)))
    ok_ej = all(r == (0, 'si\nx2\n') for _, r in res)
    yield ('ramas constantes: C == LLVM == SSA-opt', ok_ej, repr(res))


def prueba_integracion_cse():
    fuente = '''module t;
fn calc(a: i32, b: i32) -> i32 {
    let x = a + b;
    if x > 100 { return x + (a + b); }
    let y = a + b;
    return y + (a + b);
}
fn main() -> i32 {
    println("{}", calc(4, 5));
    return 0;
}
'''
    ast, efectos, ir, ssa = prepara_ssa(fuente)
    opt = optimiza_ssa(ssa, efectos=efectos)
    m_raw = re.search(r'fn calc\(.*?\n(.*?)\n}', ssa, re.S)
    m_opt = re.search(r'fn calc\(.*?\n(.*?)\n}', opt, re.S)
    raw_calc = m_raw.group(1) if m_raw else ''
    opt_calc = m_opt.group(1) if m_opt else ''
    ok = (verificar_ir(opt, exigir_ssa=True, efectos=efectos) == []
          and opt_calc.count(' = + ') < raw_calc.count(' = + ')
          and 'alias' not in opt_calc
          and 'call calc' in opt)
    yield ('optimiza_ssa aplica CSE en funcion con ramas', ok,
           'plus raw=%d opt=%d' % (raw_calc.count(' = + '),
                                   opt_calc.count(' = + ')))
    res = []
    for nombre, codigo, ext, comp in (
            ('C', c_de_ir(optimiza(ir)), '.c', GCC),
            ('LLVM', llvm_de_ir(ssa), '.ll', CLANG),
            ('SSA-opt', llvm_de_ir(opt), '.ll', CLANG)):
        res.append((nombre, compila_ejecuta(codigo, ext, comp,
                                            'cse_' + nombre)))
    ok_ej = all(r == (0, '18\n') for _, r in res)
    yield ('CSE en calc: C == LLVM == SSA-opt', ok_ej, repr(res))


def prueba_integracion_corpus():
    nombres = ('bucle_for.gen', 'bucle_while.gen', 'anidado.gen',
               'floats.gen', 'structs.gen', 'arrays.gen', 'match_simple.gen')
    fallos = []
    reducciones = []
    for nombre in nombres:
        ruta = os.path.join(RAIZ, 'programas', nombre)
        texto = open(ruta, encoding='utf-8').read()
        try:
            ast = parsear(texto)
            analiza(ast)
            efectos = analiza_efectos(ast)
            ir = a_ir(ast)
            ssa = a_ssa(ir)
            opt = optimiza_ssa(ssa, efectos=efectos, inline=False)
            ds = verificar_ir(opt, exigir_ssa=True, efectos=efectos)
            n_raw = resumen_ssa(ssa)['lineas']
            n_opt = resumen_ssa(opt)['lineas']
            if ds or n_opt > n_raw:
                fallos.append('%s ds=%d lines=%d->%d' % (
                    nombre, len(ds), n_raw, n_opt))
            reducciones.append(n_opt - n_raw)
        except Exception as e:  # noqa: BLE001
            fallos.append('%s: %s' % (nombre, str(e)[:120]))
    yield ('optimiza_ssa sobre corpus real conserva SSA y efectos',
           not fallos, '; '.join(fallos) or
           'reduccion lineas=%r' % (reducciones,))


def prueba_api():
    yield ('alias publico propaga_constantes_ssa == sccp_ssa',
           propaga_constantes_ssa is sccp_ssa, 'ok')
    ssa = 'fn main() -> i32 {\n    %t1 = const 7\n    ret %t1\n}\n'
    r = resumen_ssa(ssa)
    yield ('resumen_ssa cuenta lineas, funciones y retorno',
           r['lineas'] == 2 and r['funciones'] == 1, repr(r))
    ssa_alias = ('fn main() -> i32 {\n    %t1 = const 7\n'
                 '    %t2 = + %t1, %t1\n    %t3 = + %t1, %t1\n'
                 '    %t4 = + %t2, %t3\n    ret %t4\n}\n')
    opt = optimiza_ssa(ssa_alias, inline=False)
    ok = (verificar_ir(opt, exigir_ssa=True) == []
          and '= const 28' in opt and ' = + ' not in opt
          and '= alias' not in opt)
    yield ('optimiza_ssa combina SCCP, CSE y alias en punto fijo', ok,
           opt)
    ssa_eg = '''fn f(x: i32) -> i32 {
    %t1 = const 0
    %t2 = + 5, %t1
    ret %t2
}'''
    salida_eg, cambios_eg = aplica_egraph_ssa(ssa_eg)
    ok_eg = (cambios_eg == 1 and '%t2 = const 5' in salida_eg
             and 'alias 5' not in salida_eg
             and verificar_ir(salida_eg, exigir_ssa=True) == [])
    yield ('SSA e-graph simplifica sin aliasar literales', ok_eg,
           'cambios=%d salida=%r' % (cambios_eg, salida_eg))


def main():
    pruebas = []
    for fn in (prueba_sccp, prueba_phi_constantes_equivalentes, prueba_cse,
               prueba_integracion_ramas,
               prueba_integracion_cse, prueba_integracion_corpus, prueba_api):
        pruebas.extend(fn())
    fallos = 0
    for nombre, ok, detalle in pruebas:
        if ok:
            print('OK     %s' % nombre)
        else:
            fallos += 1
            print('FALLA  %s -> %s' % (nombre, detalle))
    print('\nPases SSA: %d pruebas · %d fallos' % (len(pruebas), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
