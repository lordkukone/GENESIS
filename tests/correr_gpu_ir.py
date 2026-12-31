# -*- coding: utf-8 -*-
"""GENESIS - suite de bajada de bloques gpu(...) y rt { } a la IR.

Cubre:
  - gpu(cuda) con +, -, * y gpu(tensor) bajan a gpu_map / gpu_matmul
  - rt { } valido se baja como host y rt simbolico como gpu_map rt
  - bloques gpu vacios bajan a gpu_nop y conservan el efecto gpu
  - verificador IR: acepta ops GPU validas y rechaza formas invalidas
  - efectos AST/IR coherentes; SSA, optimizador y SSA+opt conservan las ops
  - C, LLVM y SSA+LLVM compilan y ejecutan el programa en host (no-op GPU)
  - gen_cuda.genera_cuda_desde_ir reutiliza las plantillas CUDA/wmma
  - negativos semanticos de forma de los bloques GPU/RT
Uso: PYTHONDONTWRITEBYTECODE=1 python tests/correr_gpu_ir.py
"""
import os
import re
import shutil
import sys
import tempfile

RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(RAIZ, '..', 'src')
sys.path.insert(0, os.path.join(SRC, 'parser'))
sys.path.insert(0, os.path.join(SRC, 'semantica'))
sys.path.insert(0, os.path.join(SRC, 'ir'))
sys.path.insert(0, os.path.join(SRC, 'compiler'))
sys.path.insert(0, os.path.join(SRC, 'backends', 'cuda'))
sys.path.insert(0, RAIZ)
from gen_parser import parsear  # noqa: E402
from gen_tipos import ErrorTipos, analiza  # noqa: E402
from gen_efectos import analiza_efectos  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_ssa import a_ssa  # noqa: E402
from gen_opt import optimiza  # noqa: E402
from gen_opt_ssa import optimiza_ssa  # noqa: E402
from gen_verificador import (  # noqa: E402
    ErrorIR, exige_ir_valida, verificar_ir)
from gen_gpu_ir import (  # noqa: E402
    describe_gpu_block, hay_kernels_gpu, lineas_gpu_ir)
from gen_cuda import (  # noqa: E402
    busca_gpu, genera_cuda, genera_cuda_desde_ir)
from correr_diferencial import compara_vias  # noqa: E402

ENV = dict(os.environ)
ENV['PATH'] = (r'C:\msys64\mingw64\bin;C:\Program Files\LLVM\bin;'
               + ENV.get('PATH', ''))


def prepara(fuente):
    ast = parsear(fuente)
    analiza(ast)
    efectos = analiza_efectos(ast)
    ir = a_ir(ast)
    exige_ir_valida(ir, efectos=efectos)
    ir_opt = optimiza(ir, efectos=efectos)
    exige_ir_valida(ir_opt, efectos=efectos)
    ssa = a_ssa(ir_opt)
    exige_ir_valida(ssa, exigir_ssa=True, efectos=efectos)
    ssa_opt = optimiza_ssa(ssa, efectos=efectos)
    exige_ir_valida(ssa_opt, exigir_ssa=True, efectos=efectos)
    return ast, efectos, ir, ir_opt, ssa, ssa_opt


def proba(nombre, fuente, salida, linea_gpu=None, espera_gpu=True):
    try:
        ast, efectos, ir, ir_opt, ssa, ssa_opt = prepara(fuente)
        d = tempfile.mkdtemp(prefix='genesis_gpu_ir_')
        try:
            r_c, r_ll, r_ssa = compara_vias(ir_opt, d, ENV, nombre)
        finally:
            shutil.rmtree(d, ignore_errors=True)
        ok = r_c == r_ll == r_ssa == (0, salida)
        detalle = 'C=%r LLVM=%r SSA=%r' % (r_c, r_ll, r_ssa)
        if ok and linea_gpu is not None:
            ok = (linea_gpu in ir and linea_gpu in ir_opt
                  and linea_gpu in ssa and linea_gpu in ssa_opt)
            if not ok:
                detalle += ' falta %r en alguna etapa' % linea_gpu
        if ok and espera_gpu:
            ok = bool(efectos['funciones']['main'].get('gpu'))
            if not ok:
                detalle += ' efecto gpu ausente'
        if ok and not espera_gpu:
            ok = not efectos['funciones']['main'].get('gpu')
            if not ok:
                detalle += ' efecto gpu inesperado en rt host'
        if ok and linea_gpu and linea_gpu.startswith('gpu_map'):
            ok = not re.search(r'^\s*(slot|store|load)\b', ssa_opt, re.M)
            if not ok:
                detalle += ' SSA+opt conserva slot/load/store'
        return ok, nombre, detalle
    except Exception as e:  # noqa: BLE001
        return False, nombre, str(e)[:240]


def proba_error(nombre, fuente, esperado):
    try:
        ast = parsear(fuente)
        analiza(ast)
    except ErrorTipos as e:
        return esperado in str(e), nombre, str(e)[:200]
    except Exception as e:  # noqa: BLE001
        return False, nombre, 'error inesperado: %s' % str(e)[:180]
    return False, nombre, 'se esperaba error con %r' % esperado


POSITIVOS = [
    ('cuda_suma', r'''
module gpu_ir;
fn main() -> i32 {
    let v = 2 + 3;
    gpu(cuda) {
        for i in 0..1024 {
            c[i] = a[i] + b[i];
        }
    }
    println("v={}", v);
    return 0;
}
''', 'v=5\n', 'gpu_map cuda, c, a, b, 1024, +', True),
    ('cuda_resta', r'''
module gpu_ir;
fn main() -> i32 {
    let v = 9 - 4;
    gpu(cuda) {
        for i in 0..2048 {
            c[i] = a[i] - b[i];
        }
    }
    println("v={}", v);
    return 0;
}
''', 'v=5\n', 'gpu_map cuda, c, a, b, 2048, -', True),
    ('cuda_producto', r'''
module gpu_ir;
fn main() -> i32 {
    let v = 3 * 4;
    gpu(cuda) {
        for i in 0..64 {
            c[i] = a[i] * b[i];
        }
    }
    println("v={}", v);
    return 0;
}
''', 'v=12\n', 'gpu_map cuda, c, a, b, 64, *', True),
    ('tensor_matmul', r'''
module gpu_ir;
fn main() -> i32 {
    let v = 5;
    gpu(tensor) {
        c = a @ b;
    }
    println("v={}", v);
    return 0;
}
''', 'v=5\n', 'gpu_matmul tensor, c, a, b, 512', True),
    ('rt_simbolico', r'''
module gpu_ir;
fn main() -> i32 {
    let v = 1;
    rt {
        for i in 0..64 {
            c[i] = a[i] * b[i];
        }
    }
    println("rt={}", v);
    return 0;
}
''', 'rt=1\n', 'gpu_map rt, c, a, b, 64, *', True),
    ('gpu_vacio', r'''
module gpu_ir;
fn main() -> i32 {
    gpu(cuda) { }
    return 0;
}
''', '', 'gpu_nop cuda', True),
    ('rt_host_valido', r'''
module gpu_ir;
fn main() -> i32 {
    let x = 3;
    rt { let z = 2 - 2; println("{}", x + z); }
    return 0;
}
''', '3\n', None, False),
]

NEGATIVOS = [
    ('unidad_desconocida', r'''
module t;
fn main() -> i32 {
    gpu(opencl) { for i in 0..8 { c[i] = a[i] + b[i]; } }
    return 0;
}
''', 'unidad GPU no soportada'),
    ('cuda_sin_for', r'''
module t;
fn main() -> i32 {
    gpu(cuda) { let x = 1; }
    return 0;
}
''', 'espero un unico for'),
    ('cuda_limite_no_literal', r'''
module t;
fn f(n: i32) -> i32 {
    gpu(cuda) { for i in 0..n { c[i] = a[i] + b[i]; } }
    return 0;
}
fn main() -> i32 = f(4)
''', 'el limite debe ser un numero'),
    ('cuda_limite_cero', r'''
module t;
fn main() -> i32 {
    gpu(cuda) { for i in 0..0 { c[i] = a[i] + b[i]; } }
    return 0;
}
''', 'entero positivo'),
    ('cuda_inicio_no_cero', r'''
module t;
fn main() -> i32 {
    gpu(cuda) { for i in 1..8 { c[i] = a[i] + b[i]; } }
    return 0;
}
''', 'debe empezar en 0'),
    ('cuda_indice_destino', r'''
module t;
fn main() -> i32 {
    gpu(cuda) { for i in 0..8 { c[j] = a[i] + b[i]; } }
    return 0;
}
''', 'indice del destino'),
    ('cuda_operador_no_soportado', r'''
module t;
fn main() -> i32 {
    gpu(cuda) { for i in 0..8 { c[i] = a[i] % b[i]; } }
    return 0;
}
''', 'operador no soportado: %'),
    ('cuda_asignacion_compuesta', r'''
module t;
fn main() -> i32 {
    gpu(cuda) { for i in 0..8 { c[i] += a[i]; } }
    return 0;
}
''', 'solo se permite una asignacion'),
    ('cuda_dos_sentencias', r'''
module t;
fn main() -> i32 {
    gpu(cuda) {
        for i in 0..8 {
            c[i] = a[i] + b[i];
            c[i] = a[i] - b[i];
        }
    }
    return 0;
}
''', 'espero una sola asignacion'),
    ('tensor_forma_mala', r'''
module t;
fn main() -> i32 {
    gpu(tensor) { c = a + b; }
    return 0;
}
''', 'la forma tiene que ser: c = a @ b'),
    ('tensor_operandos_no_id', r'''
module t;
fn main() -> i32 {
    gpu(tensor) { c = 1 @ 2; }
    return 0;
}
''', 'a y b deben ser identificadores'),
    ('rt_invalido', r'''
module t;
fn main() -> i32 {
    rt { c[i] = a[i] + b[i]; }
    return 0;
}
''', 'rt: el bloque no es codigo de host valido ni un kernel GPU soportado'),
]

IR_VALIDA = '''fn main() -> i32 {
    %t1 = const 0
    gpu_map cuda, c, a, b, 1024, +
    ret %t1
}
'''

IR_MALAS = [
    ('unidad', IR_VALIDA.replace('gpu_map cuda', 'gpu_map opencl'), 'IR110'),
    ('n_cero', IR_VALIDA.replace('1024', '0'), 'IR112'),
    ('operador', IR_VALIDA.replace('+', '%'), 'IR110'),
    ('campos', IR_VALIDA.replace('gpu_map cuda, c, a, b, 1024, +', 'gpu_map cuda, c'), 'IR110'),
    ('matmul_unidad', IR_VALIDA.replace('gpu_map cuda, c, a, b, 1024, +',
                                         'gpu_matmul cuda, c, a, b, 512'), 'IR110'),
    ('matmul_n_cero', IR_VALIDA.replace('gpu_map cuda, c, a, b, 1024, +',
                                         'gpu_matmul tensor, c, a, b, 0'), 'IR112'),
    ('nop_unidad', IR_VALIDA.replace('gpu_map cuda, c, a, b, 1024, +',
                                      'gpu_nop opencl'), 'IR110'),
]


def main():
    fallos = 0
    total = 0

    def check(nombre, ok, detalle=''):
        nonlocal fallos, total
        total += 1
        print('%s %-34s %s' % ('OK   ' if ok else 'FALLO', nombre, detalle))
        if not ok:
            fallos += 1

    for nombre, fuente, salida, linea, espera_gpu in POSITIVOS:
        ok, nombre, detalle = proba(nombre, fuente, salida, linea, espera_gpu)
        check(nombre, ok, detalle)

    for nombre, fuente, esperado in NEGATIVOS:
        ok, nombre, detalle = proba_error(nombre, fuente, esperado)
        check('negativo ' + nombre, ok, detalle)

    # Verificador IR: forma valida y preservacion en SSA.
    ds = verificar_ir(IR_VALIDA)
    check('IR gpu_map valida', not ds, str(ds[:1]))
    ssa = a_ssa(IR_VALIDA)
    ds_ssa = verificar_ir(ssa, exigir_ssa=True)
    check('IR gpu_map pasa a SSA', not ds_ssa and 'gpu_map cuda' in ssa,
          str(ds_ssa[:1]))
    for nombre, ir_mala, codigo in IR_MALAS:
        ds = verificar_ir(ir_mala)
        ok = any(d.codigo == codigo for d in ds)
        check('IR negativa ' + nombre, ok,
              str([(d.codigo, d.mensaje) for d in ds[:2]]))
    try:
        exige_ir_valida(IR_MALAS[0][1])
        ok = False
    except ErrorIR as e:
        ok = any(d.codigo == 'IR110' for d in e.diagnosticos)
    check('IR negativa exige_ir_valida', ok)

    # Efectos: una IR sin op GPU no coincide con un AST con gpu.
    fuente_gpu = POSITIVOS[0][1]
    ast_gpu = parsear(fuente_gpu)
    analiza(ast_gpu)
    ef_gpu = analiza_efectos(ast_gpu)
    ir_sin_gpu = IR_VALIDA.replace('    gpu_map cuda, c, a, b, 1024, +\n', '')
    ds_ef = verificar_ir(ir_sin_gpu, efectos=ef_gpu)
    check('IR detecta efecto gpu perdido',
          any(d.codigo == 'IR108' and 'gpu' in d.mensaje for d in ds_ef),
          str([(d.codigo, d.mensaje) for d in ds_ef[:2]]))

    # Programas reales del proyecto: IR, SSA, optimizador y CUDA desde IR.
    esperados_real = {
        'gpu_vec.gen': 'gpu_map cuda, c, a, b, 16777216, +',
        'gpu_tensor.gen': 'gpu_matmul tensor, c, a, b, 512',
        'rt_bloque.gen': 'gpu_map rt, c, a, b, 1024, +',
    }
    for nombre, linea in sorted(esperados_real.items()):
        ruta = os.path.join(RAIZ, 'programas', nombre)
        texto = open(ruta, encoding='utf-8').read()
        try:
            ast, efectos, ir, ir_opt, ssa, ssa_opt = prepara(texto)
            ok = all(linea in x for x in (ir, ir_opt, ssa, ssa_opt))
            ok = ok and hay_kernels_gpu(ir_opt)
            ok = ok and any(d.get('kind') in ('map', 'matmul')
                            for d in lineas_gpu_ir(ir_opt))
            if ok:
                d = tempfile.mkdtemp(prefix='genesis_gpu_real_')
                try:
                    r_c, r_ll, r_ssa = compara_vias(
                        ir_opt, d, ENV, nombre.replace('.gen', ''))
                finally:
                    shutil.rmtree(d, ignore_errors=True)
                ok = r_c == r_ll == r_ssa == (0, '')
                detalle = 'C=%r LLVM=%r SSA=%r' % (r_c, r_ll, r_ssa)
            else:
                detalle = 'linea GPU perdida en alguna etapa'
            if ok:
                cu = genera_cuda_desde_ir(ir_opt)
                if nombre == 'gpu_tensor.gen':
                    ok = 'wmma' in cu and 'genesis_pipeline.hpp' not in cu
                else:
                    ok = ('genesis_pipeline.hpp' in cu
                          and '#define N (%s)' % (
                              '16777216' if nombre == 'gpu_vec.gen' else '1024')
                          in cu)
                if not ok:
                    detalle += ' CUDA desde IR inesperado'
        except Exception as e:  # noqa: BLE001
            ok, detalle = False, str(e)[:220]
        check('programa ' + nombre, ok, detalle)

    # La plantilla CUDA desde IR coincide con la generacion desde AST.
    for nombre in ('gpu_vec.gen', 'gpu_tensor.gen'):
        texto = open(os.path.join(RAIZ, 'programas', nombre), encoding='utf-8').read()
        try:
            ast, efectos, ir, ir_opt, ssa, ssa_opt = prepara(texto)
            ast2 = parsear(texto)
            cu_ast = genera_cuda(busca_gpu(ast2))
            cu_ir = genera_cuda_desde_ir(ir_opt)
            ok = cu_ast == cu_ir
            detalle = 'iguales' if ok else 'difiere AST/IR'
        except Exception as e:  # noqa: BLE001
            ok, detalle = False, str(e)[:200]
        check('CUDA AST == IR ' + nombre, ok, detalle)

    # Descriptor compartido y errores de gen_cuda_desde_ir.
    ast = parsear(POSITIVOS[0][1])
    analiza(ast)
    gpu_nodo = None
    for d in ast.attrs['decls']:
        if d.kind == 'fn':
            for s in d.attrs['cuerpo'].attrs['sentencias']:
                if s.kind == 'gpu':
                    gpu_nodo = s
    desc = describe_gpu_block(gpu_nodo)
    check('descriptor GPU compartido',
          desc == {'kind': 'map', 'unidad': 'cuda', 'a': 'a', 'b': 'b',
                   'c': 'c', 'n': 1024, 'op': '+'}, repr(desc))
    try:
        genera_cuda_desde_ir('firma_fn main: i32()\nfn main() -> i32 {\n'
                             '    %t1 = const 0\n    ret %t1\n}\n')
        ok = False
    except Exception as e:  # noqa: BLE001
        ok = 'ningun kernel GPU' in str(e)
    check('CUDA desde IR sin kernel falla', ok)

    print('\nGPU/RT a IR: %d pruebas · %d fallos' % (total, fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
