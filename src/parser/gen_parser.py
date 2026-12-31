# -*- coding: utf-8 -*-
"""GENESIS - lexer, parser y AST del subconjunto inicial (v0.1).
Sin dependencias: solo Python estandar.
Uso:  python gen_parser.py archivo.gen   -> imprime el AST en JSON
"""
import json
import os
import re
import sys


class ErrorSintaxis(SyntaxError):
    """Error de sintaxis con codigo, mensaje y posicion uniformes."""
    fase = 'sintaxis'

    def __init__(self, mensaje, linea=None, columna=None, codigo='SYN001', ruta=''):
        self.codigo = codigo
        self.mensaje = mensaje
        self.linea = linea
        self.columna = columna
        self.ruta = ruta
        super().__init__(mensaje)

    def __str__(self):
        if self.linea is not None:
            if self.columna is not None:
                return 'linea %d, columna %d: %s' % (
                    self.linea, self.columna, self.mensaje)
            return 'linea %s: %s' % (self.linea, self.mensaje)
        return self.mensaje

    def to_dict(self):
        return {'fase': self.fase, 'codigo': self.codigo, 'mensaje': self.mensaje,
                'linea': self.linea, 'columna': self.columna, 'ruta': self.ruta}


# ------------------------------------------------------------------- LEXER
TOKENS = [
    ('FLOAT', r'\d+\.\d+(?:f32|f64)?'),
    ('CHAR', r"'[^']'"),
    ('NUM', r'\d+'),
    ('STRING', r'"[^"\n]*"'),
    ('ID', r'[A-Za-z_][A-Za-z0-9_]*'),
    ('COMMENT', r'//[^\n]*'),
    ('OP', r'==|!=|<=|>=|=>|->|\.\.|\+=|-=|\*=|\/=|%=|<<|>>|&&|\|\||::|\?\?|[+\-*/=<>(){},:;\[\].@&|^~%!?]'),
    ('WS', r'[ \t\r\n]+'),
]


def lex(texto):
    texto = texto.lstrip('\ufeff')  # tolera el BOM de editores de Windows
    pieza = '|'.join('(?P<%s>%s)' % (n, p) for n, p in TOKENS)
    salida = []
    pos = 0
    linea = 1
    columna = 1
    for m in re.finditer(pieza, texto):
        if m.start() != pos:
            raise ErrorSintaxis('caracter inesperado: %r' % (
                texto[pos:m.start()],), linea=linea, columna=columna)
        tipo = m.lastgroup
        valor = m.group()
        pos = m.end()
        if tipo == 'WS':
            if '\n' in valor:
                linea += valor.count('\n')
                columna = len(valor.rsplit('\n', 1)[1]) + 1
            else:
                columna += len(valor)
            continue
        if tipo == 'COMMENT':
            columna += len(valor)
            continue
        # En `t.0.1` el lexer ve `0.1` como FLOAT tras el punto; lo dividimos
        # en campos numericos para permitir cadenas de acceso a tuplas.
        if (tipo == 'FLOAT' and salida and salida[-1][0] == 'OP'
                and salida[-1][1] == '.' and re.match(r'^\d+\.\d+$', valor)):
            col = columna
            for j, parte in enumerate(valor.split('.')):
                if j:
                    salida.append(('OP', '.', linea, col))
                    col += 1
                salida.append(('NUM', parte, linea, col))
                col += len(parte)
            columna += len(valor)
            continue
        salida.append((tipo, valor, linea, columna))
        columna += len(valor)
    salida.append(('EOF', '', linea, columna))
    return salida


def _a_json(valor):
    """Convierte recursivamente Nodo/listas/tuplas/dicts a datos JSON."""
    if isinstance(valor, Nodo):
        return valor.to_dict()
    if isinstance(valor, list):
        return [_a_json(x) for x in valor]
    if isinstance(valor, tuple):
        return [_a_json(x) for x in valor]
    if isinstance(valor, dict):
        return {str(k): _a_json(v) for k, v in valor.items()}
    return valor


def nombres_patron(pat):
    """Nombres ligados por un patron, en orden y sin comodines."""
    if pat is None:
        return []
    if isinstance(pat, str):
        return [] if pat in ('_', '..') else [pat]
    if isinstance(pat, (tuple, list)) and pat:
        if pat[0] == 'tuplepat':
            res = []
            for sub in pat[1] or []:
                res.extend(nombres_patron(sub))
            return res
        if pat[0] == 'structpat':
            res = []
            for cn, sub in pat[2] or []:
                if cn != '..':
                    res.extend(nombres_patron(sub))
            return res
        if pat[0] == 'enum' and len(pat) == 5:
            forma, binds = pat[3], pat[4] or []
            res = []
            if forma == 'tupla':
                for sub in binds:
                    res.extend(nombres_patron(sub))
            elif forma == 'struct':
                for cn, sub in binds:
                    if cn != '..':
                        res.extend(nombres_patron(sub))
            return res
        if (len(pat) == 2 and isinstance(pat[0], str)
                and pat[0] in ('Some', 'None', 'Ok', 'Err')):
            return nombres_patron(pat[1]) if pat[1] is not None else []
    return []


def _nombres_usados_ast(nodo, res=None):
    if res is None:
        res = set()
    if isinstance(nodo, Nodo):
        if nodo.kind == 'id':
            res.add(nodo.attrs.get('nombre'))
        for valor in nodo.attrs.values():
            _nombres_usados_ast(valor, res)
    elif isinstance(nodo, (list, tuple)):
        for valor in nodo:
            _nombres_usados_ast(valor, res)
    return res


# ------------------------------------------------------------------- AST
class Nodo:
    def __init__(self, kind, span=None, **attrs):
        self.kind = kind
        self.span = span
        self.attrs = attrs

    def to_dict(self):
        d = {'kind': self.kind, 'span': dict(self.span) if self.span else None}
        for k, v in self.attrs.items():
            d[k] = _a_json(v)
        return d


# ------------------------------------------------------------------- PARSER
class Parser:
    def __init__(self, tokens):
        self.t = tokens
        self.i = 0

    def mira(self, k=0):
        return self.t[self.i + k]

    def _span(self, ini):
        tok = self.t[self.i - 1] if self.i > 0 else self.t[0]
        return {
            'linea': ini[2], 'columna': ini[3],
            'linea_fin': tok[2], 'columna_fin': tok[3] + len(tok[1]),
        }

    def _nodo(self, kind, pos, **attrs):
        return Nodo(kind, span=self._span(pos), **attrs)

    def come(self, valor=None, tipo=None):
        tok = self.t[self.i]
        if valor is not None and tok[1] != valor:
            raise ErrorSintaxis('esperaba %r, vi %r' % (valor, tok[1]),
                                linea=tok[2], columna=tok[3])
        if tipo is not None and tok[0] != tipo:
            raise ErrorSintaxis('esperaba %s, vi %r' % (tipo, tok[1]),
                                linea=tok[2], columna=tok[3])
        self.i += 1
        return tok

    def es(self, valor):
        return self.t[self.i][1] == valor

    # programa := (modulo | fn)*
    def programa(self):
        decls = []
        ini_prog = self.mira()
        while self.mira()[0] != 'EOF':
            ini = self.mira()
            if self.es('module'):
                self.come('module')
                nombre = self.come(tipo='ID')[1]
                self.come(';')
                decls.append(self._nodo('module', ini, nombre=nombre))
            elif self.es('use'):
                self.come('use')
                partes = [self.come(tipo='ID')[1]]
                while self.es('::') or self.es('.'):
                    self.come()
                    partes.append(self.come(tipo='ID')[1])
                self.come(';')
                decls.append(self._nodo('use', ini, ruta='::'.join(partes)))
            elif self.es('const'):
                self.come('const')
                nombre = self.come(tipo='ID')[1]
                self.come(':')
                tp = self.tipo()
                self.come('=')
                v = self.expr()
                self.come(';')
                decls.append(self._nodo('const', ini, nombre=nombre, tipo=tp, valor=v))
            elif self.es('async'):
                self.come('async')
                d_async = self.fn()
                d_async.attrs['async'] = True
                decls.append(d_async)
            elif self.es('fn'):
                decls.append(self.fn())
            elif self.es('trait'):
                self.come('trait')
                nombre = self.come(tipo='ID')[1]
                if self.es('<'):
                    raise ErrorSintaxis('trait generico no soportado',
                                        linea=self.mira()[2], columna=self.mira()[3])
                self.come('{')
                metodos = []
                while not self.es('}'):
                    metodos.append(self.fn())
                self.come('}')
                decls.append(self._nodo('trait', ini, nombre=nombre, metodos=metodos))
            elif self.es('impl'):
                self.come('impl')
                if self.es('<'):
                    raise ErrorSintaxis('impl generico no soportado',
                                        linea=self.mira()[2], columna=self.mira()[3])
                primero = self.come(tipo='ID')[1]
                genericos = self._parametros_genericos()
                rasgo = None
                if self.es('for'):
                    if genericos:
                        raise ErrorSintaxis('impl generico de trait no soportado',
                                            linea=self.mira()[2], columna=self.mira()[3])
                    self.come('for')
                    tipo = self.come(tipo='ID')[1]
                    rasgo = primero
                else:
                    tipo = primero
                self.come('{')
                metodos = []
                while not self.es('}'):
                    _m = self.fn()
                    for _pp in _m.attrs.get('params', []):
                        if _pp.attrs.get('nombre') == 'self':
                            _tp = _pp.attrs.get('tipo')
                            if isinstance(_tp, dict) and _tp.get('ref') is None:
                                _tp['ref'] = tipo
                    metodos.append(_m)
                self.come('}')
                decls.append(self._nodo('impl', ini, rasgo=rasgo, tipo=tipo,
                                        genericos=genericos, metodos=metodos))
            elif self.es('struct'):
                self.come('struct')
                nombre = self.come(tipo='ID')[1]
                genericos = self._parametros_genericos()
                self.come('{')
                campos = []
                while not self.es('}'):
                    cn = self.come(tipo='ID')[1]
                    self.come(':')
                    ct = self.tipo()
                    campos.append((cn, ct))
                    if self.es(','):
                        self.come(',')
                self.come('}')
                decls.append(self._nodo('struct', ini, nombre=nombre, genericos=genericos, campos=campos))
            elif self.es('enum'):
                decls.append(self.enum_decl())
            else:
                raise ErrorSintaxis('se esperaba module o fn, vi %r' % (
                    self.mira()[1],), linea=self.mira()[2], columna=self.mira()[3])
        return Nodo('programa', span=self._span(ini_prog), decls=decls)

    # fn := 'fn' ID ('.' ID)? '(' params? ')' ('->' tipo)? ('=' expr | bloque)
    def fn(self):
        ini = self.mira()
        self.come('fn')
        nombre = self.come(tipo='ID')[1]
        receptor = None
        if self.es('.'):
            self.come('.')
            receptor = nombre
            nombre = self.come(tipo='ID')[1]
        genericos = self._parametros_genericos()
        self.come('(')
        params = []
        if not self.es(')'):
            while True:
                if self.mira()[0] == 'ID' and self.mira()[1] == 'self' and self.mira(1)[1] in (',', ')'):
                    tok_p = self.mira()
                    self.come()
                    params.append(self._nodo('param', tok_p, nombre='self', tipo=receptor))
                elif self.es('&'):
                    tok_p = self.mira()
                    self.come('&')
                    rmut = False
                    if self.es('mut'):
                        self.come('mut')
                        rmut = True
                    if self.mira()[0] == 'ID' and self.mira()[1] == 'self':
                        self.come()
                        params.append(self._nodo('param', tok_p, nombre='self',
                                                 tipo={'ref': receptor, 'mut': rmut}))
                    else:
                        raise ErrorSintaxis('en parametros de metodo: tras & solo se admite self o mut self',
                                            linea=tok_p[2], columna=tok_p[3])
                elif self.es('mut'):
                    tok_p = self.mira()
                    self.come('mut')
                    if self.mira()[0] == 'ID' and self.mira()[1] == 'self':
                        self.come()
                        params.append(self._nodo('param', tok_p, nombre='self',
                                                 mutable=True, tipo=receptor))
                    elif self.es('('):
                        patron = self._patron_tupla()
                        self.come(':')
                        pt = self.tipo()
                        params.append(self._nodo('param', tok_p, nombre=None,
                                                 patron=patron, mutable=True,
                                                 tipo=pt))
                    else:
                        pn = self.come(tipo='ID')[1]
                        self.come(':')
                        pt = self.tipo()
                        params.append(self._nodo('param', tok_p, nombre=pn,
                                                 mutable=True, tipo=pt))
                elif self.es('('):
                    tok_p = self.mira()
                    patron = self._patron_tupla()
                    self.come(':')
                    pt = self.tipo()
                    params.append(self._nodo('param', tok_p, nombre=None,
                                             patron=patron, tipo=pt))
                else:
                    tok_p = self.mira()
                    pn = self.come(tipo='ID')[1]
                    self.come(':')
                    pt = self.tipo()
                    params.append(self._nodo('param', tok_p, nombre=pn, tipo=pt))
                if not self.es(','):
                    break
                self.come(',')
        self.come(')')
        ret = None
        if self.es('->'):
            self.come('->')
            ret = self.tipo()
        if self.es(';'):
            self.come(';')
            cuerpo = None
        elif self.es('='):
            self.come('=')
            cuerpo = self.expr()
        else:
            cuerpo = self.bloque()
        self._nombra_params_patron(params, cuerpo)
        return self._nodo('fn', ini, nombre=nombre, receptor=receptor, genericos=genericos, params=params, ret=ret, cuerpo=cuerpo)

    def _nombra_params_patron(self, params, cuerpo):
        if not any(p.attrs.get('patron') is not None for p in params):
            return
        usados = set()
        for p in params:
            if p.attrs.get('nombre'):
                usados.add(p.attrs['nombre'])
            usados.update(nombres_patron(p.attrs.get('patron')))
        if cuerpo is not None:
            _nombres_usados_ast(cuerpo, usados)
        for i, p in enumerate(params):
            if p.attrs.get('patron') is None:
                continue
            base = '__patron%d' % i
            nombre = base
            n = 2
            while nombre in usados:
                nombre = '%s_%d' % (base, n)
                n += 1
            p.attrs['nombre'] = nombre
            usados.add(nombre)

    # enum := 'enum' ID '{' variante (',' variante)* ','? '}'
    # variante := ID | ID '(' tipo (',' tipo)* ')' | ID '{' campo (',' campo)* ','? '}'
    def enum_decl(self):
        ini = self.mira()
        self.come('enum')
        nombre = self.come(tipo='ID')[1]
        genericos = self._parametros_genericos()
        self.come('{')
        variantes = []
        while not self.es('}'):
            tok_v = self.mira()
            vn = self.come(tipo='ID')[1]
            forma = 'unit'
            campos = []
            if self.es('('):
                self.come('(')
                forma = 'tupla'
                idx = 0
                if not self.es(')'):
                    while True:
                        campos.append((str(idx), self.tipo()))
                        idx += 1
                        if not self.es(','):
                            break
                        self.come(',')
                self.come(')')
            elif self.es('{'):
                self.come('{')
                forma = 'struct'
                while not self.es('}'):
                    cn = self.come(tipo='ID')[1]
                    self.come(':')
                    campos.append((cn, self.tipo()))
                    if self.es(','):
                        self.come(',')
                self.come('}')
            variantes.append(self._nodo('variante', tok_v, nombre=vn, forma=forma, campos=campos))
            if self.es(','):
                self.come(',')
            elif not self.es('}'):
                raise ErrorSintaxis('esperaba , o } en enum, vi %r' % (
                    self.mira()[1],), linea=self.mira()[2], columna=self.mira()[3])
        self.come('}')
        return self._nodo('enum', ini, nombre=nombre, genericos=genericos, variantes=variantes)

    def tipo(self):
        if self.es('&'):
            self.come('&')
            mutable = False
            if self.es('mut'):
                self.come('mut')
                mutable = True
            return {'ref': self.tipo(), 'mut': mutable}
        if self.es('['):
            ini = self.mira()
            self.come('[')
            elem = self.tipo()
            n = None
            if self.es(';'):
                self.come(';')
                tok = self.mira()
                if tok[0] != 'NUM':
                    raise ErrorSintaxis('esperaba longitud de array, vi %r' % (
                        tok[1],), linea=tok[2], columna=tok[3])
                self.come()
                n = int(tok[1])
                if n <= 0:
                    raise ErrorSintaxis('la longitud del array debe ser > 0',
                                        linea=tok[2], columna=tok[3])
            self.come(']')
            return {'array': elem, 'n': n}
        if self.es('('):
            ini = self.mira()
            self.come('(')
            if self.es(')'):
                raise ErrorSintaxis('tipo de tupla vacio',
                                    linea=ini[2], columna=ini[3])
            elems = [self.tipo()]
            es_tupla = False
            while self.es(','):
                self.come(',')
                es_tupla = True
                if self.es(')'):
                    break
                elems.append(self.tipo())
            self.come(')')
            if not es_tupla:
                return elems[0]
            return ('tuple', tuple(elems))
        if self.es('fn') and self.mira(1)[1] == '(':
            self.come('fn')
            self.come('(')
            params = []
            if not self.es(')'):
                while True:
                    params.append(self.tipo())
                    if not self.es(','):
                        break
                    self.come(',')
            self.come(')')
            ret = 'void'
            if self.es('->'):
                self.come('->')
                ret = self.tipo()
            return ('fn', ret, tuple(params))
        nombre = self.come(tipo='ID')[1]
        while self.es('::'):
            self.come('::')
            nombre = nombre + '::' + self.come(tipo='ID')[1]
        # genericos simples: tensor<f16>[1024, 1024]
        if self.es('<'):
            self.come('<')
            args = [self.tipo()]
            while self.es(','):
                self.come(',')
                args.append(self.tipo())
            self._cierra_generico()
            return {'base': nombre, 'generico': args}
        return nombre

    def _parametros_genericos(self):
        genericos = []
        if self.es('<'):
            self.come('<')
            while True:
                genericos.append(self.come(tipo='ID')[1])
                if not self.es(','):
                    break
                self.come(',')
            self._cierra_generico()
        return genericos

    def _cierra_generico(self):
        # Soporta cierres anidados como Option<Result<i32, str>>, que el lexer
        # entrega como un unico token '>>'.
        if self.es('>>'):
            tok = self.t[self.i]
            self.t[self.i:self.i + 1] = [
                ('OP', '>', tok[2], tok[3]),
                ('OP', '>', tok[2], tok[3] + 1),
            ]
        self.come('>')

    # bloque := '{' (sentencia)* '}'
    def _if_encadenado(self):
        ini = self.mira()
        self.come('if')
        cond = self.expr()
        si = self.bloque()
        no = None
        if self.es('else'):
            self.come('else')
            if self.es('if'):
                hijo = self._if_encadenado()
                no = Nodo('bloque', span=hijo.span, sentencias=[hijo])
            else:
                no = self.bloque()
        return self._nodo('if', ini, cond=cond, si=si, no=no)

    def bloque(self):
        ini = self.mira()
        self.come('{')
        sents = []
        while not self.es('}'):
            sents.append(self.sentencia())
        self.come('}')
        return self._nodo('bloque', ini, sentencias=sents)

    def _patron_sub(self):
        tok = self.mira()
        if tok[1] == '(':
            return self._patron_tupla()
        if tok[0] == 'ID':
            self.come()
            nombre = tok[1]
            if nombre == '_':
                return None
            if self.es('::'):
                self.come('::')
                vt = self.come(tipo='ID')
                return self._patron_variante(nombre, vt[1])
            if self.es('{'):
                return self._patron_struct(nombre)
            if self.es('('):
                if nombre not in ('Some', 'Ok', 'Err'):
                    raise ErrorSintaxis('patron con argumentos no soportado: %r' % (
                        nombre,), linea=tok[2], columna=tok[3])
                self.come('(')
                sub = self._patron_sub()
                self.come(')')
                return (nombre, sub)
            if nombre == 'None':
                return ('None', None)
            return nombre
        raise ErrorSintaxis('esperaba variable o _ en patron: %r' % (tok[1],),
                            linea=tok[2], columna=tok[3])

    def _come_resto(self, cierre, mensaje):
        if not self.es('..'):
            return False
        self.come('..')
        if self.es(','):
            self.come(',')
        if not self.es(cierre):
            raise ErrorSintaxis(mensaje, linea=self.mira()[2], columna=self.mira()[3])
        return True

    def _patron_lista(self, cierre, sentinel, mensaje):
        binds = []
        extends = False
        if not self.es(cierre):
            while True:
                if self._come_resto(cierre, mensaje):
                    if sentinel:
                        binds.append(('..', None))
                    else:
                        extends = True
                    break
                binds.append(self._patron_sub())
                if self.es(','):
                    self.come(',')
                    if self.es(cierre):
                        break
                else:
                    break
        return tuple(binds), extends

    def _patron_campos(self, sentinel, mensaje):
        binds = []
        extends = False
        while not self.es('}'):
            if self._come_resto('}', mensaje):
                if sentinel:
                    binds.append(('..', None))
                else:
                    extends = True
                break
            cn = self.come(tipo='ID')[1]
            if self.es(':'):
                self.come(':')
                sub = self._patron_sub()
            else:
                sub = cn
            binds.append((cn, sub))
            if self.es(','):
                self.come(',')
        return tuple(binds), extends

    def _patron_tupla(self):
        self.come('(')
        binds, extends = self._patron_lista(
            ')', False, '.. debe ser el ultimo elemento del patron')
        self.come(')')
        return ('tuplepat', binds, extends)

    def _patron_struct(self, nombre):
        self.come('{')
        binds, extends = self._patron_campos(
            False, '.. debe ser el ultimo campo del patron')
        self.come('}')
        return ('structpat', nombre, binds, extends)

    def _patron_variante(self, nombre, variante):
        if self.es('('):
            self.come('(')
            binds, _ = self._patron_lista(
                ')', True, '.. debe ser el ultimo campo del patron')
            self.come(')')
            return ('enum', nombre, variante, 'tupla', binds)
        if self.es('{'):
            self.come('{')
            binds, _ = self._patron_campos(
                True, '.. debe ser el ultimo campo del patron')
            self.come('}')
            return ('enum', nombre, variante, 'struct', binds)
        return ('enum', nombre, variante, 'unit', ())

    def sentencia(self):
        ini = self.mira()
        if self.es('let') or self.es('mut'):
            mut = False
            if self.es('let'):
                self.come('let')
                if self.es('mut'):
                    self.come('mut')
                    mut = True
            else:
                self.come('mut')
                mut = True
            if self.es('('):
                patron = self._patron_tupla()
                nombre = None
            else:
                patron = None
                nombre = self.come(tipo='ID')[1]
            anotacion = None
            if self.es(':'):
                self.come(':')
                anotacion = self.tipo()
            self.come('=')
            v = self.expr()
            self.come(';')
            attrs = dict(nombre=nombre, mutable=mut, tipo=anotacion, valor=v)
            if patron is not None:
                attrs['patron'] = patron
            return self._nodo('let', ini, **attrs)
        if self.es('if'):
            self.come('if')
            cond = self.expr()
            si = self.bloque()
            no = None
            if self.es('else'):
                self.come('else')
                if self.es('if'):
                    hijo = self._if_encadenado()
                    no = Nodo('bloque', span=hijo.span, sentencias=[hijo])
                else:
                    no = self.bloque()
            return self._nodo('if', ini, cond=cond, si=si, no=no)
        if self.es('while'):
            self.come('while')
            cond = self.expr()
            return self._nodo('while', ini, cond=cond, cuerpo=self.bloque())
        if self.es('for'):
            self.come('for')
            v = self.come(tipo='ID')[1]
            self.come('in')
            valor_ini = self.expr()
            self.come('..')
            fin = self.expr()
            return self._nodo('for', ini, var=v, ini=valor_ini, fin=fin, cuerpo=self.bloque())
        if self.es('assert'):
            self.come('assert')
            c = self.expr()
            self.come(';')
            return self._nodo('assert', ini, cond=c)
        if self.es('panic'):
            self.come('panic')
            self.come('(')
            msg = self.expr()
            self.come(')')
            self.come(';')
            return self._nodo('panic', ini, msg=msg)
        if self.es('match'):
            self.come('match')
            valor = self.expr()
            self.come('{')
            brazos = []
            while not self.es('}'):
                tok = self.mira()
                if tok[0] == 'NUM':
                    self.come()
                    patron = int(tok[1])
                else:
                    patron = self._patron_sub()
                    if patron is None:
                        patron = '_'
                self.come('=>')
                if self.es('{'):
                    cuerpo = self.bloque()
                elif self.es('return'):
                    tok_arm = self.mira()
                    self.come('return')
                    v = self.expr()
                    if self.es(';') or self.es(','):
                        self.come()
                    cuerpo = self._nodo('return', tok_arm, valor=v)
                elif self.es('break') or self.es('continue'):
                    cuerpo = self.sentencia()
                else:
                    tok_arm = self.mira()
                    cuerpo = self._nodo('exprstmt', tok_arm, expr=self.expr())
                brazos.append((patron, cuerpo))
                if self.es(','):
                    self.come(',')
            self.come('}')
            return self._nodo('match', ini, valor=valor, brazos=brazos)
        if self.es('break'):
            self.come('break')
            self.come(';')
            return self._nodo('break', ini)
        if self.es('continue'):
            self.come('continue')
            self.come(';')
            return self._nodo('continue', ini)
        if self.es('return'):
            self.come('return')
            v = None if self.es(';') else self.expr()
            self.come(';')
            return self._nodo('return', ini, valor=v)
        if self.es('gpu') or self.es('rt'):
            clase = self.come()[1]
            if clase == 'gpu':
                self.come('(')
                unidad = self.come(tipo='ID')[1]
                self.come(')')
            else:
                unidad = 'rt'
            return self._nodo('gpu', ini, unidad=unidad, cuerpo=self.bloque())
        e = self.expr()
        if self.es('=') or self.es('+=') or self.es('-=') or self.es('*=') or self.es('/=') or self.es('%='):
            op = self.come()[1]
            v = self.expr()
            self.come(';')
            return self._nodo('assign', ini, target=e, op=op, valor=v)
        self.come(';')
        return self._nodo('exprstmt', ini, expr=e)

    # expresiones con precedencia
    def expr(self):
        ini = self.mira()
        n = self.o_logico()
        while self.es('??'):
            self.come('??')
            n = self._nodo('binop', ini, op='??', izq=n, der=self.o_logico())
        return n

    def o_logico(self):
        ini = self.mira()
        n = self.y_logico()
        while self.es('||'):
            self.come('||')
            n = self._nodo('binop', ini, op='||', izq=n, der=self.y_logico())
        return n

    def y_logico(self):
        ini = self.mira()
        n = self.o_bits()
        while self.es('&&'):
            self.come('&&')
            n = self._nodo('binop', ini, op='&&', izq=n, der=self.o_bits())
        return n

    def o_bits(self):
        ini = self.mira()
        n = self.xor_bits()
        while self.es('|'):
            self.come('|')
            n = self._nodo('binop', ini, op='|', izq=n, der=self.xor_bits())
        return n

    def xor_bits(self):
        ini = self.mira()
        n = self.y_bits()
        while self.es('^'):
            self.come('^')
            n = self._nodo('binop', ini, op='^', izq=n, der=self.y_bits())
        return n

    def y_bits(self):
        ini = self.mira()
        n = self.comparacion()
        while self.es('&'):
            self.come('&')
            n = self._nodo('binop', ini, op='&', izq=n, der=self.comparacion())
        return n

    def comparacion(self):
        ini = self.mira()
        n = self.suma()
        while self.mira()[1] in ('==', '!=', '<', '>', '<=', '>='):
            op = self.come()[1]
            n = self._nodo('binop', ini, op=op, izq=n, der=self.suma())
        return n

    def suma(self):
        ini = self.mira()
        n = self.desplazamiento()
        while self.mira()[1] in ('+', '-'):
            op = self.come()[1]
            n = self._nodo('binop', ini, op=op, izq=n, der=self.desplazamiento())
        return n

    def desplazamiento(self):
        ini = self.mira()
        n = self.producto()
        while self.mira()[1] in ('<<', '>>'):
            op = self.come()[1]
            n = self._nodo('binop', ini, op=op, izq=n, der=self.producto())
        return n

    def producto(self):
        ini = self.mira()
        n = self.unario()
        while self.mira()[1] in ('*', '/', '@', '%'):
            op = self.come()[1]
            n = self._nodo('binop', ini, op=op, izq=n, der=self.unario())
        return n

    def unario(self):
        ini = self.mira()
        if self.mira()[1] == '&':
            self.come('&')
            mutable = False
            if self.es('mut'):
                self.come('mut')
                mutable = True
            n = self._nodo('ref', ini, mutable=mutable, valor=self.unario())
        elif self.mira()[1] in ('-', '!', '~'):
            op = self.come()[1]
            n = self._nodo('unop', ini, op=op, valor=self.unario())
        else:
            n = self.llamada()
        while self.es('as'):
            self.come('as')
            n = self._nodo('cast', ini, valor=n, tipo=self.tipo())
        return n

    def _intenta_structlit_generico(self):
        if not self.es('<'):
            return None
        pos = self.i
        copia = self.t[:]
        try:
            self.come('<')
            args = [self.tipo()]
            while self.es(','):
                self.come(',')
                args.append(self.tipo())
            self._cierra_generico()
        except SyntaxError:
            self.i = pos
            self.t = copia
            return None
        if not (self.es('::') or (self.es('{')
                and self.mira(1)[0] == 'ID' and self.mira(2)[1] == ':')):
            self.i = pos
            self.t = copia
            return None
        return args

    def llamada(self):
        ini = self.mira()
        n = self.primario()
        if n.kind == 'id' and self.es('<'):
            args_tipo = self._intenta_structlit_generico()
            if args_tipo is not None:
                if self.es('::'):
                    self.come('::')
                    vt = self.come(tipo='ID')
                    n = self._nodo('enumvar', ini, enum=n.attrs['nombre'],
                                   variante=vt[1], tipo_args=args_tipo)
                else:
                    self.come('{')
                    campos = []
                    while not self.es('}'):
                        cn = self.come(tipo='ID')[1]
                        self.come(':')
                        campos.append((cn, self.expr()))
                        if self.es(','):
                            self.come(',')
                    self.come('}')
                    n = self._nodo('structlit', ini, tipo=n, campos=campos, tipo_args=args_tipo)
        if n.kind == 'id' and self.es('::'):
            self.come('::')
            vt = self.come(tipo='ID')
            n = self._nodo('enumvar', ini, enum=n.attrs['nombre'], variante=vt[1])
        while True:
            if self.es('('):
                self.come('(')
                args = []
                if not self.es(')'):
                    args.append(self.expr())
                    while self.es(','):
                        self.come(',')
                        args.append(self.expr())
                self.come(')')
                n = self._nodo('llamada', ini, fn=n, args=args)
            elif self.es('.'):
                self.come('.')
                tok = self.mira()
                if tok[0] == 'NUM':
                    self.come(tipo='NUM')
                    campo = '_' + tok[1]
                else:
                    campo = self.come(tipo='ID')[1]
                n = self._nodo('campo', ini, base=n, nombre=campo)
            elif self.es('['):
                self.come('[')
                indice = self.expr()
                self.come(']')
                n = self._nodo('index', ini, base=n, indice=indice)
            elif self.es('?'):
                self.come('?')
                n = self._nodo('propagar', ini, valor=n)
            elif self.es('{'):
                # literal de struct: Nombre { campo: valor, ... }
                if self.mira(1)[0] == 'ID' and self.mira(2)[1] == ':':
                    self.come('{')
                    campos = []
                    while not self.es('}'):
                        cn = self.come(tipo='ID')[1]
                        self.come(':')
                        campos.append((cn, self.expr()))
                        if self.es(','):
                            self.come(',')
                    self.come('}')
                    n = self._nodo('structlit', ini, tipo=n, campos=campos)
                else:
                    break
            else:
                break
        return n

    def _interp(self, tok_s, texto):
        """Cadena con interpolacion: "hola $nombre" / "doble ${n * 2}".
        Devuelve un nodo interp con partes (str literales y expresiones)."""
        partes = []
        buf = []
        i = 0
        n = len(texto)
        while i < n:
            c = texto[i]
            if c == '$' and i + 1 < n:
                sig = texto[i + 1]
                if sig == '{':
                    if buf:
                        partes.append(self._nodo('str', tok_s, valor=''.join(buf)))
                        buf = []
                    j = texto.find('}', i + 2)
                    if j < 0:
                        raise ErrorSintaxis('interpolacion sin cerrar: falta }',
                                            linea=tok_s[2], columna=tok_s[3])
                    interno = texto[i + 2:j]
                    sub = Parser(lex(interno))
                    expr = sub.expr()
                    if sub.mira()[0] != 'EOF':
                        raise ErrorSintaxis('interpolacion ${...}: sobra texto: %r' % (
                            interno,), linea=tok_s[2], columna=tok_s[3])
                    partes.append(expr)
                    i = j + 1
                    continue
                if sig.isalpha() or sig == '_':
                    if buf:
                        partes.append(self._nodo('str', tok_s, valor=''.join(buf)))
                        buf = []
                    j = i + 1
                    while j < n and (texto[j].isalnum() or texto[j] == '_'):
                        j += 1
                    partes.append(self._nodo('id', tok_s, nombre=texto[i + 1:j]))
                    i = j
                    continue
            buf.append(c)
            i += 1
        if buf:
            partes.append(self._nodo('str', tok_s, valor=''.join(buf)))
        return self._nodo('interp', tok_s, partes=partes)

    def _if_expr(self, tok_s):
        """if como EXPRESION: if cond { expr } else if cond2 { expr } else { expr }"""
        cond = self.expr()
        self.come('{')
        si = self.expr()
        self.come('}')
        if not self.es('else'):
            raise ErrorSintaxis('if como expresion necesita else',
                                linea=tok_s[2], columna=tok_s[3])
        self.come('else')
        if self.es('if'):
            tok2 = self.mira()
            self.come('if')
            no = self._if_expr(tok2)
        else:
            self.come('{')
            no = self.expr()
            self.come('}')
        return self._nodo('ifexpr', tok_s, cond=cond, si=si, no=no)

    def primario(self):
        tok = self.t[self.i]
        if tok[0] == 'NUM':
            self.come()
            return self._nodo('num', tok, valor=int(tok[1]))
        if tok[0] == 'FLOAT':
            self.come()
            texto = tok[1]
            tipo = 'f32'
            if texto.endswith('f64'):
                tipo = 'f64'
                texto = texto[:-3]
            elif texto.endswith('f32'):
                texto = texto[:-3]
            return self._nodo('float', tok, valor=float(texto), tipo=tipo)
        if tok[0] == 'CHAR':
            self.come()
            return self._nodo('num', tok, valor=ord(tok[1][1]))
        if tok[0] == 'STRING':
            self.come()
            valor_s = tok[1][1:-1]
            if '$' in valor_s:
                return self._interp(tok, valor_s)
            return self._nodo('str', tok, valor=valor_s)
        if tok[0] == 'ID':
            self.come()
            if tok[1] == 'true':
                return self._nodo('bool', tok, valor=1)
            if tok[1] == 'false':
                return self._nodo('bool', tok, valor=0)
            if tok[1] == 'if':
                return self._if_expr(tok)
            if tok[1] == 'spawn':
                return self._nodo('spawn', tok, expr=self.llamada())
            if tok[1] == 'await':
                return self._nodo('await', tok, expr=self.unario())
            return self._nodo('id', tok, nombre=tok[1])
        if tok[1] == '||':
            self.come('||')
            if self.es('{'):
                cuerpo = self.bloque()
            else:
                cuerpo = self.expr()
            return self._nodo('lambda', tok, params=[], cuerpo=cuerpo)
        if tok[1] == '|':
            self.come('|')
            params = []
            if not self.es('|'):
                while True:
                    tok_p = self.mira()
                    pmut = False
                    if self.es('mut'):
                        self.come('mut')
                        pmut = True
                    pn = self.come(tipo='ID')[1]
                    self.come(':')
                    pt = self.tipo()
                    extra = {'mutable': True} if pmut else {}
                    params.append(self._nodo('param', tok_p, nombre=pn,
                                             tipo=pt, **extra))
                    if not self.es(','):
                        break
                    self.come(',')
            self.come('|')
            if self.es('{'):
                cuerpo = self.bloque()
            else:
                cuerpo = self.expr()
            return self._nodo('lambda', tok, params=params, cuerpo=cuerpo)
        if tok[1] == '[':
            self.come('[')
            items = [self.expr()]
            while self.es(','):
                self.come(',')
                items.append(self.expr())
            self.come(']')
            return self._nodo('arraylit', tok, items=items)
        if tok[1] == '(':
            self.come('(')
            e = self.expr()
            if self.es(','):
                items = [e]
                while self.es(','):
                    self.come(',')
                    if self.es(')'):
                        break
                    items.append(self.expr())
                self.come(')')
                return self._nodo('tuplelit', tok, items=items)
            self.come(')')
            return e
        raise ErrorSintaxis('expresion inesperada: %r' % (tok[1],),
                            linea=tok[2], columna=tok[3])


def parsear(texto):
    ast = Parser(lex(texto)).programa()
    return desugar_lambdas(ast)


RUTAS_MODULO = []
STD_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'std'))


def _candidatos_modulo(base, ruta, rutas_extra):
    """Busca `use a::b;` como a/b.gen o a.gen (compatibilidad)."""
    partes = ruta.split('::')
    nombres = []
    for n in ('/'.join(partes), partes[0]):
        if n and n not in nombres:
            nombres.append(n)
    raices = [base] + [r for r in (rutas_extra or []) if r]
    raices += [r for r in RUTAS_MODULO if r]
    vistos = set()
    for raiz in raices:
        raiz = os.path.abspath(raiz)
        if raiz in vistos or raiz == STD_DIR:
            continue
        vistos.add(raiz)
        for nombre in nombres:
            cand = os.path.join(raiz, *nombre.split('/')) + '.gen'
            if os.path.isfile(cand):
                return cand
        # raiz llamada como el primer segmento: std/math.gen en <repo>/std
        if len(partes) > 1 and os.path.basename(raiz) == partes[0]:
            cand = os.path.join(raiz, *partes[1:]) + '.gen'
            if os.path.isfile(cand):
                return cand
    # biblioteca estandar solo con el prefijo explicito `std::`
    if partes[0] == 'std' and len(partes) > 1:
        cand = os.path.join(STD_DIR, *partes[1:]) + '.gen'
        if os.path.isfile(cand):
            return cand
    return None


def _modulo_nombre(ast, ruta):
    for d in ast.attrs['decls']:
        if d.kind == 'module':
            return d.attrs['nombre']
    base = os.path.basename(ruta)
    if base.endswith('.gen'):
        return base[:-4]
    return base


def parsear_archivo(ruta, _vistos=None, _cargados=None, rutas_extra=None,
                    _modulos=None):
    """Parsea un .gen resolviendo `use` como modulo.gen o ruta::modulo.gen.

    Busca en el directorio del archivo, `rutas_extra`, `RUTAS_MODULO` y `std/`.
    Detecta ciclos y carga cada modulo una sola vez (un diamante no es ciclo).
    Conserva metadatos de modulo (`modulos`, `modulo_raiz`) y el espacio de
    nombres (`_modulo_ns`) de cada declaracion para el enlazado semantico.
    """
    raiz_llamada = _modulos is None
    _modulos = [] if _modulos is None else _modulos
    _vistos = set() if _vistos is None else _vistos
    _cargados = set() if _cargados is None else _cargados
    ruta = os.path.abspath(ruta)
    if ruta in _vistos:
        raise ErrorSintaxis('import circular: ' + ruta, codigo='SYN002')
    if ruta in _cargados:
        return Nodo('programa', span={'linea': 1, 'columna': 1, 'linea_fin': 1, 'columna_fin': 1}, decls=[])
    _vistos.add(ruta)
    _cargados.add(ruta)
    with open(ruta, encoding='utf-8') as f:
        ast = parsear(f.read())
    ns = _modulo_nombre(ast, ruta)
    info = {'ns': ns, 'ruta': ruta, 'imports': []}
    _modulos.append(info)
    base = os.path.dirname(ruta)
    decls = []
    for d in ast.attrs['decls']:
        if d.kind == 'use':
            candidato = _candidatos_modulo(base, d.attrs['ruta'], rutas_extra)
            if candidato:
                cand_abs = os.path.abspath(candidato)
                info['imports'].append({'ruta': d.attrs['ruta'], 'archivo': cand_abs})
                hijo = parsear_archivo(candidato, _vistos, _cargados, rutas_extra,
                                       _modulos)
                for x in hijo.attrs['decls']:
                    if x.kind in ('module', 'use'):
                        continue
                    if (x.kind == 'fn' and x.attrs.get('nombre') == 'main'
                            and not x.attrs.get('receptor')):
                        continue
                    decls.append(x)
            continue
        if d.kind in ('module', 'use'):
            decls.append(d)
            continue
        d.attrs['_modulo_ns'] = ns
        decls.append(d)
    _vistos.remove(ruta)
    ast.attrs['decls'] = decls
    if raiz_llamada:
        por_ruta = {m['ruta']: m['ns'] for m in _modulos}
        for m in _modulos:
            for imp in m['imports']:
                imp['ns'] = por_ruta.get(imp['archivo'], '')
        ast.attrs['modulo_raiz'] = ns
        ast.attrs['modulos'] = _modulos
    return ast


def tiene_main(ast):
    return any(d.kind == 'fn' and d.attrs['nombre'] == 'main' for d in ast.attrs['decls'])


def _renombra_llamadas(nodo, mapa):
    if isinstance(nodo, Nodo):
        if nodo.kind == 'llamada':
            fn = nodo.attrs['fn']
            if fn.kind == 'id' and fn.attrs['nombre'] in mapa:
                fn.attrs['nombre'] = mapa[fn.attrs['nombre']]
        for valor in nodo.attrs.values():
            _renombra_llamadas(valor, mapa)
    elif isinstance(nodo, (list, tuple)):
        for valor in nodo:
            _renombra_llamadas(valor, mapa)


def _ids_de_lambda(nodo, params):
    """Devuelve True si la lambda usa nombres ajenos a sus parametros."""
    libres = set()

    def recorre(n, ligados):
        if isinstance(n, Nodo):
            if n.kind == 'id':
                if n.attrs['nombre'] not in ligados:
                    libres.add(n.attrs['nombre'])
                return
            if n.kind == 'let':
                recorre(n.attrs['valor'], ligados)
                if n.attrs.get('patron') is not None:
                    for nombre in nombres_patron(n.attrs['patron']):
                        if nombre not in params:
                            libres.add(nombre)
                elif n.attrs['nombre'] not in params:
                    libres.add(n.attrs['nombre'])
                return
            if n.kind in ('for',):
                recorre(n.attrs['ini'], ligados)
                recorre(n.attrs['fin'], ligados)
                ligados = set(ligados) | {n.attrs['var']}
                recorre(n.attrs['cuerpo'], ligados)
                return
            for v in n.attrs.values():
                recorre(v, ligados)
        elif isinstance(n, (list, tuple)):
            for v in n:
                recorre(v, ligados)

    recorre(nodo, set(params))
    return libres


def _lambda_sin_captura(lam, nombres_globales):
    libres = _ids_de_lambda(lam.attrs['cuerpo'], [p.attrs['nombre'] for p in lam.attrs['params']])
    return not (libres - set(nombres_globales))


def _extrae_lambdas(bloque, salida, mapa, dueno, usados, globales, ligados):
    quedan = []
    vistos = set(ligados)
    for s in bloque.attrs['sentencias']:
        if (s.kind == 'let' and s.attrs.get('nombre') is not None
                and s.attrs['valor'].kind == 'lambda' and _lambda_sin_captura(s.attrs['valor'], globales)):
            lam = s.attrs['valor']
            original = s.attrs['nombre']
            # No elevar si el nombre tapa un parametro/local o una funcion
            # global: renombrar todas las llamadas cambiaria su significado.
            if original not in vistos and original not in globales:
                nombre = original
                if nombre in usados:
                    base = '%s__%s' % (dueno, original)
                    nombre = base
                    n = 2
                    while nombre in usados:
                        nombre = '%s__%d' % (base, n)
                        n += 1
                usados.add(nombre)
                mapa[original] = nombre
                salida.append(Nodo('fn', span=lam.span or s.span, nombre=nombre, receptor=None, genericos=[],
                                   params=lam.attrs['params'], ret=None, cuerpo=lam.attrs['cuerpo']))
                vistos.add(original)
                continue
        if s.kind == 'let':
            if s.attrs.get('patron') is not None:
                vistos.update(nombres_patron(s.attrs['patron']))
            elif s.attrs.get('nombre') is not None:
                vistos.add(s.attrs['nombre'])
        if s.kind == 'if':
            _extrae_lambdas(s.attrs['si'], salida, mapa, dueno, usados, globales, set(vistos))
            if s.attrs['no']:
                _extrae_lambdas(s.attrs['no'], salida, mapa, dueno, usados, globales, set(vistos))
        elif s.kind in ('while', 'for'):
            lig = set(vistos)
            if s.kind == 'for':
                lig.add(s.attrs['var'])
            _extrae_lambdas(s.attrs['cuerpo'], salida, mapa, dueno, usados, globales, lig)
        elif s.kind == 'match':
            for pat, cuerpo in s.attrs['brazos']:
                if cuerpo.kind == 'bloque':
                    _extrae_lambdas(cuerpo, salida, mapa, dueno, usados, globales,
                                    set(vistos) | set(nombres_patron(pat)))
        quedan.append(s)
    bloque.attrs['sentencias'] = quedan


def _desugar_cuerpo(cuerpo, salida, dueno, usados, globales, ligados):
    lambdas = []
    mapa = {}
    _extrae_lambdas(cuerpo, lambdas, mapa, dueno, usados, globales, ligados)
    _renombra_llamadas(cuerpo, mapa)
    for fn_lam in lambdas:
        _renombra_llamadas(fn_lam.attrs['cuerpo'], mapa)
    salida.extend(lambdas)


def desugar_lambdas(ast):
    """let f = |x: i32| ...  ->  fn f(x: i32) = ...  (lambdas sin captura)
    La funcion generada se inserta ANTES de la que la usa. Si el nombre ya
    existe, se prefija con la funcion duena y se renombran sus llamadas.
    Las lambdas que capturan variables locales se dejan como nodo `lambda`
    para que semantica e IR construyan un entorno por valor."""
    usados = set()
    globales = {'println', 'lee', 'argv'}
    for d in ast.attrs['decls']:
        if d.kind == 'fn':
            usados.add(d.attrs['nombre'])
            globales.add(d.attrs['nombre'])
        elif d.kind == 'impl':
            for m in d.attrs['metodos']:
                usados.add(d.attrs['tipo'] + '_' + m.attrs['nombre'])
                globales.add(d.attrs['tipo'] + '_' + m.attrs['nombre'])
                globales.add(m.attrs['nombre'])
    finales = []
    for d in ast.attrs['decls']:
        if d.kind == 'fn' and d.attrs['cuerpo'] is not None and d.attrs['cuerpo'].kind == 'bloque':
            lig = set()
            for p in d.attrs.get('params') or []:
                lig.update(nombres_patron(p.attrs.get('patron')))
                if p.attrs.get('nombre'):
                    lig.add(p.attrs['nombre'])
            _desugar_cuerpo(d.attrs['cuerpo'], finales, d.attrs['nombre'], usados, globales, lig)
        elif d.kind == 'impl':
            for m in d.attrs['metodos']:
                if m.attrs['cuerpo'] is not None and m.attrs['cuerpo'].kind == 'bloque':
                    dueno = d.attrs['tipo'] + '_' + m.attrs['nombre']
                    lig = set()
                    for p in m.attrs.get('params') or []:
                        lig.update(nombres_patron(p.attrs.get('patron')))
                        if p.attrs.get('nombre'):
                            lig.add(p.attrs['nombre'])
                    _desugar_cuerpo(m.attrs['cuerpo'], finales, dueno, usados, globales, lig)
        finales.append(d)
    ast.attrs['decls'] = finales
    return ast


PROGRAMA_EJEMPLO = '''
module demo;
fn suma(a: i32, b: i32) -> i32 = a + b
fn main() {
    mut total = 0;
    for i in 0..10 {
        total += suma(i, 2);
    }
    if total > 20 {
        println("grande");
    } else {
        println("pequeno");
    }
    return total;
}
'''


if __name__ == '__main__':
    if len(sys.argv) > 1:
        with open(sys.argv[1], encoding='utf-8') as f:
            texto = f.read()
    else:
        texto = PROGRAMA_EJEMPLO
        print('(sin archivo: uso el programa de ejemplo)', file=sys.stderr)
    ast = parsear(texto)
    print(json.dumps(ast.to_dict(), ensure_ascii=False, indent=2))
