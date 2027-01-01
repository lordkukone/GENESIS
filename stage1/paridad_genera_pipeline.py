# -*- coding: utf-8 -*-
"""Paridad y control de deriva del generador GENESIS del pipeline.

El generador oficial es stage1/genera_pipeline.gen (GLUE en
stage1/pipeline_glue.txt). Este comparador comprueba:
  1. que regenerar con el generador GENESIS no deja deriva de contenido en
     stage1/gen_pipeline.gen (solo se ignora el fin de linea CRLF del checkout);
  2. que dos ejecuciones del generador GENESIS dan el mismo texto byte a byte;
  3. que la salida coincide byte a byte con el oraculo Python
     stage1/genera_pipeline.py;
  4. que stage1/gen_opt_ssa.gen (compuesto desde
     stage1/gen_opt_ssa_base.gen y el verificador) se regenera sin deriva de
     contenido (normalizando solo el fin de linea del checkout), es determinista
     y coincide byte a byte con el oraculo;
  5. que el generador no modifica stage1/gen_opt_ssa_base.gen y que al
     terminar se restauran los tres ficheros originales.

Comando exacto: PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_genera_pipeline.py
"""
import hashlib
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(RAIZ, 'src', 'tools', 'gen_cli.py')
GEN = os.path.join(RAIZ, 'stage1', 'genera_pipeline.gen')
ORACULO = os.path.join(RAIZ, 'stage1', 'genera_pipeline.py')
SALIDA = os.path.join(RAIZ, 'stage1', 'gen_pipeline.gen')
OPT = os.path.join(RAIZ, 'stage1', 'gen_opt_ssa.gen')
OPT_BASE = os.path.join(RAIZ, 'stage1', 'gen_opt_ssa_base.gen')


def _sha(datos):
    return hashlib.sha256(datos).hexdigest()


def _leer(ruta):
    with open(ruta, 'rb') as f:
        return f.read()


def _normaliza_crlf(datos):
    return datos.replace(b'\r\n', b'\n')


def _corre(args):
    return subprocess.run(
        [sys.executable] + args, cwd=RAIZ, capture_output=True, text=True,
        encoding='utf-8')


def _diferencia(actual, referencia):
    return 'GENESIS=%s referencia=%s' % (_sha(actual), _sha(referencia))


def _resultado(etiqueta, ok, detalle, falla=None):
    sep = ' ' * max(1, 13 - len(etiqueta))
    if ok:
        print('OK    %s%s%s' % (etiqueta, sep, detalle))
        return 0
    print('FALLA %s%s%s' % (etiqueta, sep,
                           detalle if falla is None else falla))
    return 1


def main():
    original_bruto = _leer(SALIDA)
    opt_original_bruto = _leer(OPT)
    base_original = _leer(OPT_BASE)
    original = _normaliza_crlf(original_bruto)
    opt_original = _normaliza_crlf(opt_original_bruto)
    fallos = 0
    total = 0
    try:
        r1 = _corre([CLI, 'run', GEN, '--via', 'c'])
        if r1.returncode != 0:
            print('FALLA generador GENESIS rc=%d' % r1.returncode)
            print(r1.stderr.strip())
            return 1
        salida1_bruto = _leer(SALIDA)
        opt1_bruto = _leer(OPT)
        base1 = _leer(OPT_BASE)
        salida1 = _normaliza_crlf(salida1_bruto)
        opt1 = _normaliza_crlf(opt1_bruto)
        total += 1
        fallos += _resultado(
            'deriva', salida1 == original and base1 == base_original,
            'sha256=%s' % _sha(salida1),
            'antes=%s despues=%s base=%s' % (
                _sha(original), _sha(salida1),
                'modificada' if base1 != base_original else 'ok'))
        total += 1
        fallos += _resultado(
            'deriva_opt', opt1 == opt_original,
            'sha256=%s' % _sha(opt1), _diferencia(opt1, opt_original))
        r2 = _corre([CLI, 'run', GEN, '--via', 'c'])
        if r2.returncode != 0:
            print('FALLA generador GENESIS (2) rc=%d' % r2.returncode)
            print(r2.stderr.strip())
            fallos += 1
            salida2_bruto = opt2_bruto = b''
        else:
            salida2_bruto = _leer(SALIDA)
            opt2_bruto = _leer(OPT)
        total += 1
        fallos += _resultado(
            'determinismo', salida1_bruto == salida2_bruto,
            'sha256=%s' % _sha(salida2_bruto),
            '%s != %s' % (_sha(salida1_bruto), _sha(salida2_bruto)))
        total += 1
        fallos += _resultado(
            'determinismo_opt', opt2_bruto == opt1_bruto,
            'sha256=%s' % _sha(opt2_bruto), _diferencia(opt2_bruto, opt1_bruto))
        rp = _corre([ORACULO])
        if rp.returncode != 0:
            print('FALLA oraculo Python rc=%d' % rp.returncode)
            print(rp.stderr.strip())
            fallos += 1
            esperado = opt_esperado = b''
        else:
            esperado = _leer(SALIDA)
            opt_esperado = _leer(OPT)
        total += 1
        fallos += _resultado(
            'paridad', salida1_bruto == esperado,
            'GENESIS==Python sha256=%s' % _sha(esperado),
            'GENESIS=%s Python=%s' % (_sha(salida1_bruto), _sha(esperado)))
        total += 1
        fallos += _resultado(
            'paridad_opt', opt1_bruto == opt_esperado,
            'GENESIS==Python sha256=%s' % _sha(opt_esperado),
            _diferencia(opt1_bruto, opt_esperado))
        print('TOTAL=%d FALLOS=%d' % (total, fallos))
        return 1 if fallos else 0
    finally:
        for ruta, datos in ((SALIDA, original_bruto),
                            (OPT, opt_original_bruto),
                            (OPT_BASE, base_original)):
            with open(ruta, 'wb') as f:
                f.write(datos)


if __name__ == '__main__':
    sys.exit(main())
