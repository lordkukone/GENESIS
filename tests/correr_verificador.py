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
from gen_parser import parsear_archivo  # noqa: E402
from gen_tipos import ErrorTipos, analiza  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_opt import optimiza  # noqa: E402
from gen_cfg import construir_cfg, es_etiqueta  # noqa: E402
from gen_verificador import ErrorIR, exige_ir_valida, verificar_ir  # noqa: E402

CARPETA = os.path.join(RAIZ, 'programas')

MALOS = [
    ('redefinicion', '''fn main() -> i32 {
    %t1 = const 1
    %t1 = const 2
    ret %t1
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
            ir = a_ir(ast)
            ds = verificar_ir(ir)
            ds_opt = verificar_ir(optimiza(ir))
            if ds or ds_opt:
                fallos += 1
                d0 = ds[0] if ds else ds_opt[0]
                print('FALLO  %-26s %s%s' % (n, str(d0), ' (optimizada)' if not ds else ''))
            else:
                validos += 1
                print('OK     %-26s IR valida (y optimizada)' % n)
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
    print()
    print('Verificador: %d IR validas de %d · %d negativos · %d regresiones CFG · %d fallos' % (
        validos, total, len(MALOS), total_reg, fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
