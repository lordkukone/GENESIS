# -*- coding: utf-8 -*-
"""Paridad del port stage1/gen_opt_ssa.gen contra gen_opt_ssa.py.

Corpus: tests/paridad_buffy/ssa/opt_*.ssa y stage1/casos_opt/*.ssa
Comando exacto: PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_opt.py
"""
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(RAIZ, 'tests')
CASOS_OPT = os.path.join(RAIZ, 'stage1', 'casos_opt')
sys.path.insert(0, TESTS)

import paridad_buffy  # noqa: E402


def esperado_extra():
    res = {}
    if os.path.isdir(CASOS_OPT):
        for nombre in sorted(os.listdir(CASOS_OPT)):
            if not nombre.endswith('.ssa'):
                continue
            with open(os.path.join(CASOS_OPT, nombre), encoding='utf-8') as f:
                res[nombre] = _resultado_python(f.read())
    return res


def _resultado_python(texto):
    p_out, p_n = paridad_buffy.pliega_ssa(texto)
    a_out, a_n = paridad_buffy.propaga_alias_ssa(texto)
    d_out, d_n = paridad_buffy.elimina_muertos_ssa(texto)
    i_out, i_n = paridad_buffy.inline_ssa(texto)
    e_out, e_n = paridad_buffy.aplica_egraph_ssa(texto)
    return {
        'pliega': {'texto': p_out, 'cambios': p_n},
        'alias': {'texto': a_out, 'cambios': a_n},
        'muertos': {'texto': d_out, 'cambios': d_n},
        'inline': {'texto': i_out, 'cambios': i_n},
        'egraph': {'texto': e_out, 'cambios': e_n},
        'optimiza_sin_inline': paridad_buffy.optimiza_ssa(
            texto, inline=False, usar_ia=False),
        'optimiza_con_inline': paridad_buffy.optimiza_ssa(
            texto, inline=True, usar_ia=False),
        'optimiza_ia': paridad_buffy.optimiza_ssa(
            texto, inline=True, usar_ia=True),
    }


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
            seccion = ('opt', p[1], 0, int(p[2]))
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
        else:
            print('OK    %-20s pliega=%d alias=%d muertos=%d inline=%d egraph=%d' % (
                archivo,
                esperado[archivo]['pliega']['cambios'],
                esperado[archivo]['alias']['cambios'],
                esperado[archivo]['muertos']['cambios'],
                esperado[archivo]['inline']['cambios'],
                esperado[archivo]['egraph']['cambios']))
    for archivo in sorted(obtenido):
        if archivo not in esperado:
            print('FALLA %-20s sobra en la salida del port' % archivo)
            fallos += 1
    print('TOTAL=%d FALLOS=%d' % (len(esperado), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
