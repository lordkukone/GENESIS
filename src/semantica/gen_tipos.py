# -*- coding: utf-8 -*-
"""GENESIS - analisis semantico y de tipos del subconjunto v0.1.
Usa el AST del parser (gen_parser.py) y comprueba:
  - nombres declarados antes de usarse
  - tipos de variables, operaciones, llamadas y returns
  - condiciones booleanas
Sin dependencias. Uso: python gen_tipos.py archivo.gen
"""
import copy
import json
import math
import os
import re
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'parser'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'ir'))
from gen_parser import parsear  # noqa: E402
from gen_tipos_ir import (  # noqa: E402
    I32_MIN, I32_MAX, cabe_i32 as _cabe_i32, div_entera as _div_entera,
    desplazamiento_valido as _desplazamiento_valido,
    valor_desplazamiento as _valor_desplazamiento,
    clave_tipo as _clave_tipo, componente_ir as componente_ir_comun, es_array as _es_array,
    es_option as _es_option, es_result as _es_result,
    es_struct_generico as _es_struct_generico, es_tipo_fn as _es_tipo_fn,
    info_array_ir, mangle_tipo as _mangle_tipo, nombre_array_ir,
    nombre_ir_tipo as nombre_ir_tipo_comun, nombre_tipo as _nombre_tipo,
    normaliza_tipo as normaliza_tipo_comun, valida_payload_op)


class ErrorTipos(Exception):
    def __init__(self, mensaje, nodo=None):
        self.mensaje = mensaje
        self.linea = None
        self.columna = None
        if nodo is not None:
            self.ubicar(nodo)
        super().__init__(mensaje)

    def ubicar(self, nodo):
        span = getattr(nodo, 'span', None)
        if span:
            self.linea = span.get('linea')
            self.columna = span.get('columna')

    def __str__(self):
        if self.linea is not None and self.columna is not None:
            return 'linea %d, columna %d: %s' % (self.linea, self.columna, self.mensaje)
        return self.mensaje


class Ambito:
    def __init__(self, padre=None):
        self.padre = padre
        self.vars = {}
        self.mutables = set()

    def declara(self, nombre, tipo, mutable=False):
        if nombre in self.vars:
            raise ErrorTipos('ya declarado: %s' % nombre)
        self.vars[nombre] = tipo
        if mutable:
            self.mutables.add(nombre)

    def busca(self, nombre):
        a = self
        while a:
            if nombre in a.vars:
                return a.vars[nombre]
            a = a.padre
        raise ErrorTipos('no declarado: %s' % nombre)

    def es_mutable(self, nombre):
        a = self
        while a:
            if nombre in a.vars:
                return nombre in a.mutables
            a = a.padre
        raise ErrorTipos('no declarado: %s' % nombre)


FUNCIONES = {}
ESTRUCTURAS = {}
STRUCT_PLANTILLAS = {}
ENUMS = {}
ENUM_PLANTILLAS = {}
_TIPOS_STRUCT = {}
_NODOS_STRUCT = {}
_NODOS_ENUM = {}
_STRUCT_SPECS = []
_ENUM_SPECS = []
_CONSTRUYENDO_STRUCTS = set()
_CONSTRUYENDO_ENUMS = set()
TRAITS = {}
PLANTILLAS = {}
_ESPECIALIZACIONES = {}
_SPECS = []
_NOMBRES_FN = set()
RETORNO_ACTUAL = []


def _marcadores(genericos):
    """Mapa generico -> marcador interno para unificar tipos de plantillas."""
    return {g: '$T%d' % i for i, g in enumerate(genericos or [])}


def _tiene_marcador(x):
    if isinstance(x, str):
        return x.startswith('$')
    if isinstance(x, (tuple, list)):
        return any(_tiene_marcador(y) for y in x)
    if isinstance(x, dict):
        return any(_tiene_marcador(y) for y in x.values())
    return False


def normaliza_tipo(t, nodo=None):
    return normaliza_tipo_comun(t, nodo=nodo, error=ErrorTipos)


def _valida_payload_op(tipo, interno, nodo=None):
    return valida_payload_op(tipo, interno, nodo=nodo, error=ErrorTipos)


def _normaliza_tipos_ast(nodo):
    claves = ('tipo', 'ret', 'tipo_ret', 'tipo_operando',
              'tipo_retorno', 'tipo_valor', 'tipo_var')
    if hasattr(nodo, 'attrs'):
        for k, v in list(nodo.attrs.items()):
            if k in claves and not hasattr(v, 'kind') and not isinstance(v, (list, tuple)):
                nodo.attrs[k] = normaliza_tipo(v, nodo=nodo)
            elif k in claves and isinstance(v, tuple):
                nodo.attrs[k] = normaliza_tipo(v, nodo=nodo)
            elif k == 'campos' and isinstance(v, list):
                nuevos = []
                for item in v:
                    if isinstance(item, (tuple, list)) and len(item) == 2:
                        nuevos.append((item[0], normaliza_tipo(item[1], nodo=nodo)))
                    else:
                        _normaliza_tipos_ast(item)
                        nuevos.append(item)
                nodo.attrs[k] = nuevos
            elif k == 'tipo_args' and isinstance(v, list):
                nodo.attrs[k] = [normaliza_tipo(x, nodo=nodo) for x in v]
            else:
                _normaliza_tipos_ast(v)
    elif isinstance(nodo, (list, tuple)):
        for v in nodo:
            _normaliza_tipos_ast(v)


def _sustituir_tipo(tipo, mapa):
    if isinstance(tipo, str):
        return mapa.get(tipo, tipo)
    if isinstance(tipo, tuple):
        if len(tipo) == 3 and tipo[0] == 'fn':
            return ('fn', _sustituir_tipo(tipo[1], mapa),
                    tuple(_sustituir_tipo(p, mapa) for p in tipo[2]))
        if _es_option(tipo):
            return ('option', _sustituir_tipo(tipo[1], mapa))
        if _es_result(tipo):
            return ('result', _sustituir_tipo(tipo[1], mapa),
                    _sustituir_tipo(tipo[2], mapa))
        if _es_struct_generico(tipo):
            return ('struct', tipo[1],
                    tuple(_sustituir_tipo(a, mapa) for a in tipo[2]))
    if isinstance(tipo, dict):
        return {k: _sustituir_tipo(v, mapa) for k, v in tipo.items()}
    if isinstance(tipo, list):
        return [_sustituir_tipo(v, mapa) for v in tipo]
    return tipo


def _sustituir_en_ast(nodo, mapa):
    if hasattr(nodo, 'attrs'):
        claves = ('tipo', 'ret', 'tipo_ret', 'tipo_operando',
                  'tipo_retorno', 'tipo_valor', 'tipo_var')
        for k, v in list(nodo.attrs.items()):
            if k in claves and not hasattr(v, 'kind') and not isinstance(v, list):
                nodo.attrs[k] = _sustituir_tipo(v, mapa)
            elif k == 'tipo_args' and isinstance(v, list):
                nodo.attrs[k] = [_sustituir_tipo(x, mapa) for x in v]
            else:
                _sustituir_en_ast(v, mapa)
    elif isinstance(nodo, (list, tuple)):
        for v in nodo:
            _sustituir_en_ast(v, mapa)


def componente_ir(t):
    return componente_ir_comun(t, error=ErrorTipos)


_componente_ir = componente_ir


def nombre_ir_tipo(t):
    """Nombre valido y determinista de un tipo en la IR (Option__i32, ...)."""
    return nombre_ir_tipo_comun(t, error=ErrorTipos)


def _clave_estructura(t):
    return _clave_tipo(t)


def campos_ir_compuesto(t):
    """Campos IR de Option/Result, o None si el tipo no es compuesto."""
    t = normaliza_tipo(t)
    if _es_option(t):
        interno = nombre_ir_tipo(t[1])
        return [('tag', 'i32'), ('valor', interno)]
    if _es_result(t):
        ok_ir = nombre_ir_tipo(t[1])
        err_ir = nombre_ir_tipo(t[2])
        return [('tag', 'i32'), ('valor', ok_ir), ('error', err_ir)]
    if _es_struct_generico(t):
        campos = ESTRUCTURAS.get(_clave_estructura(t))
        if campos is None:
            return None
        return [(c, nombre_ir_tipo(ct)) for c, ct in campos.items()]
    return None


def _unifica_tipo(esperado, real, enlaces, descripcion, nodo):
    if isinstance(esperado, str) and esperado.startswith('$'):
        anterior = enlaces.get(esperado)
        if anterior is not None and anterior != real:
            raise ErrorTipos('%s: el generico %s no cuadra (%s vs %s)' % (
                descripcion, esperado, _nombre_tipo(anterior), _nombre_tipo(real)), nodo=nodo)
        enlaces[esperado] = real
        return
    if _es_option(esperado) or _es_option(real):
        if not (_es_option(esperado) and _es_option(real)):
            raise ErrorTipos('%s: esperaba %s, das %s' % (
                descripcion, _nombre_tipo(esperado), _nombre_tipo(real)), nodo=nodo)
        _unifica_tipo(esperado[1], real[1], enlaces, descripcion, nodo)
        return
    if _es_result(esperado) or _es_result(real):
        if not (_es_result(esperado) and _es_result(real)):
            raise ErrorTipos('%s: esperaba %s, das %s' % (
                descripcion, _nombre_tipo(esperado), _nombre_tipo(real)), nodo=nodo)
        _unifica_tipo(esperado[1], real[1], enlaces, '%s (Ok)' % descripcion, nodo)
        _unifica_tipo(esperado[2], real[2], enlaces, '%s (Err)' % descripcion, nodo)
        return
    if _es_array(esperado) or _es_array(real):
        if not (_es_array(esperado) and _es_array(real)):
            raise ErrorTipos('%s: esperaba %s, das %s' % (
                descripcion, _nombre_tipo(esperado), _nombre_tipo(real)), nodo=nodo)
        if esperado.get('n') != real.get('n'):
            raise ErrorTipos('%s: esperaba %s, das %s' % (
                descripcion, _nombre_tipo(esperado), _nombre_tipo(real)), nodo=nodo)
        _unifica_tipo(esperado['array'], real['array'], enlaces, descripcion, nodo)
        return
    if _es_struct_generico(esperado) or _es_struct_generico(real):
        if not (_es_struct_generico(esperado) and _es_struct_generico(real)):
            raise ErrorTipos('%s: esperaba %s, das %s' % (
                descripcion, _nombre_tipo(esperado), _nombre_tipo(real)), nodo=nodo)
        if esperado[1] != real[1] or len(esperado[2]) != len(real[2]):
            raise ErrorTipos('%s: esperaba %s, das %s' % (
                descripcion, _nombre_tipo(esperado), _nombre_tipo(real)), nodo=nodo)
        for i, (ae, ar) in enumerate(zip(esperado[2], real[2]), 1):
            _unifica_tipo(ae, ar, enlaces, '%s arg %d' % (descripcion, i), nodo)
        return
    if _es_tipo_fn(esperado):
        if not _es_tipo_fn(real):
            raise ErrorTipos('%s: esperaba %s, das %s' % (
                descripcion, _nombre_tipo(esperado), _nombre_tipo(real)), nodo=nodo)
        if esperado == 'fn':
            return
        if real == 'fn':
            raise ErrorTipos('%s: la firma concreta del parametro fn no se conoce' % descripcion, nodo=nodo)
        if len(esperado[2]) != len(real[2]):
            raise ErrorTipos('%s: esperaba %s, das %s' % (
                descripcion, _nombre_tipo(esperado), _nombre_tipo(real)), nodo=nodo)
        _unifica_tipo(esperado[1], real[1], enlaces, descripcion, nodo)
        for i, (pe, pr) in enumerate(zip(esperado[2], real[2])):
            _unifica_tipo(pe, pr, enlaces, '%s arg %d' % (descripcion, i + 1), nodo)
        return
    if esperado != real:
        raise ErrorTipos('%s: esperaba %s, das %s' % (
            descripcion, _nombre_tipo(esperado), _nombre_tipo(real)), nodo=nodo)


def _tipo_fn(ret, params):
    return ('fn', ret or 'void', tuple(params))


def _compatible(esperado, real):
    return esperado == real or (esperado == 'fn' and _es_tipo_fn(real))


def _firma_concreta(t):
    if isinstance(t, tuple) and len(t) == 3 and t[0] == 'fn':
        return (t[1], tuple(t[2]))
    return None


def _a_f32(v):
    if math.isnan(v) or math.isinf(v):
        return v
    try:
        return struct.unpack('<f', struct.pack('<f', v))[0]
    except OverflowError:
        return math.copysign(math.inf, v)


def _eval_constante_float(n):
    """Evalua una expresion flotante constante. Devuelve (valor, tipo).

    valor es None si la expresion no es constante. Para f32 redondea cada
    literal y resultado a precision simple, como el codigo generado.
    """
    k = n.kind
    if k == 'float':
        tipo = n.attrs.get('tipo') or 'f32'
        v = float(n.attrs['valor'])
        return (_a_f32(v) if tipo == 'f32' else v), tipo
    if k == 'unop' and n.attrs['op'] == '-':
        v, t = _eval_constante_float(n.attrs['valor'])
        if v is None:
            return None, None
        return -v, t
    if k == 'binop' and n.attrs['op'] in ('+', '-', '*', '/'):
        va, ta = _eval_constante_float(n.attrs['izq'])
        vb, tb = _eval_constante_float(n.attrs['der'])
        if va is None or vb is None or ta != tb:
            return None, None
        op = n.attrs['op']
        if op == '/':
            if vb == 0.0:
                if va == 0.0 or math.isnan(va):
                    r = math.nan
                else:
                    signo = math.copysign(1.0, va) * math.copysign(1.0, vb)
                    r = math.copysign(math.inf, signo)
            else:
                r = va / vb
        elif op == '+':
            r = va + vb
        elif op == '-':
            r = va - vb
        else:
            r = va * vb
        if ta == 'f32':
            r = _a_f32(r)
        return r, ta
    if k == 'cast' and n.attrs['tipo'] in ('f32', 'f64'):
        dst = n.attrs['tipo']
        v, _ = _eval_constante_float(n.attrs['valor'])
        if v is None:
            vi, err = _eval_constante_i32(n.attrs['valor'])
            if err or vi is None:
                return None, None
            v = float(vi)
        if dst == 'f32':
            v = _a_f32(v)
        return v, dst
    return None, None


def _eval_constante_i32(n):
    """Evalua una expresion i32 constante sin depender de variables.

    Devuelve (valor, error): valor es None si la expresion no es constante;
    error es None o (mensaje, nodo) si es constante y tiene una operacion
    invalida (division/resto por cero, desbordamiento i32 o desplazamiento
    fuera de 0..31).
    """
    k = n.kind
    if k == 'num':
        return n.attrs['valor'], None
    if k == 'unop':
        if n.attrs['op'] != '-':
            return None, None
        v, err = _eval_constante_i32(n.attrs['valor'])
        if err:
            return None, err
        if v is None:
            return None, None
        r = -v
        if not _cabe_i32(r):
            return None, ('desbordamiento aritmetico', n)
        return r, None
    if k == 'binop':
        op = n.attrs['op']
        if op not in ('+', '-', '*', '/', '%', '<<', '>>'):
            return None, None
        va, ea = _eval_constante_i32(n.attrs['izq'])
        vb, eb = _eval_constante_i32(n.attrs['der'])
        if ea:
            return None, ea
        if eb:
            return None, eb
        if op in ('/', '%') and vb == 0:
            return None, ('division por cero' if op == '/' else 'modulo por cero', n)
        if op in ('<<', '>>'):
            if vb is not None and not _desplazamiento_valido(vb):
                return None, ('desplazamiento fuera de rango 0..31', n)
            if va is None or vb is None:
                return None, None
            return _valor_desplazamiento(op, va, vb), None
        if va is None or vb is None:
            return None, None
        if op in ('/', '%') and va == I32_MIN and vb == -1:
            return None, ('desbordamiento en division' if op == '/' else 'desbordamiento en modulo', n)
        if op == '+':
            r = va + vb
        elif op == '-':
            r = va - vb
        elif op == '*':
            r = va * vb
        else:
            q = _div_entera(va, vb)
            r = q if op == '/' else va - q * vb
        if not _cabe_i32(r):
            return None, ('desbordamiento aritmetico', n)
        return r, None
    return None, None


def _firmas_parametros_fn(ast):
    """Infiere la firma real de cada parametro fn desde sus llamadas."""
    firmas_fn = {}
    alias_fn = {}
    params_idx = {}
    param_tipos = {}
    funciones = []
    for d in ast.attrs['decls']:
        if d.kind == 'fn':
            funciones.append(d)
        elif d.kind == 'impl':
            funciones.extend(d.attrs['metodos'])
    for d in funciones:
        nombre = d.attrs['nombre']
        params_idx[nombre] = {}
        for i, p in enumerate(d.attrs['params']):
            params_idx[nombre][p.attrs['nombre']] = i
            param_tipos[(nombre, p.attrs['nombre'])] = p.attrs['tipo']

    def nodos(valor):
        if isinstance(valor, (list, tuple)):
            for x in valor:
                for y in nodos(x):
                    yield y
        elif hasattr(valor, 'kind') and hasattr(valor, 'attrs'):
            yield valor
            for v in valor.attrs.values():
                for y in nodos(v):
                    yield y

    def firma_id(fn_actual, nombre):
        if nombre in FUNCIONES:
            ret, params = FUNCIONES[nombre]
            return _tipo_fn(ret, params)
        if (fn_actual, nombre) in alias_fn:
            return alias_fn[(fn_actual, nombre)]
        tipo_param = param_tipos.get((fn_actual, nombre))
        if _es_tipo_fn(tipo_param):
            return tipo_param
        idx = params_idx.get(fn_actual, {}).get(nombre)
        if idx is not None:
            return firmas_fn.get((fn_actual, idx))
        return None

    for _ in range(4):
        cambio = False
        for d in funciones:
            if d.attrs.get('genericos'):
                continue
            fn_actual = d.attrs['nombre']
            for n in nodos(d.attrs['cuerpo']):
                if n.kind == 'let':
                    valor = n.attrs['valor']
                    if valor.kind == 'id':
                        sig = firma_id(fn_actual, valor.attrs['nombre'])
                        if sig and alias_fn.get((fn_actual, n.attrs['nombre'])) != sig:
                            alias_fn[(fn_actual, n.attrs['nombre'])] = sig
                            cambio = True
                if n.kind == 'llamada' and hasattr(n.attrs.get('fn'), 'kind') and n.attrs['fn'].kind == 'id':
                    callee = n.attrs['fn'].attrs['nombre']
                    if callee not in FUNCIONES:
                        continue
                    _, params = FUNCIONES[callee]
                    args = n.attrs['args']
                    for idx, p in enumerate(params):
                        if p != 'fn' or idx >= len(args):
                            continue
                        a = args[idx]
                        if a.kind != 'id':
                            continue
                        sig = firma_id(fn_actual, a.attrs['nombre'])
                        if not sig:
                            continue
                        key = (callee, idx)
                        if key in firmas_fn and firmas_fn[key] != sig:
                            raise ErrorTipos('%s: el parametro fn %d recibe firmas distintas (%s vs %s)' % (
                                callee, idx + 1, _nombre_tipo(firmas_fn[key]), _nombre_tipo(sig)), nodo=n)
                        if key not in firmas_fn:
                            firmas_fn[key] = sig
                            cambio = True
        if not cambio:
            break
    return firmas_fn


def tipo_de_numero():
    return 'i32'


def _comprueba_args_concretos(nombre, args, params, amb, nodo):
    """Comprueba aridad y tipos de una llamada con firma concreta."""
    if len(args) != len(params):
        raise ErrorTipos('%s espera %d argumentos, le das %d' % (
            nombre, len(params), len(args)), nodo=nodo)
    for i, (a, esp) in enumerate(zip(args, params), 1):
        if _es_tipo_fn(esp):
            ta = comprueba_expr(a, amb)
            if esp == 'fn':
                if not _es_tipo_fn(ta):
                    raise ErrorTipos('%s arg %d: esperaba fn, das %s' % (
                        nombre, i, _nombre_tipo(ta)))
            elif ta != esp:
                raise ErrorTipos('%s arg %d: esperaba %s, das %s' % (
                    nombre, i, _nombre_tipo(esp), _nombre_tipo(ta)))
            continue
        esp_concreto = None if (isinstance(esp, str) and esp.startswith('$')) else esp
        ta = comprueba_expr(a, amb, esp_concreto)
        if ta != esp:
            raise ErrorTipos('%s arg %d: esperaba %s, das %s' % (
                nombre, i, _nombre_tipo(esp), _nombre_tipo(ta)))


def _comprueba_constructor(n, amb, variante, esperado):
    args = n.attrs['args']
    if len(args) != 1:
        raise ErrorTipos('%s espera 1 argumento, le das %d' % (variante, len(args)), nodo=n)
    arg = args[0]
    if variante == 'Some':
        if esperado is not None:
            if not _es_option(esperado):
                raise ErrorTipos('Some produce Option, pero se esperaba %s' % _nombre_tipo(esperado), nodo=n)
            inner_esp = esperado[1]
        else:
            inner_esp = None
        targ = comprueba_expr(arg, amb, inner_esp)
        if inner_esp is not None and targ != inner_esp:
            raise ErrorTipos('Some: esperaba %s, das %s' % (
                _nombre_tipo(inner_esp), _nombre_tipo(targ)), nodo=n)
        tipo = ('option', targ)
        _valida_payload_op('Option', tipo[1], n)
    else:
        if esperado is None:
            raise ErrorTipos('%s necesita un tipo Result<T, E> esperado; anota el tipo' % variante, nodo=n)
        if not _es_result(esperado):
            raise ErrorTipos('%s produce Result, pero se esperaba %s' % (
                variante, _nombre_tipo(esperado)), nodo=n)
        t_ok, t_err = esperado[1], esperado[2]
        _valida_payload_op('Result', t_ok, n)
        _valida_payload_op('Result', t_err, n)
        if variante == 'Ok':
            targ = comprueba_expr(arg, amb, t_ok)
            if targ != t_ok:
                raise ErrorTipos('Ok: esperaba %s, das %s' % (
                    _nombre_tipo(t_ok), _nombre_tipo(targ)), nodo=n)
        else:
            targ = comprueba_expr(arg, amb, t_err)
            if targ != t_err:
                raise ErrorTipos('Err: esperaba %s, das %s' % (
                    _nombre_tipo(t_err), _nombre_tipo(targ)), nodo=n)
        tipo = esperado
    n.kind = 'constructor'
    n.attrs['variante'] = variante
    n.attrs['valor'] = arg
    n.attrs['tipo'] = tipo
    n.attrs.pop('args', None)
    n.attrs.pop('fn', None)
    return tipo


def _declara_bind_enum(amb, var, ct, nodo):
    try:
        amb.declara(var, ct)
    except ErrorTipos as e:
        if e.linea is None:
            e.ubicar(nodo)
        raise


def _liga_patron_enum(vdef, enum_nombre, variante, forma_pat, binds, amb_arm, nodo):
    forma = vdef['forma']
    campos = vdef['campos']
    binds = list(binds or [])
    parcial = ('..', None) in binds
    if parcial:
        binds = [b for b in binds if b != ('..', None)]
    if forma == 'unit':
        if binds:
            raise ErrorTipos('el patron %s::%s no liga variables' % (enum_nombre, variante), nodo=nodo)
        if forma_pat == 'struct':
            raise ErrorTipos('el patron %s::%s no usa campos' % (enum_nombre, variante), nodo=nodo)
        return
    if forma == 'tupla':
        if forma_pat != 'tupla':
            raise ErrorTipos('el patron %s::%s usa argumentos posicionales' % (enum_nombre, variante), nodo=nodo)
        if len(binds) != len(campos):
            raise ErrorTipos('patron %s::%s espera %d variables, le das %d' % (
                enum_nombre, variante, len(campos), len(binds)), nodo=nodo)
        for (_, ct), var in zip(campos, binds):
            if var is not None:
                _declara_bind_enum(amb_arm, var, ct, nodo)
        return
    if forma_pat != 'struct':
        raise ErrorTipos('el patron %s::%s usa { campo: variable }' % (enum_nombre, variante), nodo=nodo)
    defs = dict(campos)
    vistos_campos = set()
    for cn, var in binds:
        if cn in vistos_campos:
            raise ErrorTipos('campo %s duplicado en patron %s::%s' % (cn, enum_nombre, variante), nodo=nodo)
        vistos_campos.add(cn)
        if cn not in defs:
            raise ErrorTipos('%s::%s no tiene el campo %s' % (enum_nombre, variante, cn), nodo=nodo)
        if var is not None:
            _declara_bind_enum(amb_arm, var, defs[cn], nodo)
    faltan = [cn for cn, _ in campos if cn not in vistos_campos]
    if faltan and not parcial:
        raise ErrorTipos('falta el campo %s en patron %s::%s' % (faltan[0], enum_nombre, variante), nodo=nodo)


def _busca_variante_plantilla(plantilla, base, variante, nodo):
    for v in plantilla.attrs['variantes']:
        if v.attrs['nombre'] == variante:
            return v
    raise ErrorTipos('%s no tiene la variante %s' % (base, variante), nodo=nodo)


def _prepara_enumctor(n, amb, enum_nombre, variante, valores, via,
                      tipo_args=None, esperado=None):
    base = enum_nombre
    if tipo_args and base in ENUMS:
        raise ErrorTipos('%s no es un enum generico' % base, nodo=n)
    if base in ENUM_PLANTILLAS:
        plantilla = ENUM_PLANTILLAS[base]
        genericos = plantilla.attrs.get('genericos') or []
        mapa = _marcadores(genericos)
        args = None
        if tipo_args:
            args = tuple(normaliza_tipo(a, n) for a in tipo_args)
            if len(args) != len(genericos):
                raise ErrorTipos('%s necesita %d argumentos de tipo, le das %d' % (
                    base, len(genericos), len(args)), nodo=n)
        elif _es_struct_generico(esperado) and esperado[1] == base:
            args = tuple(normaliza_tipo(a, n) for a in esperado[2])
            if len(args) != len(genericos):
                raise ErrorTipos('%s necesita %d argumentos de tipo, le das %d' % (
                    base, len(genericos), len(args)), nodo=n)
        vplant = _busca_variante_plantilla(plantilla, base, variante, n)
        forma = vplant.attrs.get('forma', 'unit')
        campos_tpl = [(cn, _sustituir_tipo(ct, mapa))
                      for cn, ct in vplant.attrs['campos']]
        if args is None:
            vistos = []
            dados = {}
            enlaces = {}
            if forma == 'unit':
                if valores:
                    raise ErrorTipos('%s::%s espera 0 argumentos, le das %d' % (
                        base, variante, len(valores)), nodo=n)
                if genericos:
                    raise ErrorTipos('%s::%s: no se puede inferir el generico %s' % (
                        base, variante, genericos[0]), nodo=n)
                args = ()
            elif forma == 'tupla':
                if via == 'struct':
                    raise ErrorTipos('%s::%s usa argumentos posicionales, no campos con nombre' % (
                        base, variante), nodo=n)
                if len(valores) != len(campos_tpl):
                    raise ErrorTipos('%s::%s espera %d argumentos, le das %d' % (
                        base, variante, len(campos_tpl), len(valores)), nodo=n)
                for i, ((_cn, patron), expr) in enumerate(zip(campos_tpl, valores), 1):
                    exp = None if _tiene_marcador(patron) else normaliza_tipo(patron, expr)
                    tc = comprueba_expr(expr, amb, exp)
                    _unifica_tipo(patron, tc, enlaces,
                                  '%s::%s arg %d' % (base, variante, i), expr)
                    vistos.append((expr, tc, i))
                for g in genericos:
                    if mapa[g] not in enlaces:
                        raise ErrorTipos('%s::%s: no se puede inferir el generico %s' % (
                            base, variante, g), nodo=n)
                args = tuple(enlaces[mapa[g]] for g in genericos)
            else:
                if via != 'struct':
                    raise ErrorTipos('%s::%s se construye con { campo: valor }' % (
                        base, variante), nodo=n)
                defs_tpl = dict(campos_tpl)
                for cn, expr in valores:
                    if cn in dados:
                        raise ErrorTipos('campo %s repetido en %s::%s' % (
                            cn, base, variante), nodo=n)
                    if cn not in defs_tpl:
                        raise ErrorTipos('%s::%s no tiene el campo %s' % (
                            base, variante, cn), nodo=n)
                    patron = defs_tpl[cn]
                    exp = None if _tiene_marcador(patron) else normaliza_tipo(patron, expr)
                    tc = comprueba_expr(expr, amb, exp)
                    _unifica_tipo(patron, tc, enlaces,
                                  '%s::%s.%s' % (base, variante, cn), expr)
                    dados[cn] = (expr, tc)
                for cn, _ in campos_tpl:
                    if cn not in dados:
                        raise ErrorTipos('falta el campo %s en %s::%s' % (
                            cn, base, variante), nodo=n)
                for g in genericos:
                    if mapa[g] not in enlaces:
                        raise ErrorTipos('%s::%s: no se puede inferir el generico %s' % (
                            base, variante, g), nodo=n)
                args = tuple(enlaces[mapa[g]] for g in genericos)
            tipo = ('struct', base, args)
            _instancia_enum(tipo, n)
            info = ENUMS[_clave_estructura(tipo)]
            campos = info['variantes'][variante]['campos']
            nombre_err = _nombre_tipo(tipo)
            if forma == 'tupla':
                norm = []
                for (expr, tc, i), (cn, ct) in zip(vistos, campos):
                    if tc != ct:
                        raise ErrorTipos('%s::%s arg %d: esperaba %s, das %s' % (
                            nombre_err, variante, i,
                            _nombre_tipo(ct), _nombre_tipo(tc)), nodo=expr)
                    norm.append((cn, expr))
            elif forma == 'struct':
                norm = []
                for cn, ct in campos:
                    expr, tc = dados[cn]
                    if tc != ct:
                        raise ErrorTipos('%s::%s.%s es %s, das %s' % (
                            nombre_err, variante, cn,
                            _nombre_tipo(ct), _nombre_tipo(tc)), nodo=expr)
                    norm.append((cn, expr))
            else:
                norm = []
            n.kind = 'enumctor'
            n.attrs['tipo'] = tipo
            n.attrs['variante'] = variante
            n.attrs['valores'] = norm
            n.attrs.pop('args', None)
            n.attrs.pop('fn', None)
            n.attrs.pop('campos', None)
            return tipo
        tipo = ('struct', base, tuple(args))
        _instancia_enum(tipo, n)
        info = ENUMS[_clave_estructura(tipo)]
        vdef = info['variantes'][variante]
        forma = vdef['forma']
        campos = vdef['campos']
        nombre_err = _nombre_tipo(tipo)
        tipo_ret = tipo
    else:
        if base not in ENUMS:
            raise ErrorTipos('enum desconocido: %s' % base, nodo=n)
        info = ENUMS[base]
        vdef = info['variantes'].get(variante)
        if vdef is None:
            raise ErrorTipos('%s no tiene la variante %s' % (base, variante), nodo=n)
        forma = vdef['forma']
        campos = vdef['campos']
        nombre_err = base
        tipo_ret = base
    if forma == 'unit':
        if valores:
            raise ErrorTipos('%s::%s espera 0 argumentos, le das %d' % (
                nombre_err, variante, len(valores)), nodo=n)
        norm = []
    elif forma == 'tupla':
        if via == 'struct':
            raise ErrorTipos('%s::%s usa argumentos posicionales, no campos con nombre' % (
                nombre_err, variante), nodo=n)
        if len(valores) != len(campos):
            raise ErrorTipos('%s::%s espera %d argumentos, le das %d' % (
                nombre_err, variante, len(campos), len(valores)), nodo=n)
        norm = []
        for i, ((cn, ct), expr) in enumerate(zip(campos, valores), 1):
            te = comprueba_expr(expr, amb, ct)
            if te != ct:
                raise ErrorTipos('%s::%s arg %d: esperaba %s, das %s' % (
                    nombre_err, variante, i,
                    _nombre_tipo(ct), _nombre_tipo(te)), nodo=expr)
            norm.append((cn, expr))
    else:
        if via != 'struct':
            raise ErrorTipos('%s::%s se construye con { campo: valor }' % (
                nombre_err, variante), nodo=n)
        defs = dict(campos)
        dados = {}
        for cn, expr in valores:
            if cn in dados:
                raise ErrorTipos('campo %s repetido en %s::%s' % (
                    cn, nombre_err, variante), nodo=n)
            if cn not in defs:
                raise ErrorTipos('%s::%s no tiene el campo %s' % (
                    nombre_err, variante, cn), nodo=n)
            te = comprueba_expr(expr, amb, defs[cn])
            if te != defs[cn]:
                raise ErrorTipos('%s::%s.%s es %s, das %s' % (
                    nombre_err, variante, cn,
                    _nombre_tipo(defs[cn]), _nombre_tipo(te)), nodo=expr)
            dados[cn] = expr
        for cn, _ in campos:
            if cn not in dados:
                raise ErrorTipos('falta el campo %s en %s::%s' % (
                    cn, nombre_err, variante), nodo=n)
        norm = [(cn, dados[cn]) for cn, _ in campos]
    n.kind = 'enumctor'
    n.attrs['tipo'] = tipo_ret
    n.attrs['variante'] = variante
    n.attrs['valores'] = norm
    n.attrs.pop('args', None)
    n.attrs.pop('fn', None)
    n.attrs.pop('campos', None)
    return tipo_ret


def _comprueba_expr(n, amb, esperado=None):
    k = n.kind
    if k in ('constructor', 'enumctor'):
        return n.attrs['tipo']
    if k == 'enumvar':
        return _prepara_enumctor(n, amb, n.attrs['enum'], n.attrs['variante'], [], 'unit',
                                 n.attrs.get('tipo_args'), esperado)
    if k == 'float':
        return n.attrs.get('tipo') or 'f32'
    if k == 'bool':
        return 'bool'
    if k == 'num':
        return tipo_de_numero()
    if k == 'str':
        return 'str'
    if k == 'id':
        nombre = n.attrs['nombre']
        try:
            return amb.busca(nombre)
        except ErrorTipos:
            if nombre == 'None':
                if esperado is None:
                    raise ErrorTipos('None necesita un tipo Option<T> esperado; anota el tipo', nodo=n)
                if not _es_option(esperado):
                    raise ErrorTipos('None produce Option, pero se esperaba %s' % _nombre_tipo(esperado), nodo=n)
                n.kind = 'constructor'
                n.attrs['variante'] = 'None'
                n.attrs['valor'] = None
                n.attrs['tipo'] = esperado
                return esperado
            if nombre in PLANTILLAS:
                raise ErrorTipos('funcion generica como valor no soportada: ' + nombre)
            if nombre in FUNCIONES:
                ret, params = FUNCIONES[nombre]
                return _tipo_fn(ret, params)
            raise
    if k == 'binop':
        ti = comprueba_expr(n.attrs['izq'], amb)
        td = comprueba_expr(n.attrs['der'], amb)
        op = n.attrs['op']
        if op in ('+', '-', '*', '/', '%', '<<', '>>', '&', '|', '^'):
            if op in ('+', '-', '*', '/') and ti == td and ti in ('f32', 'f64'):
                return ti
            if ti != 'i32' or td != 'i32':
                raise ErrorTipos('operacion %s entre %s y %s' % (op, ti, td))
            _, err = _eval_constante_i32(n)
            if err:
                raise ErrorTipos(err[0], nodo=err[1])
            return 'i32'
        if op in ('&&', '||'):
            if ti != 'bool' or td != 'bool':
                raise ErrorTipos('operacion %s entre %s y %s (necesita bool)' % (op, ti, td))
            return 'bool'
        if op in ('==', '!=', '<', '>', '<=', '>='):
            if ti != td:
                raise ErrorTipos('compara %s con %s' % (ti, td))
            return 'bool'
        raise ErrorTipos('operador desconocido ' + op)
    if k == 'unop':
        t = comprueba_expr(n.attrs['valor'], amb)
        if n.attrs['op'] == '-' and t not in ('i32', 'f32', 'f64'):
            raise ErrorTipos('negacion de ' + _nombre_tipo(t), nodo=n)
        if n.attrs['op'] == '!' and t != 'bool':
            raise ErrorTipos('! de ' + _nombre_tipo(t), nodo=n)
        if n.attrs['op'] == '-' and t == 'i32':
            _, err = _eval_constante_i32(n)
            if err:
                raise ErrorTipos(err[0], nodo=err[1])
        return t
    if k == 'llamada':
        fn = n.attrs['fn']
        if fn.kind == 'enumvar':
            return _prepara_enumctor(n, amb, fn.attrs['enum'], fn.attrs['variante'],
                                     n.attrs['args'], 'tupla',
                                     fn.attrs.get('tipo_args'), esperado)
        if fn.kind == 'campo':
            base = fn.attrs['base']
            nombre_m = fn.attrs['nombre']
            tb = comprueba_expr(base, amb)
            if _es_option(tb) or _es_result(tb):
                raise ErrorTipos('acceso a campo o metodo de %s no soportado' % _nombre_tipo(tb), nodo=fn)
            if not isinstance(tb, str):
                raise ErrorTipos('acceso a campo o metodo de %s no soportado' % _nombre_tipo(tb), nodo=fn)
            clave = tb + '_' + nombre_m
            args = n.attrs['args']
            if clave in PLANTILLAS:
                plantilla = PLANTILLAS[clave]
                params_t = plantilla.attrs['params']
                if not params_t or params_t[0].attrs['nombre'] != 'self':
                    raise ErrorTipos('%s.%s: metodo generico sin self no soportado' % (tb, nombre_m), nodo=fn)
                if len(args) != len(params_t) - 1:
                    raise ErrorTipos('%s.%s espera %d argumentos, le das %d' % (
                        tb, nombre_m, len(params_t) - 1, len(args)), nodo=n)
                arg_tipos = [comprueba_expr(a, amb) for a in args]
                _, ret_final = _instancia_generica(plantilla, n, [tb] + arg_tipos)
                n.attrs['tipo_ret'] = ret_final
                return ret_final
            if clave in FUNCIONES:
                ret, params_m = FUNCIONES[clave]
                if not params_m or params_m[0] != tb:
                    raise ErrorTipos('%s.%s: metodo sin parametro self no soportado' % (tb, nombre_m), nodo=fn)
                _comprueba_args_concretos('%s.%s' % (tb, nombre_m), args, params_m[1:], amb, n)
                fn.attrs['nombre'] = clave
                n.attrs['tipo_ret'] = ret or 'void'
                return ret or 'void'
            if tb in ESTRUCTURAS:
                raise ErrorTipos('%s no tiene el metodo %s' % (tb, nombre_m), nodo=fn)
            raise ErrorTipos('acceso a campo o metodo de %s no soportado' % _nombre_tipo(tb), nodo=fn)
        if fn.kind != 'id':
            raise ErrorTipos('solo se llaman funciones por nombre')
        nombre = fn.attrs['nombre']
        if nombre in ('Some', 'Ok', 'Err'):
            return _comprueba_constructor(n, amb, nombre, esperado)
        if nombre == 'None':
            raise ErrorTipos('None no es una funcion; usa None sin parentesis', nodo=n)
        if nombre in PLANTILLAS:
            plantilla = PLANTILLAS[nombre]
            args = n.attrs['args']
            if len(args) != len(plantilla.attrs['params']):
                raise ErrorTipos('%s espera %d argumentos, le das %d' % (
                    nombre, len(plantilla.attrs['params']), len(args)))
            arg_tipos = [comprueba_expr(a, amb) for a in args]
            _, ret_final = _instancia_generica(plantilla, n, arg_tipos)
            n.attrs['tipo_ret'] = ret_final
            return ret_final
        if nombre not in FUNCIONES:
            try:
                t_var = amb.busca(nombre)
            except Exception:
                t_var = None
            if _es_tipo_fn(t_var):
                if not isinstance(t_var, tuple):
                    raise ErrorTipos('no se conoce la firma del parametro fn: ' + nombre)
                _, ret_fn, params_fn = t_var
                _comprueba_args_concretos(nombre, n.attrs['args'], params_fn, amb, n)
                ret_final = ret_fn or 'void'
                n.attrs['tipo_ret'] = ret_final
                return ret_final
            raise ErrorTipos('funcion no declarada: ' + nombre)
        if nombre == 'println':
            args = n.attrs['args']
            if not args or comprueba_expr(args[0], amb) != 'str':
                raise ErrorTipos('println necesita un str primero')
            for a in args[1:]:
                ta = comprueba_expr(a, amb)
                if ta not in ('i32', 'f32', 'f64', 'bool', 'str'):
                    raise ErrorTipos('println no admite %s' % _nombre_tipo(ta), nodo=a)
            n.attrs['tipo_ret'] = 'void'
            return 'void'
        ret, params = FUNCIONES[nombre]
        _comprueba_args_concretos(nombre, n.attrs['args'], params, amb, n)
        ret_final = ret or 'void'
        n.attrs['tipo_ret'] = ret_final
        return ret_final
    if k == 'structlit':
        nodo_tipo = n.attrs['tipo']
        if nodo_tipo.kind == 'enumvar':
            return _prepara_enumctor(n, amb, nodo_tipo.attrs['enum'], nodo_tipo.attrs['variante'],
                                     n.attrs['campos'], 'struct',
                                     nodo_tipo.attrs.get('tipo_args'), esperado)
        base = nodo_tipo.attrs['nombre'] if hasattr(nodo_tipo, 'attrs') else str(nodo_tipo)
        targs = [normaliza_tipo(a, n) for a in (n.attrs.get('tipo_args') or [])]
        tipo = None
        inferido = False
        if base in STRUCT_PLANTILLAS:
            plantilla = STRUCT_PLANTILLAS[base]
            genericos = plantilla.attrs.get('genericos') or []
            campos_tpl = {c: t for c, t in plantilla.attrs['campos']}
            if targs:
                tipo = ('struct', base, tuple(targs))
                _instancia_struct(tipo, n)
            elif _es_struct_generico(esperado) and esperado[1] == base:
                tipo = esperado
                _instancia_struct(tipo, n)
            else:
                mapa = _marcadores(genericos)
                enlaces = {}

                def tiene_marcador(x):
                    if isinstance(x, str):
                        return x.startswith('$')
                    if isinstance(x, (tuple, list)):
                        return any(tiene_marcador(y) for y in x)
                    if isinstance(x, dict):
                        return any(tiene_marcador(y) for y in x.values())
                    return False

                for cn, ce in n.attrs['campos']:
                    if cn not in campos_tpl:
                        raise ErrorTipos('%s no tiene el campo %s' % (base, cn), nodo=n)
                    patron = _sustituir_tipo(campos_tpl[cn], mapa)
                    exp_ce = None if tiene_marcador(patron) else normaliza_tipo(patron)
                    tc = comprueba_expr(ce, amb, exp_ce)
                    _unifica_tipo(patron, tc, enlaces, '%s.%s' % (base, cn), ce)
                for cn in campos_tpl:
                    if cn not in [c for c, _ in n.attrs['campos']]:
                        raise ErrorTipos('falta el campo %s en %s' % (cn, base), nodo=n)
                for g in genericos:
                    if mapa[g] not in enlaces:
                        raise ErrorTipos('%s: no se puede inferir el generico %s' % (base, g), nodo=n)
                tipo = ('struct', base, tuple(enlaces[mapa[g]] for g in genericos))
                _instancia_struct(tipo, n)
                inferido = True
        elif base in ESTRUCTURAS:
            if targs:
                raise ErrorTipos('%s no es un struct generico' % base, nodo=n)
            tipo = base
        else:
            raise ErrorTipos('struct desconocido: ' + base, nodo=n)
        if not inferido:
            definidos = ESTRUCTURAS[_clave_estructura(tipo)]
            display = _nombre_tipo(tipo) if _es_struct_generico(tipo) else tipo
            for cn, ce in n.attrs['campos']:
                if cn not in definidos:
                    raise ErrorTipos('%s no tiene el campo %s' % (display, cn), nodo=n)
                tc = comprueba_expr(ce, amb, definidos[cn])
                if tc != definidos[cn]:
                    raise ErrorTipos('%s.%s es %s, das %s' % (
                        display, cn, _nombre_tipo(definidos[cn]), _nombre_tipo(tc)), nodo=n)
            for cn in definidos:
                if cn not in [c for c, _ in n.attrs['campos']]:
                    raise ErrorTipos('falta el campo %s en %s' % (cn, display), nodo=n)
        n.attrs['tipo_struct'] = tipo
        return tipo
    if k == 'arraylit':
        if not n.attrs['items']:
            raise ErrorTipos('array vacio')
        esp_elem = esperado['array'] if isinstance(esperado, dict) and 'array' in esperado else None
        t0 = comprueba_expr(n.attrs['items'][0], amb, esp_elem)
        for it in n.attrs['items'][1:]:
            if comprueba_expr(it, amb, esp_elem or t0) != t0:
                raise ErrorTipos('array con elementos de distinto tipo')
        return {'array': t0, 'n': len(n.attrs['items'])}
    if k == 'index':
        tb = comprueba_expr(n.attrs['base'], amb)
        ti = comprueba_expr(n.attrs['indice'], amb)
        if ti != 'i32':
            raise ErrorTipos('el indice debe ser i32')
        if not isinstance(tb, dict) or 'array' not in tb:
            raise ErrorTipos('indexar algo que no es array: %s' % (tb,))
        idx, err = _eval_constante_i32(n.attrs['indice'])
        if err:
            raise ErrorTipos(err[0], nodo=err[1])
        if idx is not None and (idx < 0 or idx >= tb['n']):
            raise ErrorTipos('indice %d fuera de limites para array[%d]' % (idx, tb['n']), nodo=n)
        return tb['array']
    if k == 'cast':
        t = comprueba_expr(n.attrs['valor'], amb)
        destino = n.attrs['tipo']
        if not isinstance(destino, str) or destino not in ('i32', 'f32', 'f64'):
            raise ErrorTipos('cast a tipo no numerico: %s' % (destino,))
        if t not in ('i32', 'f32', 'f64'):
            raise ErrorTipos('cast de %s a %s' % (_nombre_tipo(t), destino))
        if t in ('f32', 'f64') and destino == 'i32':
            v, _ = _eval_constante_float(n.attrs['valor'])
            if v is not None:
                if math.isnan(v):
                    raise ErrorTipos('cast constante NaN a i32', nodo=n)
                if math.isinf(v):
                    raise ErrorTipos('cast constante infinito a i32', nodo=n)
                if v < -2147483648.0 or v > 2147483647.0:
                    raise ErrorTipos('cast constante fuera de rango i32', nodo=n)
        return destino
    if k == 'campo':
        tb = comprueba_expr(n.attrs['base'], amb)
        nombre = n.attrs['nombre']
        if _es_option(tb) or _es_result(tb):
            raise ErrorTipos('acceso a campo o metodo de %s no soportado' % _nombre_tipo(tb), nodo=n)
        if _es_struct_generico(tb):
            _asegura_tipo(tb, n)
            clave_tb = _clave_estructura(tb)
            if clave_tb not in ESTRUCTURAS:
                raise ErrorTipos('struct desconocido: %s' % _nombre_tipo(tb), nodo=n)
            if nombre not in ESTRUCTURAS[clave_tb]:
                raise ErrorTipos('%s no tiene el campo %s' % (_nombre_tipo(tb), nombre), nodo=n)
            return ESTRUCTURAS[clave_tb][nombre]
        if not isinstance(tb, str):
            raise ErrorTipos('acceso a campo de algo que no es struct: %s' % _nombre_tipo(tb), nodo=n)
        if (tb + '_' + nombre) in PLANTILLAS:
            raise ErrorTipos('metodo generico como valor no soportado: %s.%s' % (tb, nombre), nodo=n)
        if nombre in PLANTILLAS:
            raise ErrorTipos('funcion generica como valor no soportada: ' + nombre, nodo=n)
        if (tb + '_' + nombre) in FUNCIONES:
            # metodo del struct: se renombra el AST para que la IR lo llame sin ambiguedad
            n.attrs['nombre'] = tb + '_' + nombre
            ret, params = FUNCIONES[tb + '_' + nombre]
            return ret or 'void'
        if nombre in FUNCIONES:
            ret, params = FUNCIONES[nombre]
            if params and tb != params[0]:
                raise ErrorTipos('%s.%s: el receptor es %s, das %s' % (tb, nombre, params[0], tb))
            return ret or 'void'
        if tb not in ESTRUCTURAS:
            raise ErrorTipos('acceso a campo de algo que no es struct: ' + tb)
        if nombre not in ESTRUCTURAS[tb]:
            raise ErrorTipos('%s no tiene el campo %s' % (tb, nombre))
        return ESTRUCTURAS[tb][nombre]
    if k == 'propagar':
        if n.attrs.get('tipo') is not None and n.attrs.get('tipo_operando') is not None:
            return n.attrs['tipo']
        t_op = comprueba_expr(n.attrs['valor'], amb)
        ret_actual = RETORNO_ACTUAL[-1] if RETORNO_ACTUAL else None
        if _es_option(t_op):
            if not _es_option(ret_actual):
                raise ErrorTipos('el operador ? sobre Option requiere una funcion que devuelva Option<...> (retorno actual: %s)' % _nombre_tipo(ret_actual), nodo=n)
            res_t = t_op[1]
        elif _es_result(t_op):
            if not _es_result(ret_actual):
                raise ErrorTipos('el operador ? sobre Result requiere una funcion que devuelva Result<T, E> (retorno actual: %s)' % _nombre_tipo(ret_actual), nodo=n)
            if t_op[2] != ret_actual[2]:
                raise ErrorTipos('? sobre Result: el error %s no coincide con el retorno %s' % (
                    _nombre_tipo(t_op[2]), _nombre_tipo(ret_actual[2])), nodo=n)
            res_t = t_op[1]
        else:
            raise ErrorTipos('? necesita Option o Result, das %s' % _nombre_tipo(t_op), nodo=n)
        n.attrs['tipo'] = res_t
        n.attrs['tipo_operando'] = t_op
        n.attrs['tipo_retorno'] = ret_actual
        return res_t
    raise ErrorTipos('nodo desconocido: ' + k)


def comprueba_expr(n, amb, esperado=None):
    try:
        return _comprueba_expr(n, amb, esperado)
    except ErrorTipos as e:
        if e.linea is None:
            e.ubicar(n)
        raise


def comprueba_bloque(b, amb, tipo_ret, en_bucle=False):
    amb = Ambito(amb)
    termina = False
    for s in b.attrs['sentencias']:
        termina = comprueba_sentencia(s, amb, tipo_ret, en_bucle)
    return termina


def _tipo_campo_lvalue(tb, nombre, nodo):
    if _es_option(tb) or _es_result(tb):
        raise ErrorTipos('acceso a campo o metodo de %s no soportado' % _nombre_tipo(tb), nodo=nodo)
    if _es_struct_generico(tb):
        _asegura_tipo(tb, nodo)
        clave = _clave_estructura(tb)
        if clave not in ESTRUCTURAS:
            raise ErrorTipos('struct desconocido: %s' % _nombre_tipo(tb), nodo=nodo)
        if nombre not in ESTRUCTURAS[clave]:
            raise ErrorTipos('%s no tiene el campo %s' % (_nombre_tipo(tb), nombre), nodo=nodo)
        return ESTRUCTURAS[clave][nombre]
    if not isinstance(tb, str):
        raise ErrorTipos('acceso a campo de algo que no es struct: %s' % _nombre_tipo(tb), nodo=nodo)
    if tb not in ESTRUCTURAS:
        raise ErrorTipos('acceso a campo de algo que no es struct: ' + tb, nodo=nodo)
    if nombre not in ESTRUCTURAS[tb]:
        raise ErrorTipos('%s no tiene el campo %s' % (tb, nombre), nodo=nodo)
    return ESTRUCTURAS[tb][nombre]


def _comprueba_lvalue(target, amb):
    """Valida un destino asignable y devuelve (tipo, variable raiz).

    Reglas minimas de propiedad: el destino debe ser una variable o una
    cadena de indices/campos sobre una variable. No hay destinos temporales,
    referencias ni alias; la mutacion exige que la raiz sea `mut`.
    """
    k = target.kind
    if k == 'id':
        nombre = target.attrs['nombre']
        return amb.busca(nombre), nombre
    if k == 'index':
        tb, raiz = _comprueba_lvalue(target.attrs['base'], amb)
        ti = comprueba_expr(target.attrs['indice'], amb)
        if ti != 'i32':
            raise ErrorTipos('el indice debe ser i32', nodo=target)
        if not isinstance(tb, dict) or 'array' not in tb:
            raise ErrorTipos('indexar algo que no es array: %s' % (_nombre_tipo(tb),), nodo=target)
        idx, err = _eval_constante_i32(target.attrs['indice'])
        if err:
            raise ErrorTipos(err[0], nodo=err[1])
        if idx is not None and (idx < 0 or idx >= tb['n']):
            raise ErrorTipos('indice %d fuera de limites para array[%d]' % (idx, tb['n']),
                             nodo=target)
        return tb['array'], raiz
    if k == 'campo':
        tb, raiz = _comprueba_lvalue(target.attrs['base'], amb)
        return _tipo_campo_lvalue(tb, target.attrs['nombre'], target), raiz
    raise ErrorTipos('destino de asignacion no valido: solo variable, indice o campo', nodo=target)


def _comprueba_sentencia(s, amb, tipo_ret, en_bucle=False):
    k = s.kind
    if k == 'let':
        anot = s.attrs.get('tipo')
        if anot is not None:
            _asegura_tipo(anot, s)
        t = comprueba_expr(s.attrs['valor'], amb, anot)
        if anot is not None and not _compatible(anot, t):
            raise ErrorTipos('let %s: anotado %s, recibe %s' % (s.attrs['nombre'], _nombre_tipo(anot), _nombre_tipo(t)))
        firma = _firma_concreta(t)
        if firma is not None:
            s.attrs['firma_fn'] = firma
        amb.declara(s.attrs['nombre'], t, s.attrs.get('mutable', False))
        return False
    if k == 'assign':
        target = s.attrs['target']
        t, nombre = _comprueba_lvalue(target, amb)
        if not amb.es_mutable(nombre):
            raise ErrorTipos('variable inmutable: %s (usa mut)' % nombre)
        v = comprueba_expr(s.attrs['valor'], amb, t)
        if not _compatible(t, v):
            raise ErrorTipos('asigno %s a %s' % (_nombre_tipo(v), _nombre_tipo(t)))
        op = s.attrs.get('op')
        if op in ('/=', '%=') and t == 'i32' and v == 'i32':
            divisor, err = _eval_constante_i32(s.attrs['valor'])
            if err:
                raise ErrorTipos(err[0], nodo=err[1])
            if divisor == 0:
                raise ErrorTipos('division por cero' if op == '/=' else 'modulo por cero',
                                 nodo=s.attrs['valor'])
        return False
    if k == 'exprstmt':
        comprueba_expr(s.attrs['expr'], amb)
        return False
    if k == 'if':
        c = comprueba_expr(s.attrs['cond'], amb)
        if c != 'bool':
            raise ErrorTipos('la condicion del if es ' + _nombre_tipo(c))
        a = comprueba_bloque(s.attrs['si'], amb, tipo_ret, en_bucle)
        b = False
        if s.attrs['no']:
            b = comprueba_bloque(s.attrs['no'], amb, tipo_ret, en_bucle)
        return a and b
    if k == 'while':
        c = comprueba_expr(s.attrs['cond'], amb)
        if c != 'bool':
            raise ErrorTipos('la condicion del while es ' + _nombre_tipo(c))
        comprueba_bloque(s.attrs['cuerpo'], amb, tipo_ret, True)
        return False
    if k == 'for':
        ti = comprueba_expr(s.attrs['ini'], amb)
        tf = comprueba_expr(s.attrs['fin'], amb)
        if ti != 'i32' or tf != 'i32':
            raise ErrorTipos('el for necesita i32')
        amb2 = Ambito(amb)
        amb2.declara(s.attrs['var'], 'i32')
        comprueba_bloque(s.attrs['cuerpo'], amb2, tipo_ret, True)
        return False
    if k == 'gpu':
        # el bloque gpu tiene su propio backend que lo valida (gen_cuda.py):
        # aqui los buffers (a, b, c) son simbolicos del kernel, no variables del lenguaje
        return False
    if k == 'assert':
        t = comprueba_expr(s.attrs['cond'], amb)
        if t != 'bool':
            raise ErrorTipos('assert necesita bool, das ' + _nombre_tipo(t))
        return False
    if k == 'panic':
        t = comprueba_expr(s.attrs['msg'], amb)
        if t != 'str':
            raise ErrorTipos('panic necesita str, das ' + _nombre_tipo(t))
        return True
    if k == 'match':
        tv = comprueba_expr(s.attrs['valor'], amb)
        s.attrs['tipo_valor'] = tv
        enum_tv = _info_enum_tipo(tv, s)
        if enum_tv is not None:
            base_enum, info = enum_tv
            tv_nombre = _nombre_tipo(tv)
            vistos = set()
            hay_comodin = False
            todos_terminan = True
            for patron, cuerpo in s.attrs['brazos']:
                amb_arm = Ambito(amb)
                if hay_comodin:
                    raise ErrorTipos('rama despues del comodin _ en match', nodo=s)
                if patron == '_':
                    hay_comodin = True
                elif isinstance(patron, (tuple, list)) and len(patron) == 5 and patron[0] == 'enum':
                    _, p_enum, p_var, p_forma, p_binds = patron
                    if p_enum != base_enum:
                        if p_enum not in ENUMS and p_enum not in ENUM_PLANTILLAS:
                            raise ErrorTipos('enum desconocido en patron: %s' % p_enum, nodo=s)
                        raise ErrorTipos('patron %s::%s no corresponde a %s' % (
                            p_enum, p_var, tv_nombre), nodo=s)
                    vdef = info['variantes'].get(p_var)
                    if vdef is None:
                        raise ErrorTipos('%s no tiene la variante %s' % (
                            tv_nombre, p_var), nodo=s)
                    if p_var in vistos:
                        raise ErrorTipos('patron %s duplicado en match' % p_var, nodo=s)
                    vistos.add(p_var)
                    _liga_patron_enum(vdef, tv_nombre, p_var, p_forma, p_binds, amb_arm, s)
                elif isinstance(patron, (tuple, list)):
                    raise ErrorTipos('patron de variante no corresponde a %s' % tv_nombre, nodo=s)
                else:
                    raise ErrorTipos('patron %r no corresponde a %s' % (patron, tv_nombre), nodo=s)
                if cuerpo.kind == 'bloque':
                    termina = comprueba_bloque(cuerpo, amb_arm, tipo_ret, en_bucle)
                else:
                    termina = comprueba_sentencia(cuerpo, amb_arm, tipo_ret, en_bucle)
                if not termina:
                    todos_terminan = False
            if not hay_comodin:
                faltan = [v for v in info['orden'] if v not in vistos]
                if faltan:
                    raise ErrorTipos('match no exhaustivo sobre %s: falta %s' % (
                        tv_nombre, ', '.join(faltan)), nodo=s)
            return todos_terminan
        if _es_option(tv) or _es_result(tv):
            es_opt = _es_option(tv)
            vistos = set()
            hay_comodin = False
            todos_terminan = True
            for patron, cuerpo in s.attrs['brazos']:
                amb_arm = Ambito(amb)
                if hay_comodin:
                    raise ErrorTipos('rama despues del comodin _ en match', nodo=s)
                if patron == '_':
                    hay_comodin = True
                elif isinstance(patron, tuple) and len(patron) == 2:
                    variante, var = patron
                    if es_opt:
                        if variante == 'Some':
                            interior = tv[1]
                        elif variante == 'None':
                            interior = None
                        else:
                            raise ErrorTipos('patron %s no corresponde a Option' % variante, nodo=s)
                    else:
                        if variante == 'Ok':
                            interior = tv[1]
                        elif variante == 'Err':
                            interior = tv[2]
                        else:
                            raise ErrorTipos('patron %s no corresponde a Result' % variante, nodo=s)
                    if variante in vistos:
                        raise ErrorTipos('patron %s duplicado en match' % variante, nodo=s)
                    vistos.add(variante)
                    if var is not None:
                        if interior is None:
                            raise ErrorTipos('el patron %s no liga variable' % variante, nodo=s)
                        try:
                            amb_arm.declara(var, interior)
                        except ErrorTipos as e:
                            if e.linea is None:
                                e.ubicar(s)
                            raise
                else:
                    raise ErrorTipos('patron %r no corresponde a %s' % (patron, _nombre_tipo(tv)), nodo=s)
                if cuerpo.kind == 'bloque':
                    termina = comprueba_bloque(cuerpo, amb_arm, tipo_ret, en_bucle)
                else:
                    termina = comprueba_sentencia(cuerpo, amb_arm, tipo_ret, en_bucle)
                if not termina:
                    todos_terminan = False
            if not hay_comodin:
                faltan = []
                if es_opt:
                    for v in ('Some', 'None'):
                        if v not in vistos:
                            faltan.append(v)
                else:
                    for v in ('Ok', 'Err'):
                        if v not in vistos:
                            faltan.append(v)
                if faltan:
                    raise ErrorTipos('match no exhaustivo sobre %s: falta %s' % (
                        _nombre_tipo(tv), ', '.join(faltan)), nodo=s)
            return todos_terminan
        struct_tv = _info_struct_match(tv, s)
        if struct_tv is not None:
            base_s, tv_nombre, campos_s = struct_tv
            hay_exhaustivo = False
            todos_terminan = True
            for patron, cuerpo in s.attrs['brazos']:
                amb_arm = Ambito(amb)
                if hay_exhaustivo:
                    raise ErrorTipos('rama despues de patron exhaustivo en match', nodo=s)
                if patron == '_':
                    hay_exhaustivo = True
                elif (isinstance(patron, (tuple, list)) and len(patron) == 4
                      and patron[0] == 'structpat'):
                    _, p_nombre, p_binds, p_extends = patron
                    if p_nombre != base_s:
                        raise ErrorTipos('patron de struct %s no corresponde a %s' % (
                            p_nombre, tv_nombre), nodo=s)
                    binds = list(p_binds)
                    parcial = ('..', None) in binds or p_extends
                    if ('..', None) in binds:
                        binds = [b for b in binds if b != ('..', None)]
                    vistos_campos = set()
                    for cn, var in binds:
                        if cn in vistos_campos:
                            raise ErrorTipos('campo %s duplicado en patron %s' % (
                                cn, tv_nombre), nodo=s)
                        vistos_campos.add(cn)
                        if cn not in campos_s:
                            raise ErrorTipos('%s no tiene el campo %s' % (tv_nombre, cn), nodo=s)
                        if var is not None:
                            _declara_bind_enum(amb_arm, var, campos_s[cn], s)
                    faltan = [cn for cn in campos_s if cn not in vistos_campos]
                    if faltan and not parcial:
                        raise ErrorTipos('falta el campo %s en patron %s' % (
                            faltan[0], tv_nombre), nodo=s)
                    hay_exhaustivo = True
                elif isinstance(patron, (tuple, list)):
                    raise ErrorTipos('patron de variante no corresponde a %s' % tv_nombre, nodo=s)
                else:
                    raise ErrorTipos('patron %r no corresponde a %s' % (patron, tv_nombre), nodo=s)
                if cuerpo.kind == 'bloque':
                    termina = comprueba_bloque(cuerpo, amb_arm, tipo_ret, en_bucle)
                else:
                    termina = comprueba_sentencia(cuerpo, amb_arm, tipo_ret, en_bucle)
                if not termina:
                    todos_terminan = False
            if not hay_exhaustivo:
                raise ErrorTipos('match sobre %s requiere comodin _ o patron de struct' % tv_nombre, nodo=s)
            return todos_terminan
        if tv != 'i32':
            raise ErrorTipos('match sobre %s no soportado' % _nombre_tipo(tv), nodo=s)
        todos_terminan = True
        hay_comodin = False
        vistos = set()
        for patron, cuerpo in s.attrs['brazos']:
            if hay_comodin:
                raise ErrorTipos('rama despues del comodin _ en match', nodo=s)
            if isinstance(patron, (tuple, list)):
                raise ErrorTipos('patron de variante no corresponde a %s' % _nombre_tipo(tv), nodo=s)
            if patron == '_':
                hay_comodin = True
            elif not isinstance(patron, int) or isinstance(patron, bool):
                raise ErrorTipos('patron %r no corresponde a %s' % (patron, _nombre_tipo(tv)), nodo=s)
            elif not _cabe_i32(patron):
                raise ErrorTipos('patron %d fuera de rango i32' % patron, nodo=s)
            elif patron in vistos:
                raise ErrorTipos('patron %s duplicado en match' % patron, nodo=s)
            else:
                vistos.add(patron)
            if cuerpo.kind == 'bloque':
                termina = comprueba_bloque(cuerpo, amb, tipo_ret, en_bucle)
            else:
                termina = comprueba_sentencia(cuerpo, amb, tipo_ret, en_bucle)
            if not termina:
                todos_terminan = False
        if not hay_comodin:
            raise ErrorTipos('match sobre %s requiere comodin _' % _nombre_tipo(tv), nodo=s)
        return todos_terminan
    if k == 'break' or k == 'continue':
        if not en_bucle:
            raise ErrorTipos('%s fuera de bucle' % k)
        return False
    if k == 'return':
        valor = s.attrs['valor']
        if tipo_ret in (None, 'void'):
            if valor is not None:
                raise ErrorTipos('return con valor en funcion sin retorno')
        elif valor is None:
            raise ErrorTipos('return sin valor en funcion -> %s' % _nombre_tipo(tipo_ret))
        else:
            t = comprueba_expr(valor, amb, tipo_ret)
            if t != tipo_ret:
                raise ErrorTipos('return %s en funcion %s' % (_nombre_tipo(t), _nombre_tipo(tipo_ret)))
        return True
    raise ErrorTipos('sentencia desconocida: ' + k)


def comprueba_sentencia(s, amb, tipo_ret, en_bucle=False):
    try:
        return _comprueba_sentencia(s, amb, tipo_ret, en_bucle)
    except ErrorTipos as e:
        if e.linea is None:
            e.ubicar(s)
        raise


def _comprueba_fn_especializada(d, ret_conc):
    amb = Ambito()
    _asegura_tipo(ret_conc, d)
    for p in d.attrs['params']:
        tipo_p = p.attrs['tipo']
        _asegura_tipo(tipo_p, p)
        if _es_tipo_fn(tipo_p):
            if isinstance(tipo_p, tuple):
                p.attrs['firma_fn'] = _firma_concreta(tipo_p)
            else:
                raise ErrorTipos('%s: la firma del parametro fn %s no es concreta' % (
                    d.attrs['nombre'], p.attrs['nombre']), nodo=p)
        try:
            amb.declara(p.attrs['nombre'], tipo_p)
        except ErrorTipos as e:
            if e.linea is None:
                e.ubicar(p)
            raise
    cuerpo = d.attrs['cuerpo']
    if ret_conc is None:
        if cuerpo.kind == 'bloque':
            raise ErrorTipos('%s: funcion generica sin retorno explicito requiere cuerpo de expresion' %
                             d.attrs['nombre'], nodo=d)
        RETORNO_ACTUAL.append(None)
        try:
            ret = comprueba_expr(cuerpo, amb)
        finally:
            RETORNO_ACTUAL.pop()
        if ret == 'void':
            raise ErrorTipos('%s: una funcion generica no puede devolver void' % d.attrs['nombre'], nodo=d)
        d.attrs['ret'] = ret
        return ret
    ret = ret_conc or 'void'
    RETORNO_ACTUAL.append(ret)
    try:
        if cuerpo.kind == 'bloque':
            termina = comprueba_bloque(cuerpo, amb, ret)
            if ret != 'void' and not termina:
                raise ErrorTipos('%s declara -> %s pero puede no retornar' % (
                    d.attrs['nombre'], _nombre_tipo(ret)), nodo=d)
        else:
            t = comprueba_expr(cuerpo, amb, ret)
            if t != ret:
                raise ErrorTipos('%s: retorno %s en funcion %s' % (
                    d.attrs['nombre'], _nombre_tipo(t), _nombre_tipo(ret)), nodo=d)
    finally:
        RETORNO_ACTUAL.pop()
    return ret


def _instancia_generica(plantilla, nodo, arg_tipos):
    nombre = plantilla.attrs['nombre']
    genericos = plantilla.attrs.get('genericos') or []
    mapa = _marcadores(genericos)
    enlaces = {}
    for i, (p, ta) in enumerate(zip(plantilla.attrs['params'], arg_tipos)):
        esperado = _sustituir_tipo(p.attrs['tipo'], mapa)
        _unifica_tipo(esperado, ta, enlaces, '%s arg %d' % (nombre, i + 1), nodo)
    for g in genericos:
        if mapa[g] not in enlaces:
            raise ErrorTipos('%s: no se puede inferir el generico %s' % (nombre, g), nodo=nodo)
    claves = tuple(enlaces[mapa[g]] for g in genericos)
    clave = (nombre, tuple(_clave_tipo(c) for c in claves))
    if clave in _ESPECIALIZACIONES:
        spec_name = _ESPECIALIZACIONES[clave]
        nodo.attrs['fn'].attrs['nombre'] = spec_name
        ret = FUNCIONES.get(spec_name, (None, []))[0]
        if ret is None:
            raise ErrorTipos('%s: retorno de especializacion recursiva sin tipo explicito' % spec_name, nodo=nodo)
        return spec_name, ret

    sust = {g: claves[i] for i, g in enumerate(genericos)}
    params_conc = [_sustituir_tipo(p.attrs['tipo'], sust) for p in plantilla.attrs['params']]
    ret_t = plantilla.attrs['ret']
    ret_conc = _sustituir_tipo(ret_t, sust) if ret_t is not None else None

    base = '%s__%s' % (nombre, '_'.join(_mangle_tipo(c) for c in claves))
    spec_name = base
    n = 2
    while spec_name in _NOMBRES_FN:
        spec_name = '%s_%d' % (base, n)
        n += 1
    _NOMBRES_FN.add(spec_name)
    _ESPECIALIZACIONES[clave] = spec_name
    FUNCIONES[spec_name] = (ret_conc, params_conc)

    spec = copy.deepcopy(plantilla)
    _sustituir_en_ast(spec, sust)
    spec.attrs['nombre'] = spec_name
    spec.attrs['genericos'] = []
    _SPECS.append(spec)

    ret_final = _comprueba_fn_especializada(spec, ret_conc)
    FUNCIONES[spec_name] = (ret_final, params_conc)
    nodo.attrs['fn'].attrs['nombre'] = spec_name
    return spec_name, ret_final


def _valida_tipo_concreto(t, nodo, contexto):
    if isinstance(t, str):
        if t.startswith('$'):
            raise ErrorTipos('%s: tipo generico sin concretar: %s' % (contexto, t), nodo=nodo)
        if t in STRUCT_PLANTILLAS or t in ENUM_PLANTILLAS:
            raise ErrorTipos('%s necesita argumentos de tipo' % t, nodo=nodo)
        if t in ('i32', 'f32', 'f64', 'bool', 'str', 'fn'):
            return
        if t in ESTRUCTURAS or t in ENUMS:
            return
        raise ErrorTipos('%s: tipo desconocido %s' % (contexto, t), nodo=nodo)
    if _es_option(t) or _es_result(t):
        for x in t[1:]:
            _valida_tipo_concreto(x, nodo, contexto)
        return
    if _es_array(t):
        _valida_tipo_concreto(t.get('array'), nodo, contexto)
        return
    if _es_tipo_fn(t):
        return
    if _es_struct_generico(t):
        if t[1] in ENUM_PLANTILLAS:
            _instancia_enum(t, nodo)
        elif t[1] in STRUCT_PLANTILLAS or t[1] in ESTRUCTURAS:
            _instancia_struct(t, nodo)
        else:
            raise ErrorTipos('%s: tipo desconocido %s' % (contexto, _nombre_tipo(t)), nodo=nodo)
        return
    if isinstance(t, dict):
        return
    raise ErrorTipos('%s: tipo desconocido %s' % (contexto, _nombre_tipo(t)), nodo=nodo)


def _instancia_struct(tipo, nodo=None):
    clave = _clave_estructura(tipo)
    if clave in ESTRUCTURAS:
        return tipo
    if not _es_struct_generico(tipo):
        raise ErrorTipos('tipo de struct invalido: %s' % _nombre_tipo(tipo), nodo=nodo)
    base, args = tipo[1], tipo[2]
    plantilla = STRUCT_PLANTILLAS.get(base)
    if plantilla is None:
        if base in ESTRUCTURAS:
            raise ErrorTipos('%s no es un struct generico' % base, nodo=nodo)
        raise ErrorTipos('struct desconocido: ' + base, nodo=nodo)
    genericos = plantilla.attrs.get('genericos') or []
    if len(args) != len(genericos):
        raise ErrorTipos('%s necesita %d argumentos de tipo, le das %d' % (
            base, len(genericos), len(args)), nodo=nodo or plantilla)
    if clave in _CONSTRUYENDO_STRUCTS or len(_CONSTRUYENDO_STRUCTS) >= 64:
        raise ErrorTipos('struct recursivo sin indireccion: %s' % _nombre_tipo(tipo),
                         nodo=plantilla)
    for a in args:
        _valida_tipo_concreto(a, nodo or plantilla, 'struct ' + base)
    sust = {g: args[i] for i, g in enumerate(genericos)}
    campos = [(c, _sustituir_tipo(t, sust)) for c, t in plantilla.attrs['campos']]
    _CONSTRUYENDO_STRUCTS.add(clave)
    try:
        for _, ct in campos:
            _asegura_tipo(ct, nodo or plantilla)
        ESTRUCTURAS[clave] = dict(campos)
        _TIPOS_STRUCT[clave] = tipo
        _NODOS_STRUCT[clave] = plantilla
        decl = copy.deepcopy(plantilla)
        decl.attrs['nombre'] = nombre_ir_tipo(tipo)
        decl.attrs['genericos'] = []
        decl.attrs['campos'] = campos
        _STRUCT_SPECS.append(decl)
    finally:
        _CONSTRUYENDO_STRUCTS.discard(clave)
    return tipo


def _instancia_enum(tipo, nodo=None):
    if not _es_struct_generico(tipo):
        raise ErrorTipos('tipo de enum invalido: %s' % _nombre_tipo(tipo), nodo=nodo)
    clave = _clave_estructura(tipo)
    if clave in ENUMS:
        return tipo
    base, args = tipo[1], tipo[2]
    plantilla = ENUM_PLANTILLAS.get(base)
    if plantilla is None:
        if base in ENUMS:
            raise ErrorTipos('%s no es un enum generico' % base, nodo=nodo)
        raise ErrorTipos('enum desconocido: ' + base, nodo=nodo)
    genericos = plantilla.attrs.get('genericos') or []
    if len(args) != len(genericos):
        raise ErrorTipos('%s necesita %d argumentos de tipo, le das %d' % (
            base, len(genericos), len(args)), nodo=nodo or plantilla)
    if clave in _CONSTRUYENDO_ENUMS or len(_CONSTRUYENDO_ENUMS) >= 64:
        raise ErrorTipos('enum recursivo sin indireccion: %s' % _nombre_tipo(tipo),
                         nodo=plantilla)
    for a in args:
        _valida_tipo_concreto(a, nodo or plantilla, 'enum ' + base)
    sust = {g: args[i] for i, g in enumerate(genericos)}
    _CONSTRUYENDO_ENUMS.add(clave)
    try:
        info = {'orden': [], 'variantes': {}}
        variantes_spec = []
        for idx, v in enumerate(plantilla.attrs['variantes']):
            vn = v.attrs['nombre']
            campos = [(cn, _sustituir_tipo(ct, sust))
                      for cn, ct in v.attrs['campos']]
            for _, ct in campos:
                if ct == 'void' or _es_tipo_fn(ct):
                    raise ErrorTipos('enum %s::%s no admite %s como campo' % (
                        base, vn, _nombre_tipo(ct)), nodo=v)
                _asegura_tipo(ct, nodo or plantilla)
                _valida_tipo_concreto(ct, nodo or plantilla,
                                      'enum %s::%s' % (base, vn))
            info['variantes'][vn] = {
                'tag': idx, 'forma': v.attrs.get('forma', 'unit'),
                'campos': campos}
            info['orden'].append(vn)
            vc = copy.deepcopy(v)
            vc.attrs['campos'] = campos
            variantes_spec.append(vc)
        ENUMS[clave] = info
        _TIPOS_STRUCT[clave] = tipo
        _NODOS_ENUM[clave] = plantilla
        decl = copy.deepcopy(plantilla)
        decl.attrs['nombre'] = nombre_ir_tipo(tipo)
        decl.attrs['genericos'] = []
        decl.attrs['variantes'] = variantes_spec
        _ENUM_SPECS.append(decl)
    finally:
        _CONSTRUYENDO_ENUMS.discard(clave)
    return tipo


def _info_enum_tipo(t, nodo=None):
    """Devuelve (base, info) si t es un enum simple o una instancia generica."""
    if isinstance(t, str):
        if t in ENUMS:
            return t, ENUMS[t]
        return None
    if _es_struct_generico(t) and t[1] in ENUM_PLANTILLAS:
        _instancia_enum(t, nodo)
        clave = _clave_estructura(t)
        return t[1], ENUMS[clave]
    return None


def _info_struct_match(t, nodo=None):
    """Devuelve (base, nombre_visible, campos) si t es un struct concreto."""
    if isinstance(t, str):
        if t in ESTRUCTURAS:
            return t, t, ESTRUCTURAS[t]
        return None
    if _es_struct_generico(t):
        if t[1] in ENUM_PLANTILLAS:
            return None
        clave = _clave_estructura(t)
        if t[1] in STRUCT_PLANTILLAS or clave in ESTRUCTURAS:
            _asegura_tipo(t, nodo)
            clave = _clave_estructura(t)
            if clave in ESTRUCTURAS:
                return t[1], _nombre_tipo(t), ESTRUCTURAS[clave]
    return None


def _asegura_tipo(t, nodo=None):
    if t is None:
        return t
    if isinstance(t, str) and (t in STRUCT_PLANTILLAS or t in ENUM_PLANTILLAS):
        raise ErrorTipos('%s necesita argumentos de tipo' % t, nodo=nodo)
    if _es_struct_generico(t):
        if t[1] in ENUM_PLANTILLAS:
            return _instancia_enum(t, nodo)
        return _instancia_struct(t, nodo)
    if _es_option(t) or _es_result(t):
        for x in t[1:]:
            _asegura_tipo(x, nodo)
    elif _es_array(t):
        _asegura_tipo(t.get('array'), nodo)
    return t


def _asegura_tipos_ast(nodo):
    claves = ('tipo', 'ret', 'tipo_ret', 'tipo_operando',
              'tipo_retorno', 'tipo_valor', 'tipo_var', 'tipo_struct')
    if hasattr(nodo, 'attrs'):
        for k, v in list(nodo.attrs.items()):
            if k in claves and not hasattr(v, 'kind'):
                _asegura_tipo(v, nodo)
            elif k == 'campos' and isinstance(v, list):
                for item in v:
                    if (isinstance(item, (tuple, list)) and len(item) == 2
                            and not hasattr(item[1], 'kind')):
                        _asegura_tipo(item[1], nodo)
                    else:
                        _asegura_tipos_ast(item)
            elif k == 'tipo_args' and isinstance(v, list):
                for x in v:
                    _asegura_tipo(x, nodo)
            else:
                _asegura_tipos_ast(v)
    elif isinstance(nodo, (list, tuple)):
        for v in nodo:
            _asegura_tipos_ast(v)


def _dependencias_struct(t):
    if _es_option(t) or _es_result(t):
        for x in t[1:]:
            for d in _dependencias_struct(x):
                yield d
    elif _es_array(t):
        for d in _dependencias_struct(t.get('array')):
            yield d
    elif isinstance(t, str):
        if t in ESTRUCTURAS or t in ENUMS:
            yield t
    elif _es_struct_generico(t):
        clave = _clave_estructura(t)
        if clave in ESTRUCTURAS or clave in ENUMS:
            yield clave


def _bases_plantilla_en(t):
    if isinstance(t, str):
        return set()
    if _es_struct_generico(t):
        res = set()
        if t[1] in STRUCT_PLANTILLAS or t[1] in ENUM_PLANTILLAS:
            res.add(t[1])
        for a in t[2]:
            res |= _bases_plantilla_en(a)
        return res
    if _es_option(t) or _es_result(t):
        res = set()
        for x in t[1:]:
            res |= _bases_plantilla_en(x)
        return res
    if _es_array(t):
        return _bases_plantilla_en(t.get('array'))
    return set()


def _valida_recursividad_plantillas():
    estado = {}

    def dfs(base):
        est = estado.get(base, 0)
        if est == 1:
            es_enum = base in ENUM_PLANTILLAS
            plantilla = ENUM_PLANTILLAS.get(base) if es_enum else STRUCT_PLANTILLAS.get(base)
            raise ErrorTipos('%s recursivo sin indireccion: %s' % (
                'enum' if es_enum else 'struct', base), nodo=plantilla)
        if est == 2:
            return
        estado[base] = 1
        plantilla = STRUCT_PLANTILLAS.get(base)
        if plantilla is not None:
            campos = list(plantilla.attrs['campos'])
        else:
            plantilla = ENUM_PLANTILLAS.get(base)
            campos = [] if plantilla is None else [
                (c, t) for v in plantilla.attrs['variantes']
                for c, t in v.attrs['campos']]
        if plantilla is not None:
            params = set(plantilla.attrs.get('genericos') or [])
            for _, ct in campos:
                for dep in _bases_plantilla_en(ct):
                    if dep not in params:
                        dfs(dep)
        estado[base] = 2

    for base in list(STRUCT_PLANTILLAS) + list(ENUM_PLANTILLAS):
        dfs(base)


def _valida_recursividad_structs():
    estado = {}

    def campos_de(t):
        if t in ESTRUCTURAS:
            return list(ESTRUCTURAS[t].items())
        info = ENUMS.get(t)
        if info:
            return [(c, ct) for vn in info['orden']
                    for c, ct in info['variantes'][vn]['campos']]
        return []

    def dfs(t):
        est = estado.get(t, 0)
        if est == 1:
            es_enum = t in ENUMS
            nodo = _NODOS_ENUM.get(t) if es_enum else _NODOS_STRUCT.get(t)
            raise ErrorTipos('%s recursivo sin indireccion: %s' % (
                'enum' if es_enum else 'struct',
                _nombre_tipo(_TIPOS_STRUCT.get(t, t))), nodo=nodo)
        if est == 2:
            return
        estado[t] = 1
        for _, ct in campos_de(t):
            for d in _dependencias_struct(ct):
                dfs(d)
        estado[t] = 2

    for t in list(ESTRUCTURAS) + list(ENUMS):
        dfs(t)


def _datos_firma_metodo(m):
    params = m.attrs['params']
    gen = m.attrs.get('genericos') or []
    mapa = _marcadores(gen)
    tiene_self = bool(params) and params[0].attrs['nombre'] == 'self'
    tipos_p = tuple(_sustituir_tipo(p.attrs['tipo'], mapa)
                    for p in params if p.attrs['nombre'] != 'self')
    return len(gen), tiene_self, tipos_p, _sustituir_tipo(m.attrs['ret'], mapa)


def analiza(ast):
    # 0) estado limpio en cada compilacion + funciones nativas y structs
    FUNCIONES.clear()
    ESTRUCTURAS.clear()
    STRUCT_PLANTILLAS.clear()
    ENUMS.clear()
    ENUM_PLANTILLAS.clear()
    _TIPOS_STRUCT.clear()
    _NODOS_STRUCT.clear()
    _NODOS_ENUM.clear()
    _STRUCT_SPECS.clear()
    _ENUM_SPECS.clear()
    _CONSTRUYENDO_STRUCTS.clear()
    _CONSTRUYENDO_ENUMS.clear()
    TRAITS.clear()
    PLANTILLAS.clear()
    _ESPECIALIZACIONES.clear()
    _SPECS.clear()
    _NOMBRES_FN.clear()
    FUNCIONES['println'] = ('void', ['str'])
    FUNCIONES['lee'] = ('i32', [])
    FUNCIONES['argv'] = ('i32', ['i32'])
    for d in ast.attrs['decls']:
        if d.kind == 'fn' and d.attrs.get('receptor'):
            rec = d.attrs['receptor']
            for p in d.attrs['params']:
                if p.attrs['nombre'] == 'self' and not p.attrs['tipo']:
                    p.attrs['tipo'] = rec
            if d.attrs.get('genericos') and (not d.attrs['params'] or d.attrs['params'][0].attrs['nombre'] != 'self'):
                raise ErrorTipos('%s.%s: metodo generico sin self no soportado' % (rec, d.attrs['nombre']), nodo=d)
            d.attrs['nombre'] = rec + '_' + d.attrs['nombre']
        if d.kind == 'impl':
            for m in d.attrs['metodos']:
                for p in m.attrs['params']:
                    if p.attrs['nombre'] == 'self' and not p.attrs['tipo']:
                        p.attrs['tipo'] = d.attrs['tipo']
    _normaliza_tipos_ast(ast)

    # 0b) traits: registro de metodos declarados y validacion de impls
    for d in ast.attrs['decls']:
        if d.kind == 'trait':
            nombre_t = d.attrs['nombre']
            if nombre_t in TRAITS:
                raise ErrorTipos('trait duplicado: %s' % nombre_t, nodo=d)
            mets = {}
            for m in d.attrs['metodos']:
                nm = m.attrs['nombre']
                if nm in mets:
                    raise ErrorTipos('trait %s: metodo duplicado %s' % (nombre_t, nm), nodo=m)
                mets[nm] = m
            TRAITS[nombre_t] = mets
    for d in ast.attrs['decls']:
        if d.kind != 'impl' or not d.attrs.get('rasgo'):
            continue
        rasgo = d.attrs['rasgo']
        tipo = d.attrs['tipo']
        if rasgo not in TRAITS:
            raise ErrorTipos('trait desconocido: %s' % rasgo, nodo=d)
        tmetodos = TRAITS[rasgo]
        provistos = {}
        for m in d.attrs['metodos']:
            nm = m.attrs['nombre']
            if nm in provistos:
                raise ErrorTipos('impl %s for %s: metodo duplicado %s' % (rasgo, tipo, nm), nodo=m)
            provistos[nm] = m
            if nm not in tmetodos:
                raise ErrorTipos('impl %s for %s: metodo %s no declarado en el trait' % (rasgo, tipo, nm), nodo=m)
            if _datos_firma_metodo(m) != _datos_firma_metodo(tmetodos[nm]):
                raise ErrorTipos('impl %s for %s: metodo %s no coincide con el trait' % (rasgo, tipo, nm), nodo=m)
        for tn, tm in tmetodos.items():
            if tn in provistos:
                continue
            if tm.attrs['cuerpo'] is None:
                raise ErrorTipos('impl %s for %s: falta el metodo %s' % (rasgo, tipo, tn), nodo=d)
            copia = copy.deepcopy(tm)
            copia.attrs['nombre'] = tn
            for p in copia.attrs['params']:
                if p.attrs['nombre'] == 'self' and not p.attrs['tipo']:
                    p.attrs['tipo'] = tipo
            d.attrs['metodos'].append(copia)

    # 0c) nombres cualificados de metodos
    vistos_metodos = {}
    for d in ast.attrs['decls']:
        if d.kind == 'impl':
            for m in d.attrs['metodos']:
                if m.attrs.get('genericos') and (not m.attrs['params'] or m.attrs['params'][0].attrs['nombre'] != 'self'):
                    raise ErrorTipos('%s.%s: metodo generico sin self no soportado' % (
                        d.attrs['tipo'], m.attrs['nombre']), nodo=m)
                original = m.attrs['nombre']
                cal = d.attrs['tipo'] + '_' + original
                if cal in vistos_metodos:
                    raise ErrorTipos('metodo duplicado: %s' % cal, nodo=m)
                vistos_metodos[cal] = m
                m.attrs['nombre'] = cal

    for d in ast.attrs['decls']:
        if d.kind == 'struct':
            nombre = d.attrs['nombre']
            genericos_s = d.attrs.get('genericos') or []
            if (nombre in ESTRUCTURAS or nombre in STRUCT_PLANTILLAS
                    or nombre in ENUMS or nombre in ENUM_PLANTILLAS):
                raise ErrorTipos('struct duplicado: %s' % nombre, nodo=d)
            if genericos_s:
                if len(set(genericos_s)) != len(genericos_s):
                    raise ErrorTipos('struct %s: parametro de tipo duplicado' % nombre, nodo=d)
                STRUCT_PLANTILLAS[nombre] = d
            else:
                ESTRUCTURAS[nombre] = {c: t for c, t in d.attrs['campos']}
                _TIPOS_STRUCT[nombre] = nombre
                _NODOS_STRUCT[nombre] = d
        if d.kind == 'enum':
            nombre = d.attrs['nombre']
            genericos_e = d.attrs.get('genericos') or []
            if (nombre in ESTRUCTURAS or nombre in STRUCT_PLANTILLAS
                    or nombre in ENUMS or nombre in ENUM_PLANTILLAS):
                raise ErrorTipos('enum duplicado: %s' % nombre, nodo=d)
            if genericos_e:
                if len(set(genericos_e)) != len(genericos_e):
                    raise ErrorTipos('enum %s: parametro de tipo duplicado' % nombre, nodo=d)
            variantes_d = d.attrs['variantes']
            if not variantes_d:
                raise ErrorTipos('enum %s no tiene variantes' % nombre, nodo=d)
            info = {'orden': [], 'variantes': {}}
            for idx, v in enumerate(variantes_d):
                vn = v.attrs['nombre']
                if vn in info['variantes']:
                    raise ErrorTipos('enum %s: variante duplicada %s' % (nombre, vn), nodo=v)
                campos_v = list(v.attrs['campos'])
                vistos_c = set()
                for cn, _ in campos_v:
                    if cn in vistos_c:
                        raise ErrorTipos('enum %s::%s: campo duplicado %s' % (nombre, vn, cn), nodo=v)
                    vistos_c.add(cn)
                info['variantes'][vn] = {'tag': idx, 'forma': v.attrs.get('forma', 'unit'),
                                         'campos': campos_v}
                info['orden'].append(vn)
            if genericos_e:
                ENUM_PLANTILLAS[nombre] = d
            else:
                ENUMS[nombre] = info
                _TIPOS_STRUCT[nombre] = nombre
                _NODOS_ENUM[nombre] = d
        if d.kind == 'fn':
            _NOMBRES_FN.add(d.attrs['nombre'])
            if d.attrs.get('genericos'):
                PLANTILLAS[d.attrs['nombre']] = d
        if d.kind == 'impl':
            for m in d.attrs['metodos']:
                _NOMBRES_FN.add(m.attrs['nombre'])
                if m.attrs.get('genericos'):
                    PLANTILLAS[m.attrs['nombre']] = m
    _valida_recursividad_plantillas()
    for d in ast.attrs['decls']:
        if d.kind == 'struct' and not d.attrs.get('genericos'):
            for _, ct in d.attrs['campos']:
                _asegura_tipo(ct, d)
    for d in ast.attrs['decls']:
        if d.kind == 'enum' and not d.attrs.get('genericos'):
            nombre = d.attrs['nombre']
            for v in d.attrs['variantes']:
                vn = v.attrs['nombre']
                for _, ct in v.attrs['campos']:
                    if ct == 'void' or _es_tipo_fn(ct):
                        raise ErrorTipos('enum %s::%s no admite %s como campo' % (
                            nombre, vn, _nombre_tipo(ct)), nodo=v)
                    _asegura_tipo(ct, v)
                    _valida_tipo_concreto(ct, v, 'enum %s::%s' % (nombre, vn))
    _valida_recursividad_structs()
    # 1) recoger firmas (genericos -> marcadores $T0, $T1...)
    firmas = []
    for d in ast.attrs['decls']:
        if d.kind == 'fn':
            firmas.append(d)
        elif d.kind == 'impl':
            firmas.extend(d.attrs['metodos'])
    for d in firmas:
        mapa = _marcadores(d.attrs.get('genericos'))
        params = [_sustituir_tipo(p.attrs['tipo'], mapa) for p in d.attrs['params']]
        ret = d.attrs['ret']
        if _es_tipo_fn(ret) or ret == 'fn':
            raise ErrorTipos('%s: retorno de tipo fn no soportado' % d.attrs['nombre'], nodo=d)
        if ret is None and d.attrs['cuerpo'] is not None and d.attrs['cuerpo'].kind != 'bloque':
            ret = '$INF'
        elif ret is not None:
            ret = _sustituir_tipo(ret, mapa)
        FUNCIONES[d.attrs['nombre']] = (ret, params)
    # 1b) inferir el retorno de funciones sin tipo declarado (lambdas)
    for d in firmas:
        ret, params = FUNCIONES.get(d.attrs['nombre'], (None, []))
        if ret == '$INF' and not d.attrs.get('genericos'):
            amb = Ambito()
            for p in d.attrs['params']:
                amb.declara(p.attrs['nombre'], p.attrs['tipo'])
            try:
                t = comprueba_expr(d.attrs['cuerpo'], amb)
            except Exception:
                t = 'void'
            d.attrs['ret'] = t if t != 'void' else None
            FUNCIONES[d.attrs['nombre']] = (t, params)
    # 1c) firma real de los parametros fn
    firmas_fn = _firmas_parametros_fn(ast)
    # 2) comprobar cada funcion
    for d in firmas:
        if d.kind == 'fn' and d.attrs.get('genericos'):
            continue
        amb = Ambito()
        fn_nombre = d.attrs['nombre']
        for i, p in enumerate(d.attrs['params']):
            tipo_p = p.attrs['tipo']
            _asegura_tipo(tipo_p, p)
            if tipo_p == 'fn':
                sig = firmas_fn.get((fn_nombre, i))
                if sig is not None:
                    p.attrs['firma_fn'] = _firma_concreta(sig)
                    tipo_p = sig
            elif _es_tipo_fn(tipo_p):
                p.attrs['firma_fn'] = _firma_concreta(tipo_p)
            try:
                amb.declara(p.attrs['nombre'], tipo_p)
            except ErrorTipos as e:
                if e.linea is None:
                    e.ubicar(p)
                raise
        ret = d.attrs['ret']
        _asegura_tipo(ret, d)
        cuerpo = d.attrs['cuerpo']
        RETORNO_ACTUAL.append(ret)
        try:
            if cuerpo.kind == 'bloque':
                termina = comprueba_bloque(cuerpo, amb, ret)
            else:
                t_expr = comprueba_expr(cuerpo, amb, ret)
                termina = _compatible(ret, t_expr) if ret is not None else True
        finally:
            RETORNO_ACTUAL.pop()
        if ret not in (None, 'void') and not termina and cuerpo.kind == 'bloque':
            raise ErrorTipos('%s declara -> %s pero puede no retornar' % (
                d.attrs['nombre'], _nombre_tipo(ret)), nodo=d)
    decls = [d for d in ast.attrs['decls']
             if not (d.kind == 'fn' and d.attrs.get('genericos'))
             and not (d.kind == 'struct' and d.attrs.get('genericos'))
             and not (d.kind == 'enum' and d.attrs.get('genericos'))]
    for d in decls:
        if d.kind == 'impl':
            d.attrs['metodos'] = [m for m in d.attrs['metodos'] if not m.attrs.get('genericos')]
    decls.extend(_SPECS)
    for d in decls:
        _asegura_tipos_ast(d)
    for d in _STRUCT_SPECS:
        _asegura_tipos_ast(d)
    for d in _ENUM_SPECS:
        _asegura_tipos_ast(d)
    _valida_recursividad_structs()
    decls.extend(_STRUCT_SPECS)
    decls.extend(_ENUM_SPECS)
    ast.attrs['decls'] = decls
    return FUNCIONES


PROGRAMA_OK = '''
module demo;
fn suma(a: i32, b: i32) -> i32 = a + b
fn main() -> i32 {
    mut total = 0;
    for i in 0..10 {
        total += suma(i, 2);
    }
    return total;
}
'''

PROGRAMA_MAL = '''
module demo;
fn main() -> i32 {
    let x = 1;
    let s = "hola" + 2;
    return s;
}
'''

if __name__ == '__main__':
    if len(sys.argv) > 1:
        texto = open(sys.argv[1], encoding='utf-8').read()
        bonito = True
    else:
        texto = PROGRAMA_OK
        bonito = False
    ast = parsear(texto)
    try:
        firmas = analiza(ast)
        print('TIPOS OK')
        for nombre, (ret, params) in firmas.items():
            print('  fn %s(%s) -> %s' % (nombre, ', '.join(params), ret or 'void'))
    except ErrorTipos as e:
        print('ERROR DE TIPOS:', e)
        raise SystemExit(1)
    if not bonito:
        print()
        print('--- ahora el programa MALO (debe fallar) ---')
        try:
            analiza(parsear(PROGRAMA_MAL))
            print('NO FALLO: eso seria un bug')
            raise SystemExit(2)
        except ErrorTipos as e:
            print('ERROR DE TIPOS (correcto):', e)
