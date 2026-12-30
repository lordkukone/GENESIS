# -*- coding: utf-8 -*-
"""Paridad de la Fase 5: pipeline unificado de Stage1 contra Python/goldens.

Ejecuta stage1/gen_pipeline.gen con gen_cli.py run --via c, comprueba
determinismo y compara la unica cadena integrada: flujo base y flujo con
efectos contra tests/golden_buffy_pipeline*.json, contra la salida Python y
contra las claves de los indices. Incluye `pruebas_ef/viva.ssa` y
`pruebas_ef/memoria_viva.ssa` con `pruebas_internas=true` para verificar que
el flag conectado a `pipe_flujo_ef` llega a efectos, verificador y optimizador
y tiene efecto real; `memoria_viva` parte de un `.gen` real con
`__rt_memoria_viva` y `__rt_memoria_liberar` y SSA generada desde el fuente.
Comprueba ademas negativas.

Comando exacto: PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_pipeline.py
"""
import hashlib
import json
import os
import re
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(RAIZ, 'tests')
STAGE1 = os.path.join(RAIZ, 'stage1')
sys.path.insert(0, TESTS)
sys.path.insert(0, STAGE1)

import paridad_buffy  # noqa: E402

def _golden(nombre):
    ruta = os.path.join(TESTS, nombre)
    with open(ruta, encoding='utf-8') as f:
        return json.load(f)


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
    for linea in texto.splitlines():
        if linea.startswith('FLUJO|'):
            rel = linea[len('FLUJO|'):]
            cur = {
                'ssa_err': None, 'ssa_flag': None, 'ssa_l': [],
                'vir': None,
                'vssa_ok': False, 'vssa': [],
                'sccp': None, 'sccp_l': [], 'cse': None, 'cse_l': [],
                'res': None, 'opt_flag': None, 'opt_l': [],
                'vopt_ok': False, 'vopt': [],
            }
            crudos[rel] = cur
            continue
        if linea.startswith('FLUJOEF|'):
            cur = None
            continue
        if cur is None:
            continue
        if linea.startswith('FVIR|'):
            cur['vir'] = []
        elif linea.startswith('VIR|'):
            if cur['vir'] is None:
                cur['vir'] = []
            cur['vir'].append(_diag(linea[len('VIR|'):]))
        elif linea.startswith('FSSAERR|'):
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
        vir = c['vir']
        if c['ssa_err'] is not None:
            res[rel] = {
                'ssa': {'texto': '', 'error': c['ssa_err']},
                'verificador_ir': vir,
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
            'verificador_ir': vir,
            'verificador_ssa': c['vssa'] if c['vssa_ok'] else None,
            'pases': pases,
            'optimizador': (
                _texto(c['opt_l'], bool(c['opt_flag']))
                if c['opt_flag'] is not None else None
            ),
            'verificador_opt': c['vopt'] if c['vopt_ok'] else None,
        }
    return res


def parsear_flujo_ef(texto):
    crudos = {}
    cur = None
    for linea in texto.splitlines():
        if linea.startswith('FLUJOEF|'):
            rel = linea[len('FLUJOEF|'):]
            cur = {'diag_ssa': [], 'opt_flag': None, 'opt_l': [], 'diag_opt': None}
            crudos[rel] = cur
            continue
        if linea.startswith('FLUJO|'):
            cur = None
            continue
        if cur is None:
            continue
        if linea.startswith('V|'):
            cur['diag_ssa'].append(_diag(linea[len('V|'):]))
        elif linea.startswith('FOEF|'):
            cur['opt_flag'] = int(linea[len('FOEF|'):])
        elif linea.startswith('LOPTEF|'):
            cur['opt_l'].append(linea[len('LOPTEF|'):])
        elif linea.startswith('FVOPTEF|'):
            cur['diag_opt'] = []
        elif linea.startswith('V2E|'):
            cur['diag_opt'].append(_diag(linea[len('V2E|'):]))
    res = {}
    for rel in sorted(crudos):
        c = crudos[rel]
        opt = None
        if c['opt_flag'] is not None:
            opt = _texto(c['opt_l'], bool(c['opt_flag']))
        res[rel] = {
            'diag_ssa': c['diag_ssa'],
            'opt': opt,
            'diag_opt': c['diag_opt'],
        }
    return res


def _lineas_archivo(ruta):
    if not os.path.exists(ruta):
        return []
    with open(ruta, encoding='utf-8') as f:
        lineas = f.read().splitlines()
    return [l.strip() for l in lineas
            if l.strip() and not l.strip().startswith(';')]


def _lineas_indice(carpeta):
    return _lineas_archivo(os.path.join(carpeta, '_indice.txt'))


def _sha256(texto):
    return hashlib.sha256(texto.encode('utf-8')).hexdigest()


def revisa_limpieza_mains():
    """gen_pipeline.gen solo debe conservar el main del pipeline."""
    ruta = os.path.join(STAGE1, 'gen_pipeline.gen')
    with open(ruta, encoding='utf-8') as f:
        texto = f.read()
    fns = re.findall(r'^fn\s+([A-Za-z_]\w*)\s*\(', texto, re.M)
    mains = [n for n in fns if n == 'main']
    mod_mains = [n for n in fns if n.endswith('_main')]
    fallos = 0
    if len(mains) != 1:
        print('FALLA mains        se esperaba un unico main; hay %d: %s' % (
            len(mains), mains))
        fallos += 1
    if mod_mains:
        print('FALLA mains_modulo mains de modulo: %s' % ', '.join(mod_mains))
        fallos += 1
    if 'main_orig' in texto:
        print('FALLA main_orig    gen_pipeline.gen contiene main_orig')
        fallos += 1
    if fallos == 0:
        print('OK    %-12s solo main del pipeline; 0 mains de modulo; 0 main_orig' % 'mains')
    return fallos


def _claves_esperadas():
    base = _lineas_archivo(os.path.join(TESTS, 'paridad_buffy',
                                        '_indice_ssa.txt'))
    ef = []
    for nom in _lineas_indice(os.path.join(STAGE1, 'casos_opt_ef')):
        ef.append('opt_ef/' + nom + '.ssa')
    for linea in _lineas_indice(os.path.join(STAGE1,
                                             'casos_verificador_ef')):
        p = linea.split('|')
        if len(p) >= 2:
            ef.append('verificador_ef/' + p[0].strip())
    for nom in _lineas_indice(os.path.join(STAGE1, 'casos_opt_pruebas')):
        ef.append('pruebas_ef/' + nom + '.ssa')
    return base, ef


def _efectos_de(carpeta, base):
    with open(os.path.join(carpeta, base + '.gen'), encoding='utf-8') as f:
        return paridad_buffy.efectos_de_texto(f.read())


def _diag_ssa(ssa, efectos):
    return [d.to_dict() for d in paridad_buffy.verificar_ir(
        ssa, exigir_ssa=True, efectos=efectos)]


def esperado_flujo_ef():
    res = {}
    casos_opt = os.path.join(STAGE1, 'casos_opt_ef')
    for nom in _lineas_indice(casos_opt):
        efectos = _efectos_de(casos_opt, nom)
        with open(os.path.join(casos_opt, nom + '.ssa'), encoding='utf-8') as f:
            ssa = f.read()
        d1 = _diag_ssa(ssa, efectos)
        op = paridad_buffy.optimiza_ssa(ssa, efectos=efectos,
                                        inline=True, usar_ia=True)
        d2 = _diag_ssa(op, efectos)
        res['opt_ef/' + nom + '.ssa'] = {
            'diag_ssa': d1, 'opt': op, 'diag_opt': d2,
        }
    casos_ver = os.path.join(STAGE1, 'casos_verificador_ef')
    for linea in _lineas_indice(casos_ver):
        p = linea.split('|')
        if len(p) < 2:
            continue
        caso = p[0].strip()
        base = p[1].strip()
        efectos = _efectos_de(casos_ver, base)
        with open(os.path.join(casos_ver, caso), encoding='utf-8') as f:
            ssa = f.read()
        d = _diag_ssa(ssa, efectos)
        res['verificador_ef/' + caso] = {
            'diag_ssa': d, 'opt': None, 'diag_opt': None,
        }
    casos_pr = os.path.join(STAGE1, 'casos_opt_pruebas')
    for nom in _lineas_indice(casos_pr):
        with open(os.path.join(casos_pr, nom + '.gen'), encoding='utf-8') as f:
            fuente = f.read()
        ast = paridad_buffy.parsear(fuente)
        paridad_buffy.analiza(ast, pruebas_internas=True)
        efectos = paridad_buffy.analiza_efectos(ast, pruebas_internas=True)
        with open(os.path.join(casos_pr, nom + '.ssa'), encoding='utf-8') as f:
            ssa = f.read()
        d1 = [d.to_dict() for d in paridad_buffy.verificar_ir(
            ssa, exigir_ssa=True, efectos=efectos, pruebas_internas=True)]
        op = paridad_buffy.optimiza_ssa(
            ssa, efectos=efectos, inline=True, usar_ia=True,
            pruebas_internas=True)
        d2 = [d.to_dict() for d in paridad_buffy.verificar_ir(
            op, exigir_ssa=True, efectos=efectos, pruebas_internas=True)]
        res['pruebas_ef/' + nom + '.ssa'] = {
            'diag_ssa': d1, 'opt': op, 'diag_opt': d2,
        }
    return res


def main():
    cli = os.path.join(RAIZ, 'src', 'tools', 'gen_cli.py')
    programa = os.path.join(RAIZ, 'stage1', 'gen_pipeline.gen')
    r = subprocess.run([sys.executable, cli, 'run', programa, '--via', 'c'],
                       cwd=RAIZ, capture_output=True, text=True, encoding='utf-8')
    if r.returncode != 0:
        print('FALLA gen_pipeline.gen rc=%d' % r.returncode)
        print(r.stderr.strip())
        return 1
    r2 = subprocess.run([sys.executable, cli, 'run', programa, '--via', 'c'],
                        cwd=RAIZ, capture_output=True, text=True, encoding='utf-8')
    fallos = 0
    total = 0
    if r2.returncode != 0:
        print('FALLA determinismo rc=%d' % r2.returncode)
        print(r2.stderr.strip())
        fallos += 1
    elif r.stdout != r2.stdout:
        print('FALLA determinismo salidas distintas')
        fallos += 1
    else:
        print('OK    %-12s sha256=%s' % ('determinismo', _sha256(r.stdout)))
    total += 1
    lineas = r.stdout.splitlines()
    etiquetas = [l[len('MODULO|'):] for l in lineas if l.startswith('MODULO|')]
    if etiquetas != ['cadena']:
        print('FALLA secciones    esperadas=[cadena] obtenidas=%s' % etiquetas)
        fallos += 1
    else:
        print('OK    %-12s secciones=[cadena]' % 'secciones')
    total += 1
    fallos += revisa_limpieza_mains()
    flujo = {}
    flujo_ef = {}
    claves_base, claves_ef = _claves_esperadas()
    golden_base = _golden('golden_buffy_pipeline.json')
    golden_ef = _golden('golden_buffy_pipeline_ef.json')
    oracle_base = paridad_buffy.actual_pipeline()
    oracle_ef = esperado_flujo_ef()
    for nombre, a, b in (
            ('golden_base', golden_base, oracle_base),
            ('golden_ef', golden_ef, oracle_ef)):
        total += 1
        d = paridad_buffy._diferencia(a, b)
        if d:
            print('FALLA %-12s %s' % (nombre, d))
            fallos += 1
        else:
            print('OK    %-12s %d entradas' % (nombre, len(a)))
    for nombre, claves, datos in (
            ('indice_base', claves_base, golden_base),
            ('indice_ef', claves_ef, golden_ef)):
        total += 1
        if set(claves) != set(datos):
            print('FALLA %-12s indice=%d golden=%d faltan=%s sobran=%s' % (
                nombre, len(claves), len(datos),
                sorted(set(claves) - set(datos)),
                sorted(set(datos) - set(claves))))
            fallos += 1
        else:
            print('OK    %-12s %d entradas' % (nombre, len(claves)))
    if 'cadena' not in etiquetas:
        print('FALLA cadena       falta seccion MODULO|cadena')
        fallos += 1
        total += 1
    else:
        texto = '\n'.join(l for l in lineas if not l.startswith('MODULO|'))
        flujo = parsear_flujo(texto)
        flujo_ef = parsear_flujo_ef(texto)
        for nombre, actual, esperado in (
                ('flujo', flujo, golden_base),
                ('flujo_ef', flujo_ef, golden_ef)):
            total += 1
            d = paridad_buffy._diferencia(actual, esperado)
            if d:
                print('FALLA %-12s %s' % (nombre, d))
                fallos += 1
            else:
                print('OK    %-12s %d entradas' % (nombre, len(esperado)))
        cadena = dict(flujo)
        cadena.update(flujo_ef)
        esperado_cadena = dict(golden_base)
        esperado_cadena.update(golden_ef)
        total += 1
        d = paridad_buffy._diferencia(cadena, esperado_cadena)
        if d:
            print('FALLA %-12s %s' % ('cadena', d))
            fallos += 1
        else:
            print('OK    %-12s %d entradas (base=%d ef=%d)' % (
                'cadena', len(esperado_cadena), len(golden_base),
                len(golden_ef)))

    neg_ok = 0
    neg_total = 0
    for rel in ('ir/cfg_etiqueta_duplicada.ir', 'ir/cfg_salto_inexistente.ir',
                'ir/malo_cierre.ir', 'ir/malo_etiqueta.ir', 'ir/malo_tipo.ir',
                'ssa/malo_phi.ssa', 'ssa/malo_slot_ssa.ssa'):
        neg_total += 1
        item = flujo.get(rel, {})
        ssa_err = (item.get('ssa') or {}).get('error')
        vdiag = item.get('verificador_ssa') or []
        vnormal = item.get('verificador_ir') or []
        if ssa_err or vdiag or vnormal:
            neg_ok += 1
        else:
            print('FALLA negativa   %s no fue rechazada' % rel)
            fallos += 1
    for rel, codigos in (
            ('verificador_ef/falta_io.ssa', ('IR108', 'IR109')),
            ('verificador_ef/panico_no_previsto.ssa', ('IR108',)),
            ('verificador_ef/pura_mal.ssa', ('IR108', 'IR109')),
            ('verificador_ef/falta_entorno.ssa', ('IR108', 'IR109')),
            ('verificador_ef/falta_panico.ssa', ('IR108', 'IR109'))):
        neg_total += 1
        item = flujo_ef.get(rel, {})
        vistos = [x.get('codigo') for x in item.get('diag_ssa', [])]
        if all(c in vistos for c in codigos):
            neg_ok += 1
        else:
            print('FALLA negativa   %s sin diagnosticos %s' % (rel, codigos))
            fallos += 1
    print('NEGATIVAS=%d/%d' % (neg_ok, neg_total))
    print('TOTAL=%d FALLOS=%d' % (total + neg_total, fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
