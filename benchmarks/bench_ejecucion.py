# -*- coding: utf-8 -*-
"""GENESIS - benchmark reproducible de ejecucion C vs LLVM vs SSA+LLVM.

Compila los programas de benchmarks/ejecucion/*.gen por C, LLVM, SSA+LLVM y
SSA+LLVM con optimizacion SSA, valida que producen la misma salida y mide tiempo
de pared y memoria pico del proceso
(working set y commit/pagefile en Windows).

Uso:
  PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_ejecucion.py
  PYTHONDONTWRITEBYTECODE=1 python benchmarks/bench_ejecucion.py --runs 5 --iter 2000000 --opt 2

Las cifras incluyen el arranque del proceso y el runtime del sistema. C se
compila con gcc y LLVM/SSA+LLVM con clang; el script solo presenta lo medido y
no afirma mejoras.
"""
import argparse
import ctypes
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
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
from gen_ir import a_ir  # noqa: E402
from gen_opt import optimiza  # noqa: E402
from gen_c import c_de_ir  # noqa: E402
from gen_llvm import llvm_de_ir  # noqa: E402
from gen_ssa import a_ssa  # noqa: E402
from gen_opt_ssa import optimiza_ssa  # noqa: E402

GCC = os.environ.get('GENESIS_GCC', r'C:\msys64\mingw64\bin\gcc.exe')
CLANG = os.environ.get('GENESIS_CLANG', r'C:\Program Files\LLVM\bin\clang.exe')
CARPETA = os.path.join(RAIZ, 'benchmarks', 'ejecucion')

VIAS = [
    ('C (gcc)', lambda ir: c_de_ir(optimiza(ir)), '.c', GCC),
    ('LLVM (clang)', lambda ir: llvm_de_ir(ir), '.ll', CLANG),
    ('SSA+LLVM (clang)', lambda ir: llvm_de_ir(a_ssa(ir)), '.ll', CLANG),
    ('SSA+LLVM opt (clang)', lambda ir: llvm_de_ir(optimiza_ssa(a_ssa(ir))), '.ll', CLANG),
]

if os.name == 'nt':
    from ctypes import wintypes

    class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
        _fields_ = [
            ('cb', wintypes.DWORD),
            ('PageFaultCount', wintypes.DWORD),
            ('PeakWorkingSetSize', ctypes.c_size_t),
            ('WorkingSetSize', ctypes.c_size_t),
            ('QuotaPeakPagedPoolUsage', ctypes.c_size_t),
            ('QuotaPagedPoolUsage', ctypes.c_size_t),
            ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
            ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
            ('PagefileUsage', ctypes.c_size_t),
            ('PeakPagefileUsage', ctypes.c_size_t),
        ]

    _K32 = ctypes.WinDLL('kernel32', use_last_error=True)
    _PSAPI = ctypes.WinDLL('psapi', use_last_error=True)
    _K32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _K32.OpenProcess.restype = wintypes.HANDLE
    _K32.CloseHandle.argtypes = [wintypes.HANDLE]
    _K32.CloseHandle.restype = wintypes.BOOL
    _PSAPI.GetProcessMemoryInfo.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(_PROCESS_MEMORY_COUNTERS), wintypes.DWORD,
    ]
    _PSAPI.GetProcessMemoryInfo.restype = wintypes.BOOL
    _PROCESS_QUERY_INFORMATION = 0x0400
    _PROCESS_VM_READ = 0x0010


def _entorno():
    env = dict(os.environ)
    env['PATH'] = (r'C:\msys64\mingw64\bin;C:\Program Files\LLVM\bin;'
                   + env.get('PATH', ''))
    return env


def _version(exe):
    try:
        r = subprocess.run([exe, '--version'], capture_output=True, text=True, env=_entorno())
        lineas = (r.stdout or '').splitlines()
        return lineas[0].strip() if lineas else 'desconocida'
    except Exception:
        return 'no disponible'


def mide_una(exe, args, timeout=120):
    t0 = time.perf_counter()
    p = subprocess.Popen(
        [exe] + list(args),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    handle = None
    propio = False
    if os.name == 'nt':
        handle = _K32.OpenProcess(_PROCESS_QUERY_INFORMATION | _PROCESS_VM_READ, False, p.pid)
        propio = bool(handle)
        if not handle:
            handle = getattr(p, '_handle', None)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        p.communicate()
        if propio and handle:
            _K32.CloseHandle(handle)
        raise RuntimeError('timeout ejecutando %s' % exe)
    dt = time.perf_counter() - t0
    ws = pf = None
    if os.name == 'nt' and handle:
        pmc = _PROCESS_MEMORY_COUNTERS()
        pmc.cb = ctypes.sizeof(pmc)
        if _PSAPI.GetProcessMemoryInfo(handle, ctypes.byref(pmc), pmc.cb):
            ws = int(pmc.PeakWorkingSetSize)
            pf = int(pmc.PeakPagefileUsage)
        if propio:
            _K32.CloseHandle(handle)
    return {'rc': p.returncode, 'out': out, 'err': err, 'time': dt, 'ws': ws, 'pf': pf}


def _fmt_tiempo(valores):
    med = statistics.median(valores) * 1000.0
    return '%.2f ms (%.2f-%.2f)' % (med, min(valores) * 1000.0, max(valores) * 1000.0)


def _fmt_memoria(valores):
    validos = [v for v in valores if v is not None]
    if not validos:
        return 'N/D'
    mib = lambda x: x / (1024.0 * 1024.0)
    med = mib(statistics.median(validos))
    return '%.2f MiB (%.2f-%.2f)' % (med, mib(min(validos)), mib(max(validos)))


def _compila(via, fuente, opt, d, prefijo):
    nombre, _, ext, compilador = via
    src = os.path.join(d, prefijo + ext)
    exe = os.path.join(d, prefijo + '.exe' if os.name == 'nt' else prefijo)
    open(src, 'w', encoding='utf-8').write(fuente)
    cmd = [compilador, src, '-o', exe]
    if opt:
        cmd.append('-O' + opt)
    r = subprocess.run(cmd, capture_output=True, text=True, env=_entorno())
    if r.returncode != 0:
        raise RuntimeError('%s: %s' % (nombre, (r.stderr or r.stdout or 'error de compilacion')[:400]))
    return exe


def main():
    ap = argparse.ArgumentParser(description='Benchmark de ejecucion C vs LLVM vs SSA+LLVM')
    ap.add_argument('--runs', type=int, default=5, help='ejecuciones cronometradas por via (por defecto 5)')
    ap.add_argument('--warmup', type=int, default=2,
                    help='ejecuciones extra de calentamiento por via, ademas de la validacion (por defecto 2)')
    ap.add_argument('--iter', type=int, default=2000000, dest='iteraciones',
                    help='iteraciones pasadas como argv(1) (por defecto 2000000)')
    ap.add_argument('--opt', default='2', choices=['0', '1', '2', '3', 's'],
                    help='nivel -O para gcc y clang (por defecto 2)')
    ap.add_argument('--workload', action='append', default=None,
                    help='nombre de workload sin .gen (repetible; por defecto todos)')
    ap.add_argument('--timeout', type=int, default=120, help='timeout por ejecucion en segundos')
    args = ap.parse_args()
    if args.runs < 1 or args.warmup < 0 or args.iteraciones < 1:
        ap.error('--runs y --iter deben ser >= 1; --warmup debe ser >= 0')

    if not os.path.isdir(CARPETA):
        print('No existe el directorio de workloads: %s' % CARPETA)
        return 2
    disponibles = sorted(n[:-4] for n in os.listdir(CARPETA) if n.endswith('.gen'))
    elegidos = disponibles if not args.workload else args.workload
    desconocidos = [w for w in elegidos if w not in disponibles]
    if desconocidos:
        print('Workload desconocido: %s (disponibles: %s)' % (', '.join(desconocidos), ', '.join(disponibles)))
        return 2

    print('Benchmark de ejecucion GENESIS')
    print('Entorno: %s · Python %s' % (platform.platform(), platform.python_version()))
    print('gcc: %s' % _version(GCC))
    print('clang: %s' % _version(CLANG))
    print('Opciones: -O%s · iteraciones(argv[1])=%d · validacion + %d calentamientos + %d ejecuciones cronometradas' % (
        args.opt, args.iteraciones, args.warmup, args.runs))
    print('Medida: tiempo de pared del proceso completo (arranque + ejecucion) y memoria pico del proceso.')
    print('Nota: C usa gcc y LLVM/SSA+LLVM usan clang; no se afirma mejora sin medirla.')
    print()

    d = tempfile.mkdtemp(prefix='genesis_bench_ejec_')
    try:
        for w in elegidos:
            ruta = os.path.join(CARPETA, w + '.gen')
            ast = parsear_archivo(ruta)
            if not tiene_main(ast):
                print('Workload %s: sin main; se salta.' % w)
                continue
            analiza(ast)
            ir = a_ir(ast)
            ejecutables = []
            for idx, via in enumerate(VIAS):
                nombre = via[0]
                fuente = via[1](ir)
                exe = _compila(via, fuente, args.opt, d, '%s_%d' % (w, idx))
                ejecutables.append((via, exe))
            # Validacion: misma salida y codigo 0 en todas las vias antes de cronometrar.
            esperados = []
            for via, exe in ejecutables:
                r = mide_una(exe, [str(args.iteraciones)], timeout=args.timeout)
                esperados.append((via[0], r['rc'], r['out'], r['err']))
            base = (esperados[0][1], esperados[0][2])
            if any((rc, out) != base for _, rc, out, _ in esperados) or base[0] != 0:
                print('FALLO workload %s: las vias no producen la misma salida/codigo' % w)
                for nombre, rc, out, err in esperados:
                    print('  %-18s rc=%s stdout=%r stderr=%r' % (nombre, rc, out, err[:160]))
                return 1
            print('Programa: %s.gen' % w)
            print('Salida comun validada: %r (codigo 0)' % base[1])
            # Calentamiento adicional (cache de disco, antivirus, carga inicial).
            for _ in range(args.warmup):
                for via, exe in ejecutables:
                    r = mide_una(exe, [str(args.iteraciones)], timeout=args.timeout)
                    if r['rc'] != 0 or r['out'] != base[1]:
                        print('FALLO workload %s en calentamiento %s: rc=%s stdout=%r' % (
                            w, via[0], r['rc'], r['out']))
                        return 1

            resultados = {nombre: {'tiempo': [], 'ws': [], 'pf': []} for nombre, _, _, _ in VIAS}
            for ronda in range(args.runs):
                # Orden rotado para repartir efectos de orden entre las vias.
                for k in range(len(ejecutables)):
                    via, exe = ejecutables[(k + ronda) % len(ejecutables)]
                    r = mide_una(exe, [str(args.iteraciones)], timeout=args.timeout)
                    if r['rc'] != 0 or r['out'] != base[1]:
                        print('FALLO workload %s en %s: rc=%s stdout=%r' % (
                            w, via[0], r['rc'], r['out']))
                        return 1
                    resultados[via[0]]['tiempo'].append(r['time'])
                    resultados[via[0]]['ws'].append(r['ws'])
                    resultados[via[0]]['pf'].append(r['pf'])

            print('| Via | Tiempo mediana (min-max) | Working set pico mediana (min-max) | Commit pico mediana (min-max) |')
            print('|---|---:|---:|---:|')
            for nombre, _, _, _ in VIAS:
                rr = resultados[nombre]
                print('| %s | %s | %s | %s |' % (
                    nombre, _fmt_tiempo(rr['tiempo']), _fmt_memoria(rr['ws']), _fmt_memoria(rr['pf'])))
            print()
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
