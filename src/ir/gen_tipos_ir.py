# -*- coding: utf-8 -*-
"""GENESIS - tipos y mapas de tipos compartidos de la IR y los backends.

Fuente unica para semantica, IR, verificador, optimizador y backends C/LLVM:
  - representacion canonica de tipos (Option, Result, structs, fn, arrays)
  - nombres legibles, nombres canonicos IR, mangle y claves hashables
  - parseo/formateo de arrays IR (incluido el formato heredado array:)
  - conjuntos de primitivos/escalares y mapas de tipos C/LLVM
  - constantes y operaciones seguras de enteros i32
"""
import re

PRIMITIVOS_BASE = ('i32', 'f32', 'f64', 'bool', 'str', 'void')
PRIMITIVOS_IR = PRIMITIVOS_BASE + ('fn',)
TIPOS_ESCALARES = ('i32', 'f32', 'f64', 'bool', 'str')

CONV_FORMATO = {'str': '%s', 'f32': '%f', 'f64': '%f', 'bool': '%d'}

TIPO_C = {'i32': 'int32_t', 'void': 'void', 'str': 'const char*', 'bool': 'bool',
          'f32': 'float', 'f64': 'double'}

TIPO_LLVM = {'i32': 'i32', 'void': 'void', 'bool': 'i1', 'str': 'ptr',
             'f32': 'float', 'f64': 'double', 'fn': 'ptr',
             'f16': 'half', 'bf16': 'bfloat', 'int8': 'i8', 'u8': 'i8',
             'int4': 'i8', 'fp8': 'i8', 'nvfp4': 'i8', 'b1': 'i8', 'i3': 'i8'}

I32_MIN = -2147483648
I32_MAX = 2147483647
DESPLAZAMIENTO_MIN = 0
DESPLAZAMIENTO_MAX = 31


class ErrorTipoInvalido(ValueError):
    """Error por defecto cuando se normaliza un tipo invalido sin validador."""


def cabe_i32(v):
    return I32_MIN <= v <= I32_MAX


def div_entera(a, b):
    """Division entera truncada hacia cero, como C y LLVM sdiv."""
    q = abs(a) // abs(b)
    return -q if (a < 0) != (b < 0) else q


def desplazamiento_valido(b):
    """Cuenta de desplazamiento i32 valida: 0..31, como C y LLVM."""
    return DESPLAZAMIENTO_MIN <= b <= DESPLAZAMIENTO_MAX


def valor_desplazamiento(op, a, b):
    """Valor i32 de a << b o a >> b; None si el resultado no cabe en i32."""
    if op == '>>':
        return a >> b
    r = a << b
    return r if cabe_i32(r) else None


def es_option(t):
    return isinstance(t, tuple) and len(t) == 2 and t[0] == 'option'


def es_result(t):
    return isinstance(t, tuple) and len(t) == 3 and t[0] == 'result'


def es_struct_generico(t):
    return isinstance(t, tuple) and len(t) == 3 and t[0] == 'struct'


def es_tipo_fn(t):
    return t == 'fn' or (isinstance(t, tuple) and len(t) == 3 and t[0] == 'fn')


def es_array(t):
    return isinstance(t, dict) and 'array' in t


def es_tupla(t):
    return (isinstance(t, tuple) and len(t) == 3 and t[0] == 'struct'
            and isinstance(t[1], str) and t[1].startswith('__tupla')
            and t[1][7:].isdigit())


def es_ref(t):
    """Referencia inmutable o mutable: ('ref', mut, T)."""
    return isinstance(t, tuple) and len(t) == 3 and t[0] == 'ref'


def es_primitivo(t, incluir_fn=False):
    return t in (PRIMITIVOS_IR if incluir_fn else PRIMITIVOS_BASE)


def nombre_array_ir(elem_ir, n):
    if n is None:
        raise ErrorTipoInvalido('array sin longitud fija: [%s]' % elem_ir)
    return 'array__%s__%s' % (elem_ir, n)


def info_array_ir(nombre):
    """Devuelve (elem_ir, n) de un tipo canonico array__<elem>__<N>, o None."""
    if not isinstance(nombre, str) or not nombre.startswith('array__'):
        return None
    resto = nombre[len('array__'):]
    if '__' not in resto:
        return None
    elem, n = resto.rsplit('__', 1)
    if elem and n.isdigit():
        return elem, int(n)
    return None


def info_array_tipo(nombre, permitir_legado=False):
    """Como info_array_ir, aceptando opcionalmente el formato heredado array:e:N."""
    if permitir_legado and isinstance(nombre, str) and nombre.startswith('array:'):
        partes = nombre.split(':')
        if len(partes) >= 3 and partes[2].isdigit():
            return partes[1], int(partes[2])
        return None
    return info_array_ir(nombre)


def longitud_array(tipo, permitir_legado=False):
    info = info_array_tipo(tipo, permitir_legado=permitir_legado)
    return info[1] if info else None


def elem_array(tipo, permitir_legado=False):
    info = info_array_tipo(tipo, permitir_legado=permitir_legado)
    return info[0] if info else None


def registra_array_ir(nombre, arrays, orden_arrays):
    """Registra un array y sus elementos anidados con el comportamiento de C/LLVM."""
    if nombre in arrays:
        return nombre
    info = info_array_ir(nombre)
    if not info:
        return None
    elem, n = info
    if elem.startswith('array__'):
        registra_array_ir(elem, arrays, orden_arrays)
    arrays[nombre] = (elem, n)
    orden_arrays.append(nombre)
    return nombre


def registra_arrays_ir(ir_texto, arrays, orden_arrays):
    """Registra los arrays declarados y referenciados en texto IR."""
    for linea in ir_texto.splitlines():
        msa = re.match(r'slot array (\w+)\[(\d+)\] %(\w+)', linea.strip())
        if msa:
            registra_array_ir('array__%s__%s' % (
                msa.group(1), msa.group(2)), arrays, orden_arrays)
    for tok in re.findall(r'\b(?:ref__)?(array__\w+)', ir_texto):
        registra_array_ir(tok, arrays, orden_arrays)


def tipo_a_c(tipo, structs=(), arrays=()):
    if tipo in TIPO_C:
        return TIPO_C[tipo]
    if tipo in structs or tipo in arrays or tipo.startswith('array__'):
        return tipo
    return 'int32_t'


def tipo_a_llvm(t, structs=(), arrays=()):
    if t in TIPO_LLVM:
        return TIPO_LLVM[t]
    if t in structs:
        return '%' + t
    if t in arrays or (isinstance(t, str) and t.startswith('array__')):
        return '%' + t
    return 'i32'


def nombre_tipo(t):
    if isinstance(t, tuple) and len(t) == 3 and t[0] == 'fn':
        return 'fn(%s) -> %s' % (', '.join(nombre_tipo(p) for p in t[2]), nombre_tipo(t[1]))
    if es_option(t):
        return 'Option<%s>' % nombre_tipo(t[1])
    if es_result(t):
        return 'Result<%s, %s>' % (nombre_tipo(t[1]), nombre_tipo(t[2]))
    if es_tupla(t):
        elems = ', '.join(nombre_tipo(a) for a in t[2])
        if len(t[2]) == 1:
            elems += ','
        return '(%s)' % elems
    if es_ref(t):
        return ('&mut ' if t[1] else '&') + nombre_tipo(t[2])
    if es_struct_generico(t):
        return '%s<%s>' % (t[1], ', '.join(nombre_tipo(a) for a in t[2]))
    if es_array(t):
        if t.get('n') is None:
            return '[%s]' % nombre_tipo(t['array'])
        return '[%s; %s]' % (nombre_tipo(t['array']), t.get('n'))
    return str(t)


def _falla_tipo(mensaje, nodo, error):
    if error is None:
        raise ErrorTipoInvalido(mensaje)
    raise error(mensaje, nodo=nodo)


def valida_payload_op(tipo, interno, nodo=None, error=None):
    if interno == 'void':
        _falla_tipo('%s no admite %s como tipo interno' % (
            tipo, nombre_tipo(interno)), nodo, error)


def normaliza_tipo(t, nodo=None, error=None):
    """Convierte las anotaciones del parser a tipos canonicos.

    Option<T> -> ('option', T) y Result<T, E> -> ('result', T, E).
    Los tipos fn se mantienen como tuplas ('fn', ret, params).
    Con error=ErrorTipos conserva los diagnosticos de la semantica.
    """
    if t is None:
        return None
    if isinstance(t, str):
        return t
    if isinstance(t, tuple):
        if len(t) == 2 and t[0] == 'tuple':
            elems = tuple(normaliza_tipo(x, nodo, error) for x in t[1])
            if not elems:
                _falla_tipo('tupla vacia no permitida', nodo, error)
            return ('struct', '__tupla%d' % len(elems), elems)
        if es_tipo_fn(t):
            return ('fn', normaliza_tipo(t[1], nodo, error),
                    tuple(normaliza_tipo(p, nodo, error) for p in t[2]))
        if es_option(t):
            interno = normaliza_tipo(t[1], nodo, error)
            valida_payload_op(tipo='Option', interno=interno, nodo=nodo, error=error)
            return ('option', interno)
        if es_result(t):
            ok_t = normaliza_tipo(t[1], nodo, error)
            err_t = normaliza_tipo(t[2], nodo, error)
            valida_payload_op('Result', ok_t, nodo=nodo, error=error)
            valida_payload_op('Result', err_t, nodo=nodo, error=error)
            return ('result', ok_t, err_t)
        if es_ref(t):
            interno = normaliza_tipo(t[2], nodo, error)
            if es_ref(interno):
                _falla_tipo('referencia a referencia no soportada', nodo, error)
            if interno == 'void':
                _falla_tipo('referencia a void no permitida', nodo, error)
            return ('ref', bool(t[1]), interno)
        return t
    if isinstance(t, dict):
        if 'ref' in t:
            interno = normaliza_tipo(t['ref'], nodo, error)
            if es_ref(interno):
                _falla_tipo('referencia a referencia no soportada', nodo, error)
            if interno == 'void':
                _falla_tipo('referencia a void no permitida', nodo, error)
            return ('ref', bool(t.get('mut')), interno)
        if 'base' in t:
            base = t['base']
            args = t.get('generico') or []
            if base == 'Option':
                if len(args) != 1:
                    _falla_tipo('Option necesita 1 argumento de tipo', nodo, error)
                interno = normaliza_tipo(args[0], nodo, error)
                valida_payload_op('Option', interno, nodo=nodo, error=error)
                return ('option', interno)
            if base == 'Result':
                if len(args) != 2:
                    _falla_tipo('Result necesita 2 argumentos de tipo (Ok, Err)', nodo, error)
                ok_t = normaliza_tipo(args[0], nodo, error)
                err_t = normaliza_tipo(args[1], nodo, error)
                valida_payload_op('Result', ok_t, nodo=nodo, error=error)
                valida_payload_op('Result', err_t, nodo=nodo, error=error)
                return ('result', ok_t, err_t)
            if base == 'Mapa' and len(args) == 1:
                # atajo: Mapa<T> = claves T, valores T (Mapa<i32> = i32->i32)
                a = normaliza_tipo(args[0], nodo, error)
                return ('struct', 'Mapa', (a, a))
            return ('struct', base, tuple(normaliza_tipo(a, nodo, error) for a in args))
        if 'array' in t:
            n = t.get('n')
            if n is not None and (not isinstance(n, int) or isinstance(n, bool) or n <= 0):
                _falla_tipo('longitud de array invalida: %r' % (n,), nodo, error)
            return {'array': normaliza_tipo(t['array'], nodo, error), 'n': n}
        return {k: normaliza_tipo(v, nodo, error) for k, v in t.items()}
    if isinstance(t, list):
        return [normaliza_tipo(x, nodo, error) for x in t]
    return t


def mangle_tipo(t):
    if es_array(t):
        elem = mangle_tipo(t['array'])
        n = t.get('n')
        return 'array_%s_%s' % (elem, n) if n is not None else 'array_%s_open' % elem
    if es_ref(t):
        return ('refmut_' if t[1] else 'ref_') + mangle_tipo(t[2])
    txt = t if isinstance(t, str) else nombre_tipo(t)
    return re.sub(r'[^A-Za-z0-9]+', '_', txt).strip('_') or 't'


def componente_ir(t, nodo=None, error=None):
    if isinstance(t, str):
        return re.sub(r'[^A-Za-z0-9_]', '_', t).strip('_') or 't'
    return nombre_ir_tipo(t, nodo=nodo, error=error)


def nombre_ir_tipo(t, nodo=None, error=None):
    """Nombre valido y determinista de un tipo en la IR (Option__i32, ...)."""
    t = normaliza_tipo(t, nodo, error)
    if es_option(t):
        return 'Option__' + componente_ir(t[1], nodo=nodo, error=error)
    if es_result(t):
        return ('Result__' + componente_ir(t[1], nodo=nodo, error=error)
                + '__' + componente_ir(t[2], nodo=nodo, error=error))
    if es_struct_generico(t):
        sufijo = '__'.join(componente_ir(a, nodo=nodo, error=error) for a in t[2])
        return t[1] + ('__' + sufijo if sufijo else '')
    if es_tipo_fn(t):
        return 'fn'
    if es_ref(t):
        return ('refmut__' if t[1] else 'ref__') + componente_ir(t[2], nodo=nodo, error=error)
    if es_array(t):
        n = t.get('n')
        if n is None:
            _falla_tipo('array sin longitud fija no tiene nombre IR: %s' % nombre_tipo(t),
                        nodo, error)
        return nombre_array_ir(componente_ir(t['array'], nodo=nodo, error=error), n)
    if isinstance(t, str):
        return t
    return mangle_tipo(t)


def clave_tipo(t):
    """Representacion hashable de un tipo canonico para cachear especializaciones."""
    if es_array(t):
        return ('array', clave_tipo(t['array']), t.get('n'))
    if isinstance(t, tuple):
        return tuple(clave_tipo(x) for x in t)
    return t
