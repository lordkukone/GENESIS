#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GENESIS CLI unificada: build/run/check/emit/fmt/lsp/agent/mcp/pkg/profile/cache.

Uso:
  python src/tools/gen_cli.py check prog.gen [--json]
  python src/tools/gen_cli.py build prog.gen [-o prog.exe] [--via c|llvm|ssa|ssa-opt]
  python src/tools/gen_cli.py run prog.gen [--via ...] [-- args]
  python src/tools/gen_cli.py emit-ir|emit-ssa|emit-llvm|emit-mlir prog.gen
  python src/tools/gen_cli.py agent --tarea "..." --prueba rc=0 [--via c] [--json]
  python src/tools/gen_cli.py profile prog.gen
  python src/tools/gen_cli.py fmt prog.gen [--write]
  python src/tools/gen_cli.py pkg init|add|list ...
  python src/tools/gen_cli.py cache clear
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

RAIZ_TOOLS = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.abspath(os.path.join(RAIZ_TOOLS, '..'))
for _sub in ('parser', 'semantica', 'ir', 'compiler', 'tools'):
    _p = os.path.join(SRC, _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)
if SRC not in sys.path:
    sys.path.insert(0, SRC)

CACHE_DIR = os.path.join(os.path.dirname(SRC), '.genesis-cache')


def _rutas_para(ruta):
    from gen_pkg import rutas_busqueda
    base = os.path.dirname(os.path.abspath(ruta))
    rutas = []
    actual = base
    for _ in range(4):
        if os.path.isfile(os.path.join(actual, 'genesis.json')):
            rutas.extend(rutas_busqueda(actual))
            break
        padre = os.path.dirname(actual)
        if padre == actual:
            break
        actual = padre
    if base not in rutas:
        rutas.insert(0, base)
    return rutas


def _carga_ast(ruta, rutas_extra=None):
    from gen_parser import parsear_archivo
    from gen_tipos import analiza
    from gen_verificador_ast import verificar_ast
    rutas = list(rutas_extra or []) + _rutas_para(ruta)
    ast = parsear_archivo(ruta, rutas_extra=rutas)
    d_ast = verificar_ast(ast)
    if d_ast:
        raise RuntimeError(str(d_ast[0]))
    analiza(ast)
    d_ast = verificar_ast(ast)
    if d_ast:
        raise RuntimeError(str(d_ast[0]))
    return ast, rutas


def _prepara(ruta, usar_efectos=True):
    from gen_ir import a_ir
    from gen_opt import optimiza
    from gen_ssa import a_ssa
    from gen_verificador import exige_ir_valida
    ast, rutas = _carga_ast(ruta)
    efectos = None
    if usar_efectos:
        from gen_efectos import analiza_efectos
        efectos = analiza_efectos(ast)
    ir = a_ir(ast)
    exige_ir_valida(ir, efectos=efectos)
    ir_opt = optimiza(ir, efectos=efectos)
    exige_ir_valida(ir_opt, efectos=efectos)
    return {'ast': ast, 'ir': ir, 'ir_opt': ir_opt, 'efectos': efectos,
            'rutas': rutas}


def _fuente_para_cache(ruta):
    # hash del arbol de archivos .gen accesible desde la ruta y sus modulos
    partes = [os.path.abspath(ruta).encode('utf-8')]
    try:
        rutas = _rutas_para(ruta)
        from gen_parser import _candidatos_modulo
        vistos = set()
        cola = [os.path.abspath(ruta)]
        while cola:
            actual = cola.pop()
            if actual in vistos or not os.path.isfile(actual):
                continue
            vistos.add(actual)
            partes.append(open(actual, 'rb').read())
            try:
                from gen_parser import parsear
                ast = parsear(open(actual, encoding='utf-8').read())
            except Exception:
                continue
            for d in ast.attrs['decls']:
                if d.kind == 'use':
                    c = _candidatos_modulo(os.path.dirname(actual), d.attrs['ruta'], rutas)
                    if c:
                        cola.append(os.path.abspath(c))
    except Exception:
        pass
    return b'\0'.join(partes)


def _clave_cache(ruta, via, opt):
    datos = _fuente_para_cache(ruta)
    h = hashlib.sha256(datos)
    h.update(('%s|%d|1' % (via, opt)).encode())
    return h.hexdigest()


def _compila_c(info, salida, opt=2, debug=False, pgo=None, lto=False):
    from gen_c import c_de_ir
    from gen_entorno import flags_libm
    from gen_llvm_pipeline import herramientas
    tools = herramientas()
    gcc = tools.get('gcc')
    if not gcc:
        raise RuntimeError('no hay gcc disponible')
    c = c_de_ir(info['ir_opt'])
    d = tempfile.mkdtemp(prefix='genesis_cli_')
    try:
        fuente = os.path.join(d, 'prog.c')
        with open(fuente, 'w', encoding='utf-8') as f:
            f.write(c)
        cmd = [gcc, fuente, '-O%d' % opt, '-o', salida] + flags_libm()
        if os.name == 'nt':
            cmd.append('-Wl,--stack,67108864')
        if debug:
            cmd.append('-g')
        if pgo == 'generate':
            cmd.append('-fprofile-generate')
        elif pgo == 'use':
            cmd.append('-fprofile-use')
        if lto:
            cmd.append('-flto')
        env = dict(os.environ)
        if tools.get('gcc'):
            env['PATH'] = os.path.dirname(gcc) + os.pathsep + env.get('PATH', '')
        r = subprocess.run(cmd, capture_output=True, text=True, env=env)
        if r.returncode != 0:
            raise RuntimeError('gcc: ' + (r.stderr or r.stdout or '')[:800])
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _compila_llvm(info, salida, opt=2, via='llvm', debug=False, pgo=None, lto=False):
    from gen_llvm_pipeline import compila_llvm
    return compila_llvm(
        info['ir'], salida, opt=opt, ssa=True,
        optimizar_ssa=(via == 'ssa-opt'), efectos=info['efectos'],
        formato='exe', debug=debug, pgo=pgo, lto=lto)


def cmd_modulos(args):
    from gen_parser import parsear_archivo
    from gen_enlace import tabla_enlace
    from gen_tipos import analiza
    from gen_verificador_ast import verificar_ast
    rutas = _rutas_para(args.archivo)
    try:
        ast = parsear_archivo(args.archivo, rutas_extra=rutas)
        d_ast = verificar_ast(ast)
        if d_ast:
            raise RuntimeError(str(d_ast[0]))
        simbolos, planos, importaciones, raiz = tabla_enlace(ast)
        analiza(ast)
        d_ast = verificar_ast(ast)
        if d_ast:
            raise RuntimeError(str(d_ast[0]))
    except Exception as e:
        if getattr(args, 'json', False):
            print(json.dumps({'ok': False, 'error': str(e)}, ensure_ascii=False))
        else:
            print('ERROR:', e)
        return 1
    datos = {
        'ok': True,
        'raiz': raiz,
        'modulos': [
            {'ns': m.get('ns', ''),
             'ruta': os.path.relpath(m.get('ruta', ''), os.getcwd()),
             'imports': [imp.get('ns', '') for imp in m.get('imports') or []
                         if imp.get('ns')]}
            for m in ast.attrs.get('modulos') or []],
        'simbolos': [
            {'modulo': ns, 'nombre': nombre, 'plano': planos[(ns, nombre)],
             'tipo': simbolos[ns][nombre]}
            for ns in sorted(simbolos) for nombre in sorted(simbolos[ns])],
        'importaciones': importaciones,
    }
    if args.json:
        print(json.dumps(datos, ensure_ascii=False, indent=2))
        return 0
    print('raiz: %s' % raiz)
    for m in datos['modulos']:
        print('modulo: %s (%s) imports=[%s]' % (
            m['ns'], m['ruta'], ', '.join(m['imports'])))
    for s in datos['simbolos']:
        print('simbolo: %s::%s -> %s (%s)' % (
            s['modulo'], s['nombre'], s['plano'], s['tipo']))
    return 0


def cmd_check(args):
    from diagnostico import analiza_fuente, formatea_diagnosticos, a_json
    texto = open(args.archivo, encoding='utf-8').read()
    rutas = _rutas_para(args.archivo)
    diags, _ = analiza_fuente(texto, args.archivo, efectos=True,
                              rutas_extra=rutas)
    if diags and getattr(args, 'reparar', True):
        from gen_repair import repara
        if not getattr(args, 'json', False):
            print(formatea_diagnosticos(diags))
        for _v in range(5):
            if not diags:
                break
            r = repara(texto, args.archivo)
            if not (r.get('nueva_verificada') and r.get('cambios')):
                break
            texto = r['texto']
            with open(args.archivo, 'w', encoding='utf-8') as f:
                f.write(texto)
            print('reparado (%s): %s' % (r.get('titulo'), args.archivo))
            diags, _ = analiza_fuente(texto, args.archivo, efectos=True,
                                      rutas_extra=rutas)
        if not diags:
            return 0
    if args.json:
        print(a_json(diags))
    elif diags:
        print(formatea_diagnosticos(diags))
    else:
        print('OK: %s' % args.archivo)
    return 1 if diags else 0


def _ruta_salida(args):
    if args.salida:
        return args.salida
    base = os.path.splitext(os.path.abspath(args.archivo))[0]
    return base + '.exe'


def cmd_build(args):
    via = args.via
    if via in ('cuda', 'tensor'):
        gb = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'compiler', 'genesis_build.py')
        return subprocess.run([sys.executable, gb, args.archivo]).returncode
    info = _prepara(args.archivo)
    salida = _ruta_salida(args)
    if via == 'c':
        _compila_c(info, salida, opt=args.opt, debug=args.debug, pgo=args.pgo,
                   lto=getattr(args, 'lto', False))
    else:
        _compila_llvm(info, salida, opt=args.opt, via=via, debug=args.debug,
                      pgo=args.pgo, lto=getattr(args, 'lto', False))
    if args.emit_mlir:
        from gen_mlir import mlir_de_fuente
        from gen_ssa import a_ssa
        mlir = mlir_de_fuente(open(args.archivo, encoding='utf-8').read())
        open(args.emit_mlir, 'w', encoding='utf-8').write(mlir)
    if args.emit_llvm:
        from gen_llvm_pipeline import emite_llvm
        ll = emite_llvm(info['ir'], ssa=True, optimizar_ssa=(via == 'ssa-opt'),
                        efectos=info['efectos'])
        open(args.emit_llvm, 'w', encoding='utf-8').write(ll)
    return 0


def cmd_debug(args):
    from gen_llvm_pipeline import herramientas
    tools = herramientas()
    depurador = tools.get('gdb') or tools.get('lldb')
    if not depurador:
        print('diagnostico: no hay gdb ni lldb instalados en este entorno',
              file=sys.stderr)
        return 2
    info = _prepara(args.archivo)
    salida = os.path.join(tempfile.mkdtemp(prefix='genesis_dbg_'), 'prog.exe')
    if args.via == 'c':
        _compila_c(info, salida, opt=0, debug=True)
    else:
        _compila_llvm(info, salida, opt=0, via=args.via, debug=True)
    if depurador.endswith('lldb') or depurador.endswith('lldb.exe'):
        return subprocess.call([depurador, salida] + (args.programa_args or []))
    return subprocess.call([depurador, salida] + (args.programa_args or []))


def cmd_run(args):
    extra = args.programa_args or []
    if args.via in ('cuda', 'tensor'):
        gb = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'compiler', 'genesis_build.py')
        return subprocess.run([sys.executable, gb, args.archivo, '--run']).returncode
    if args.via == 'opencl':
        go = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'backends', 'opencl', 'gen_opencl.py')
        return subprocess.run([sys.executable, go, args.archivo]).returncode
    if args.via == 'vulkan':
        gv = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'backends', 'vulkan', 'gen_vulkan.py')
        return subprocess.run([sys.executable, gv, args.archivo]).returncode
    if args.via == 'webgl2':
        gw = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'backends', 'webgl', 'gen_webgl.py')
        return subprocess.run([sys.executable, gw, args.archivo]).returncode
    if args.via == 'webgl1':
        gw = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'backends', 'webgl', 'gen_webgl1.py')
        return subprocess.run([sys.executable, gw, args.archivo]).returncode
    if args.via == 'directx':
        gd = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'backends', 'dx11', 'gen_dx11.py')
        return subprocess.run([sys.executable, gd, args.archivo]).returncode
    if args.via == 'physx':
        gp = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'backends', 'physx', 'gen_physx.py')
        return subprocess.run([sys.executable, gp, args.archivo]).returncode
    if args.via == 'multigpu':
        gm = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'backends', 'cuda', 'gen_multigpu.py')
        return subprocess.run([sys.executable, gm, args.archivo]).returncode
    if args.via == 'directx12':
        gd = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'backends', 'dx12', 'gen_dx12.py')
        return subprocess.run([sys.executable, gd, args.archivo]).returncode
    with tempfile.TemporaryDirectory(prefix='genesis_run_') as d:
        salida = os.path.join(d, 'prog.exe')
        info = _prepara(args.archivo)
        if args.via == 'c':
            _compila_c(info, salida, opt=args.opt,
                       lto=getattr(args, 'lto', False))
        else:
            _compila_llvm(info, salida, opt=args.opt, via=args.via,
                          pgo=args.pgo, lto=getattr(args, 'lto', False))
        r = subprocess.run([salida] + extra, capture_output=True, text=True)
        sys.stdout.write(r.stdout)
        sys.stderr.write(r.stderr)
        return r.returncode


def _emit(args):
    info = _prepara(args.archivo)
    if args.tipo == 'ir':
        print(info['ir'], end='' if info['ir'].endswith('\n') else '\n')
    elif args.tipo == 'ssa':
        from gen_ssa import a_ssa
        from gen_verificador import exige_ir_valida
        ssa = a_ssa(info['ir'])
        exige_ir_valida(ssa, exigir_ssa=True, efectos=info['efectos'])
        print(ssa, end='')
    elif args.tipo == 'llvm':
        from gen_llvm_pipeline import emite_llvm
        print(emite_llvm(info['ir'], ssa=True, efectos=info['efectos']), end='')
    elif args.tipo == 'mlir':
        from gen_mlir import mlir_de_fuente
        print(mlir_de_fuente(open(args.archivo, encoding='utf-8').read()), end='')
    elif args.tipo == 'ssa-opt':
        from gen_ssa import a_ssa
        from gen_opt_ssa import optimiza_ssa
        from gen_verificador import exige_ir_valida
        ssa = a_ssa(info['ir'])
        exige_ir_valida(ssa, exigir_ssa=True, efectos=info['efectos'])
        print(optimiza_ssa(ssa, efectos=info['efectos']), end='')
    return 0


def cmd_profile(args):
    from gen_parser import parsear_archivo
    from gen_tipos import analiza
    from gen_efectos import analiza_efectos
    from gen_ir import a_ir
    from gen_opt import optimiza
    from gen_ssa import a_ssa
    from gen_opt_ssa import optimiza_ssa
    from gen_verificador import exige_ir_valida
    datos = {'archivo': os.path.abspath(args.archivo), 'fases': {}}
    t0 = time.perf_counter()
    ast = parsear_archivo(args.archivo, rutas_extra=_rutas_para(args.archivo))
    datos['fases']['parser_ms'] = round((time.perf_counter() - t0) * 1000, 3)
    t0 = time.perf_counter(); analiza(ast)
    datos['fases']['semantica_ms'] = round((time.perf_counter() - t0) * 1000, 3)
    t0 = time.perf_counter(); ef = analiza_efectos(ast)
    datos['fases']['efectos_ms'] = round((time.perf_counter() - t0) * 1000, 3)
    t0 = time.perf_counter(); ir = a_ir(ast)
    datos['fases']['ir_ms'] = round((time.perf_counter() - t0) * 1000, 3)
    exige_ir_valida(ir, efectos=ef)
    t0 = time.perf_counter(); opt = optimiza(ir, efectos=ef)
    datos['fases']['opt_slots_ms'] = round((time.perf_counter() - t0) * 1000, 3)
    exige_ir_valida(opt, efectos=ef)
    t0 = time.perf_counter(); ssa = a_ssa(ir)
    exige_ir_valida(ssa, exigir_ssa=True, efectos=ef)
    datos['fases']['ssa_ms'] = round((time.perf_counter() - t0) * 1000, 3)
    t0 = time.perf_counter(); ssa_opt = optimiza_ssa(ssa, efectos=ef)
    exige_ir_valida(ssa_opt, exigir_ssa=True, efectos=ef)
    datos['fases']['opt_ssa_ms'] = round((time.perf_counter() - t0) * 1000, 3)
    datos['tamano_ir'] = len(ir)
    datos['tamano_ssa'] = len(ssa)
    datos['tamano_ssa_opt'] = len(ssa_opt)
    from gen_ia_loop import resumen_ia
    ia = resumen_ia()
    datos['ia_verificada'] = {
        'reglas_aceptadas': ia['aceptadas'],
        'reglas_rechazadas': ia['rechazadas'],
        'reglas_aplicables': ia['aplicables'],
    }
    with tempfile.TemporaryDirectory(prefix='genesis_prof_') as d:
        exe = os.path.join(d, 'prog.exe')
        t0 = time.perf_counter()
        _compila_c({'ast': ast, 'ir': ir, 'ir_opt': opt, 'efectos': ef},
                   exe, opt=2)
        datos['fases']['compilacion_c_ms'] = round((time.perf_counter() - t0) * 1000, 3)
        t0 = time.perf_counter()
        r = subprocess.run([exe], capture_output=True, text=True)
        datos['fases']['ejecucion_ms'] = round((time.perf_counter() - t0) * 1000, 3)
        datos['rc'] = r.returncode
        datos['salida'] = r.stdout
    print(json.dumps(datos, ensure_ascii=False, indent=2))
    return 0


def cmd_fmt(args):
    from gen_format import formatea
    texto = open(args.archivo, encoding='utf-8').read()
    salida = formatea(texto)
    if args.write:
        with open(args.archivo, 'w', encoding='utf-8') as f:
            f.write(salida)
    else:
        sys.stdout.write(salida)
    return 0


def cmd_explain(args):
    from gen_explica import explica_texto, verifica_explicacion
    texto = open(args.archivo, encoding='utf-8').read()
    exps = explica_texto(texto, args.archivo)
    for e in exps:
        e['recomprobada'] = verifica_explicacion(e, texto)
    if args.json:
        print(json.dumps({'explicaciones': exps,
                          'todas_comprobadas': all(e['comprobada'] and e['recomprobada'] for e in exps)},
                         ensure_ascii=False, indent=2))
    elif not exps:
        print('OK: sin errores que explicar en %s' % args.archivo)
    else:
        for e in exps:
            print('%s [%s] linea %s: %s' % (e['codigo'], e['fase'], e['linea'], e['mensaje']))
            print('  causa: %s' % e['causa'])
            print('  sugerencia: %s' % e['sugerencia'])
            if e.get('ejemplo'):
                print('  ejemplo: %s' % e['ejemplo'])
            print('  comprobada: %s; reparacion verificada: %s' % (
                'si' if e['comprobada'] and e['recomprobada'] else 'no',
                'si' if e.get('reparacion_verificada') else 'no'))
            if e.get('reparacion_verificada'):
                print('  reparacion: %s' % e['reparacion'].get('titulo'))
    return 0


def cmd_repair(args):
    from gen_repair import repara
    texto = open(args.archivo, encoding='utf-8').read()
    r = repara(texto, args.archivo)
    if args.write and r.get('nueva_verificada') and r.get('cambios'):
        with open(args.archivo, 'w', encoding='utf-8') as f:
            f.write(r['texto'])
    if args.json:
        r = {k: v for k, v in r.items() if k != 'texto_original'}
        print(json.dumps(r, ensure_ascii=False, indent=2))
    elif r.get('nueva_verificada'):
        if r.get('cambios'):
            print('reparado (%s): %s' % (r.get('titulo'), args.archivo))
            if not args.write and not args.json:
                sys.stdout.write(r['texto'])
        else:
            print('OK: sin cambios necesarios en %s' % args.archivo)
    else:
        print('no se encontro reparacion verificada para %s' % args.archivo)
    return 0 if r.get('nueva_verificada') else 1


def cmd_refactor(args):
    from gen_repair import refactoriza_renombrar, refactoriza_anota_tipo
    from diagnostico import analiza_fuente
    texto = open(args.archivo, encoding='utf-8').read()
    if args.operacion == 'rename':
        if not args.viejo or not args.nuevo:
            print('uso: genesis refactor archivo rename VIEJO NUEVO [--write]', file=sys.stderr)
            return 2
        r = refactoriza_renombrar(texto, args.viejo, args.nuevo, args.archivo)
    else:
        r = refactoriza_anota_tipo(texto, args.archivo)
    if r.get('nueva_verificada'):
        r['nueva_verificada'] = not analiza_fuente(r['texto'], args.archivo)[0]
    if args.write and r.get('nueva_verificada') and r.get('cambios'):
        with open(args.archivo, 'w', encoding='utf-8') as f:
            f.write(r['texto'])
    if args.json:
        rr = {k: v for k, v in r.items() if k != 'texto_original'}
        print(json.dumps(rr, ensure_ascii=False, indent=2))
    elif r.get('nueva_verificada'):
        print('refactor verificado: %s' % args.archivo)
        if not args.write:
            sys.stdout.write(r['texto'])
    else:
        print('refactor rechazado: el resultado no verifica o no hay cambios')
    return 0 if r.get('nueva_verificada') else 1


def cmd_ast(args):
    from ast_api import carga_ast, ast_a_json, ast_resumen, simbolos, guarda_ast
    ast = carga_ast(args.archivo, es_archivo=True)
    if args.guardar:
        guarda_ast(ast, args.guardar)
    if args.formato == 'json':
        print(ast_a_json(ast))
    elif args.formato == 'simbolos':
        print(json.dumps(simbolos(ast), ensure_ascii=False, indent=2))
    else:
        print(json.dumps(ast_resumen(ast), ensure_ascii=False, indent=2))
    return 0


def cmd_agent(args):
    from gen_agente import ejecuta_agente, parsea_prueba
    texto_inicial = None
    try:
        if args.borrador:
            with open(args.borrador, encoding='utf-8') as f:
                texto_inicial = f.read()
        pruebas = [parsea_prueba(p) for p in (args.prueba or [])]
        if texto_inicial is not None and not pruebas:
            print('falta prueba: en modo borrador use --prueba (por ejemplo, --prueba rc=0)',
                  file=sys.stderr)
            return 2
        if texto_inicial is None and not (args.tarea or '').strip():
            print('uso: genesis agent --tarea "..." [--prueba rc=0] [--borrador prog.gen]',
                  file=sys.stderr)
            return 2
        url = args.url or os.environ.get('GENESIS_LLM_URL')
        if texto_inicial is None and not url:
            print('falta modelo: use --url o GENESIS_LLM_URL (compatible OpenAI), '
                  'o pase --borrador prog.gen', file=sys.stderr)
            return 2
        r = ejecuta_agente(
            tarea=args.tarea or '', pruebas=pruebas,
            texto_inicial=texto_inicial, max_intentos=args.max_intentos,
            via=args.via, opt=args.opt, reparar=not args.sin_reparacion,
            timeout=args.timeout_prueba, guardar=args.salida,
            ruta=args.borrador or '<agente>', url=url, modelo=args.modelo,
            api_key=args.api_key, timeout_llm=args.timeout_llm)
    except Exception as e:
        print('error del agente: %s' % e, file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    elif r.get('ok'):
        print('agente OK en %d intento(s) [%s]' % (r['intentos'], r['via']))
        for h in r['historial']:
            print('  intento %d (%s): %s' % (
                h.get('intento'), h.get('origen'), 'OK' if h.get('ok') else 'FALLO ' + str(h.get('fase'))))
        if r.get('guardado'):
            print('guardado: %s' % r['guardado'])
    else:
        print('agente FALLO en %d intento(s): %s' % (r['intentos'], r.get('motivo')))
        for h in r['historial']:
            print('  intento %d (%s): %s' % (
                h.get('intento'), h.get('origen'), h.get('fase')))
        for e in r.get('errores') or []:
            print('  error: %s' % e)
    return 0 if r.get('ok') else 1


def cmd_lsp(args):
    import gen_lsp
    gen_lsp.main()
    return 0


def cmd_pkg(args):
    from gen_pkg import init, add, listar, carga
    if args.pkg_cmd == 'init':
        datos = init(args.rueda, args.nombre)
        print('paquete inicializado: %s (%s)' % (datos['nombre'], datos['version']))
    elif args.pkg_cmd == 'add':
        datos = add(args.rueda, args.alias, args.ruta)
        print('dependencia anadida: %s -> %s' % (args.alias, datos['deps'][args.alias]))
    elif args.pkg_cmd == 'list':
        datos = carga(args.rueda)
        if not datos:
            print('sin genesis.json en', os.path.abspath(args.rueda))
            return 1
        print('%s %s' % (datos['nombre'], datos['version']))
        for d in listar(args.rueda):
            print('  %s -> %s%s' % (d['alias'], d['ruta'], '' if d['existe'] else ' (FALTA)'))
    return 0


def cmd_cache(args):
    if args.cache_cmd == 'clear':
        if os.path.isdir(CACHE_DIR):
            shutil.rmtree(CACHE_DIR)
        print('cache limpia:', CACHE_DIR)
    elif args.cache_cmd == 'dir':
        print(CACHE_DIR)
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog='genesis')
    sub = p.add_subparsers(dest='cmd', required=True)

    c = sub.add_parser('check'); c.add_argument('archivo'); c.add_argument('--json', action='store_true'); c.add_argument('--reparar', action='store_true', default=True)
    m = sub.add_parser('modulos'); m.add_argument('archivo'); m.add_argument('--json', action='store_true')
    c.add_argument('--no-reparar', dest='reparar', action='store_false'); c.add_argument('--write', action='store_true')

    def opciones_build(sp):
        sp.add_argument('archivo')
        sp.add_argument('-o', '--salida')
        sp.add_argument('--via', choices=['c', 'llvm', 'ssa', 'ssa-opt', 'cuda', 'tensor', 'opencl', 'vulkan', 'webgl2', 'webgl1', 'directx', 'directx12', 'physx', 'multigpu'], default='llvm')
        sp.add_argument('--opt', type=int, choices=[0, 1, 2, 3], default=2)
        sp.add_argument('--debug', action='store_true')
        sp.add_argument('--pgo', choices=['generate', 'use'])
        sp.add_argument('--lto', action='store_true')
        sp.add_argument('--cache', action='store_true')
        sp.add_argument('--emit-mlir')
        sp.add_argument('--emit-llvm')

    b = sub.add_parser('build'); opciones_build(b)
    r = sub.add_parser('run'); opciones_build(r)
    dbg = sub.add_parser('debug'); dbg.add_argument('archivo')
    dbg.add_argument('--via', choices=['c', 'llvm', 'ssa', 'ssa-opt'], default='llvm')

    e = sub.add_parser('emit'); e.add_argument('tipo', choices=['ir', 'ssa', 'ssa-opt', 'llvm', 'mlir']); e.add_argument('archivo')

    pr = sub.add_parser('profile'); pr.add_argument('archivo')
    f = sub.add_parser('fmt'); f.add_argument('archivo'); f.add_argument('--write', action='store_true')
    ex = sub.add_parser('explain'); ex.add_argument('archivo'); ex.add_argument('--json', action='store_true')
    rp = sub.add_parser('repair'); rp.add_argument('archivo'); rp.add_argument('--write', action='store_true'); rp.add_argument('--json', action='store_true')
    rf = sub.add_parser('refactor'); rf.add_argument('archivo')
    rf.add_argument('operacion', choices=['rename', 'anotar'])
    rf.add_argument('viejo', nargs='?'); rf.add_argument('nuevo', nargs='?')
    rf.add_argument('--write', action='store_true'); rf.add_argument('--json', action='store_true')
    astp = sub.add_parser('ast'); astp.add_argument('archivo')
    astp.add_argument('--formato', choices=['json', 'resumen', 'simbolos'], default='resumen')
    astp.add_argument('--guardar')
    co = sub.add_parser('agent', aliases=['agente'])
    co.add_argument('--tarea', default='')
    co.add_argument('--borrador')
    co.add_argument('--prueba', action='append', default=[])
    co.add_argument('--max-intentos', type=int, default=5)
    co.add_argument('--via', choices=['c', 'llvm', 'ssa', 'ssa-opt'], default='c')
    co.add_argument('--opt', type=int, choices=[0, 1, 2, 3], default=2)
    co.add_argument('--modelo')
    co.add_argument('--url')
    co.add_argument('--api-key')
    co.add_argument('--timeout-llm', type=float, default=120.0)
    co.add_argument('--timeout-prueba', type=float, default=10.0)
    co.add_argument('--sin-reparacion', action='store_true')
    co.add_argument('-o', '--salida')
    co.add_argument('--json', action='store_true')
    sub.add_parser('lsp')
    sub.add_parser('mcp')
    pk = sub.add_parser('pkg'); pksub = pk.add_subparsers(dest='pkg_cmd', required=True)
    pi = pksub.add_parser('init'); pi.add_argument('rueda', nargs='?', default='.'); pi.add_argument('--nombre')
    pa = pksub.add_parser('add'); pa.add_argument('rueda'); pa.add_argument('alias'); pa.add_argument('ruta')
    pl = pksub.add_parser('list'); pl.add_argument('rueda', nargs='?', default='.')
    ca = sub.add_parser('cache'); casub = ca.add_subparsers(dest='cache_cmd', required=True)
    casub.add_parser('clear'); casub.add_parser('dir')

    raw = list(argv if argv is not None else sys.argv[1:])
    extra = None
    if raw and raw[0] in ('build', 'run', 'debug') and '--' in raw:
        k = raw.index('--')
        extra = raw[k + 1:]
        raw = raw[:k]
    args = p.parse_args(raw)
    if args.cmd == 'check':
        return cmd_check(args)
    if args.cmd == 'modulos':
        return cmd_modulos(args)
    if args.cmd == 'debug':
        args.programa_args = extra if extra is not None else []
        return cmd_debug(args)
    if args.cmd in ('build', 'run'):
        args.programa_args = (extra if extra is not None else []) if args.cmd == 'run' else None
        if args.cache and args.cmd == 'build' and args.via != 'c':
            os.makedirs(CACHE_DIR, exist_ok=True)
            clave = _clave_cache(args.archivo, args.via, args.opt)
            dest = _ruta_salida(args)
            artefacto = os.path.join(CACHE_DIR, clave + '.exe')
            if os.path.isfile(artefacto):
                shutil.copy2(artefacto, dest)
                print('cache hit:', clave[:12])
                return 0
            rc = cmd_build(args)
            if rc == 0 and os.path.isfile(dest):
                shutil.copy2(dest, artefacto)
                print('cache miss guardado:', clave[:12])
            return rc
        return cmd_build(args) if args.cmd == 'build' else cmd_run(args)
    if args.cmd == 'emit':
        return _emit(args)
    if args.cmd == 'profile':
        return cmd_profile(args)
    if args.cmd == 'fmt':
        return cmd_fmt(args)
    if args.cmd == 'explain':
        return cmd_explain(args)
    if args.cmd == 'repair':
        return cmd_repair(args)
    if args.cmd == 'refactor':
        return cmd_refactor(args)
    if args.cmd == 'ast':
        return cmd_ast(args)
    if args.cmd in ('agent', 'agente'):
        return cmd_agent(args)
    if args.cmd == 'lsp':
        return cmd_lsp(args)
    if args.cmd == 'mcp':
        import gen_mcp
        gen_mcp.main()
        return 0
    if args.cmd == 'pkg':
        return cmd_pkg(args)
    if args.cmd == 'cache':
        return cmd_cache(args)
    return 2


if __name__ == '__main__':
    sys.exit(main())
