# -*- coding: utf-8 -*-
"""Pruebas del backend grafico Vulkan (fase 2 inicial).

Comprueba compilacion real con shaders, ventana + swapchain, FIFO a 60,
ritmo a 45 (clasificacion VRR sin asumir el resultado), IMMEDIATE, rechazo
de modo no soportado y latencia de entrada sintetica inyectada directamente
en la ventana de la prueba (sin depender del foco ni de otras ventanas).

Uso: PYTHONDONTWRITEBYTECODE=1 python tests/correr_graphics_vulkan.py
Si no hay Vulkan SDK, g++ o sesion grafica, informa SKIP y termina con 0.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, 'src', 'backends', 'vulkan'))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

fallos = []
pruebas = 0


def check(cond, nombre, detalle=''):
    global pruebas
    pruebas += 1
    if cond:
        print('OK     %s%s' % (nombre, (' - ' + detalle) if detalle else ''))
    else:
        fallos.append(nombre)
        print('FALLO  %s%s' % (nombre, (' - ' + detalle) if detalle else ''))


def sesion_grafica_estable():
    """Evita fallos por escritorio bloqueado, RDP o sesion sin foco estable."""
    if os.environ.get('GENESIS_SIN_VULKAN') == '1':
        return False, 'GENESIS_SIN_VULKAN=1'
    try:
        import ctypes
        user32 = ctypes.WinDLL('user32', use_last_error=True)
        user32.GetForegroundWindow.restype = ctypes.c_void_p
        user32.OpenInputDesktop.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_uint]
        user32.OpenInputDesktop.restype = ctypes.c_void_p
        user32.CloseDesktop.argtypes = [ctypes.c_void_p]
    except Exception as e:
        return False, 'no se pudo consultar la sesion grafica: %s' % e
    if not user32.GetForegroundWindow():
        return False, 'sin ventana en primer plano (escritorio bloqueado o no interactivo)'
    hdesk = user32.OpenInputDesktop(0, 0, 0x0001)
    if not hdesk:
        return False, 'escritorio de entrada no accesible'
    user32.CloseDesktop(hdesk)
    return True, ''


def parse_json(salida):
    for linea in salida.splitlines():
        if linea.startswith('RESULT_JSON '):
            return json.loads(linea[len('RESULT_JSON '):])
    return None


def main():
    global pruebas
    if os.name != 'nt':
        print('SKIP: backend Vulkan win32 solo se prueba en Windows')
        print('\nVulkan grafico: 0 pruebas · 0 fallos')
        return 0
    estable, motivo = sesion_grafica_estable()
    if not estable:
        print('SKIP: sin sesion grafica estable: %s' % motivo)
        print('\nVulkan grafico: 0 pruebas · 0 fallos')
        return 0
    try:
        import build_vulkan
        build_vulkan.sdk_dir()
        build_vulkan.compilador()
        build_vulkan.glslc()
    except Exception as e:
        print('SKIP: no hay Vulkan SDK/g++/glslc utilizable: %s' % e)
        print('\nVulkan grafico: 0 pruebas · 0 fallos')
        return 0

    shaders_src = os.path.join(RAIZ, 'src', 'backends', 'vulkan', 'shaders')
    check(os.path.isfile(os.path.join(shaders_src, 'triangle.vert')) and
          os.path.isfile(os.path.join(shaders_src, 'triangle.frag')),
          'shaders GLSL propios presentes')

    d = tempfile.mkdtemp(prefix='genesis_vulkan_test_')
    try:
        try:
            exe, shaders, log = build_vulkan.compila_backend(d)
        except Exception as e:
            check(False, 'compila backend Vulkan y shaders', str(e)[:300])
            print('\nVulkan grafico: %d pruebas · %d fallos' % (pruebas, len(fallos)))
            return 1
        check(os.path.isfile(exe) and os.path.isfile(os.path.join(shaders, 'triangle.vert.spv')) and
              os.path.isfile(os.path.join(shaders, 'triangle.frag.spv')),
              'compila backend Vulkan y shaders')

        def corre(argv, timeout=120):
            # Sin topmost para no alterar el escritorio del entorno. Reintenta
            # solo fallos transitorios de ventana/swapchain (rc=4 sin resultado).
            r = datos = None
            for intento in range(3):
                r = subprocess.run([exe, '--shaders', shaders, '--no-topmost'] + argv,
                                   capture_output=True, text=True, encoding='utf-8',
                                   errors='replace', timeout=timeout)
                datos = parse_json(r.stdout)
                if r.returncode != 4 or datos is not None:
                    break
                if intento < 2:
                    time.sleep(0.25)
            return r, datos

        # 1) FIFO paced a 60 Hz: V-Sync y marcas reales de presentacion.
        r, datos = corre(['--present-mode', 'fifo', '--target-fps', '60',
                          '--frames', '30', '--warmup', '5'])
        check(r.returncode == 0 and datos is not None, 'FIFO crea ventana, swapchain y presenta',
              'rc=%d' % r.returncode)
        if datos:
            check(datos.get('renderer') == 'vulkan' and datos.get('present_mode') == 'fifo',
                  'renderer y modo FIFO informados')
            check(datos.get('rendered_frames') == 30 and not datos.get('quit_early'),
                  'FIFO dibuja los 30 frames del triangulo')
            if datos.get('present_timing_supported'):
                check(datos.get('present_timing_active') is True,
                      'VK_EXT_present_timing activo en la superficie')
            check(datos.get('refresh_duration_ns', 0) > 0,
                  'swapchain informa duracion de refresco',
                  '%s ns' % datos.get('refresh_duration_ns'))
            check(datos.get('vrr_status') in ('unknown', 'vrr_active', 'fixed_refresh', 'adaptive_interval'),
                  'estado VRR clasificado sin asumir valor', str(datos.get('vrr_status')))
            if datos.get('refresh_interval_ns') == 18446744073709551615:
                check(datos.get('vrr_status') == 'vrr_active' and datos.get('vrr_active') is True,
                      'vrr_active coherente con refreshInterval UINT64_MAX')
            if datos.get('present_intervals', 0) > 0:
                n = datos['present_intervals']
                cerca = datos.get('present_intervals_near_refresh_5pct', 0)
                check(cerca >= max(1, n // 2),
                      'FIFO a 60 Hz presenta cerca del refresco informado',
                      '%d de %d intervalos' % (cerca, n))
                check(datos.get('present_interval_mean_ms', 0) > 0,
                      'FIFO mide intervalo medio de presentacion',
                      '%.3f ms' % datos.get('present_interval_mean_ms', 0))

        # 2) FIFO a 45 FPS: mide si el ritmo sigue al objetivo o se cuantiza.
        r, datos = corre(['--present-mode', 'fifo', '--target-fps', '45',
                          '--frames', '24', '--warmup', '5'])
        check(r.returncode == 0 and datos is not None, 'FIFO a 45 FPS ejecuta')
        if datos:
            check(abs(datos.get('target_fps', 0) - 45.0) < 1e-6 and
                  'vrr_paced_interval_median_ms' in datos and
                  'vrr_paced_abs_error_mean_ms' in datos,
                  'mide ritmo a 45 FPS y error frente al objetivo',
                  'mediana=%.3f ms error=%.3f ms' % (
                      datos.get('vrr_paced_interval_median_ms', 0),
                      datos.get('vrr_paced_abs_error_mean_ms', 0)))

        # 3) IMMEDIATE: presente sin sincronizacion (evidencia temporal).
        r, datos = corre(['--present-mode', 'immediate', '--frames', '30',
                          '--warmup', '5'])
        if r.returncode == 1 and 'no soportado' in r.stderr:
            print('OK     IMMEDIATE no soportado en esta GPU (omitido)')
            pruebas += 1
        else:
            check(r.returncode == 0 and datos is not None, 'IMMEDIATE ejecuta con swapchain real',
                  'rc=%d' % r.returncode)
            if datos:
                check(datos.get('present_mode') == 'immediate' and
                      datos.get('rendered_frames') == 30,
                      'IMMEDIATE informa modo y frames')
                check(datos.get('host_fps', 0) > 0,
                      'IMMEDIATE mide FPS de host',
                      '%.1f FPS' % datos.get('host_fps', 0))
                if datos.get('present_intervals', 0) > 0:
                    check(datos.get('present_interval_mean_ms', 0) > 0,
                          'IMMEDIATE mide intervalos de presentacion',
                          '%.3f ms (bajo refresco=%d)' % (
                              datos.get('present_interval_mean_ms', 0),
                              datos.get('present_intervals_below_refresh', 0)))

        # 4) Entrada sintetica FIFO a 60 FPS.
        r, datos = corre(['--present-mode', 'fifo', '--target-fps', '60',
                          '--input-test', '--frames', '20', '--warmup', '5'])
        check(r.returncode == 0 and datos is not None, 'prueba de entrada sintetica ejecuta')
        if datos:
            check(datos.get('input_sent') == 20 and
                  datos.get('input_delivered') == datos.get('input_sent'),
                  'inyeccion directa entrega todos los eventos a la ventana',
                  'enviados=%s entregados=%s' % (datos.get('input_sent'), datos.get('input_delivered')))
            check(datos.get('input_to_submit_mean_ms', -1) >= 0,
                  'mide entrada -> submit', '%.3f ms' % datos.get('input_to_submit_mean_ms', 0))
            if datos.get('calibrated'):
                check(datos.get('input_to_present_count', 0) > 0,
                      'mide entrada -> presentacion con reloj calibrado',
                      'n=%s medio=%.3f ms' % (datos.get('input_to_present_count'),
                                              datos.get('input_to_present_mean_ms', 0)))

        # 4b) Perdida de foco a mitad de la entrada sintetica.
        r, datos = corre(['--present-mode', 'fifo', '--target-fps', '60',
                          '--input-test', '--input-focus-loss-frame', '10',
                          '--frames', '20', '--warmup', '5'])
        check(r.returncode == 0 and datos is not None,
              'prueba de perdida de foco ejecuta')
        if datos:
            check(datos.get('input_focus_lost') is True and
                  datos.get('input_sent') == 10,
                  'al perder el foco deja de enviar la tecla',
                  'perdido=%s enviados=%s' % (
                      datos.get('input_focus_lost'), datos.get('input_sent')))
            check(datos.get('input_delivered') == 10,
                  'tras perder el foco no se entregan mas eventos',
                  'entregados=%s' % datos.get('input_delivered'))
            check(datos.get('input_foreign_keys') == 0,
                  'la tecla sintetica no llega a la otra ventana',
                  'teclas_ajenas=%s' % datos.get('input_foreign_keys'))

        # 5) Modo inexistente: error claro, sin crash.
        r, datos = corre(['--present-mode', 'inexistente', '--frames', '1', '--warmup', '0'])
        check(r.returncode != 0 and ('no soportado' in r.stderr or 'no soportado' in r.stdout),
              'modo de presentacion invalido se rechaza', 'rc=%d' % r.returncode)
    finally:
        shutil.rmtree(d, ignore_errors=True)

    print('\nVulkan grafico: %d pruebas · %d fallos' % (pruebas, len(fallos)))
    if fallos:
        print('Fallos: ' + ', '.join(fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
