# -*- coding: utf-8 -*-
"""Paridad de la Fase 5: pipeline unificado de Stage1 contra Python/goldens.

Ejecuta stage1/gen_pipeline.gen con gen_cli.py run --via c y compara sus
secciones (CFG, SSA, efectos, verificador, pases, optimizador y flujo) con los
goldens de tests/ y con el golden de flujo. Comprueba ademas negativas.

Comando exacto: PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_pipeline.py
"""
import json
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(RAIZ, 'tests')
STAGE1 = os.path.join(RAIZ, 'stage1')
sys.path.insert(0, TESTS)
sys.path.insert(0, STAGE1)

import paridad_buffy  # noqa: E402
import paridad_cfg  # noqa: E402
import paridad_ssa  # noqa: E402
import paridad_efectos  # noqa: E402
import paridad_verificador  # noqa: E402
import paridad_pases  # noqa: E402
import paridad_opt  # noqa: E402

GOLDEN_DIR = os.path.join(RAIZ, 'tests')


def _golden(nombre):
    ruta = os.path.join(GOLDEN_DIR, nombre)
    with open(ruta, encoding='utf-8') as f:
        return json.load(f)


def separar_modulos(texto):
    partes = {}
    actual = None
    buf = []
    for linea in texto.splitlines():
        if linea.startswith('MODULO|'):
            if actual is not None:
                partes[actual] = '\n'.join(buf)
            actual = linea[len('MODULO|'):]
            buf = []
        else:
            buf.append(linea)
    if actual is not None:
        partes[actual] = '\n'.join(buf)
    return partes


def _texto(lineas, flag):
    t = '\n'.join(lineas)
    if flag:
        t += '\n'
    return t


def _diag(txt):
    p = txt.split('|', 3)
    if len(p) < 4:
        return {'fase': 'verificador', 'codigo': '?', 'mensaje': txt,
                'linea': 0, 'columna': 0}
    return {
        'fase': 'verificador',
        'codigo': p[2],
        'mensaje': p[3],
        'linea': int(p[0]),
        'columna': int(p[1]),
    }


def parsear_flujo(texto):
    crudos = {}
    cur = None
    rel = None
    for linea in texto.splitlines():
        if linea.startswith('FLUJO|'):
            rel = linea[len('FLUJO|'):]
            cur = {
                'ssa_err': None, 'ssa_flag': None, 'ssa_l': [],
                'vssa_ok': False, 'vssa': [],
                'sccp': None, 'sccp_l': [], 'cse': None, 'cse_l': [],
                'res': None, 'opt_flag': None, 'opt_l': [],
                'vopt_ok': False, 'vopt': [],
            }
            crudos[rel] = cur
            continue
        if cur is None:
            continue
        if linea.startswith('FSSAERR|'):
            cur['ssa_err'] = linea[len('FSSAERR|'):]
        elif linea.startswith('FSSAOK|'):
            cur['ssa_flag'] = int(linea[len('FSSAOK|'):])
        elif linea.startswith('LSSA|'):
            cur['ssa_l'].append(linea[len('LSSA|'):])
        elif linea.startswith('FVSSA|'):
            cur['vssa_ok'] = True
        elif linea.startswith('V|'):
            cur['vssa'].append(_diag(linea[len('V|'):]))
        elif linea.startswith('FSCCP|'):
            p = linea.split('|')
            cur['sccp'] = {'cambios': int(p[1]), 'flag': int(p[2])}
        elif linea.startswith('LSCCP|'):
            cur['sccp_l'].append(linea[len('LSCCP|'):])
        elif linea.startswith('FCSE|'):
            p = linea.split('|')
            cur['cse'] = {'cambios': int(p[1]), 'flag': int(p[2])}
        elif linea.startswith('LCSE|'):
            cur['cse_l'].append(linea[len('LCSE|'):])
        elif linea.startswith('FRES|'):
            p = linea.split('|')
            claves = ['lineas', 'bloques', 'phis', 'alias',
                      'ramas', 'saltos', 'funciones', 'llamadas']
            cur['res'] = {k: int(p[i + 1]) for i, k in enumerate(claves)}
        elif linea.startswith('FOPT|'):
            cur['opt_flag'] = int(linea[len('FOPT|'):])
        elif linea.startswith('LOPT|'):
            cur['opt_l'].append(linea[len('LOPT|'):])
        elif linea.startswith('FVEROPT|'):
            cur['vopt_ok'] = True
        elif linea.startswith('V2|'):
            cur['vopt'].append(_diag(linea[len('V2|'):]))

    res = {}
    for rel in sorted(crudos):
        c = crudos[rel]
        if c['ssa_err'] is not None:
            res[rel] = {
                'ssa': {'texto': '', 'error': c['ssa_err']},
                'verificador_ssa': None,
                'pases': None,
                'optimizador': None,
                'verificador_opt': None,
            }
            continue
        ssa_txt = _texto(c['ssa_l'], bool(c['ssa_flag']))
        pases = None
        if c['sccp'] is not None:
            pases = {
                'sccp': {
                    'texto': _texto(c['sccp_l'], bool(c['sccp']['flag'])),
                    'cambios': c['sccp']['cambios'],
                },
                'cse': {
                    'texto': _texto(c['cse_l'], bool(c['cse']['flag'])),
                    'cambios': c['cse']['cambios'],
                },
                'resumen': c['res'],
            }
        res[rel] = {
            'ssa': {'texto': ssa_txt, 'error': None},
            'verificador_ssa': c['vssa'] if c['vssa_ok'] else None,
            'pases': pases,
            'optimizador': (
                _texto(c['opt_l'], bool(c['opt_flag']))
                if c['opt_flag'] is not None else None
            ),
            'verificador_opt': c['vopt'] if c['vopt_ok'] else None,
        }
    return res


def esperado_verificador():
    exp = _golden('golden_buffy_verificador.json')
    casos = paridad_verificador.CASOS
    gv = paridad_verificador.gen_verificador
    indice = os.path.join(casos, '_indice.txt')
    if os.path.exists(indice):
        for nom in sorted(os.listdir(casos)):
            if nom.startswith('_') or nom in ('', '.', '..'):
                continue
            ruta = os.path.join(casos, nom)
            if not os.path.isfile(ruta):
                continue
            with open(ruta, encoding='utf-8') as f:
                texto = f.read()
            exp['casos/' + nom] = {
                'normal': [d.to_dict() for d in gv.verificar_ir(texto, exigir_ssa=False)],
                'ssa': [d.to_dict() for d in gv.verificar_ir(texto, exigir_ssa=True)],
            }
    return exp


def main():
    cli = os.path.join(RAIZ, 'src', 'tools', 'gen_cli.py')
    programa = os.path.join(RAIZ, 'stage1', 'gen_pipeline.gen')
    r = subprocess.run([sys.executable, cli, 'run', programa, '--via', 'c'],
                       cwd=RAIZ, capture_output=True, text=True, encoding='utf-8')
    if r.returncode != 0:
        print('FALLA gen_pipeline.gen rc=%d' % r.returncode)
        print(r.stderr.strip())
        return 1
    modulos = separar_modulos(r.stdout)
    fallos = 0

    esperado_opt = _golden('golden_buffy_optimizador.json')
    esperado_opt.update(paridad_opt.esperado_extra())
    pruebas = [
        ('cfg', paridad_cfg.parsear_salida, _golden('golden_buffy_cfg.json')),
        ('ssa', paridad_ssa.parsear_salida, _golden('golden_buffy_ssa.json')),
        ('efectos', paridad_efectos.parsear_salida, _golden('golden_buffy_efectos.json')),
        ('verificador', paridad_verificador.parsear_salida, esperado_verificador()),
        ('pases', paridad_pases.parsear_salida, _golden('golden_buffy_pases_ssa.json')),
        ('optimizador', paridad_opt.parsear_salida, esperado_opt),
    ]
    for nombre, parser, esperado in pruebas:
        if nombre not in modulos:
            print('FALLA %-12s falta seccion MODULO|%s' % (nombre, nombre))
            fallos += 1
            continue
        obtenido = parser(modulos[nombre])
        d = paridad_buffy._diferencia(obtenido, esperado)
        if d:
            print('FALLA %-12s %s' % (nombre, d))
            fallos += 1
        else:
            print('OK    %-12s %d entradas' % (nombre, len(esperado)))

    if 'flujo' not in modulos:
        print('FALLA flujo        falta seccion MODULO|flujo')
        fallos += 1
    else:
        flujo = parsear_flujo(modulos['flujo'])
        esperado_flujo = _golden('golden_buffy_pipeline.json')
        d = paridad_buffy._diferencia(flujo, esperado_flujo)
        if d:
            print('FALLA %-12s %s' % ('flujo', d))
            fallos += 1
        else:
            print('OK    %-12s %d entradas' % ('flujo', len(esperado_flujo)))

    neg_ok = 0
    neg_total = 0
    for rel in ('ir/cfg_etiqueta_duplicada.ir', 'ir/cfg_salto_inexistente.ir',
                'ssa/malo_phi.ssa', 'ssa/malo_slot_ssa.ssa'):
        neg_total += 1
        item = flujo.get(rel, {}) if 'flujo' in modulos else {}
        ssa_err = (item.get('ssa') or {}).get('error')
        vdiag = item.get('verificador_ssa') or []
        if ssa_err or vdiag:
            neg_ok += 1
        else:
            print('FALLA negativa   %s no fue rechazada' % rel)
            fallos += 1
    ver = paridad_verificador.parsear_salida(modulos.get('verificador', ''))
    for rel in ('ir/malo_cierre.ir', 'ir/malo_etiqueta.ir', 'ir/malo_tipo.ir'):
        neg_total += 1
        item = ver.get(rel, {})
        if item.get('normal'):
            neg_ok += 1
        else:
            print('FALLA negativa   %s no tiene diagnostico normal' % rel)
            fallos += 1
    print('NEGATIVAS=%d/%d' % (neg_ok, neg_total))
    print('TOTAL=7 FALLOS=%d' % fallos)
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
