# -*- coding: utf-8 -*-
"""Compila el backend Vulkan de fase 2 y sus shaders.

Usa g++ (MinGW) con el SDK de Vulkan instalado y glslc para los shaders.
Devuelve rutas de ejecutable y carpeta de shaders compilados.
"""
import os
import shutil
import subprocess
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
VK_DIR = os.path.join(RAIZ, 'src', 'backends', 'vulkan')
SHADER_SRC = os.path.join(VK_DIR, 'shaders')
BENCH_SRC = os.path.join(RAIZ, 'benchmarks', 'omega_graphics.cpp')


def sdk_dir():
    for k in ('VULKAN_SDK', 'VK_SDK_PATH'):
        p = os.environ.get(k)
        if p and os.path.isfile(os.path.join(p, 'Include', 'vulkan', 'vulkan.h')):
            return p
    for p in (r'C:\VulkanSDK\1.4.363.0',):
        if os.path.isfile(os.path.join(p, 'Include', 'vulkan', 'vulkan.h')):
            return p
    raise RuntimeError('no encuentro Vulkan SDK')


def compilador():
    for name in ('g++',):
        p = shutil.which(name)
        if p:
            return p
    for p in (r'C:\msys64\mingw64\bin\g++.exe', r'C:\msys64\ucrt64\bin\g++.exe'):
        if os.path.isfile(p):
            return p
    raise RuntimeError('no encuentro g++ para compilar Vulkan')


def glslc():
    p = shutil.which('glslc')
    if p:
        return p
    p = os.path.join(sdk_dir(), 'Bin', 'glslc.exe')
    if os.path.isfile(p):
        return p
    raise RuntimeError('no encuentro glslc')


def compila_shaders(salida):
    os.makedirs(salida, exist_ok=True)
    exe = glslc()
    vert = os.path.join(salida, 'triangle.vert.spv')
    frag = os.path.join(salida, 'triangle.frag.spv')
    for src, dst in ((os.path.join(SHADER_SRC, 'triangle.vert'), vert),
                     (os.path.join(SHADER_SRC, 'triangle.frag'), frag)):
        r = subprocess.run([exe, src, '-o', dst], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError('glslc fallo: ' + (r.stderr or r.stdout))
    return vert, frag


def compila_backend(salida=None):
    """Devuelve (exe, shader_dir, log)."""
    if salida is None:
        salida = tempfile.mkdtemp(prefix='genesis_vulkan_')
    os.makedirs(salida, exist_ok=True)
    compila_shaders(salida)
    sdk = sdk_dir()
    exe = os.path.join(salida, 'omega_graphics.exe')
    lib = os.path.join(sdk, 'Lib', 'vulkan-1.lib')
    if not os.path.isfile(lib):
        raise RuntimeError('no encuentro vulkan-1.lib en ' + lib)
    cmd = [compilador(), '-std=c++17', '-O2',
           '-I', os.path.join(sdk, 'Include'),
           '-I', VK_DIR,
           BENCH_SRC, lib, '-luser32', '-lgdi32', '-o', exe]
    env = dict(os.environ)
    comp_dir = os.path.dirname(compilador())
    if comp_dir:
        env['PATH'] = comp_dir + os.pathsep + env.get('PATH', '')
    r = subprocess.run(cmd, capture_output=True, text=True, env=env)
    log = (r.stdout or '') + (r.stderr or '')
    if r.returncode != 0 or not os.path.isfile(exe):
        raise RuntimeError('compilacion Vulkan fallo:\n' + log)
    return exe, salida, log


if __name__ == '__main__':
    out = tempfile.mkdtemp(prefix='genesis_vulkan_')
    exe, shaders, log = compila_backend(out)
    print('compilado:', exe)
    print('shaders:', shaders)
    if log.strip():
        print(log)
