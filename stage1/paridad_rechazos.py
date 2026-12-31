# -*- coding: utf-8 -*-
"""Paridad de rechazos Stage1 vs Stage0 para los 23 error_*.gen del corpus.

Criterio congelado 108/108 = 85 validos + 23 rechazos error_* con el mismo
diagnostico esencial. Este comparador mide la mitad de rechazos.

Definicion estricta de "diagnostico esencial" (sin maquillar):
  1. Stage1 RECHAZA el programa (semantica.gen marca fallo). Si Stage1 lo
     acepta, es FALLO GRAVE y se reporta nominalmente como ACEPTA.
  2. El codigo de diagnostico coincide exactamente con Stage0
     (oraculo: gen_parser.parsear + gen_tipos.analiza -> ErrorTipos).
  3. Linea y columna coinciden exactamente.
  4. El mensaje coincide exactamente.
Solo si se cumplen las cuatro cosas el programa cuenta como rechazo con
paridad. Un rechazo con codigo/linea/columna/mensaje distintos cuenta como
RECHAZA_DISTINTO y NO suma al marcador de rechazos.

Via Stage1 medida: stage1/rechazos_driver.gen (use semantica;
sem_emite_caso), compilado y ejecutado por Stage0 via C en una sola corrida
para los 23 programas. El tubo compilador.gen ya expone el diagnostico de
semantica.gen en la CLI con ruta, linea, columna, codigo y mensaje
(`sem_diag_texto`); este comparador sigue midiendo la salida estructurada de
rechazos_driver.gen.

Comando exacto: PYTHONDONTWRITEBYTECODE=1 python -u stage1/paridad_rechazos.py
"""
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(RAIZ, 'src')
PROG = os.path.join(RAIZ, 'tests', 'programas')
sys.path.insert(0, os.path.join(SRC, 'parser'))
sys.path.insert(0, os.path.join(SRC, 'semantica'))

from gen_parser import parsear  # noqa: E402
import gen_tipos  # noqa: E402


def _errores():
    with open(os.path.join(PROG, '_indice.txt'), encoding='utf-8') as f:
        return [l.strip() for l in f.read().splitlines()
                if l.strip().startswith('error_')]


def oraculo(nombre):
    with open(os.path.join(PROG, nombre), encoding='utf-8') as f:
        fuente = f.read()
    try:
        ast = parsear(fuente)
        gen_tipos.analiza(ast)
    except gen_tipos.ErrorTipos as e:
        return ('ERR', e.codigo, e.linea or 0, e.columna or 0, e.mensaje)
    return ('OK',)


def parsea_salida(texto):
    casos = {}
    actual = None
    for linea in texto.splitlines():
        if not linea.startswith('SEM|'):
            continue
        p = linea.split('|')
        if len(p) >= 3 and p[1] == 'CASO':
            actual = p[2]
            casos[actual] = None
        elif actual is None:
            continue
        elif len(p) >= 3 and p[1] == 'RES':
            if p[2] == 'OK':
                casos[actual] = ('OK',)
            elif p[2] == 'ERR' and len(p) >= 7:
                casos[actual] = ('ERR', p[3], int(p[4]), int(p[5]),
                                 '|'.join(p[6:]))
    return casos


def main():
    cli = os.path.join(SRC, 'tools', 'gen_cli.py')
    driver = os.path.join(RAIZ, 'stage1', 'rechazos_driver.gen')
    r = subprocess.run([sys.executable, cli, 'run', '--via', 'c', driver],
                       cwd=RAIZ, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=1800)
    if r.returncode != 0:
        print('FALLA rechazos_driver.gen rc=%d' % r.returncode)
        print((r.stderr or '').strip()[:2000])
        print((r.stdout or '').strip()[:2000])
        return 1
    salida = parsea_salida(r.stdout or '')
    nombres = _errores()
    exactos = 0
    distintos = []
    acepta = []
    sin_salida = []
    for nombre in nombres:
        exp = oraculo(nombre)
        if exp[0] != 'ERR':
            print('FALLA %-38s el oraculo Stage0 no lo rechaza: %r'
                  % (nombre, exp))
            distintos.append(nombre)
            continue
        got = salida.get(nombre)
        if got is None:
            print('SIN_SALIDA %-33s Stage1 no emitio resultado' % nombre)
            sin_salida.append(nombre)
        elif got[0] == 'OK':
            print('ACEPTA %-37s FALLO GRAVE: Stage0=%r Stage1=OK'
                  % (nombre, exp))
            acepta.append(nombre)
        elif got == exp:
            print('OK     %-37s %s %d:%d %s'
                  % (nombre, exp[1], exp[2], exp[3], exp[4]))
            exactos += 1
        else:
            print('DISTINTO %-35s Stage0=%r Stage1=%r' % (nombre, exp, got))
            distintos.append(nombre)
    print('TOTAL=%d EXACTOS=%d DISTINTOS=%d ACEPTA=%d SIN_SALIDA=%d '
          'RECHAZOS=%d/23'
          % (len(nombres), exactos, len(distintos), len(acepta),
             len(sin_salida), exactos))
    if acepta:
        print('ACEPTA (grave): ' + ', '.join(acepta))
    if distintos:
        print('RECHAZA_DISTINTO: ' + ', '.join(distintos))
    if sin_salida:
        print('SIN_SALIDA: ' + ', '.join(sin_salida))
    return 0 if exactos == len(nombres) else 1


if __name__ == '__main__':
    sys.exit(main())