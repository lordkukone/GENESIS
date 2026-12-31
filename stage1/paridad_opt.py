# -*- coding: utf-8 -*-
"""Paridad del port stage1/gen_opt_ssa.gen contra gen_opt_ssa.py.

Corpus: tests/paridad_buffy/ssa/opt_*.ssa, stage1/casos_opt/*.ssa y
stage1/casos_opt_ef/*.ssa. Casos negativos en stage1/casos_opt_pruebas/:
`viva` cubre `pruebas_internas`, memoria (`IR108`) y aridad (`IR074`);
`ir108_general` cubre un desajuste de IO (`IR108`); `ir109_pura` cubre pureza
(`IR109`); `liberar` cubre `__rt_memoria_liberar` con `pruebas_internas`
inactivo (`IR073`) y activo (salida exacta y memoria incoherente `IR108`);
`vacio_ef` cubre la distincion `.ef` vacio/ausente (`tiene_ef`). En todos los
casos se compara el primer diagnostico `ERROR|codigo|mensaje` de Stage1 contra
el primero de Python, o la salida exacta si el caso es positivo. La API del port
devuelve un unico error; Python lanza `ErrorIR` con la lista completa.
Comando exacto: PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_opt.py
"""
import copy
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(RAIZ, 'tests')
CASOS_OPT = os.path.join(RAIZ, 'stage1', 'casos_opt')
CASOS_OPT_EF = os.path.join(RAIZ, 'stage1', 'casos_opt_ef')
CASOS_OPT_PRUEBAS = os.path.join(RAIZ, 'stage1', 'casos_opt_pruebas')
sys.path.insert(0, TESTS)

import paridad_buffy  # noqa: E402


def _lineas_indice(ruta):
    if not os.path.exists(ruta):
        return []
    with open(ruta, encoding='utf-8') as f:
        lineas = f.read().splitlines()
    return [l.strip() for l in lineas
            if l.strip() and not l.strip().startswith(';')]


def _efectos_de_ef(nombre):
    """Lee un `.ef` de prueba y devuelve el dict de efectos esperado."""
    funciones = {}
    with open(os.path.join(CASOS_OPT_PRUEBAS, nombre), encoding='utf-8') as f:
        for linea in f:
            if not linea.startswith('F|'):
                continue
            p = linea.rstrip('\r\n').split('|')
            if len(p) < 17:
                continue
            funciones[p[1]] = {
                'pura': p[2] == '1',
                'io': p[3] == '1',
                'entorno': p[4] == '1',
                'panico': p[5] == '1',
                'panico_aritmetico': p[6] == '1',
                'panico_indice': p[7] == '1',
                'gpu': p[8] == '1',
                'memoria': p[9] == '1',
                'retorno_temprano': p[10] == '1',
                'bucle_while': p[11] == '1',
                'llamada_indirecta': p[12] == '1',
                'llamadas': [x for x in p[13].split(',') if x],
                'escrituras': [x for x in p[16].split(',') if x],
            }
    return {'funciones': funciones, 'bucles': [], 'resumen': {}}


def esperado_extra():
    res = {}
    for nombre in _lineas_indice(os.path.join(CASOS_OPT, '_indice.txt')):
        with open(os.path.join(CASOS_OPT, nombre), encoding='utf-8') as f:
            res[nombre] = paridad_buffy.optimizador_de_texto(f.read())
    for nombre in _lineas_indice(os.path.join(CASOS_OPT_EF, '_indice.txt')):
        ssa = nombre + '.ssa'
        with open(os.path.join(CASOS_OPT_EF, nombre + '.gen'), encoding='utf-8') as f:
            efectos = paridad_buffy.efectos_de_texto(f.read())
        with open(os.path.join(CASOS_OPT_EF, ssa), encoding='utf-8') as f:
            res[ssa] = paridad_buffy.optimizador_de_texto_efectos(f.read(), efectos)
    return res


def revisa_contrato_pruebas(neg, neg_general, neg_pura, neg_liberar, neg_vacio):
    """Comprueba `pruebas_internas`, IR108/IR109 y `.ef` vacio/ausente.

    `viva` cubre IR073/IR108/IR074; `ir108_general` cubre IR108 de IO;
    `ir109_pura` cubre IR109; `liberar` cubre `__rt_memoria_liberar` con el
    flag inactivo y activo; `vacio_ef` cubre `.ef` ausente frente a vacio.
    """
    fallos = 0

    def fallo(msg):
        nonlocal fallos
        print('FALLA contrato     ' + msg)
        fallos += 1

    if neg is None:
        fallo('falta pruebas_neg/viva.ssa en la salida del port')
        neg = {}
    with open(os.path.join(CASOS_OPT_PRUEBAS, 'viva.gen'), encoding='utf-8') as f:
        fuente = f.read()
    with open(os.path.join(CASOS_OPT_PRUEBAS, 'viva.ssa'), encoding='utf-8') as f:
        ssa = f.read()
    with open(os.path.join(CASOS_OPT_PRUEBAS, 'viva_aridad.ssa'), encoding='utf-8') as f:
        ssa_aridad = f.read()
    ast = paridad_buffy.parsear(fuente)
    paridad_buffy.analiza(ast, pruebas_internas=True)
    efectos = paridad_buffy.analiza_efectos(ast, pruebas_internas=True)
    if 'viva' not in _lineas_indice(os.path.join(CASOS_OPT_PRUEBAS, '_indice.txt')):
        fallo('falta viva en casos_opt_pruebas/_indice.txt')

    def primer_error(efectos_caso, flag, texto_ssa=None):
        texto_ssa = ssa if texto_ssa is None else texto_ssa
        try:
            paridad_buffy.optimiza_ssa(texto_ssa, efectos=efectos_caso, inline=True,
                                       usar_ia=True, pruebas_internas=flag)
        except Exception as e:  # noqa: BLE001
            if type(e).__name__ != 'ErrorIR':
                fallo('Python lanzo %s, esperado ErrorIR' % type(e).__name__)
                return None
            ds = getattr(e, 'diagnosticos', [])
            if ds:
                return (ds[0].codigo, ds[0].mensaje)
        return None

    def compara_error(mapa, archivo, clave, diag, etiqueta, codigo):
        valor = None if mapa is None else mapa.get(clave)
        if diag is None:
            fallo('Python no rechazo ' + etiqueta)
        elif diag[0] != codigo:
            fallo('primer diagnostico Python=%r, esperado %s' % (diag[0], codigo))
        elif valor is None:
            fallo('falta %s en %s' % (clave, archivo))
        elif valor.strip() != 'ERROR|%s|%s' % diag:
            fallo('%s: Stage1 no coincide con el primer diagnostico de Python: %r'
                  % (etiqueta, valor[:120]))

    compara_error(neg, 'pruebas_neg/viva.ssa', 'optimiza_ef',
                  primer_error(efectos, False),
                  'pruebas_internas=false', 'IR073')
    esperado = paridad_buffy.optimiza_ssa(
        ssa, efectos=efectos, inline=True, usar_ia=True, pruebas_internas=True)
    aceptado = neg.get('optimiza_ef_pruebas')
    if aceptado is None:
        fallo('falta optimiza_ef_pruebas en pruebas_neg/viva.ssa')
    else:
        d = paridad_buffy._diferencia(aceptado, esperado)
        if d:
            fallo('optimiza_ef_pruebas %s' % d)
    efectos_sin_memoria = copy.deepcopy(efectos)
    for nombre in ('viva', 'main'):
        efectos_sin_memoria['funciones'][nombre]['memoria'] = False
    compara_error(neg, 'pruebas_neg/viva.ssa', 'optimiza_ef_pruebas_sin_memoria',
                  primer_error(efectos_sin_memoria, True),
                  'viva_sin_memoria.ef', 'IR108')
    compara_error(neg, 'pruebas_neg/viva.ssa', 'optimiza_ef_pruebas_aridad',
                  primer_error(efectos, True, ssa_aridad),
                  'viva_aridad.ssa', 'IR074')
    viva_ok = fallos == 0
    if viva_ok:
        print('OK    contrato     pruebas_internas=false: primer diagnostico exacto '
              'Python==Stage1 (IR073)')
        print('OK    contrato     pruebas_internas=true: salida exacta Python==Stage1; '
              'memoria .ef=IR108 y aridad=IR074 exactos')

    fallos_antes = fallos
    if neg_general is None:
        fallo('falta pruebas_neg/ir108_general.ssa en la salida del port')
        neg_general = {}
    with open(os.path.join(CASOS_OPT_PRUEBAS, 'ir108_general.ssa'), encoding='utf-8') as f:
        ssa_general = f.read()
    efectos_general = _efectos_de_ef('ir108_general.ef')
    compara_error(neg_general, 'pruebas_neg/ir108_general.ssa', 'optimiza_ef',
                  primer_error(efectos_general, False, ssa_general),
                  'IR108 general (io)', 'IR108')
    general_ok = fallos == fallos_antes
    if general_ok:
        print('OK    contrato     IR108 general: primer diagnostico io exacto '
              'Python==Stage1')

    fallos_antes = fallos
    if neg_pura is None:
        fallo('falta pruebas_neg/ir109_pura.ssa en la salida del port')
        neg_pura = {}
    with open(os.path.join(CASOS_OPT_PRUEBAS, 'ir109_pura.ssa'), encoding='utf-8') as f:
        ssa_pura = f.read()
    efectos_pura = _efectos_de_ef('ir109_pura.ef')
    compara_error(neg_pura, 'pruebas_neg/ir109_pura.ssa', 'optimiza_ef',
                  primer_error(efectos_pura, False, ssa_pura),
                  'IR109 pureza', 'IR109')
    pura_ok = fallos == fallos_antes
    if pura_ok:
        print('OK    contrato     IR109 pureza: primer diagnostico exacto '
              'Python==Stage1')

    fallos_antes = fallos
    if neg_liberar is None:
        fallo('falta pruebas_neg/liberar.ssa en la salida del port')
        neg_liberar = {}
    with open(os.path.join(CASOS_OPT_PRUEBAS, 'liberar.gen'), encoding='utf-8') as f:
        fuente_lib = f.read()
    with open(os.path.join(CASOS_OPT_PRUEBAS, 'liberar.ssa'), encoding='utf-8') as f:
        ssa_lib = f.read()
    ast_lib = paridad_buffy.parsear(fuente_lib)
    paridad_buffy.analiza(ast_lib, pruebas_internas=True)
    efectos_lib = paridad_buffy.analiza_efectos(ast_lib, pruebas_internas=True)
    if 'liberar' not in _lineas_indice(os.path.join(CASOS_OPT_PRUEBAS, '_indice.txt')):
        fallo('falta liberar en casos_opt_pruebas/_indice.txt')
    compara_error(neg_liberar, 'pruebas_neg/liberar.ssa', 'optimiza_ef',
                  primer_error(efectos_lib, False, ssa_lib),
                  'liberar pruebas_internas=false', 'IR073')
    esperado_lib = paridad_buffy.optimiza_ssa(
        ssa_lib, efectos=efectos_lib, inline=True, usar_ia=True,
        pruebas_internas=True)
    aceptado_lib = neg_liberar.get('optimiza_ef_pruebas')
    if aceptado_lib is None:
        fallo('falta optimiza_ef_pruebas en pruebas_neg/liberar.ssa')
    else:
        d = paridad_buffy._diferencia(aceptado_lib, esperado_lib)
        if d:
            fallo('liberar optimiza_ef_pruebas %s' % d)
    efectos_lib_sin_memoria = copy.deepcopy(efectos_lib)
    for nombre in ('libera', 'main'):
        efectos_lib_sin_memoria['funciones'][nombre]['memoria'] = False
    compara_error(neg_liberar, 'pruebas_neg/liberar.ssa',
                  'optimiza_ef_pruebas_sin_memoria',
                  primer_error(efectos_lib_sin_memoria, True, ssa_lib),
                  'liberar pruebas_internas=true sin memoria', 'IR108')
    lib_ok = fallos == fallos_antes
    if lib_ok:
        print('OK    contrato     liberar: pruebas_internas=false=IR073, '
              'true salida exacta y memoria incoherente=IR108')


    fallos_antes = fallos
    if neg_vacio is None:
        fallo('falta pruebas_neg/vacio_ef.ssa en la salida del port')
        neg_vacio = {}
    with open(os.path.join(CASOS_OPT_PRUEBAS, 'estructural.ssa'), encoding='utf-8') as f:
        ssa_est = f.read()
    with open(os.path.join(CASOS_OPT_PRUEBAS, 'valido_min.ssa'), encoding='utf-8') as f:
        ssa_ok = f.read()
    try:
        esperado_sin = paridad_buffy.optimiza_ssa(ssa_est, inline=True, usar_ia=True)
    except Exception as e:  # noqa: BLE001
        fallo('Python sin .ef lanzo %s, esperado salida sin validar' % type(e).__name__)
        esperado_sin = None
    valor_sin = neg_vacio.get('optimiza_sin_ef_invalido')
    if valor_sin is None:
        fallo('falta optimiza_sin_ef_invalido en pruebas_neg/vacio_ef.ssa')
    elif esperado_sin is not None:
        d = paridad_buffy._diferencia(valor_sin, esperado_sin)
        if d:
            fallo('optimiza_sin_ef_invalido %s' % d)
    esperado_vacio = paridad_buffy.optimiza_ssa(
        ssa_ok, efectos={}, inline=True, usar_ia=True)
    valor_vacio = neg_vacio.get('optimiza_ef_vacio')
    if valor_vacio is None:
        fallo('falta optimiza_ef_vacio en pruebas_neg/vacio_ef.ssa')
    else:
        d = paridad_buffy._diferencia(valor_vacio, esperado_vacio)
        if d:
            fallo('optimiza_ef_vacio %s' % d)
    compara_error(neg_vacio, 'pruebas_neg/vacio_ef.ssa',
                  'optimiza_ef_vacio_estructural',
                  primer_error({}, False, ssa_est),
                  '.ef vacio con SSA estructural invalida', 'IR051')
    vacio_ok = fallos == fallos_antes
    if vacio_ok:
        print('OK    contrato     vacio_ef: sin .ef salida exacta; con .ef vacio '
              'validacion estructural Python==Stage1 (IR051)')
    return fallos, viva_ok, general_ok, pura_ok, lib_ok, vacio_ok


def _texto(lineas, flag):
    t = '\n'.join(lineas)
    if flag:
        t += '\n'
    return t


def parsear_salida(texto):
    res = {}
    archivo = None
    seccion = None
    lineas = []

    def cierra():
        if archivo is None or seccion is None:
            return
        tipo, nombre, cambios, flag = seccion
        t = _texto(lineas, flag)
        if tipo == 'sec':
            res[archivo][nombre] = {'texto': t, 'cambios': cambios}
        else:
            res[archivo][nombre] = t

    for linea in texto.splitlines():
        if linea.startswith('FICHERO|'):
            cierra()
            archivo = linea[len('FICHERO|'):]
            res[archivo] = {}
            seccion = None
            lineas = []
            continue
        if archivo is None:
            continue
        if linea.startswith('SEC|'):
            cierra()
            p = linea.split('|')
            seccion = ('sec', p[1], int(p[2]), int(p[3]))
            lineas = []
        elif linea.startswith('OPT|'):
            cierra()
            p = linea.split('|')
            seccion = ('opt', p[1], 0, int(p[3]))
            lineas = []
        elif linea.startswith('L|') and seccion is not None:
            lineas.append(linea[len('L|'):])
    cierra()
    return res


def main():
    cli = os.path.join(RAIZ, 'src', 'tools', 'gen_cli.py')
    programa = os.path.join(RAIZ, 'stage1', 'gen_opt_ssa.gen')
    r = subprocess.run([sys.executable, cli, 'run', programa, '--via', 'c'],
                       cwd=RAIZ, capture_output=True, text=True, encoding='utf-8')
    if r.returncode != 0:
        print('FALLA gen_opt_ssa.gen rc=%d' % r.returncode)
        print(r.stderr.strip())
        return 1
    obtenido = parsear_salida(r.stdout)
    neg = obtenido.pop('pruebas_neg/viva.ssa', None)
    neg_general = obtenido.pop('pruebas_neg/ir108_general.ssa', None)
    neg_pura = obtenido.pop('pruebas_neg/ir109_pura.ssa', None)
    neg_liberar = obtenido.pop('pruebas_neg/liberar.ssa', None)
    neg_vacio = obtenido.pop('pruebas_neg/vacio_ef.ssa', None)
    esperado = paridad_buffy.actual_optimizador()
    esperado.update(esperado_extra())
    fallos = 0
    for archivo in sorted(esperado):
        if archivo not in obtenido:
            print('FALLA %-20s falta en la salida del port' % archivo)
            fallos += 1
            continue
        d = paridad_buffy._diferencia(obtenido[archivo], esperado[archivo])
        if d:
            print('FALLA %-20s %s' % (archivo, d))
            fallos += 1
        elif 'pliega' in esperado[archivo]:
            print('OK    %-20s pliega=%d alias=%d muertos=%d inline=%d egraph=%d' % (
                archivo,
                esperado[archivo]['pliega']['cambios'],
                esperado[archivo]['alias']['cambios'],
                esperado[archivo]['muertos']['cambios'],
                esperado[archivo]['inline']['cambios'],
                esperado[archivo]['egraph']['cambios']))
        else:
            print('OK    %-20s muertos=%d ef=%d sin_inline=%d' % (
                archivo,
                esperado[archivo]['muertos']['cambios'],
                len(esperado[archivo]['optimiza_ef']),
                len(esperado[archivo]['optimiza_ef_sin_inline'])))
    for archivo in sorted(obtenido):
        if archivo not in esperado:
            print('FALLA %-20s sobra en la salida del port' % archivo)
            fallos += 1
    (neg_fallos, neg_viva_ok, neg_general_ok, neg_pura_ok,
     neg_lib_ok, neg_vacio_ok) = revisa_contrato_pruebas(
        neg, neg_general, neg_pura, neg_liberar, neg_vacio)
    fallos += neg_fallos
    neg_ok = sum((1 if x else 0) for x in (
        neg_viva_ok, neg_general_ok, neg_pura_ok, neg_lib_ok, neg_vacio_ok))
    print('NEGATIVAS=%d/%d' % (neg_ok, 5))
    print('TOTAL=%d FALLOS=%d' % (len(esperado) + 5, fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
