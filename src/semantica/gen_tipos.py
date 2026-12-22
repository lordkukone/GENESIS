# -*- coding: utf-8 -*-
"""GENESIS - analisis semantico y de tipos del subconjunto v0.1.
Usa el AST del parser (gen_parser.py) y comprueba:
  - nombres declarados antes de usarse
  - tipos de variables, operaciones, llamadas y returns
  - condiciones booleanas
Sin dependencias. Uso: python gen_tipos.py archivo.gen
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'parser'))
from gen_parser import parsear  # noqa: E402


class ErrorTipos(Exception):
    def __init__(self, mensaje, nodo=None):
        self.mensaje = mensaje
        self.linea = None
        self.columna = None
        self.span = None
        if nodo is not None:
            self.ubicar(nodo)
        super().__init__(mensaje)

    def ubicar(self, nodo):
        span = getattr(nodo, 'span', None)
        if span:
            self.linea = span.get('linea')
            self.columna = span.get('columna')
            self.span = span
        return self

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


def _es_tipo_fn(t):
    return t == 'fn' or (isinstance(t, tuple) and len(t) == 3 and t[0] == 'fn')


def _tipo_fn(ret, params):
    return ('fn', ret or 'void', tuple(params))


def _compatible(esperado, real):
    return esperado == real or (esperado == 'fn' and _es_tipo_fn(real))


def _nombre_tipo(t):
    if isinstance(t, tuple) and len(t) == 3 and t[0] == 'fn':
        return 'fn(%s) -> %s' % (', '.join(_nombre_tipo(p) for p in t[2]), _nombre_tipo(t[1]))
    return str(t)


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


def _comprueba_expr(n, amb):
    k = n.kind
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
            raise ErrorTipos('negacion de ' + t)
        if n.attrs['op'] == '!' and t != 'bool':
            raise ErrorTipos('! de ' + t)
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
                    ta = comprueba_expr(a, amb)
                    esperado = params_fn[i]
                    if _es_tipo_fn(esperado):
                        if esperado == 'fn':
                            if not _es_tipo_fn(ta):
                                raise ErrorTipos('%s arg %d: esperaba fn, das %s' % (nombre, i + 1, _nombre_tipo(ta)))
                        elif ta != esperado:
                            raise ErrorTipos('%s arg %d: esperaba %s, das %s' % (nombre, i + 1, _nombre_tipo(esperado), _nombre_tipo(ta)))
                    elif ta != esperado:
                        raise ErrorTipos('%s arg %d: esperaba %s, das %s' % (nombre, i + 1, esperado, _nombre_tipo(ta)))
                ret_final = ret_fn or 'void'
                n.attrs['tipo_ret'] = ret_final
                return ret_final
            raise ErrorTipos('funcion no declarada: ' + nombre)
        if nombre == 'println':
            args = n.attrs['args']
            if not args or comprueba_expr(args[0], amb) != 'str':
                raise ErrorTipos('println necesita un str primero')
            for a in args[1:]:
                comprueba_expr(a, amb)
            n.attrs['tipo_ret'] = 'void'
            return 'void'
        ret, params = FUNCIONES[nombre]
        args = n.attrs['args']
        if len(args) != len(params):
            raise ErrorTipos('%s espera %d argumentos, le das %d' % (nombre, len(params), len(args)))
        enlaces = {}
        for i, a in enumerate(args):
            esperado = params[i]
            if _es_tipo_fn(esperado):
                ta = comprueba_expr(a, amb)
                if esperado == 'fn':
                    if not _es_tipo_fn(ta):
                        raise ErrorTipos('%s arg %d: esperaba fn, das %s' % (nombre, i + 1, _nombre_tipo(ta)))
                elif ta != esperado:
                    raise ErrorTipos('%s arg %d: esperaba %s, das %s' % (nombre, i + 1, _nombre_tipo(esperado), _nombre_tipo(ta)))
                continue
            ta = comprueba_expr(a, amb)
            if esperado.startswith('$'):
                if esperado in enlaces and enlaces[esperado] != ta:
                    raise ErrorTipos('%s: el generico %s no cuadra (%s vs %s)' % (nombre, esperado, _nombre_tipo(enlaces[esperado]), _nombre_tipo(ta)))
                enlaces[esperado] = ta
            elif ta != esperado:
                raise ErrorTipos('%s arg %d: esperaba %s, das %s' % (nombre, i + 1, esperado, _nombre_tipo(ta)))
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
            tc = comprueba_expr(ce, amb)
            if tc != definidos[cn]:
                raise ErrorTipos('%s.%s es %s, das %s' % (tipo, cn, definidos[cn], tc))
        for cn in definidos:
            if cn not in [c for c, _ in n.attrs['campos']]:
                raise ErrorTipos('falta el campo %s en %s' % (cn, tipo))
        return tipo
    if k == 'arraylit':
        if not n.attrs['items']:
            raise ErrorTipos('array vacio')
        t0 = comprueba_expr(n.attrs['items'][0], amb)
        for it in n.attrs['items'][1:]:
            if comprueba_expr(it, amb) != t0:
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
            raise ErrorTipos('cast de %s a %s' % (t, destino))
        return destino
    if k == 'campo':
        tb = comprueba_expr(n.attrs['base'], amb)
        nombre = n.attrs['nombre']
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
    if k == 'campo':
        raise ErrorTipos('acceso a campo no soportado aun')
    raise ErrorTipos('nodo desconocido: ' + k)


def comprueba_expr(n, amb):
    try:
        return _comprueba_expr(n, amb)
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
        t = comprueba_expr(s.attrs['valor'], amb)
        anot = s.attrs.get('tipo')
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
        v = comprueba_expr(s.attrs['valor'], amb)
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
            raise ErrorTipos('la condicion del if es ' + c)
        a = comprueba_bloque(s.attrs['si'], amb, tipo_ret, en_bucle)
        b = False
        if s.attrs['no']:
            b = comprueba_bloque(s.attrs['no'], amb, tipo_ret, en_bucle)
        return a and b
    if k == 'while':
        c = comprueba_expr(s.attrs['cond'], amb)
        if c != 'bool':
            raise ErrorTipos('la condicion del while es ' + c)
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
            raise ErrorTipos('assert necesita bool, das ' + t)
        return False
    if k == 'panic':
        t = comprueba_expr(s.attrs['msg'], amb)
        if t != 'str':
            raise ErrorTipos('panic necesita str, das ' + t)
        return True
    if k == 'match':
        comprueba_expr(s.attrs['valor'], amb)
        todos_terminan = True
        hay_default = False
        for patron, cuerpo in s.attrs['brazos']:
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
            t = comprueba_expr(valor, amb)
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


def analiza(ast):
    # 0) estado limpio en cada compilacion + funciones nativas y structs
    FUNCIONES.clear()
    ESTRUCTURAS.clear()
    FUNCIONES['println'] = ('void', ['str'])
    FUNCIONES['lee'] = ('i32', [])
    FUNCIONES['argv'] = ('i32', ['i32'])
    for d in ast.attrs['decls']:
        if d.kind == 'struct':
            ESTRUCTURAS[d.attrs['nombre']] = {c: t for c, t in d.attrs['campos']}
        if d.kind == 'impl':
            for m in d.attrs['metodos']:
                for p in m.attrs['params']:
                    if p.attrs['nombre'] == 'self' and not p.attrs['tipo']:
                        p.attrs['tipo'] = d.attrs['tipo']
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
            params = [mapa.get(p.attrs['tipo'], p.attrs['tipo']) for p in d.attrs['params']]
            ret = d.attrs['ret']
            if _es_tipo_fn(ret) or ret == 'fn':
                raise ErrorTipos('%s: retorno de tipo fn no soportado' % d.attrs['nombre'], nodo=d)
            if ret is None and d.attrs['cuerpo'] is not None and d.attrs['cuerpo'].kind != 'bloque':
                ret = '$INF'
            if ret in mapa:
                ret = mapa[ret]
            FUNCIONES[d.attrs['nombre']] = (ret, params)
    for d in ast.attrs['decls']:
        if d.kind == 'impl':
            for m in d.attrs['metodos']:
                viejo = m.attrs['nombre']
                firma = FUNCIONES.get(viejo)
                if firma:
                    nuevo = d.attrs['tipo'] + '_' + viejo
                    FUNCIONES[nuevo] = firma
                    m.attrs['nombre'] = nuevo
    # 1b) inferir el retorno de funciones sin tipo declarado (lambdas)
    for d in firmas:
        ret, params = FUNCIONES.get(d.attrs['nombre'], (None, []))
        if ret == '$INF':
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
        termina = (comprueba_bloque(cuerpo, amb, ret) if cuerpo.kind == 'bloque'
                   else comprueba_expr(cuerpo, amb) == ret or ret is None)
        if ret and not termina and cuerpo.kind == 'bloque':
            print('AVISO: %s declara -> %s pero puede no retornar' % (d.attrs['nombre'], ret))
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
