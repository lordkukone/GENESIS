# -*- coding: utf-8 -*-
"""GENESIS - benchmark de los pases SSA (SCCP, CSE/GVN y optimiza_ssa).

Mide sobre el corpus de tests/programas:
  - reduccion de lineas de instruccion, bloques, phis y ramas en SSA;
  - reduccion de lineas del LLVM emitido antes/despues de optimiza_ssa;
  - tiempo de optimiza_ssa (mediana de varias ejecuciones) y de SCCP/CSE;
  - validez SSA y de efectos del resultado de cada programa.

Uso:
  PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_optimizador_ssa.py
  PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_optimizador_ssa.py --runs 5
"""
import argparse
import os
import platform
import statistics
import sys
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(RAIZ, 'src')
sys.path.insert(0, os.path.join(SRC, 'parser'))
sys.path.insert(0, os.path.join(SRC, 'semantica'))
sys.path.insert(0, os.path.join(SRC, 'ir'))
sys.path.insert(0, os.path.join(SRC, 'compiler'))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from gen_parser import parsear_archivo, tiene_main  # noqa: E402
from gen_tipos import analiza  # noqa: E402
from gen_efectos import analiza_efectos  # noqa: E402
from gen_ir import a_ir  # noqa: E402
from gen_ssa import a_ssa  # noqa: E402
from gen_llvm import llvm_de_ir  # noqa: E402
from gen_opt_ssa import optimiza_ssa, sccp_ssa, cse_ssa, resumen_ssa  # noqa: E402
from gen_verificador import verificar_ir  # noqa: E402

CARPETA = os.path.join(RAIZ, 'tests', 'programas')


def _lineas_llvm(texto):
    return len([l for l in texto.splitlines() if l.strip()])


def _ms(valores):
    med = statistics.median(valores) * 1000.0
    return '%.2f ms (%.2f-%.2f)' % (med, min(valores) * 1000.0,
                                    max(valores) * 1000.0)


def main():
    ap = argparse.ArgumentParser(description='Benchmark de pases SSA de GENESIS')
    ap.add_argument('--runs', type=int, default=3,
                    help='ejecuciones cronometradas de optimiza_ssa (por defecto 3)')
    ap.add_argument('--limit', type=int, default=0,
                    help='limitar a los primeros N programas validos (0 = todos)')
    args = ap.parse_args()
    if args.runs < 1:
        ap.error('--runs debe ser >= 1')

    corpus = []
    fallos = []
    for nombre in sorted(os.listdir(CARPETA)):
        if not nombre.endswith('.gen') or nombre.startswith('carencia_'):
            continue
        ruta = os.path.join(CARPETA, nombre)
        try:
            ast = parsear_archivo(ruta)
            if not tiene_main(ast):
                continue
            analiza(ast)
            efectos = analiza_efectos(ast)
            ir = a_ir(ast)
            ssa = a_ssa(ir)
            corpus.append((nombre, ssa, efectos))
        except Exception:
            continue
        if args.limit and len(corpus) >= args.limit:
            break

    if not corpus:
        print('No hay programas validos en %s' % CARPETA)
        return 2

    print('Benchmark de pases SSA GENESIS')
    print('Entorno: %s · Python %s' % (platform.platform(), platform.python_version()))
    print('Corpus: %d programas validos · %d ejecuciones de optimiza_ssa' % (
        len(corpus), args.runs))

    raw_tot = {'lineas': 0, 'bloques': 0, 'phis': 0, 'ramas': 0,
               'alias': 0, 'funciones': 0, 'llamadas': 0}
    opt_tot = dict(raw_tot)
    sccp_tot = dict(raw_tot)
    cse_alias = 0
    raw_llvm = 0
    opt_llvm = 0
    programas_reducidos = 0
    for nombre, ssa, efectos in corpus:
        optimizado = optimiza_ssa(ssa, efectos=efectos)
        ds = verificar_ir(optimizado, exigir_ssa=True, efectos=efectos)
        if ds:
            fallos.append((nombre, [(d.codigo, d.mensaje) for d in ds[:2]]))
        r_raw = resumen_ssa(ssa)
        r_opt = resumen_ssa(optimizado)
        for k in raw_tot:
            raw_tot[k] += r_raw.get(k, 0)
            opt_tot[k] += r_opt.get(k, 0)
        r_sccp = resumen_ssa(sccp_ssa(ssa)[0])
        for k in raw_tot:
            sccp_tot[k] += r_sccp.get(k, 0)
        cse_alias += resumen_ssa(cse_ssa(ssa)[0])['alias']
        raw_llvm += _lineas_llvm(llvm_de_ir(ssa))
        opt_llvm += _lineas_llvm(llvm_de_ir(optimizado))
        if r_opt['lineas'] != r_raw['lineas']:
            programas_reducidos += 1

    if fallos:
        print('\nFALLOS DE VERIFICACION: %d' % len(fallos))
        for nombre, ds in fallos[:10]:
            print('  %s: %r' % (nombre, ds))
        return 1

    def linea_metrica(clave, etiqueta):
        a, b = raw_tot[clave], opt_tot[clave]
        delta = b - a
        pct = (100.0 * delta / a) if a else 0.0
        print('  %-22s %6d -> %6d  (%+d, %+.1f%%)' % (
            etiqueta, a, b, delta, pct))

    print('\nTamano del codigo:')
    linea_metrica('lineas', 'lineas SSA')
    linea_metrica('bloques', 'bloques')
    linea_metrica('phis', 'phis')
    linea_metrica('ramas', 'ramas brfalse')
    linea_metrica('alias', 'alias')
    linea_metrica('llamadas', 'llamadas')
    print('  %-22s %6d -> %6d  (%+d, %+.1f%%)' % (
        'lineas LLVM', raw_llvm, opt_llvm, opt_llvm - raw_llvm,
        100.0 * (opt_llvm - raw_llvm) / raw_llvm if raw_llvm else 0.0))
    print('  programas con cambio de lineas SSA: %d/%d' % (
        programas_reducidos, len(corpus)))

    print('\nPases nuevos aislados (una pasada sobre la SSA sin optimizar):')
    print('  SCCP: lineas SSA %d -> %d, ramas brfalse %d -> %d' % (
        raw_tot['lineas'], sccp_tot['lineas'],
        raw_tot['ramas'], sccp_tot['ramas']))
    print('  CSE:  alias creados %d (cada uno elimina una expresion repetida)' %
          cse_alias)

    tiempos = []
    for _ in range(args.runs):
        t0 = time.perf_counter()
        for _nombre, ssa, efectos in corpus:
            optimiza_ssa(ssa, efectos=efectos)
        tiempos.append(time.perf_counter() - t0)
    print('\nTiempo de optimiza_ssa sobre el corpus:')
    print('  mediana (min-max): %s' % _ms(tiempos))
    print('  coste medio por programa: %.2f ms' % (
        statistics.median(tiempos) * 1000.0 / len(corpus)))

    t_sccp = []
    t_cse = []
    for _ in range(min(args.runs, 3)):
        t0 = time.perf_counter()
        for _n, ssa, _ef in corpus:
            sccp_ssa(ssa)
        t_sccp.append(time.perf_counter() - t0)
        t0 = time.perf_counter()
        for _n, ssa, _ef in corpus:
            cse_ssa(ssa)
        t_cse.append(time.perf_counter() - t0)
    print('\nTiempo aislado de los pases nuevos:')
    print('  SCCP: %s' % _ms(t_sccp))
    print('  CSE:  %s' % _ms(t_cse))
    print('\nLectura: las cifras son medidas en este entorno; no se afirma mejora')
    print('de tiempo de ejecucion sin medirla con el benchmark de ejecucion.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
