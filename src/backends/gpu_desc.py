# -*- coding: utf-8 -*-
"""IR GPU comun: obtiene el descriptor (dict) del bloque gpu(...) de un .gen
usando gen_gpu_ir.describe_gpu_block (el mismo que usa la semantica).
Los backends (opencl/vulkan/webgl/dx11/dx12) deben leer de aqui, no con regex."""
import os
import sys


def _prepara_sys_path():
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for d in ("parser", "semantica", "ir"):
        p = os.path.join(raiz, d)
        if p not in sys.path:
            sys.path.insert(0, p)


def _busca_gpu(n):
    try:
        kind = getattr(n, 'kind', None)
    except Exception:
        return None
    if kind == 'gpu':
        return n
    attrs = getattr(n, 'attrs', None)
    if isinstance(attrs, dict):
        for v in attrs.values():
            r = _busca_gpu(v)
            if r is not None:
                return r
    elif isinstance(n, (list, tuple)):
        for v in n:
            r = _busca_gpu(v)
            if r is not None:
                return r
    return None


def desc_de_archivo(ruta):
    """Devuelve el dict de la IR GPU comun del bloque gpu(...) del archivo .gen."""
    _prepara_sys_path()
    from gen_parser import parsear_archivo
    from gen_tipos import analiza
    from gen_gpu_ir import describe_gpu_block
    ast = parsear_archivo(ruta)
    analiza(ast)
    gpu = _busca_gpu(ast)
    if gpu is None:
        raise ValueError('el .gen no tiene bloque gpu(...): ' + ruta)
    return describe_gpu_block(gpu)


def n_y_op(ruta, n_defecto=1048576, op_defecto='+'):
    """Atajo para los generadores v0: (n, op) desde el descriptor comun."""
    try:
        d = desc_de_archivo(ruta)
        return int(d.get('n') or n_defecto), (d.get('op') or op_defecto)
    except Exception:
        return n_defecto, op_defecto
