# -*- coding: utf-8 -*-
"""GENESIS - pruebas de las capacidades nuevas fuera del nucleo de lenguaje.

Cubre: diagnosticos uniformes, emisor MLIR escalar, pipeline LLVM con
optimizacion textual, optimizador SSA con inlining/e-graph, modulos/biblioteca
estandar/paquetes, CLI con cache y perfiles, formateador, LSP con diagnosticos
y bajada de bloques rt validos.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(RAIZ, '..', 'src')
TOOLS = os.path.join(SRC, 'tools')
for _sub in ('', 'parser', 'semantica', 'ir', 'compiler', 'tools',
             os.path.join('backends', 'cuda')):
    _p = os.path.abspath(os.path.join(SRC, _sub))
    if _p not in sys.path:
        sys.path.insert(0, _p)

from gen_parser import parsear, parsear_archivo  # noqa: E402
from gen_tipos import analiza  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_ssa import a_ssa  # noqa: E402
from gen_verificador import verificar_ir  # noqa: E402
from gen_opt_ssa import (  # noqa: E402
    pliega_ssa, inline_ssa, aplica_egraph_ssa, optimiza_ssa)
from gen_llvm_pipeline import (  # noqa: E402
    herramientas, optimiza_llvm_textual, compila_llvm)
from gen_mlir import mlir_de_fuente, mlir_de_ir, ErrorMLIR  # noqa: E402
from diagnostico import (  # noqa: E402
    analiza_fuente, analiza_backend, desde_excepcion, formatea_diagnosticos)
from gen_verificador import ErrorIR  # noqa: E402
from gen_verificador_ast import (  # noqa: E402
    verificar_ast, ErrorAST)
from gen_parser import Nodo  # noqa: E402
from gen_c import c_de_ir  # noqa: E402
from gen_llvm import llvm_de_ir  # noqa: E402
from gen_cuda import busca_gpu, ErrorGen  # noqa: E402
from gen_pkg import init, add, listar, rutas_busqueda  # noqa: E402
from gen_format import formatea  # noqa: E402
from gen_lsp import diagnosticos_lsp, _palabra_en_posicion  # noqa: E402

CLI = os.path.join(TOOLS, 'gen_cli.py')
from gen_entorno import gcc_path, clang_path, path_de, path_con, entorno_toolchain, flags_libm  # noqa: E402
GCC = gcc_path()
CLANG = clang_path()
PATH_GCC = path_de(GCC)
PATH_CLANG = path_de(CLANG)


def _compila_c(ir, exe):
    from gen_c import c_de_ir
    d = tempfile.mkdtemp(prefix='genesis_falt_')
    try:
        fuente = os.path.join(d, 'p.c')
        open(fuente, 'w', encoding='utf-8').write(c_de_ir(ir))
        env = dict(os.environ)
        env['PATH'] = PATH_GCC + os.pathsep + env.get('PATH', '')
        r = subprocess.run([GCC, fuente, '-O2', '-o', exe] + flags_libm(),
                           capture_output=True, text=True, env=env)
        return r.returncode == 0, r.stderr or r.stdout
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _corre(exe):
    r = subprocess.run([exe], capture_output=True, text=True)
    return r.returncode, r.stdout.replace('\r\n', '\n')


def prueba_diagnostico():
    src = 'module t;\nfn main() -> i32 {\n    return x;\n}\n'
    diags, _ = analiza_fuente(src, 'prog.gen')
    yield ('diagnostico semantico uniforme',
           len(diags) == 1 and diags[0].fase == 'semantica'
           and diags[0].codigo == 'SEM001' and diags[0].linea == 3
           and diags[0].columna == 12 and diags[0].mensaje == 'no declarado: x'
           and str(diags[0]).startswith('prog.gen:3:12: semantica['),
           str(diags))
    mal = 'module t;\nfn main( -> i32 { return 0; }\n'
    diags, _ = analiza_fuente(mal, 'mal.gen')
    yield ('diagnostico sintactico uniforme',
           len(diags) == 1 and diags[0].fase == 'sintaxis'
           and diags[0].codigo == 'SYN001' and diags[0].linea == 2
           and diags[0].columna is not None and bool(diags[0].mensaje),
           str(diags))
    bueno = 'module t;\nfn main() -> i32 = 3\n'
    diags_bueno, _ = analiza_fuente(bueno)
    yield ('diagnostico sin errores', diags_bueno == [], str(diags_bueno))


def prueba_diagnosticos_negativos():
    mal_lex = 'module t;\nfn main() -> i32 { return @; }\n'
    ds, _ = analiza_fuente(mal_lex, 'lex.gen')
    yield ('negativo lexer: codigo, mensaje y linea/columna',
           len(ds) == 1 and ds[0].fase == 'sintaxis'
           and ds[0].codigo == 'SYN001' and ds[0].linea == 2
           and ds[0].columna == 27 and 'inesperada' in ds[0].mensaje,
           str(ds))

    dup = ('module t;\nfn main() -> i32 {\n'
           '    let x = 1;\n    let x = 2;\n    return x;\n}\n')
    ds, _ = analiza_fuente(dup, 'sem.gen')
    yield ('negativo semantica: duplicado SEM002',
           len(ds) == 1 and ds[0].codigo == 'SEM002'
           and ds[0].linea == 4 and ds[0].columna is not None,
           str(ds))

    inm = ('module t;\nfn main() -> i32 {\n'
           '    let x = 1;\n    x = 2;\n    return x;\n}\n')
    ds, _ = analiza_fuente(inm, 'sem.gen')
    yield ('negativo semantica: mutabilidad SEM003',
           len(ds) == 1 and ds[0].codigo == 'SEM003'
           and ds[0].linea == 4 and ds[0].columna is not None,
           str(ds))

    span = {'linea': 2, 'columna': 3, 'linea_fin': 2, 'columna_fin': 6}
    ast_mal = Nodo('programa', span=span,
                   decls=[Nodo('raro', span=span)])
    ds_ast = verificar_ast(ast_mal)
    yield ('negativo verificador AST: codigo y linea/columna',
           len(ds_ast) == 1 and ds_ast[0].fase == 'ast'
           and ds_ast[0].codigo == 'AST001' and ds_ast[0].linea == 2
           and ds_ast[0].columna == 3 and ds_ast[0].to_dict()['fase'] == 'ast',
           str(ds_ast))
    du = desde_excepcion(ErrorAST(ds_ast), ruta='ast.gen')
    yield ('AST excepcion conserva codigo, fase y linea/columna',
           len(du) == 1 and du[0].fase == 'ast' and du[0].codigo == 'AST001'
           and du[0].linea == 2 and du[0].columna == 3
           and du[0].ruta == 'ast.gen', str(du))

    ir_mal = 'fn main() -> i32 {\n  ret void\n'
    ds_ir = verificar_ir(ir_mal)
    yield ('negativo verificador IR: estructura con codigo y linea/columna',
           len(ds_ir) == 1 and ds_ir[0].fase == 'verificador'
           and ds_ir[0].codigo == 'IR004' and ds_ir[0].linea == 1
           and ds_ir[0].columna == 1 and ds_ir[0].to_dict()['codigo'] == 'IR004',
           str(ds_ir))
    ir_param = 'fn f(x: i32, x: i32) -> i32 {\n  ret x\n}\n'
    ds_ir2 = verificar_ir(ir_param)
    yield ('negativo verificador IR: parametro duplicado IR021',
           any(d.codigo == 'IR021' and d.linea == 1 and d.columna == 1
               for d in ds_ir2), str(ds_ir2))
    du_ir = desde_excepcion(ErrorIR(ds_ir), ruta='p.ir')
    yield ('IR excepcion uniforme conserva codigo y posicion',
           len(du_ir) == 1 and du_ir[0].fase == 'verificador'
           and du_ir[0].codigo == 'IR004' and du_ir[0].linea == 1
           and du_ir[0].columna == 1, str(du_ir))

    src_mlir = ('module t;\nfn main() -> i32 { println("hola"); '
                'return 0; }\n')
    ast = parsear(src_mlir)
    analiza(ast)
    ir_mlir = a_ir(ast)
    try:
        mlir_de_ir(ir_mlir)
        ok_mlir, det_mlir = False, 'debia rechazar operacion'
    except ErrorMLIR as e:
        ok_mlir = (e.fase == 'mlir' and e.codigo == 'MLIR001'
                   and e.linea is not None and e.columna is not None
                   and bool(e.mensaje))
        det_mlir = str(e)
    yield ('negativo backend MLIR: codigo, mensaje y linea/columna',
           ok_mlir, det_mlir)
    du_mlir = analiza_backend(ir_mlir, 'mlir', 'mlir.gen')
    yield ('backend MLIR en diagnostico uniforme',
           len(du_mlir) == 1 and du_mlir[0].fase == 'mlir'
           and du_mlir[0].codigo == 'MLIR001' and du_mlir[0].linea is not None
           and du_mlir[0].columna is not None, str(du_mlir))

    ir_falta = ('fn main() -> i32 {\n  %t0 = const 1\n'
                '  %t1 = call %f(1)\n  ret %t0\n}\n')
    for nombre, fn, codigo, fase in (
            ('C', c_de_ir, 'C001', 'backend_c'),
            ('LLVM', llvm_de_ir, 'LLVM001', 'backend_llvm')):
        try:
            fn(ir_falta)
            ok_b, det_b = False, 'debia fallar la firma fn'
        except NotImplementedError as e:
            ok_b = (e.fase == fase and e.codigo == codigo
                    and e.linea == 3 and e.columna == 1
                    and 'falta la firma de fn' in e.mensaje)
            det_b = str(e)
        yield ('negativo backend %s: codigo, mensaje y linea/columna' % nombre,
               ok_b, det_b)
        du_b = analiza_backend(ir_falta, nombre.lower(), 'p.ir')
        yield ('backend %s en diagnostico uniforme' % nombre,
               len(du_b) == 1 and du_b[0].fase == fase
               and du_b[0].codigo == codigo and du_b[0].linea == 3
               and du_b[0].columna == 1
               and du_b[0].mensaje.startswith('falta la firma de fn'),
               str(du_b))

    try:
        compila_llvm('fn main() -> i32 { ret 0 }\n', 'x.exe', opt=9)
        ok_p, det_p = False, 'debia rechazar -O9'
    except ValueError as e:
        ok_p = (getattr(e, 'codigo', None) == 'LLVM003'
                and getattr(e, 'fase', None) == 'backend_llvm')
        det_p = str(e)
    yield ('negativo pipeline LLVM: parametros con codigo uniforme',
           ok_p, det_p)

    src_cuda = 'module t;\nfn main() -> i32 { return 0; }\n'
    try:
        busca_gpu(parsear(src_cuda))
        ok_cuda, det_cuda = False, 'debia fallar sin bloque gpu'
    except ErrorGen as e:
        ok_cuda = (e.fase == 'backend_cuda' and e.codigo == 'CUDA001'
                   and e.linea is not None and e.columna is not None)
        det_cuda = str(e)
    yield ('negativo backend CUDA: codigo, mensaje y linea/columna',
           ok_cuda, det_cuda)
    du_cuda = desde_excepcion(ErrorGen('sin gpu', linea=2, columna=4))
    yield ('backend CUDA en diagnostico uniforme',
           len(du_cuda) == 1 and du_cuda[0].fase == 'backend_cuda'
           and du_cuda[0].codigo == 'CUDA001' and du_cuda[0].linea == 2
           and du_cuda[0].columna == 4, str(du_cuda))

    fmt = formatea_diagnosticos(du_mlir)
    yield ('diagnostico uniforme conserva formato estable',
           fmt.startswith('mlir.gen:') and ': mlir[MLIR001] ' in fmt, fmt)


def prueba_mlir():
    src = ('module t;\n'
           'fn doble(x: i32) -> i32 = x * 2\n'
           'fn main() -> i32 {\n'
           '    let a = 4 + 5;\n'
           '    let b = doble(a);\n'
           '    if b > 10 { return b; }\n'
           '    return 0;\n'
           '}\n')
    mlir = mlir_de_fuente(src)
    yield ('MLIR emite func/arith/cf',
           'module {' in mlir and 'func.func @doble' in mlir
           and 'arith.muli' in mlir and 'arith.cmpi sgt' in mlir
           and 'cf.cond_br' in mlir and 'func.call @doble' in mlir,
           mlir[:240])
    yield ('MLIR llaves balanceadas',
           mlir.count('{') == mlir.count('}'),
           '%d/%d' % (mlir.count('{'), mlir.count('}')))
    try:
        mlir_de_fuente('module t;\nfn main() -> i32 { println("hola"); return 0; }\n')
        ok, det = False, 'debia rechazar cadenas'
    except ErrorMLIR as e:
        ok, det = e.linea is not None and 'no soportada' in str(e), str(e)
    yield ('MLIR rechaza operaciones fuera del subconjunto con linea', ok, det)
    tools = herramientas()
    if tools.get('mlir-opt'):
        r = subprocess.run([tools['mlir-opt'], '-'], input=mlir, text=True,
                           capture_output=True)
        yield ('MLIR verificado por mlir-opt', r.returncode == 0, r.stderr[:300])
    else:
        yield ('MLIR: mlir-opt ausente, verificacion externa no ejecutada',
               True, 'sin mlir-opt')


def prueba_llvm_pipeline():
    tools = herramientas()
    yield ('pipeline detecta clang', bool(tools.get('clang')), str(tools))
    texto = ('define i32 @f() {\n'
             '  %a = add i32 2, 3\n'
             '  %b = mul i32 %a, 4\n'
             '  %muerto = sub i32 9, 1\n'
             '  ret i32 %b\n'
             '}\n')
    opt, cambios = optimiza_llvm_textual(texto)
    yield ('LLVM textual pliega constantes y quita muerto',
           'add i32 0, 5' in opt and 'add i32 0, 20' in opt
           and '%muerto' not in opt and cambios >= 3,
           opt)
    src = ('module t;\n'
           'fn doble(x: i32) -> i32 = x * 2\n'
           'fn suma(a: i32, b: i32) -> i32 = a + b\n'
           'fn main() -> i32 {\n'
           '    let a = 3 + 4;\n'
           '    let b = doble(a);\n'
           '    let c = suma(b, 5);\n'
           '    println("{}", c);\n'
           '    return doble(c);\n'
           '}\n')
    ast = parsear(src); analiza(ast); ir = a_ir(ast)
    d = tempfile.mkdtemp(prefix='genesis_falt_llvm_')
    try:
        exe = os.path.join(d, 'p.exe')
        inf = compila_llvm(ir, exe, opt=2, ssa=True, optimizar_ssa=True,
                           formato='exe')
        rc, salida = _corre(exe)
        yield ('pipeline SSA+opt compila y ejecuta',
               inf['clang'] and rc == 38 and salida == '19\n', '%r %r' % (rc, salida))
        ll = os.path.join(d, 'p.ll')
        inf2 = compila_llvm(ir, ll, opt=1, ssa=True, formato='ll')
        yield ('pipeline emite .ll', os.path.isfile(ll)
               and 'define i32 @main' in open(ll, encoding='utf-8').read(),
               str(inf2))
        asm = os.path.join(d, 'p.s')
        compila_llvm(ir, asm, opt=0, ssa=True, formato='asm')
        yield ('pipeline emite .s', os.path.isfile(asm) and os.path.getsize(asm) > 0,
               asm)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def prueba_opt_ssa():
    lineas = ['fn f() -> i32 {', '    %t1 = const 7',
              '    %t2 = const 2', '    %t3 = / %t1, %t2',
              '    %t4 = const 0', '    %t5 = / %t1, %t4', '    ret %t3', '}']
    opt, c = pliega_ssa('\n'.join(lineas))
    yield ('SSA pliega division segura y conserva div por cero',
           '%t3 = const 3' in opt and '%t5 = / %t1, %t4' in opt and c == 1, opt)
    yield ('e-graph simplifica x+0, x*1 y x*0',
           'alias %x' in aplica_egraph_ssa(
               'fn f() -> i32 {\n    %t1 = const 0\n    %t2 = + %x, %t1\n    ret %t2\n}\n')[0]
           and 'alias %x' in aplica_egraph_ssa(
               'fn f() -> i32 {\n    %t1 = const 1\n    %t2 = * %x, %t1\n    ret %t2\n}\n')[0]
           and 'const 0' in aplica_egraph_ssa(
               'fn f() -> i32 {\n    %t1 = const 0\n    %t2 = * %x, %t1\n    ret %t2\n}\n')[0],
           'ok')
    src = ('module t;\n'
           'fn doble(x: i32) -> i32 = x * 2\n'
           'fn suma(a: i32, b: i32) -> i32 = a + b\n'
           'fn main() -> i32 {\n'
           '    let a = 6 + 1;\n'
           '    let b = doble(a);\n'
           '    return suma(b, 0);\n'
           '}\n')
    ast = parsear(src); analiza(ast); ir = a_ir(ast); ssa = a_ssa(ir)
    opt = optimiza_ssa(ssa)
    yield ('optimiza_ssa verifica SSA estricta e inlinea',
           verificar_ir(opt, exigir_ssa=True) == []
           and 'call doble' not in opt and 'call suma' not in opt,
           opt)
    d = tempfile.mkdtemp(prefix='genesis_falt_opt_')
    try:
        exe = os.path.join(d, 'p.exe')
        compila_llvm(ir, exe, ssa=True, optimizar_ssa=True)
        rc, salida = _corre(exe)
        yield ('programa con inlining conserva resultado', rc == 14, '%d %r' % (rc, salida))
    finally:
        shutil.rmtree(d, ignore_errors=True)


def prueba_modulos_std_paquetes():
    d = tempfile.mkdtemp(prefix='genesis_falt_mod_')
    try:
        p = os.path.join(d, 'main.gen')
        open(p, 'w', encoding='utf-8').write(
            'module t;\nuse std::math;\n'
            'fn main() -> i32 { return max_i32(2, -3) + cuadrado(3); }\n')
        ast = parsear_archivo(p)
        analiza(ast)
        ir = a_ir(ast)
        exe = os.path.join(d, 'std.exe')
        okc, det = _compila_c(ir, exe)
        rc, _ = _corre(exe) if okc else (None, '')
        yield ('use std::math compila y ejecuta', okc and rc == 11,
               '%s %s %s' % (okc, rc, det[:200]))
        # paquete local
        proj = os.path.join(d, 'proj')
        dep = os.path.join(d, 'dep')
        os.makedirs(proj); os.makedirs(dep)
        open(os.path.join(dep, 'util.gen'), 'w', encoding='utf-8').write(
            'module util;\nfn triple(x: i32) -> i32 = x * 3\n')
        init(proj, 'demo')
        add(proj, 'dep', dep)
        deps = listar(proj)
        yield ('pkg init/add/list crea manifiesto',
               os.path.isfile(os.path.join(proj, 'genesis.json'))
               and len(deps) == 1 and deps[0]['alias'] == 'dep'
               and deps[0]['existe'], str(deps))
        pp = os.path.join(proj, 'app.gen')
        open(pp, 'w', encoding='utf-8').write(
            'module app;\nuse dep::util;\n'
            'fn main() -> i32 { return triple(4); }\n')
        ast = parsear_archivo(pp, rutas_extra=rutas_busqueda(proj))
        analiza(ast)
        ir = a_ir(ast)
        yield ('paquete local resuelve use dep::util', 'triple' in ir, ir[:160])
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _cli(*args, cwd=None):
    r = subprocess.run([sys.executable, CLI] + list(args), capture_output=True,
                       text=True, cwd=cwd)
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def prueba_cli():
    d = tempfile.mkdtemp(prefix='genesis_falt_cli_')
    try:
        ok = os.path.join(d, 'ok.gen')
        mal = os.path.join(d, 'mal.gen')
        open(ok, 'w', encoding='utf-8').write(
            'module t;\nfn main() -> i32 { println("hola"); return 3; }\n')
        open(mal, 'w', encoding='utf-8').write(
            'module t;\nfn main() -> i32 { return no_existe; }\n')
        rc, out = _cli('check', ok)
        yield ('CLI check valido', rc == 0 and 'OK:' in out, out)
        rc, out = _cli('check', mal, '--json')
        datos = json.loads(out)
        yield ('CLI check invalido --json uniforme',
               rc == 1 and datos and datos[0]['fase'] == 'semantica'
               and datos[0]['linea'] == 2, out)
        rc, out = _cli('run', ok, '--via', 'c')
        yield ('CLI run devuelve codigo y salida',
               rc == 3 and out == 'hola\n', '%d %r' % (rc, out))
        escalar = os.path.join(d, 'escalar.gen')
        open(escalar, 'w', encoding='utf-8').write(
            'module t;\nfn main() -> i32 = 3 + 4\n')
        rc, out = _cli('emit', 'mlir', escalar)
        yield ('CLI emit mlir', rc == 0 and 'func.func @main' in out, out[:200])
        exe = os.path.join(d, 'cache.exe')
        rc1, out1 = _cli('build', ok, '-o', exe, '--via', 'ssa-opt', '--cache')
        rc2, out2 = _cli('build', ok, '-o', exe, '--via', 'ssa-opt', '--cache')
        rce, oute = _corre(exe) if os.path.isfile(exe) else (None, '')
        yield ('CLI build con cache reutiliza exe',
               rc1 == 0 and rc2 == 0 and 'cache' in out1 + out2
               and rce == 3 and oute == 'hola\n',
               '%d %d %r %r' % (rc1, rc2, out1, out2))
        exe_lto = os.path.join(d, 'lto_llvm.exe')
        rclto, outlto = _cli('build', ok, '-o', exe_lto, '--via', 'llvm', '--lto')
        rce_lto, oute_lto = _corre(exe_lto) if os.path.isfile(exe_lto) else (None, '')
        yield ('CLI build LLVM con LTO enlaza con lld y ejecuta',
               rclto == 0 and rce_lto == 3 and oute_lto == 'hola\n',
               '%d %r %r' % (rclto, outlto[:300], oute_lto))
        rc, out = _cli('profile', ok)
        datos = json.loads(out)
        yield ('CLI profile mide fases y ejecucion',
               rc == 0 and 'parser_ms' in datos['fases']
               and 'opt_ssa_ms' in datos['fases'] and datos['rc'] == 3,
               out[:300])
        rc, out = _cli('fmt', ok)
        yield ('CLI fmt idempotente', rc == 0 and formatea(out) == out, out[:200])
        rc, out = _cli('debug', ok)
        tools = herramientas()
        okd = ((rc == 2 and 'gdb' in out) if not (tools.get('gdb') or tools.get('lldb'))
               else rc == 0)
        yield ('CLI debug informa o lanza depurador disponible', okd,
               '%d %r' % (rc, out))
        _cli('cache', 'clear')
        yield ('CLI cache clear', not os.path.isdir(os.path.join(RAIZ, '..', '.genesis-cache')),
               'ok')
    finally:
        shutil.rmtree(d, ignore_errors=True)


def prueba_formateador_lsp():
    src = ('module t;\nfn main( ) -> i32 {\n'
           'if x == "}" { // comentario con }\nreturn 5;\n} else {\nreturn 0;\n}\n}')
    out = formatea(src)
    yield ('formateador ignora llaves en cadenas y comentarios',
           out.count('    if x == "}" { // comentario con }') == 1
           and out.count('    return 5;') == 1
           and out.count('        return 0;') == 1
           and formatea(out) == out, out)
    diags = diagnosticos_lsp('module t;\nfn main() -> i32 { return x; }\n', 'u')
    yield ('LSP produce diagnosticos con rango 0-based',
           len(diags) == 1 and diags[0]['range']['start']['line'] == 1
           and diags[0]['range']['start']['character'] == 26
           and diags[0]['severity'] == 1, str(diags))
    yield ('LSP palabra bajo cursor',
           _palabra_en_posicion('let total = 3;', 0, 6) == 'total',
           _palabra_en_posicion('let total = 3;', 0, 6))
    # protocolo JSON-RPC real por stdio
    def marco(obj):
        cuerpo = json.dumps(obj).encode('utf-8')
        return b'Content-Length: %d\r\n\r\n' % len(cuerpo) + cuerpo
    p = subprocess.Popen([sys.executable, os.path.join(TOOLS, 'gen_lsp.py')],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE)
    datos = (marco({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize',
                    'params': {'capabilities': {}}})
             + marco({'jsonrpc': '2.0', 'method': 'textDocument/didOpen',
                      'params': {'textDocument': {
                          'uri': 'file:///t.gen', 'languageId': 'genesis',
                          'version': 1,
                          'text': 'module t;\nfn main() -> i32 { return x; }\n'}}})
             + marco({'jsonrpc': '2.0', 'id': 2, 'method': 'shutdown'})
             + marco({'jsonrpc': '2.0', 'method': 'exit'}))
    salida, err = p.communicate(datos, timeout=20)
    textos = []
    i = 0
    while i < len(salida):
        fin = salida.find(b'\r\n\r\n', i)
        if fin < 0:
            break
        cab = salida[i:fin].decode('ascii', 'replace')
        largo = 0
        for l in cab.split('\r\n'):
            if l.lower().startswith('content-length:'):
                largo = int(l.split(':')[1])
        cuerpo = salida[fin + 4:fin + 4 + largo]
        textos.append(json.loads(cuerpo.decode('utf-8')))
        i = fin + 4 + largo
    yield ('LSP responde initialize y publica diagnosticos',
           any('capabilities' in t.get('result', {}) for t in textos if t.get('id') == 1)
           and any(t.get('method') == 'textDocument/publishDiagnostics'
                   and len(t['params']['diagnostics']) == 1 for t in textos),
           '%r %r' % (textos, err[:200]))


def prueba_rt_valido():
    src = ('module t;\n'
           'fn main() -> i32 {\n'
           '    let x = 3;\n'
           '    rt { let z = 2 - 2; println("{}", x + z); }\n'
           '    return 7;\n'
           '}\n')
    ast = parsear(src)
    analiza(ast)
    from gen_efectos import analiza_efectos
    efectos = analiza_efectos(ast)
    ir = a_ir(ast)
    ds_ef = verificar_ir(ir, efectos=efectos)
    d = tempfile.mkdtemp(prefix='genesis_falt_rt_')
    try:
        exe = os.path.join(d, 'p.exe')
        okc, det = _compila_c(ir, exe)
        rc, salida = _corre(exe) if okc else (None, '')
        yield ('rt valido se baja a IR y ejecuta en host',
               'printf' in ir and not ds_ef and okc and rc == 7
               and salida == '3\n'
               and efectos['funciones']['main']['io']
               and efectos['funciones']['main']['panico_aritmetico'],
               '%s %r %s %r %s' % ('printf' in ir, ds_ef[:1], rc, salida, det[:120]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    # el bloque rt simbolico historico sigue compilando sin bajarse
    ast = parsear_archivo(os.path.join(RAIZ, 'programas', 'rt_bloque.gen'))
    analiza(ast)
    ir = a_ir(ast)
    yield ('rt simbolico historico conserva comportamiento',
           'ret' in ir and 'getindex' not in ir, ir)


def main():
    pruebas = []
    for grupo in (prueba_diagnostico, prueba_diagnosticos_negativos,
                  prueba_mlir, prueba_llvm_pipeline,
                  prueba_opt_ssa, prueba_modulos_std_paquetes, prueba_cli,
                  prueba_formateador_lsp, prueba_rt_valido):
        pruebas.extend(grupo())
    fallos = 0
    for nombre, ok, detalle in pruebas:
        print(('OK     ' if ok else 'FALLO  ') + nombre)
        if not ok:
            print('       ' + str(detalle))
            fallos += 1
    print()
    print('Faltantes y herramientas: %d pruebas · %d fallos' % (len(pruebas), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
