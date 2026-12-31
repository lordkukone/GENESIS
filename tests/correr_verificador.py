# -*- coding: utf-8 -*-
"""GENESIS - pruebas del verificador de invariantes de la IR.
1) Genera la IR de todos los programas .gen validos y exige que sea valida.
2) Comprueba que la IR mal formada se rechaza con diagnostico.
Uso: python correr_verificador.py
"""
import os
import re
import sys

RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(RAIZ, '..', 'src')
sys.path.insert(0, os.path.join(SRC, 'parser'))
sys.path.insert(0, os.path.join(SRC, 'semantica'))
sys.path.insert(0, os.path.join(SRC, 'ir'))
from gen_parser import parsear, parsear_archivo  # noqa: E402
from gen_tipos import ErrorTipos, analiza  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_efectos import analiza_efectos  # noqa: E402
from gen_ssa import a_ssa  # noqa: E402
from gen_opt import optimiza  # noqa: E402
from gen_opt_ssa import optimiza_ssa  # noqa: E402
from gen_cfg import construir_cfg, es_etiqueta  # noqa: E402
from gen_verificador import ErrorIR, exige_ir_valida, verificar_ir  # noqa: E402

CARPETA = os.path.join(RAIZ, 'programas')

MALOS = [
    ('redefinicion', '''fn main() -> i32 {
    %t1 = const 1
    %t1 = const 2
    ret %t1
}''', 'IR044'),
    ('colision_slot_temporal', '''fn main() -> i32 {
    slot i32 %t17
    %t17 = const 1
    ret %t17
}''', 'IR044'),
    ('colision_temporal_slot', '''fn main() -> i32 {
    %t17 = const 1
    slot i32 %t17
    ret %t17
}''', 'IR044'),
    ('tipo_binop', '''fn main() -> i32 {
    %t1 = boolconst 1
    %t2 = const 1
    %t3 = + %t1, %t2
    ret %t3
}''', 'IR053'),
    ('no_definido', '''fn main() -> i32 {
    %t1 = add %t9, 1
    ret %t1
}''', 'IR051'),
    ('salto_malo', '''fn main() -> i32 {
    jump .L9
}''', 'IR064'),
    ('store_incompatible', '''fn main() -> i32 {
    slot i32 %x
    %t1 = boolconst 1
    store %x, %t1
    %t2 = const 0
    ret %t2
}''', 'IR053'),
    ('ret_incorrecto', '''fn main() -> i32 {
    ret void
}''', 'IR067'),
    ('call_desconocida', '''fn main() -> i32 {
    %t1 = call noexiste()
    ret %t1
}''', 'IR073'),
    ('ssa_load_escalar', '''fn main() -> i32 {
    slot i32 %x
    %t1 = const 1
    store %x, %t1
    %t2 = load %x
    ret %t2
}''', 'IR078'),
    ('ssa_phi_tarde', '''fn main() -> i32 {
    slot i32 %x
    %t1 = const 1
    store %x, %t1
    brfalse %t1, .L1
.L2:
    %t2 = const 2
    jump .L3
.L1:
    %t3 = const 3
    jump .L3
.L3:
    %t4 = const 0
    %t5 = phi i32 .L2: %t2, .L1: %t3
    ret %t5
}''', 'IR069'),
    ('ssa_phi_pred_malo', '''fn main() -> i32 {
    %t1 = const 1
    brfalse %t1, .L1
.L2:
    %t2 = const 2
    jump .L3
.L1:
    %t3 = const 3
    jump .L3
.L3:
    %t5 = phi i32 .L2: %t2
    ret %t5
}''', 'IR072'),
    ('instruccion_invalida', '''fn main() -> i32 {
    instruccion_rara
    %t1 = const 0
    ret %t1
}''', 'IR040'),
    ('temporal_reservado', '''fn main() -> i32 {
    %x1 = const 1
    ret %x1
}''', 'IR043'),
    ('funcion_sin_bloques', '''fn vacia() -> void {
}''', 'IR084'),
    ('bloque_sin_terminador', '''fn main() -> i32 {
    %t1 = const 1
    %t2 = const 0
    ret %t2
    %t3 = const 3
}''', 'IR084'),
    ('etiqueta_duplicada', '''fn main() -> i32 {
    jump .L1
.L1:
    %t1 = const 0
    ret %t1
.L1:
    %t2 = const 1
    ret %t2
}''', 'IR087'),
    ('call_void_asignado', '''fn nada() -> void {
    ret void
}
fn main() -> i32 {
    %t1 = call nada()
    %t2 = const 0
    ret %t2
}''', 'IR088'),
    ('fcmp_predicado_malo', '''fn main() -> i32 {
    %t1 = fconst 1.0
    %t2 = fconst 2.0
    %t3 = fcmp_malo %t1, %t2
    %t4 = const 0
    ret %t4
}''', 'IR089'),
    ('ssa_phi_pred_duplicado', '''fn main() -> i32 {
    %t1 = boolconst 1
    brfalse %t1, .L1
.L2:
    %t2 = const 2
    jump .L3
.L1:
    %t3 = const 3
    jump .L3
.L3:
    %t4 = phi i32 .L2: %t2, .L2: %t3
    ret %t4
}''', 'IR090'),
    ('brfalse_sin_caida', '''fn main() -> i32 {
    jump .L1
.L1:
    %t1 = boolconst 1
    brfalse %t1, .L1
}''', 'IR091'),
    ('phi_mal_formado', '''fn main() -> i32 {
    %t1 = const 0
    %t2 = phi i32 .L1 %t1
    ret %t2
}''', 'IR040'),
    ('llamada_arg_extra', '''fn f(x: i32) -> i32 {
    ret %x
}
fn main() -> i32 {
    %t1 = const 1
    %t2 = call f(%t1, %t99)
    ret %t2
}''', 'IR051'),
    ('call_indirecto_sin_firma', '''fn main() -> void {
    slot fn %f
    call f()
    ret void
}''', 'IR093'),
    ('call_indirecto_aridad', '''fn main() -> i32 {
    slot fn %f
    firma_fn f: i32(i32)
    %t1 = call f()
    ret %t1
}''', 'IR074'),
    ('call_indirecto_tipos', '''fn main() -> i32 {
    slot fn %f
    firma_fn f: i32(i32)
    %t1 = boolconst 1
    %t2 = call f(%t1)
    ret %t2
}''', 'IR053'),
    ('setindex_fuera_limites', '''fn main() -> i32 {
    slot array i32[3] %a
    %t1 = const 1
    setindex %a, 3, %t1
    %t2 = const 0
    ret %t2
}''', 'IR094'),
    ('setindex_indice_sin_dominar', '''fn main() -> i32 {
    slot array i32[3] %a
    %t1 = const 1
    setindex %a, %t2, %t1
    %t2 = const 2
    %t3 = const 0
    ret %t3
}''', 'IR082'),
    ('getindex_literal_fuera_limites', '''fn main() -> i32 {
    slot array i32[3] %a
    %t1 = getindex %a, 3
    ret %t1
}''', 'IR095'),
    ('firma_fn_duplicada', '''fn main() -> i32 {
    slot fn %f
    firma_fn f: i32(i32)
    firma_fn f: i32(i32, i32)
    %t1 = const 0
    ret %t1
}''', 'IR096'),
    ('firma_fn_tipo_desconocido', '''fn main() -> i32 {
    slot fn %f
    firma_fn f: inventado(i32)
    %t1 = const 0
    ret %t1
}''', 'IR097'),
    ('firma_fn_parametro_void', '''fn main() -> i32 {
    slot fn %f
    firma_fn f: i32(void)
    %t1 = const 0
    ret %t1
}''', 'IR097'),
    ('firma_fn_sin_slot', '''fn main() -> i32 {
    firma_fn f: i32(i32)
    %t1 = const 0
    ret %t1
}''', 'IR098'),
    ('firma_fn_global_incompatible', '''fn doble(x: i32) -> i32 {
    ret %x
}
fn main() -> i32 {
    slot fn %f
    firma_fn f: i32(i32, i32)
    %t1 = global %doble
    store %f, %t1
    %t2 = const 0
    ret %t2
}''', 'IR099'),
    ('firma_fn_store_incompatible', '''fn aplicar(g: fn) -> i32 {
    slot fn %a
    firma_fn a: i32(i32)
    firma_fn g: i32(i32, i32)
    store %a, %g
    %t1 = const 0
    ret %t1
}
fn main() -> i32 {
    %t1 = const 0
    ret %t1
}''', 'IR099'),
    ('ssa_phi_fn_incompatible', '''fn f1(x: i32) -> i32 {
    ret %x
}
fn f2(x: i32, y: i32) -> i32 {
    ret %x
}
fn main() -> i32 {
    %t1 = boolconst 1
    brfalse %t1, .L1
.L2:
    %t2 = global %f1
    jump .L3
.L1:
    %t3 = global %f2
    jump .L3
.L3:
    %t4 = phi fn .L2: %t2, .L1: %t3
    %t5 = const 0
    ret %t5
}''', 'IR100'),
    ('ssa_slot_prohibido', '''fn main() -> i32 {
    slot i32 %x
    %t1 = const 0
    ret %t1
}''', 'IR105'),
    ('ssa_store_prohibido', '''fn main() -> i32 {
    slot i32 %x
    %t1 = const 0
    store %x, %t1
    ret %t1
}''', 'IR106'),
    ('ssa_setfield_memoria', '''struct P { x: i32 }
fn main() -> i32 {
    slot P %p
    %t1 = const 1
    setfield %p, x, %t1
    ret %t1
}''', 'IR107'),
    ('ssa_setindex_memoria', '''fn main() -> i32 {
    slot array i32[2] %a
    %t1 = const 1
    setindex %a, 0, %t1
    ret %t1
}''', 'IR107'),
    ('ssa_load_agregado', '''struct P { x: i32 }
fn main() -> i32 {
    slot P %p
    %t1 = load %p
    %t2 = getfield %t1, x
    ret %t2
}''', 'IR078'),
    ('array_sin_longitud', '''fn f(a: array__i32) -> i32 {
entry:
    %t1 = const 0
    ret %t1
}''', 'IR022'),
    ('array_longitud_None', '''fn f(a: array__i32__None) -> i32 {
entry:
    %t1 = const 0
    ret %t1
}''', 'IR022'),
    ('array_ref_longitud_None', '''fn f(a: ref__array__i32__None) -> i32 {
entry:
    %t1 = const 0
    ret %t1
}''', 'IR022'),
    ('array_struct_sin_longitud', '''struct S { a: array__i32 }
fn main() -> i32 {
entry:
    %t1 = const 0
    ret %t1
}''', 'IR012'),
]


def regresiones_cfg():
    """Casos limite de CFG y verificador sin programa .gen equivalente."""
    pruebas = []

    etiquetas = [('123:', False), ('con espacio:', False), ('.bucle_1:', True),
                 ('entry:', True), ('.L1:', True)]
    ok = all(es_etiqueta(s) is esperado for s, esperado in etiquetas)
    pruebas.append(('etiquetas_cfg', ok, 'validacion de nombres de etiqueta'))

    ir_b1 = '''fn main() -> i32 {
    %t1 = const 0
    jump .B1
.B1:
    ret %t1
    %t2 = const 1
    ret %t2
}'''
    cfg = construir_cfg(ir_b1.splitlines()[1:-1])
    nombres = [b.nombre for b in cfg.bloques]
    ds = verificar_ir(ir_b1)
    pruebas.append(('cfg_sin_colision_B1', not ds and nombres == ['entry', '.B1', '.B2'],
                    'bloques=%r' % nombres))

    ir_panic = '''fn falla() -> i32 {
    panic "fin"
}'''
    ds = verificar_ir(ir_panic)
    pruebas.append(('panic_como_terminador', not ds,
                    'panic cuenta como terminador en funcion no void'))

    ir_mem = '''fn main() -> i32 {
    %t1 = call __rt_memoria_viva()
    %t2 = const 0
    ret %t2
}'''
    oculto = bool(verificar_ir(ir_mem))
    permitido = not verificar_ir(ir_mem, pruebas_internas=True)
    pruebas.append(('helper_memoria_solo_pruebas', oculto and permitido,
                    'oculto=%s permitido=%s' % (oculto, permitido)))

    ir_etiquetas = '''fn main() -> i32 {
    %t1 = boolconst 1
    brfalse %t1, .sino
.caida:
    %t2 = const 3
    jump .hecho
.sino:
    %t3 = const 4
    jump .hecho
.hecho:
    %t4 = phi i32 .caida: %t2, .sino: %t3
    ret %t4
}'''
    ds = verificar_ir(ir_etiquetas)
    pruebas.append(('etiquetas_personalizadas', not ds,
                    'etiquetas .caida/.sino/.hecho y phi' if not ds else str(ds[0])))

    fallos = 0
    for nombre, ok, detalle in pruebas:
        if ok:
            print('OK     regresion %-22s %s' % (nombre, detalle))
        else:
            fallos += 1
            print('FALLO  regresion %-22s %s' % (nombre, detalle))
    return fallos, len(pruebas)


def regresiones_efectos():
    """Contraste opcional de efectos en IR/SSA y deteccion de divergencias."""
    pruebas = []
    fuente = '''module t;
fn puro(x: i32) -> i32 = x + 1
fn imprime(x: i32) -> i32 { println("{}", x); return x; }
fn main() -> i32 {
    let a = 0;
    let b = 0;
    puro(4);
    imprime(2);
    a / b;
    return 0;
}
'''
    ast = parsear(fuente)
    analiza(ast)
    ef = analiza_efectos(ast)
    ir = a_ir(ast)
    ssa = a_ssa(ir)
    opt = optimiza(ir, efectos=ef)
    ssa_opt = optimiza_ssa(ssa, efectos=ef)
    etapas = [
        ('IR', verificar_ir(ir, efectos=ef)),
        ('IR optimizada', verificar_ir(opt, efectos=ef)),
        ('SSA', verificar_ir(ssa, exigir_ssa=True, efectos=ef)),
        ('SSA optimizada', verificar_ir(ssa_opt, exigir_ssa=True, efectos=ef)),
    ]
    pruebas.append(('efectos consistentes en IR/SSA con y sin optimizar',
                    all(not ds for _, ds in etapas),
                    '; '.join('%s=%r' % (k, ds[:1]) for k, ds in etapas)))

    base_src = 'module t;\nfn main() -> i32 = 0\n'
    ast0 = parsear(base_src); analiza(ast0); ef0 = analiza_efectos(ast0)
    con_io = '''fn main() -> i32 {
    %t1 = const "x"
    println %t1
    %t2 = const 0
    ret %t2
}'''
    ds_io = verificar_ir(con_io, efectos=ef0)
    pruebas.append(('verificador detecta IO no previsto por efectos',
                    any(d.codigo == 'IR108' and 'io' in d.mensaje for d in ds_io),
                    str(ds_io[:2])))
    pruebas.append(('sin efectos el verificador mantiene compatibilidad',
                    verificar_ir(con_io) == [], str(verificar_ir(con_io))))

    con_arit = '''fn main() -> i32 {
    %t1 = const 6
    %t2 = const 2
    %t3 = / %t1, %t2
    %t4 = const 0
    ret %t4
}'''
    ds_arit = verificar_ir(con_arit, efectos=ef0)
    pruebas.append(('verificador detecta panico aritmetico no previsto',
                    any(d.codigo == 'IR108' and 'panico_aritmetico' in d.mensaje
                        for d in ds_arit), str(ds_arit[:2])))

    ef_min = {'funciones': {'main': {'pura': True}}}
    ds_pura = verificar_ir(con_io, efectos=ef_min)
    pruebas.append(('verificador contrasta pureza declarada',
                    any(d.codigo == 'IR109' for d in ds_pura), str(ds_pura[:2])))

    io_src = 'module t;\nfn main() -> i32 { println("hola"); return 0; }\n'
    ast_io = parsear(io_src); analiza(ast_io); ef_io = analiza_efectos(ast_io)
    ir_io = a_ir(ast_io)
    perdido = '\n'.join(l for l in ir_io.splitlines() if not l.strip().startswith('println'))
    ds_perdido = verificar_ir(perdido, efectos=ef_io)
    pruebas.append(('verificador detecta IO perdido tras un pase',
                    any(d.codigo == 'IR108' and 'io' in d.mensaje for d in ds_perdido),
                    str(ds_perdido[:2])))
    try:
        exige_ir_valida(perdido, efectos=ef_io)
        ok_exige = False
    except ErrorIR as e:
        ok_exige = any(d.codigo == 'IR108' for d in e.diagnosticos)
    pruebas.append(('exige_ir_valida propaga efectos', ok_exige, 'ok'))

    rt_src = '''module t;
fn main() -> i32 {
    let x = 3;
    rt { let z = 2 - 2; println("{}", x + z); }
    return 7;
}
'''
    ast_rt = parsear(rt_src); analiza(ast_rt)
    ef_rt = analiza_efectos(ast_rt)
    ds_rt = verificar_ir(a_ir(ast_rt), efectos=ef_rt)
    pruebas.append(('efectos consistentes en rt valido',
                    not ds_rt and ef_rt['funciones']['main']['io']
                    and ef_rt['funciones']['main']['panico_aritmetico'],
                    str(ds_rt[:2])))

    ast0 = parsear(base_src); analiza(ast0); ef0 = analiza_efectos(ast0)
    con_sint = '''fn main() -> i32 {
    %t1 = const 1
    %t2 = const 2
    %t3 = + %t1, 1
    ret %t2
}'''
    ds_sint = verificar_ir(con_sint, efectos=ef0)
    pruebas.append(('verificador exige +1 solo en funciones con for',
                    any(d.codigo == 'IR108' and 'panico_aritmetico' in d.mensaje
                        for d in ds_sint), str(ds_sint[:2])))

    cierre_src = '''module t;
fn crear() -> fn(i32) -> void {
    return |x: i32| { println("{}", x); };
}
fn main() -> i32 {
    let f = crear();
    f(4);
    return 0;
}
'''
    ast_cierre = parsear(cierre_src); analiza(ast_cierre)
    ef_cierre = analiza_efectos(ast_cierre)
    ds_cierre = verificar_ir(a_ir(ast_cierre), efectos=ef_cierre)
    prepara_io = any(n.startswith('__gen_lam') and d['io']
                     for n, d in ef_cierre['funciones'].items())
    pruebas.append(('closure con IO no contagia al creador',
                    not ds_cierre and not ef_cierre['funciones']['crear']['io']
                    and ef_cierre['funciones']['crear']['pura'] and prepara_io,
                    str(ds_cierre[:2])))
    return pruebas


def regresiones_temporales_reservados():
    """Choque entre parametros/slots tN y temporales %tN en la misma funcion."""
    pruebas = []
    # positivo: en la misma funcion, %t18 no choca con el parametro t17
    ir_ok = '''fn foo(t17: i32) -> i32 {
    %t18 = const 1
    ret %t18
}'''
    ds_ok = verificar_ir(ir_ok)
    pruebas.append(('temporal_misma_funcion_positivo',
                    not any(d.codigo in ('IR043', 'IR044') for d in ds_ok),
                    str(ds_ok[:2])))
    # negativo: en la misma funcion, %t17 choca con el parametro t17
    ir_bad = '''fn foo(t17: i32) -> i32 {
    %t17 = const 1
    ret %t17
}'''
    ds_bad = verificar_ir(ir_bad)
    pruebas.append(('temporal_misma_funcion_negativo',
                    any(d.codigo == 'IR044' for d in ds_bad),
                    str(ds_bad[:2])))
    # positivo: t17 en otra funcion (parametro o slot) no reserva %t17 en main
    ir_cross = '''fn foo(t17: i32) -> i32 {
    %t1 = const 0
    ret %t1
}
fn bar() -> i32 {
    slot i32 %t17
    %t1 = const 2
    ret %t1
}
fn main() -> i32 {
    %t17 = const 1
    ret %t17
}'''
    ds_cross = verificar_ir(ir_cross)
    pruebas.append(('temporal_otra_funcion_valido',
                    not ds_cross, str(ds_cross[:2])))
    # positivo: una funcion t17 no reserva %t17 como temporal local
    ir_fn = '''fn t17() -> i32 {
    %t1 = const 1
    ret %t1
}
fn main() -> i32 {
    %t17 = call t17()
    ret %t17
}'''
    ds_fn = verificar_ir(ir_fn)
    pruebas.append(('temporal_junto_a_funcion_t17_valido',
                    not ds_fn, str(ds_fn[:2])))
    return pruebas


def main():
    fallos = 0
    validos = 0
    total = 0
    for n in sorted(os.listdir(CARPETA)):
        if not n.endswith('.gen'):
            continue
        texto = open(os.path.join(CARPETA, n), encoding='utf-8').read()
        if re.search(r'//\s*error:', texto):
            continue
        total += 1
        try:
            ast = parsear_archivo(os.path.join(CARPETA, n))
            analiza(ast)
            efectos = analiza_efectos(ast)
            ir = a_ir(ast)
            ds = verificar_ir(ir)
            ds_ef = verificar_ir(ir, efectos=efectos)
            ds_opt = verificar_ir(optimiza(ir, efectos=efectos), efectos=efectos)
            ssa = a_ssa(ir)
            ds_ssa = verificar_ir(ssa, exigir_ssa=True, efectos=efectos)
            if ds or ds_ef or ds_opt or ds_ssa:
                fallos += 1
                d0 = (ds or ds_ef or ds_opt or ds_ssa)[0]
                print('FALLO  %-26s %s%s' % (n, str(d0), ' (optimizada)' if not ds else ''))
            else:
                validos += 1
                print('OK     %-26s IR valida (y optimizada con efectos)' % n)
        except Exception as e:
            fallos += 1
            print('FALLO  %-26s excepcion: %s' % (n, e))
    print()
    for nombre, ir, codigo in MALOS:
        ds = verificar_ir(ir, exigir_ssa=nombre.startswith('ssa_'))
        if not ds:
            fallos += 1
            print('FALLO  negativo %-18s no se detecto (%s)' % (nombre, codigo))
        elif not any(d.codigo == codigo for d in ds):
            print('AVISO  negativo %-18s detectado pero sin %s: %s' % (nombre, codigo, ds[0]))
            fallos += 1
        else:
            print('OK     negativo %-18s -> %s' % (nombre, ds[0]))
    try:
        exige_ir_valida('fn main() -> i32 { ret void }')
        fallos += 1
        print('FALLO  exige_ir_valida no lanzo ErrorIR')
    except ErrorIR:
        pass
    print()
    fallos_reg, total_reg = regresiones_cfg()
    fallos += fallos_reg
    pruebas_ef = regresiones_efectos()
    for nombre, ok, detalle in pruebas_ef:
        if ok:
            print('OK     regresion %-22s %s' % (nombre, detalle if detalle == 'ok' else ''))
        else:
            fallos += 1
            print('FALLO  regresion %-22s %s' % (nombre, detalle))
    pruebas_tn = regresiones_temporales_reservados()
    for nombre, ok, detalle in pruebas_tn:
        if ok:
            print('OK     regresion %-22s %s' % (nombre, detalle if detalle == 'ok' else ''))
        else:
            fallos += 1
            print('FALLO  regresion %-22s %s' % (nombre, detalle))
    print()
    print('Verificador: %d IR validas de %d · %d negativos · %d regresiones CFG · %d regresiones efectos · %d regresiones temporales · %d fallos' % (
        validos, total, len(MALOS), total_reg, len(pruebas_ef), len(pruebas_tn), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
