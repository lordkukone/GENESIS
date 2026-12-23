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
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'parser'))
from gen_parser import parsear  # noqa: E402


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
PLANTILLAS = {}
_ESPECIALIZACIONES = {}
_SPECS = []
_NOMBRES_FN = set()
_GEN_MAP = {}
RETORNO_ACTUAL = []


def _es_option(t):
    return isinstance(t, tuple) and len(t) == 2 and t[0] == 'option'


def _es_result(t):
    return isinstance(t, tuple) and len(t) == 3 and t[0] == 'result'


def _es_tipo_fn(t):
    return t == 'fn' or (isinstance(t, tuple) and len(t) == 3 and t[0] == 'fn')


def _nombre_tipo(t):
    if isinstance(t, tuple) and len(t) == 3 and t[0] == 'fn':
        return 'fn(%s) -> %s' % (', '.join(_nombre_tipo(p) for p in t[2]), _nombre_tipo(t[1]))
    if _es_option(t):
        return 'Option<%s>' % _nombre_tipo(t[1])
    if _es_result(t):
        return 'Result<%s, %s>' % (_nombre_tipo(t[1]), _nombre_tipo(t[2]))
    return str(t)


def normaliza_tipo(t, nodo=None):
    """Convierte las anotaciones del parser a tipos canonicos.

    Option<T> -> ('option', T) y Result<T, E> -> ('result', T, E).
    Los tipos fn se mantienen como tuplas ('fn', ret, params).
    """
    if t is None:
        return None
    if isinstance(t, str):
        return t
    if isinstance(t, tuple):
        if len(t) == 3 and t[0] == 'fn':
            return ('fn', normaliza_tipo(t[1], nodo),
                    tuple(normaliza_tipo(p, nodo) for p in t[2]))
        if _es_option(t):
            interno = normaliza_tipo(t[1], nodo)
            _valida_payload_op(tipo='Option', interno=interno, nodo=nodo)
            return ('option', interno)
        if _es_result(t):
            ok_t = normaliza_tipo(t[1], nodo)
            err_t = normaliza_tipo(t[2], nodo)
            _valida_payload_op('Result', ok_t, nodo)
            _valida_payload_op('Result', err_t, nodo)
            return ('result', ok_t, err_t)
        return t
    if isinstance(t, dict):
        if 'base' in t:
            base = t['base']
            args = t.get('generico') or []
            if base == 'Option':
                if len(args) != 1:
                    raise ErrorTipos('Option necesita 1 argumento de tipo', nodo=nodo)
                interno = normaliza_tipo(args[0], nodo)
                _valida_payload_op('Option', interno, nodo)
                return ('option', interno)
            if base == 'Result':
                if len(args) != 2:
                    raise ErrorTipos('Result necesita 2 argumentos de tipo (Ok, Err)', nodo=nodo)
                ok_t = normaliza_tipo(args[0], nodo)
                err_t = normaliza_tipo(args[1], nodo)
                _valida_payload_op('Result', ok_t, nodo)
                _valida_payload_op('Result', err_t, nodo)
                return ('result', ok_t, err_t)
            return {'base': base, 'generico': [normaliza_tipo(a, nodo) for a in args]}
        if 'array' in t:
            return {'array': normaliza_tipo(t['array'], nodo), 'n': t.get('n')}
        return {k: normaliza_tipo(v, nodo) for k, v in t.items()}
    if isinstance(t, list):
        return [normaliza_tipo(x, nodo) for x in t]
    return t


def _valida_payload_op(tipo, interno, nodo=None):
    if interno == 'void' or _es_tipo_fn(interno) or interno == 'fn':
        raise ErrorTipos('%s no admite %s como tipo interno' % (
            tipo, _nombre_tipo(interno) if interno != 'fn' else 'fn'), nodo=nodo)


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
            else:
                _sustituir_en_ast(v, mapa)
    elif isinstance(nodo, (list, tuple)):
        for v in nodo:
            _sustituir_en_ast(v, mapa)


def _mangle_tipo(t):
    txt = t if isinstance(t, str) else _nombre_tipo(t)
    return re.sub(r'[^A-Za-z0-9]+', '_', txt).strip('_') or 't'


def _componente_ir(t):
    if isinstance(t, str):
        return re.sub(r'[^A-Za-z0-9_]', '_', t).strip('_') or 't'
    return nombre_ir_tipo(t)


def nombre_ir_tipo(t):
    """Nombre valido y determinista de un tipo en la IR (Option__i32, ...)."""
    t = normaliza_tipo(t)
    if _es_option(t):
        return 'Option__' + _componente_ir(t[1])
    if _es_result(t):
        return 'Result__' + _componente_ir(t[1]) + '__' + _componente_ir(t[2])
    if isinstance(t, tuple) and len(t) == 3 and t[0] == 'fn':
        return 'fn'
    if isinstance(t, str):
        return t
    return _mangle_tipo(t)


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


I32_MIN = -2147483648
I32_MAX = 2147483647


def _cabe_i32(v):
    return I32_MIN <= v <= I32_MAX


def _div_entera(a, b):
    """Division entera truncada hacia cero, como C y LLVM sdiv."""
    q = abs(a) // abs(b)
    return -q if (a < 0) != (b < 0) else q


def _eval_constante_i32(n):
    """Evalua una expresion i32 constante sin depender de variables.

    Devuelve (valor, error): valor es None si la expresion no es constante;
    error es None o (mensaje, nodo) si es constante y tiene una operacion
    invalida (division/resto por cero, desbordamiento i32).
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
        if op not in ('+', '-', '*', '/', '%'):
            return None, None
        va, ea = _eval_constante_i32(n.attrs['izq'])
        vb, eb = _eval_constante_i32(n.attrs['der'])
        if ea:
            return None, ea
        if eb:
            return None, eb
        if op in ('/', '%') and vb == 0:
            return None, ('division por cero' if op == '/' else 'modulo por cero', n)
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


def _comprueba_expr(n, amb, esperado=None):
    k = n.kind
    if k == 'constructor':
        return n.attrs['tipo']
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
        if fn.kind == 'campo':
            ret = comprueba_expr(fn, amb)
            for a in n.attrs['args']:
                comprueba_expr(a, amb)
            n.attrs['tipo_ret'] = ret or 'void'
            return ret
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
            arg_tipos = [comprueba_expr(a, amb) for a in args]
            if len(args) != len(plantilla.attrs['params']):
                raise ErrorTipos('%s espera %d argumentos, le das %d' % (
                    nombre, len(plantilla.attrs['params']), len(args)))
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
                args = n.attrs['args']
                if len(args) != len(params_fn):
                    raise ErrorTipos('%s espera %d argumentos, le das %d' % (nombre, len(params_fn), len(args)))
                for i, a in enumerate(args):
                    esp_param = params_fn[i]
                    ta = comprueba_expr(a, amb, esp_param)
                    if _es_tipo_fn(esp_param):
                        if esp_param == 'fn':
                            if not _es_tipo_fn(ta):
                                raise ErrorTipos('%s arg %d: esperaba fn, das %s' % (nombre, i + 1, _nombre_tipo(ta)))
                        elif ta != esp_param:
                            raise ErrorTipos('%s arg %d: esperaba %s, das %s' % (nombre, i + 1, _nombre_tipo(esp_param), _nombre_tipo(ta)))
                    elif ta != esp_param:
                        raise ErrorTipos('%s arg %d: esperaba %s, das %s' % (nombre, i + 1, _nombre_tipo(esp_param), _nombre_tipo(ta)))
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
        args = n.attrs['args']
        if len(args) != len(params):
            raise ErrorTipos('%s espera %d argumentos, le das %d' % (nombre, len(params), len(args)))
        enlaces = {}
        for i, a in enumerate(args):
            esp_param = params[i]
            if _es_tipo_fn(esp_param):
                ta = comprueba_expr(a, amb)
                if esp_param == 'fn':
                    if not _es_tipo_fn(ta):
                        raise ErrorTipos('%s arg %d: esperaba fn, das %s' % (nombre, i + 1, _nombre_tipo(ta)))
                elif ta != esp_param:
                    raise ErrorTipos('%s arg %d: esperaba %s, das %s' % (nombre, i + 1, _nombre_tipo(esp_param), _nombre_tipo(ta)))
                continue
            esp_concreto = None if (isinstance(esp_param, str) and esp_param.startswith('$')) else esp_param
            ta = comprueba_expr(a, amb, esp_concreto)
            if isinstance(esp_param, str) and esp_param.startswith('$'):
                if esp_param in enlaces and enlaces[esp_param] != ta:
                    raise ErrorTipos('%s: el generico %s no cuadra (%s vs %s)' % (nombre, esp_param, _nombre_tipo(enlaces[esp_param]), _nombre_tipo(ta)))
                enlaces[esp_param] = ta
            elif ta != esp_param:
                raise ErrorTipos('%s arg %d: esperaba %s, das %s' % (nombre, i + 1, _nombre_tipo(esp_param), _nombre_tipo(ta)))
        if isinstance(ret, str) and ret.startswith('$'):
            ret_final = enlaces.get(ret, 'i32')
        else:
            ret_final = ret or 'void'
        n.attrs['tipo_ret'] = ret_final
        return ret_final
    if k == 'structlit':
        tipo = n.attrs['tipo'].attrs['nombre']
        if tipo not in ESTRUCTURAS:
            raise ErrorTipos('struct desconocido: ' + tipo)
        definidos = ESTRUCTURAS[tipo]
        for cn, ce in n.attrs['campos']:
            if cn not in definidos:
                raise ErrorTipos('%s no tiene el campo %s' % (tipo, cn))
            tc = comprueba_expr(ce, amb, definidos[cn])
            if tc != definidos[cn]:
                raise ErrorTipos('%s.%s es %s, das %s' % (tipo, cn, _nombre_tipo(definidos[cn]), _nombre_tipo(tc)))
        for cn in definidos:
            if cn not in [c for c, _ in n.attrs['campos']]:
                raise ErrorTipos('falta el campo %s en %s' % (cn, tipo))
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
        return destino
    if k == 'campo':
        tb = comprueba_expr(n.attrs['base'], amb)
        nombre = n.attrs['nombre']
        if _es_option(tb) or _es_result(tb):
            raise ErrorTipos('acceso a campo o metodo de %s no soportado' % _nombre_tipo(tb), nodo=n)
        if not isinstance(tb, str):
            raise ErrorTipos('acceso a campo de algo que no es struct: %s' % _nombre_tipo(tb), nodo=n)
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


def _comprueba_sentencia(s, amb, tipo_ret, en_bucle=False):
    k = s.kind
    if k == 'let':
        anot = s.attrs.get('tipo')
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
        if target.kind != 'id':
            raise ErrorTipos('solo se puede asignar a variables')
        nombre = target.attrs['nombre']
        t = amb.busca(nombre)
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
        if _es_option(tv) or _es_result(tv):
            es_opt = _es_option(tv)
            vistos = set()
            hay_comodin = False
            todos_terminan = True
            for patron, cuerpo in s.attrs['brazos']:
                amb_arm = Ambito(amb)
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
        todos_terminan = True
        hay_default = False
        for patron, cuerpo in s.attrs['brazos']:
            if isinstance(patron, tuple):
                raise ErrorTipos('patron de variante no corresponde a %s' % _nombre_tipo(tv), nodo=s)
            if patron == '_':
                hay_default = True
            if cuerpo.kind == 'bloque':
                termina = comprueba_bloque(cuerpo, amb, tipo_ret, en_bucle)
            else:
                termina = comprueba_sentencia(cuerpo, amb, tipo_ret, en_bucle)
            if not termina:
                todos_terminan = False
        return todos_terminan and hay_default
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


def _comprueba_fn_especializada(d, params_conc, ret_conc):
    amb = Ambito()
    for p in d.attrs['params']:
        tipo_p = p.attrs['tipo']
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
                print('AVISO: %s declara -> %s pero puede no retornar' % (d.attrs['nombre'], _nombre_tipo(ret)))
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
    mapa = _GEN_MAP.get(nombre, {g: '$T%d' % i for i, g in enumerate(genericos)})
    enlaces = {}
    for i, (p, ta) in enumerate(zip(plantilla.attrs['params'], arg_tipos)):
        esperado = _sustituir_tipo(p.attrs['tipo'], mapa)
        _unifica_tipo(esperado, ta, enlaces, '%s arg %d' % (nombre, i + 1), nodo)
    for g in genericos:
        marca = mapa[g]
        if marca not in enlaces:
            raise ErrorTipos('%s: no se puede inferir el generico %s' % (nombre, g), nodo=nodo)
    claves = tuple(enlaces[mapa[g]] for g in genericos)
    clave = (nombre, claves)
    if clave in _ESPECIALIZACIONES:
        spec_name = _ESPECIALIZACIONES[clave]
        nodo.attrs['fn'].attrs['nombre'] = spec_name
        ret = FUNCIONES.get(spec_name, (None, []))[0]
        if ret is None:
            raise ErrorTipos('%s: retorno de especializacion recursiva sin tipo explicito' % spec_name, nodo=nodo)
        return spec_name, ret

    params_conc = []
    for p in plantilla.attrs['params']:
        pt = _sustituir_tipo(p.attrs['tipo'], mapa)
        params_conc.append(_sustituir_tipo(pt, enlaces))
    ret_t = plantilla.attrs['ret']
    if ret_t is None or ret_t == '$INF':
        ret_conc = None
    else:
        ret_conc = _sustituir_tipo(_sustituir_tipo(ret_t, mapa), enlaces)
    if isinstance(ret_conc, str) and ret_conc.startswith('$'):
        raise ErrorTipos('%s: no se puede inferir el retorno generico %s' % (nombre, ret_conc), nodo=nodo)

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
    mapa_real = {g: enlaces[mapa[g]] for g in genericos}
    _sustituir_en_ast(spec, mapa_real)
    spec.attrs['nombre'] = spec_name
    spec.attrs['genericos'] = []
    for p, pt in zip(spec.attrs['params'], params_conc):
        p.attrs['tipo'] = pt
    spec.attrs['ret'] = ret_conc
    _SPECS.append(spec)

    ret_final = _comprueba_fn_especializada(spec, params_conc, ret_conc)
    FUNCIONES[spec_name] = (ret_final, params_conc)
    nodo.attrs['fn'].attrs['nombre'] = spec_name
    return spec_name, ret_final


def analiza(ast):
    # 0) estado limpio en cada compilacion + funciones nativas y structs
    FUNCIONES.clear()
    ESTRUCTURAS.clear()
    PLANTILLAS.clear()
    _ESPECIALIZACIONES.clear()
    _SPECS.clear()
    _NOMBRES_FN.clear()
    _GEN_MAP.clear()
    FUNCIONES['println'] = ('void', ['str'])
    FUNCIONES['lee'] = ('i32', [])
    FUNCIONES['argv'] = ('i32', ['i32'])
    for d in ast.attrs['decls']:
        if d.kind == 'impl':
            for m in d.attrs['metodos']:
                if m.attrs.get('genericos'):
                    raise ErrorTipos('%s: metodo generico no soportado aun' % m.attrs['nombre'], nodo=m)
                for p in m.attrs['params']:
                    if p.attrs['nombre'] == 'self' and not p.attrs['tipo']:
                        p.attrs['tipo'] = d.attrs['tipo']
    _normaliza_tipos_ast(ast)
    for d in ast.attrs['decls']:
        if d.kind == 'struct':
            ESTRUCTURAS[d.attrs['nombre']] = {c: t for c, t in d.attrs['campos']}
        if d.kind == 'fn':
            _NOMBRES_FN.add(d.attrs['nombre'])
            if d.attrs.get('genericos'):
                PLANTILLAS[d.attrs['nombre']] = d
                _GEN_MAP[d.attrs['nombre']] = {g: '$T%d' % i for i, g in enumerate(d.attrs['genericos'])}
        if d.kind == 'impl':
            for m in d.attrs['metodos']:
                _NOMBRES_FN.add(d.attrs['tipo'] + '_' + m.attrs['nombre'])
    # 1) recoger firmas (genericos -> marcadores $T0, $T1...)
    firmas = []
    for d in ast.attrs['decls']:
        if d.kind == 'fn':
            firmas.append(d)
        elif d.kind == 'impl':
            firmas.extend(d.attrs['metodos'])
    for d in firmas:
            gen = d.attrs.get('genericos') or []
            mapa = {g: '$T%d' % i for i, g in enumerate(gen)}
            params = [_sustituir_tipo(p.attrs['tipo'], mapa) for p in d.attrs['params']]
            ret = d.attrs['ret']
            if _es_tipo_fn(ret) or ret == 'fn':
                raise ErrorTipos('%s: retorno de tipo fn no soportado' % d.attrs['nombre'], nodo=d)
            if ret is None and d.attrs['cuerpo'] is not None and d.attrs['cuerpo'].kind != 'bloque':
                ret = '$INF'
            elif ret is not None:
                ret = _sustituir_tipo(ret, mapa)
            FUNCIONES[d.attrs['nombre']] = (ret, params)
    for d in ast.attrs['decls']:
        if d.kind == 'impl':
            for m in d.attrs['metodos']:
                viejo = m.attrs['nombre']
                firma = FUNCIONES.get(viejo)
                if firma:
                    nuevo = d.attrs['tipo'] + '_' + viejo
                    FUNCIONES[nuevo] = firma
                    _NOMBRES_FN.add(nuevo)
                    m.attrs['nombre'] = nuevo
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
    todas = []
    for d in ast.attrs['decls']:
        if d.kind == 'fn':
            todas.append(d)
        elif d.kind == 'impl':
            todas.extend(d.attrs['metodos'])
    for d in todas:
        if d.kind == 'fn' and d.attrs.get('genericos'):
            continue
        amb = Ambito()
        fn_nombre = d.attrs['nombre']
        for i, p in enumerate(d.attrs['params']):
            tipo_p = p.attrs['tipo']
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
        if ret and not termina and cuerpo.kind == 'bloque':
            print('AVISO: %s declara -> %s pero puede no retornar' % (d.attrs['nombre'], _nombre_tipo(ret)))
    decls = [d for d in ast.attrs['decls']
             if not (d.kind == 'fn' and d.attrs.get('genericos'))]
    decls.extend(_SPECS)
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
