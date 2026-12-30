# -*- coding: utf-8 -*-
"""Paridad de stage1/gen_verificador.gen contra gen_verificador.py.

Corpus: tests/paridad_buffy/ir/*.ir y tests/paridad_buffy/ssa/*.ssa,
mas los casos extra de stage1/casos_verificador/ y los casos con efectos de
stage1/casos_verificador_ef/ (indices en _indice.txt).
Comando exacto: PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_verificador.py
"""
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(RAIZ, 'tests')
sys.path.insert(0, TESTS)
sys.path.insert(0, os.path.join(RAIZ, 'src', 'ir'))
sys.path.insert(0, os.path.join(RAIZ, 'src', 'parser'))
sys.path.insert(0, os.path.join(RAIZ, 'src', 'semantica'))

import paridad_buffy  # noqa: E402
import gen_verificador  # noqa: E402

CASOS = os.path.join(RAIZ, 'stage1', 'casos_verificador')
CASOS_EF = os.path.join(RAIZ, 'stage1', 'casos_verificador_ef')
CASOS_PRUEBAS = os.path.join(RAIZ, 'stage1', 'casos_opt_pruebas')


def _diag(txt):
    # linea|columna|codigo|mensaje
    p = txt.split('|', 3)
    if len(p) < 4:
        return None
    return {
        'fase': 'verificador',
        'codigo': p[2],
        'mensaje': p[3],
        'linea': int(p[0]),
        'columna': int(p[1]),
    }


def _lineas_indice(ruta):
    with open(ruta, encoding='utf-8') as f:
        lineas = f.read().splitlines()
    return [l.strip() for l in lineas
            if l.strip() and not l.strip().startswith(';')]


def _lee(ruta):
    with open(ruta, encoding='utf-8') as f:
        return f.read()


def _esperados(texto, **opts):
    return {
        clave: [d.to_dict() for d in gen_verificador.verificar_ir(
            texto, exigir_ssa=ssa, **opts)]
        for clave, ssa in (('normal', False), ('ssa', True))}


def esperado_casos_ef():
    res = {}
    indice = os.path.join(CASOS_EF, '_indice.txt')
    for s in _lineas_indice(indice):
        p = s.split('|')
        if len(p) < 2:
            continue
        caso = p[0].strip()
        base = p[1].strip()
        efectos = paridad_buffy.efectos_de_texto(
            _lee(os.path.join(CASOS_EF, base + '.gen')))
        res['ef/' + caso] = _esperados(
            _lee(os.path.join(CASOS_EF, caso)), efectos=efectos)
    return res


def esperado_pruebas():
    ast = paridad_buffy.parsear(
        _lee(os.path.join(CASOS_PRUEBAS, 'viva.gen')))
    paridad_buffy.analiza(ast, pruebas_internas=True)
    efectos = paridad_buffy.analiza_efectos(ast, pruebas_internas=True)
    res = {}
    casos = (
        ('pruebas/viva_false.ssa', 'viva.ssa', False),
        ('pruebas/viva_true.ssa', 'viva.ssa', True),
        ('pruebas/viva_aridad_true.ssa', 'viva_aridad.ssa', True),
    )
    for clave, nombre, flag in casos:
        res[clave] = _esperados(
            _lee(os.path.join(CASOS_PRUEBAS, nombre)),
            efectos=efectos, pruebas_internas=flag)
    return res


def parsear_salida(texto):
    res = {}
    archivo = None
    for linea in texto.splitlines():
        if not linea:
            continue
        if linea.startswith('FICHERO|'):
            archivo = linea[len('FICHERO|'):]
            res[archivo] = {'normal': [], 'ssa': []}
            continue
        if archivo is None:
            continue
        if linea.startswith('N|') or linea.startswith('S|'):
            d = _diag(linea[2:])
            if d is not None:
                clave = 'normal' if linea[0] == 'N' else 'ssa'
                res[archivo][clave].append(d)
    return res


def main():
    cli = os.path.join(RAIZ, 'src', 'tools', 'gen_cli.py')
    programa = os.path.join(RAIZ, 'stage1', 'gen_verificador.gen')
    r = subprocess.run([sys.executable, cli, 'run', programa, '--via', 'c'],
                       cwd=RAIZ, capture_output=True, text=True, encoding='utf-8')
    if r.returncode != 0:
        print('FALLA gen_verificador.gen rc=%d' % r.returncode)
        print(r.stderr.strip())
        return 1
    obtenido = parsear_salida(r.stdout)
    esperado = paridad_buffy.actual_verificador()
    indice = os.path.join(CASOS, '_indice.txt')
    for nom in _lineas_indice(indice):
        esperado['casos/' + nom] = _esperados(_lee(os.path.join(CASOS, nom)))
    esperado.update(esperado_casos_ef())
    esperado.update(esperado_pruebas())
    fallos = 0
    ds_aridad = esperado.get('pruebas/viva_aridad_true.ssa', {}).get('ssa') or []
    if (not ds_aridad or ds_aridad[0].get('codigo') != 'IR074'
            or ds_aridad[0].get('mensaje') != '__rt_memoria_viva espera 0 argumentos, recibe 1'):
        print('FALLA %-28s diagnostico Python inesperado: %r' % (
            'pruebas/viva_aridad_true.ssa', ds_aridad[:1]))
        fallos += 1
    for archivo in sorted(esperado):
        if archivo not in obtenido:
            print('FALLA %-28s falta en la salida del port' % archivo)
            fallos += 1
            continue
        d = paridad_buffy._diferencia(obtenido[archivo], esperado[archivo])
        if d:
            print('FALLA %-28s %s' % (archivo, d))
            fallos += 1
        else:
            print('OK    %-28s normal=%d ssa=%d' % (
                archivo, len(esperado[archivo]['normal']),
                len(esperado[archivo]['ssa'])))
    for archivo in sorted(obtenido):
        if archivo not in esperado:
            print('FALLA %-28s sobra en la salida del port' % archivo)
            fallos += 1
    print('TOTAL=%d FALLOS=%d' % (len(esperado), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
