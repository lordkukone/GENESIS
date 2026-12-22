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
from gen_opt import optimiza  # noqa: E402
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
]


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
    print('Verificador: %d IR validas de %d · %d fallos' % (validos, total, fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
