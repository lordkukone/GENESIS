# -*- coding: utf-8 -*-
"""Reexporta src/gen_entorno para los scripts de tests."""
import importlib.util
import os

_RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_RUTA = os.path.join(_RAIZ, 'src', 'gen_entorno.py')
_spec = importlib.util.spec_from_file_location('_genesis_entorno_src', _RUTA)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)

gcc_path = _mod.gcc_path
gxx_path = _mod.gxx_path
clang_path = _mod.clang_path
nvcc_path = _mod.nvcc_path
vcvars_path = _mod.vcvars_path
directorio_de = _mod.directorio_de
path_de = _mod.path_de
path_con = _mod.path_con
entorno_con = _mod.entorno_con
entorno_toolchain = _mod.entorno_toolchain
ruta_herramienta = _mod.ruta_herramienta
flags_libm = _mod.flags_libm
