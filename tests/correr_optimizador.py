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
from gen_c import c_de_ir  # noqa: E402
from gen_opt import (  # noqa: E402
    optimiza, pliega_constantes, propaga_copias, elimina_muertos,
)
from gen_verificador import exige_ir_valida  # noqa: E402

GCC = r'C:\msys64\mingw64\bin\gcc.exe'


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
        env['PATH'] = r'C:\\msys64\\mingw64\\bin;' + env.get('PATH', '')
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
        env['PATH'] = r'C:\msys64\mingw64\bin;' + env.get('PATH', '')
        r = subprocess.run([GCC, src, '-o', exe], capture_output=True, text=True, env=env)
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


def main():
    fallos = 0
    total = 0
    for prueba in (
        prueba_plegado_directo,
        prueba_plegado_temporales,
        prueba_plegado_programa,
        prueba_dce,
        prueba_dce_con_efectos,
        prueba_dce_efectos_unitario,
        prueba_pipeline_efectos,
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
