# -*- coding: utf-8 -*-
"""Paridad de los modulos de Buffy contra la implementacion Python.

Corpus: tests/paridad_buffy/efectos/*.gen, ir/*.ir, ssa/*.ssa
Golden: tests/golden_buffy_*.json
Comando exacto: python tests/paridad_buffy.py
Para regenerar goldens: python tests/paridad_buffy.py --actualizar
"""
import glob
import json
import os
import sys

RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(RAIZ, '..', 'src')
sys.path.insert(0, os.path.join(SRC, 'parser'))
sys.path.insert(0, os.path.join(SRC, 'semantica'))
sys.path.insert(0, os.path.join(SRC, 'ir'))

from gen_parser import parsear  # noqa: E402
from gen_tipos import analiza  # noqa: E402
from gen_efectos import analiza_efectos  # noqa: E402
from gen_verificador import analizar_ir, verificar_ir  # noqa: E402
from gen_cfg import construir_cfg  # noqa: E402
from gen_pases_ssa import sccp_ssa, cse_ssa, resumen_ssa  # noqa: E402
from gen_opt_ssa import (pliega_ssa, propaga_alias_ssa,  # noqa: E402
                         elimina_muertos_ssa, inline_ssa,
                         aplica_egraph_ssa, optimiza_ssa)
from gen_ssa import a_ssa  # noqa: E402

CORPUS = os.path.join(RAIZ, 'paridad_buffy')
GOLDENS = {
    'efectos': 'golden_buffy_efectos.json',
    'cfg': 'golden_buffy_cfg.json',
    'ssa': 'golden_buffy_ssa.json',
    'pases_ssa': 'golden_buffy_pases_ssa.json',
    'optimizador': 'golden_buffy_optimizador.json',
    'verificador': 'golden_buffy_verificador.json',
    'pipeline': 'golden_buffy_pipeline.json',
}


def _leer(ruta):
    return open(ruta, encoding='utf-8').read()


def _json(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + '\n'


def _archivos(patron):
    return sorted(glob.glob(os.path.join(CORPUS, patron)))


def actual_efectos():
    res = {}
    for ruta in _archivos('efectos/*.gen'):
        ast = parsear(_leer(ruta))
        analiza(ast)
        res[os.path.basename(ruta)] = analiza_efectos(ast)
    return res


def actual_cfg():
    res = {}
    for ruta in _archivos('ir/cfg_*.ir'):
        nombre = os.path.basename(ruta)
        try:
            prog = analizar_ir(_leer(ruta))
            por_fn = {}
            for f in prog['funcs']:
                cuerpo = [s for _n, s in f['cuerpo']]
                cfg = construir_cfg(cuerpo)
                dom = cfg.dominadores()
                idom = cfg.idom(dom)
                df = cfg.fronteras(dom, idom)
                arbol = cfg.arbol_dominador(dom, idom)
                por_fn[f['nombre']] = {
                    'bloques': [{'nombre': b.nombre, 'lineas': b.lineas,
                                 'succ': b.succ, 'pred': b.pred}
                                for b in cfg.bloques],
                    'entrada': cfg.entrada,
                    'alcanzables': cfg.alcanzables(),
                    'dom': {k: sorted(v) for k, v in dom.items()},
                    'idom': {k: v for k, v in idom.items()},
                    'fronteras': {k: sorted(v) for k, v in df.items()},
                    'arbol': {k: sorted(v) for k, v in arbol.items()},
                }
            res[nombre] = por_fn
        except ValueError as e:
            res[nombre] = {'error': str(e)}
    return res


def actual_ssa():
    res = {}
    for ruta in (_archivos('ir/cfg_*.ir') + _archivos('ir/malo_*.ir')
                 + _archivos('ssa/*.ssa')):
        nombre = os.path.basename(ruta)
        try:
            res[nombre] = a_ssa(_leer(ruta))
        except ValueError as e:
            res[nombre] = {'error': str(e)}
    return res


def actual_pases_ssa():
    res = {}
    for ruta in _archivos('ssa/pass_*.ssa'):
        texto = _leer(ruta)
        out_sccp, n_sccp = sccp_ssa(texto)
        out_cse, n_cse = cse_ssa(texto)
        res[os.path.basename(ruta)] = {
            'sccp': {'texto': out_sccp, 'cambios': n_sccp},
            'cse': {'texto': out_cse, 'cambios': n_cse},
            'resumen': resumen_ssa(texto),
        }
    return res


def optimizador_de_texto(texto):
    p_out, p_n = pliega_ssa(texto)
    a_out, a_n = propaga_alias_ssa(texto)
    d_out, d_n = elimina_muertos_ssa(texto)
    i_out, i_n = inline_ssa(texto)
    e_out, e_n = aplica_egraph_ssa(texto)
    return {
        'pliega': {'texto': p_out, 'cambios': p_n},
        'alias': {'texto': a_out, 'cambios': a_n},
        'muertos': {'texto': d_out, 'cambios': d_n},
        'inline': {'texto': i_out, 'cambios': i_n},
        'egraph': {'texto': e_out, 'cambios': e_n},
        'optimiza_sin_inline': optimiza_ssa(texto, inline=False, usar_ia=False),
        'optimiza_con_inline': optimiza_ssa(texto, inline=True, usar_ia=False),
        'optimiza_ia': optimiza_ssa(texto, inline=True, usar_ia=True),
        'optimiza_sin_inline_ia': optimiza_ssa(texto, inline=False, usar_ia=True),
        'optimiza_max0': optimiza_ssa(texto, max_vueltas=0),
        'optimiza_max1': optimiza_ssa(texto, max_vueltas=1),
        'optimiza_max_neg': optimiza_ssa(texto, max_vueltas=-1),
    }


def efectos_de_texto(texto):
    ast = parsear(texto)
    analiza(ast)
    return analiza_efectos(ast)


def optimizador_de_texto_efectos(texto, efectos):
    d_out, d_n = elimina_muertos_ssa(texto, efectos=efectos)
    return {
        'muertos': {'texto': d_out, 'cambios': d_n},
        'optimiza_ef': optimiza_ssa(texto, efectos=efectos,
                                    inline=True, usar_ia=True),
        'optimiza_ef_sin_inline': optimiza_ssa(texto, efectos=efectos,
                                               inline=False, usar_ia=False),
        'optimiza_ef_sin_ia': optimiza_ssa(texto, efectos=efectos,
                                           inline=True, usar_ia=False),
        'optimiza_ef_max0': optimiza_ssa(texto, efectos=efectos,
                                         inline=True, max_vueltas=0, usar_ia=True),
        'optimiza_ef_max1': optimiza_ssa(texto, efectos=efectos,
                                         inline=True, max_vueltas=1, usar_ia=True),
        'optimiza_ef_max_neg': optimiza_ssa(texto, efectos=efectos,
                                            inline=True, max_vueltas=-1, usar_ia=True),
    }


def actual_optimizador():
    res = {}
    for ruta in _archivos('ssa/opt_*.ssa'):
        res[os.path.basename(ruta)] = optimizador_de_texto(_leer(ruta))
    return res


def actual_verificador():
    res = {}
    rutas = _archivos('ir/*.ir') + _archivos('ssa/*.ssa')
    for ruta in rutas:
        texto = _leer(ruta)
        rel = os.path.relpath(ruta, CORPUS).replace(os.sep, '/')
        res[rel] = {
            'normal': [d.to_dict() for d in verificar_ir(texto, exigir_ssa=False)],
            'ssa': [d.to_dict() for d in verificar_ir(texto, exigir_ssa=True)],
        }
    return res


def actual_pipeline():
    """Flujo CFG/SSA -> verificador -> pases -> optimizador -> verificador."""
    res = {}
    rutas = (_archivos('ir/cfg_*.ir') + _archivos('ir/malo_*.ir')
             + _archivos('ssa/*.ssa'))
    for ruta in rutas:
        rel = os.path.relpath(ruta, CORPUS).replace(os.sep, '/')
        texto = _leer(ruta)
        ssa_texto = texto
        ssa_error = None
        normal = ([d.to_dict() for d in verificar_ir(texto, exigir_ssa=False)]
                  if rel.startswith('ir/') else None)
        if rel.startswith('ir/'):
            try:
                ssa_texto = a_ssa(texto)
            except ValueError as e:
                ssa_error = str(e)
        if ssa_error is not None:
            res[rel] = {
                'ssa': {'texto': '', 'error': ssa_error},
                'verificador_ir': normal,
                'verificador_ssa': None,
                'pases': None,
                'optimizador': None,
                'verificador_opt': None,
            }
            continue
        diags = [d.to_dict() for d in verificar_ir(ssa_texto, exigir_ssa=True)]
        sccp_t, n_sccp = sccp_ssa(ssa_texto)
        cse_t, n_cse = cse_ssa(ssa_texto)
        resumen = resumen_ssa(ssa_texto)
        opt = optimiza_ssa(ssa_texto, inline=True, usar_ia=True)
        dopt = [d.to_dict() for d in verificar_ir(opt, exigir_ssa=True)]
        res[rel] = {
            'ssa': {'texto': ssa_texto, 'error': None},
            'verificador_ir': normal,
            'verificador_ssa': diags,
            'pases': {
                'sccp': {'texto': sccp_t, 'cambios': n_sccp},
                'cse': {'texto': cse_t, 'cambios': n_cse},
                'resumen': resumen,
            },
            'optimizador': opt,
            'verificador_opt': dopt,
        }
    return res


ACTUALIZADORES = {
    'efectos': actual_efectos,
    'cfg': actual_cfg,
    'ssa': actual_ssa,
    'pases_ssa': actual_pases_ssa,
    'optimizador': actual_optimizador,
    'verificador': actual_verificador,
    'pipeline': actual_pipeline,
}


def _diferencia(a, b, ruta='$'):
    if type(a) is not type(b):
        return '%s: tipo %s != %s' % (ruta, type(a).__name__, type(b).__name__)
    if isinstance(a, dict):
        if set(a) != set(b):
            return '%s: claves actuales=%r esperadas=%r' % (
                ruta, sorted(a), sorted(b))
        for k in sorted(a):
            d = _diferencia(a[k], b[k], '%s.%s' % (ruta, k))
            if d:
                return d
        return None
    if isinstance(a, list):
        if len(a) != len(b):
            return '%s: longitud actual=%d esperada=%d' % (ruta, len(a), len(b))
        for i, (x, y) in enumerate(zip(a, b)):
            d = _diferencia(x, y, '%s[%d]' % (ruta, i))
            if d:
                return d
        return None
    if a != b:
        return '%s: actual=%r esperado=%r' % (ruta, a, b)
    return None


def main():
    actualizar = '--actualizar' in sys.argv[1:]
    fallos = 0
    for nombre, funcion in ACTUALIZADORES.items():
        actual = funcion()
        ruta_g = os.path.join(RAIZ, GOLDENS[nombre])
        if actualizar:
            open(ruta_g, 'w', encoding='utf-8', newline='\n').write(_json(actual))
            print('GOLDEN %s -> %s' % (nombre, os.path.basename(ruta_g)))
            continue
        if not os.path.exists(ruta_g):
            print('FALLA %-12s falta golden %s' % (nombre, ruta_g))
            fallos += 1
            continue
        golden = json.loads(_leer(ruta_g))
        d = _diferencia(actual, golden)
        if d:
            print('FALLA %-12s %s' % (nombre, d))
            fallos += 1
        else:
            print('OK    %-12s %d entradas' % (nombre, len(actual)))
    if not actualizar:
        print('TOTAL=%d FALLOS=%d' % (len(ACTUALIZADORES), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
