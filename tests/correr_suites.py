#!/usr/bin/env python3
"""Ejecuta las 32 suites de SUITES y resume el resultado de cada una.

Agrupa las 28 suites de CPU/CI y las 4 suites independientes (correr_ia.py,
correr_lifetimes.py, correr_mapa_kv.py y correr_matmul.py, esta última de
hardware/GPU opcional). Si matmul informa SKIP por falta de nvcc/GPU, se
marca como omitida y no cuenta como fallo.

Uso:
    PYTHONDONTWRITEBYTECODE=1 python tests/correr_suites.py
    PYTHONDONTWRITEBYTECODE=1 python tests/correr_suites.py --actualizar-docs
    PYTHONDONTWRITEBYTECODE=1 python tests/correr_suites.py --verbose

Devuelve 0 si no hay fallos y 1 si alguna suite falla.
Con --actualizar-docs solo modifica README.md y docs/ESTADO_REAL.md cuando
no hay fallos; actualiza los conteos medidos en sus tablas y resumen.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def _ultimo(patron, texto, flags=re.M):
    ultimo = None
    for ultimo in re.finditer(patron, texto, flags):
        pass
    if ultimo is None:
        raise ValueError('no se encontro la linea de resumen: %s' % patron)
    return ultimo


def _parse_tests(texto):
    m = _ultimo(r'^(\d+) tests\b[^\n]*?\b(\d+) fallos\b', texto)
    total, fallos = int(m.group(1)), int(m.group(2))
    return {
        'total': total, 'ok': total - fallos, 'fallos': fallos,
        'resumen': '%d tests · %d fallos' % (total, fallos),
    }


def _parse_tests_llvm(texto):
    m = _ultimo(
        r'LLVM:\s*(\d+)\s+OK\s*[^\n]*?\b(\d+)\s+FALLO\s*[^\n]*?\b(\d+)\s+no soportados',
        texto)
    mr = _ultimo(r'Regresiones LLVM:\s*(\d+)/(\d+)\s+OK', texto)
    ok, fallo, no_sop = int(m.group(1)), int(m.group(2)), int(m.group(3))
    reg_ok, reg_total = int(mr.group(1)), int(mr.group(2))
    fallos = fallo + no_sop + (reg_total - reg_ok)
    return {
        'total': ok + fallo + no_sop, 'ok': ok, 'fallos': fallos,
        'no_soportados': no_sop,
        'reg_ok': reg_ok, 'reg_total': reg_total,
        'resumen': '%d OK · %d FALLO · %d no soportados · %d/%d regresiones' % (
            ok, fallo, no_sop, reg_ok, reg_total),
    }


def _parse_tests_ssa(texto):
    m = _ultimo(
        r'SSA\+LLVM:\s*(\d+)\s+OK\s*[^\n]*?\b(\d+)\s+FALLO\s*[^\n]*?\b(\d+)\s+nodos phi',
        texto)
    mr = _ultimo(r'Regresiones SSA:\s*(\d+)/(\d+)\s+OK', texto)
    mv = _ultimo(r'Regresiones SSA de valores:\s*(\d+)/(\d+)\s+OK', texto)
    ok, fallo, phis = int(m.group(1)), int(m.group(2)), int(m.group(3))
    reg_ok, reg_total = int(mr.group(1)), int(mr.group(2))
    val_ok, val_total = int(mv.group(1)), int(mv.group(2))
    fallos = fallo + (reg_total - reg_ok) + (val_total - val_ok)
    return {
        'total': ok + fallo, 'ok': ok, 'fallos': fallos, 'phis': phis,
        'reg_ok': reg_ok, 'reg_total': reg_total,
        'val_ok': val_ok, 'val_total': val_total,
        'resumen': '%d OK · %d fallos · %d nodos phi · %d/%d regresiones · %d/%d valores' % (
            ok, fallos, phis, reg_ok, reg_total, val_ok, val_total),
    }


def _parse_diferencial(texto):
    m = _ultimo(
        r'Diferencial:\s*(\d+)/(\d+)\s+programas iguales[^\n]*?\b(\d+) fallos\b',
        texto)
    mr = _ultimo(r'Regresion argv real:\s*(\d+)/(\d+)\s+OK', texto)
    iguales, total, fallos = int(m.group(1)), int(m.group(2)), int(m.group(3))
    argv_ok, argv_total = int(mr.group(1)), int(mr.group(2))
    fallos += argv_total - argv_ok
    return {
        'total': total, 'ok': iguales, 'fallos': fallos,
        'argv_ok': argv_ok, 'argv_total': argv_total,
        'resumen': '%d/%d programas · %d fallos · argv %d/%d' % (
            iguales, total, fallos, argv_ok, argv_total),
    }


def _parse_verificador(texto):
    m = _ultimo(
        r'Verificador:\s*(\d+) IR validas de (\d+)\s*[^\n]*?\b(\d+) negativos'
        r'[^\n]*?\b(\d+) regresiones CFG[^\n]*?\b(\d+) regresiones efectos'
        r'[^\n]*?\b(\d+) regresiones temporales[^\n]*?\b(\d+) fallos\b',
        texto)
    validos, total, neg, cfg, ef, tn, fallos = [int(m.group(i)) for i in range(1, 8)]
    fallos += max(0, total - validos)
    return {
        'total': total, 'ok': validos, 'fallos': fallos, 'negativos': neg,
        'reg_cfg': cfg, 'reg_ef': ef, 'reg_tn': tn,
        'resumen': '%d/%d IR validas · %d negativos · %d CFG · %d efectos · %d temporales · %d fallos' % (
            validos, total, neg, cfg, ef, tn, fallos),
    }


def _parse_pruebas(texto):
    m = _ultimo(r'^[^\n]*?\b(\d+) pruebas\b[^\n]*?\b(\d+) fallos\b\s*$', texto)
    total, fallos = int(m.group(1)), int(m.group(2))
    return {
        'total': total, 'ok': total - fallos, 'fallos': fallos,
        'resumen': '%d/%d pruebas · %d fallos' % (total - fallos, total, fallos),
    }


def _parse_tipos_ir(texto):
    res = _parse_pruebas(texto)
    golden = {}
    for etiqueta in ('IR', 'C', 'LLVM'):
        m = _ultimo(r'salida %s identica en (\d+)/(\d+) programas' % etiqueta, texto)
        golden[etiqueta] = (int(m.group(1)), int(m.group(2)))
    res['golden'] = golden
    res['resumen'] += ' · golden IR/C/LLVM %d/%d' % golden['IR']
    return res


def _parse_referencias(texto):
    m = _ultimo(r'TOTAL=(\d+)\s+OK=(\d+)\s+FALLA=(\d+)', texto)
    total, ok, falla = int(m.group(1)), int(m.group(2)), int(m.group(3))
    return {
        'total': total, 'ok': ok, 'fallos': falla,
        'resumen': '%d/%d pruebas · %d fallos' % (ok, total, falla),
    }


def _parse_fuzz_verificador(texto):
    m = _ultimo(r'FUZZ VERIFICADOR:\s*(\d+)\s+casos OK', texto)
    if m:
        total, fallos = int(m.group(1)), 0
    else:
        m = _ultimo(r'FUZZ VERIFICADOR:\s*(\d+)/(\d+)\s+fallos', texto)
        fallos, total = int(m.group(1)), int(m.group(2))
    return {
        'total': total, 'ok': total - fallos, 'fallos': fallos,
        'resumen': '%d casos OK' % total if fallos == 0 else '%d/%d fallos' % (fallos, total),
    }


def _parse_span(texto):
    m = _ultimo(r'AST span: OK \((\d+) nodos revisados', texto)
    total = int(m.group(1))
    return {
        'total': total, 'ok': total, 'fallos': 0,
        'resumen': 'OK · %d nodos' % total,
    }


def _parse_carencias(texto):
    m = _ultimo(
        r'carencias:\s*(\d+)\s+OK=(\d+)\s+PENDIENTES=(\d+)\s+FALLA=(\d+)',
        texto)
    total, ok, pend, falla = [int(m.group(i)) for i in range(1, 5)]
    fallos = pend + falla
    if ok != total and fallos == 0:
        fallos = total - ok
    return {
        'total': total, 'ok': ok, 'fallos': fallos, 'pendientes': pend,
        'resumen': '%d/%d OK · %d pendientes' % (ok, total, pend),
    }


SUITES = [
    {'clave': 'tests', 'script': 'tests/correr_tests.py', 'parser': _parse_tests},
    {'clave': 'tests_llvm', 'script': 'tests/correr_tests_llvm.py', 'parser': _parse_tests_llvm},
    {'clave': 'tests_ssa', 'script': 'tests/correr_tests_ssa.py', 'parser': _parse_tests_ssa},
    {'clave': 'diferencial', 'script': 'tests/correr_diferencial.py', 'parser': _parse_diferencial},
    {'clave': 'verificador', 'script': 'tests/correr_verificador.py', 'parser': _parse_verificador},
    {'clave': 'optimizador', 'script': 'tests/correr_optimizador.py', 'parser': _parse_pruebas},
    {'clave': 'pases_ssa', 'script': 'tests/correr_pases_ssa.py', 'parser': _parse_pruebas},
    {'clave': 'constantes', 'script': 'tests/correr_constantes.py', 'parser': _parse_pruebas},
    {'clave': 'genericos', 'script': 'tests/correr_genericos.py', 'parser': _parse_pruebas},
    {'clave': 'arrays', 'script': 'tests/correr_arrays.py', 'parser': _parse_pruebas},
    {'clave': 'option_result', 'script': 'tests/correr_option_result.py', 'parser': _parse_pruebas},
    {'clave': 'enums', 'script': 'tests/correr_enums.py', 'parser': _parse_pruebas},
    {'clave': 'faltantes', 'script': 'tests/correr_faltantes.py', 'parser': _parse_pruebas},
    {'clave': 'stdlib', 'script': 'tests/correr_stdlib.py', 'parser': _parse_pruebas},
    {'clave': 'agentes', 'script': 'tests/correr_agentes.py', 'parser': _parse_pruebas},
    {'clave': 'efectos', 'script': 'tests/correr_efectos.py', 'parser': _parse_pruebas},
    {'clave': 'memoria', 'script': 'tests/correr_memoria.py', 'parser': _parse_pruebas},
    {'clave': 'referencias', 'script': 'tests/correr_referencias.py', 'parser': _parse_referencias},
    {'clave': 'gpu_ir', 'script': 'tests/correr_gpu_ir.py', 'parser': _parse_pruebas},
    {'clave': 'gpu_buffering', 'script': 'tests/correr_gpu_buffering.py', 'parser': _parse_pruebas},
    {'clave': 'graphics_vulkan', 'script': 'tests/correr_graphics_vulkan.py', 'parser': _parse_pruebas},
    {'clave': 'verificador_ast', 'script': 'tests/correr_verificador_ast.py', 'parser': _parse_pruebas},
    {'clave': 'fuzz', 'script': 'tests/correr_fuzz.py', 'parser': _parse_pruebas},
    {'clave': 'fuzz_verificador', 'script': 'tests/correr_fuzz_verificador.py', 'parser': _parse_fuzz_verificador},
    {'clave': 'tipos_comun', 'script': 'tests/correr_tipos_comun.py', 'parser': _parse_pruebas},
    {'clave': 'tipos_ir', 'script': 'tests/correr_tipos_ir.py', 'parser': _parse_tipos_ir},
    {'clave': 'span', 'script': 'tests/correr_span.py', 'parser': _parse_span},
    {'clave': 'carencias', 'script': 'tests/correr_carencias.py', 'parser': _parse_carencias},
    {'clave': 'ia', 'script': 'tests/correr_ia.py', 'parser': _parse_referencias},
    {'clave': 'lifetimes', 'script': 'tests/correr_lifetimes.py', 'parser': _parse_referencias},
    {'clave': 'mapa_kv', 'script': 'tests/correr_mapa_kv.py', 'parser': _parse_referencias},
    {'clave': 'matmul', 'script': 'tests/correr_matmul.py', 'parser': _parse_pruebas,
     'opcional': True, 'hardware': 'GPU'},
]

RUTA_A_CLAVE = {s['script']: s['clave'] for s in SUITES}
ETIQUETAS_TABLA = {
    'Tests totales en C': 'tests',
    'Tests totales en LLVM': 'tests_llvm',
    'IR SSA + LLVM': 'tests_ssa',
    'Diferencial C vs LLVM vs SSA+LLVM': 'diferencial',
    'Verificador de IR': 'verificador',
}


def ejecutar_suite(suite, verbose=False):
    entorno = os.environ.copy()
    entorno['PYTHONDONTWRITEBYTECODE'] = '1'
    entorno['PYTHONIOENCODING'] = 'utf-8'
    inicio = time.monotonic()
    try:
        proc = subprocess.run(
            [sys.executable, suite['script']],
            cwd=str(RAIZ), env=entorno,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding='utf-8', errors='replace',
        )
        salida = proc.stdout or ''
        rc = proc.returncode
        error = None
    except OSError as exc:
        salida = ''
        rc = 1
        error = str(exc)
    duracion = time.monotonic() - inicio
    datos = {}
    try:
        datos = suite['parser'](salida)
    except ValueError as exc:
        error = str(exc)
    ok = rc == 0 and error is None and datos.get('fallos', 0) == 0
    resumen = datos.get('resumen', 'sin resumen')
    omitida = False
    if ok and suite.get('opcional'):
        for linea in salida.splitlines():
            if linea.strip().startswith('SKIP:'):
                omitida = True
                resumen = linea.strip()
                break
    if error:
        resumen += ' (%s)' % error
    if verbose:
        print(salida, end='' if salida.endswith('\n') else '\n')
    return {
        'clave': suite['clave'], 'script': suite['script'], 'rc': rc,
        'ok': ok, 'omitida': omitida, 'resumen': resumen, 'datos': datos,
        'duracion': duracion, 'salida': salida, 'error': error,
    }


def _actualiza_resultado(clave, texto, resultado):
    d = resultado['datos']
    if not d:
        return texto

    def sub(patron, reemplazo):
        nonlocal texto
        texto = re.sub(patron, reemplazo, texto, count=1)

    if clave == 'tests':
        sub(r'^\d+ tests\b', '%d tests' % d['total'])
        sub(r'\b\d+ fallos\b', '%d fallos' % d['fallos'])
    elif clave == 'tests_llvm':
        sub(r'^\d+ OK\b', '%d OK' % d['ok'])
        sub(r'· \d+ (FALLO|fallos)', lambda m: '· %d %s' % (d['fallos'], m.group(1)))
        sub(r'· \d+ no soportados', '· %d no soportados' % d['no_soportados'])
        sub(r'\d+/\d+ regresiones LLVM',
            '%d/%d regresiones LLVM' % (d['reg_ok'], d['reg_total']))
    elif clave == 'tests_ssa':
        sub(r'^\d+(?:/\d+)? (tests|OK)',
            lambda m: ('%d/%d %s' % (d['ok'], d['total'], m.group(1))) if m.group(1) == 'tests'
            else '%d OK' % d['ok'])
        sub(r'\b\d+ nodos `phi`', '%d nodos `phi`' % d['phis'])
        sub(r'\b\d+/\d+ regresiones SSA(?! de valores)',
            '%d/%d regresiones SSA' % (d['reg_ok'], d['reg_total']))
        sub(r'\b\d+/\d+ regresiones SSA de valores',
            '%d/%d regresiones SSA de valores' % (d['val_ok'], d['val_total']))
    elif clave == 'diferencial':
        sub(r'^\d+/\d+', '%d/%d' % (d['ok'], d['total']))
        sub(r'argv real \d+/\d+', 'argv real %d/%d' % (d['argv_ok'], d['argv_total']))
    elif clave == 'verificador':
        sub(r'^\d+/\d+ IR válidas', '%d/%d IR válidas' % (d['ok'], d['total']))
        sub(r'\b\d+ (casos inválidos rechazados|negativos)',
            lambda m: '%d %s' % (d['negativos'], m.group(1)))
        sub(r'\b\d+ regresiones CFG', '%d regresiones CFG' % d['reg_cfg'])
        sub(r'\b\d+ regresiones de efectos', '%d regresiones de efectos' % d['reg_ef'])
        sub(r'\b\d+ de efectos', '%d de efectos' % d['reg_ef'])
        sub(r'\b\d+ regresiones temporales', '%d regresiones temporales' % d['reg_tn'])
        sub(r'\b\d+ temporales', '%d temporales' % d['reg_tn'])
    elif clave == 'fuzz_verificador':
        sub(r'^\d+ casos OK', '%d casos OK' % d['total'])
    elif clave == 'span':
        sub(r'^OK · \d+ nodos', 'OK · %d nodos' % d['total'])
    elif clave == 'carencias':
        sub(r'^\d+/\d+ OK · \d+ pendientes',
            '%d/%d OK · %d pendientes' % (d['ok'], d['total'], d['pendientes']))
    else:
        sub(r'^\d+/\d+ pruebas', '%d/%d pruebas' % (d['ok'], d['total']))
        sub(r'\b\d+ fallos\b', '%d fallos' % d['fallos'])
        if clave == 'tipos_ir':
            for etiqueta in ('IR', 'C', 'LLVM'):
                ok, total = d['golden'][etiqueta]
                sub(r'\b%s \d+/\d+' % etiqueta, '%s %d/%d' % (etiqueta, ok, total))
    return texto


def _clave_fila(etiqueta):
    for script, clave in RUTA_A_CLAVE.items():
        if script in etiqueta:
            return clave
    return ETIQUETAS_TABLA.get(etiqueta.strip())


def _actualiza_tabla(texto, resultados):
    lineas = texto.splitlines(keepends=True)
    for i, linea in enumerate(lineas):
        if not linea.startswith('|'):
            continue
        celdas = linea.split('|')
        if len(celdas) < 4:
            continue
        clave = _clave_fila(celdas[1])
        if not clave or clave not in resultados:
            continue
        original = celdas[2]
        contenido = original.strip()
        nuevo = _actualiza_resultado(clave, contenido, resultados[clave])
        if nuevo != contenido:
            inicio = original[:len(original) - len(original.lstrip())]
            fin = original[len(original.rstrip()):]
            celdas[2] = inicio + nuevo + fin
            lineas[i] = '|'.join(celdas)
    return ''.join(lineas)


def _actualiza_prosa(texto, resultados):
    if all(k in resultados for k in (
            'tests', 'tests_llvm', 'tests_ssa', 'diferencial', 'verificador',
            'optimizador', 'pases_ssa', 'constantes', 'genericos',
            'option_result', 'enums', 'faltantes', 'stdlib', 'agentes',
            'efectos', 'memoria', 'referencias', 'gpu_ir', 'gpu_buffering',
            'graphics_vulkan', 'verificador_ast', 'fuzz',
            'fuzz_verificador', 'tipos_comun', 'tipos_ir', 'span',
            'carencias')):
        r = resultados
        reemplazos = [
            (r'\bC \d+ tests \(\d+ fallos',
             'C %d tests (%d fallos' % (r['tests']['datos']['total'], r['tests']['datos']['fallos'])),
            (r'\bLLVM \d+ OK \+ \d+/\d+ regresiones',
             'LLVM %d OK + %d/%d regresiones' % (
                 r['tests_llvm']['datos']['ok'],
                 r['tests_llvm']['datos']['reg_ok'],
                 r['tests_llvm']['datos']['reg_total'])),
            (r'SSA\+LLVM \d+ OK \+ \d+ nodos `phi` \+ \d+/\d+ regresiones \+ \d+/\d+ valores SSA',
             'SSA+LLVM %d OK + %d nodos `phi` + %d/%d regresiones + %d/%d valores SSA' % (
                 r['tests_ssa']['datos']['ok'], r['tests_ssa']['datos']['phis'],
                 r['tests_ssa']['datos']['reg_ok'], r['tests_ssa']['datos']['reg_total'],
                 r['tests_ssa']['datos']['val_ok'], r['tests_ssa']['datos']['val_total'])),
            (r'\bdiferencial \d+/\d+',
             'diferencial %d/%d' % (r['diferencial']['datos']['ok'], r['diferencial']['datos']['total'])),
            (r'verificador \d+/\d+ IR válidas \+ \d+ negativos \+ \d+ regresiones CFG \+ \d+ de efectos \+ \d+ temporales',
             'verificador %d/%d IR válidas + %d negativos + %d regresiones CFG + %d de efectos + %d temporales' % (
                 r['verificador']['datos']['ok'], r['verificador']['datos']['total'],
                 r['verificador']['datos']['negativos'], r['verificador']['datos']['reg_cfg'],
                 r['verificador']['datos']['reg_ef'], r['verificador']['datos']['reg_tn'])),
        ]
        nombres = [
            ('optimizador', 'optimizador'), ('pases_ssa', 'pases SSA'),
            ('constantes', 'constantes'), ('genericos', 'genéricos'),
            ('option_result', 'Option/Result'), ('enums', 'enums'),
            ('efectos', 'efectos'), ('gpu_ir', 'GPU/RT a IR'),
            ('verificador_ast', 'verificador AST'), ('fuzz', 'fuzzing/propiedades'),
            ('tipos_comun', 'tipos comunes'), ('faltantes', 'faltantes y herramientas'),
            ('agentes', 'herramientas para agentes e IA verificada'),
            ('stdlib', 'biblioteca estándar mínima'), ('carencias', 'carencias'),
        ]
        for clave, etiqueta in nombres:
            d = r[clave]['datos']
            reemplazos.append((
                r'\b%s \d+/\d+' % re.escape(etiqueta),
                '%s %d/%d' % (etiqueta, d['ok'], d['total'])))
        reemplazos.extend([
            (r'memoria mutable y ownership \d+/\d+ pruebas · \d+ fallos',
             'memoria mutable y ownership %d/%d pruebas · %d fallos' % (
                 r['memoria']['datos']['ok'], r['memoria']['datos']['total'],
                 r['memoria']['datos']['fallos'])),
            (r'referencias inmutables y mutables \d+/\d+',
             'referencias inmutables y mutables %d/%d' % (
                 r['referencias']['datos']['ok'], r['referencias']['datos']['total'])),
            (r'buffering GPU \d+/\d+ y Vulkan \d+/\d+',
             'buffering GPU %d/%d y Vulkan %d/%d' % (
                 r['gpu_buffering']['datos']['ok'], r['gpu_buffering']['datos']['total'],
                 r['graphics_vulkan']['datos']['ok'], r['graphics_vulkan']['datos']['total'])),
            (r'fuzzing del verificador \d+ casos OK',
             'fuzzing del verificador %d casos OK' % r['fuzz_verificador']['datos']['total']),
            (r'tipos IR \d+/\d+ pruebas · \d+ fallos \(golden: IR \d+/\d+, C \d+/\d+, LLVM \d+/\d+\)',
             'tipos IR %d/%d pruebas · %d fallos (golden: IR %d/%d, C %d/%d, LLVM %d/%d)' % (
                 r['tipos_ir']['datos']['ok'], r['tipos_ir']['datos']['total'],
                 r['tipos_ir']['datos']['fallos'],
                 r['tipos_ir']['datos']['golden']['IR'][0], r['tipos_ir']['datos']['golden']['IR'][1],
                 r['tipos_ir']['datos']['golden']['C'][0], r['tipos_ir']['datos']['golden']['C'][1],
                 r['tipos_ir']['datos']['golden']['LLVM'][0], r['tipos_ir']['datos']['golden']['LLVM'][1])),
            (r'span del AST OK \(\d+ nodos\)',
             'span del AST OK (%d nodos)' % r['span']['datos']['total']),
        ])
        for patron, reemplazo in reemplazos:
            texto = re.sub(patron, lambda m, v=reemplazo: v, texto)

    # Referencias con ruta de script en el texto, p. ej. `tests/correr_enums.py` (147/147).
    for clave, script in RUTA_A_CLAVE.items():
        if clave not in resultados or not resultados[clave]['datos']:
            continue
        d = resultados[clave]['datos']
        patron = re.compile(r'(' + re.escape(script) + r'`?(?:\s*\(|\s+))(\d+)/(\d+)')
        texto = patron.sub(lambda m: m.group(1) + '%d/%d' % (d['ok'], d['total']), texto)
    return texto


def actualizar_docs(resultados):
    por_clave = {r['clave']: r for r in resultados}
    docs = [RAIZ / 'README.md', RAIZ / 'docs' / 'ESTADO_REAL.md']
    for ruta in docs:
        with open(ruta, encoding='utf-8', newline='') as f:
            original = f.read()
        nuevo = _actualiza_tabla(original, por_clave)
        nuevo = _actualiza_prosa(nuevo, por_clave)
        if nuevo != original:
            with open(ruta, 'w', encoding='utf-8', newline='') as f:
                f.write(nuevo)
            print('Actualizado: %s' % ruta.relative_to(RAIZ))
        else:
            print('Sin cambios: %s' % ruta.relative_to(RAIZ))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--actualizar-docs', action='store_true',
                        help='Actualiza los conteos medidos en README.md y docs/ESTADO_REAL.md')
    parser.add_argument('-v', '--verbose', action='store_true',
                        help='Muestra tambien la salida completa de cada suite')
    args = parser.parse_args()

    resultados = []
    total = len(SUITES)
    for i, suite in enumerate(SUITES, 1):
        r = ejecutar_suite(suite, verbose=args.verbose)
        resultados.append(r)
        if r['omitida']:
            estado = 'SKIP '
        elif r['ok']:
            estado = 'OK   '
        else:
            estado = 'FALLO'
        print('[%2d/%d] %s %-34s %s (%.1fs)' % (
            i, total, estado, r['script'], r['resumen'], r['duracion']), flush=True)
        if not r['ok'] and not args.verbose:
            lineas = r['salida'].splitlines()
            for linea in lineas[-12:]:
                print('         | %s' % linea)
    verdes = sum(1 for r in resultados if r['ok'] and not r['omitida'])
    omitidas = [r['script'] for r in resultados if r['omitida']]
    fallidas = [r['script'] for r in resultados if not r['ok']]
    print()
    print('Resumen: %d/%d suites en verde · %d opcionales omitidas · %d con fallos' % (
        verdes, total, len(omitidas), len(fallidas)))
    if omitidas:
        print('Suites opcionales omitidas: %s' % ', '.join(omitidas))
    if fallidas:
        print('Suites con fallos: %s' % ', '.join(fallidas))
    if args.actualizar_docs:
        if fallidas:
            print('No se actualizan README.md ni docs/ESTADO_REAL.md porque hay suites con fallos.')
        else:
            actualizar_docs(resultados)
    return 0 if not fallidas else 1


if __name__ == '__main__':
    sys.exit(main())
