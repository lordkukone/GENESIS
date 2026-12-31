# -*- coding: utf-8 -*-
"""Resolucion portable de gcc/g++/clang/nvcc por entorno o PATH.

No contiene rutas absolutas de una maquina concreta. Orden de busqueda:
  1. variable de entorno explicita (GENESIS_GCC, GENESIS_GXX, GENESIS_CLANG,
     GENESIS_NVCC o CC/CXX);
  2. PATH del sistema (shutil.which);
  3. directorios estandar derivados de variables del sistema (ProgramFiles,
     CUDA_PATH) cuando existen.
"""
import os
import shutil


def _existe(ruta):
    return bool(ruta) and (os.path.isfile(ruta) or shutil.which(ruta))


def ruta_herramienta(nombre, env_vars=(), nombres=(), extra=()):
    """Devuelve la ruta o el nombre de la herramienta si no se encuentra."""
    for var in env_vars:
        valor = os.environ.get(var)
        if valor and _existe(valor):
            return valor
    for candidato in (nombre,) + tuple(nombres):
        encontrado = shutil.which(candidato)
        if encontrado:
            return encontrado
    for ruta in extra:
        if ruta and os.path.isfile(ruta):
            return ruta
    for candidato in (nombre,) + tuple(nombres):
        if shutil.which(candidato):
            return candidato
    return nombre


def flags_libm():
    """Enlaza libm en POSIX; en Windows/MinGW/LLVM-MSVC no se pasa -lm."""
    return ['-lm'] if os.name != 'nt' else []


def gcc_path():
    return ruta_herramienta('gcc', ('GENESIS_GCC', 'CC'), ('cc',))


def gxx_path():
    return ruta_herramienta('g++', ('GENESIS_GXX', 'CXX'), ('c++', 'clang++'))


def clang_path():
    extra = []
    pf = os.environ.get('ProgramFiles')
    if pf:
        extra.extend([
            os.path.join(pf, 'LLVM', 'bin', 'clang.exe'),
            os.path.join(pf, 'LLVM', 'bin', 'clang'),
        ])
    return ruta_herramienta('clang', ('GENESIS_CLANG',), (), extra)


def nvcc_path():
    extra = []
    cuda = os.environ.get('CUDA_PATH')
    if cuda:
        extra.append(os.path.join(cuda, 'bin', 'nvcc.exe' if os.name == 'nt' else 'nvcc'))
    return ruta_herramienta('nvcc', ('GENESIS_NVCC',), (), extra)


def vcvars_path():
    """Localiza vcvars64.bat en Windows sin rutas de unidad fijas."""
    directo = os.environ.get('GENESIS_VCVARS')
    if directo and os.path.isfile(directo):
        return directo
    bases = [os.environ.get('ProgramFiles(x86)'), os.environ.get('ProgramFiles')]
    anios = ('2022', '2019')
    ediciones = ('BuildTools', 'Community', 'Professional', 'Enterprise')
    for base in bases:
        if not base:
            continue
        for anio in anios:
            for ed in ediciones:
                ruta = os.path.join(base, 'Microsoft Visual Studio', anio, ed,
                                    'VC', 'Auxiliary', 'Build', 'vcvars64.bat')
                if os.path.isfile(ruta):
                    return ruta
    return ''


def directorio_de(ruta):
    """Directorio de una herramienta si es una ruta con directorio."""
    if not ruta:
        return ''
    if os.path.isfile(ruta) or os.path.isabs(ruta) or os.sep in ruta or '/' in ruta:
        return os.path.dirname(ruta)
    return ''


def path_de(*rutas):
    """Une directorios validos con el separador del sistema."""
    partes = []
    for ruta in rutas:
        d = directorio_de(ruta)
        if d and d not in partes:
            partes.append(d)
    return os.pathsep.join(partes)


def path_con(*herramientas, base=None):
    """PATH con los directorios de las herramientas delante del PATH actual."""
    actual = os.environ.get('PATH', '') if base is None else base
    partes = []
    for h in herramientas:
        if isinstance(h, (tuple, list)):
            for x in h:
                d = directorio_de(x)
                if d and d not in partes:
                    partes.append(d)
        else:
            d = directorio_de(h)
            if d and d not in partes:
                partes.append(d)
    if actual:
        partes.append(actual)
    return os.pathsep.join(partes)


def entorno_con(*herramientas, base=None):
    """Copia el entorno y amplia PATH con las herramientas indicadas."""
    env = dict(os.environ if base is None else base)
    env['PATH'] = path_con(*herramientas, base=env.get('PATH', ''))
    return env


def entorno_toolchain(*herramientas):
    """Entorno con gcc, g++ y clang (o las herramientas indicadas) en PATH."""
    if not herramientas:
        herramientas = (gcc_path(), gxx_path(), clang_path())
    return entorno_con(*herramientas)
