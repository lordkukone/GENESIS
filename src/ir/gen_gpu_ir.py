# -*- coding: utf-8 -*-
"""GENESIS - descriptores GPU/RT de la IR.

Baja los bloques `gpu(cuda)`, `gpu(tensor)` y `rt { }` simbolicos a
instrucciones IR verificables:
    gpu_map <cuda|rt>, <c>, <a>, <b>, <N>, <+|-|*>
    gpu_matmul <tensor>, <c>, <a>, <b>, <N>
    gpu_nop <cuda|tensor|rt>

Las instrucciones son descriptores de kernel: los backends de host las
conservan como comentario (sin ejecucion GPU) y el backend CUDA las usa para
generar el `.cu` del pipeline principal.
"""
import re

UNIDADES_GPU = ('cuda', 'tensor', 'rt')
OPS_MAP = ('+', '-', '*', '/')
OP_IDS = {'+': 0, '-': 1, '*': 2}
N_TENSOR_DEFECTO = 512

RE_GPU_MAP = re.compile(
    r'^gpu_map\s+(cuda|rt)\s*,\s*(\w+)\s*,\s*(\w+)\s*,\s*(\w+)\s*,\s*(\d+)\s*,\s*([+\-*/])\s*$')
RE_GPU_MATMUL = re.compile(
    r'^gpu_matmul\s+(tensor)\s*,\s*(\w+)\s*,\s*(\w+)\s*,\s*(\w+)(?:\s*,\s*(\d+))?\s*$')
RE_GPU_NOP = re.compile(r'^gpu_nop\s+(cuda|tensor|rt)\s*$')
RE_GPU_PREFIJO = re.compile(r'^gpu_\w+')


class ErrorGpuIR(ValueError):
    """Error de forma de un bloque GPU/RT con el nodo AST que lo origina."""

    def __init__(self, mensaje, nodo=None):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.nodo = nodo


def _entero_positivo(nodo, contexto):
    if nodo is None or nodo.kind != 'num':
        raise ErrorGpuIR('%s: el limite debe ser un numero' % contexto, nodo)
    valor = nodo.attrs.get('valor')
    if not isinstance(valor, int) or isinstance(valor, bool) or valor <= 0:
        raise ErrorGpuIR('%s: el limite debe ser un entero positivo' % contexto, nodo)
    return valor


def _nombre_id(nodo, mensaje, error_nodo):
    if nodo is None or nodo.kind != 'id':
        raise ErrorGpuIR(mensaje, error_nodo)
    return nodo.attrs['nombre']


def _describe_map(gpu, unidad, sents):
    contexto = 'gpu(%s)' % unidad
    if len(sents) != 1 or sents[0].kind != 'for':
        raise ErrorGpuIR('%s: espero un unico for con c[i] = a[i] op b[i]' % contexto,
                         sents[0] if sents else gpu)
    bucle = sents[0]
    ini = bucle.attrs.get('ini')
    if ini is None or ini.kind != 'num' or ini.attrs.get('valor') != 0:
        raise ErrorGpuIR('%s: el for debe empezar en 0' % contexto, ini or bucle)
    n = _entero_positivo(bucle.attrs.get('fin'), contexto)
    var = bucle.attrs.get('var')
    cuerpo = bucle.attrs.get('cuerpo')
    sents_c = cuerpo.attrs.get('sentencias') if cuerpo is not None and cuerpo.kind == 'bloque' else []
    if len(sents_c) != 1 or sents_c[0].kind != 'assign':
        raise ErrorGpuIR('%s: espero una sola asignacion dentro del for' % contexto,
                         sents_c[1] if len(sents_c) > 1 else bucle)
    asig = sents_c[0]
    if asig.attrs.get('op') != '=':
        raise ErrorGpuIR('%s: dentro del for solo se permite una asignacion =' % contexto, asig)
    destino = asig.attrs.get('target')
    valor = asig.attrs.get('valor')
    if destino is None or destino.kind != 'index':
        raise ErrorGpuIR('%s: el destino debe ser x[i]' % contexto, asig)
    idx_d = destino.attrs.get('indice')
    if idx_d is None or idx_d.kind != 'id' or idx_d.attrs.get('nombre') != var:
        raise ErrorGpuIR('%s: el indice del destino debe ser la variable del for' % contexto,
                         idx_d or destino)
    c = _nombre_id(destino.attrs.get('base'),
                   '%s: el destino debe ser una variable' % contexto, destino)
    if valor is None or valor.kind != 'binop':
        raise ErrorGpuIR('%s: el valor debe ser a[i] op b[i]' % contexto, valor or asig)
    operador = valor.attrs.get('op')
    if operador not in OPS_MAP:
        raise ErrorGpuIR('%s: operador no soportado: %s' % (contexto, operador), valor)
    izq, der = valor.attrs.get('izq'), valor.attrs.get('der')
    if izq is None or izq.kind != 'index' or der is None or der.kind != 'index':
        raise ErrorGpuIR('%s: espero a[i] %s b[i]' % (contexto, operador), valor)
    for lado, nodo in (('izquierdo', izq), ('derecho', der)):
        idx = nodo.attrs.get('indice')
        if idx is None or idx.kind != 'id' or idx.attrs.get('nombre') != var:
            raise ErrorGpuIR('%s: el indice del operando %s debe ser %s' %
                             (contexto, lado, var), idx or nodo)
    a = _nombre_id(izq.attrs.get('base'),
                   '%s: el operando izquierdo debe ser una variable' % contexto, izq)
    b = _nombre_id(der.attrs.get('base'),
                   '%s: el operando derecho debe ser una variable' % contexto, der)
    return {'kind': 'map', 'unidad': unidad, 'a': a, 'b': b, 'c': c,
            'n': n, 'op': operador}


def _describe_matmul(gpu, unidad, sents):
    contexto = 'gpu(%s)' % unidad
    if len(sents) != 1 or sents[0].kind != 'assign':
        raise ErrorGpuIR('%s: espero una asignacion c = a @ b' % contexto,
                         sents[0] if sents else gpu)
    asig = sents[0]
    if asig.attrs.get('op') != '=':
        raise ErrorGpuIR('%s: espero la asignacion c = a @ b' % contexto, asig)
    destino = asig.attrs.get('target')
    valor = asig.attrs.get('valor')
    if destino is None or destino.kind != 'id' or valor is None or \
            valor.kind != 'binop' or valor.attrs.get('op') != '@':
        raise ErrorGpuIR('%s: la forma tiene que ser: c = a @ b' % contexto, asig)
    c = destino.attrs['nombre']
    izq, der = valor.attrs.get('izq'), valor.attrs.get('der')
    if izq is None or izq.kind != 'id' or der is None or der.kind != 'id':
        raise ErrorGpuIR('%s: a y b deben ser identificadores' % contexto, valor)
    return {'kind': 'matmul', 'unidad': unidad,
            'a': izq.attrs['nombre'], 'b': der.attrs['nombre'], 'c': c,
            'n': N_TENSOR_DEFECTO}


def describe_gpu_block(gpu):
    """Valida un nodo `gpu`/`rt` del AST y devuelve su descriptor IR."""
    if gpu is None or getattr(gpu, 'kind', None) != 'gpu':
        raise ErrorGpuIR('se esperaba un bloque gpu(...) o rt { }', gpu)
    unidad = gpu.attrs.get('unidad')
    if unidad not in UNIDADES_GPU:
        raise ErrorGpuIR('unidad GPU no soportada: %s (usa cuda o tensor)' % unidad, gpu)
    cuerpo = gpu.attrs.get('cuerpo')
    if cuerpo is not None and getattr(cuerpo, 'kind', None) == 'bloque':
        sents = cuerpo.attrs.get('sentencias') or []
    else:
        raise ErrorGpuIR('gpu(%s): se esperaba un bloque { ... }' % unidad, cuerpo or gpu)
    if not sents:
        return {'kind': 'nop', 'unidad': unidad}
    if unidad == 'tensor':
        return _describe_matmul(gpu, unidad, sents)
    return _describe_map(gpu, unidad, sents)


def linea_ir_gpu(desc):
    """Devuelve la linea IR de un descriptor GPU."""
    if desc is None:
        return None
    kind = desc.get('kind')
    if kind == 'map':
        return 'gpu_map %s, %s, %s, %s, %d, %s' % (
            desc['unidad'], desc['c'], desc['a'], desc['b'],
            desc['n'], desc['op'])
    if kind == 'matmul':
        return 'gpu_matmul %s, %s, %s, %s, %d' % (
            desc['unidad'], desc['c'], desc['a'], desc['b'], desc['n'])
    if kind == 'nop':
        return 'gpu_nop %s' % desc['unidad']
    return None


def parse_linea_gpu(s):
    """Parsea una linea IR GPU; devuelve un descriptor o None."""
    m = RE_GPU_MAP.match(s)
    if m:
        return {'kind': 'map', 'unidad': m.group(1), 'c': m.group(2),
                'a': m.group(3), 'b': m.group(4), 'n': int(m.group(5)),
                'op': m.group(6)}
    m = RE_GPU_MATMUL.match(s)
    if m:
        n = int(m.group(5)) if m.group(5) is not None else N_TENSOR_DEFECTO
        return {'kind': 'matmul', 'unidad': m.group(1), 'c': m.group(2),
                'a': m.group(3), 'b': m.group(4), 'n': n}
    m = RE_GPU_NOP.match(s)
    if m:
        return {'kind': 'nop', 'unidad': m.group(1)}
    return None


def es_prefijo_gpu(s):
    return bool(RE_GPU_PREFIJO.match(s))


def lineas_gpu_ir(ir_texto):
    """Devuelve todos los descriptores GPU presentes en un texto IR."""
    res = []
    for raw in (ir_texto or '').splitlines():
        d = parse_linea_gpu(raw.strip())
        if d is not None:
            res.append(d)
    return res


def hay_kernels_gpu(ir_texto):
    """True si la IR contiene al menos un kernel map/matmul (no gpu_nop)."""
    return any(d.get('kind') in ('map', 'matmul') for d in lineas_gpu_ir(ir_texto))
