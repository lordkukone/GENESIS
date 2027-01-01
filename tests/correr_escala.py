# -*- coding: utf-8 -*-
"""Regresion permanente de escala del compilador nativo Stage1.

Construye Stage1 con Stage0 y compila programas de 1000 y 5000 sentencias,
midiendo tiempo de pared y memoria pico SIN dependencias externas.
Limites: 1000 lineas -> 6 s / 96 MB; 5000 lineas -> 12 s / 256 MB.
"""
import os
import subprocess
import sys
import tempfile
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(RAIZ, 'src', 'tools', 'gen_cli.py')
COMPILADOR = os.path.join(RAIZ, 'stage1', 'compilador.gen')
LIMITES = {1000: (6.0, 96.0), 5000: (12.0, 256.0)}


def _entorno():
    env = dict(os.environ)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    env['PYTHONIOENCODING'] = 'utf-8'
    return env


def _programa(n):
    stmts = max(0, n - 4)
    return ('module escala;\nfn main() -> i32 {\n    mut x = 0;\n'
            + ('    x = x + 1;\n' * stmts)
            + '    return x;\n}\n')


def _pico_mb(pid, proc):
    try:
        if os.name == 'nt':
            import ctypes
            from ctypes import wintypes
            class PMC(ctypes.Structure):
                _fields_ = [('cb', wintypes.DWORD),
                            ('PageFaultCount', wintypes.DWORD),
                            ('PeakWorkingSetSize', ctypes.c_size_t),
                            ('WorkingSetSize', ctypes.c_size_t),
                            ('QuotaPeakPagedPoolUsage', ctypes.c_size_t),
                            ('QuotaPagedPoolUsage', ctypes.c_size_t),
                            ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
                            ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
                            ('PagefileUsage', ctypes.c_size_t),
                            ('PeakPagefileUsage', ctypes.c_size_t)]
            pmc = PMC()
            pmc.cb = ctypes.sizeof(PMC)
            handle = int(proc._handle)
            ok = ctypes.windll.psapi.GetProcessMemoryInfo(
                wintypes.HANDLE(handle), ctypes.byref(pmc), pmc.cb)
            if ok:
                return pmc.PeakWorkingSetSize / (1024.0 * 1024.0)
            return 0.0
        with open('/proc/%d/status' % pid, encoding='utf-8', errors='replace') as f:
            for linea in f:
                if linea.startswith('VmRSS:') or linea.startswith('VmHWM:'):
                    mb = float(linea.split()[1]) / 1024.0
                    return mb
    except Exception:
        pass
    return 0.0


def _mide(cmd, cwd, env, tiempo_lim, mem_lim):
    salida = os.path.join(cwd, 'out_escala.c')
    with open(salida, 'wb') as out:
        t0 = time.monotonic()
        proc = subprocess.Popen(cmd, cwd=cwd, stdout=out, stderr=subprocess.PIPE,
                                env=env)
        pico = 0.0
        cortado = None
        try:
            while proc.poll() is None:
                pico = max(pico, _pico_mb(proc.pid, proc))
                if pico > mem_lim:
                    cortado = 'memoria'
                    proc.kill()
                    break
                if time.monotonic() - t0 > tiempo_lim:
                    cortado = 'tiempo'
                    proc.kill()
                    break
                time.sleep(0.01)
            rc = proc.wait()
            pico = max(pico, _pico_mb(proc.pid, proc))
            err = proc.stderr.read().decode('utf-8', 'replace')[:300]
        finally:
            try:
                proc.stderr.close()
            except Exception:
                pass
        dt = time.monotonic() - t0
    cab = b''
    try:
        with open(salida, 'rb') as f:
            cab = f.read(64)
    except OSError:
        pass
    return rc, dt, pico, cortado, err, cab


def main():
    env = _entorno()
    fallos = 0
    with tempfile.TemporaryDirectory(prefix='gen_escala_') as td:
        exe = os.path.join(td, 'stage1_escala.exe' if os.name == 'nt'
                           else 'stage1_escala')
        r = subprocess.run([sys.executable, CLI, 'build', '--via', 'c',
                            '-o', exe, COMPILADOR], cwd=RAIZ, env=env,
                           capture_output=True, text=True, encoding='utf-8',
                           errors='replace', timeout=600)
        if r.returncode != 0:
            print('FALLA construir Stage1:', ((r.stderr or '') + (r.stdout or ''))[:1000])
            return 1
        run_dir = os.path.join(td, 'run')
        prog_dir = os.path.join(run_dir, 'tests', 'programas')
        os.makedirs(prog_dir, exist_ok=True)
        for n in sorted(LIMITES):
            with open(os.path.join(prog_dir, 'escala_%d.gen' % n), 'w',
                      encoding='utf-8', newline='\n') as f:
                f.write(_programa(n))
            with open(os.path.join(prog_dir, '_indice.txt'), 'w',
                      encoding='utf-8', newline='\n') as f:
                f.write('escala_%d.gen\n' % n)
            tl, ml = LIMITES[n]
            rc, dt, pico, cortado, err, cab = _mide(
                [exe, '1'], run_dir, env, tl, ml)
            ok = (rc == 0 and cortado is None and dt <= tl and pico <= ml
                  and b'#include <stdint.h>' in cab)
            print('escala %d: rc=%d tiempo=%.3fs (lim %.1fs) pico=%.1fMB '
                  '(lim %.0fMB) %s' % (n, rc, dt, tl, pico, ml,
                                       'OK' if ok else 'FALLO'))
            if not ok:
                if cortado:
                    print('  cortado por:', cortado)
                if err:
                    print('  stderr:', err)
                fallos += 1
    print('ESCALA: %s' % ('OK' if fallos == 0 else '%d fallos' % fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
