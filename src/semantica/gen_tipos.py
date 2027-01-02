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
from gen_parser import Nodo, parsear, nombres_patron  # noqa: E402
from gen_tipos_ir import (  # noqa: E402
    I32_MIN, I32_MAX, TIPOS_ESCALARES as _TIPOS_ESCALARES,
    cabe_i32 as _cabe_i32, div_entera as _div_entera,
    desplazamiento_valido as _desplazamiento_valido,
    valor_desplazamiento as _valor_desplazamiento,
    clave_tipo as _clave_tipo, componente_ir as componente_ir_comun, es_array as _es_array,
    es_option as _es_option, es_result as _es_result, es_tupla,
    es_struct_generico as _es_struct_generico, es_tipo_fn as _es_tipo_fn,
    es_ref as _es_ref,
    info_array_ir, mangle_tipo as _mangle_tipo, nombre_array_ir,
    nombre_ir_tipo as nombre_ir_tipo_comun, nombre_tipo as _nombre_tipo,
    normaliza_tipo as normaliza_tipo_comun, valida_payload_op)
from gen_stdlib_rt import (  # noqa: E402
    RT_FIRMAS, RT_FIRMAS_PRUEBAS, BUF_METODOS, BUF_CONSTRUCTORES, VEC_METODOS,
    ELEM_SFX)
from gen_enlace import enlaza_modulos  # noqa: E402


def _codigo_error_semantico(mensaje):
    m = mensaje.lower()
    if 'no declarado' in m or 'no se conoce' in m:
        return 'SEM001'
    if 'ya declarado' in m or 'duplicado' in m:
        return 'SEM002'
    if ('inmutable' in m or 'mutable' in m or 'reasignar' in m
            or 'capturada' in m or 'prestamo' in m or 'préstamo' in m
            or 'prestada' in m or 'prestado' in m or 'prestar' in m
            or 'referencia' in m or 'lifetime' in m):
        return 'SEM003'
    if 'match' in m or 'patron' in m or 'patrón' in m:
        return 'SEM004'
    if ('return' in m or 'break' in m or 'continue' in m
            or 'bucle' in m):
        return 'SEM005'
    if ('condicion' in m or 'condición' in m or 'assert' in m
            or 'panic' in m):
        return 'SEM006'
    if ('esperaba' in m or 'recibe' in m or 'espera ' in m or ' das ' in m
            or 'tipo' in m or 'firma' in m or 'incompatible' in m
            or 'concreto' in m or 'generico' in m or 'genérico' in m
            or 'option' in m or 'result' in m or 'enum' in m
            or 'struct' in m or 'campo' in m or 'indice' in m
            or 'índice' in m or 'array' in m or 'arg ' in m
            or 'coincide' in m or 'no tiene el metodo' in m
            or 'no tiene el método' in m or 'no corresponde' in m):
        return 'SEM007'
    return 'SEM001'


class ErrorTipos(Exception):
    fase = 'semantica'

    def __init__(self, mensaje, nodo=None, codigo=None):
        self.mensaje = mensaje
        self.codigo = codigo or _codigo_error_semantico(mensaje)
        self.linea = None
        self.columna = None
        if nodo is not None and hasattr(nodo, 'span'):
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

    def to_dict(self):
        return {'fase': self.fase, 'codigo': self.codigo, 'mensaje': self.mensaje,
                'linea': self.linea, 'columna': self.columna, 'ruta': ''}


class Ambito:
    def __init__(self, padre=None):
        self.padre = padre
        self.vars = {}
        self.mutables = set()
        self.decl_nodos = {}
        self.referencias = {}
        self.indirectas = set()
        self.prestamos = []
        self.prestamos_closure = []
        self.movidos = set()
        self.closure_vars = set()
        self.limite_lambda = padre.limite_lambda if padre else None

    def declara(self, nombre, tipo, mutable=False, nodo=None):
        if nombre in self.vars:
            raise ErrorTipos('ya declarado: %s' % nombre)
        self.vars[nombre] = tipo
        self.decl_nodos[nombre] = nodo
        if mutable:
            self.mutables.add(nombre)

    def resuelve(self, nombre):
        a = self
        while a:
            if nombre in a.vars:
                return a, a.vars[nombre], a.referencias.get(nombre)
            a = a.padre
        raise ErrorTipos('no declarado: %s' % nombre)

    def busca(self, nombre):
        return self.resuelve(nombre)[1]

    def es_ref_indirecta(self, nombre):
        a = self
        while a:
            if nombre in a.vars:
                return nombre in a.indirectas
            a = a.padre
        return False

    def es_mutable(self, nombre):
        a = self
        while a:
            if nombre in a.vars:
                return nombre in a.mutables
            a = a.padre
        raise ErrorTipos('no declarado: %s' % nombre)

    def declara_prestamo(self, nombre, tipo, amb_destino, nombre_destino,
                         mutable, proyeccion=()):
        if nombre in self.vars:
            raise ErrorTipos('ya declarado: %s' % nombre)
        self.vars[nombre] = tipo
        self.referencias[nombre] = (amb_destino, nombre_destino, mutable, proyeccion)
        self.prestamos.append((amb_destino, nombre_destino, mutable, nombre, proyeccion))

    def prestamos_activos(self, amb_destino, nombre_destino, ignorar=None,
                          incluir_closure=True):
        activos = []
        a = self
        while a:
            listas = (a.prestamos, a.prestamos_closure) if incluir_closure else (a.prestamos,)
            for lista in listas:
                for amb_d, nom_d, mutable, nom_ref, proyeccion in lista:
                    if (amb_d is amb_destino and nom_d == nombre_destino
                            and nom_ref != ignorar
                            and nom_ref != nombre_destino):
                        activos.append((mutable, nom_ref, proyeccion))
            a = a.padre
        return activos

    def registra_ref_param(self, nombre, mutable):
        """Marca un parametro &T/&mut T como prestamo vivo del propio ambito."""
        self.referencias[nombre] = (self, nombre, mutable, ())
        self.prestamos.append((self, nombre, mutable, nombre, ()))

    def comprueba_sin_sombra_prestada(self, nombre):
        if nombre in self.vars:
            return
        a = self
        while a:
            for _amb_d, nom_d, _mutable, _nom_ref, _proy in a.prestamos:
                if nom_d == nombre:
                    raise ErrorTipos(
                        'no se puede ocultar una variable prestada: %s' % nombre)
            a = a.padre

    # ---- move semantics: variables movidas (afines) ----
    def marca_movido(self, nombre):
        a = self
        while a:
            if nombre in a.vars:
                a.movidos.add(nombre)
                return
            a = a.padre

    def esta_movido(self, nombre):
        a = self
        while a:
            if nombre in a.vars:
                return nombre in a.movidos
            a = a.padre
        return False

    def desmarca_movido(self, nombre):
        a = self
        while a:
            if nombre in a.vars:
                a.movidos.discard(nombre)
                return
            a = a.padre

    def marca_closure(self, nombre):
        a = self
        while a:
            if nombre in a.vars:
                a.closure_vars.add(nombre)
                return
            a = a.padre

    def borra_closure(self, nombre):
        a = self
        while a:
            if nombre in a.vars:
                a.closure_vars.discard(nombre)
                return
            a = a.padre

    def es_closure(self, nombre):
        a = self
        while a:
            if nombre in a.vars:
                return nombre in a.closure_vars
            a = a.padre
        return False


FUNCIONES = {}
CONSTANTES = {}
_PRESTAMOS_CAPTURA = {}
_PRESTAMOS_CAMPO = {}
MATH_FN = {
    'abs': [(('i32',), 'i32', '__rt_math_abs_i32'),
            (('f32',), 'f32', '__rt_math_abs_f32'),
            (('f64',), 'f64', '__rt_math_abs_f64')],
    'min': [(('i32', 'i32'), 'i32', '__rt_math_min_i32'),
            (('f32', 'f32'), 'f32', '__rt_math_min_f32'),
            (('f64', 'f64'), 'f64', '__rt_math_min_f64')],
    'max': [(('i32', 'i32'), 'i32', '__rt_math_max_i32'),
            (('f32', 'f32'), 'f32', '__rt_math_max_f32'),
            (('f64', 'f64'), 'f64', '__rt_math_max_f64')],
    'clamp': [(('i32', 'i32', 'i32'), 'i32', '__rt_math_clamp_i32'),
              (('f32', 'f32', 'f32'), 'f32', '__rt_math_clamp_f32'),
              (('f64', 'f64', 'f64'), 'f64', '__rt_math_clamp_f64')],
    'sqrt': [(('f32',), 'f32', '__rt_math_sqrt_f32'),
             (('f64',), 'f64', '__rt_math_sqrt_f64')],
    'floor': [(('f32',), 'f32', '__rt_math_floor_f32'),
              (('f64',), 'f64', '__rt_math_floor_f64')],
    'ceil': [(('f32',), 'f32', '__rt_math_ceil_f32'),
             (('f64',), 'f64', '__rt_math_ceil_f64')],
    'pow': [(('f32', 'f32'), 'f32', '__rt_math_pow_f32'),
            (('f64', 'f64'), 'f64', '__rt_math_pow_f64')],
}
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
_ESPECIALIZACIONES_ARRAY = {}
_PLANTILLAS_ARRAY = {}
_SPECS = []
_NOMBRES_FN = set()
RETORNO_ACTUAL = []
ORIGEN_REF_ACTUAL = []
ORIGEN_REF_FN = {}
PRESTAMO_CAMPO = {}
_METODOS_MUTANTES = frozenset((
    'push_str', 'append', 'agregar', 'push', 'push_char', 'clear', 'limpiar',
    'set_str', 'poner', 'asignar', 'set', 'pop', 'sacar', 'enviar', 'sumar',
    'guardar', 'liberar', 'libre', 'free'))
_METODOS_CONSUMEN = frozenset(('liberar', 'libre', 'free'))
RETORNO_INFERIDO = []
_LAMBDAS = []
_LAMBDA_N = [0]


def _raiz_expr(expr):
    while isinstance(expr, Nodo) and expr.kind in ('campo', 'index'):
        expr = expr.attrs['base']
    return expr if isinstance(expr, Nodo) and expr.kind == 'id' else None


def _es_cierre_expr(expr, amb, tipo=None):
    """True si la expresion es una closure con captura o un campo/elemento fn Move."""
    if not isinstance(expr, Nodo):
        return False
    if expr.kind == 'lambda':
        return bool(expr.attrs.get('capturas'))
    if expr.kind == 'id':
        nombre = expr.attrs.get('nombre')
        try:
            amb_d, _tp, rf = amb.resuelve(nombre)
        except ErrorTipos:
            return False
        if rf is not None:
            return False
        return amb_d.es_closure(nombre)
    if expr.kind == 'llamada':
        tp = tipo if tipo is not None else expr.attrs.get('tipo_ret')
        return _es_tipo_fn(tp)
    if expr.kind in ('campo', 'index'):
        if tipo is not None and not (_es_tipo_move(tipo) or _es_tipo_fn(tipo)):
            return False
        raiz = _raiz_expr(expr)
        if raiz is None:
            return _es_cierre_expr(expr.attrs.get('base'), amb, tipo)
        nombre = raiz.attrs.get('nombre')
        try:
            amb_d, tp, rf = amb.resuelve(nombre)
        except ErrorTipos:
            return False
        return rf is None and (amb_d.es_closure(nombre) or _tipo_contiene_fn(tp))
    return False


def _marca_movida_expr(expr, tipo, amb):
    """Marca la variable de origen como movida si el valor es afin y se transfiere.

    Las closures con entorno capturado son Move aunque su tipo de firma sea fn.
    No se puede mover una variable con un prestamo activo (&T o &mut T).
    """
    if not (_es_tipo_move(tipo) or _es_cierre_expr(expr, amb, tipo)):
        return
    raiz = _raiz_expr(expr)
    if raiz is not None:
        nombre = raiz.attrs['nombre']
        try:
            amb_d, _tp, rf = amb.resuelve(nombre)
        except ErrorTipos:
            amb_d, rf = None, None
        if amb_d is not None and rf is None:
            if amb.prestamos_activos(amb_d, nombre):
                raise ErrorTipos('no se puede mover una variable prestada: %s' % nombre, nodo=expr)
        amb.marca_movido(nombre)


def _marca_closure_param_fn(amb, nombre, tipo, tipo_decl):
    """Marca un parametro fn (no referencia) como Move en el cuerpo."""
    if _es_tipo_fn(tipo) and not _es_ref(tipo_decl):
        amb.marca_closure(nombre)


def _marca_consumido_expr(expr, amb, nodo=None):
    """Marca la variable raiz como consumida por liberar/free."""
    raiz = _raiz_expr(expr)
    if raiz is not None:
        nombre = raiz.attrs['nombre']
        _ad, _tp, _rf = amb.resuelve(nombre)
        if _rf is not None:
            raise ErrorTipos('no se puede liberar a traves de un prestamo: %s' % nombre,
                             nodo=nodo)
        amb.marca_movido(nombre)


def _marcadores(genericos):
    """Mapa generico -> marcador interno para unificar tipos de plantillas."""
    return {g: '$T%d' % i for i, g in enumerate(genericos or [])}


def _plantilla_tupla(n):
    nombre = '__tupla%d' % n
    gen = ['T%d' % i for i in range(n)]
    campos = [('_%d' % i, 'T%d' % i) for i in range(n)]
    return Nodo(
        'struct',
        span={'linea': 1, 'columna': 1, 'linea_fin': 1, 'columna_fin': 1},
        nombre=nombre, genericos=gen, campos=campos)


def _registra_plantillas_tupla():
    """Plantillas internas __tuplaN<T0..Tn> con campos _0.._n."""
    for n in range(1, 17):
        STRUCT_PLANTILLAS['__tupla%d' % n] = _plantilla_tupla(n)


def _plantilla_builtin(nombre, genericos, campos):
    nodo = Nodo(
        'struct',
        span={'linea': 1, 'columna': 1, 'linea_fin': 1, 'columna_fin': 1},
        nombre=nombre, genericos=list(genericos), campos=list(campos))
    nodo.attrs['builtin_stdlib'] = True
    return nodo


def _registra_builtins_stdlib(pruebas_internas=False):
    """Tipos integrados String, Buffer y Vec<T> y runtime __rt_*."""
    for nombre in ('String', 'Buffer'):
        ESTRUCTURAS[nombre] = {'_ptr': 'str'}
        _TIPOS_STRUCT[nombre] = nombre
        _NODOS_STRUCT[nombre] = _plantilla_builtin(nombre, [], [('_ptr', 'str')])
    STRUCT_PLANTILLAS['Vec'] = _plantilla_builtin(
        'Vec', ['T'], [('_ptr', 'str')])
    STRUCT_PLANTILLAS['Canal'] = _plantilla_builtin(
        'Canal', ['T'], [('_ptr', 'str')])
    STRUCT_PLANTILLAS['Atomico'] = _plantilla_builtin(
        'Atomico', ['T'], [('_ptr', 'str')])
    STRUCT_PLANTILLAS['Mutex'] = _plantilla_builtin(
        'Mutex', ['T'], [('_ptr', 'str')])
    STRUCT_PLANTILLAS['Mapa'] = _plantilla_builtin(
        'Mapa', ['K', 'V'], [('_ptr', 'str')])
    for nombre, (ret, params) in RT_FIRMAS.items():
        FUNCIONES[nombre] = (ret, list(params))
    if pruebas_internas:
        for nombre, (ret, params) in RT_FIRMAS_PRUEBAS.items():
            FUNCIONES[nombre] = (ret, list(params))
    for base in ('String', 'Buffer'):
        for alias, (_canon, ret, args) in BUF_METODOS.items():
            ret_real = base if ret == 'B' else ret
            FUNCIONES[base + '_' + alias] = (ret_real, [base] + list(args))


def _es_buf_builtin(tb):
    return (isinstance(tb, str) and tb in ('String', 'Buffer')
            and tb in ESTRUCTURAS and set(ESTRUCTURAS[tb]) == {'_ptr'})


def _es_vec_builtin(tb):
    return (_es_struct_generico(tb) and tb[1] == 'Vec' and len(tb[2]) == 1
            and 'Vec' in STRUCT_PLANTILLAS
            and STRUCT_PLANTILLAS['Vec'].attrs.get('builtin_stdlib'))


def _es_canal_builtin(tb):
    return (_es_struct_generico(tb) and tb[1] == 'Canal' and len(tb[2]) == 1
            and 'Canal' in STRUCT_PLANTILLAS
            and STRUCT_PLANTILLAS['Canal'].attrs.get('builtin_stdlib'))


def _es_atomico_builtin(tb):
    return (_es_struct_generico(tb) and tb[1] == 'Atomico' and len(tb[2]) == 1
            and 'Atomico' in STRUCT_PLANTILLAS
            and STRUCT_PLANTILLAS['Atomico'].attrs.get('builtin_stdlib'))


def _es_mutex_builtin(tb):
    return (_es_struct_generico(tb) and tb[1] == 'Mutex' and len(tb[2]) == 1
            and 'Mutex' in STRUCT_PLANTILLAS
            and STRUCT_PLANTILLAS['Mutex'].attrs.get('builtin_stdlib'))


def _es_mapa_builtin(tb):
    return (_es_struct_generico(tb) and tb[1] == 'Mapa' and len(tb[2]) == 2
            and 'Mapa' in STRUCT_PLANTILLAS
            and STRUCT_PLANTILLAS['Mapa'].attrs.get('builtin_stdlib'))


_MAPA_TIPOS = ('i32', 'str')


def _comprueba_ctor_mutex(n, amb, fn):
    targs = fn.attrs.get('tipo_args') or []
    if len(targs) != 1:
        raise ErrorTipos('Mutex necesita 1 argumento de tipo', nodo=n)
    elem = normaliza_tipo(targs[0], nodo=n)
    if elem != 'i32':
        raise ErrorTipos('Mutex<%s>: solo Mutex<i32> soportado por ahora' %
                         _nombre_tipo(elem), nodo=n)
    tipo = ('struct', 'Mutex', (elem,))
    _instancia_struct(tipo, n)
    variante = fn.attrs.get('variante')
    if variante != 'nuevo':
        raise ErrorTipos('Mutex<i32> no tiene el constructor %s' % variante, nodo=n)
    args = n.attrs['args']
    if len(args) != 1:
        raise ErrorTipos('Mutex<i32>::nuevo espera 1 argumento, le das %d' % len(args), nodo=n)
    t = comprueba_expr(args[0], amb, elem)
    if not _compatible(elem, t):
        raise ErrorTipos('Mutex<i32>::nuevo: esperaba i32, das %s' % _nombre_tipo(t), nodo=args[0])
    n.attrs['builtin_ctor'] = {'kind': 'mutex', 'metodo': 'nuevo',
                               'tipo': tipo, 'elem': elem}
    n.attrs['tipo_ret'] = tipo
    return tipo


def _comprueba_metodo_mutex(n, amb, tb, nombre_m):
    elem = tb[2][0]
    args = n.attrs['args']
    if nombre_m == 'guardar':
        if len(args) != 1:
            raise ErrorTipos('Mutex<%s>.guardar espera 1 argumento, le das %d' % (
                _nombre_tipo(elem), len(args)), nodo=n)
        t = comprueba_expr(args[0], amb, elem)
        if not _compatible(elem, t):
            raise ErrorTipos('Mutex<%s>.guardar: esperaba %s, das %s' % (
                _nombre_tipo(elem), _nombre_tipo(elem), _nombre_tipo(t)), nodo=args[0])
        n.attrs['builtin_metodo'] = {'kind': 'mutex', 'tipo': tb,
                                     'metodo': 'guardar', 'elem': elem}
        n.attrs['fn'].attrs['nombre'] = 'Mutex_guardar'
        n.attrs['tipo_ret'] = 'void'
        return 'void'
    if nombre_m == 'cargar':
        if args:
            raise ErrorTipos('Mutex<%s>.cargar no recibe argumentos' %
                             _nombre_tipo(elem), nodo=n)
        n.attrs['builtin_metodo'] = {'kind': 'mutex', 'tipo': tb,
                                     'metodo': 'cargar', 'elem': elem}
        n.attrs['fn'].attrs['nombre'] = 'Mutex_cargar'
        n.attrs['tipo_ret'] = elem
        return elem
    raise ErrorTipos('Mutex<%s> no tiene el metodo %s' % (
        _nombre_tipo(elem), nombre_m), nodo=n)


def _comprueba_ctor_mapa(n, amb, fn):
    targs = fn.attrs.get('tipo_args') or []
    if len(targs) not in (1, 2):
        raise ErrorTipos('Mapa necesita 1 o 2 argumentos de tipo (Mapa<T> = T->T, o Mapa<K, V>)', nodo=n)
    k_t = normaliza_tipo(targs[0], nodo=n)
    v_t = normaliza_tipo(targs[1], nodo=n) if len(targs) > 1 else k_t
    if k_t not in _MAPA_TIPOS:
        raise ErrorTipos('Mapa<%s, ...>: clave no soportada (i32 o str)' %
                         _nombre_tipo(k_t), nodo=n)
    if v_t not in _MAPA_TIPOS:
        raise ErrorTipos('Mapa<..., %s>: valor no soportado (i32 o str)' %
                         _nombre_tipo(v_t), nodo=n)
    tipo = ('struct', 'Mapa', (k_t, v_t))
    _instancia_struct(tipo, n)
    variante = fn.attrs.get('variante')
    if variante != 'nuevo':
        raise ErrorTipos('Mapa no tiene el constructor %s' % variante, nodo=n)
    if n.attrs['args']:
        raise ErrorTipos('Mapa::nuevo no recibe argumentos', nodo=n)
    n.attrs['builtin_ctor'] = {'kind': 'mapa', 'metodo': 'nuevo',
                               'tipo': tipo, 'elem': v_t, 'clave': k_t}
    n.attrs['tipo_ret'] = tipo
    return tipo


def _comprueba_metodo_mapa(n, amb, tb, nombre_m):
    k_t = tb[2][0]
    elem = tb[2][1]
    args = n.attrs['args']
    nom_p = _nombre_tipo(tb)
    if nombre_m in ('insertar', 'meter'):
        if len(args) != 2:
            raise ErrorTipos('%s.%s espera 2 argumentos, le das %d' % (
                nom_p, nombre_m, len(args)), nodo=n)
        tk = comprueba_expr(args[0], amb, k_t)
        if tk != k_t:
            raise ErrorTipos('%s.%s: la clave es %s, das %s' % (
                nom_p, nombre_m, _nombre_tipo(k_t), _nombre_tipo(tk)), nodo=args[0])
        tv = comprueba_expr(args[1], amb, elem)
        if not _compatible(elem, tv):
            raise ErrorTipos('%s.%s: esperaba %s, das %s' % (
                nom_p, nombre_m, _nombre_tipo(elem),
                _nombre_tipo(tv)), nodo=args[1])
        n.attrs['builtin_metodo'] = {'kind': 'mapa', 'tipo': tb,
                                     'metodo': 'insertar', 'elem': elem,
                                     'clave': k_t}
        n.attrs['fn'].attrs['nombre'] = 'Mapa_insertar'
        n.attrs['tipo_ret'] = 'void'
        return 'void'
    if nombre_m in ('obtener', 'quitar'):
        if len(args) != 1:
            raise ErrorTipos('%s.%s espera 1 argumento, le das %d' % (
                nom_p, nombre_m, len(args)), nodo=n)
        tk = comprueba_expr(args[0], amb, k_t)
        if tk != k_t:
            raise ErrorTipos('%s.%s: la clave es %s, das %s' % (
                nom_p, nombre_m, _nombre_tipo(k_t), _nombre_tipo(tk)), nodo=args[0])
        n.attrs['builtin_metodo'] = {'kind': 'mapa', 'tipo': tb,
                                     'metodo': nombre_m, 'elem': elem,
                                     'clave': k_t}
        n.attrs['fn'].attrs['nombre'] = 'Mapa_' + nombre_m
        n.attrs['tipo_ret'] = elem
        return elem
    if nombre_m == 'contiene':
        if len(args) != 1:
            raise ErrorTipos('%s.contiene espera 1 argumento, le das %d' % (
                nom_p, len(args)), nodo=n)
        tk = comprueba_expr(args[0], amb, k_t)
        if tk != k_t:
            raise ErrorTipos('%s.contiene: la clave es %s, das %s' % (
                nom_p, _nombre_tipo(k_t), _nombre_tipo(tk)), nodo=args[0])
        n.attrs['builtin_metodo'] = {'kind': 'mapa', 'tipo': tb,
                                     'metodo': 'contiene', 'elem': elem,
                                     'clave': k_t}
        n.attrs['fn'].attrs['nombre'] = 'Mapa_contiene'
        n.attrs['tipo_ret'] = 'bool'
        return 'bool'
    if nombre_m in ('len', 'longitud'):
        if args:
            raise ErrorTipos('%s.%s no recibe argumentos' % (nom_p, nombre_m), nodo=n)
        n.attrs['builtin_metodo'] = {'kind': 'mapa', 'tipo': tb,
                                     'metodo': 'len', 'elem': elem,
                                     'clave': k_t}
        n.attrs['fn'].attrs['nombre'] = 'Mapa_len'
        n.attrs['tipo_ret'] = 'i32'
        return 'i32'
    raise ErrorTipos('%s no tiene el metodo %s' % (nom_p, nombre_m), nodo=n)


def _tipo_contiene_fn(t):
    """True si el tipo es fn o un agregado que puede contener un fn/closure."""
    if _es_tipo_fn(t):
        return True
    if isinstance(t, dict):
        return 'array' in t and _tipo_contiene_fn(t['array'])
    if isinstance(t, str):
        if t in ESTRUCTURAS:
            return any(_tipo_contiene_fn(ct) for ct in ESTRUCTURAS[t].values())
        if t in ENUMS:
            return any(_tipo_contiene_fn(ct)
                       for vinfo in ENUMS[t]['variantes'].values()
                       for _cn, ct in vinfo['campos'])
        return False
    if not isinstance(t, tuple) or not t:
        return False
    if t[0] == 'fn':
        return True
    if t[0] == 'option':
        return _tipo_contiene_fn(t[1])
    if t[0] == 'result':
        return _tipo_contiene_fn(t[1]) or _tipo_contiene_fn(t[2])
    if t[0] == 'tuple':
        return any(_tipo_contiene_fn(x) for x in t[1])
    if t[0] != 'struct' or t[1] in ('Vec', 'Canal', 'Atomico', 'Mutex'):
        return False
    try:
        clave = _clave_estructura(t)
    except Exception:
        return False
    return clave in ESTRUCTURAS and any(
        _tipo_contiene_fn(ct) for ct in ESTRUCTURAS[clave].values())


def _es_tipo_move(t):
    """True si el tipo es 'Move' (no Copy): String, Vec, otros handles, structs con Move o fn."""
    if _es_tipo_fn(t):
        return False
    if _tipo_contiene_fn(t):
        return True
    if isinstance(t, str):
        if t in ('i32', 'f32', 'f64', 'bool', 'str', 'char', 'void'):
            return False
        if t in ('String', 'Buffer', '__tarea'):
            return True
        if t in ESTRUCTURAS:
            return any(_es_ref(ct) or _es_tipo_move(ct)
                       for ct in ESTRUCTURAS[t].values())
        if t in ENUMS:
            return any(_es_ref(ct) or _es_tipo_move(ct)
                       for vinfo in ENUMS[t]['variantes'].values()
                       for _cn, ct in vinfo['campos'])
        return False
    if isinstance(t, dict):
        if 'ref' in t:
            return False
        if 'array' in t:
            return _es_tipo_move(t['array'])
        if 'base' in t:
            return False
    if isinstance(t, tuple) and t:
        if t[0] == 'struct':
            if t[1] in ('Vec', 'Canal', 'Atomico', 'Mutex'):
                return True
            try:
                clave = _clave_estructura(t)
            except Exception:
                return False
            if clave in ESTRUCTURAS:
                return any(_es_ref(ct) or _es_tipo_move(ct)
                           for ct in ESTRUCTURAS[clave].values())
            return False
        if t[0] == 'option':
            return _es_tipo_move(t[1])
        if t[0] == 'result':
            return _es_tipo_move(t[1]) or _es_tipo_move(t[2])
        if t[0] == 'tuple':
            return any(_es_tipo_move(x) for x in t[1])
    return False


def _base_de_ref(n):
    """Variable base de una expresion de referencia: &v[0], &v.campo, v..."""
    k = n.kind
    if k == 'id':
        return n.attrs['nombre']
    if k in ('index', 'campo'):
        return _base_de_ref(n.attrs['base'])
    if k == 'ref':
        return _base_de_ref(n.attrs['valor'])
    return None


def _raiz_y_pasos_lvalue(n):
    """Devuelve (nodo_raiz_id, pasos) si n es una cadena de campos/indices
    sobre una variable; pasos en orden raiz -> hoja como (tipo, valor, nodo)."""
    pasos = []
    x = n
    while isinstance(x, Nodo) and x.kind in ('campo', 'index'):
        if x.kind == 'campo':
            pasos.append(('campo', x.attrs['nombre'], x))
        else:
            pasos.append(('indice', x.attrs['indice'], x))
        x = x.attrs['base']
    if not isinstance(x, Nodo) or x.kind != 'id':
        return None
    pasos.reverse()
    return x, pasos


def _proyeccion_lvalue(pasos):
    """Proyeccion comparable para conflictos: campos e indices constantes."""
    proy = []
    for tipo, valor, _nodo in pasos:
        if tipo == 'campo':
            proy.append(('campo', valor))
        else:
            idx, err = _eval_constante_i32(valor)
            if err:
                raise ErrorTipos(err[0], nodo=err[1])
            proy.append(('indice', idx))
    return tuple(proy)


def _proyecciones_disjuntas(pa, pb):
    """True solo si dos proyecciones no pueden solaparse."""
    for a, b in zip(pa, pb):
        if a[0] != b[0]:
            return False
        if a[0] == 'campo':
            if a[1] != b[1]:
                return True
        else:
            if a[1] is None or b[1] is None:
                return False
            if a[1] != b[1]:
                return True
    return False


def _tipo_tiene_refs(t, visto=None):
    """True si el tipo concreto guarda referencias (campo &T o struct con ellas)."""
    if isinstance(t, str):
        if t in ESTRUCTURAS:
            if visto is None:
                visto = set()
            if t in visto:
                return False
            visto.add(t)
            return any(_es_ref(ct) or _tipo_tiene_refs(ct, visto)
                       for ct in ESTRUCTURAS[t].values())
        return False
    if _es_ref(t):
        return True
    if isinstance(t, dict):
        return any(_tipo_tiene_refs(v, visto) for v in t.values())
    if isinstance(t, tuple) and t:
        if t[0] == 'struct':
            return any(_tipo_tiene_refs(a, visto) for a in (t[2] or ()))
        if t[0] in ('option', 'result'):
            return any(_tipo_tiene_refs(a, visto) for a in t[1:])
        if t[0] == 'tuple':
            return any(_tipo_tiene_refs(a, visto) for a in (t[1] or ()))
        if t[0] == 'fn':
            return _tipo_tiene_refs(t[1], visto) or any(
                _tipo_tiene_refs(a, visto) for a in t[2])
    return False


def _marca_celda_decl(amb_destino, nombre):
    """Marca la declaracion de la variable para que la IR la guarde en celda (puntero)."""
    nodo_decl = amb_destino.decl_nodos.get(nombre)
    if nodo_decl is not None:
        nodo_decl.attrs['celda_mut'] = True


def _ambito_es_ancestro(amb_ancestro, amb):
    a = amb
    while a:
        if a is amb_ancestro:
            return True
        a = a.padre
    return False


def _prestamos_pendientes(valor):
    """Prestamos que un valor (literal struct con campos &T) liga a su variable."""
    if isinstance(valor, Nodo):
        return list(_PRESTAMOS_CAMPO.get(id(valor)) or [])
    return []


def _toma_prestamos_pendientes(valor):
    """Como _prestamos_pendientes pero los consume (el valor ya tiene dueno)."""
    if isinstance(valor, Nodo):
        return _PRESTAMOS_CAMPO.pop(id(valor), [])
    return []


def _liga_prestamos_a_var(s, amb_h, nombre, valor):
    """Liga a `nombre` (declarada en amb_h) los prestamos pendientes de `valor`.

    Lifetime: el lugar prestado debe vivir al menos tanto como la variable
    que guarda la referencia (su ambito debe ser amb_h o un ancestro).
    """
    pend = _toma_prestamos_pendientes(valor)
    if not pend:
        return
    for pc in pend:
        amb_destino = pc[0]
        if not _ambito_es_ancestro(amb_destino, amb_h):
            raise ErrorTipos('lifetime no verificable: el valor prestado no vive tanto como %s' % nombre, nodo=s)
        amb_h.prestamos.append((amb_destino, pc[1], pc[2], nombre, pc[3]))


def _transfiere_prestamos(amb, origen, destino):
    """Al mover un valor con referencias, sus prestamos pasan al nuevo dueno."""
    a = amb
    while a:
        a.prestamos = [(ad, nm, mu, (destino if nr == origen else nr), pr)
                       for (ad, nm, mu, nr, pr) in a.prestamos]
        a = a.padre


def _quita_prestamos_var(amb, nombre):
    a = amb
    while a:
        a.prestamos = [pr for pr in a.prestamos if pr[3] != nombre]
        a = a.padre


def _valida_pasos_lvalue(tipo, pasos, amb, permitir_ref=False):
    """Valida el tipo a lo largo de una cadena de campos/indices.

    Un campo de tipo referencia (&T / &mut T) se auto-desreferencia: el tipo
    pasa a ser el referenciado. `permitir_ref=True` solo para leer o escribir
    directamente el campo; prestar un campo que ya es una referencia se rechaza.
    """
    for k, valor, nodo in pasos:
        if k == 'campo':
            ft = _tipo_campo_lvalue(tipo, valor, nodo)
            if _es_ref(ft):
                if not permitir_ref:
                    raise ErrorTipos('no se puede prestar ni tomar direccion de un campo que ya es una referencia: %s' % valor, nodo=nodo)
                nodo.attrs['campo_ref'] = ft
                tipo = ft[2]
                continue
            tipo = ft
            continue
        ti = comprueba_expr(valor, amb)
        if ti != 'i32':
            raise ErrorTipos('el indice debe ser i32', nodo=nodo)
        if _es_vec_builtin(tipo):
            elem = tipo[2][0]
            if elem not in ELEM_SFX:
                raise ErrorTipos('Vec<%s>: tipo de elemento no soportado' %
                                 _nombre_tipo(elem), nodo=nodo)
            nodo.attrs['builtin_index_vec'] = tipo
            tipo = elem
            continue
        if not isinstance(tipo, dict) or 'array' not in tipo:
            raise ErrorTipos('indexar algo que no es array: %s' %
                             (_nombre_tipo(tipo),), nodo=nodo)
        idx, err = _eval_constante_i32(valor)
        if err:
            raise ErrorTipos(err[0], nodo=err[1])
        if tipo.get('n') is not None and idx is not None and (idx < 0 or idx >= tipo['n']):
            raise ErrorTipos('indice %d fuera de limites para array[%d]' %
                             (idx, tipo['n']), nodo=nodo)
        nodo.attrs['array_n'] = tipo.get('n')
        tipo = tipo['array']
    return tipo


def _comprueba_lectura_cadena(n, amb):
    """Valida una lectura de campo/indice sobre una variable con proyeccion."""
    cadena = _raiz_y_pasos_lvalue(n)
    if cadena is None:
        return None
    raiz_nodo, pasos = cadena
    if not pasos:
        return None
    nombre = raiz_nodo.attrs['nombre']
    try:
        amb_d, tipo_base, ref = amb.resuelve(nombre)
    except ErrorTipos:
        return None
    if amb.esta_movido(nombre):
        raise ErrorTipos('uso despues de mover: %s' % nombre, nodo=n)
    try:
        tipo = _valida_pasos_lvalue(tipo_base, pasos, amb, permitir_ref=True)
    except ErrorTipos as e:
        msg = str(e)
        if ('no tiene el campo' in msg or 'acceso a campo' in msg
                or 'struct desconocido' in msg):
            return None
        raise
    proy = _proyeccion_lvalue(pasos)
    if ref is not None:
        dest_amb, dest_nombre, es_mut, proy_ref = ref
        proy_full = tuple(proy_ref) + proy
        otros = amb.prestamos_activos(dest_amb, dest_nombre, ignorar=nombre)
        conflictos = [(m, nr) for m, nr, pr in otros
                      if not _proyecciones_disjuntas(pr, proy_full)]
        if conflictos and (es_mut or any(m for m, _ in conflictos)):
            raise ErrorTipos('prestamo conflictivo: %s' % dest_nombre, nodo=n)
        if amb.es_ref_indirecta(nombre):
            raiz_nodo.attrs['ref_indirect'] = True
        else:
            raiz_nodo.attrs['alias_de'] = dest_nombre
        return tipo
    activos = amb.prestamos_activos(amb_d, nombre)
    if any(m for m, _nr, pr in activos
           if not _proyecciones_disjuntas(pr, proy)):
        raise ErrorTipos('no se puede leer una variable con prestamo mutable activo: %s' % nombre, nodo=n)
    return tipo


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


STR_METODOS = {
    'split': (('struct', 'Vec', ('str',)), ['str'], 'split'),
    'dividir': (('struct', 'Vec', ('str',)), ['str'], 'split'),
    'len': ('i32', [], 'len'),
    'longitud': ('i32', [], 'len'),
    'contains': ('bool', ['str'], 'contains'),
    'contiene': ('bool', ['str'], 'contains'),
    'index_of': ('i32', ['str'], 'index_of'),
    'indice_de': ('i32', ['str'], 'index_of'),
    'starts_with': ('bool', ['str'], 'starts_with'),
    'empieza_con': ('bool', ['str'], 'starts_with'),
    'ends_with': ('bool', ['str'], 'ends_with'),
    'termina_con': ('bool', ['str'], 'ends_with'),
    'parse_i32': ('i32', [], 'parse_i32'),
    'parse_f64': ('f64', [], 'parse_f64'),
    'char_at': ('str', ['i32'], 'char_at'),
    'char_en': ('str', ['i32'], 'char_at'),
}


def _comprueba_metodo_str(n, amb, nombre_m):
    entrada = STR_METODOS.get(nombre_m)
    if entrada is None:
        raise ErrorTipos('str no tiene el metodo %s' % nombre_m, nodo=n)
    ret, params, canon = entrada
    args = n.attrs['args']
    if len(args) != len(params):
        raise ErrorTipos('str.%s espera %d argumentos, le das %d' % (
            nombre_m, len(params), len(args)), nodo=n)
    for i, (a2, esp) in enumerate(zip(args, params), 1):
        t2 = comprueba_expr(a2, amb, esp)
        if t2 != esp:
            raise ErrorTipos('str.%s arg %d: esperaba %s, das %s' % (
                nombre_m, i, esp, _nombre_tipo(t2)), nodo=a2)
    if isinstance(ret, tuple):
        _instancia_struct(ret, n)
    n.attrs['builtin_metodo'] = {'kind': 'str', 'metodo': canon}
    n.attrs['tipo_ret'] = ret
    return ret


def _comprueba_math(n, amb, nombre):
    args = n.attrs['args']
    tipos = [comprueba_expr(a, amb) for a in args]
    for params, ret, rt in MATH_FN[nombre]:
        if len(params) == len(tipos) and all(tipos[i] == params[i] for i in range(len(params))):
            n.attrs['math_rt'] = rt
            n.attrs['tipo_ret'] = ret
            return ret
    raise ErrorTipos('math %s: no acepta (%s) - usa i32/f32/f64 del mismo tipo' % (
        nombre, ', '.join(_nombre_tipo(t) for t in tipos)), nodo=n)


def _valida_payload_op(tipo, interno, nodo=None):
    return valida_payload_op(tipo, interno, nodo=nodo, error=ErrorTipos)


def _normaliza_tipos_ast(nodo):
    claves = ('tipo', 'ret', 'tipo_ret', 'tipo_operando',
              'tipo_retorno', 'tipo_valor', 'tipo_var')
    if hasattr(nodo, 'attrs'):
        for k, v in list(nodo.attrs.items()):
            if k in claves and not hasattr(v, 'kind') and not isinstance(v, list):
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
        if _es_ref(tipo):
            return ('ref', tipo[1], _sustituir_tipo(tipo[2], mapa))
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


def _unifica_tipo(esperado, real, enlaces, descripcion, nodo, largos=None):
    if _es_ref(esperado) or _es_ref(real):
        if not (_es_ref(esperado) and _es_ref(real)) or bool(esperado[1]) != bool(real[1]):
            raise ErrorTipos('%s: esperaba %s, das %s' % (
                descripcion, _nombre_tipo(esperado), _nombre_tipo(real)), nodo=nodo)
        _unifica_tipo(esperado[2], real[2], enlaces, descripcion, nodo, largos)
        return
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
        _unifica_tipo(esperado[1], real[1], enlaces, descripcion, nodo, largos)
        return
    if _es_result(esperado) or _es_result(real):
        if not (_es_result(esperado) and _es_result(real)):
            raise ErrorTipos('%s: esperaba %s, das %s' % (
                descripcion, _nombre_tipo(esperado), _nombre_tipo(real)), nodo=nodo)
        _unifica_tipo(esperado[1], real[1], enlaces, '%s (Ok)' % descripcion, nodo, largos)
        _unifica_tipo(esperado[2], real[2], enlaces, '%s (Err)' % descripcion, nodo, largos)
        return
    if _es_array(esperado) or _es_array(real):
        if not (_es_array(esperado) and _es_array(real)):
            raise ErrorTipos('%s: esperaba %s, das %s' % (
                descripcion, _nombre_tipo(esperado), _nombre_tipo(real)), nodo=nodo)
        n_esp, n_real = esperado.get('n'), real.get('n')
        if n_esp is not None and n_esp != n_real:
            raise ErrorTipos('%s: esperaba %s, das %s' % (
                descripcion, _nombre_tipo(esperado), _nombre_tipo(real)), nodo=nodo)
        if n_esp is None and n_real is None:
            raise ErrorTipos('%s: array sin longitud concreta en %s' % (
                descripcion, _nombre_tipo(real)), nodo=nodo)
        _unifica_tipo(esperado['array'], real['array'], enlaces, descripcion, nodo, largos)
        if n_esp is None and largos is not None:
            largos.append(n_real)
        return
    if _es_struct_generico(esperado) or _es_struct_generico(real):
        if not (_es_struct_generico(esperado) and _es_struct_generico(real)):
            raise ErrorTipos('%s: esperaba %s, das %s' % (
                descripcion, _nombre_tipo(esperado), _nombre_tipo(real)), nodo=nodo)
        if esperado[1] != real[1] or len(esperado[2]) != len(real[2]):
            raise ErrorTipos('%s: esperaba %s, das %s' % (
                descripcion, _nombre_tipo(esperado), _nombre_tipo(real)), nodo=nodo)
        for i, (ae, ar) in enumerate(zip(esperado[2], real[2]), 1):
            _unifica_tipo(ae, ar, enlaces, '%s arg %d' % (descripcion, i), nodo, largos)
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
        _unifica_tipo(esperado[1], real[1], enlaces, descripcion, nodo, largos)
        for i, (pe, pr) in enumerate(zip(esperado[2], real[2])):
            _unifica_tipo(pe, pr, enlaces, '%s arg %d' % (descripcion, i + 1), nodo, largos)
        return
    if esperado != real:
        raise ErrorTipos('%s: esperaba %s, das %s' % (
            descripcion, _nombre_tipo(esperado), _nombre_tipo(real)), nodo=nodo)


def _tipo_fn(ret, params):
    return ('fn', ret or 'void', tuple(params))


def _compatible(esperado, real):
    if esperado == real:
        return True
    if isinstance(esperado, str) and esperado.startswith('$'):
        return True
    if _es_ref(esperado) and _es_ref(real):
        if esperado[1] and not real[1]:
            return False
        return _compatible(esperado[2], real[2])
    if _es_array(esperado) and _es_array(real):
        n_esp = esperado.get('n')
        if n_esp is not None and n_esp != real.get('n'):
            return False
        return _compatible(esperado.get('array'), real.get('array'))
    if _es_option(esperado) and _es_option(real):
        return _compatible(esperado[1], real[1])
    if _es_result(esperado) and _es_result(real):
        return (_compatible(esperado[1], real[1])
                and _compatible(esperado[2], real[2]))
    if _es_struct_generico(esperado) and _es_struct_generico(real):
        if esperado[1] != real[1] or len(esperado[2]) != len(real[2]):
            return False
        return all(_compatible(a, b) for a, b in zip(esperado[2], real[2]))
    if _es_tipo_fn(esperado):
        if esperado == 'fn':
            return _es_tipo_fn(real)
        if not _es_tipo_fn(real) or real == 'fn':
            return False
        if len(esperado[2]) != len(real[2]):
            return False
        return (_compatible(esperado[1], real[1])
                and all(_compatible(a, b)
                        for a, b in zip(esperado[2], real[2])))
    return esperado == 'fn' and _es_tipo_fn(real)


def _array_tiene_largo_abierto(t):
    if _es_array(t):
        return t.get('n') is None or _array_tiene_largo_abierto(t.get('array'))
    if isinstance(t, tuple):
        return any(_array_tiene_largo_abierto(x) for x in t)
    if isinstance(t, dict):
        return any(_array_tiene_largo_abierto(x) for x in t.values())
    return False


def _rechaza_array_abierto_campo(t, contexto, nodo):
    if _array_tiene_largo_abierto(t):
        raise ErrorTipos('%s: los arrays necesitan longitud fija ([T; N])' % contexto,
                         nodo=nodo)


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


_TIPOS_CONST_ESCALARES = ('i32', 'f32', 'f64', 'bool', 'str')


def _tipo_constante_valido(t):
    if isinstance(t, str):
        return t in _TIPOS_CONST_ESCALARES
    if _es_array(t):
        return t.get('n') is not None and _tipo_constante_valido(t.get('array'))
    return False


def _nodo_literal_constante(tipo, valor, base=None):
    span = getattr(base, 'span', None)
    if tipo == 'i32':
        return Nodo('num', span=span, valor=int(valor))
    if tipo in ('f32', 'f64'):
        return Nodo('float', span=span, valor=float(valor), tipo=tipo)
    if tipo == 'bool':
        return Nodo('bool', span=span, valor=1 if valor else 0)
    if tipo == 'str':
        return Nodo('str', span=span, valor=str(valor))
    return None


def _expande_constantes(n, resolver, nombre_const):
    k = n.kind
    if k == 'id':
        nombre = n.attrs['nombre']
        r = resolver(nombre)
        if r is None:
            raise ErrorTipos('const %s: %s no es una constante' % (nombre_const, nombre), nodo=n)
        _tr, nr = r
        return copy.deepcopy(nr)
    if k in ('num', 'float', 'bool', 'str'):
        return copy.deepcopy(n)
    if k == 'unop':
        return Nodo('unop', span=n.span, op=n.attrs['op'],
                    valor=_expande_constantes(n.attrs['valor'], resolver, nombre_const))
    if k == 'binop':
        return Nodo('binop', span=n.span, op=n.attrs['op'],
                    izq=_expande_constantes(n.attrs['izq'], resolver, nombre_const),
                    der=_expande_constantes(n.attrs['der'], resolver, nombre_const))
    if k == 'arraylit':
        return Nodo('arraylit', span=n.span,
                    items=[_expande_constantes(it, resolver, nombre_const)
                           for it in (n.attrs.get('items') or [])])
    raise ErrorTipos('const %s: el valor debe ser una constante' % nombre_const, nodo=n)


def _eval_constante_bool(n):
    k = n.kind
    if k == 'bool':
        return bool(n.attrs.get('valor'))
    if k == 'unop' and n.attrs.get('op') == '!':
        v = _eval_constante_bool(n.attrs['valor'])
        return None if v is None else not v
    if k != 'binop':
        return None
    op = n.attrs['op']
    izq, der = n.attrs['izq'], n.attrs['der']
    if op in ('&&', '||'):
        a = _eval_constante_bool(izq)
        b = _eval_constante_bool(der)
        if a is None or b is None:
            return None
        return (a and b) if op == '&&' else (a or b)
    if op not in ('==', '!=', '<', '>', '<=', '>='):
        return None
    if izq.kind == 'str' and der.kind == 'str':
        a, b = izq.attrs['valor'], der.attrs['valor']
        if op == '==':
            return a == b
        if op == '!=':
            return a != b
        return None
    if izq.kind == 'bool' and der.kind == 'bool':
        a, b = bool(izq.attrs.get('valor')), bool(der.attrs.get('valor'))
        if op == '==':
            return a == b
        if op == '!=':
            return a != b
        return None
    va, _ = _eval_constante_i32(izq)
    vb, _ = _eval_constante_i32(der)
    if va is None or vb is None:
        return None
    return {
        '==': va == vb, '!=': va != vb, '<': va < vb,
        '>': va > vb, '<=': va <= vb, '>=': va >= vb,
    }[op]


def _eval_constante_str(n):
    if n.kind == 'str':
        return n.attrs['valor']
    if n.kind == 'binop' and n.attrs.get('op') == '+':
        a = _eval_constante_str(n.attrs['izq'])
        b = _eval_constante_str(n.attrs['der'])
        if a is not None and b is not None:
            return a + b
    return None


def _eval_expr_const(n, tipo, resolver, nombre):
    if n.kind == 'id':
        ref = resolver(n.attrs['nombre'])
        if ref is None:
            raise ErrorTipos('const %s: %s no es constante' % (nombre, n.attrs['nombre']), nodo=n)
        tr, nr = ref
        if _es_array(tipo):
            if not _compatible(tipo, tr):
                raise ErrorTipos('const %s: tipo %s no cuadra con el valor (%s)' % (
                    nombre, _nombre_tipo(tipo), _nombre_tipo(tr)), nodo=n)
            return copy.deepcopy(nr)
        if tipo in ('f32', 'f64') and isinstance(tr, str) and tr in ('f32', 'f64'):
            return _nodo_literal_constante(tipo, nr.attrs['valor'], n)
        if tr != tipo:
            raise ErrorTipos('const %s: tipo %s no cuadra con el valor (%s)' % (
                nombre, _nombre_tipo(tipo), _nombre_tipo(tr)), nodo=n)
        return copy.deepcopy(nr)
    if _es_array(tipo):
        if n.kind != 'arraylit':
            raise ErrorTipos('const %s: el valor debe ser un literal de array' % nombre, nodo=n)
        items = n.attrs.get('items') or []
        if len(items) != tipo.get('n'):
            raise ErrorTipos('const %s: array de longitud %d, das %d' % (
                nombre, tipo.get('n'), len(items)), nodo=n)
        return Nodo('arraylit', span=n.span,
                    items=[_eval_expr_const(it, tipo.get('array'), resolver, nombre)
                           for it in items])
    exp = _expande_constantes(n, resolver, nombre)
    if tipo == 'i32':
        v, err = _eval_constante_i32(exp)
        if err:
            raise ErrorTipos('const %s: %s' % (nombre, err[0]), nodo=err[1] or n)
        if v is None:
            raise ErrorTipos('const %s: el valor debe ser una constante de tipo i32' % nombre, nodo=n)
        if not _cabe_i32(v):
            raise ErrorTipos('const %s: desbordamiento i32 en %d' % (nombre, v), nodo=n)
        return _nodo_literal_constante('i32', v, n)
    if tipo in ('f32', 'f64'):
        v, t = _eval_constante_float(exp)
        if v is None:
            raise ErrorTipos('const %s: el valor debe ser una constante de tipo %s' % (
                nombre, tipo), nodo=n)
        if t not in ('f32', 'f64'):
            raise ErrorTipos('const %s: tipo %s no cuadra con el valor (%s)' % (
                nombre, tipo, t), nodo=n)
        if tipo == 'f32':
            v = _a_f32(v)
        return _nodo_literal_constante(tipo, v, n)
    if tipo == 'bool':
        v = _eval_constante_bool(exp)
        if v is None:
            raise ErrorTipos('const %s: el valor debe ser una constante de tipo bool' % nombre, nodo=n)
        return _nodo_literal_constante('bool', v, n)
    if tipo == 'str':
        v = _eval_constante_str(exp)
        if v is None:
            raise ErrorTipos('const %s: el valor debe ser una constante de tipo str' % nombre, nodo=n)
        return _nodo_literal_constante('str', v, n)
    raise ErrorTipos('const %s: tipo no soportado en constantes globales: %s' % (
        nombre, _nombre_tipo(tipo)), nodo=n)


def _carga_constantes(ast):
    decls_const = {}
    otros = set()
    for d in ast.attrs['decls']:
        if d.kind == 'const':
            nombre = d.attrs['nombre']
            if nombre in decls_const:
                raise ErrorTipos('const duplicado: %s' % nombre, nodo=d)
            decls_const[nombre] = d
        elif d.kind in ('fn', 'struct', 'enum', 'trait'):
            otros.add(d.attrs['nombre'])
    for nombre, d in decls_const.items():
        if nombre in otros or nombre in FUNCIONES:
            raise ErrorTipos('const %s: nombre ya declarado' % nombre, nodo=d)
    resueltos = {}
    en_curso = []

    def resolver(nombre, nodo_uso=None):
        if nombre in resueltos:
            return resueltos[nombre]
        d = decls_const.get(nombre)
        if d is None:
            return None
        if nombre in en_curso:
            raise ErrorTipos('const %s: referencia circular' % nombre,
                             nodo=nodo_uso or d)
        en_curso.append(nombre)
        try:
            tipo = normaliza_tipo(d.attrs['tipo'], nodo=d)
            if not _tipo_constante_valido(tipo):
                if _es_array(tipo) and _array_tiene_largo_abierto(tipo):
                    raise ErrorTipos('const %s: los arrays necesitan longitud fija ([T; N])' %
                                     nombre, nodo=d)
                raise ErrorTipos('const %s: tipo no soportado en constantes globales: %s' % (
                    nombre, _nombre_tipo(tipo)), nodo=d)
            d.attrs['tipo'] = tipo
            nodo_val = _eval_expr_const(d.attrs['valor'], tipo, resolver, nombre)
            d.attrs['valor'] = nodo_val
            resueltos[nombre] = (tipo, nodo_val)
        finally:
            en_curso.pop()
        return resueltos[nombre]

    for nombre in decls_const:
        resolver(nombre)
    CONSTANTES.update(resueltos)


def _tipo_expr_rapido(n, locales):
    if not isinstance(n, Nodo):
        return None
    k = n.kind
    if k == 'num':
        return 'i32'
    if k == 'float':
        return n.attrs.get('tipo') or 'f32'
    if k == 'bool':
        return 'bool'
    if k == 'str':
        return 'str'
    if k == 'id':
        return locales.get(n.attrs['nombre'])
    if k == 'unop':
        if n.attrs['op'] == '!':
            return 'bool'
        return _tipo_expr_rapido(n.attrs['valor'], locales)
    if k == 'cast':
        return normaliza_tipo(n.attrs['tipo'])
    if k == 'binop':
        op = n.attrs['op']
        if op in ('==', '!=', '<', '>', '<=', '>=', '&&', '||'):
            return 'bool'
        ti = _tipo_expr_rapido(n.attrs['izq'], locales)
        td = _tipo_expr_rapido(n.attrs['der'], locales)
        return ti if ti == td else None
    if k == 'llamada':
        fn = n.attrs['fn']
        if fn.kind == 'id':
            nombre = fn.attrs['nombre']
            tf = locales.get(nombre)
            if _es_tipo_fn(tf) and isinstance(tf, tuple):
                return tf[1]
            if nombre in FUNCIONES:
                ret = FUNCIONES[nombre][0]
                return 'void' if ret is None else ret
            return None
        return None
    if k == 'campo':
        tb = _tipo_expr_rapido(n.attrs['base'], locales)
        if isinstance(tb, str) and tb in ESTRUCTURAS:
            return ESTRUCTURAS[tb].get(n.attrs['nombre'])
        if _es_struct_generico(tb):
            nombre = n.attrs['nombre']
            if es_tupla(tb) and nombre.startswith('_') and nombre[1:].isdigit():
                i = int(nombre[1:])
                if i < len(tb[2]):
                    return tb[2][i]
            return ESTRUCTURAS.get(_clave_estructura(tb), {}).get(nombre)
        return None
    if k == 'index':
        tb = _tipo_expr_rapido(n.attrs['base'], locales)
        if isinstance(tb, dict) and 'array' in tb:
            return tb['array']
        return None
    if k == 'arraylit':
        items = n.attrs['items']
        if items:
            t0 = _tipo_expr_rapido(items[0], locales)
            if t0:
                return {'array': t0, 'n': len(items)}
        return None
    if k == 'structlit':
        nt = n.attrs.get('tipo')
        base = nt.attrs['nombre'] if isinstance(nt, Nodo) and nt.kind == 'id' else None
        if base in ESTRUCTURAS:
            return base
        return None
    if k == 'enumvar':
        base = n.attrs.get('enum')
        return base if base in ENUMS else None
    if k == 'lambda':
        return _firma_lambda_rapida(n, locales)
    return None


def _bindings_patron_rapido(pat, tipo):
    """Pares (nombre, tipo) aproximados de un patron de tupla."""
    if pat is None:
        return []
    if isinstance(pat, str):
        return [] if pat in ('_', '..') else [(pat, tipo)]
    if isinstance(pat, (tuple, list)) and pat and pat[0] == 'tuplepat':
        if not es_tupla(tipo):
            return []
        res = []
        for i, sub in enumerate(pat[1] or []):
            if i < len(tipo[2]):
                res.extend(_bindings_patron_rapido(sub, tipo[2][i]))
        return res
    return []


def _firma_lambda_rapida(lam, locales):
    params = lam.attrs['params']
    tipos_p = []
    sub = dict(locales)
    for p in params:
        tp = p.attrs['tipo']
        try:
            tp = normaliza_tipo(tp)
        except ErrorTipos:
            return None
        tipos_p.append(tp)
        sub[p.attrs['nombre']] = tp
    cuerpo = lam.attrs['cuerpo']
    rets = []

    def analiza_sent(st, env):
        k = st.kind
        if k == 'let':
            tp = st.attrs.get('tipo')
            if tp is None:
                tp = _tipo_expr_rapido(st.attrs['valor'], env)
            if st.attrs.get('patron') is not None:
                for nombre, tsub in _bindings_patron_rapido(st.attrs['patron'], tp):
                    env[nombre] = tsub
            elif tp is not None:
                env[st.attrs['nombre']] = tp
            return True
        if k == 'return':
            v = st.attrs.get('valor')
            tp = 'void' if v is None else _tipo_expr_rapido(v, env)
            if tp is None:
                return False
            rets.append(tp)
            return True
        if k == 'exprstmt':
            _tipo_expr_rapido(st.attrs['expr'], env)
            return True
        if k == 'bloque':
            return analiza_rama(st, env)
        if k == 'if':
            if not analiza_rama(st.attrs['si'], dict(env)):
                return False
            if st.attrs.get('no') is not None:
                return analiza_rama(st.attrs['no'], dict(env))
            return True
        if k == 'while':
            return analiza_rama(st.attrs['cuerpo'], dict(env))
        if k == 'for':
            ev = dict(env)
            ev[st.attrs['var']] = 'i32'
            return analiza_rama(st.attrs['cuerpo'], ev)
        if k == 'match':
            tv = _tipo_expr_rapido(st.attrs['valor'], env)
            for pat, cuerpo_arm in st.attrs['brazos']:
                ev = dict(env)
                for nombre, tsub in _bindings_patron_rapido(pat, tv):
                    ev[nombre] = tsub
                if not analiza_rama(cuerpo_arm, ev):
                    return False
            return True
        return True

    def analiza_rama(nodo, env):
        if isinstance(nodo, Nodo) and nodo.kind == 'bloque':
            for st in nodo.attrs['sentencias']:
                if not analiza_sent(st, env):
                    return False
            return True
        return analiza_sent(nodo, env)

    if isinstance(cuerpo, Nodo) and cuerpo.kind == 'bloque':
        if not analiza_rama(cuerpo, sub):
            return None
        if not rets:
            return _tipo_fn('void', tipos_p)
        ret = rets[0]
        for tp in rets[1:]:
            if tp != ret:
                return None
        return _tipo_fn(ret, tipos_p)
    ret = _tipo_expr_rapido(cuerpo, sub)
    if ret is None:
        return None
    return _tipo_fn(ret, tipos_p)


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

    def firma_id(fn_actual, nombre, locales):
        if nombre in locales:
            tl = locales[nombre]
            return tl if _es_tipo_fn(tl) and isinstance(tl, tuple) else None
        if (fn_actual, nombre) in alias_fn:
            return alias_fn[(fn_actual, nombre)]
        if nombre in FUNCIONES:
            ret, params = FUNCIONES[nombre]
            return _tipo_fn(ret, params)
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
            locales = {p.attrs['nombre']: p.attrs['tipo'] for p in d.attrs['params']}
            for n in nodos(d.attrs['cuerpo']):
                if n.kind == 'let':
                    valor = n.attrs['valor']
                    if n.attrs.get('patron') is not None:
                        tipo_let = n.attrs.get('tipo')
                        if tipo_let is None:
                            tipo_let = _tipo_expr_rapido(valor, locales)
                        for nombre, tsub in _bindings_patron_rapido(
                                n.attrs['patron'], tipo_let):
                            locales[nombre] = tsub
                    else:
                        if valor.kind == 'id':
                            sig = firma_id(fn_actual, valor.attrs['nombre'], locales)
                            if sig and alias_fn.get((fn_actual, n.attrs['nombre'])) != sig:
                                alias_fn[(fn_actual, n.attrs['nombre'])] = sig
                                cambio = True
                        tipo_let = n.attrs.get('tipo')
                        if tipo_let is None:
                            tipo_let = _tipo_expr_rapido(valor, locales)
                        if tipo_let is not None:
                            locales[n.attrs['nombre']] = tipo_let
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
                        sig = None
                        if a.kind == 'id':
                            sig = firma_id(fn_actual, a.attrs['nombre'], locales)
                        elif a.kind == 'lambda':
                            sig = _firma_lambda_rapida(a, locales)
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


def _tipo_lvalue_ref(target, amb):
    """Valida un lvalue para prestarlo y devuelve (ambito_raiz, raiz, tipo, proyeccion)."""
    cadena = _raiz_y_pasos_lvalue(target)
    if cadena is None:
        raise ErrorTipos('prestamo solo de una variable local', nodo=target)
    raiz_nodo, pasos = cadena
    raiz = raiz_nodo.attrs['nombre']
    amb_d, t, ref = amb.resuelve(raiz)
    if ref is not None:
        raise ErrorTipos('no se puede prestar un prestamo: %s' % raiz, nodo=target)
    tipo = _valida_pasos_lvalue(t, pasos, amb)
    return amb_d, raiz, tipo, _proyeccion_lvalue(pasos)


def _comprueba_conflicto_prestamo(amb, amb_d, nombre, efectivo_mut, nodo,
                                    ignorar=None, incluir_closure=True,
                                    proyeccion=()):
    """Rechaza un prestamo que choca con prestamos activos sobre la raiz."""
    activos = amb.prestamos_activos(amb_d, nombre, ignorar=ignorar,
                                    incluir_closure=incluir_closure)
    activos = [(m, nr) for m, nr, proy in activos
               if not _proyecciones_disjuntas(proyeccion, proy)]
    if efectivo_mut:
        if activos:
            raise ErrorTipos('prestamo mutable conflictivo: %s ya esta prestada' %
                             nombre, nodo=nodo)
    elif any(m for m, _ in activos):
        raise ErrorTipos('prestamo inmutable conflictivo: %s tiene prestamo mutable activo' %
                         nombre, nodo=nodo)


def _comprueba_arg_ref(nombre, i, a, esp, amb, nodo, tmp_agregados,
                       marca_celda=False):
    """Valida un argumento para un parametro &T o &mut T y anota la llamada."""
    esp_mut = bool(esp[1])
    base = esp[2]
    info = {'idx': i - 1, 'param_mut': esp_mut}
    if a.kind == 'ref':
        obj = a.attrs['valor']
        amb_d, raiz, t_obj, proy_obj = _tipo_lvalue_ref(obj, amb)
        if not (isinstance(base, str) and base.startswith('$')) and not _compatible(base, t_obj):
            raise ErrorTipos('%s arg %d: esperaba %s, das &%s' % (
                nombre, i, _nombre_tipo(esp), _nombre_tipo(t_obj)), nodo=a)
        sint_mut = bool(a.attrs.get('mutable'))
        if esp_mut and not sint_mut:
            raise ErrorTipos('%s arg %d: esperaba &mut %s, das &%s' % (
                nombre, i, _nombre_tipo(base), _nombre_tipo(base)), nodo=a)
        if _fuera_de_lambda(amb, amb_d):
            raise ErrorTipos('no se puede prestar una variable capturada en una closure: %s' %
                             raiz, nodo=a)
        if (sint_mut or esp_mut) and not amb.es_mutable(raiz):
            raise ErrorTipos('prestamo mutable de variable inmutable: %s (usa mut)' %
                             raiz, nodo=a)
        efectivo_mut = esp_mut
        _comprueba_conflicto_prestamo(amb, amb_d, raiz, efectivo_mut, a,
                                      proyeccion=proy_obj)
        nom_tmp = '__arg%d' % i
        amb_d.prestamos.append((amb_d, raiz, efectivo_mut, nom_tmp, proy_obj))
        tmp_agregados.append(amb_d)
        if marca_celda:
            _marca_celda_decl(amb_d, raiz)
        a.attrs['alias_de'] = raiz
        info['target'] = obj
        info['origen'] = 'ref'
    elif a.kind == 'id':
        amb_d, t_var, ref = amb.resuelve(a.attrs['nombre'])
        if ref is None:
            ta = comprueba_expr(a, amb)
            raise ErrorTipos('%s arg %d: esperaba %s, das %s' % (
                nombre, i, _nombre_tipo(esp), _nombre_tipo(ta)), nodo=a)
        dest_amb, dest_nombre, ref_mut, proy_ref = ref
        if not (isinstance(base, str) and base.startswith('$')) and not _compatible(base, t_var):
            raise ErrorTipos('%s arg %d: esperaba %s, das &%s' % (
                nombre, i, _nombre_tipo(esp), _nombre_tipo(t_var)), nodo=a)
        if esp_mut and not ref_mut:
            raise ErrorTipos('%s arg %d: esperaba &mut %s, das &%s' % (
                nombre, i, _nombre_tipo(base), _nombre_tipo(t_var)), nodo=a)
        efectivo_mut = esp_mut
        _comprueba_conflicto_prestamo(amb, dest_amb, dest_nombre, efectivo_mut, a,
                                      ignorar=a.attrs['nombre'], proyeccion=proy_ref)
        nom_tmp = '__arg%d' % i
        dest_amb.prestamos.append((dest_amb, dest_nombre, efectivo_mut, nom_tmp, proy_ref))
        tmp_agregados.append(dest_amb)
        indirecta = amb.es_ref_indirecta(a.attrs['nombre'])
        if indirecta:
            info['target'] = Nodo('id', span=a.span, nombre=a.attrs['nombre'])
            info['origen'] = 'id'
            info['indirect'] = True
        else:
            if marca_celda:
                _marca_celda_decl(dest_amb, dest_nombre)
            a.attrs['alias_de'] = dest_nombre
            info['target'] = a if proy_ref else Nodo('id', span=a.span, nombre=dest_nombre)
            info['origen'] = 'id'
    elif a.kind == 'llamada':
        ta = comprueba_expr(a, amb)
        if not _es_ref(ta) or not _compatible(esp, ta):
            raise ErrorTipos('%s arg %d: esperaba %s, das %s' % (
                nombre, i, _nombre_tipo(esp), _nombre_tipo(ta)), nodo=a)
        origen = _origen_ref_llamada(a, amb)
        if origen is None:
            raise ErrorTipos('%s arg %d: referencia devuelta sin origen verificable' % (
                nombre, i), nodo=a)
        ad_o, raiz_o, proy_o = origen
        if _fuera_de_lambda(amb, ad_o):
            raise ErrorTipos('no se puede prestar una variable capturada en una closure: %s' % raiz_o, nodo=a)
        _comprueba_conflicto_prestamo(amb, ad_o, raiz_o, esp_mut, a, proyeccion=proy_o)
        nom_tmp = '__arg%d' % i
        ad_o.prestamos.append((ad_o, raiz_o, esp_mut, nom_tmp, proy_o))
        tmp_agregados.append(ad_o)
        if marca_celda:
            _marca_celda_decl(ad_o, raiz_o)
        t_var = ta[2]
        info['target'] = a
        info['origen'] = 'llamada'
    else:
        ta = comprueba_expr(a, amb)
        raise ErrorTipos('%s arg %d: esperaba %s, das %s' % (
            nombre, i, _nombre_tipo(esp), _nombre_tipo(ta)), nodo=a)
    nodo.attrs.setdefault('ref_args', []).append(info)
    return ('ref', esp_mut, t_obj if a.kind == 'ref' else t_var)


def _comprueba_args_genericos_ref(nombre, args, params, amb, nodo, tmp_agregados,
                                  marca_celda=False):
    """Comprueba argumentos de una funcion generica con parametros ref."""
    genericos = nodo.attrs.get('_genericos_plantilla') or []
    mapa = _marcadores(genericos)
    tipos = []
    for i, (a, p) in enumerate(zip(args, params), 1):
        pat = _sustituir_tipo(p.attrs['tipo'], mapa)
        if _es_ref(pat):
            tipos.append(_comprueba_arg_ref(nombre, i, a, pat, amb, nodo, tmp_agregados,
                                            marca_celda=marca_celda))
        else:
            t_arg = comprueba_expr(a, amb)
            tipos.append(t_arg)
            _marca_movida_expr(a, t_arg, amb)
    return tipos


def _comprueba_args_concretos(nombre, args, params, amb, nodo, marca_celda=False):
    """Comprueba aridad y tipos de una llamada con firma concreta."""
    if len(args) != len(params):
        raise ErrorTipos('%s espera %d argumentos, le das %d' % (
            nombre, len(params), len(args)), nodo=nodo)
    tmp_agregados = []
    try:
        for i, (a, esp) in enumerate(zip(args, params), 1):
            if _es_ref(esp):
                _comprueba_arg_ref(nombre, i, a, esp, amb, nodo, tmp_agregados,
                                   marca_celda=marca_celda)
                continue
            if _es_tipo_fn(esp):
                ta = comprueba_expr(a, amb)
                if esp == 'fn':
                    if not _es_tipo_fn(ta):
                        raise ErrorTipos('%s arg %d: esperaba fn, das %s' % (
                            nombre, i, _nombre_tipo(ta)))
                elif ta != esp:
                    raise ErrorTipos('%s arg %d: esperaba %s, das %s' % (
                        nombre, i, _nombre_tipo(esp), _nombre_tipo(ta)))
                _marca_movida_expr(a, esp, amb)
                continue
            esp_concreto = None if (isinstance(esp, str) and esp.startswith('$')) else esp
            ta = comprueba_expr(a, amb, esp_concreto)
            if ta != esp:
                raise ErrorTipos('%s arg %d: esperaba %s, das %s' % (
                    nombre, i, _nombre_tipo(esp), _nombre_tipo(ta)))
            _marca_movida_expr(a, esp, amb)
    finally:
        for amb_tmp in reversed(tmp_agregados):
            amb_tmp.prestamos.pop()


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
        _marca_movida_expr(arg, targ, amb)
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
        _marca_movida_expr(arg, targ, amb)
        tipo = esperado
    n.kind = 'constructor'
    n.attrs['variante'] = variante
    n.attrs['valor'] = arg
    n.attrs['tipo'] = tipo
    n.attrs.pop('args', None)
    n.attrs.pop('fn', None)
    return tipo


def _declara_bind_enum(amb, var, ct, nodo, mutable=False):
    amb.comprueba_sin_sombra_prestada(var)
    try:
        amb.declara(var, ct, mutable)
    except ErrorTipos as e:
        if e.linea is None:
            e.ubicar(nodo)
        raise


def _liga_campos_patron(binds, parcial, defs, etiqueta, amb, nodo, mutable=False):
    """Valida y liga los campos de un patron de struct o variante struct."""
    vistos = set()
    for cn, sub in binds:
        if cn in vistos:
            raise ErrorTipos('campo %s duplicado en patron %s' % (
                cn, etiqueta), nodo=nodo)
        vistos.add(cn)
        if cn not in defs:
            raise ErrorTipos('%s no tiene el campo %s' % (etiqueta, cn), nodo=nodo)
        _liga_subpatron(sub, defs[cn], amb, nodo, mutable)
    faltan = [cn for cn in defs if cn not in vistos]
    if faltan and not parcial:
        raise ErrorTipos('falta el campo %s en patron %s' % (
            faltan[0], etiqueta), nodo=nodo)


def _patron_es_variante(pat):
    if not isinstance(pat, (tuple, list)) or not pat:
        return False
    if pat[0] == 'enum':
        return len(pat) == 5
    return (len(pat) == 2 and isinstance(pat[0], str)
            and pat[0] in ('Some', 'None', 'Ok', 'Err'))


def _patron_tiene_variante(pat, incluir_raiz=True):
    """True si el patron contiene una variante refutable."""
    if pat is None or isinstance(pat, str):
        return False
    if not isinstance(pat, (tuple, list)) or not pat:
        return False
    if _patron_es_variante(pat):
        if incluir_raiz:
            return True
        if len(pat) == 2:
            sub = pat[1]
            return sub is not None and _patron_tiene_variante(sub, True)
        forma, binds = pat[3], pat[4] or []
        if forma == 'tupla':
            subs = list(binds)
        elif forma == 'struct':
            subs = [sub for cn, sub in binds if cn != '..']
        else:
            subs = []
        return any(_patron_tiene_variante(sub, True) for sub in subs)
    if pat[0] == 'tuplepat':
        return any(_patron_tiene_variante(sub, True)
                   for sub in (pat[1] or []))
    if pat[0] == 'structpat':
        return any(_patron_tiene_variante(sub, True)
                   for cn, sub in (pat[2] or []) if cn != '..')
    return False


def _cubre_columnas(filas, tipos):
    """Cobertura exhaustiva de filas de patrones sobre una lista de tipos."""
    if not tipos:
        return len(filas) > 0
    if any(all(p is None or isinstance(p, str) for p in fila)
           for fila in filas):
        return True
    t0, resto = tipos[0], tipos[1:]
    if _es_option(t0) or _es_result(t0):
        es_opt = _es_option(t0)
        variantes = ((('Some', [t0[1]]), ('None', [])) if es_opt
                     else (('Ok', [t0[1]]), ('Err', [t0[2]])))
        for var, campos_t in variantes:
            nuevas = []
            for fila in filas:
                p0 = fila[0]
                if p0 is None or isinstance(p0, str):
                    nuevas.append([None] * len(campos_t) + fila[1:])
                elif (_patron_es_variante(p0) and len(p0) == 2
                      and p0[0] == var):
                    if var == 'None':
                        nuevas.append(fila[1:])
                    else:
                        nuevas.append([p0[1]] + fila[1:])
            if not _cubre_columnas(nuevas, campos_t + resto):
                return False
        return True
    enum_tv = _info_enum_tipo(t0, None)
    if enum_tv is not None:
        base, info = enum_tv
        for var in info['orden']:
            vdef = info['variantes'][var]
            campos_t = [ct for _, ct in vdef['campos']]
            nuevas = []
            for fila in filas:
                p0 = fila[0]
                if p0 is None or isinstance(p0, str):
                    nuevas.append([None] * len(campos_t) + fila[1:])
                elif (isinstance(p0, (tuple, list)) and len(p0) == 5
                      and p0[0] == 'enum' and p0[1] == base
                      and p0[2] == var):
                    binds = [b for b in (p0[4] or []) if b != ('..', None)]
                    if vdef['forma'] == 'tupla':
                        subs = list(binds)
                        if len(subs) < len(campos_t):
                            subs += [None] * (len(campos_t) - len(subs))
                    elif vdef['forma'] == 'struct':
                        mapa = {cn: sub for cn, sub in binds}
                        subs = [mapa.get(cn) for cn, _ in vdef['campos']]
                    else:
                        subs = []
                    nuevas.append(subs[:len(campos_t)] + fila[1:])
            if not _cubre_columnas(nuevas, campos_t + resto):
                return False
        return True
    if es_tupla(t0):
        campos_t = list(t0[2])
        nuevas = []
        for fila in filas:
            p0 = fila[0]
            if p0 is None or isinstance(p0, str):
                nuevas.append([None] * len(campos_t) + fila[1:])
            elif isinstance(p0, (tuple, list)) and p0 and p0[0] == 'tuplepat':
                subs = list(p0[1] or [])
                if len(subs) < len(campos_t):
                    subs += [None] * (len(campos_t) - len(subs))
                nuevas.append(subs[:len(campos_t)] + fila[1:])
        return _cubre_columnas(nuevas, campos_t + resto)
    struct_tv = _info_struct_match(t0, None)
    if struct_tv is not None:
        _, _, campos_s = struct_tv
        orden = list(campos_s.keys())
        campos_t = [campos_s[cn] for cn in orden]
        nuevas = []
        for fila in filas:
            p0 = fila[0]
            if p0 is None or isinstance(p0, str):
                nuevas.append([None] * len(campos_t) + fila[1:])
            elif isinstance(p0, (tuple, list)) and p0 and p0[0] == 'structpat':
                mapa = {cn: sub for cn, sub in (p0[2] or []) if cn != '..'}
                nuevas.append([mapa.get(cn) for cn in orden] + fila[1:])
        return _cubre_columnas(nuevas, campos_t + resto)
    # Escalares infinitos (i32): solo los comodines cubren todo el tipo.
    nuevas = [fila[1:] for fila in filas
              if fila[0] is None or isinstance(fila[0], str)]
    return _cubre_columnas(nuevas, resto)


def _cubre_patrones(tipo, patrones):
    return _cubre_columnas([[p] for p in patrones], [tipo])


def _liga_subpatron(pat, tipo, amb, nodo, mutable=False):
    """Valida y liga un subpatron de forma recursiva.

    Un subpatron valido cubre todo el tipo: binding, comodin, struct con todos
    sus campos o `..`, tupla con todos sus elementos o `..`, o variante de
    enum/Option/Result con subpatrones anidados.
    """
    if pat is None:
        return
    if isinstance(pat, str):
        _declara_bind_enum(amb, pat, tipo, nodo, mutable)
        if _es_tipo_fn(tipo) and isinstance(tipo, tuple):
            nodo.attrs.setdefault('firmas_patron', {})[pat] = _firma_concreta(tipo)
        return
    if isinstance(pat, (tuple, list)) and pat and pat[0] == 'tuplepat':
        if not es_tupla(tipo):
            raise ErrorTipos('patron de tupla no corresponde a %s' % _nombre_tipo(tipo), nodo=nodo)
        _asegura_tipo(tipo, nodo)
        campos_t = list(tipo[2])
        _, p_binds, p_extends = pat
        binds_t = list(p_binds or [])
        if len(binds_t) > len(campos_t):
            raise ErrorTipos('patron de tupla espera %d variables, le das %d' % (
                len(campos_t), len(binds_t)), nodo=nodo)
        if len(binds_t) < len(campos_t) and not p_extends:
            raise ErrorTipos('falta el elemento %d en patron de tupla' % (
                len(binds_t) + 1), nodo=nodo)
        for i, sub in enumerate(binds_t):
            _liga_subpatron(sub, campos_t[i], amb, nodo, mutable)
        return
    if isinstance(pat, (tuple, list)) and pat and pat[0] == 'structpat':
        _, p_nombre, p_binds, p_extends = pat
        struct_tv = _info_struct_match(tipo, nodo)
        if struct_tv is None:
            raise ErrorTipos('patron de struct %s no corresponde a %s' % (
                p_nombre, _nombre_tipo(tipo)), nodo=nodo)
        base_s, tv_nombre, campos_s = struct_tv
        if p_nombre != base_s:
            raise ErrorTipos('patron de struct %s no corresponde a %s' % (
                p_nombre, tv_nombre), nodo=nodo)
        binds = list(p_binds)
        parcial = ('..', None) in binds or p_extends
        if ('..', None) in binds:
            binds = [b for b in binds if b != ('..', None)]
        _liga_campos_patron(binds, parcial, campos_s, tv_nombre, amb, nodo, mutable)
        return
    if isinstance(pat, (tuple, list)) and pat and pat[0] == 'enum':
        if len(pat) != 5:
            raise ErrorTipos('patron de variante invalido', nodo=nodo)
        _, p_enum, p_var, p_forma, p_binds = pat
        enum_tv = _info_enum_tipo(tipo, nodo)
        if enum_tv is None:
            raise ErrorTipos('patron %s::%s no corresponde a %s' % (
                p_enum, p_var, _nombre_tipo(tipo)), nodo=nodo)
        base_enum, info = enum_tv
        tv_nombre = _nombre_tipo(tipo)
        if p_enum != base_enum:
            if p_enum not in ENUMS and p_enum not in ENUM_PLANTILLAS:
                raise ErrorTipos('enum desconocido en patron: %s' % p_enum, nodo=nodo)
            raise ErrorTipos('patron %s::%s no corresponde a %s' % (
                p_enum, p_var, tv_nombre), nodo=nodo)
        vdef = info['variantes'].get(p_var)
        if vdef is None:
            raise ErrorTipos('%s no tiene la variante %s' % (
                tv_nombre, p_var), nodo=nodo)
        _liga_patron_enum(vdef, tv_nombre, p_var, p_forma, p_binds,
                          amb, nodo, mutable)
        return
    if (isinstance(pat, (tuple, list)) and len(pat) == 2
            and isinstance(pat[0], str)
            and pat[0] in ('Some', 'None', 'Ok', 'Err')):
        variante, sub = pat
        if variante in ('Some', 'None'):
            if not _es_option(tipo):
                raise ErrorTipos('patron %s no corresponde a %s' % (
                    variante, _nombre_tipo(tipo)), nodo=nodo)
            if variante == 'None':
                if sub is not None:
                    raise ErrorTipos('el patron None no liga variables', nodo=nodo)
                return
            _liga_subpatron(sub, tipo[1], amb, nodo, mutable)
            return
        if not _es_result(tipo):
            raise ErrorTipos('patron %s no corresponde a %s' % (
                variante, _nombre_tipo(tipo)), nodo=nodo)
        _liga_subpatron(sub, tipo[1] if variante == 'Ok' else tipo[2],
                        amb, nodo, mutable)
        return
    if isinstance(pat, (tuple, list)):
        raise ErrorTipos('patron de variante no corresponde a %s' % _nombre_tipo(tipo), nodo=nodo)
    raise ErrorTipos('patron %r no corresponde a %s' % (pat, _nombre_tipo(tipo)), nodo=nodo)


def _liga_patron_parametro(p, tipo_p, amb):
    pat = p.attrs.get('patron')
    if pat is None:
        return
    tipo_orig = p.attrs['tipo']
    if _es_ref(tipo_orig) or (isinstance(tipo_orig, dict) and 'ref' in tipo_orig):
        raise ErrorTipos('patron no permitido en parametro de referencia', nodo=p)
    if _patron_tiene_variante(pat, True):
        raise ErrorTipos('patron refutable no permitido en parametro', nodo=p)
    _liga_subpatron(pat, tipo_p, amb, p, bool(p.attrs.get('mutable', False)))


def _liga_patron_enum(vdef, enum_nombre, variante, forma_pat, binds, amb_arm, nodo,
                      mutable=False):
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
        if forma_pat == 'tupla':
            raise ErrorTipos('el patron %s::%s no usa argumentos posicionales' % (
                enum_nombre, variante), nodo=nodo)
        return
    if forma == 'tupla':
        if forma_pat != 'tupla':
            raise ErrorTipos('el patron %s::%s usa argumentos posicionales' % (enum_nombre, variante), nodo=nodo)
        if len(binds) > len(campos) or (len(binds) < len(campos) and not parcial):
            raise ErrorTipos('patron %s::%s espera %d variables, le das %d' % (
                enum_nombre, variante, len(campos), len(binds)), nodo=nodo)
        for (_, ct), var in zip(campos, binds):
            _liga_subpatron(var, ct, amb_arm, nodo, mutable)
        return
    if forma_pat != 'struct':
        raise ErrorTipos('el patron %s::%s usa { campo: variable }' % (enum_nombre, variante), nodo=nodo)
    _liga_campos_patron(binds, parcial, dict(campos),
                        '%s::%s' % (enum_nombre, variante), amb_arm, nodo, mutable)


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
            _marca_movida_expr(expr, ct, amb)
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
            _marca_movida_expr(expr, defs[cn], amb)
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


_VEC_MUTANTES = frozenset(('push', 'pop', 'set', 'clear', 'reverse', 'sort',
                            'sort_by', 'insert', 'remove', 'extend', 'free', 'retain'))
_BUF_MUTANTES = frozenset(('push_str', 'push', 'clear', 'set_str', 'free'))
_MAPA_MUTANTES = frozenset(('insertar', 'meter', 'quitar'))


def _tipos_visibles(amb):
    """Mapa nombre -> tipo de los ambitos visibles, del mas cercano al mas lejano."""
    cadena = []
    a = amb
    while a is not None:
        cadena.append(a)
        a = a.padre
    locales = {}
    for a in reversed(cadena):
        locales.update(a.vars)
    return locales


def _metodo_presta_mut(fn, locales):
    """Tipo de mutacion del receptor de un metodo: 'propio', 'builtin' o None."""
    if fn.kind != 'campo':
        return None
    nombre = fn.attrs['nombre']
    tb = _tipo_expr_rapido(fn.attrs['base'], locales)
    tipo_base = None
    if _es_struct_generico(tb):
        tipo_base = tb[1]
    elif isinstance(tb, str):
        tipo_base = tb
    if tipo_base is not None:
        clave = tipo_base + '_' + nombre
        if clave in FUNCIONES:
            ps = FUNCIONES[clave][1]
            if ps and _es_ref(ps[0]) and bool(ps[0][1]):
                return 'propio'
        plantilla = PLANTILLAS.get(clave)
        if plantilla is not None:
            ps = plantilla.attrs['params']
            if ps:
                tp0 = ps[0].attrs['tipo']
                if isinstance(tp0, dict) and tp0.get('ref') is not None and tp0.get('mut'):
                    return 'propio'
    if _es_vec_builtin(tb):
        entrada = VEC_METODOS.get(nombre)
        if entrada is not None and entrada[0] in _VEC_MUTANTES:
            return 'builtin'
    if _es_buf_builtin(tb):
        entrada = BUF_METODOS.get(nombre)
        if entrada is not None and entrada[0] in _BUF_MUTANTES:
            return 'builtin'
    if _es_mapa_builtin(tb) and nombre in _MAPA_MUTANTES:
        return 'builtin'
    if _es_canal_builtin(tb) and nombre == 'enviar':
        return 'builtin'
    if _es_atomico_builtin(tb) and nombre in ('sumar', 'sumar_relajado',
                                               'guardar', 'guardar_liberar'):
        return 'builtin'
    if _es_mutex_builtin(tb) and nombre == 'guardar':
        return 'builtin'
    return None


def _vars_lambda(cuerpo, params, amb):
    """Nombres libres y asignados en el cuerpo de una lambda."""
    usos = []
    asignados = []
    locales = _tipos_visibles(amb)

    def anota(nombre, ligados, lista):
        if nombre not in ligados and nombre not in lista:
            lista.append(nombre)

    def anota_target(target, ligados):
        raiz = target
        while isinstance(raiz, Nodo) and raiz.kind in ('index', 'campo'):
            if raiz.kind == 'index':
                recorre_expr(raiz.attrs['indice'], ligados)
            raiz = raiz.attrs['base']
        if isinstance(raiz, Nodo) and raiz.kind == 'id':
            nombre = raiz.attrs['nombre']
            anota(nombre, ligados, usos)
            anota(nombre, ligados, asignados)

    def anota_metodo_mutante(fn, ligados):
        raiz = _raiz_expr(fn.attrs['base'])
        if raiz is None:
            return
        nombre = raiz.attrs['nombre']
        if nombre in ligados:
            return
        tipo_mut = _metodo_presta_mut(fn, locales)
        if tipo_mut == 'builtin':
            try:
                ad_m, _tp_m, ref_m = amb.resuelve(nombre)
            except ErrorTipos:
                return
            if ref_m is not None or not ad_m.es_mutable(nombre):
                return
        elif tipo_mut != 'propio':
            return
        anota(nombre, ligados, usos)
        anota(nombre, ligados, asignados)

    def recorre_expr(n, ligados):
        if not isinstance(n, Nodo):
            if isinstance(n, (list, tuple)):
                for x in n:
                    recorre_expr(x, ligados)
            return
        k = n.kind
        if k == 'id':
            anota(n.attrs['nombre'], ligados, usos)
            return
        if k == 'lambda':
            sub = {p.attrs['nombre'] for p in n.attrs['params']}
            recorre_expr(n.attrs['cuerpo'], set(ligados) | sub)
            return
        if k == 'assign':
            anota_target(n.attrs['target'], ligados)
            recorre_expr(n.attrs['valor'], ligados)
            return
        if k == 'llamada' and n.attrs['fn'].kind == 'campo':
            anota_metodo_mutante(n.attrs['fn'], ligados)
        for v in n.attrs.values():
            recorre_expr(v, ligados)

    def recorre_sent(s, ligados):
        if not isinstance(s, Nodo):
            return
        k = s.kind
        if k == 'let':
            recorre_expr(s.attrs['valor'], ligados)
            if s.attrs.get('patron') is not None:
                ligados.update(nombres_patron(s.attrs['patron']))
            else:
                ligados.add(s.attrs['nombre'])
            return
        if k == 'assign':
            anota_target(s.attrs['target'], ligados)
            recorre_expr(s.attrs['valor'], ligados)
            return
        if k in ('exprstmt', 'return', 'assert', 'panic'):
            for key in ('valor', 'expr', 'cond', 'msg'):
                if key in s.attrs:
                    recorre_expr(s.attrs[key], ligados)
            return
        if k == 'bloque':
            sub = set(ligados)
            for h in s.attrs['sentencias']:
                recorre_sent(h, sub)
            return
        if k == 'if':
            recorre_expr(s.attrs['cond'], ligados)
            recorre_sent(s.attrs['si'], ligados)
            if s.attrs.get('no') is not None:
                recorre_sent(s.attrs['no'], ligados)
            return
        if k == 'while':
            recorre_expr(s.attrs['cond'], ligados)
            recorre_sent(s.attrs['cuerpo'], ligados)
            return
        if k == 'for':
            recorre_expr(s.attrs['ini'], ligados)
            recorre_expr(s.attrs['fin'], ligados)
            recorre_sent(s.attrs['cuerpo'], ligados | {s.attrs['var']})
            return
        if k == 'match':
            recorre_expr(s.attrs['valor'], ligados)
            for pat, cuerpo in s.attrs['brazos']:
                ligados_arm = set(ligados) | set(nombres_patron(pat))
                recorre_sent(cuerpo, ligados_arm)
            return
        if k == 'gpu':
            recorre_sent(s.attrs['cuerpo'], ligados)
            return

    base = {p.attrs['nombre'] for p in params}
    if isinstance(cuerpo, Nodo) and cuerpo.kind == 'bloque':
        recorre_sent(cuerpo, set(base))
    else:
        recorre_expr(cuerpo, set(base))
    return usos, asignados


def _comprueba_lambda(n, amb, esperado=None):
    params = n.attrs['params']
    vistos = set()
    tipos_p = []
    for p in params:
        pn = p.attrs['nombre']
        if pn in vistos:
            raise ErrorTipos('parametro duplicado en lambda: %s' % pn, nodo=p)
        vistos.add(pn)
        tp = p.attrs['tipo']
        _asegura_tipo(tp, p)
        _valida_tipo_concreto(tp, p, 'lambda parametro %s' % pn)
        if _array_tiene_largo_abierto(tp):
            raise ErrorTipos('lambda parametro %s: array necesita longitud fija ([T; N])' % pn, nodo=p)
        p.attrs['tipo'] = tp
        tipos_p.append(tp)
    usos, asignados = _vars_lambda(n.attrs['cuerpo'], params, amb)
    capturas = []
    prestamos_captura = []
    for nombre in usos:
        try:
            _amb_dest, tp, ref = amb.resuelve(nombre)
        except ErrorTipos:
            continue
        if ref is not None:
            raise ErrorTipos('no se puede capturar un prestamo en una closure: %s' % nombre, nodo=n)
        if _tipo_tiene_refs(tp) and not _es_ref(tp):
            raise ErrorTipos('no se puede capturar un struct con referencias en una closure: %s (lifetime no verificable)' % nombre, nodo=n)
        nodo_decl = _amb_dest.decl_nodos.get(nombre)
        celda_mut = bool(nodo_decl is not None and nodo_decl.attrs.get('celda_mut'))
        asigna = nombre in asignados
        if asigna:
            if not _amb_dest.es_mutable(nombre):
                raise ErrorTipos('no se puede mutar una variable capturada inmutable: %s (usa mut)' % nombre, nodo=n)
            if not celda_mut and nodo_decl is not None:
                nodo_decl.attrs['celda_mut'] = True
                for caps_prev in nodo_decl.attrs.get('lambdas_captura', []):
                    for idx_cap, cap_prev in enumerate(caps_prev):
                        if cap_prev[0] == nombre:
                            caps_prev[idx_cap] = (cap_prev[0], cap_prev[1], True)
        por_ref = asigna or celda_mut
        if por_ref:
            _comprueba_conflicto_prestamo(amb, _amb_dest, nombre, asigna, n,
                                          incluir_closure=False)
            prestamos_captura.append((_amb_dest, nombre, asigna))
        capturas.append((nombre, tp, por_ref))
        if nodo_decl is not None:
            nodo_decl.attrs.setdefault('lambdas_captura', []).append(capturas)
    _PRESTAMOS_CAPTURA[id(n)] = prestamos_captura
    n.attrs.pop('prestamos_captura', None)
    amb_lam = Ambito(amb)
    amb_lam.limite_lambda = amb_lam
    for p, tp in zip(params, tipos_p):
        amb_lam.declara(p.attrs['nombre'], tp, p.attrs.get('mutable', False))
        _marca_closure_param_fn(amb_lam, p.attrs['nombre'], tp, p.attrs.get('tipo'))
    cuerpo = n.attrs['cuerpo']
    RETORNO_ACTUAL.append(None)
    try:
        if isinstance(cuerpo, Nodo) and cuerpo.kind == 'bloque':
            RETORNO_INFERIDO.append(None)
            try:
                comprueba_bloque(cuerpo, amb_lam, '$INF')
                ret = RETORNO_INFERIDO[-1] or 'void'
            finally:
                RETORNO_INFERIDO.pop()
        else:
            ret = comprueba_expr(cuerpo, amb_lam)
            if ret is None:
                ret = 'void'
    finally:
        RETORNO_ACTUAL.pop()
    tid = _tipo_fn(ret, tipos_p)
    n.attrs['ret'] = ret
    n.attrs['capturas'] = capturas
    n.attrs['tipo'] = tid
    n.attrs['firma_fn'] = _firma_concreta(tid)
    _LAMBDA_N[0] += 1
    nombre = '__gen_lam%d' % _LAMBDA_N[0]
    while nombre in _NOMBRES_FN or nombre in FUNCIONES:
        _LAMBDA_N[0] += 1
        nombre = '__gen_lam%d' % _LAMBDA_N[0]
    _NOMBRES_FN.add(nombre)
    n.attrs['nombre'] = nombre
    n.attrs['env_tipo'] = '__env_lambda%d' % _LAMBDA_N[0]
    synth = Nodo('fn', span=n.span, nombre=nombre, receptor=None, genericos=[],
                 params=params, ret=ret, cuerpo=cuerpo, capturas=capturas,
                 es_lambda=True, env_tipo=n.attrs['env_tipo'])
    _LAMBDAS.append(synth)
    return tid


def _sustituye_largos_array(t, largos):
    if _es_array(t):
        elem = _sustituye_largos_array(t.get('array'), largos)
        n = t.get('n')
        if n is None:
            try:
                n = next(largos)
            except StopIteration:
                n = None
        return {'array': elem, 'n': n}
    if isinstance(t, tuple):
        return tuple(_sustituye_largos_array(x, largos) for x in t)
    if isinstance(t, dict):
        return {k: _sustituye_largos_array(v, largos) for k, v in t.items()}
    return t


def _unifica_array_abierto(patron, real, largos, desc, nodo):
    if _es_array(patron):
        if not _es_array(real):
            raise ErrorTipos('%s: esperaba %s, das %s' % (
                desc, _nombre_tipo(patron), _nombre_tipo(real)), nodo=nodo)
        _unifica_array_abierto(patron.get('array'), real.get('array'),
                               largos, desc, nodo)
        n_pat = patron.get('n')
        n_real = real.get('n')
        if n_pat is None:
            if n_real is None:
                raise ErrorTipos('%s: array sin longitud concreta en %s' % (
                    desc, _nombre_tipo(real)), nodo=nodo)
            largos.append(n_real)
        elif n_pat != n_real:
            raise ErrorTipos('%s: esperaba %s, das %s' % (
                desc, _nombre_tipo(patron), _nombre_tipo(real)), nodo=nodo)
        return
    if isinstance(patron, tuple) and isinstance(real, tuple) and len(patron) == len(real):
        for a, b in zip(patron, real):
            if _array_tiene_largo_abierto(a):
                _unifica_array_abierto(a, b, largos, desc, nodo)
            elif not _compatible(a, b):
                raise ErrorTipos('%s: esperaba %s, das %s' % (
                    desc, _nombre_tipo(patron), _nombre_tipo(real)), nodo=nodo)
        return
    if not _compatible(patron, real):
        raise ErrorTipos('%s: esperaba %s, das %s' % (
            desc, _nombre_tipo(patron), _nombre_tipo(real)), nodo=nodo)


def _retornos_candidatos(cuerpo):
    if isinstance(cuerpo, Nodo) and cuerpo.kind != 'bloque':
        return [cuerpo]
    res = []

    def rec(x):
        if isinstance(x, Nodo):
            if x.kind == 'lambda':
                return
            if x.kind == 'return':
                v = x.attrs.get('valor')
                if v is not None:
                    res.append(v)
                return
            for v in x.attrs.values():
                rec(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                rec(v)

    rec(cuerpo)
    return res


def _tipo_expr_array(e, pmap, tpl=None):
    """Infiere el tipo concreto de una expresion a partir de los parametros ya
    especializados. Cubre los casos que pueden aportar la longitud de un array
    abierto (id, index, campo, arraylit, llamada) y literales escalares."""
    if not isinstance(e, Nodo):
        return None
    k = e.kind
    if k == 'num':
        return 'i32'
    if k == 'float':
        return e.attrs.get('tipo') or 'f32'
    if k == 'bool':
        return 'bool'
    if k == 'str':
        return 'str'
    if k == 'id':
        nombre = e.attrs.get('alias_de') or e.attrs.get('nombre')
        if nombre in pmap:
            return pmap[nombre]
        return None
    if k == 'index':
        tb = _tipo_expr_array(e.attrs.get('base'), pmap, tpl)
        if _es_array(tb):
            return tb.get('array')
        return None
    if k == 'campo':
        tb = _tipo_expr_array(e.attrs.get('base'), pmap, tpl)
        nombre = e.attrs.get('nombre')
        if isinstance(tb, str) and tb in ESTRUCTURAS:
            return ESTRUCTURAS[tb].get(nombre)
        if _es_struct_generico(tb):
            plantilla = STRUCT_PLANTILLAS.get(tb[1])
            if plantilla is not None:
                mapa = dict(zip(plantilla.attrs.get('genericos') or [], tb[2]))
                for cn, ct in plantilla.attrs['campos']:
                    if cn == nombre:
                        return _sustituir_tipo(ct, mapa)
        return None
    if k == 'arraylit':
        items = e.attrs.get('items') or []
        if not items:
            return None
        elem_tpl = tpl.get('array') if _es_array(tpl) else None
        te = None
        if elem_tpl is not None and not _array_tiene_largo_abierto(elem_tpl):
            te = elem_tpl
        if te is None:
            te = _tipo_expr_array(items[0], pmap, elem_tpl)
        if te is None:
            return None
        for it in items[1:]:
            ti = _tipo_expr_array(it, pmap, elem_tpl)
            if ti is not None and not _compatible(te, ti):
                return None
        return {'array': te, 'n': len(items)}
    if k == 'llamada':
        fn = e.attrs.get('fn')
        if fn is not None and fn.kind == 'id':
            nombre = fn.attrs.get('alias_de') or fn.attrs.get('nombre')
            if nombre in FUNCIONES:
                ret = FUNCIONES[nombre][0]
                if ret is not None and not _array_tiene_largo_abierto(ret):
                    return ret
            tf = pmap.get(nombre)
            if _es_tipo_fn(tf) and isinstance(tf, tuple):
                ret = tf[1]
                if ret is not None and not _array_tiene_largo_abierto(ret):
                    return ret
        return None
    return None


def _tipo_local_retorno(cuerpo, nombre, ret_tpl, pmap):
    def busca(x):
        if isinstance(x, Nodo):
            if x.kind == 'let' and x.attrs.get('nombre') == nombre:
                anot = x.attrs.get('tipo')
                if anot is not None and not _array_tiene_largo_abierto(anot):
                    return anot
                val = x.attrs.get('valor')
                if val is not None:
                    return _tipo_expr_array(val, pmap, ret_tpl)
                return None
            for v in x.attrs.values():
                r = busca(v)
                if r is not None:
                    return r
        elif isinstance(x, (list, tuple)):
            for v in x:
                r = busca(v)
                if r is not None:
                    return r
        return None

    return busca(cuerpo)


def _tipos_candidatos_retorno(cuerpo, ret_tpl, pmap):
    """Tipos de los valores return; None si alguno no se puede inferir."""
    tipos = []
    for e in _retornos_candidatos(cuerpo):
        if e.kind == 'id' and e.attrs.get('nombre') in pmap:
            t = pmap[e.attrs.get('nombre')]
        elif e.kind == 'id':
            t = _tipo_local_retorno(cuerpo, e.attrs.get('nombre'), ret_tpl, pmap)
        else:
            t = _tipo_expr_array(e, pmap, ret_tpl)
        if t is None:
            return None
        tipos.append(t)
    return tipos


def _array_retorno_concreto(plantilla, params_conc, esperado, nodo):
    nombre = plantilla.attrs['nombre']
    ret_tpl = plantilla.attrs['ret']
    if ret_tpl is None:
        return 'void'
    if not _array_tiene_largo_abierto(ret_tpl):
        return ret_tpl
    largos = []
    if (esperado is not None and _es_array(esperado)
            and not _array_tiene_largo_abierto(esperado)):
        _unifica_array_abierto(ret_tpl, esperado, largos,
                               '%s retorno' % nombre, nodo)
        return _sustituye_largos_array(ret_tpl, iter(largos))
    nombres = [p.attrs['nombre'] for p in plantilla.attrs['params']]
    pmap = dict(zip(nombres, params_conc))
    tipos = _tipos_candidatos_retorno(plantilla.attrs['cuerpo'], ret_tpl, pmap) or []
    if not tipos:
        compatibles = [p for p in params_conc
                       if _es_array(p) and not _array_tiene_largo_abierto(p)
                       and _compatible(ret_tpl, p)]
        unicos = {_clave_tipo(p): p for p in compatibles}
        if len(unicos) == 1:
            tipos = [list(unicos.values())[0]]
    if not tipos:
        raise ErrorTipos(
            '%s: no se puede inferir la longitud del retorno %s; usa [T; N] o anota el tipo esperado' % (
                nombre, _nombre_tipo(ret_tpl)), nodo=nodo)
    _unifica_array_abierto(ret_tpl, tipos[0], largos,
                           '%s retorno' % nombre, nodo)
    ret_conc = _sustituye_largos_array(ret_tpl, iter(largos))
    if _array_tiene_largo_abierto(ret_conc):
        raise ErrorTipos('%s: retorno array sin longitud concreta: %s' % (
            nombre, _nombre_tipo(ret_conc)), nodo=nodo)
    for t in tipos[1:]:
        if not _compatible(ret_conc, t):
            raise ErrorTipos('%s: retorno array inconsistente: %s vs %s' % (
                nombre, _nombre_tipo(ret_conc), _nombre_tipo(t)), nodo=nodo)
    return ret_conc


def _recolecta_arrays_concretos(t, out):
    if _es_array(t):
        elem = t.get('array')
        if t.get('n') is not None and not _array_tiene_largo_abierto(elem):
            out.append(t)
        _recolecta_arrays_concretos(elem, out)
    elif isinstance(t, tuple):
        for x in t:
            _recolecta_arrays_concretos(x, out)
    elif isinstance(t, dict):
        for v in t.values():
            _recolecta_arrays_concretos(v, out)


def _concreta_abiertos_con_pool(t, pool):
    if _es_array(t):
        elem = _concreta_abiertos_con_pool(t.get('array'), pool)
        n = t.get('n')
        if n is None:
            patron = {'array': elem, 'n': None}
            largo = None
            for p in pool:
                if not _es_array(p) or p.get('n') is None:
                    continue
                if not _compatible(patron, p):
                    continue
                if largo is None:
                    largo = p.get('n')
                elif largo != p.get('n'):
                    return {'array': elem, 'n': None}
            n = largo
        return {'array': elem, 'n': n}
    if isinstance(t, tuple):
        return tuple(_concreta_abiertos_con_pool(x, pool) for x in t)
    if isinstance(t, dict):
        return {k: _concreta_abiertos_con_pool(v, pool) for k, v in t.items()}
    return t


def _instancia_array_concreta(plantilla, params_conc, ret_conc):
    nombre = plantilla.attrs['nombre']
    clave = (nombre, tuple(_clave_tipo(p) for p in params_conc),
             _clave_tipo(ret_conc))
    if clave in _ESPECIALIZACIONES_ARRAY:
        spec_name = _ESPECIALIZACIONES_ARRAY[clave]
        ret_final = FUNCIONES.get(spec_name, (ret_conc, params_conc))[0]
        return spec_name, ret_final
    spec_name = '%s__arr_%s_ret_%s' % (
        nombre, '_'.join(_mangle_tipo(p) for p in params_conc) or 'sin',
        _mangle_tipo(ret_conc))
    base = spec_name
    n = 2
    while spec_name in _NOMBRES_FN or spec_name in FUNCIONES:
        spec_name = '%s_%d' % (base, n)
        n += 1
    _NOMBRES_FN.add(spec_name)
    _ESPECIALIZACIONES_ARRAY[clave] = spec_name
    FUNCIONES[spec_name] = (ret_conc, params_conc)
    spec = copy.deepcopy(plantilla)
    spec.attrs['nombre'] = spec_name
    spec.attrs['genericos'] = []
    spec.attrs.pop('plantilla_array', None)
    for p, pc in zip(spec.attrs['params'], params_conc):
        p.attrs['tipo'] = pc
    spec.attrs['ret'] = ret_conc
    ret_final = _comprueba_fn_especializada(spec, ret_conc)
    FUNCIONES[spec_name] = (ret_final, params_conc)
    _SPECS.append(spec)
    return spec_name, ret_final


def _valida_retornos_abiertos_plantilla(d):
    ret_tpl = d.attrs.get('ret')
    if not _es_array(ret_tpl) or not _array_tiene_largo_abierto(ret_tpl):
        return
    pmap = {p.attrs['nombre']: p.attrs['tipo'] for p in d.attrs.get('params') or []}
    tipos = _tipos_candidatos_retorno(d.attrs['cuerpo'], ret_tpl, pmap)
    if not tipos or len(tipos) < 2:
        return
    if any(_array_tiene_largo_abierto(t) for t in tipos):
        return
    base = tipos[0]
    for t in tipos[1:]:
        if not _compatible(base, t) and not _compatible(t, base):
            raise ErrorTipos('%s: retorno array inconsistente: %s vs %s' % (
                d.attrs['nombre'], _nombre_tipo(base), _nombre_tipo(t)), nodo=d)


def _tipos_callback_desde_cuerpo(cuerpo, cb_param, pmap):
    res = []
    locales = dict(pmap)

    def tipo_de(e):
        t = _tipo_expr_array(e, locales, None)
        if t is None:
            t = _tipo_expr_rapido(e, locales)
        return t

    def rec(x):
        if isinstance(x, Nodo):
            if x.kind == 'let':
                val = x.attrs.get('valor')
                anot = x.attrs.get('tipo')
                t = anot if anot is not None else None
                if (t is None or _array_tiene_largo_abierto(t)) and val is not None:
                    tv = tipo_de(val)
                    if tv is not None:
                        t = tv
                if t is not None:
                    locales[x.attrs.get('nombre')] = t
                if val is not None:
                    rec(val)
                return
            if x.kind == 'llamada':
                fn = x.attrs.get('fn')
                if fn is not None and fn.kind == 'id':
                    nombre = fn.attrs.get('alias_de') or fn.attrs.get('nombre')
                    if nombre == cb_param:
                        for a in x.attrs.get('args') or []:
                            t = tipo_de(a)
                            if t is not None and not _array_tiene_largo_abierto(t):
                                res.append(t)
                for v in x.attrs.values():
                    rec(v)
                return
            for v in x.attrs.values():
                rec(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                rec(v)

    rec(cuerpo)
    return res


def _especializa_array(plantilla, nodo, amb, esperado=None, self_tipo=None):
    nombre = plantilla.attrs['nombre']
    args = nodo.attrs['args']
    params_ast = plantilla.attrs['params']
    params_tpl = [p.attrs['tipo'] for p in params_ast]
    self_conc = []
    if self_tipo is not None:
        if not params_ast or params_ast[0].attrs['nombre'] != 'self':
            raise ErrorTipos('%s.%s: metodo sin parametro self no soportado' % (
                _nombre_tipo(self_tipo), nombre.split('_', 1)[-1]), nodo=nodo)
        if len(args) != len(params_tpl) - 1:
            raise ErrorTipos('%s espera %d argumentos, le das %d' % (
                nombre, len(params_tpl) - 1, len(args)), nodo=nodo)
        largos_self = []
        _unifica_array_abierto(params_tpl[0], self_tipo, largos_self,
                               '%s self' % nombre, nodo)
        pc_self = _sustituye_largos_array(params_tpl[0], iter(largos_self))
        if _array_tiene_largo_abierto(pc_self):
            raise ErrorTipos('%s self: no se pudo concretar la longitud de %s' % (
                nombre, _nombre_tipo(pc_self)), nodo=nodo)
        self_conc.append(pc_self)
        inicio = 2
        params_pares = params_ast[1:]
        pares = list(zip(args, params_tpl[1:]))
    else:
        if len(args) != len(params_tpl):
            raise ErrorTipos('%s espera %d argumentos, le das %d' % (
                nombre, len(params_tpl), len(args)), nodo=nodo)
        inicio = 1
        params_pares = params_ast
        pares = list(zip(args, params_tpl))

    tipos_args = [comprueba_expr(arg, amb, pt) for arg, pt in pares]
    pendientes = {}
    for idx, (arg, pt) in enumerate(pares):
        if _es_tipo_fn(pt) and _array_tiene_largo_abierto(pt) and arg.kind == 'id':
            nombre_arg = arg.attrs.get('alias_de') or arg.attrs.get('nombre')
            if nombre_arg in _PLANTILLAS_ARRAY:
                pendientes[idx] = (arg, pt, nombre_arg, params_pares[idx].attrs['nombre'])
    slots_args = [None] * len(pares)
    for idx, ((arg, pt), ta) in enumerate(zip(pares, tipos_args)):
        if idx in pendientes:
            continue
        largos = []
        _unifica_array_abierto(pt, ta, largos, '%s arg %d' % (
            nombre, idx + inicio), arg)
        pc = _sustituye_largos_array(pt, iter(largos))
        if _array_tiene_largo_abierto(pc):
            raise ErrorTipos('%s arg %d: no se pudo concretar la longitud de %s' % (
                nombre, idx + inicio, _nombre_tipo(pc)), nodo=arg)
        slots_args[idx] = pc

    pool = []
    vistos_pool = set()

    def agrega_pool(tipos):
        for tipo in tipos:
            k = _clave_tipo(tipo)
            if k not in vistos_pool:
                vistos_pool.add(k)
                pool.append(tipo)

    inicial = []
    for pc in self_conc + [p for p in slots_args if p is not None]:
        _recolecta_arrays_concretos(pc, inicial)
    if (esperado is not None and _es_array(esperado)
            and not _array_tiene_largo_abierto(esperado)):
        _recolecta_arrays_concretos(esperado, inicial)
    agrega_pool(inicial)
    if pendientes and plantilla.attrs.get('cuerpo') is not None:
        pmap_parcial = {}
        for p, pc in zip(params_pares, slots_args):
            if pc is not None:
                pmap_parcial[p.attrs['nombre']] = pc
        extra = []
        for _idx, (_arg, _pt, _cb_name, cb_param) in pendientes.items():
            for t in _tipos_callback_desde_cuerpo(plantilla.attrs['cuerpo'],
                                                  cb_param, pmap_parcial):
                _recolecta_arrays_concretos(t, extra)
        agrega_pool(extra)

    for idx, (arg, pt, cb_name, _cb_param) in pendientes.items():
        pt_c = _concreta_abiertos_con_pool(pt, pool)
        if _array_tiene_largo_abierto(pt_c):
            raise ErrorTipos('%s arg %d: array sin longitud concreta en %s' % (
                nombre, idx + inicio, _nombre_tipo(pt)), nodo=arg)
        if not isinstance(pt_c, tuple) or len(pt_c) != 3 or pt_c[0] != 'fn':
            raise ErrorTipos('%s arg %d: esperaba funcion, das %s' % (
                nombre, idx + inicio, _nombre_tipo(pt)), nodo=arg)
        cb_tpl = _PLANTILLAS_ARRAY[cb_name]
        cb_params_ast = cb_tpl.attrs['params']
        if len(cb_params_ast) != len(pt_c[2]):
            raise ErrorTipos('%s arg %d: %s no coincide con la firma esperada' % (
                nombre, idx + inicio, cb_name), nodo=arg)
        params_cb = []
        for j, (p_cb, tipo_esp) in enumerate(zip(cb_params_ast, pt_c[2]), 1):
            largos_cb = []
            _unifica_array_abierto(p_cb.attrs['tipo'], tipo_esp, largos_cb,
                                   '%s arg %d: %s param %d' % (
                                       nombre, idx + inicio, cb_name, j), arg)
            p_conc = _sustituye_largos_array(p_cb.attrs['tipo'], iter(largos_cb))
            if _array_tiene_largo_abierto(p_conc):
                raise ErrorTipos('%s arg %d: no se pudo concretar %s(%s)' % (
                    nombre, idx + inicio, cb_name, _nombre_tipo(p_cb.attrs['tipo'])), nodo=arg)
            params_cb.append(p_conc)
        largos_ret = []
        _unifica_array_abierto(cb_tpl.attrs['ret'], pt_c[1], largos_ret,
                               '%s arg %d: %s retorno' % (nombre, idx + inicio, cb_name), arg)
        ret_cb = _sustituye_largos_array(cb_tpl.attrs['ret'], iter(largos_ret))
        if _array_tiene_largo_abierto(ret_cb):
            raise ErrorTipos('%s arg %d: retorno array sin longitud concreta en %s' % (
                nombre, idx + inicio, cb_name), nodo=arg)
        cb_spec, _cb_ret = _instancia_array_concreta(cb_tpl, params_cb, ret_cb)
        arg.attrs.pop('alias_de', None)
        arg.attrs['nombre'] = cb_spec
        slots_args[idx] = pt_c

    params_conc = self_conc + slots_args
    ret_tpl = plantilla.attrs['ret']
    ret_conc = _array_retorno_concreto(plantilla, params_conc, esperado, nodo)
    if _array_tiene_largo_abierto(ret_conc):
        raise ErrorTipos('%s: retorno array sin longitud concreta: %s' % (
            nombre, _nombre_tipo(ret_conc)), nodo=nodo)
    spec_name, ret_final = _instancia_array_concreta(plantilla, params_conc, ret_conc)
    nodo.attrs['fn'].attrs['nombre'] = spec_name
    nodo.attrs['tipo_ret'] = ret_final
    return ret_final


def _comprueba_ctor_buf(n, amb, base, variante):
    metodo = BUF_CONSTRUCTORES.get(variante)
    if metodo is None:
        raise ErrorTipos('%s no tiene el constructor %s' % (base, variante), nodo=n)
    args = n.attrs['args']
    if metodo == 'nuevo':
        if args:
            raise ErrorTipos('%s::%s no recibe argumentos' % (base, variante), nodo=n)
    else:
        if len(args) != 1:
            raise ErrorTipos('%s::%s espera 1 argumento, le das %d' % (
                base, variante, len(args)), nodo=n)
        t = comprueba_expr(args[0], amb, 'str')
        if t != 'str':
            raise ErrorTipos('%s::%s espera str, das %s' % (
                base, variante, _nombre_tipo(t)), nodo=n)
    n.attrs['builtin_ctor'] = {'kind': 'buf', 'metodo': metodo, 'tipo': base}
    n.attrs['tipo_ret'] = base
    return base


def _comprueba_ctor_vec(n, amb, fn):
    targs = fn.attrs.get('tipo_args') or []
    if len(targs) != 1:
        raise ErrorTipos('Vec necesita 1 argumento de tipo', nodo=n)
    elem = normaliza_tipo(targs[0], nodo=n)
    if elem not in ELEM_SFX:
        raise ErrorTipos('Vec<%s>: tipo de elemento no soportado (usa i32, str, f64 o f32)' %
                         _nombre_tipo(elem), nodo=n)
    tipo = ('struct', 'Vec', (elem,))
    _instancia_struct(tipo, n)
    variante = fn.attrs.get('variante')
    if variante not in ('nuevo', 'vacio'):
        raise ErrorTipos('Vec<%s> no tiene el constructor %s' % (
            _nombre_tipo(elem), variante), nodo=n)
    if n.attrs['args']:
        raise ErrorTipos('Vec<%s>::%s no recibe argumentos' % (
            _nombre_tipo(elem), variante), nodo=n)
    n.attrs['builtin_ctor'] = {'kind': 'vec', 'metodo': 'nuevo',
                               'tipo': tipo, 'elem': elem}
    n.attrs['tipo_ret'] = tipo
    return tipo


def _comprueba_metodo_vec(n, amb, tb, nombre_m):
    elem = tb[2][0]
    if elem not in ELEM_SFX:
        raise ErrorTipos('Vec<%s>: tipo de elemento no soportado (usa i32, str, f64 o f32)' %
                         _nombre_tipo(elem), nodo=n)
    entrada = VEC_METODOS.get(nombre_m)
    if entrada is None:
        raise ErrorTipos('Vec<%s> no tiene el metodo %s' % (
            _nombre_tipo(elem), nombre_m), nodo=n)
    canon, ret_kind, params = entrada
    if canon == 'join' and elem != 'str':
        raise ErrorTipos('Vec<%s>.%s: join solo existe para Vec<str>' % (
            _nombre_tipo(elem), nombre_m), nodo=n)
    args = n.attrs['args']
    if len(args) != len(params):
        raise ErrorTipos('Vec<%s>.%s espera %d argumentos, le das %d' % (
            _nombre_tipo(elem), nombre_m, len(params), len(args)), nodo=n)
    elem_out = None
    for i, (a, esp_kind) in enumerate(zip(args, params), 1):
        if esp_kind in ('CMP', 'MAPFN', 'PREDFN'):
            t = comprueba_expr(a, amb, None)
            if not _es_tipo_fn(t) or t == 'fn':
                raise ErrorTipos('Vec<%s>.%s arg %d: esperaba una funcion, das %s' % (
                    _nombre_tipo(elem), nombre_m, i, _nombre_tipo(t)), nodo=a)
            ret_f, ps_f = t[1], t[2]
            if esp_kind == 'CMP':
                esperado = ('fn', 'i32', (elem, elem))
                if not _compatible(esperado, t):
                    raise ErrorTipos('Vec<%s>.%s arg %d: esperaba %s, das %s' % (
                        _nombre_tipo(elem), nombre_m, i,
                        _nombre_tipo(esperado), _nombre_tipo(t)), nodo=a)
            elif esp_kind == 'MAPFN':
                if len(ps_f) != 1 or not _compatible(elem, ps_f[0]):
                    raise ErrorTipos('Vec<%s>.%s arg %d: esperaba fn(%s) -> T, das %s' % (
                        _nombre_tipo(elem), nombre_m, i,
                        _nombre_tipo(elem), _nombre_tipo(t)), nodo=a)
                elem_out = ret_f
            else:
                if len(ps_f) != 1 or not _compatible(elem, ps_f[0]) or not _compatible('bool', ret_f):
                    raise ErrorTipos('Vec<%s>.%s arg %d: esperaba fn(%s) -> bool, das %s' % (
                        _nombre_tipo(elem), nombre_m, i,
                        _nombre_tipo(elem), _nombre_tipo(t)), nodo=a)
        else:
            esperado = elem if esp_kind == 'T' else (tb if esp_kind == 'V' else esp_kind)
            t = comprueba_expr(a, amb, esperado)
            if not _compatible(esperado, t):
                raise ErrorTipos('Vec<%s>.%s arg %d: esperaba %s, das %s' % (
                    _nombre_tipo(elem), nombre_m, i,
                    _nombre_tipo(esperado), _nombre_tipo(t)), nodo=a)
    if canon == 'sum' and elem not in ('i32', 'f64', 'f32'):
        raise ErrorTipos('Vec<%s>.sum: suma solo para Vec<i32>, Vec<f64> o Vec<f32>' % (
            _nombre_tipo(elem),), nodo=n)
    if canon == 'map' and elem_out not in ELEM_SFX:
        raise ErrorTipos('Vec<%s>.map: tipo de resultado no soportado %s (usa i32, str, f64 o f32)' % (
            _nombre_tipo(elem), _nombre_tipo(elem_out)), nodo=n)
    if ret_kind == 'VO':
        ret = ('struct', 'Vec', (elem_out,))
        _instancia_struct(ret, n)
    else:
        ret = elem if ret_kind == 'T' else (tb if ret_kind == 'V' else ret_kind)
    if canon == 'free':
        _marca_consumido_expr(n.attrs['fn'].attrs['base'], amb, n)
    n.attrs['builtin_metodo'] = {'kind': 'vec', 'tipo': tb,
                                 'metodo': canon, 'elem': elem,
                                 'elem_out': elem_out}
    fn = n.attrs['fn']
    fn.attrs['nombre'] = 'Vec_' + canon
    n.attrs['tipo_ret'] = ret
    return ret


def _comprueba_ctor_canal(n, amb, fn):
    targs = fn.attrs.get('tipo_args') or []
    if len(targs) != 1:
        raise ErrorTipos('Canal necesita 1 argumento de tipo', nodo=n)
    elem = normaliza_tipo(targs[0], nodo=n)
    if elem not in ('i32', 'str', 'f64', 'f32'):
        raise ErrorTipos('Canal<%s>: elemento no soportado (i32, str, f64 o f32)' %
                         _nombre_tipo(elem), nodo=n)
    tipo = ('struct', 'Canal', (elem,))
    _instancia_struct(tipo, n)
    variante = fn.attrs.get('variante')
    if variante != 'nuevo':
        raise ErrorTipos('Canal<%s> no tiene el constructor %s' % (_nombre_tipo(elem), variante), nodo=n)
    if n.attrs['args']:
        raise ErrorTipos('Canal<%s>::nuevo no recibe argumentos' % _nombre_tipo(elem), nodo=n)
    n.attrs['builtin_ctor'] = {'kind': 'canal', 'metodo': 'nuevo',
                               'tipo': tipo, 'elem': elem}
    n.attrs['tipo_ret'] = tipo
    return tipo


def _comprueba_metodo_canal(n, amb, tb, nombre_m):
    elem = tb[2][0]
    args = n.attrs['args']
    if nombre_m == 'enviar':
        if len(args) != 1:
            raise ErrorTipos('Canal<%s>.enviar espera 1 argumento, le das %d' % (
                _nombre_tipo(elem), len(args)), nodo=n)
        t = comprueba_expr(args[0], amb, elem)
        if not _compatible(elem, t):
            raise ErrorTipos('Canal<%s>.enviar: esperaba %s, das %s' % (
                _nombre_tipo(elem), _nombre_tipo(elem), _nombre_tipo(t)), nodo=args[0])
        n.attrs['builtin_metodo'] = {'kind': 'canal', 'tipo': tb,
                                     'metodo': 'enviar', 'elem': elem}
        n.attrs['fn'].attrs['nombre'] = 'Canal_enviar'
        n.attrs['tipo_ret'] = 'void'
        return 'void'
    if nombre_m == 'recibir':
        if args:
            raise ErrorTipos('Canal<%s>.recibir no recibe argumentos' %
                             _nombre_tipo(elem), nodo=n)
        n.attrs['builtin_metodo'] = {'kind': 'canal', 'tipo': tb,
                                     'metodo': 'recibir', 'elem': elem}
        n.attrs['fn'].attrs['nombre'] = 'Canal_recibir'
        n.attrs['tipo_ret'] = elem
        return elem
    raise ErrorTipos('Canal<%s> no tiene el metodo %s' % (
        _nombre_tipo(elem), nombre_m), nodo=n)


def _comprueba_ctor_atomico(n, amb, fn):
    targs = fn.attrs.get('tipo_args') or []
    if len(targs) != 1:
        raise ErrorTipos('Atomico necesita 1 argumento de tipo', nodo=n)
    elem = normaliza_tipo(targs[0], nodo=n)
    if elem != 'i32':
        raise ErrorTipos('Atomico<%s>: solo Atomico<i32> soportado por ahora' %
                         _nombre_tipo(elem), nodo=n)
    tipo = ('struct', 'Atomico', (elem,))
    _instancia_struct(tipo, n)
    variante = fn.attrs.get('variante')
    if variante != 'nuevo':
        raise ErrorTipos('Atomico<i32> no tiene el constructor %s' % variante, nodo=n)
    args = n.attrs['args']
    if len(args) != 1:
        raise ErrorTipos('Atomico<i32>::nuevo espera 1 argumento, le das %d' % len(args), nodo=n)
    t = comprueba_expr(args[0], amb, elem)
    if not _compatible(elem, t):
        raise ErrorTipos('Atomico<i32>::nuevo: esperaba i32, das %s' % _nombre_tipo(t), nodo=args[0])
    n.attrs['builtin_ctor'] = {'kind': 'atomico', 'metodo': 'nuevo',
                               'tipo': tipo, 'elem': elem}
    n.attrs['tipo_ret'] = tipo
    return tipo


def _comprueba_metodo_atomico(n, amb, tb, nombre_m):
    elem = tb[2][0]
    args = n.attrs['args']
    if nombre_m in ('sumar', 'sumar_relajado', 'guardar', 'guardar_liberar'):
        if len(args) != 1:
            raise ErrorTipos('Atomico<%s>.%s espera 1 argumento, le das %d' % (
                _nombre_tipo(elem), nombre_m, len(args)), nodo=n)
        t = comprueba_expr(args[0], amb, elem)
        if not _compatible(elem, t):
            raise ErrorTipos('Atomico<%s>.%s: esperaba %s, das %s' % (
                _nombre_tipo(elem), nombre_m, _nombre_tipo(elem), _nombre_tipo(t)), nodo=args[0])
        n.attrs['builtin_metodo'] = {'kind': 'atomico', 'tipo': tb,
                                     'metodo': nombre_m, 'elem': elem}
        n.attrs['fn'].attrs['nombre'] = 'Atomico_' + nombre_m
        n.attrs['tipo_ret'] = 'void'
        return 'void'
    if nombre_m in ('cargar', 'cargar_relajado', 'cargar_adquirir'):
        if args:
            raise ErrorTipos('Atomico<%s>.%s no recibe argumentos' % (
                _nombre_tipo(elem), nombre_m), nodo=n)
        n.attrs['builtin_metodo'] = {'kind': 'atomico', 'tipo': tb,
                                     'metodo': nombre_m, 'elem': elem}
        n.attrs['fn'].attrs['nombre'] = 'Atomico_' + nombre_m
        n.attrs['tipo_ret'] = elem
        return elem
    raise ErrorTipos('Atomico<%s> no tiene el metodo %s' % (
        _nombre_tipo(elem), nombre_m), nodo=n)


def _comprueba_expr(n, amb, esperado=None):
    k = n.kind
    if k == 'lambda':
        return _comprueba_lambda(n, amb, esperado)
    if k == 'ref':
        raise ErrorTipos('un prestamo solo se permite en let local', nodo=n)
    if k == 'spawn':
        e_sp = n.attrs['expr']
        if e_sp.kind != 'llamada' or e_sp.attrs['fn'].kind != 'id' or len(e_sp.attrs['args']) > 1:
            raise ErrorTipos('spawn: se soporta spawn de funcion sin argumentos o con 1 argumento i32', nodo=n)
        if e_sp.attrs['args']:
            t_sp = comprueba_expr(e_sp.attrs['args'][0], amb, 'i32')
            if not _compatible('i32', t_sp):
                raise ErrorTipos('spawn: el argumento debe ser i32, das %s' % _nombre_tipo(t_sp), nodo=n)
        ret_sp = comprueba_expr(e_sp, amb)
        if ret_sp != 'i32':
            raise ErrorTipos('spawn: la funcion debe devolver i32 (devuelve %s)' % _nombre_tipo(ret_sp), nodo=n)
        n.attrs['tipo_ret'] = '__tarea'
        return '__tarea'
    if k == 'await':
        t_aw = comprueba_expr(n.attrs['expr'], amb)
        if t_aw != '__tarea':
            raise ErrorTipos('await necesita una tarea de spawn, das %s' % _nombre_tipo(t_aw), nodo=n)
        if n.attrs['expr'].kind == 'id':
            amb.marca_movido(n.attrs['expr'].attrs['nombre'])
        n.attrs['tipo_ret'] = 'i32'
        return 'i32'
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
    if k == 'ifexpr':
        tc = comprueba_expr(n.attrs['cond'], amb)
        if tc != 'bool':
            raise ErrorTipos('if de expresion: condicion debe ser bool, das %s' %
                             _nombre_tipo(tc), nodo=n.attrs['cond'])
        def _snap_mov():
            r = {}
            aa = amb
            while aa:
                r[aa] = set(aa.movidos)
                aa = aa.padre
            return r

        def _rest_mov(sn):
            for aa, ss in sn.items():
                aa.movidos.clear()
                aa.movidos.update(ss)

        s0 = _snap_mov()
        ts = comprueba_expr(n.attrs['si'], amb, esperado)
        _marca_movida_expr(n.attrs['si'], ts, amb)
        s1 = _snap_mov()
        _rest_mov(s0)
        tn = comprueba_expr(n.attrs['no'], amb, esperado)
        _marca_movida_expr(n.attrs['no'], tn, amb)
        s2 = _snap_mov()
        if ts != tn:
            raise ErrorTipos('if de expresion: ramas de tipos distintos (%s y %s)' % (
                _nombre_tipo(ts), _nombre_tipo(tn)), nodo=n)
        _rest_mov({aa: s1.get(aa, set()) | s2.get(aa, set()) for aa in s0})
        n.attrs['tipo'] = ts
        return ts
    if k == 'interp':
        partes = n.attrs['partes']
        for idx in range(len(partes)):
            pt = partes[idx]
            tpt = comprueba_expr(pt, amb)
            if tpt == 'i32':
                partes[idx] = Nodo('llamada', span=pt.span,
                                   fn=Nodo('id', span=pt.span, nombre='to_str'),
                                   args=[pt])
                tpt = 'str'
            elif tpt != 'str':
                raise ErrorTipos('interpolacion: solo str o i32, das %s' %
                                 _nombre_tipo(tpt), nodo=pt)
        if len(partes) == 1:
            unica = partes[0]
            n.kind = unica.kind
            n.attrs = dict(unica.attrs)
            return 'str'
        actual = partes[0]
        for pt2 in partes[1:]:
            actual = Nodo('binop', span=n.span, op='+', izq=actual, der=pt2)
        n.kind = 'binop'
        n.attrs = dict(actual.attrs)
        return 'str'
    if k == 'id':
        nombre = n.attrs['nombre']
        try:
            amb_dest, tipo, ref = amb.resuelve(nombre)
        except ErrorTipos:
            if nombre in CONSTANTES:
                tpc, vc_nodo = CONSTANTES[nombre]
                n.kind = vc_nodo.kind
                n.attrs = copy.deepcopy(vc_nodo.attrs)
                return tpc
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
                if _es_ref(ret) or any(_es_ref(p) for p in params):
                    raise ErrorTipos('funcion con referencias no se puede usar como valor: ' + nombre, nodo=n)
                return _tipo_fn(ret, params)
            raise
        if amb.esta_movido(nombre):
            raise ErrorTipos('uso despues de mover: %s' % nombre, nodo=n)
        if ref is not None:
            dest_amb, dest_nombre, es_mut, proy_ref = ref
            otros = amb.prestamos_activos(dest_amb, dest_nombre, ignorar=nombre)
            conflictos = [(m, nr) for m, nr, pr in otros
                          if not _proyecciones_disjuntas(pr, proy_ref)]
            if conflictos and (es_mut or any(m for m, _ in conflictos)):
                raise ErrorTipos('prestamo conflictivo: %s' % dest_nombre, nodo=n)
            if amb.es_ref_indirecta(nombre):
                n.attrs['ref_indirect'] = True
            else:
                n.attrs['alias_de'] = dest_nombre
            return tipo
        if any(m for m, _nr, _pr in amb.prestamos_activos(amb_dest, nombre)):
            raise ErrorTipos('no se puede leer una variable con prestamo mutable activo: %s' % nombre, nodo=n)
        return tipo
    if k == 'binop':
        ti = comprueba_expr(n.attrs['izq'], amb)
        td = comprueba_expr(n.attrs['der'], amb)
        op = n.attrs['op']
        if op == '??':
            if not (_es_option(ti) or _es_result(ti)):
                raise ErrorTipos('?? necesita Option o Result a la izquierda, das %s' % _nombre_tipo(ti), nodo=n)
            interior = ti[1]
            if not _compatible(interior, td):
                raise ErrorTipos('??: el valor por defecto debe ser %s, das %s' % (
                    _nombre_tipo(interior), _nombre_tipo(td)), nodo=n.attrs['der'])
            n.attrs['tipo_operando'] = ti
            n.attrs['tipo'] = interior
            return interior
        if op in ('+', '-', '*', '/', '%', '<<', '>>', '&', '|', '^'):
            if op == '+' and ti == 'str' and td == 'str':
                return 'str'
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
            if _es_tipo_fn(ti):
                raise ErrorTipos('no se pueden comparar valores fn')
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
        if fn.kind == 'id' and fn.attrs['nombre'] in MATH_FN \
                and fn.attrs['nombre'] not in _NOMBRES_FN:
            return _comprueba_math(n, amb, fn.attrs['nombre'])
        if fn.kind == 'enumvar':
            base_ctor = fn.attrs['enum']
            if _es_buf_builtin(base_ctor):
                return _comprueba_ctor_buf(n, amb, base_ctor, fn.attrs['variante'])
            if base_ctor == 'Vec' and 'Vec' in STRUCT_PLANTILLAS \
                    and STRUCT_PLANTILLAS['Vec'].attrs.get('builtin_stdlib'):
                return _comprueba_ctor_vec(n, amb, fn)
            if base_ctor == 'Canal' and 'Canal' in STRUCT_PLANTILLAS \
                    and STRUCT_PLANTILLAS['Canal'].attrs.get('builtin_stdlib'):
                return _comprueba_ctor_canal(n, amb, fn)
            if base_ctor == 'Atomico' and 'Atomico' in STRUCT_PLANTILLAS \
                    and STRUCT_PLANTILLAS['Atomico'].attrs.get('builtin_stdlib'):
                return _comprueba_ctor_atomico(n, amb, fn)
            if base_ctor == 'Mutex' and 'Mutex' in STRUCT_PLANTILLAS \
                    and STRUCT_PLANTILLAS['Mutex'].attrs.get('builtin_stdlib'):
                return _comprueba_ctor_mutex(n, amb, fn)
            if base_ctor == 'Mapa' and 'Mapa' in STRUCT_PLANTILLAS \
                    and STRUCT_PLANTILLAS['Mapa'].attrs.get('builtin_stdlib'):
                return _comprueba_ctor_mapa(n, amb, fn)
            return _prepara_enumctor(n, amb, fn.attrs['enum'], fn.attrs['variante'],
                                     n.attrs['args'], 'tupla',
                                     fn.attrs.get('tipo_args'), esperado)
        if fn.kind == 'campo':
            base = fn.attrs['base']
            nombre_m = fn.attrs['nombre']
            tb = comprueba_expr(base, amb)
            if base.kind == 'id' and nombre_m in _METODOS_MUTANTES:
                try:
                    _ad_m, _tp_m, _rf_m = amb.resuelve(base.attrs['nombre'])
                except ErrorTipos:
                    _ad_m = None
                if _ad_m is not None and _rf_m is None and amb.prestamos_activos(
                        _ad_m, base.attrs['nombre']):
                    raise ErrorTipos('prestamo conflictivo: %s (el metodo %s lo modifica)' % (
                        base.attrs['nombre'], nombre_m), nodo=n)
            if tb == 'str':
                return _comprueba_metodo_str(n, amb, nombre_m)
            if _es_vec_builtin(tb):
                return _comprueba_metodo_vec(n, amb, tb, nombre_m)
            if _es_canal_builtin(tb):
                return _comprueba_metodo_canal(n, amb, tb, nombre_m)
            if _es_atomico_builtin(tb):
                return _comprueba_metodo_atomico(n, amb, tb, nombre_m)
            if _es_mutex_builtin(tb):
                return _comprueba_metodo_mutex(n, amb, tb, nombre_m)
            if _es_mapa_builtin(tb):
                return _comprueba_metodo_mapa(n, amb, tb, nombre_m)
            generico = _es_struct_generico(tb)
            tipo_base = None
            if generico:
                _asegura_tipo(tb, base)
                tipo_base = tb[1]
            elif isinstance(tb, str):
                tipo_base = tb
            if (not _es_option(tb) and not _es_result(tb) and tipo_base is not None
                    and not (generico and tipo_base in ENUM_PLANTILLAS)):
                try:
                    tf_campo = _tipo_campo_lvalue(tb, nombre_m, fn)
                except ErrorTipos:
                    tf_campo = None
                if tf_campo is not None and _es_tipo_fn(tf_campo):
                    if not isinstance(tf_campo, tuple):
                        raise ErrorTipos('no se conoce la firma del campo fn: %s' % nombre_m, nodo=fn)
                    _, ret_fn, params_fn = tf_campo
                    _comprueba_args_concretos(nombre_m, n.attrs['args'], params_fn, amb, n)
                    n.attrs['campo_fn'] = True
                    n.attrs['firma_callee'] = _firma_concreta(tf_campo)
                    ret_final = ret_fn or 'void'
                    n.attrs['tipo_ret'] = ret_final
                    return ret_final
            if _es_option(tb) or _es_result(tb):
                raise ErrorTipos('acceso a campo o metodo de %s no soportado' % _nombre_tipo(tb), nodo=fn)
            if tipo_base is None:
                raise ErrorTipos('acceso a campo o metodo de %s no soportado' % _nombre_tipo(tb), nodo=fn)
            clave = tipo_base + '_' + nombre_m
            args = n.attrs['args']
            if clave in _PLANTILLAS_ARRAY:
                return _especializa_array(_PLANTILLAS_ARRAY[clave], n, amb, esperado,
                                          self_tipo=tb)
            if clave in PLANTILLAS:
                plantilla = PLANTILLAS[clave]
                params_t = plantilla.attrs['params']
                if not params_t or params_t[0].attrs['nombre'] != 'self':
                    raise ErrorTipos('%s.%s: metodo generico sin self no soportado' % (
                        _nombre_tipo(tb), nombre_m), nodo=fn)
                if len(args) != len(params_t) - 1:
                    raise ErrorTipos('%s.%s espera %d argumentos, le das %d' % (
                        _nombre_tipo(tb), nombre_m, len(params_t) - 1, len(args)), nodo=n)
                n.attrs['_genericos_plantilla'] = list(plantilla.attrs.get('genericos') or [])
                tmp_g = []
                try:
                    arg_tipos = _comprueba_args_genericos_ref(
                        '%s.%s' % (_nombre_tipo(tb), nombre_m), args, params_t[1:], amb, n, tmp_g)
                finally:
                    for amb_tmp in reversed(tmp_g):
                        amb_tmp.prestamos.pop()
                _, ret_final = _instancia_generica(plantilla, n, [tb] + arg_tipos, esperado)
                n.attrs.pop('_genericos_plantilla', None)
                n.attrs['tipo_ret'] = ret_final
                return ret_final
            if clave in FUNCIONES:
                ret, params_m = FUNCIONES[clave]
                _ref_self = bool(params_m) and _es_ref(params_m[0]) and _compatible(params_m[0][2], tb)
                if not params_m or not (_compatible(params_m[0], tb) or _ref_self):
                    raise ErrorTipos('%s.%s: metodo sin parametro self no soportado' % (
                        _nombre_tipo(tb), nombre_m), nodo=fn)
                _prestado = False
                _b = fn.attrs['base']
                if _ref_self:
                    n.attrs['self_ref'] = (bool(params_m[0][1]), params_m[0][2])
                    if params_m[0][1] and _b.kind == 'id' and not amb.es_mutable(_b.attrs['nombre']):
                        raise ErrorTipos('%s.%s: prestamo mutable de variable inmutable: %s (usa mut)' % (
                            _nombre_tipo(tb), nombre_m, _b.attrs['nombre']), nodo=fn)
                    if _b.kind in ('id', 'campo', 'index'):
                        if _es_ref(ret or 'void'):
                            try:
                                _ad_b, _raiz_b, _tb_b, _proy_b = _tipo_lvalue_ref(_b, amb)
                                _marca_celda_decl(_ad_b, _raiz_b)
                            except ErrorTipos:
                                pass
                        elif params_m[0][1]:
                            n.attrs.setdefault('ref_args', []).append(
                                {'idx': -1, 'param_mut': True,
                                 'target': _b, 'origen': 'self'})
                    if _b.kind == 'id':
                        try:
                            _ad, _tpb, _rfb = amb.resuelve(_b.attrs['nombre'])
                        except ErrorTipos:
                            _ad = None
                            _rfb = None
                        if _ad is not None and _rfb is None:
                            _comprueba_conflicto_prestamo(amb, _ad, _b.attrs['nombre'],
                                                          bool(params_m[0][1]), fn)
                            _ad.prestamos.append((_ad, _b.attrs['nombre'], bool(params_m[0][1]), '__self', ()))
                            _prestado = True
                try:
                    _comprueba_args_concretos('%s.%s' % (_nombre_tipo(tb), nombre_m), args,
                                              params_m[1:], amb, n,
                                              marca_celda=_es_ref(ret or 'void'))
                finally:
                    if _prestado:
                        _ad.prestamos.pop()
                fn.attrs['nombre'] = clave
                if _es_buf_builtin(tb) and nombre_m in _METODOS_CONSUMEN:
                    _marca_consumido_expr(base, amb, n)
                n.attrs['tipo_ret'] = ret or 'void'
                return ret or 'void'
            if isinstance(tb, str) and tb in ESTRUCTURAS:
                raise ErrorTipos('%s no tiene el metodo %s' % (tb, nombre_m), nodo=fn)
            if generico and tipo_base in ENUM_PLANTILLAS:
                raise ErrorTipos('%s no tiene el metodo %s' % (
                    _nombre_tipo(tb), nombre_m), nodo=fn)
            raise ErrorTipos('acceso a campo o metodo de %s no soportado' % _nombre_tipo(tb), nodo=fn)
        if fn.kind != 'id':
            tf = comprueba_expr(fn, amb)
            if _es_tipo_fn(tf):
                if not isinstance(tf, tuple):
                    raise ErrorTipos('no se conoce la firma de la expresion fn', nodo=fn)
                _, ret_fn, params_fn = tf
                _comprueba_args_concretos('<expresion>', n.attrs['args'], params_fn, amb, n)
                n.attrs['firma_callee'] = _firma_concreta(tf)
                ret_final = ret_fn or 'void'
                n.attrs['tipo_ret'] = ret_final
                return ret_final
            raise ErrorTipos('solo se llaman funciones por nombre')
        nombre = fn.attrs['nombre']
        try:
            t_var = amb.busca(nombre)
        except ErrorTipos:
            t_var = None
        if t_var is not None:
            if amb.esta_movido(nombre):
                raise ErrorTipos('uso despues de mover: %s' % nombre, nodo=fn)
            if not _es_tipo_fn(t_var):
                raise ErrorTipos('%s no es una funcion' % nombre, nodo=fn)
            if not isinstance(t_var, tuple):
                raise ErrorTipos('no se conoce la firma del parametro fn: ' + nombre)
            _, ret_fn, params_fn = t_var
            _comprueba_args_concretos(nombre, n.attrs['args'], params_fn, amb, n)
            n.attrs['firma_callee'] = _firma_concreta(t_var)
            ret_final = ret_fn or 'void'
            n.attrs['tipo_ret'] = ret_final
            return ret_final
        if nombre in ('Some', 'Ok', 'Err'):
            return _comprueba_constructor(n, amb, nombre, esperado)
        if nombre == 'None':
            raise ErrorTipos('None no es una funcion; usa None sin parentesis', nodo=n)
        if nombre in _PLANTILLAS_ARRAY:
            return _especializa_array(_PLANTILLAS_ARRAY[nombre], n, amb, esperado)
        if nombre in PLANTILLAS:
            plantilla = PLANTILLAS[nombre]
            args = n.attrs['args']
            if len(args) != len(plantilla.attrs['params']):
                raise ErrorTipos('%s espera %d argumentos, le das %d' % (
                    nombre, len(plantilla.attrs['params']), len(args)))
            n.attrs['_genericos_plantilla'] = list(plantilla.attrs.get('genericos') or [])
            tmp_g = []
            try:
                arg_tipos = _comprueba_args_genericos_ref(
                    nombre, args, plantilla.attrs['params'], amb, n, tmp_g)
            finally:
                for amb_tmp in reversed(tmp_g):
                    amb_tmp.prestamos.pop()
            _, ret_final = _instancia_generica(plantilla, n, arg_tipos, esperado)
            n.attrs.pop('_genericos_plantilla', None)
            n.attrs['tipo_ret'] = ret_final
            return ret_final
        if nombre in ('ventana_abrir','frame_limpiar','dibujar_rectangulo','dibujar_circulo','presentar','tiempo_ms','tecla_pulsada','raton_x','raton_y','raton_boton','buffer_crear','buffer_escribir','instancias_dibujar','compute_lanzar','indirect_dibujar','gfx_fps','gpu_vram_mb','gpu_uso_pct','gpu_nombre','cuda_init','cuda_malloc','cuda_memcpy','cuda_kernel','cuda_sync','vulkan_init','dx12_init','webgl_init','webgpu_init','opengl_init','metal_init','rocm_init','physx_init','physx_step','rt_init','rt_trace','audio_init','audio_play'): 
            for a in n.attrs.get('args', []):
                comprueba_expr(a, amb)
            if nombre in ('frame_limpiar','dibujar_rectangulo','dibujar_circulo','buffer_escribir','instancias_dibujar','compute_lanzar','indirect_dibujar'):
                n.attrs['tipo_ret'] = 'void'
                return 'void'
            if nombre == 'gfx_fps':
                n.attrs['tipo_ret'] = 'f32'
                return 'f32'
            n.attrs['tipo_ret'] = 'i32'
            return 'i32'
        if nombre not in FUNCIONES:
            raise ErrorTipos('funcion no declarada: ' + nombre)
        if nombre == 'println':
            args = n.attrs['args']
            if not args or comprueba_expr(args[0], amb) != 'str':
                raise ErrorTipos('println necesita un str primero')
            # El formato debe ser literal: una cadena dinamica como formato
            # permitiria usar conversiones %s/%n (o %n con el objetivo de
            # escribas) y leera mas argumentos de los que hay.
            primero = args[0]
            n_args = len(args) - 1
            if n_args > 0 and primero.kind != 'str':
                raise ErrorTipos(
                    'println con varios argumentos exige una cadena de formato literal',
                    nodo=primero)
            for a in args[1:]:
                ta = comprueba_expr(a, amb)
                if ta not in _TIPOS_ESCALARES:
                    raise ErrorTipos('println no admite %s' % _nombre_tipo(ta), nodo=a)
            if primero.kind == 'str':
                formato = primero.attrs['valor']
                # Especificadores de C: solo {} es valido. %s/%n/%d/%p/etc se
                # rechazan porque el argumento no es una conversion de GENESIS.
                espec = re.findall(r'%(?:[%0-9.*\-+ #lhzjt]*[a-zA-Z%])',
                                   formato.replace('%%', ''))
                if espec:
                    raise ErrorTipos(
                        'println usa especificadores de C (%s): solo {} se soporta'
                        % ', '.join(espec), nodo=primero)
                placeholders = formato.count('{}')
                if placeholders != n_args:
                    if n_args == 0:
                        raise ErrorTipos(
                            'println con un solo argumento no admite {}', nodo=primero)
                    raise ErrorTipos(
                        'println tiene %d argumentos y %d placeholders {}'
                        % (n_args, placeholders), nodo=primero)
            n.attrs['tipo_ret'] = 'void'
            return 'void'
        ret, params = FUNCIONES[nombre]
        _comprueba_args_concretos(nombre, n.attrs['args'], params, amb, n,
                                  marca_celda=_es_ref(ret or 'void'))
        ret_final = ret or 'void'
        n.attrs['tipo_ret'] = ret_final
        return ret_final
    if k == 'tuplelit':
        items = n.attrs['items']
        esperados = None
        if esperado is not None:
            if not es_tupla(esperado):
                raise ErrorTipos('tupla no corresponde a %s' % _nombre_tipo(esperado), nodo=n)
            if len(esperado[2]) != len(items):
                raise ErrorTipos('tupla espera %d elementos, das %d' % (
                    len(esperado[2]), len(items)), nodo=n)
            esperados = esperado[2]
        tipos = []
        for i, it in enumerate(items):
            esp = esperados[i] if esperados is not None else None
            t = comprueba_expr(it, amb, esp)
            if esp is not None and not _compatible(esp, t):
                raise ErrorTipos('tupla elemento %d: esperaba %s, das %s' % (
                    i + 1, _nombre_tipo(esp), _nombre_tipo(t)), nodo=it)
            _marca_movida_expr(it, t, amb)
            tipos.append(t)
        tipo = ('struct', '__tupla%d' % len(items), tuple(tipos))
        _instancia_struct(tipo, n)
        n.attrs['tipo'] = tipo
        return tipo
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

                for cn, ce in n.attrs['campos']:
                    if cn not in campos_tpl:
                        raise ErrorTipos('%s no tiene el campo %s' % (base, cn), nodo=n)
                    patron = _sustituir_tipo(campos_tpl[cn], mapa)
                    exp_ce = None if _tiene_marcador(patron) else normaliza_tipo(patron)
                    tc = comprueba_expr(ce, amb, exp_ce)
                    _unifica_tipo(patron, tc, enlaces, '%s.%s' % (base, cn), ce)
                    _marca_movida_expr(ce, tc, amb)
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
                ft_c = definidos[cn]
                if _es_ref(ft_c):
                    _comprueba_campo_ref(n, cn, ce, ft_c, amb)
                    continue
                tc = comprueba_expr(ce, amb, ft_c)
                if tc != ft_c:
                    raise ErrorTipos('%s.%s es %s, das %s' % (
                        display, cn, _nombre_tipo(ft_c), _nombre_tipo(tc)), nodo=n)
                _marca_movida_expr(ce, ft_c, amb)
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
        _marca_movida_expr(n.attrs['items'][0], t0, amb)
        for it in n.attrs['items'][1:]:
            t_it = comprueba_expr(it, amb, esp_elem or t0)
            if t_it != t0:
                raise ErrorTipos('array con elementos de distinto tipo')
            _marca_movida_expr(it, t_it, amb)
        return {'array': t0, 'n': len(n.attrs['items'])}
    if k == 'index':
        _t_chain = _comprueba_lectura_cadena(n, amb)
        if _t_chain is not None:
            return _t_chain
        tb = comprueba_expr(n.attrs['base'], amb)
        ti = comprueba_expr(n.attrs['indice'], amb)
        if ti != 'i32':
            raise ErrorTipos('el indice debe ser i32')
        if _es_vec_builtin(tb):
            elem = tb[2][0]
            if elem not in ELEM_SFX:
                raise ErrorTipos('Vec<%s>: tipo de elemento no soportado' %
                                 _nombre_tipo(elem), nodo=n)
            n.attrs['builtin_index_vec'] = tb
            return elem
        if not isinstance(tb, dict) or 'array' not in tb:
            raise ErrorTipos('indexar algo que no es array: %s' % (tb,))
        idx, err = _eval_constante_i32(n.attrs['indice'])
        if err:
            raise ErrorTipos(err[0], nodo=err[1])
        if tb.get('n') is not None and idx is not None and (idx < 0 or idx >= tb['n']):
            raise ErrorTipos('indice %d fuera de limites para array[%d]' %
                             (idx, tb['n']), nodo=n)
        n.attrs['array_n'] = tb.get('n')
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
        _t_chain = _comprueba_lectura_cadena(n, amb)
        if _t_chain is not None:
            return _t_chain
        tb = comprueba_expr(n.attrs['base'], amb)
        nombre = n.attrs['nombre']
        if _es_option(tb) or _es_result(tb):
            raise ErrorTipos('acceso a campo o metodo de %s no soportado' % _nombre_tipo(tb), nodo=n)
        if _es_struct_generico(tb):
            _asegura_tipo(tb, n)
            clave_m = tb[1] + '_' + nombre
            if clave_m in PLANTILLAS:
                raise ErrorTipos('metodo generico como valor no soportado: %s.%s' % (
                    _nombre_tipo(tb), nombre), nodo=n)
            if tb[1] in ENUM_PLANTILLAS:
                raise ErrorTipos('acceso a campo o metodo de %s no soportado' % _nombre_tipo(tb), nodo=n)
            clave_tb = _clave_estructura(tb)
            if clave_tb not in ESTRUCTURAS:
                raise ErrorTipos('struct desconocido: %s' % _nombre_tipo(tb), nodo=n)
            if nombre not in ESTRUCTURAS[clave_tb]:
                raise ErrorTipos('%s no tiene el campo %s' % (_nombre_tipo(tb), nombre), nodo=n)
            ft_d = ESTRUCTURAS[clave_tb][nombre]
            if _es_ref(ft_d):
                n.attrs['campo_ref'] = ft_d
                return ft_d[2]
            return ft_d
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
        ft_d = ESTRUCTURAS[tb][nombre]
        if _es_ref(ft_d):
            n.attrs['campo_ref'] = ft_d
            return ft_d[2]
        return ft_d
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


def _comprueba_campo_ref(n, cn, ce, ft, amb):
    """Valida la inicializacion de un campo &T / &mut T de un literal struct.

    El prestamo queda pendiente en el literal (attrs['prestamos_campo']) y se
    liga a la variable que recibe el struct en let/asignacion.
    """
    esp_mut = bool(ft[1])
    base_t = ft[2]
    if ce.kind == 'ref':
        interno = ce.attrs['valor']
        cadena = _raiz_y_pasos_lvalue(interno)
        if cadena is None:
            raise ErrorTipos('campo %s: un campo %s se inicializa con &variable, &campo o &indice' % (
                cn, _nombre_tipo(ft)), nodo=ce)
        raiz_nodo, pasos = cadena
        objetivo = raiz_nodo.attrs['nombre']
        try:
            amb_destino, tipo_base, ref_destino = amb.resuelve(objetivo)
        except ErrorTipos:
            raise ErrorTipos('no declarado: %s' % objetivo, nodo=interno)
        if ref_destino is not None:
            raise ErrorTipos('no se puede prestar un prestamo: %s' % objetivo, nodo=ce)
        tipo_destino = _valida_pasos_lvalue(tipo_base, pasos, amb)
        proyeccion = _proyeccion_lvalue(pasos)
        es_mut = bool(ce.attrs.get('mutable'))
        if es_mut != esp_mut:
            raise ErrorTipos('campo %s: esperaba %s, das %s' % (
                cn, '&mut' if esp_mut else '&', '&mut' if es_mut else '&'), nodo=ce)
        if not _compatible(base_t, tipo_destino):
            raise ErrorTipos('campo %s: esperaba %s, das &%s' % (
                cn, _nombre_tipo(ft), _nombre_tipo(tipo_destino)), nodo=ce)
        if _fuera_de_lambda(amb, amb_destino):
            raise ErrorTipos('no se puede prestar una variable capturada en una closure: %s' % objetivo, nodo=ce)
        if es_mut and not amb.es_mutable(objetivo):
            raise ErrorTipos('prestamo mutable de variable inmutable: %s (usa mut)' % objetivo, nodo=ce)
        _comprueba_conflicto_prestamo(amb, amb_destino, objetivo, es_mut, ce, proyeccion=proyeccion)
        _marca_celda_decl(amb_destino, objetivo)
        _PRESTAMOS_CAMPO.setdefault(id(n), []).append(
            (amb_destino, objetivo, es_mut, proyeccion))
        ce.attrs['alias_de'] = objetivo
        return
    if ce.kind == 'id':
        try:
            _ad, t_var, ref = amb.resuelve(ce.attrs['nombre'])
        except ErrorTipos:
            ref = None
        if ref is not None:
            dest_amb, dest_nombre, ref_mut, proy_ref = ref
            if dest_nombre == ce.attrs['nombre'] and dest_amb is _ad:
                raise ErrorTipos('campo %s: no se puede guardar un parametro prestamo en un struct (lifetime no verificable)' % cn, nodo=ce)
            if esp_mut and not ref_mut:
                raise ErrorTipos('campo %s: esperaba &mut, das un prestamo inmutable' % cn, nodo=ce)
            if not _compatible(base_t, t_var):
                raise ErrorTipos('campo %s: esperaba %s, das &%s' % (
                    cn, _nombre_tipo(ft), _nombre_tipo(t_var)), nodo=ce)
            _comprueba_conflicto_prestamo(amb, dest_amb, dest_nombre, esp_mut, ce,
                                          ignorar=ce.attrs['nombre'], proyeccion=proy_ref)
            _marca_celda_decl(dest_amb, dest_nombre)
            ce.attrs['alias_de'] = dest_nombre
            _PRESTAMOS_CAMPO.setdefault(id(n), []).append(
                (dest_amb, dest_nombre, esp_mut, proy_ref))
            return
    raise ErrorTipos('campo %s: un campo %s se inicializa con &variable, &campo, &indice o una variable prestamo' % (
        cn, _nombre_tipo(ft)), nodo=ce)


def comprueba_expr(n, amb, esperado=None):
    try:
        return _comprueba_expr(n, amb, esperado)
    except ErrorTipos as e:
        if e.linea is None:
            e.ubicar(n)
        raise



def _recolecta_ids(x, out):
    if isinstance(x, Nodo):
        if x.kind == 'id':
            _n = x.attrs.get('nombre')
            if _n:
                out.add(_n)
        for _v in x.attrs.values():
            _recolecta_ids(_v, out)
    elif isinstance(x, (list, tuple)):
        for _v in x:
            _recolecta_ids(_v, out)


def _recolecta_declarados(x, out):
    if isinstance(x, Nodo):
        if x.kind == 'let':
            _n = x.attrs.get('nombre')
            if _n:
                out.add(_n)
        for _v in x.attrs.values():
            _recolecta_declarados(_v, out)
    elif isinstance(x, (list, tuple)):
        for _v in x:
            _recolecta_declarados(_v, out)


def _filtra_prestamos_nll(amb, usados):
    """Caduca prestamos cuyo nombre de referencia ya no se usa en ningun ambito."""
    a = amb
    while a:
        a.prestamos = [pr for pr in a.prestamos
                       if pr[3] == pr[1] or pr[3] in usados]
        a.prestamos_closure = [pr for pr in a.prestamos_closure
                               if pr[3] == pr[1] or pr[3] in usados]
        a = a.padre


def comprueba_bloque(b, amb, tipo_ret, en_bucle=False, futuro=None):
    amb = Ambito(amb)
    termina = False
    futuro = set(futuro or ())
    sentencias = b.attrs['sentencias']
    ultimo = {}
    ids_de = []
    for i, s in enumerate(sentencias):
        acc = set()
        _recolecta_ids(s, acc)
        ids_de.append(acc)
        for nm in acc:
            ultimo[nm] = i
    vivos = set(futuro) | set(ultimo)
    for i, s in enumerate(sentencias):
        _filtra_prestamos_nll(amb, vivos)
        for nm in ids_de[i]:
            if ultimo.get(nm, -1) <= i and nm not in futuro:
                vivos.discard(nm)
        termina = comprueba_sentencia(s, amb, tipo_ret, en_bucle, vivos)
    return termina


def _tipo_campo_lvalue(tb, nombre, nodo):
    if _es_option(tb) or _es_result(tb):
        raise ErrorTipos('acceso a campo o metodo de %s no soportado' % _nombre_tipo(tb), nodo=nodo)
    if _es_struct_generico(tb):
        _asegura_tipo(tb, nodo)
        if tb[1] in ENUM_PLANTILLAS:
            raise ErrorTipos('acceso a campo o metodo de %s no soportado' % _nombre_tipo(tb), nodo=nodo)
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


def _fuera_de_lambda(amb, destino):
    """True si el ambito destino queda fuera de la lambda actual."""
    limite = amb.limite_lambda
    if limite is None:
        return False
    a = limite.padre
    while a:
        if a is destino:
            return True
        a = a.padre
    return False


def _origen_ref_llamada(valor, amb):
    """Devuelve (ambito, raiz, proyeccion) del lvalue que origina una referencia devuelta."""
    fn_l = valor.attrs.get('fn')
    if fn_l is None:
        return None
    args = valor.attrs.get('args') or []

    def desde(a):
        if a is None:
            return None
        if a.kind == 'llamada':
            return _origen_ref_llamada(a, amb)
        if a.kind == 'ref':
            ad, raiz, _t, proy = _tipo_lvalue_ref(a.attrs['valor'], amb)
            return ad, raiz, proy
        if a.kind == 'id':
            try:
                ad, _tv, ref = amb.resuelve(a.attrs['nombre'])
            except ErrorTipos:
                return None
            if ref is None:
                return ad, a.attrs['nombre'], ()
            da, dn, _mr, pr = ref
            return da, dn, pr
        if a.kind in ('campo', 'index'):
            ad, raiz, _t, proy = _tipo_lvalue_ref(a, amb)
            return ad, raiz, proy
        return None

    if fn_l.kind == 'id':
        oi = ORIGEN_REF_FN.get(fn_l.attrs['nombre'])
        if oi is None or not (0 <= oi < len(args)):
            return None
        return desde(args[oi])
    if fn_l.kind == 'campo':
        oi = ORIGEN_REF_FN.get(fn_l.attrs.get('nombre'))
        if oi is None:
            return None
        if oi == 0:
            return desde(fn_l.attrs['base'])
        if 0 < oi <= len(args):
            return desde(args[oi - 1])
    return None


def _origen_ref_retorno(nombre, ret, refs, nodo):
    """Valida el origen de una referencia devuelta y lo devuelve, o None.

    `refs` asocia cada parametro de referencia con su mutabilidad.
    """
    if not _es_ref(ret):
        return None
    if 'self' in refs:
        oref = 'self'
    else:
        refs_e = [nm for nm in refs if nm != 'self']
        if len(refs_e) != 1:
            raise ErrorTipos('%s: no se puede devolver una referencia: lifetime no verificable' %
                             nombre, nodo=nodo)
        oref = refs_e[0]
    if bool(ret[1]) and not refs.get(oref):
        raise ErrorTipos('%s: devuelve &mut pero el origen %s no es &mut' % (
            nombre, oref), nodo=nodo)
    return oref


def _ref_var_info(valor, amb):
    """Devuelve (ambito, tipo, ref) si `valor` es una variable de prestamo."""
    if not isinstance(valor, Nodo) or valor.kind != 'id':
        return None
    try:
        ad, tv, ref = amb.resuelve(valor.attrs['nombre'])
    except ErrorTipos:
        return None
    if ref is None:
        return None
    return ad, tv, ref


def _comprueba_let_prestamo(s, amb, anot=None):
    """Valida un prestamo local `let r = &x`, `&mut p.x` o `&mut a[i]`."""
    ref = s.attrs['valor']
    nombre_ref = s.attrs['nombre']
    interno = ref.attrs['valor']
    cadena = _raiz_y_pasos_lvalue(interno)
    if cadena is None:
        raise ErrorTipos('prestamo solo de una variable local (o de un campo o indice suyo)', nodo=ref)
    raiz_nodo, pasos = cadena
    objetivo = raiz_nodo.attrs['nombre']
    try:
        amb_destino, tipo_base, ref_destino = amb.resuelve(objetivo)
    except ErrorTipos:
        raise ErrorTipos('no declarado: %s' % objetivo, nodo=interno)
    if ref_destino is not None:
        raise ErrorTipos('no se puede prestar un prestamo: %s' % objetivo, nodo=ref)
    tipo_destino = _valida_pasos_lvalue(tipo_base, pasos, amb)
    if _tipo_tiene_refs(tipo_destino):
        raise ErrorTipos('no se puede prestar una variable que guarda referencias: %s (lifetime no verificable)' % objetivo, nodo=ref)
    proyeccion = _proyeccion_lvalue(pasos)
    if _fuera_de_lambda(amb, amb_destino):
        raise ErrorTipos('no se puede prestar una variable capturada en una closure: %s' % objetivo, nodo=ref)
    es_mut = bool(ref.attrs.get('mutable'))
    if anot is not None:
        if es_mut != bool(anot[1]):
            esperado = '&mut' if anot[1] else '&'
            raise ErrorTipos('let %s: tipo de prestamo no coincide con %s %s' % (
                nombre_ref, esperado, _nombre_tipo(anot[2])), nodo=s)
        if not _compatible(anot[2], tipo_destino):
            raise ErrorTipos('let %s: anotado %s, recibe &%s' % (
                nombre_ref, _nombre_tipo(anot), _nombre_tipo(tipo_destino)), nodo=s)
    if es_mut and not amb.es_mutable(objetivo):
        raise ErrorTipos('prestamo mutable de variable inmutable: %s (usa mut)' % objetivo, nodo=ref)
    _comprueba_conflicto_prestamo(amb, amb_destino, objetivo, es_mut, ref,
                                  proyeccion=proyeccion)
    amb.declara_prestamo(nombre_ref, tipo_destino, amb_destino, objetivo, es_mut,
                         proyeccion)
    s.attrs['es_referencia'] = True
    s.attrs['tipo_ref'] = ('ref', es_mut, tipo_destino)
    ref.attrs['alias_de'] = objetivo


def _quita_prestamos_ref(amb, nombre):
    """Elimina los prestamos vivos asociados al binding de referencia `nombre`."""
    a = amb
    while a:
        a.prestamos = [pr for pr in a.prestamos if pr[3] != nombre]
        a = a.padre


def _comprueba_rebinde_ref(s, target, amb):
    """Reasigna el binding de un parametro de referencia si es mutable.

    Distingue el rebinde (`r = &mut y` o `r = otro_ref`) de la escritura a
    traves del referente (`r = valor`, `r += 1`). Devuelve True si la
    asignacion era un rebinde (valido o con error); False si debe seguir el
    camino normal de escritura a traves del prestamo.
    """
    valor = s.attrs['valor']
    if target.kind != 'id' or s.attrs.get('op') != '=':
        return False
    nombre = target.attrs['nombre']
    try:
        amb_decl, tipo_base, ref = amb.resuelve(nombre)
    except ErrorTipos:
        return False
    if ref is None:
        return False
    _dest_amb, _dest_nombre, ref_mut, _dest_proy = ref
    binding_mut = amb.es_mutable(nombre)
    prestar = True
    if valor.kind == 'ref':
        if not binding_mut:
            raise ErrorTipos('variable inmutable: %s (usa mut)' % nombre, nodo=target)
        src_mut = bool(valor.attrs.get('mutable'))
        if src_mut != bool(ref_mut):
            esperado = '&mut' if ref_mut else '&'
            dado = '&mut' if src_mut else '&'
            raise ErrorTipos('rebinde de referencia %s: esperaba %s, das %s' % (
                nombre, esperado, dado), nodo=valor)
        src_amb, raiz, tipo_src, proy = _tipo_lvalue_ref(valor.attrs['valor'], amb)
        if not _compatible(tipo_base, tipo_src):
            raise ErrorTipos('rebinde de referencia %s: esperaba %s, das %s' % (
                nombre, _nombre_tipo(tipo_base), _nombre_tipo(tipo_src)), nodo=valor)
        if _fuera_de_lambda(amb, src_amb):
            raise ErrorTipos('no se puede prestar una variable capturada en una closure: %s' % raiz,
                             nodo=valor)
        if src_mut and not amb.es_mutable(raiz):
            raise ErrorTipos('prestamo mutable de variable inmutable: %s (usa mut)' % raiz,
                             nodo=valor)
        _comprueba_conflicto_prestamo(amb, src_amb, raiz, src_mut, valor,
                                      ignorar=nombre, proyeccion=proy)
        valor.attrs['alias_de'] = raiz
        src_dnom = raiz
    elif valor.kind == 'id':
        idn = valor.attrs['nombre']
        try:
            src_amb, tipo_src, src_ref = amb.resuelve(idn)
        except ErrorTipos:
            return False
        if src_ref is None:
            return False
        if not binding_mut:
            # Se conserva la copia de valor a traves de prestamos (&mut -> &mut).
            return False
        src_amb, src_dnom, src_mut, proy = src_ref
        if bool(src_mut) != bool(ref_mut):
            esperado = '&mut' if ref_mut else '&'
            dado = '&mut' if src_mut else '&'
            raise ErrorTipos('rebinde de referencia %s: esperaba %s, das %s' % (
                nombre, esperado, dado), nodo=valor)
        if not _compatible(tipo_base, tipo_src):
            raise ErrorTipos('rebinde de referencia %s: esperaba %s, das %s' % (
                nombre, _nombre_tipo(tipo_base), _nombre_tipo(tipo_src)), nodo=valor)
        if amb.esta_movido(idn):
            raise ErrorTipos('uso despues de mover: %s' % idn, nodo=valor)
        otros = amb.prestamos_activos(src_amb, src_dnom, ignorar=idn)
        conflictos = [(m, nr) for m, nr, pr in otros
                      if not _proyecciones_disjuntas(proy, pr)]
        if conflictos and (src_mut or any(m for m, _ in conflictos)):
            raise ErrorTipos('prestamo conflictivo: %s' % src_dnom, nodo=valor)
        prestar = not (src_amb is amb and src_dnom == idn and not proy)
        valor.attrs['alias_de'] = src_dnom
    else:
        return False
    _quita_prestamos_ref(amb_decl, nombre)
    if prestar:
        src_amb.prestamos.append((src_amb, src_dnom, src_mut, nombre, proy))
    amb_decl.referencias[nombre] = origen
    s.attrs['rebind_ref'] = True
    target.attrs['rebind_ref'] = True
    return True


def _comprueba_lvalue(target, amb):
    """Valida un destino asignable y devuelve (tipo, variable raiz).

    Reglas de propiedad: el destino debe ser una variable o una cadena de
    indices/campos sobre una variable. No hay destinos temporales; la mutacion
    exige que la raiz sea `mut` y que ningun prestamo activo solape con la
    proyeccion escrita (salvo el propio prestamo a traves del que se escribe).
    """
    cadena = _raiz_y_pasos_lvalue(target)
    if cadena is None:
        raise ErrorTipos('destino de asignacion no valido: solo variable, indice o campo', nodo=target)
    raiz_nodo, pasos = cadena
    nombre = raiz_nodo.attrs['nombre']
    try:
        amb_destino, tipo_base, ref = amb.resuelve(nombre)
    except ErrorTipos:
        if nombre in CONSTANTES:
            raise ErrorTipos('no se puede modificar la constante global: %s' % nombre,
                             nodo=target)
        raise
    if pasos and amb.esta_movido(nombre):
        raise ErrorTipos('uso despues de mover: %s' % nombre, nodo=target)
    if ref is not None:
        dest_amb, dest_nombre, es_mut, proy_ref = ref
        if not es_mut:
            raise ErrorTipos('no se puede modificar a traves de un prestamo inmutable: %s' % nombre, nodo=target)
        tipo = _valida_pasos_lvalue(tipo_base, pasos, amb)
        proy_full = tuple(proy_ref) + _proyeccion_lvalue(pasos)
        otros = amb.prestamos_activos(dest_amb, dest_nombre, ignorar=nombre)
        if any(not _proyecciones_disjuntas(pr, proy_full) for _m, _nr, pr in otros):
            raise ErrorTipos('prestamo mutable conflictivo: %s ya esta prestada' % dest_nombre, nodo=target)
        if amb.es_ref_indirecta(nombre):
            raiz_nodo.attrs['ref_indirect'] = True
        else:
            raiz_nodo.attrs['alias_de'] = dest_nombre
        return tipo, dest_nombre
    tipo = _valida_pasos_lvalue(tipo_base, pasos, amb, permitir_ref=True)
    ref_fin = None
    if pasos and pasos[-1][0] == 'campo':
        ref_fin = pasos[-1][2].attrs.get('campo_ref')
    for _k, _v, _nd in (pasos[:-1] if ref_fin is not None else pasos):
        if _nd.attrs.get('campo_ref') is not None:
            raise ErrorTipos('solo se puede escribir en el campo referenciado directamente: %s' % _v, nodo=target)
    if ref_fin is not None:
        if not ref_fin[1]:
            raise ErrorTipos('no se puede escribir a traves de un campo de referencia inmutable: %s' % pasos[-1][1], nodo=target)
        target.attrs['escritura_ref_campo'] = ref_fin
        return tipo, nombre
    proy = _proyeccion_lvalue(pasos)
    activos = amb.prestamos_activos(amb_destino, nombre)
    if any(not _proyecciones_disjuntas(pr, proy) for _m, _nr, pr in activos):
        raise ErrorTipos('no se puede modificar una variable prestada: %s' % nombre, nodo=target)
    return tipo, nombre


def _comprueba_brazo_match(cuerpo, amb, tipo_ret, en_bucle, futuro=None):
    if cuerpo.kind == 'bloque':
        return comprueba_bloque(cuerpo, amb, tipo_ret, en_bucle, futuro)
    return comprueba_sentencia(cuerpo, amb, tipo_ret, en_bucle, futuro)


def _snap_movidos(amb):
    r = {}
    a = amb
    while a:
        r[a] = set(a.movidos)
        a = a.padre
    return r


def _rest_movidos(sn):
    for a, ss in sn.items():
        a.movidos.clear()
        a.movidos.update(ss)


def _merge_movidos(s0, snaps):
    if not snaps:
        _rest_movidos(s0)
        return
    m = {a: set() for a in s0}
    for sn in snaps:
        for a in s0:
            m[a].update(sn.get(a, set()))
    _rest_movidos(m)


def _comprueba_brazo_match_rama(cuerpo, amb, amb_arm, tipo_ret, en_bucle,
                                 futuro, s0, snaps):
    _rest_movidos(s0)
    termina = _comprueba_brazo_match(cuerpo, amb_arm, tipo_ret, en_bucle, futuro)
    if not termina:
        snaps.append(_snap_movidos(amb))
    return termina


def _comprueba_sentencia(s, amb, tipo_ret, en_bucle=False, futuro=None):
    k = s.kind
    if k == 'let':
        valor = s.attrs['valor']
        anot = s.attrs.get('tipo')
        if s.attrs.get('patron') is not None:
            if anot is not None:
                _asegura_tipo(anot, s)
            t = comprueba_expr(valor, amb, anot)
            if anot is not None and not _compatible(anot, t):
                raise ErrorTipos('let tupla: anotado %s, recibe %s' % (
                    _nombre_tipo(anot), _nombre_tipo(t)), nodo=s)
            if _patron_tiene_variante(s.attrs['patron'], True):
                raise ErrorTipos('patron refutable no permitido en let', nodo=s)
            _marca_movida_expr(valor, t, amb)
            for nombre in nombres_patron(s.attrs['patron']):
                amb.comprueba_sin_sombra_prestada(nombre)
            _liga_subpatron(s.attrs['patron'], t, amb, s,
                            bool(s.attrs.get('mutable')))
            return False
        if valor.kind == 'ref':
            if s.attrs.get('mutable'):
                raise ErrorTipos('un prestamo se declara con let, no mut', nodo=s)
            if anot is not None:
                _asegura_tipo(anot, s)
                if not _es_ref(anot):
                    raise ErrorTipos('let %s: anotado %s, recibe &%s' % (
                        s.attrs['nombre'], _nombre_tipo(anot),
                        _nombre_tipo(comprueba_expr(valor, amb))), nodo=s)
                _valida_tipo_concreto(anot[2], s, 'let %s' % s.attrs['nombre'])
            _comprueba_let_prestamo(s, amb, anot)
            return False
        if anot is not None and _es_ref(anot) and valor.kind != 'llamada':
            _asegura_tipo(anot, s)
            raise ErrorTipos('un prestamo se inicializa con &variable', nodo=s)
        if anot is not None:
            _asegura_tipo(anot, s)
            if not isinstance(anot, str) and not _es_ref(anot) and _tipo_tiene_refs(anot):
                raise ErrorTipos('let %s: %s contiene referencias y no se puede guardar en un tipo compuesto (lifetime no verificable)' % (
                    s.attrs['nombre'], _nombre_tipo(anot)), nodo=s)
        t = comprueba_expr(valor, amb, anot)
        if anot is not None and not _compatible(anot, t):
            raise ErrorTipos('let %s: anotado %s, recibe %s' % (s.attrs['nombre'], _nombre_tipo(anot), _nombre_tipo(t)))
        if _es_ref(t) and valor.kind == 'llamada':
            if anot is not None and not _es_ref(anot) and not _compatible(anot, t):
                raise ErrorTipos('let %s: anotado %s, recibe %s' % (
                    s.attrs['nombre'], _nombre_tipo(anot), _nombre_tipo(t)), nodo=s)
            origen = _origen_ref_llamada(valor, amb)
            if origen is None:
                raise ErrorTipos('no se puede devolver una referencia: lifetime no verificable', nodo=valor)
            _ad_o, _raiz_o, _proy_o = origen
            if s.attrs.get('mutable'):
                raise ErrorTipos('un prestamo se declara con let, no mut', nodo=s)
            _marca_celda_decl(_ad_o, _raiz_o)
            amb.comprueba_sin_sombra_prestada(s.attrs['nombre'])
            amb.declara_prestamo(s.attrs['nombre'], t[2], _ad_o, _raiz_o,
                                 bool(t[1]), _proy_o)
            amb.indirectas.add(s.attrs['nombre'])
            s.attrs['es_ref_retorno'] = True
            s.attrs['tipo_ref'] = t
            return False
        _es_cierre_dest = _es_cierre_expr(valor, amb, t)
        _marca_movida_expr(valor, t, amb)
        if anot is not None and _es_array(anot) and _array_tiene_largo_abierto(anot):
            s.attrs['tipo'] = t
        firma = _firma_concreta(t)
        if firma is not None:
            s.attrs['firma_fn'] = firma
        amb.comprueba_sin_sombra_prestada(s.attrs['nombre'])
        amb.declara(s.attrs['nombre'], t, s.attrs.get('mutable', False), nodo=s)
        if _es_cierre_dest and _es_tipo_fn(t):
            amb.marca_closure(s.attrs['nombre'])
        for amb_d_cap, nom_cap, mut_cap in _PRESTAMOS_CAPTURA.get(id(valor), []):
            amb.prestamos_closure.append((amb_d_cap, nom_cap, mut_cap,
                                          s.attrs['nombre'], ()))
        _liga_prestamos_a_var(s, amb, s.attrs['nombre'], valor)
        if (isinstance(valor, Nodo) and valor.kind == 'id'
                and valor.attrs['nombre'] != s.attrs['nombre']
                and _tipo_tiene_refs(t) and not _es_ref(t)):
            _transfiere_prestamos(amb, valor.attrs['nombre'], s.attrs['nombre'])
        return False
    if k == 'assign':
        target = s.attrs['target']
        if _comprueba_rebinde_ref(s, target, amb):
            return False
        t, nombre = _comprueba_lvalue(target, amb)
        if not target.attrs.get('escritura_ref_campo') and not amb.es_mutable(nombre):
            _amb_r, _t_r, _ref_r = amb.resuelve(nombre)
            if not (_ref_r is not None and _ref_r[2]):
                raise ErrorTipos('variable inmutable: %s (usa mut)' % nombre)
        v = comprueba_expr(s.attrs['valor'], amb, t)
        if not _compatible(t, v):
            raise ErrorTipos('asigno %s a %s' % (_nombre_tipo(v), _nombre_tipo(t)))
        op = s.attrs.get('op')
        if op == '=':
            _es_cierre_val = _es_cierre_expr(s.attrs['valor'], amb, t)
            _marca_movida_expr(s.attrs['valor'], t, amb)
            amb.desmarca_movido(nombre)
            if target.kind == 'id' and _es_tipo_fn(t):
                if _es_cierre_val:
                    amb.marca_closure(nombre)
                else:
                    amb.borra_closure(nombre)
            if (not target.attrs.get('escritura_ref_campo')
                    and _tipo_tiene_refs(t) and not _es_ref(t)):
                _quita_prestamos_var(amb, nombre)
                _amb_h, _tp_h, _rf_h = amb.resuelve(nombre)
                _liga_prestamos_a_var(s, _amb_h, nombre, s.attrs['valor'])
                _val_a = s.attrs['valor']
                if (isinstance(_val_a, Nodo) and _val_a.kind == 'id'
                        and _val_a.attrs['nombre'] != nombre):
                    _transfiere_prestamos(amb, _val_a.attrs['nombre'], nombre)
        if op != '=':
            op_bin = op[0]
            if not (t == v and (t == 'i32' or (
                    t in ('f32', 'f64') and op_bin in ('+', '-', '*', '/')))):
                raise ErrorTipos('operacion %s entre %s y %s' % (
                    op_bin, _nombre_tipo(t), _nombre_tipo(v)), nodo=s)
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
        def _snap_mov():
            r = {}
            aa = amb
            while aa:
                r[aa] = set(aa.movidos)
                aa = aa.padre
            return r
        def _rest_mov(sn):
            for aa, ss in sn.items():
                aa.movidos.clear(); aa.movidos.update(ss)
        _s0 = _snap_mov()
        a = comprueba_bloque(s.attrs['si'], amb, tipo_ret, en_bucle, futuro)
        _s1 = _snap_mov()
        if s.attrs['no']:
            _rest_mov(_s0)
            b = comprueba_bloque(s.attrs['no'], amb, tipo_ret, en_bucle, futuro)
            _s2 = _snap_mov()
        else:
            b = False
            _s2 = _s0
        if a and b:
            pass
        elif a:
            _rest_mov(_s2 if s.attrs['no'] else _s0)
        elif s.attrs['no'] and b:
            _rest_mov(_s1)
        else:
            _m = {}
            for aa in _s0:
                _m[aa] = _s1.get(aa, set()) | _s2.get(aa, set())
            _rest_mov(_m)
        return a and b
    if k == 'while':
        _cond2 = copy.deepcopy(s.attrs['cond'])
        c = comprueba_expr(s.attrs['cond'], amb)
        if c != 'bool':
            raise ErrorTipos('la condicion del while es ' + _nombre_tipo(c))
        _s_exit1 = _snap_movidos(amb)
        fut_loop = set(futuro or ())
        _recolecta_ids(s.attrs['cond'], fut_loop)
        _recolecta_ids(s.attrs['cuerpo'], fut_loop)
        _dl = set()
        _recolecta_declarados(s.attrs['cuerpo'], _dl)
        fut_loop -= _dl
        _cuerpo2 = copy.deepcopy(s.attrs['cuerpo'])
        comprueba_bloque(s.attrs['cuerpo'], amb, tipo_ret, True, fut_loop)
        _s_after1 = _snap_movidos(amb)
        _rest_movidos(_s_after1)
        comprueba_expr(_cond2, amb)
        _s_exit2 = _snap_movidos(amb)
        comprueba_bloque(_cuerpo2, amb, tipo_ret, True, fut_loop)
        _s_after2 = _snap_movidos(amb)
        _merge_movidos(_s_exit1, [_s_exit1, _s_after1, _s_exit2, _s_after2])
        return False
    if k == 'for':
        ti = comprueba_expr(s.attrs['ini'], amb)
        tf = comprueba_expr(s.attrs['fin'], amb)
        if ti != 'i32' or tf != 'i32':
            raise ErrorTipos('el for necesita i32')
        amb2 = Ambito(amb)
        amb2.comprueba_sin_sombra_prestada(s.attrs['var'])
        amb2.declara(s.attrs['var'], 'i32')
        fut_loop = set(futuro or ())
        _recolecta_ids(s.attrs['cuerpo'], fut_loop)
        _dl = set()
        _recolecta_declarados(s.attrs['cuerpo'], _dl)
        _dl.add(s.attrs['var'])
        fut_loop -= _dl
        _s0 = _snap_movidos(amb2)
        _cuerpo2 = copy.deepcopy(s.attrs['cuerpo'])
        comprueba_bloque(s.attrs['cuerpo'], amb2, tipo_ret, True, fut_loop)
        _s1 = _snap_movidos(amb2)
        _rest_movidos(_s1)
        comprueba_bloque(_cuerpo2, amb2, tipo_ret, True, fut_loop)
        _s2 = _snap_movidos(amb2)
        _merge_movidos(_s0, [_s0, _s1, _s2])
        return False
    if k == 'gpu':
        # gpu(cuda)/gpu(tensor): los buffers (a, b, c) son simbolicos del kernel
        # y se validan con una forma canonica que se baja a IR.
        # rt { ... } es un bloque de host: si su cuerpo es valido para el
        # lenguaje se comprueba y se baja como host; si usa simbolos externos
        # (rt_bloque.gen historico) se valida como kernel GPU `rt` y se baja a IR.
        from gen_gpu_ir import describe_gpu_block, ErrorGpuIR
        unidad = s.attrs.get('unidad')
        if unidad == 'rt':
            try:
                comprueba_bloque(s.attrs['cuerpo'], Ambito(amb), tipo_ret, en_bucle, futuro)
                s.attrs['rt_valido'] = True
                return False
            except ErrorTipos:
                s.attrs['rt_valido'] = False
        try:
            desc = describe_gpu_block(s)
        except ErrorGpuIR as e:
            nodo = e.nodo or s
            if unidad == 'rt':
                raise ErrorTipos(
                    'rt: el bloque no es codigo de host valido ni un kernel GPU soportado: %s'
                    % e.mensaje, nodo=nodo)
            raise ErrorTipos(e.mensaje, nodo=nodo)
        s.attrs['gpu_desc'] = desc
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
        if _tipo_tiene_refs(tv) and not _es_ref(tv):
            raise ErrorTipos('match sobre un struct con referencias no soportado (lifetime no verificable)', nodo=s)
        s.attrs['tipo_valor'] = tv
        enum_tv = _info_enum_tipo(tv, s)
        if enum_tv is not None:
            base_enum, info = enum_tv
            tv_nombre = _nombre_tipo(tv)
            vistos = set()
            bloqueados = set()
            patrones = []
            hay_comodin = False
            todos_terminan = True
            _s0 = _snap_movidos(amb)
            _snaps = []
            for patron, cuerpo in s.attrs['brazos']:
                amb_arm = Ambito(amb)
                if hay_comodin:
                    raise ErrorTipos('rama despues del comodin _ en match', nodo=s)
                if patron == '_':
                    hay_comodin = True
                    patrones.append(patron)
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
                    anidada = _patron_tiene_variante(patron, False)
                    if p_var in bloqueados:
                        raise ErrorTipos('patron %s duplicado en match' % p_var, nodo=s)
                    if not anidada:
                        bloqueados.add(p_var)
                    vistos.add(p_var)
                    _liga_patron_enum(vdef, tv_nombre, p_var, p_forma, p_binds, amb_arm, s)
                    patrones.append(patron)
                elif isinstance(patron, (tuple, list)):
                    raise ErrorTipos('patron de variante no corresponde a %s' % tv_nombre, nodo=s)
                else:
                    raise ErrorTipos('patron %r no corresponde a %s' % (patron, tv_nombre), nodo=s)
                if not _comprueba_brazo_match_rama(cuerpo, amb, amb_arm, tipo_ret,
                                                   en_bucle, futuro, _s0, _snaps):
                    todos_terminan = False
            if not hay_comodin:
                faltan = [v for v in info['orden'] if v not in vistos]
                if faltan:
                    raise ErrorTipos('match no exhaustivo sobre %s: falta %s' % (
                        tv_nombre, ', '.join(faltan)), nodo=s)
                if not _cubre_patrones(tv, patrones):
                    raise ErrorTipos('match no exhaustivo sobre %s' % tv_nombre, nodo=s)
            _merge_movidos(_s0, _snaps)
            return todos_terminan
        if _es_option(tv) or _es_result(tv):
            es_opt = _es_option(tv)
            vistos = set()
            bloqueados = set()
            patrones = []
            hay_comodin = False
            todos_terminan = True
            _s0 = _snap_movidos(amb)
            _snaps = []
            for patron, cuerpo in s.attrs['brazos']:
                amb_arm = Ambito(amb)
                if hay_comodin:
                    raise ErrorTipos('rama despues del comodin _ en match', nodo=s)
                if patron == '_':
                    hay_comodin = True
                    patrones.append(patron)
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
                    anidada = _patron_tiene_variante(patron, False)
                    if variante in bloqueados:
                        raise ErrorTipos('patron %s duplicado en match' % variante, nodo=s)
                    if not anidada:
                        bloqueados.add(variante)
                    vistos.add(variante)
                    if var is not None:
                        if interior is None:
                            raise ErrorTipos('el patron %s no liga variable' % variante, nodo=s)
                        _liga_subpatron(var, interior, amb_arm, s)
                    patrones.append(patron)
                else:
                    raise ErrorTipos('patron %r no corresponde a %s' % (patron, _nombre_tipo(tv)), nodo=s)
                if not _comprueba_brazo_match_rama(cuerpo, amb, amb_arm, tipo_ret,
                                                   en_bucle, futuro, _s0, _snaps):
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
                if not _cubre_patrones(tv, patrones):
                    raise ErrorTipos('match no exhaustivo sobre %s' % _nombre_tipo(tv), nodo=s)
            _merge_movidos(_s0, _snaps)
            return todos_terminan
        if es_tupla(tv):
            tv_nombre = _nombre_tipo(tv)
            _instancia_struct(tv, s)
            hay_exhaustivo = False
            patrones = []
            todos_terminan = True
            _s0 = _snap_movidos(amb)
            _snaps = []
            for patron, cuerpo in s.attrs['brazos']:
                amb_arm = Ambito(amb)
                if hay_exhaustivo:
                    raise ErrorTipos('rama despues de patron exhaustivo en match', nodo=s)
                if patron == '_':
                    hay_exhaustivo = True
                    patrones.append(patron)
                elif (isinstance(patron, (tuple, list)) and len(patron) == 3
                      and patron[0] == 'tuplepat'):
                    _liga_subpatron(patron, tv, amb_arm, s)
                    patrones.append(patron)
                    if not _patron_tiene_variante(patron, True):
                        hay_exhaustivo = True
                elif (isinstance(patron, (tuple, list))
                      and patron and patron[0] == 'structpat'):
                    raise ErrorTipos('patron de struct %s no corresponde a %s' % (
                        patron[1], tv_nombre), nodo=s)
                elif isinstance(patron, (tuple, list)):
                    raise ErrorTipos('patron de variante no corresponde a %s' % tv_nombre, nodo=s)
                else:
                    raise ErrorTipos('patron %r no corresponde a %s' % (patron, tv_nombre), nodo=s)
                if not _comprueba_brazo_match_rama(cuerpo, amb, amb_arm, tipo_ret,
                                                   en_bucle, futuro, _s0, _snaps):
                    todos_terminan = False
            if not hay_exhaustivo:
                if not patrones:
                    raise ErrorTipos('match sobre %s requiere comodin _ o patron de tupla' % tv_nombre, nodo=s)
                if not _cubre_patrones(tv, patrones):
                    raise ErrorTipos('match no exhaustivo sobre %s' % tv_nombre, nodo=s)
            _merge_movidos(_s0, _snaps)
            return todos_terminan
        struct_tv = _info_struct_match(tv, s)
        if struct_tv is not None:
            _, tv_nombre, _ = struct_tv
            hay_exhaustivo = False
            patrones = []
            todos_terminan = True
            _s0 = _snap_movidos(amb)
            _snaps = []
            for patron, cuerpo in s.attrs['brazos']:
                amb_arm = Ambito(amb)
                if hay_exhaustivo:
                    raise ErrorTipos('rama despues de patron exhaustivo en match', nodo=s)
                if patron == '_':
                    hay_exhaustivo = True
                    patrones.append(patron)
                elif (isinstance(patron, (tuple, list)) and len(patron) == 4
                      and patron[0] == 'structpat'):
                    _liga_subpatron(patron, tv, amb_arm, s)
                    patrones.append(patron)
                    if not _patron_tiene_variante(patron, True):
                        hay_exhaustivo = True
                elif isinstance(patron, (tuple, list)):
                    if patron and patron[0] == 'tuplepat':
                        raise ErrorTipos('patron de tupla no corresponde a %s' % tv_nombre, nodo=s)
                    raise ErrorTipos('patron de variante no corresponde a %s' % tv_nombre, nodo=s)
                else:
                    raise ErrorTipos('patron %r no corresponde a %s' % (patron, tv_nombre), nodo=s)
                if not _comprueba_brazo_match_rama(cuerpo, amb, amb_arm, tipo_ret,
                                                   en_bucle, futuro, _s0, _snaps):
                    todos_terminan = False
            if not hay_exhaustivo:
                if not patrones:
                    raise ErrorTipos('match sobre %s requiere comodin _ o patron de struct' % tv_nombre, nodo=s)
                if not _cubre_patrones(tv, patrones):
                    raise ErrorTipos('match no exhaustivo sobre %s' % tv_nombre, nodo=s)
            _merge_movidos(_s0, _snaps)
            return todos_terminan
        if tv != 'i32':
            raise ErrorTipos('match sobre %s no soportado' % _nombre_tipo(tv), nodo=s)
        todos_terminan = True
        hay_comodin = False
        vistos = set()
        _s0 = _snap_movidos(amb)
        _snaps = []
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
            if not _comprueba_brazo_match_rama(cuerpo, amb, amb, tipo_ret,
                                               en_bucle, futuro, _s0, _snaps):
                todos_terminan = False
        if not hay_comodin:
            raise ErrorTipos('match sobre %s requiere comodin _' % _nombre_tipo(tv), nodo=s)
        _merge_movidos(_s0, _snaps)
        return todos_terminan
    if k == 'break' or k == 'continue':
        if not en_bucle:
            raise ErrorTipos('%s fuera de bucle' % k)
        return False
    if k == 'return':
        valor = s.attrs['valor']
        if tipo_ret == '$INF':
            if valor is None:
                t_ret = 'void'
            else:
                t_ret = comprueba_expr(valor, amb)
                _marca_movida_expr(valor, t_ret, amb)
            if RETORNO_INFERIDO:
                prev = RETORNO_INFERIDO[-1]
                if prev is None:
                    RETORNO_INFERIDO[-1] = t_ret
                elif not _compatible(prev, t_ret) and not _compatible(t_ret, prev):
                    raise ErrorTipos('ramas de lambda retornan tipos distintos: %s y %s' % (
                        _nombre_tipo(prev), _nombre_tipo(t_ret)), nodo=s)
            return True
        if tipo_ret in (None, 'void'):
            if valor is not None:
                raise ErrorTipos('return con valor en funcion sin retorno')
        elif valor is None:
            raise ErrorTipos('return sin valor en funcion -> %s' % _nombre_tipo(tipo_ret))
        else:
            oref = ORIGEN_REF_ACTUAL[-1] if ORIGEN_REF_ACTUAL else None
            if _es_ref(tipo_ret) and oref is not None and valor.kind == 'ref':
                base_r = _base_de_ref(valor.attrs['valor'])
                if base_r != oref:
                    raise ErrorTipos('return de una referencia que no viene de %s (viene de %s)' % (
                        oref, base_r or '?'), nodo=valor)
                t_in = comprueba_expr(valor.attrs['valor'], amb)
                if not _compatible(tipo_ret[2], t_in):
                    raise ErrorTipos('return &%s, pero la funcion devuelve %s' % (
                        _nombre_tipo(t_in), _nombre_tipo(tipo_ret)), nodo=valor)
                _ad, _tp, _rf = amb.resuelve(oref)
                if bool(tipo_ret[1]) and not (_rf is not None and bool(_rf[2])):
                    raise ErrorTipos('return &mut pero %s no es un parametro &mut' % oref, nodo=valor)
            elif _es_ref(tipo_ret) and oref is not None and valor.kind == 'id' \
                    and valor.attrs['nombre'] == oref:
                _ad, _tp, _rf = amb.resuelve(oref)
                if _rf is None:
                    raise ErrorTipos('return de una referencia que no viene de %s' % oref, nodo=valor)
                if bool(tipo_ret[1]) and not bool(_rf[2]):
                    raise ErrorTipos('return &mut pero %s no es un parametro &mut' % oref, nodo=valor)
                if not _compatible(tipo_ret[2], _tp):
                    raise ErrorTipos('return %s en funcion %s' % (
                        _nombre_tipo(tipo_ret[2]), _nombre_tipo(tipo_ret)), nodo=valor)
            elif _es_ref(tipo_ret) and oref is not None and valor.kind == 'id' \
                    and _ref_var_info(valor, amb) is not None:
                _ad_v, _tv_v, _ref_v = _ref_var_info(valor, amb)
                _da_v, _dn_v, _rm_v, _pr_v = _ref_v
                _ad_p, _tp_p, _rf_p = amb.resuelve(oref)
                if _da_v is not _ad_p or _dn_v != oref:
                    raise ErrorTipos('return de una referencia que no viene de %s (viene de %s)' % (
                        oref, _dn_v or '?'), nodo=valor)
                if bool(tipo_ret[1]) and not _rm_v:
                    raise ErrorTipos('return &mut pero %s no es un parametro &mut' % oref, nodo=valor)
                if not _compatible(tipo_ret[2], _tv_v):
                    raise ErrorTipos('return %s en funcion %s' % (
                        _nombre_tipo(tipo_ret[2]), _nombre_tipo(tipo_ret)), nodo=valor)
            else:
                t = comprueba_expr(valor, amb, tipo_ret)
                if not _compatible(tipo_ret, t):
                    raise ErrorTipos('return %s en funcion %s' % (_nombre_tipo(t), _nombre_tipo(tipo_ret)))
                if _es_ref(tipo_ret):
                    if oref is None:
                        raise ErrorTipos('no se puede devolver una referencia: lifetime no verificable', nodo=valor)
                    origen = _origen_ref_llamada(valor, amb)
                    if origen is None:
                        raise ErrorTipos('return de una referencia: lifetime no verificable', nodo=valor)
                    _ad_o, _raiz_o, _proy_o = origen
                    _ad_p, _tp_p, _rf_p = amb.resuelve(oref)
                    if _ad_o is not _ad_p or _raiz_o != oref:
                        raise ErrorTipos('return de una referencia que no viene de %s (viene de %s)' % (
                            oref, _raiz_o or '?'), nodo=valor)
                if _tipo_tiene_refs(t) and not _es_ref(t):
                    raise ErrorTipos('no se puede devolver un struct con referencias: lifetime no verificable', nodo=valor)
                _marca_movida_expr(valor, t, amb)
        return True
    raise ErrorTipos('sentencia desconocida: ' + k)


def comprueba_sentencia(s, amb, tipo_ret, en_bucle=False, futuro=None):
    antes = len(_PRESTAMOS_CAMPO)
    try:
        r = _comprueba_sentencia(s, amb, tipo_ret, en_bucle, futuro)
    except ErrorTipos as e:
        if e.linea is None:
            e.ubicar(s)
        raise
    if len(_PRESTAMOS_CAMPO) > antes:
        raise ErrorTipos('un struct con referencias solo puede inicializarse en let o asignacion (lifetime no verificable)', nodo=s)
    return r


def _comprueba_fn_especializada(d, ret_conc):
    amb = Ambito()
    _asegura_tipo(ret_conc, d)
    if ret_conc is not None and not _es_ref(ret_conc) and _tipo_tiene_refs(ret_conc):
        raise ErrorTipos('%s: no se puede devolver un struct con referencias: lifetime no verificable' % d.attrs['nombre'], nodo=d)
    es_ref_param = {}
    for p in d.attrs['params']:
        tipo_p = p.attrs['tipo']
        _asegura_tipo(tipo_p, p)
        if _es_tipo_fn(tipo_p):
            if isinstance(tipo_p, tuple):
                p.attrs['firma_fn'] = _firma_concreta(tipo_p)
            else:
                raise ErrorTipos('%s: la firma del parametro fn %s no es concreta' % (
                    d.attrs['nombre'], p.attrs['nombre']), nodo=p)
        if _es_ref(tipo_p):
            if _tipo_tiene_refs(tipo_p[2]):
                raise ErrorTipos('parametro %s: referencia a un struct con referencias no soportada (lifetime no verificable)' % p.attrs['nombre'], nodo=p)
            _valida_tipo_concreto(tipo_p[2], p, 'parametro %s' % p.attrs['nombre'])
            es_ref_param[p.attrs['nombre']] = bool(tipo_p[1])
            tipo_p = tipo_p[2]
        try:
            amb.declara(p.attrs['nombre'], tipo_p,
                        p.attrs.get('mutable', False))
        except ErrorTipos as e:
            if e.linea is None:
                e.ubicar(p)
            raise
        _marca_closure_param_fn(amb, p.attrs['nombre'], tipo_p, p.attrs.get('tipo'))
        if p.attrs['nombre'] in es_ref_param:
            amb.registra_ref_param(p.attrs['nombre'],
                                   es_ref_param[p.attrs['nombre']])
        _liga_patron_parametro(p, tipo_p, amb)
    oref = _origen_ref_retorno(d.attrs['nombre'], ret_conc, es_ref_param, d)
    if oref is not None:
        d.attrs['origen_ref'] = oref
        nombres = [p.attrs['nombre'] for p in d.attrs['params']]
        ORIGEN_REF_FN[d.attrs['nombre']] = nombres.index(oref)
    cuerpo = d.attrs['cuerpo']
    if ret_conc is None:
        if cuerpo.kind == 'bloque':
            raise ErrorTipos('%s: funcion generica sin retorno explicito requiere cuerpo de expresion' %
                             d.attrs['nombre'], nodo=d)
        RETORNO_ACTUAL.append(None)
        ORIGEN_REF_ACTUAL.append(None)
        try:
            ret = comprueba_expr(cuerpo, amb)
        finally:
            ORIGEN_REF_ACTUAL.pop()
            RETORNO_ACTUAL.pop()
        if ret == 'void':
            raise ErrorTipos('%s: una funcion generica no puede devolver void' % d.attrs['nombre'], nodo=d)
        d.attrs['ret'] = ret
        return ret
    ret = ret_conc or 'void'
    RETORNO_ACTUAL.append(ret)
    ORIGEN_REF_ACTUAL.append(oref)
    try:
        if cuerpo.kind == 'bloque':
            termina = comprueba_bloque(cuerpo, amb, ret)
            if ret != 'void' and not termina:
                raise ErrorTipos('%s declara -> %s pero puede no retornar' % (
                    d.attrs['nombre'], _nombre_tipo(ret)), nodo=d)
        else:
            t = comprueba_expr(cuerpo, amb, ret)
            if not _compatible(ret, t):
                raise ErrorTipos('%s: retorno %s en funcion %s' % (
                    d.attrs['nombre'], _nombre_tipo(t), _nombre_tipo(ret)), nodo=d)
    finally:
        ORIGEN_REF_ACTUAL.pop()
        RETORNO_ACTUAL.pop()
    return ret


def _instancia_generica(plantilla, nodo, arg_tipos, esperado=None):
    nombre = plantilla.attrs['nombre']
    genericos = plantilla.attrs.get('genericos') or []
    mapa = _marcadores(genericos)
    enlaces = {}
    largos_params = []
    for i, (p, ta) in enumerate(zip(plantilla.attrs['params'], arg_tipos)):
        patron = _sustituir_tipo(p.attrs['tipo'], mapa)
        largos = []
        _unifica_tipo(patron, ta, enlaces, '%s arg %d' % (nombre, i + 1), nodo,
                      largos=largos)
        largos_params.append(largos)
    # Un enum generico en el tipo de retorno permite inferir los parametros que
    # no aparecen en los argumentos (p. ej. `let c: Caja<i32> = vacia()`).
    ret_tpl = plantilla.attrs['ret']
    if esperado is not None and ret_tpl is not None:
        exp_ret = _sustituir_tipo(ret_tpl, mapa)
        if (_tiene_marcador(exp_ret)
                and any(b in ENUM_PLANTILLAS for b in _bases_plantilla_en(exp_ret))):
            _unifica_tipo(exp_ret, esperado, enlaces, '%s retorno' % nombre, nodo)
    for g in genericos:
        if mapa[g] not in enlaces:
            raise ErrorTipos('%s: no se puede inferir el generico %s' % (nombre, g), nodo=nodo)
    claves = tuple(enlaces[mapa[g]] for g in genericos)
    sust = {g: claves[i] for i, g in enumerate(genericos)}
    params_conc = []
    for p, largos in zip(plantilla.attrs['params'], largos_params):
        pc = _sustituir_tipo(p.attrs['tipo'], sust)
        pc = _sustituye_largos_array(pc, iter(largos))
        if _array_tiene_largo_abierto(pc):
            raise ErrorTipos('%s: no se pudo concretar la longitud de %s' % (
                nombre, _nombre_tipo(pc)), nodo=nodo)
        params_conc.append(pc)
    ret_t = plantilla.attrs['ret']
    ret_conc = _sustituir_tipo(ret_t, sust) if ret_t is not None else None
    if ret_conc is not None and _array_tiene_largo_abierto(ret_conc):
        if not _es_array(ret_conc):
            raise ErrorTipos('%s: retorno con array de longitud abierta: %s' % (
                nombre, _nombre_tipo(ret_conc)), nodo=nodo)
        tpl_ret = copy.copy(plantilla)
        tpl_ret.attrs = dict(plantilla.attrs)
        tpl_ret.attrs['ret'] = ret_conc
        ret_conc = _array_retorno_concreto(tpl_ret, params_conc, esperado, nodo)
    abierto = any(_array_tiene_largo_abierto(_sustituir_tipo(p.attrs['tipo'], mapa))
                  for p in plantilla.attrs['params'])
    abierto = abierto or (ret_tpl is not None
                          and _array_tiene_largo_abierto(_sustituir_tipo(ret_tpl, mapa)))
    clave = (nombre, tuple(_clave_tipo(c) for c in claves))
    if abierto:
        clave = clave + (tuple(_clave_tipo(pc) for pc in params_conc),
                         _clave_tipo(ret_conc) if ret_conc is not None else None)
    if clave in _ESPECIALIZACIONES:
        spec_name = _ESPECIALIZACIONES[clave]
        nodo.attrs['fn'].attrs['nombre'] = spec_name
        ret = FUNCIONES.get(spec_name, (None, []))[0]
        if ret is None:
            raise ErrorTipos('%s: retorno de especializacion recursiva sin tipo explicito' % spec_name, nodo=nodo)
        return spec_name, ret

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
    for p, pc in zip(spec.attrs['params'], params_conc):
        p.attrs['tipo'] = pc
    spec.attrs['ret'] = ret_conc
    spec.attrs['nombre'] = spec_name
    spec.attrs['genericos'] = []
    _SPECS.append(spec)

    ret_final = _comprueba_fn_especializada(spec, ret_conc)
    FUNCIONES[spec_name] = (ret_final, params_conc)
    nodo.attrs['fn'].attrs['nombre'] = spec_name
    return spec_name, ret_final


def _valida_tipo_plantilla_enum(t, genericos, nodo, contexto):
    """Valida un campo de enum generico sin instanciarlo."""
    if isinstance(t, dict) and 'ref' in t:
        raise ErrorTipos('%s: una referencia no puede guardarse en un tipo (lifetime no verificable)' % contexto, nodo=nodo)
    if isinstance(t, str):
        if t in genericos:
            return
        if t.startswith('$'):
            raise ErrorTipos('%s: tipo generico sin concretar: %s' % (contexto, t), nodo=nodo)
        if t in STRUCT_PLANTILLAS or t in ENUM_PLANTILLAS:
            raise ErrorTipos('%s necesita argumentos de tipo' % t, nodo=nodo)
        if t in ESTRUCTURAS and _tipo_tiene_refs(t):
            raise ErrorTipos('%s: %s contiene referencias y no puede guardarse en un enum/plantilla (lifetime no verificable)' % (
                contexto, t), nodo=nodo)
        if (t in _TIPOS_ESCALARES or t == 'fn' or t in ESTRUCTURAS
                or t in ENUMS):
            return
        raise ErrorTipos('%s: tipo desconocido %s' % (contexto, t), nodo=nodo)
    if _es_ref(t):
        raise ErrorTipos('%s: una referencia no puede guardarse en un tipo (lifetime no verificable)' % contexto, nodo=nodo)
    if _es_option(t) or _es_result(t):
        for x in t[1:]:
            _valida_tipo_plantilla_enum(x, genericos, nodo, contexto)
        return
    if _es_array(t):
        _valida_tipo_plantilla_enum(t.get('array'), genericos, nodo, contexto)
        return
    if _es_tipo_fn(t):
        if isinstance(t, tuple):
            _valida_tipo_plantilla_enum(t[1], genericos, nodo, contexto)
            for p in t[2]:
                _valida_tipo_plantilla_enum(p, genericos, nodo, contexto)
        return
    if _es_struct_generico(t):
        base, args = t[1], t[2]
        plantilla = ENUM_PLANTILLAS.get(base) or STRUCT_PLANTILLAS.get(base)
        if plantilla is None:
            if base in ESTRUCTURAS or base in ENUMS:
                raise ErrorTipos('%s no es un struct generico' % base, nodo=nodo)
            raise ErrorTipos('%s: tipo desconocido %s' % (
                contexto, _nombre_tipo(t)), nodo=nodo)
        n = len(plantilla.attrs.get('genericos') or [])
        if len(args) != n:
            raise ErrorTipos('%s necesita %d argumentos de tipo, le das %d' % (
                base, n, len(args)), nodo=nodo)
        for a in args:
            _valida_tipo_plantilla_enum(a, genericos, nodo, contexto)
        return
    if isinstance(t, dict):
        for v in t.values():
            _valida_tipo_plantilla_enum(v, genericos, nodo, contexto)
        return
    raise ErrorTipos('%s: tipo desconocido %s' % (contexto, _nombre_tipo(t)), nodo=nodo)


def _valida_tipo_concreto(t, nodo, contexto):
    if _es_ref(t) or (isinstance(t, dict) and 'ref' in t):
        raise ErrorTipos('%s: una referencia no puede guardarse aqui (lifetime no verificable)' % contexto, nodo=nodo)
    if isinstance(t, str):
        if t.startswith('$'):
            raise ErrorTipos('%s: tipo generico sin concretar: %s' % (contexto, t), nodo=nodo)
        if t in STRUCT_PLANTILLAS or t in ENUM_PLANTILLAS:
            raise ErrorTipos('%s necesita argumentos de tipo' % t, nodo=nodo)
        if t in _TIPOS_ESCALARES or t == 'fn':
            return
        if t in ESTRUCTURAS or t in ENUMS:
            return
        raise ErrorTipos('%s: tipo desconocido %s' % (contexto, t), nodo=nodo)
    if _es_option(t) or _es_result(t):
        for x in t[1:]:
            if _tipo_tiene_refs(x):
                raise ErrorTipos('%s: %s contiene referencias y no puede ir dentro de %s (lifetime no verificable)' % (
                    contexto, _nombre_tipo(x), _nombre_tipo(t)), nodo=nodo)
            _valida_tipo_concreto(x, nodo, contexto)
        return
    if _es_array(t):
        n = t.get('n')
        if n is not None and (not isinstance(n, int) or isinstance(n, bool) or n <= 0):
            raise ErrorTipos('%s: longitud de array invalida: %r' % (contexto, n), nodo=nodo)
        if _tipo_tiene_refs(t.get('array')):
            raise ErrorTipos('%s: un array de un tipo con referencias no se soporta (lifetime no verificable)' % contexto, nodo=nodo)
        _valida_tipo_concreto(t.get('array'), nodo, contexto)
        return
    if _es_tipo_fn(t):
        return
    if _es_struct_generico(t):
        if t[1] in ENUM_PLANTILLAS:
            _instancia_enum(t, nodo)
        elif es_tupla(t) or t[1] in STRUCT_PLANTILLAS or t[1] in ESTRUCTURAS:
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
    if (plantilla is None and base.startswith('__tupla')
            and base[7:].isdigit() and len(args) == int(base[7:])):
        plantilla = _plantilla_tupla(len(args))
        STRUCT_PLANTILLAS[base] = plantilla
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
        if _tipo_tiene_refs(a):
            raise ErrorTipos('%s: %s contiene referencias y no puede ir dentro de %s (lifetime no verificable)' % (
                'struct ' + base, _nombre_tipo(a), base), nodo=nodo or plantilla)
        _valida_tipo_concreto(a, nodo or plantilla, 'struct ' + base)
    sust = {g: args[i] for i, g in enumerate(genericos)}
    campos = [(c, _sustituir_tipo(t, sust)) for c, t in plantilla.attrs['campos']]
    for cn, ct in campos:
        _rechaza_array_abierto_campo(ct, 'struct %s.%s' % (base, cn), nodo or plantilla)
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
            for cn, ct in campos:
                if ct == 'void':
                    raise ErrorTipos('enum %s::%s no admite %s como campo' % (
                        base, vn, _nombre_tipo(ct)), nodo=v)
                _rechaza_array_abierto_campo(ct, 'enum %s::%s.%s' % (base, vn, cn), v)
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
    elif _es_ref(t):
        _asegura_tipo(t[2], nodo)
    elif _es_array(t):
        _asegura_tipo(t.get('array'), nodo)
    return t


def _asegura_tipos_ast(nodo):
    claves = ('tipo', 'ret', 'tipo_ret', 'tipo_operando',
              'tipo_retorno', 'tipo_valor', 'tipo_var', 'tipo_struct')
    if hasattr(nodo, 'attrs'):
        for k, v in list(nodo.attrs.items()):
            if k == 'tipo' and getattr(nodo, 'kind', None) == 'impl':
                continue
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


def analiza(ast, pruebas_internas=False):
    # 0) estado limpio en cada compilacion + funciones nativas y structs
    FUNCIONES.clear()
    CONSTANTES.clear()
    _PRESTAMOS_CAPTURA.clear()
    _PRESTAMOS_CAMPO.clear()
    PRESTAMO_CAMPO.clear()
    ORIGEN_REF_FN.clear()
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
    _ESPECIALIZACIONES_ARRAY.clear()
    _PLANTILLAS_ARRAY.clear()
    _SPECS.clear()
    _NOMBRES_FN.clear()
    _LAMBDAS.clear()
    _LAMBDA_N[0] = 0
    RETORNO_INFERIDO.clear()
    _registra_plantillas_tupla()
    FUNCIONES['println'] = ('void', ['str'])
    FUNCIONES['lee'] = ('i32', [])
    FUNCIONES['argv'] = ('i32', ['i32'])
    FUNCIONES['argv_str'] = ('str', ['i32'])
    FUNCIONES['leer_fichero'] = ('str', ['str'])
    FUNCIONES['escribir_fichero'] = ('i32', ['str', 'str'])
    FUNCIONES['to_str'] = ('str', ['i32'])
    FUNCIONES['to_f64'] = ('f64', ['i32'])
    FUNCIONES['to_f32'] = ('f32', ['i32'])
    FUNCIONES['to_i32'] = ('i32', ['f64'])
    FUNCIONES['u32_add'] = ('i32', ['i32', 'i32'])
    FUNCIONES['u32_shr'] = ('i32', ['i32', 'i32'])
    FUNCIONES['u32_shl'] = ('i32', ['i32', 'i32'])
    FUNCIONES['u32_rotr'] = ('i32', ['i32', 'i32'])
    FUNCIONES['ord'] = ('i32', ['str'])
    FUNCIONES['len'] = ('i32', ['str'])
    _registra_builtins_stdlib(pruebas_internas=pruebas_internas)
    enlaza_modulos(ast, ErrorTipos)
    _carga_constantes(ast)
    stdlib_sombreados = set()
    plantillas_decl = {}
    for d in ast.attrs['decls']:
        if d.kind in ('struct', 'enum') and d.attrs.get('genericos'):
            plantillas_decl[d.attrs['nombre']] = d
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
            gen_impl = list(d.attrs.get('genericos') or [])
            tipo_impl = d.attrs['tipo']
            plantilla = plantillas_decl.get(tipo_impl)
            if plantilla is not None:
                gen_tpl = plantilla.attrs.get('genericos') or []
                if len(set(gen_impl)) != len(gen_impl):
                    raise ErrorTipos('impl %s: parametro de tipo duplicado' % tipo_impl, nodo=d)
                if len(gen_impl) != len(gen_tpl):
                    raise ErrorTipos('impl %s necesita %d parametros de tipo, le das %d' % (
                        tipo_impl, len(gen_tpl), len(gen_impl)), nodo=d)
            elif gen_impl:
                raise ErrorTipos('%s no es un enum o struct generico' % tipo_impl, nodo=d)
            for m in d.attrs['metodos']:
                propios = list(m.attrs.get('genericos') or [])
                vistos_g = set()
                for g in gen_impl + propios:
                    if g in vistos_g:
                        raise ErrorTipos('impl %s.%s: parametro de tipo duplicado %s' % (
                            tipo_impl, m.attrs['nombre'], g), nodo=m)
                    vistos_g.add(g)
                if gen_impl:
                    m.attrs['genericos'] = gen_impl + propios
                for p in m.attrs['params']:
                    if p.attrs['nombre'] == 'self' and not p.attrs['tipo']:
                        if gen_impl:
                            p.attrs['tipo'] = {'base': tipo_impl, 'generico': list(gen_impl)}
                        else:
                            p.attrs['tipo'] = tipo_impl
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
            # Los tipos integrados de la stdlib pueden sombrearse con declaraciones propias.
            if nombre in ('String', 'Buffer') and _es_buf_builtin(nombre):
                del ESTRUCTURAS[nombre]
                _TIPOS_STRUCT.pop(nombre, None)
                _NODOS_STRUCT.pop(nombre, None)
                stdlib_sombreados.add(nombre)
            elif (nombre in ('Vec', 'Mapa') and nombre in STRUCT_PLANTILLAS
                    and STRUCT_PLANTILLAS[nombre].attrs.get('builtin_stdlib')):
                del STRUCT_PLANTILLAS[nombre]
                stdlib_sombreados.add(nombre)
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
            if nombre in ('String', 'Buffer') and _es_buf_builtin(nombre):
                del ESTRUCTURAS[nombre]
                _TIPOS_STRUCT.pop(nombre, None)
                _NODOS_STRUCT.pop(nombre, None)
                stdlib_sombreados.add(nombre)
            elif (nombre in ('Vec', 'Mapa') and nombre in STRUCT_PLANTILLAS
                    and STRUCT_PLANTILLAS[nombre].attrs.get('builtin_stdlib')):
                del STRUCT_PLANTILLAS[nombre]
                stdlib_sombreados.add(nombre)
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
            nombre_s = d.attrs['nombre']
            for cn, ct in d.attrs['campos']:
                if _es_ref(ct):
                    if _tipo_tiene_refs(ct[2]):
                        raise ErrorTipos('struct %s.%s: no se puede guardar una referencia a un tipo con referencias (lifetime no verificable)' % (
                            nombre_s, cn), nodo=d)
                    _valida_tipo_concreto(ct[2], d, 'struct %s.%s' % (nombre_s, cn))
                    continue
                if _tipo_tiene_refs(ct):
                    raise ErrorTipos('struct %s.%s: %s contiene referencias y no puede anidarse (lifetime no verificable)' % (
                        nombre_s, cn, _nombre_tipo(ct)), nodo=d)
                _rechaza_array_abierto_campo(ct, 'struct %s.%s' % (nombre_s, cn), d)
                _asegura_tipo(ct, d)
    for d in ast.attrs['decls']:
        if d.kind == 'enum':
            nombre = d.attrs['nombre']
            genericos_e = set(d.attrs.get('genericos') or [])
            for v in d.attrs['variantes']:
                vn = v.attrs['nombre']
                contexto = 'enum %s::%s' % (nombre, vn)
                for _, ct in v.attrs['campos']:
                    if ct == 'void':
                        raise ErrorTipos('enum %s::%s no admite %s como campo' % (
                            nombre, vn, _nombre_tipo(ct)), nodo=v)
                    if _es_ref(ct):
                        raise ErrorTipos('%s: una referencia no puede ser campo (lifetime no verificable)' % contexto, nodo=v)
                    if genericos_e:
                        _valida_tipo_plantilla_enum(ct, genericos_e, v, contexto)
                    else:
                        _rechaza_array_abierto_campo(ct, contexto, v)
                        _asegura_tipo(ct, v)
                        if _tipo_tiene_refs(ct):
                            raise ErrorTipos('%s: %s contiene referencias y no puede guardarse en un enum (lifetime no verificable)' % (
                                contexto, _nombre_tipo(ct)), nodo=v)
                        _valida_tipo_concreto(ct, v, contexto)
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
                amb.declara(p.attrs['nombre'], p.attrs['tipo'],
                            p.attrs.get('mutable', False))
            try:
                t = comprueba_expr(d.attrs['cuerpo'], amb)
            except Exception:
                t = 'void'
            d.attrs['ret'] = t if t != 'void' else None
            FUNCIONES[d.attrs['nombre']] = (t, params)
    # 1c) firma real de los parametros fn
    firmas_fn = _firmas_parametros_fn(ast)
    # 1d) funciones con arrays de longitud abierta: plantillas por longitud
    for d in firmas:
        if (d.kind == 'fn' and d.attrs.get('nombre') == 'main'
                and _es_array(d.attrs.get('ret'))):
            raise ErrorTipos('main no puede devolver un array ([T; N])', nodo=d)
        if d.attrs.get('genericos'):
            continue
        abierto = any(_array_tiene_largo_abierto(p.attrs['tipo'])
                      for p in d.attrs['params'])
        abierto = abierto or _array_tiene_largo_abierto(d.attrs['ret'])
        if abierto:
            d.attrs['plantilla_array'] = True
            _PLANTILLAS_ARRAY[d.attrs['nombre']] = d
            _valida_retornos_abiertos_plantilla(d)
    for d in firmas:
        if d.attrs.get('genericos') or d.attrs.get('plantilla_array'):
            continue
        ret_d, _params_d = FUNCIONES.get(d.attrs['nombre'], (None, []))
        if not _es_ref(ret_d):
            continue
        params_d = d.attrs.get('params') or []
        refs_d = {p.attrs['nombre']: bool(p.attrs['tipo'][1])
                  for p in params_d if _es_ref(p.attrs.get('tipo'))}
        try:
            oref_d = _origen_ref_retorno(d.attrs['nombre'], ret_d, refs_d, d)
        except ErrorTipos:
            continue
        if oref_d is not None:
            nombres_d = [p.attrs['nombre'] for p in params_d]
            ORIGEN_REF_FN[d.attrs['nombre']] = nombres_d.index(oref_d)
    # 2) comprobar cada funcion
    for d in firmas:
        if d.kind == 'fn' and d.attrs.get('genericos'):
            continue
        if d.attrs.get('plantilla_array'):
            continue
        amb = Ambito()
        fn_nombre = d.attrs['nombre']
        es_ref_param = {}
        for i, p in enumerate(d.attrs['params']):
            tipo_p = p.attrs['tipo']
            _asegura_tipo(tipo_p, p)
            if _es_ref(tipo_p):
                if _tipo_tiene_refs(tipo_p[2]):
                    raise ErrorTipos('parametro %s: referencia a un struct con referencias no soportada (lifetime no verificable)' % p.attrs['nombre'], nodo=p)
                _valida_tipo_concreto(tipo_p[2], p, 'parametro %s' % p.attrs['nombre'])
                es_ref_param[p.attrs['nombre']] = bool(tipo_p[1])
                tipo_p = tipo_p[2]
            elif tipo_p == 'fn':
                sig = firmas_fn.get((fn_nombre, i))
                if sig is not None:
                    p.attrs['firma_fn'] = _firma_concreta(sig)
                    tipo_p = sig
            elif _es_tipo_fn(tipo_p):
                p.attrs['firma_fn'] = _firma_concreta(tipo_p)
            try:
                amb.declara(p.attrs['nombre'], tipo_p,
                            p.attrs.get('mutable', False))
            except ErrorTipos as e:
                if e.linea is None:
                    e.ubicar(p)
                raise
            _marca_closure_param_fn(amb, p.attrs['nombre'], tipo_p, p.attrs.get('tipo'))
            if p.attrs['nombre'] in es_ref_param:
                amb.registra_ref_param(p.attrs['nombre'],
                                       es_ref_param[p.attrs['nombre']])
            _liga_patron_parametro(p, tipo_p, amb)
        ret = d.attrs['ret']
        _asegura_tipo(ret, d)
        if ret is not None and not _es_ref(ret) and _tipo_tiene_refs(ret):
            raise ErrorTipos('%s: no se puede devolver un struct con referencias: lifetime no verificable' % fn_nombre, nodo=d)
        oref = _origen_ref_retorno(fn_nombre, ret, es_ref_param, d)
        if oref is not None:
            d.attrs['origen_ref'] = oref
        cuerpo = d.attrs['cuerpo']
        RETORNO_ACTUAL.append(ret)
        ORIGEN_REF_ACTUAL.append(oref)
        try:
            if cuerpo.kind == 'bloque':
                termina = comprueba_bloque(cuerpo, amb, ret)
                if ret not in (None, 'void') and not termina:
                    raise ErrorTipos('%s declara -> %s pero puede no retornar' % (
                        d.attrs['nombre'], _nombre_tipo(ret)), nodo=d)
            else:
                t_expr = comprueba_expr(cuerpo, amb, ret)
                if ret not in (None, 'void') and not _compatible(ret, t_expr):
                    raise ErrorTipos('%s: retorno %s en funcion %s' % (
                        fn_nombre, _nombre_tipo(t_expr), _nombre_tipo(ret)),
                        nodo=cuerpo)
        finally:
            RETORNO_ACTUAL.pop()
            ORIGEN_REF_ACTUAL.pop()
    decls = [d for d in ast.attrs['decls']
             if not (d.kind == 'fn' and d.attrs.get('genericos'))
             and not (d.kind == 'fn' and d.attrs.get('plantilla_array'))
             and not (d.kind == 'struct' and d.attrs.get('genericos'))
             and not (d.kind == 'enum' and d.attrs.get('genericos'))]
    for d in decls:
        if d.kind == 'impl':
            d.attrs['metodos'] = [m for m in d.attrs['metodos']
                                  if not m.attrs.get('genericos')
                                  and not m.attrs.get('plantilla_array')]
    decls.extend(_SPECS)
    for d in decls:
        _asegura_tipos_ast(d)
    for d in _STRUCT_SPECS:
        _asegura_tipos_ast(d)
    for d in _ENUM_SPECS:
        _asegura_tipos_ast(d)
    _valida_recursividad_structs()
    usados_builtin = set()

    def _recolecta_builtin(t):
        if isinstance(t, str):
            if t in ('String', 'Buffer'):
                usados_builtin.add(t)
        elif isinstance(t, dict):
            for v in t.values():
                _recolecta_builtin(v)
        elif isinstance(t, (list, tuple)):
            for x in t:
                _recolecta_builtin(x)

    claves_tipo = ('tipo', 'ret', 'tipo_ret', 'tipo_operando',
                   'tipo_retorno', 'tipo_valor', 'tipo_var', 'tipo_struct')

    def _scan_ast_builtin(n):
        if hasattr(n, 'attrs'):
            for k, v in n.attrs.items():
                if k == 'tipo' and getattr(n, 'kind', None) == 'impl':
                    continue
                if k in claves_tipo and not hasattr(v, 'kind'):
                    _recolecta_builtin(v)
                elif k == 'campos' and isinstance(v, list):
                    for item in v:
                        if (isinstance(item, (tuple, list)) and len(item) == 2
                                and not hasattr(item[1], 'kind')):
                            _recolecta_builtin(item[1])
                        else:
                            _scan_ast_builtin(item)
                elif k == 'tipo_args' and isinstance(v, list):
                    for x in v:
                        _recolecta_builtin(x)
                else:
                    _scan_ast_builtin(v)
        elif isinstance(n, (list, tuple)):
            for v in n:
                _scan_ast_builtin(v)

    for d in decls:
        _scan_ast_builtin(d)
    for d in _STRUCT_SPECS:
        _scan_ast_builtin(d)
    for d in _ENUM_SPECS:
        _scan_ast_builtin(d)
    for d in _LAMBDAS:
        _scan_ast_builtin(d)
    for nombre in ('String', 'Buffer'):
        if nombre not in stdlib_sombreados and nombre in usados_builtin:
            _STRUCT_SPECS.append(_plantilla_builtin(nombre, [], [('_ptr', 'str')]))
    decls.extend(_STRUCT_SPECS)
    decls.extend(_ENUM_SPECS)
    decls.extend(_LAMBDAS)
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
