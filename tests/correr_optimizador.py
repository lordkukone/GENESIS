# -*- coding: utf-8 -*-
"""GENESIS - pruebas del optimizador (plegado, DCE, copias y promocion).

Comprueba en particular la division entera negativa truncada hacia cero,
la conservacion de operaciones con efectos/panico y que los pases
conservadores no optimicen a traves de control de flujo.
Uso: python correr_optimizador.py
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
from gen_llvm_pipeline import compila_llvm, emite_llvm  # noqa: E402
from gen_opt import (  # noqa: E402
    optimiza, pliega_constantes, propaga_copias, elimina_muertos,
)
from gen_opt_ssa import (  # noqa: E402
    elimina_muertos_ssa, inline_ssa, optimiza_ssa, pliega_ssa,
    propaga_alias_ssa)
from gen_verificador import ErrorIR, exige_ir_valida, verificar_ir  # noqa: E402

from gen_entorno import gcc_path, clang_path, path_de, path_con, entorno_toolchain, flags_libm  # noqa: E402
GCC = gcc_path()


def ir_de(fuente):
    ast = parsear(fuente)
    analiza(ast)
    return a_ir(ast)


def optimiza_fuente(fuente):
    ir = ir_de(fuente)
    opt = optimiza(ir)
    exige_ir_valida(opt)
    return ir, opt


def optimiza_fuente_con_efectos(fuente):
    ast = parsear(fuente)
    analiza(ast)
    ir = a_ir(ast)
    efectos = analiza_efectos(ast)
    opt = optimiza(ir, efectos=efectos)
    exige_ir_valida(opt)
    return ir, opt, efectos


def _cuerpo_fn(ir, nombre):
    m = re.search(r'fn %s\(.*?\n(.*?)\n}' % re.escape(nombre), ir, re.S)
    return m.group(1) if m else ''


def prueba_plegado_directo():
    casos = [
        ('div -7, 2', 'const -3'),
        ('/ -7, 2', 'const -3'),
        ('/ 7, -2', 'const -3'),
        ('/ -7, -2', 'const 3'),
        ('/ 7, 2', 'const 3'),
        ('/ -2147483647, 2', 'const -1073741823'),
        ('% -7, 2', 'const -1'),
        ('% 7, -2', 'const 1'),
        ('% -7, -2', 'const -1'),
        ('/ -7, 0', None),
        ('div 7, 0', None),
        ('/ -2147483648, -1', None),
        ('% -2147483648, -1', None),
        ('+ 2147483647, 1', None),
        ('- -2147483648, 1', None),
        ('* 100000, 100000', None),
    ]
    for expr, esperado in casos:
        original = '    %t1 = ' + expr
        salida, cambios = pliega_constantes([original])
        if esperado is None:
            ok = cambios == 0 and salida == [original]
            detalle = 'no debia plegar %s -> %r' % (expr, salida)
        else:
            destino = '    %t1 = ' + esperado
            ok = cambios == 1 and salida == [destino]
            detalle = '%s -> %r, esperaba %r' % (expr, salida, destino)
        yield ('plegado directo: ' + expr, ok, detalle)


def prueba_plegado_temporales():
    lineas = [
        '    %t1 = const 7',
        '    %t2 = -%t1',
        '    %t3 = const 2',
        '    %t4 = / %t2, %t3',
    ]
    salida, cambios = pliega_constantes(lineas)
    esperado = [
        '    %t1 = const 7',
        '    %t2 = const -7',
        '    %t3 = const 2',
        '    %t4 = const -3',
    ]
    yield ('plegado de temporales negativos', salida == esperado and cambios == 2,
           'salida=%r cambios=%d' % (salida, cambios))


def prueba_plegado_programa():
    fuente = '''module t;
fn main() -> i32 {
    let a = -7 / 2;
    let b = 7 / -2;
    let c = -7 / -2;
    let d = -8 / 2;
    return a + b + c + d;
}
'''
    _, opt = optimiza_fuente(fuente)
    valores = re.findall(r'^\s*%t\d+ = const (-?\d+)\s*$', opt, re.M)
    esperado = sorted(['-3', '-3', '3', '-4'])
    sin_division_entera = not re.search(r'^\s*%t\d+ = / ', opt, re.M)
    yield ('division negativa plegada en IR real',
           sorted(valores) == esperado and sin_division_entera,
           'constantes=%r, quedan divisiones=%s' % (valores, not sin_division_entera))

    ir_cero = '''fn main() -> i32 {
    %t1 = const 5
    %t2 = const 0
    %t3 = / %t1, %t2
    ret %t3
}
'''
    opt_cero = optimiza(ir_cero)
    yield ('division por cero no se pliega',
           bool(re.search(r'^\s*%t\d+ = / ', opt_cero, re.M)),
           'IR optimizada sin division: %r' % opt_cero)


def prueba_dce():
    lineas = [
        'fn f() -> i32 {',
        '    %t1 = lee',
        '    %t2 = getindex %a, 0',
        '    %t3 = call g()',
        '    %t4 = + %t5, %t6',
        '    %t5 = const 1',
        '    %t6 = const 2',
        '    %t7 = const 0',
        '    ret %t7',
        '}',
    ]
    salida, cambios = elimina_muertos(lineas)
    texto = '\n'.join(salida)
    conserva = ('%t1 = lee' in texto and '%t2 = getindex %a, 0' in texto
                and '%t3 = call g()' in texto)
    quita_muerto = '%t4 = +' not in texto and cambios == 1
    yield ('DCE conserva lee, getindex y call', conserva and quita_muerto,
           'cambios=%d salida=%r' % (cambios, salida))


def prueba_dce_con_efectos():
    fuente = '''module t;
fn identidad(x: i32) -> i32 = x
fn imprime(x: i32) -> i32 { println("{}", x); return x; }
fn local(x: i32) -> i32 { mut y = x; y = x; return y; }
fn aritmetica(a: i32, b: i32) -> i32 = a / b
fn llama_pura(x: i32) -> i32 = identidad(x)
fn llama_impura(x: i32) -> i32 = imprime(x)
fn main() -> i32 {
    identidad(5);
    imprime(7);
    local(3);
    aritmetica(8, 2);
    llama_pura(4);
    llama_impura(9);
    return 0;
}
'''
    ir, opt, efectos = optimiza_fuente_con_efectos(fuente)
    main = _cuerpo_fn(opt, 'main')
    ok = ('call identidad(' not in main and 'call llama_pura(' not in main
          and 'call imprime(' in main and 'call local(' in main
          and 'call aritmetica(' in main and 'call llama_impura(' in main)
    yield ('DCE con efectos elimina llamadas puras sin escrituras', ok,
           'main=%r' % main)

    opt_defecto = optimiza(ir)
    main_defecto = _cuerpo_fn(opt_defecto, 'main')
    yield ('DCE sin efectos conserva comportamiento historico',
           'call identidad(' in main_defecto and 'call llama_pura(' in main_defecto,
           'main=%r' % main_defecto)

    ok_ejec, detalle = ejecuta_c_optimizada(opt)
    yield ('C optimizado con efectos conserva salida',
           ok_ejec and detalle.endswith("salida='7\\n9'"), detalle)


def prueba_dce_conservadora():
    ef_arit = {'funciones': {'f': {
        'pura': True, 'escrituras': [], 'panico_aritmetico': True,
        'llamadas': []}}}
    lineas_neg = ['fn f(x: i32) -> i32 {', '    %t1 = -%x',
                  '    %t2 = const 0', '    ret %t2', '}']
    salida_neg, cambios_neg = elimina_muertos(lineas_neg, efectos=ef_arit)
    yield ('DCE con efectos conserva negacion con panico potencial',
           '%t1 = -%x' in '\n'.join(salida_neg) and cambios_neg == 0,
           salida_neg)

    ef_pura = {'funciones': {'f': {
        'pura': True, 'escrituras': [], 'panico_aritmetico': False,
        'llamadas': []}}}
    lineas_esc = ['fn f() -> i32 {', '    %t1 = const 1',
                  '    %t2 = setindex %a, 0, %t1',
                  '    %t3 = setfield %s, campo, %t1',
                  '    %t4 = const 0', '    ret %t4', '}']
    salida_esc, _ = elimina_muertos(lineas_esc, efectos=ef_pura)
    texto_esc = '\n'.join(salida_esc)
    yield ('DCE conserva escrituras funcionales setindex/setfield',
           '%t2 = setindex %a, 0, %t1' in texto_esc
           and '%t3 = setfield %s, campo, %t1' in texto_esc,
           salida_esc)

    fuente_idx = '''module t;
fn accede(i: i32) -> i32 {
    let a = [1, 2];
    if i >= 0 { return a[i]; }
    return a[i];
}
fn main() -> i32 { accede(9); return 0; }
'''
    ast_idx = parsear(fuente_idx); analiza(ast_idx)
    ef_idx = analiza_efectos(ast_idx)
    ir_idx = a_ir(ast_idx)
    opt_idx = optimiza(ir_idx, efectos=ef_idx)
    ssa_idx = optimiza_ssa(a_ssa(ir_idx), efectos=ef_idx)
    yield ('DCE con efectos conserva llamadas con indice potencial',
           ef_idx['funciones']['accede'].get('panico_indice')
           and 'call accede(' in opt_idx and 'call accede(' in ssa_idx,
           'slot=%r ssa=%r' % (opt_idx[-260:], ssa_idx[-260:]))

    fuente_idx_seguro = '''module t;
fn seguro(x: i32) -> i32 {
    let a = [1, 2, 3];
    if x >= 0 { return a[0]; }
    return a[2];
}
fn main() -> i32 { seguro(1); return 0; }
'''
    ast_idx_s = parsear(fuente_idx_seguro); analiza(ast_idx_s)
    ef_idx_s = analiza_efectos(ast_idx_s)
    ir_idx_s = a_ir(ast_idx_s)
    opt_idx_s = optimiza(ir_idx_s, efectos=ef_idx_s)
    ssa_idx_s = optimiza_ssa(a_ssa(ir_idx_s), efectos=ef_idx_s)
    yield ('DCE con efectos elimina llamada con indice en rango',
           not ef_idx_s['funciones']['seguro'].get('panico_indice')
           and 'call seguro(' not in opt_idx_s
           and 'call seguro(' not in ssa_idx_s,
           'slot=%r ssa=%r' % (opt_idx_s[-260:], ssa_idx_s[-260:]))

    fuente = '''module t;
fn colgado() -> i32 { while true { } return 0; }
fn envuelve() -> i32 {
    if 1 > 0 { return colgado(); }
    return colgado();
}
fn main() -> i32 { colgado(); envuelve(); return 0; }
'''
    ast = parsear(fuente); analiza(ast)
    efectos = analiza_efectos(ast)
    ir = a_ir(ast)
    opt = optimiza(ir, efectos=efectos)
    ssa_opt = optimiza_ssa(a_ssa(ir), efectos=efectos)
    yield ('DCE con efectos conserva llamadas con while',
           efectos['funciones']['colgado'].get('bucle_while')
           and 'call colgado(' in opt and 'call envuelve(' in opt
           and 'call colgado(' in ssa_opt and 'call envuelve(' in ssa_opt
           and verificar_ir(opt, efectos=efectos) == []
           and verificar_ir(ssa_opt, exigir_ssa=True, efectos=efectos) == [],
           'opt=%r ssa=%r' % (opt[-300:], ssa_opt[-300:]))

    ssa = '''fn pura() -> i32 {
    %t1 = const 1
    ret %t1
}
fn main() -> i32 {
    %t2 = call pura()
    %t3 = const 0
    ret %t3
}'''
    salida_sin, cambios_sin = elimina_muertos_ssa(ssa)
    yield ('DCE SSA sin efectos conserva llamadas historicas',
           'call pura()' in salida_sin and cambios_sin == 0, salida_sin)


def prueba_dce_efectos_unitario():
    lineas = [
        'fn pura() -> i32 {', '    %t1 = const 1', '    ret %t1', '}',
        'fn escribe() -> void {', '    println "x"', '}',
        'fn local() -> i32 {', '    %t2 = const 1', '    ret %t2', '}',
        'fn divide() -> i32 {', '    %t3 = const 1', '    ret %t3', '}',
        'fn envuelve() -> i32 {', '    %t4 = call divide()', '    ret %t4', '}',
        'fn main() -> i32 {',
        '    %t5 = call pura()',
        '    call pura()',
        '    call escribe()',
        '    call local()',
        '    call divide()',
        '    call envuelve()',
        '    %t6 = const 0',
        '    ret %t6',
        '}',
    ]
    efectos = {'funciones': {
        'pura': {'pura': True, 'escrituras': [], 'panico_aritmetico': False, 'llamadas': []},
        'escribe': {'pura': False, 'escrituras': [], 'panico_aritmetico': False, 'llamadas': []},
        'local': {'pura': True, 'escrituras': ['y'], 'panico_aritmetico': False, 'llamadas': []},
        'divide': {'pura': True, 'escrituras': [], 'panico_aritmetico': True, 'llamadas': []},
        'envuelve': {'pura': True, 'escrituras': [], 'panico_aritmetico': False, 'llamadas': ['divide']},
    }}
    salida, cambios = elimina_muertos(lineas, efectos=efectos)
    texto = '\n'.join(salida)
    ok = (cambios == 2 and 'call pura()' not in texto
          and 'call escribe()' in texto and 'call local()' in texto
          and 'call divide()' in texto and 'call envuelve()' in texto)
    yield ('DCE con efectos usa pureza, escrituras y panico', ok,
           'cambios=%d salida=%r' % (cambios, salida))


def prueba_pipeline_efectos():
    fuente = '''module t;
fn identidad(x: i32) -> i32 = x
fn imprime(x: i32) -> i32 { println("{}", x); return x; }
fn main() -> i32 {
    identidad(5);
    imprime(7);
    return 0;
}
'''
    d = tempfile.mkdtemp(prefix='genesis_ef_')
    try:
        ruta = os.path.join(d, 'p.gen')
        open(ruta, 'w', encoding='utf-8').write(fuente)
        env = dict(os.environ)
        env['PATH'] = path_con(GCC, base=env.get('PATH', ''))
        r = subprocess.run([sys.executable, os.path.join(SRC, 'compiler', 'gen_c.py'), ruta],
                           capture_output=True, text=True, encoding='utf-8',
                           errors='replace', env=env)
        c = r.stdout or ''
        ok = (r.returncode == 0 and not re.search(r'=\s*identidad\(', c)
              and re.search(r'=\s*imprime\(', c) is not None)
        yield ('pipeline gen_c integra efectos en DCE', ok,
               'rc=%s C=%r' % (r.returncode, c[-400:]))
        rb = subprocess.run([sys.executable, os.path.join(SRC, 'compiler', 'genesis_build.py'), ruta, '--run'],
                            capture_output=True, text=True, encoding='utf-8',
                            errors='replace', env=env)
        yield ('pipeline genesis_build conserva ejecucion con efectos',
               rb.returncode == 0 and 'SALIDA: 7' in (rb.stdout or ''),
               'rc=%s salida=%r' % (rb.returncode, (rb.stdout or '')[-400:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)


def prueba_copias():
    casos = [
        (['    store %x, %t1', '    %t2 = load %x'],
         ['    store %x, %t1', '    %t2 = alias %t1'], 1, 'lineal'),
        (['    store %x, %t1', '    store %x, %t2', '    %t3 = load %x'],
         ['    store %x, %t1', '    store %x, %t2', '    %t3 = alias %t2'], 1, 'reasignacion'),
        (['    store %x, %t1', '    jump .L', '.L:', '    %t2 = load %x'],
         None, 0, 'salto/etiqueta'),
        (['    store %x, %t1', '    brfalse %c, .L', '    %t2 = load %x'],
         None, 0, 'brfalse'),
        (['    store %x, %t1', '    call f()', '    %t2 = load %x'],
         None, 0, 'call'),
        (['    store %x, %t1', '.L:', '    store %x, %t2', '    %t3 = load %x'],
         ['    store %x, %t1', '.L:', '    store %x, %t2', '    %t3 = alias %t2'], 1,
         'redefine tras etiqueta'),
        (['    slot fn %f', '    store %f, %t1', '    %t2 = load %f'],
         None, 0, 'slot fn no se alias'),
    ]
    for lineas, esperado, cambios_esp, nombre in casos:
        salida, cambios = propaga_copias(lineas)
        if esperado is None:
            ok = cambios == 0 and salida == lineas
        else:
            ok = cambios == cambios_esp and salida == esperado
        yield ('propagacion de copias: ' + nombre, ok,
               'cambios=%d salida=%r' % (cambios, salida))


def prueba_promocion():
    raw = '''fn f(x: i32) -> i32 {
    slot i32 %p_x
    store %p_x, %x
    %t1 = load %p_x
    ret %t1
}
fn main() -> i32 {
    %t2 = const 4
    %t3 = call f(%t2)
    ret %t3
}
'''
    opt = optimiza(raw)
    try:
        exige_ir_valida(opt)
        valida = True
    except Exception as e:
        valida = False
        detalle = str(e)
    else:
        detalle = ''
    ok = (valida and '%t1 = alias %x' in opt
          and 'slot i32 %p_x' not in opt and 'store %p_x' not in opt)
    yield ('promocion de parametro genera alias valido', ok,
           detalle or 'IR=%r' % opt)

    otro_uso = '''fn f(x: i32) -> i32 {
    slot i32 %p_x
    store %p_x, %x
    %t1 = alias %p_x
    ret %x
}
'''
    opt2 = optimiza(otro_uso)
    yield ('promocion no borra slot con otros usos',
           'slot i32 %p_x' in opt2 and 'store %p_x, %x' in opt2,
           'IR=%r' % opt2)

    reasignado = '''fn f(x: i32) -> i32 {
    slot i32 %p_x
    store %p_x, %x
    %t1 = const 5
    store %p_x, %t1
    %t2 = load %p_x
    ret %t2
}
'''
    opt3 = optimiza(reasignado)
    yield ('promocion no borra slot reasignado',
           'slot i32 %p_x' in opt3 and 'store %p_x, %x' in opt3,
           'IR=%r' % opt3)

    fn_param = '''fn aplicar(f: fn(i32) -> i32, x: i32) -> i32 {
    slot fn %p_f
    store %p_f, %f
    firma_fn f: i32(i32)
    firma_fn p_f: i32(i32)
    slot i32 %p_x
    store %p_x, %x
    %t1 = call f(%x)
    ret %t1
}
'''
    opt4 = optimiza(fn_param)
    yield ('promocion conserva slot de parametro fn',
           'slot fn %p_f' in opt4 and 'firma_fn p_f:' in opt4
           and 'slot i32 %p_x' not in opt4,
           'IR=%r' % opt4)


def ejecuta_c_optimizada(opt):
    c = c_de_ir(opt)
    d = tempfile.mkdtemp(prefix='genesis_opt_')
    try:
        src = os.path.join(d, 'p.c')
        exe = os.path.join(d, 'p.exe')
        open(src, 'w', encoding='utf-8').write(c)
        env = dict(os.environ)
        env['PATH'] = path_de(GCC) + os.pathsep + env.get('PATH', '')
        r = subprocess.run([GCC, src, '-o', exe] + flags_libm(), capture_output=True, text=True, env=env)
        if r.returncode != 0:
            return False, 'gcc: ' + (r.stderr or '')[:300]
        r = subprocess.run([exe], capture_output=True, text=True)
        salida = (r.stdout or '').strip()
        return r.returncode == 0, 'rc=%s salida=%r' % (r.returncode, salida)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def prueba_ejecucion_c_optimizada():
    fuente = '''module t;
fn main() -> i32 {
    let a = -7 / 2;
    let b = 7 / -2;
    let c = -7 / -2;
    let d = -8 / 2;
    println("{} {} {} {}", a, b, c, d);
    return 0;
}
'''
    _, opt = optimiza_fuente(fuente)
    ok, detalle = ejecuta_c_optimizada(opt)
    yield ('C optimizado ejecuta divisiones negativas',
           ok and detalle.endswith("salida='-3 -3 3 -4'"), detalle)

    fuente_fn = '''module t;
fn restar(a: i32, b: i32) -> i32 = a - b
fn aplicar(f: fn(i32, i32) -> i32, a: i32, b: i32) -> i32 = f(a, b)
fn main() -> i32 {
    let f: fn(i32, i32) -> i32 = restar;
    println("{}", aplicar(f, 10, 3));
    return 0;
}
'''
    _, opt_fn = optimiza_fuente(fuente_fn)
    ok, detalle = ejecuta_c_optimizada(opt_fn)
    yield ('C optimizado ejecuta valor fn', ok and detalle.endswith("salida='7'"),
           detalle)


def prueba_ssa_dce_efectos():
    efectos = {'funciones': {
        'pura': {'pura': True, 'escrituras': [], 'panico_aritmetico': False, 'llamadas': []},
        'escribe': {'pura': False, 'escrituras': [], 'panico_aritmetico': False, 'llamadas': []},
        'local': {'pura': True, 'escrituras': ['y'], 'panico_aritmetico': False, 'llamadas': []},
        'divide': {'pura': True, 'escrituras': [], 'panico_aritmetico': True, 'llamadas': []},
        'envuelve': {'pura': True, 'escrituras': [], 'panico_aritmetico': False, 'llamadas': ['divide']},
    }}
    ssa = '''fn pura() -> i32 {
    %t1 = const 1
    ret %t1
}
fn escribe() -> void {
    println "x"
    ret void
}
fn local() -> i32 {
    %t2 = const 1
    ret %t2
}
fn divide() -> i32 {
    %t3 = const 1
    ret %t3
}
fn envuelve() -> i32 {
    %t4 = call divide()
    ret %t4
}
fn main() -> i32 {
    %t5 = call pura()
    call pura()
    call escribe()
    call local()
    call divide()
    call envuelve()
    %t6 = const 0
    ret %t6
}'''
    salida, cambios = elimina_muertos_ssa(ssa, efectos=efectos)
    ok = (cambios == 2 and 'call pura()' not in salida
          and 'call escribe()' in salida and 'call local()' in salida
          and 'call divide()' in salida and 'call envuelve()' in salida
          and verificar_ir(salida, exigir_ssa=True) == [])
    yield ('DCE SSA con efectos usa pureza, escrituras y llamadas', ok,
           'cambios=%d salida=%r' % (cambios, salida[:300]))

    ssa_arit = '''fn arit(a: i32, b: i32) -> i32 {
    %t1 = + %a, %b
    %t2 = / %a, %b
    %t3 = const 0
    ret %t3
}'''
    ef_si = {'funciones': {'arit': {
        'pura': True, 'escrituras': [], 'panico_aritmetico': True, 'llamadas': []}}}
    conservada, _ = elimina_muertos_ssa(ssa_arit, efectos=ef_si)
    yield ('DCE SSA conserva aritmetica con panico potencial',
           '= + %a, %b' in conservada and '= / %a, %b' in conservada,
           conservada)
    ef_no = {'funciones': {'arit': {
        'pura': True, 'escrituras': [], 'panico_aritmetico': False, 'llamadas': []}}}
    quitada, _ = elimina_muertos_ssa(ssa_arit, efectos=ef_no)
    yield ('DCE SSA quita aritmetica muerta sin panico potencial',
           '= + %a, %b' not in quitada and '= / %a, %b' not in quitada,
           quitada)

    ssa_float = '''fn flot(a: f32, b: f32) -> i32 {
    %t1 = fadd %a, %b
    %t2 = fdiv %a, %b
    %t3 = const 0
    ret %t3
}'''
    ef_fl_si = {'funciones': {'flot': {
        'pura': True, 'escrituras': [], 'panico_aritmetico': True,
        'llamadas': []}}}
    ef_fl_no = {'funciones': {'flot': {
        'pura': True, 'escrituras': [], 'panico_aritmetico': False,
        'llamadas': []}}}
    fl_conservada, _ = elimina_muertos_ssa(ssa_float, efectos=ef_fl_si)
    fl_quitada, _ = elimina_muertos_ssa(ssa_float, efectos=ef_fl_no)
    yield ('DCE SSA conserva aritmetica flotante con panico potencial',
           '= fadd %a, %b' in fl_conservada
           and '= fdiv %a, %b' in fl_conservada
           and '= fadd' not in fl_quitada and '= fdiv' not in fl_quitada,
           'si=%r no=%r' % (fl_conservada, fl_quitada))


def prueba_ssa_cadenas_y_alcance():
    ssa = '''fn main() -> i32 {
    %t1 = const 7
    %t2 = alias %t1
    %t3 = const "valor=%t2"
    printf %t3, %t2
    %t4 = const 0
    ret %t4
}'''
    salida, cambios = propaga_alias_ssa(ssa)
    yield ('alias SSA no altera %tN dentro de cadenas',
           cambios == 1 and 'const "valor=%t2"' in salida
           and 'printf %t3, %t1' in salida and '= alias' not in salida,
           salida)

    ssa_in = '''fn f() -> str {
    %t1 = const "temp=%t1"
    ret %t1
}
fn main() -> i32 {
    %t2 = call f()
    println %t2
    %t3 = const 0
    ret %t3
}'''
    salida_in, cambios_in = inline_ssa(ssa_in)
    yield ('inlining SSA no altera %tN dentro de cadenas',
           cambios_in == 1 and 'call f()' not in salida_in
           and salida_in.count('const "temp=%t1"') == 2
           and verificar_ir(salida_in, exigir_ssa=True) == [],
           salida_in)

    ssa_scope = '''fn a() -> i32 {
    %t1 = const 1
    %t3 = const 4
    ret %t3
}
fn b() -> i32 {
    %t1 = const 2
    ret %t1
}'''
    salida_sc, cambios_sc = elimina_muertos_ssa(ssa_scope)
    parte_a, parte_b = salida_sc.split('fn b()', 1)
    yield ('DCE SSA separa temporales por funcion',
           cambios_sc == 1 and '%t1 = const 1' not in parte_a
           and '%t1 = const 2' in parte_b
           and verificar_ir(salida_sc, exigir_ssa=True) == [],
           salida_sc)


def prueba_ssa_plegado():
    ssa = '''fn f() -> i32 {
    %t1 = const -7
    %t2 = const 2
    %t3 = / %t1, %t2
    %t4 = const 3
    %t5 = * %t3, %t4
    %t6 = const -9
    %t7 = == %t5, %t6
    %t8 = boolconst 1
    %t9 = && %t7, %t8
    %t10 = const 4
    %t11 = ~%t10
    %t12 = const -2147483648
    %t13 = -%t12
    %t14 = const 0
    %t15 = / %t1, %t14
    %t16 = const 2147483647
    %t17 = const 1
    %t18 = + %t16, %t17
    ret %t3
}'''
    salida, cambios = pliega_ssa(ssa)
    ok = (cambios == 5
          and '%t3 = const -3' in salida and '%t5 = const -9' in salida
          and '%t7 = boolconst 1' in salida and '%t9 = boolconst 1' in salida
          and '%t11 = const -5' in salida
          and '%t13 = -%t12' in salida and '%t15 = / %t1, %t14' in salida
          and '%t18 = + %t16, %t17' in salida
          and verificar_ir(salida, exigir_ssa=True) == [])
    yield ('SSA pliega enteros, comparaciones y bool sin tocar overflow', ok,
           'cambios=%d salida=%r' % (cambios, salida))

    ssa_f = '''fn f() -> f32 {
    %t1 = fconst 1.5
    %t2 = fconst 2.0
    %t3 = fadd %t1, %t2
    %t4 = fconst 3.0
    %t5 = fcmp_lt %t3, %t4
    %t6 = const 7
    %t7 = sitofp_f32 %t6
    %t8 = fptosi_f32 %t3
    %t9 = fconst 0.0
    %t10 = fdiv %t3, %t9
    ret %t3
}'''
    salida_f, cambios_f = pliega_ssa(ssa_f)
    ok_f = (cambios_f == 4 and '%t3 = fconst 3.5' in salida_f
            and '%t5 = boolconst 0' in salida_f
            and '%t7 = fconst 7.0' in salida_f
            and '%t8 = const 3' in salida_f
            and '%t10 = fdiv %t3, %t9' in salida_f
            and verificar_ir(salida_f, exigir_ssa=True) == [])
    yield ('SSA pliega flotantes, comparaciones y casts sin div cero', ok_f,
           'cambios=%d salida=%r' % (cambios_f, salida_f))

    fuente = '''module t;
fn main() -> i32 {
    let a = -7 / 2;
    let b = (a * 3) + 5;
    println("{}", b);
    return 0;
}
'''
    ast = parsear(fuente); analiza(ast)
    ir = a_ir(ast)
    opt = optimiza_ssa(a_ssa(ir))
    sin_aritmetica = not re.search(r'=\s*(?:/|\*|\+) ', opt)
    yield ('programa real SSA pliega aritmetica y division negativa',
           verificar_ir(opt, exigir_ssa=True) == [] and '= const -4' in opt
           and sin_aritmetica, opt)
    d = tempfile.mkdtemp(prefix='genesis_ssa_fold_')
    try:
        exe = os.path.join(d, 'p.exe')
        compila_llvm(ir, exe, ssa=True, optimizar_ssa=True)
        r = subprocess.run([exe], capture_output=True, text=True)
        yield ('SSA+LLVM optimizado ejecuta programa plegado',
               r.returncode == 0 and (r.stdout or '') == '-4\n',
               'rc=%s salida=%r' % (r.returncode, r.stdout))
    finally:
        shutil.rmtree(d, ignore_errors=True)

    fuente_f = '''module t;
fn main() -> i32 {
    let a: f32 = 1.5;
    let b: f32 = 2.0;
    let c: f32 = a + b;
    let dos: f64 = 2.0 as f64;
    let d: f64 = (c as f64) * dos;
    let e: i32 = c as i32;
    let f: i32 = d as i32;
    println("{} {} {} {}", c, d, e, f);
    return 0;
}
'''
    ast_f = parsear(fuente_f); analiza(ast_f)
    ef_f = analiza_efectos(ast_f)
    ir_f = a_ir(ast_f)
    opt_f = optimiza_ssa(a_ssa(ir_f), efectos=ef_f)
    ok_flt = (verificar_ir(opt_f, exigir_ssa=True, efectos=ef_f) == []
              and re.search(r'=\s*fconst 3\.5\b', opt_f)
              and re.search(r'=\s*dconst 7\.0\b', opt_f)
              and re.search(r'=\s*const 3\b', opt_f)
              and re.search(r'=\s*const 7\b', opt_f)
              and '= fadd ' not in opt_f and '= dmul ' not in opt_f
              and '= fpext ' not in opt_f)
    yield ('programa real SSA pliega flotantes y casts', ok_flt, opt_f)
    d = tempfile.mkdtemp(prefix='genesis_ssa_fold_f_')
    try:
        salidas = []
        for nombre, opt_ssa in (('raw', False), ('opt', True)):
            exe = os.path.join(d, nombre + '.exe')
            compila_llvm(ir_f, exe, ssa=True, optimizar_ssa=opt_ssa,
                         efectos=ef_f)
            r = subprocess.run([exe], capture_output=True, text=True)
            salidas.append((r.returncode, r.stdout, r.stderr))
        yield ('SSA+LLVM optimizado conserva salida flotante',
               salidas[0][0] == 0 and salidas[0] == salidas[1]
               and salidas[1][1] == '3.500000 7.000000 3 7\n',
               repr(salidas))
    finally:
        shutil.rmtree(d, ignore_errors=True)


def prueba_ssa_copias_phi():
    ssa_alias = '''fn main() -> i32 {
    %t1 = const 7
    %t2 = alias %t1
    %t3 = alias %t2
    ret %t3
}'''
    salida, cambios = propaga_alias_ssa(ssa_alias)
    yield ('SSA propaga cadenas de alias',
           cambios == 2 and '= alias' not in salida and 'ret %t1' in salida
           and verificar_ir(salida, exigir_ssa=True) == [],
           'cambios=%d salida=%r' % (cambios, salida))

    ssa_param = '''fn f(x: i32) -> i32 {
    %t1 = alias %x
    ret %t1
}'''
    salida_p, cambios_p = propaga_alias_ssa(ssa_param)
    yield ('SSA propaga alias a parametro',
           cambios_p == 1 and '= alias' not in salida_p and 'ret %x' in salida_p
           and verificar_ir(salida_p, exigir_ssa=True) == [],
           'cambios=%d salida=%r' % (cambios_p, salida_p))

    ssa_phi = '''fn main() -> i32 {
    %t1 = const 7
    %t2 = alias %t1
    %t3 = boolconst 1
    brfalse %t3, .L2
.L1:
    jump .L3
.L2:
    jump .L3
.L3:
    %t4 = phi i32 .L1: %t2, .L2: %t1
    ret %t4
}'''
    salida_phi, cambios_phi = propaga_alias_ssa(ssa_phi)
    yield ('SSA colapsa phi trivial con alias',
           cambios_phi == 2 and '= phi' not in salida_phi
           and '= alias' not in salida_phi and 'ret %t1' in salida_phi
           and verificar_ir(salida_phi, exigir_ssa=True) == [],
           'cambios=%d salida=%r' % (cambios_phi, salida_phi))

    ssa_phi2 = '''fn main() -> i32 {
    %t1 = const 1
    %t2 = const 2
    %t3 = boolconst 1
    brfalse %t3, .L2
.L1:
    jump .L3
.L2:
    jump .L3
.L3:
    %t4 = phi i32 .L1: %t1, .L2: %t2
    ret %t4
}'''
    salida_phi2, cambios_phi2 = propaga_alias_ssa(ssa_phi2)
    yield ('SSA conserva phi con valores distintos',
           cambios_phi2 == 0
           and 'phi i32 .L1: %t1, .L2: %t2' in salida_phi2
           and verificar_ir(salida_phi2, exigir_ssa=True) == [],
           'cambios=%d salida=%r' % (cambios_phi2, salida_phi2))


def prueba_ssa_dce_punto_fijo():
    ssa_cadena = '''fn main() -> i32 {
    %t1 = const 1
    %t2 = + %t1, %t1
    %t3 = * %t2, %t2
    %t4 = const 0
    ret %t4
}'''
    salida_c, cambios_c = elimina_muertos_ssa(ssa_cadena)
    yield ('DCE SSA elimina cadena muerta hasta punto fijo',
           cambios_c == 3 and '%t1' not in salida_c and '%t2' not in salida_c
           and '%t3' not in salida_c and 'ret %t4' in salida_c
           and verificar_ir(salida_c, exigir_ssa=True) == [],
           'cambios=%d salida=%r' % (cambios_c, salida_c))

    ssa_phi = '''fn main() -> i32 {
    %t1 = boolconst 1
    brfalse %t1, .L2
.L1:
    %t2 = const 11
    jump .L3
.L2:
    %t3 = const 22
    jump .L3
.L3:
    %t4 = phi i32 .L1: %t2, .L2: %t3
    %t5 = const 0
    ret %t5
}'''
    salida_p, cambios_p = elimina_muertos_ssa(ssa_phi)
    yield ('DCE SSA quita phi muerto y sus operandos',
           cambios_p == 3 and '= phi' not in salida_p
           and '%t2 = const 11' not in salida_p
           and '%t3 = const 22' not in salida_p
           and verificar_ir(salida_p, exigir_ssa=True) == [],
           'cambios=%d salida=%r' % (cambios_p, salida_p))

    ssa_neg = '''fn f(x: i32) -> i32 {
    %t1 = -%x
    %t2 = const 0
    ret %t2
}'''
    ef_si = {'funciones': {'f': {
        'pura': True, 'escrituras': [], 'panico_aritmetico': True,
        'llamadas': []}}}
    ef_no = {'funciones': {'f': {
        'pura': True, 'escrituras': [], 'panico_aritmetico': False,
        'llamadas': []}}}
    conservada, cambios_si = elimina_muertos_ssa(ssa_neg, efectos=ef_si)
    quitada, cambios_no = elimina_muertos_ssa(ssa_neg, efectos=ef_no)
    yield ('DCE SSA respeta negacion con panico potencial',
           cambios_si == 0 and '%t1 = -%x' in conservada
           and cambios_no == 1 and '%t1 = -%x' not in quitada,
           'si=%r no=%r' % (conservada, quitada))


def prueba_ssa_inlining():
    ssa = '''fn ident(x: i32) -> i32 {
    ret %x
}
fn outer(x: i32) -> i32 {
    %t1 = call ident(%x)
    ret %t1
}
fn main() -> i32 {
    %t2 = const 5
    %t3 = call outer(%t2)
    ret %t3
}'''
    salida, cambios = inline_ssa(ssa)
    opt = optimiza_ssa(ssa)
    yield ('inlining SSA encadena llamadas y retorno de parametro',
           cambios == 3 and 'call ' not in salida
           and verificar_ir(salida, exigir_ssa=True) == []
           and 'call ' not in opt and 'ret %t2' in opt
           and '%t2 = const 5' in opt
           and verificar_ir(opt, exigir_ssa=True) == [],
           'inline=%r opt=%r' % (salida, opt))

    ssa_ret = '''fn cinco() -> i32 {
    ret 5
}
fn verdad() -> bool {
    ret true
}
fn main() -> i32 {
    %t1 = call cinco()
    %t2 = call verdad()
    %t3 = const 0
    ret %t1
}'''
    salida_r, cambios_r = inline_ssa(ssa_ret)
    yield ('inlining SSA admite retornos constantes y bool',
           cambios_r == 2 and 'call ' not in salida_r
           and '%t1 = const 5' in salida_r and '%t2 = boolconst 1' in salida_r
           and verificar_ir(salida_r, exigir_ssa=True) == [],
           'cambios=%d salida=%r' % (cambios_r, salida_r))

    ssa_no = '''fn decide(x: i32) -> i32 {
    %t1 = boolconst 1
    brfalse %t1, .L2
.L1:
    ret %x
.L2:
    ret %x
}
fn rec(x: i32) -> i32 {
    %t2 = call rec(%x)
    ret %t2
}
fn main() -> i32 {
    %t3 = const 1
    %t4 = call decide(%t3)
    %t5 = call rec(%t3)
    ret %t4
}'''
    salida_no, cambios_no = inline_ssa(ssa_no)
    yield ('inlining SSA conserva funciones con ramas y recursivas',
           cambios_no == 0 and 'call decide(%t3)' in salida_no
           and 'call rec(%t3)' in salida_no,
           'cambios=%d salida=%r' % (cambios_no, salida_no))

    ssa_t1 = '''fn id(t1: i32) -> i32 {
    ret %t1
}
fn main() -> i32 {
    %t5 = const 5
    %t6 = call id(%t5)
    ret %t6
}'''
    salida_t1, cambios_t1 = inline_ssa(ssa_t1)
    yield ('inlining SSA sustituye parametros llamados tN',
           cambios_t1 == 1 and 'call id' not in salida_t1
           and '%t6 = alias %t5' in salida_t1
           and verificar_ir(salida_t1, exigir_ssa=True) == [],
           'cambios=%d salida=%r' % (cambios_t1, salida_t1))

    fuente = '''module t;
fn ident(x: i32) -> i32 = x
fn doble(x: i32) -> i32 = x + x
fn cuatro(x: i32) -> i32 = doble(doble(x))
fn main() -> i32 {
    let r = cuatro(ident(3 + 1));
    println("{}", r);
    return 0;
}
'''
    ast = parsear(fuente); analiza(ast)
    ef = analiza_efectos(ast)
    ir = a_ir(ast)
    ssa = a_ssa(ir)
    opt = optimiza_ssa(ssa, efectos=ef)
    ok_ir = (verificar_ir(opt, exigir_ssa=True, efectos=ef) == []
             and 'call ident' not in opt and 'call doble' not in opt
             and 'call cuatro' not in opt and '= const 16' in opt)
    yield ('optimiza_ssa integra plegado, copias, DCE e inlining', ok_ir, opt)
    d = tempfile.mkdtemp(prefix='genesis_ssa_all_')
    try:
        salidas = []
        for nombre, opt_ssa in (('raw', False), ('opt', True)):
            exe = os.path.join(d, nombre + '.exe')
            compila_llvm(ir, exe, ssa=True, optimizar_ssa=opt_ssa,
                         efectos=ef)
            r = subprocess.run([exe], capture_output=True, text=True)
            salidas.append((r.returncode, r.stdout, r.stderr))
        yield ('SSA+LLVM optimizado conserva salida con inlining',
               salidas[0][0] == 0 and salidas[0] == salidas[1]
               and salidas[1][1] == '16\n', repr(salidas))
    finally:
        shutil.rmtree(d, ignore_errors=True)


def prueba_ssa_pipeline_efectos():
    fuente = '''module t;
fn identidad(x: i32) -> i32 = x
fn imprime(x: i32) -> i32 { println("{}", x); return x; }
fn main() -> i32 {
    identidad(5);
    imprime(7);
    return 0;
}
'''
    ast = parsear(fuente); analiza(ast)
    efectos = analiza_efectos(ast)
    ir = a_ir(ast)
    ssa = a_ssa(ir)
    ssa_opt = optimiza_ssa(ssa, efectos=efectos)
    ok = (verificar_ir(ssa_opt, exigir_ssa=True, efectos=efectos) == []
          and 'call identidad' not in ssa_opt and 'call imprime' in ssa_opt
          and 'printf' in ssa_opt)
    yield ('optimiza_ssa con efectos retira pura y conserva IO', ok, ssa_opt[:400])
    d = tempfile.mkdtemp(prefix='genesis_ssa_ef_')
    try:
        exe = os.path.join(d, 'p.exe')
        compila_llvm(ir, exe, ssa=True, optimizar_ssa=True, efectos=efectos)
        r = subprocess.run([exe], capture_output=True, text=True)
        yield ('SSA+LLVM con efectos conserva salida e IO',
               r.returncode == 0 and (r.stdout or '') == '7\n',
               'rc=%s salida=%r' % (r.returncode, r.stdout))
    finally:
        shutil.rmtree(d, ignore_errors=True)

    fuente_p = '''module t;
fn main() -> i32 {
    let a = 7;
    let b = 0;
    a / b;
    return 0;
}
'''
    ast_p = parsear(fuente_p); analiza(ast_p)
    ef_p = analiza_efectos(ast_p)
    ir_p = a_ir(ast_p)
    ssa_p = a_ssa(ir_p)
    opt_p = optimiza_ssa(ssa_p, efectos=ef_p)
    yield ('optimiza_ssa conserva division con panico potencial',
           '= / ' in opt_p
           and verificar_ir(opt_p, exigir_ssa=True, efectos=ef_p) == [],
           opt_p)
    d = tempfile.mkdtemp(prefix='genesis_ssa_pan_')
    try:
        exe = os.path.join(d, 'p.exe')
        compila_llvm(ir_p, exe, ssa=True, optimizar_ssa=True, efectos=ef_p)
        r = subprocess.run([exe], capture_output=True, text=True)
        salida = (r.stdout or '') + (r.stderr or '')
        yield ('SSA+LLVM optimizado mantiene panico aritmetico',
               r.returncode != 0 and 'division por cero' in salida,
               'rc=%s salida=%r' % (r.returncode, salida))
    finally:
        shutil.rmtree(d, ignore_errors=True)

    fuente_ef = '''module t;
fn f() -> i32 = 1
fn main() -> i32 = f()
'''
    ast_ef = parsear(fuente_ef); analiza(ast_ef)
    ef_ef = analiza_efectos(ast_ef)
    ir_io = '''fn f() -> i32 {
    %t1 = const "%d\\n"
    %t2 = const 1
    printf %t1, %t2
    %t3 = const 1
    ret %t3
}
fn main() -> i32 {
    %t4 = call f()
    ret %t4
}
'''
    try:
        emite_llvm(ir_io, efectos=ef_ef)
        rechazado = False
    except ErrorIR:
        rechazado = True
    yield ('pipeline LLVM valida efectos aunque no use SSA', rechazado,
           verificar_ir(ir_io, efectos=ef_ef)[:2])


def main():
    fallos = 0
    total = 0
    for prueba in (
        prueba_plegado_directo,
        prueba_plegado_temporales,
        prueba_plegado_programa,
        prueba_dce,
        prueba_dce_con_efectos,
        prueba_dce_conservadora,
        prueba_dce_efectos_unitario,
        prueba_pipeline_efectos,
        prueba_ssa_dce_efectos,
        prueba_ssa_cadenas_y_alcance,
        prueba_ssa_plegado,
        prueba_ssa_copias_phi,
        prueba_ssa_dce_punto_fijo,
        prueba_ssa_inlining,
        prueba_ssa_pipeline_efectos,
        prueba_copias,
        prueba_promocion,
        prueba_ejecucion_c_optimizada,
    ):
        for nombre, ok, detalle in prueba():
            total += 1
            if ok:
                print('OK     %s' % nombre)
            else:
                fallos += 1
                print('FALLO  %s: %s' % (nombre, detalle))
    print()
    print('Optimizador: %d pruebas · %d fallos' % (total, fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
