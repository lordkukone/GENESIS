# -*- coding: utf-8 -*-
"""GENESIS - lexer, parser y AST del subconjunto inicial (v0.1).
Sin dependencias: solo Python estandar.
Uso:  python gen_parser.py archivo.gen   -> imprime el AST en JSON
"""
import json
import os
import re
import sys

# ------------------------------------------------------------------- LEXER
TOKENS = [
    ('FLOAT', r'\d+\.\d+(?:f32|f64)?'),
    ('CHAR', r"'[^']'"),
    ('NUM', r'\d+'),
    ('STRING', r'"[^"\n]*"'),
    ('ID', r'[A-Za-z_][A-Za-z0-9_]*'),
    ('COMMENT', r'//[^\n]*'),
    ('OP', r'==|!=|<=|>=|=>|->|\.\.|\+=|-=|\*=|\/=|%=|<<|>>|&&|\|\||::|[+\-*/=<>(){},:;\[\].@&|^~%!?]'),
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
            raise SyntaxError('caracter inesperado en la linea %d, columna %d: %r' % (
                linea, columna, texto[pos:m.start()]))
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
            raise SyntaxError('esperaba %r en la linea %d, columna %d, vi %r' % (
                valor, tok[2], tok[3], tok[1]))
        if tipo is not None and tok[0] != tipo:
            raise SyntaxError('esperaba %s en la linea %d, columna %d, vi %r' % (
                tipo, tok[2], tok[3], tok[1]))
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
            elif self.es('fn'):
                decls.append(self.fn())
            elif self.es('trait'):
                self.come('trait')
                nombre = self.come(tipo='ID')[1]
                if self.es('<'):
                    raise SyntaxError('trait generico no soportado (linea %d, columna %d)' % (
                        self.mira()[2], self.mira()[3]))
                self.come('{')
                metodos = []
                while not self.es('}'):
                    metodos.append(self.fn())
                self.come('}')
                decls.append(self._nodo('trait', ini, nombre=nombre, metodos=metodos))
            elif self.es('impl'):
                self.come('impl')
                if self.es('<'):
                    raise SyntaxError('impl generico no soportado (linea %d, columna %d)' % (
                        self.mira()[2], self.mira()[3]))
                primero = self.come(tipo='ID')[1]
                rasgo = None
                if self.es('for'):
                    self.come('for')
                    tipo = self.come(tipo='ID')[1]
                    rasgo = primero
                else:
                    tipo = primero
                self.come('{')
                metodos = []
                while not self.es('}'):
                    metodos.append(self.fn())
                self.come('}')
                decls.append(self._nodo('impl', ini, rasgo=rasgo, tipo=tipo, metodos=metodos))
            elif self.es('struct'):
                self.come('struct')
                nombre = self.come(tipo='ID')[1]
                genericos = []
                if self.es('<'):
                    self.come('<')
                    while True:
                        genericos.append(self.come(tipo='ID')[1])
                        if not self.es(','):
                            break
                        self.come(',')
                    self._cierra_generico()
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
                raise SyntaxError('se esperaba module o fn en la linea %d, columna %d, vi %r' % (
                    self.mira()[2], self.mira()[3], self.mira()[1]))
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
        genericos = []
        if self.es('<'):
            self.come('<')
            while True:
                genericos.append(self.come(tipo='ID')[1])
                if not self.es(','):
                    break
                self.come(',')
            self.come('>')
        self.come('(')
        params = []
        if not self.es(')'):
            while True:
                if self.mira()[0] == 'ID' and self.mira()[1] == 'self' and self.mira(1)[1] in (',', ')'):
                    tok_p = self.mira()
                    self.come()
                    params.append(self._nodo('param', tok_p, nombre='self', tipo=receptor))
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
            return self._nodo('fn', ini, nombre=nombre, receptor=receptor, genericos=genericos, params=params, ret=ret, cuerpo=None)
        if self.es('='):
            self.come('=')
            cuerpo = self.expr()
        else:
            cuerpo = self.bloque()
        return self._nodo('fn', ini, nombre=nombre, receptor=receptor, genericos=genericos, params=params, ret=ret, cuerpo=cuerpo)

    # enum := 'enum' ID '{' variante (',' variante)* ','? '}'
    # variante := ID | ID '(' tipo (',' tipo)* ')' | ID '{' campo (',' campo)* ','? '}'
    def enum_decl(self):
        ini = self.mira()
        self.come('enum')
        nombre = self.come(tipo='ID')[1]
        genericos = []
        if self.es('<'):
            self.come('<')
            while True:
                genericos.append(self.come(tipo='ID')[1])
                if not self.es(','):
                    break
                self.come(',')
            self._cierra_generico()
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
                raise SyntaxError('esperaba , o } en enum en la linea %d, columna %d, vi %r' % (
                    self.mira()[2], self.mira()[3], self.mira()[1]))
        self.come('}')
        return self._nodo('enum', ini, nombre=nombre, genericos=genericos, variantes=variantes)

    def tipo(self):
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

    def sentencia(self):
        ini = self.mira()
        if self.es('let') or self.es('mut'):
            mut = False
            if self.es('mut'):
                self.come('mut')
                mut = True
            else:
                self.come('let')
            nombre = self.come(tipo='ID')[1]
            anotacion = None
            if self.es(':'):
                self.come(':')
                anotacion = self.tipo()
            self.come('=')
            v = self.expr()
            self.come(';')
            return self._nodo('let', ini, nombre=nombre, mutable=mut, tipo=anotacion, valor=v)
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
                elif tok[0] == 'ID':
                    self.come()
                    nombre_pat = tok[1]
                    if self.es('::'):
                        self.come('::')
                        vt = self.come(tipo='ID')
                        variante_pat = vt[1]
                        if self.es('('):
                            self.come('(')
                            binds = []
                            if not self.es(')'):
                                while True:
                                    bt = self.mira()
                                    if bt[0] != 'ID':
                                        raise SyntaxError('esperaba variable o _ en patron en la linea %d, columna %d: %r' % (
                                            bt[2], bt[3], bt[1]))
                                    self.come(tipo='ID')
                                    binds.append(None if bt[1] == '_' else bt[1])
                                    if not self.es(','):
                                        break
                                    self.come(',')
                            self.come(')')
                            patron = ('enum', nombre_pat, variante_pat, 'tupla', tuple(binds))
                        elif self.es('{'):
                            self.come('{')
                            binds = []
                            while not self.es('}'):
                                if self.es('..'):
                                    self.come('..')
                                    binds.append(('..', None))
                                    if self.es(','):
                                        self.come(',')
                                    if not self.es('}'):
                                        raise SyntaxError('.. debe ser el ultimo campo del patron en la linea %d, columna %d' % (
                                            self.mira()[2], self.mira()[3]))
                                    break
                                cn = self.come(tipo='ID')[1]
                                if self.es(':'):
                                    self.come(':')
                                    bt = self.mira()
                                    if bt[0] != 'ID':
                                        raise SyntaxError('esperaba variable o _ en patron en la linea %d, columna %d: %r' % (
                                            bt[2], bt[3], bt[1]))
                                    self.come(tipo='ID')
                                    var = None if bt[1] == '_' else bt[1]
                                else:
                                    var = cn
                                binds.append((cn, var))
                                if self.es(','):
                                    self.come(',')
                            self.come('}')
                            patron = ('enum', nombre_pat, variante_pat, 'struct', tuple(binds))
                        else:
                            patron = ('enum', nombre_pat, variante_pat, 'unit', ())
                    elif self.es('{'):
                        self.come('{')
                        binds = []
                        extends = False
                        while not self.es('}'):
                            if self.es('..'):
                                self.come('..')
                                extends = True
                                if self.es(','):
                                    self.come(',')
                                if not self.es('}'):
                                    raise SyntaxError('.. debe ser el ultimo campo del patron en la linea %d, columna %d' % (
                                        self.mira()[2], self.mira()[3]))
                                break
                            cn = self.come(tipo='ID')[1]
                            if self.es(':'):
                                self.come(':')
                                bt = self.mira()
                                if bt[0] != 'ID':
                                    raise SyntaxError('esperaba variable o _ en patron en la linea %d, columna %d: %r' % (
                                        bt[2], bt[3], bt[1]))
                                self.come(tipo='ID')
                                var = None if bt[1] == '_' else bt[1]
                            else:
                                var = cn
                            binds.append((cn, var))
                            if self.es(','):
                                self.come(',')
                        self.come('}')
                        patron = ('structpat', nombre_pat, tuple(binds), extends)
                    elif self.es('('):
                        if nombre_pat not in ('Some', 'Ok', 'Err'):
                            raise SyntaxError('patron con argumentos no soportado en la linea %d, columna %d: %r' % (
                                tok[2], tok[3], nombre_pat))
                        self.come('(')
                        vt = self.mira()
                        if vt[0] != 'ID':
                            raise SyntaxError('esperaba variable o _ en patron en la linea %d, columna %d: %r' % (
                                vt[2], vt[3], vt[1]))
                        self.come(tipo='ID')
                        self.come(')')
                        patron = (nombre_pat, None if vt[1] == '_' else vt[1])
                    elif nombre_pat == 'None':
                        patron = ('None', None)
                    else:
                        patron = nombre_pat
                else:
                    raise SyntaxError('patron inesperado en la linea %d, columna %d: %r' % (
                        tok[2], tok[3], tok[1]))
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
        return self.o_logico()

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
        if self.mira()[1] in ('-', '!', '~'):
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
            return self._nodo('str', tok, valor=tok[1][1:-1])
        if tok[0] == 'ID':
            self.come()
            if tok[1] == 'true':
                return self._nodo('bool', tok, valor=1)
            if tok[1] == 'false':
                return self._nodo('bool', tok, valor=0)
            return self._nodo('id', tok, nombre=tok[1])
        if tok[1] == '|':
            self.come('|')
            params = []
            if not self.es('|'):
                while True:
                    tok_p = self.mira()
                    pn = self.come(tipo='ID')[1]
                    self.come(':')
                    pt = self.tipo()
                    params.append(self._nodo('param', tok_p, nombre=pn, tipo=pt))
                    if not self.es(','):
                        break
                    self.come(',')
            self.come('|')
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
            self.come(')')
            return e
        raise SyntaxError('expresion inesperada en la linea %d, columna %d: %r' % (
            tok[2], tok[3], tok[1]))


def parsear(texto):
    ast = Parser(lex(texto)).programa()
    return desugar_lambdas(ast)


def parsear_archivo(ruta, _vistos=None, _cargados=None):
    """Parsea un .gen resolviendo los `use modulo::nombre;` como modulo.gen
    del mismo directorio (merge de declaraciones). Detecta ciclos y carga
    cada modulo una sola vez (un diamante no es un ciclo)."""
    _vistos = set() if _vistos is None else _vistos
    _cargados = set() if _cargados is None else _cargados
    ruta = os.path.abspath(ruta)
    if ruta in _vistos:
        raise SyntaxError('import circular: ' + ruta)
    if ruta in _cargados:
        return Nodo('programa', span={'linea': 1, 'columna': 1, 'linea_fin': 1, 'columna_fin': 1}, decls=[])
    _vistos.add(ruta)
    _cargados.add(ruta)
    with open(ruta, encoding='utf-8') as f:
        ast = parsear(f.read())
    base = os.path.dirname(ruta)
    decls = []
    for d in ast.attrs['decls']:
        if d.kind == 'use':
            modulo = d.attrs['ruta'].split('::')[0]
            candidato = os.path.join(base, modulo + '.gen')
            if os.path.isfile(candidato):
                hijo = parsear_archivo(candidato, _vistos, _cargados)
                decls.extend(x for x in hijo.attrs['decls'] if x.kind not in ('module', 'use'))
            continue
        decls.append(d)
    _vistos.remove(ruta)
    ast.attrs['decls'] = decls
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


def _extrae_lambdas(bloque, salida, mapa, dueno, usados):
    quedan = []
    for s in bloque.attrs['sentencias']:
        if s.kind == 'let' and s.attrs['valor'].kind == 'lambda':
            lam = s.attrs['valor']
            original = s.attrs['nombre']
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
            continue
        if s.kind == 'if':
            _extrae_lambdas(s.attrs['si'], salida, mapa, dueno, usados)
            if s.attrs['no']:
                _extrae_lambdas(s.attrs['no'], salida, mapa, dueno, usados)
        elif s.kind in ('while', 'for'):
            _extrae_lambdas(s.attrs['cuerpo'], salida, mapa, dueno, usados)
        elif s.kind == 'match':
            for _, cuerpo in s.attrs['brazos']:
                if cuerpo.kind == 'bloque':
                    _extrae_lambdas(cuerpo, salida, mapa, dueno, usados)
        quedan.append(s)
    bloque.attrs['sentencias'] = quedan


def _desugar_cuerpo(cuerpo, salida, dueno, usados):
    lambdas = []
    mapa = {}
    _extrae_lambdas(cuerpo, lambdas, mapa, dueno, usados)
    _renombra_llamadas(cuerpo, mapa)
    for fn_lam in lambdas:
        _renombra_llamadas(fn_lam.attrs['cuerpo'], mapa)
    salida.extend(lambdas)


def desugar_lambdas(ast):
    """let f = |x: i32| ...  ->  fn f(x: i32) = ...  (lambdas sin captura)
    La funcion generada se inserta ANTES de la que la usa. Si el nombre ya
    existe, se prefija con la funcion duena y se renombran sus llamadas."""
    usados = set()
    for d in ast.attrs['decls']:
        if d.kind == 'fn':
            usados.add(d.attrs['nombre'])
        elif d.kind == 'impl':
            for m in d.attrs['metodos']:
                usados.add(d.attrs['tipo'] + '_' + m.attrs['nombre'])
    finales = []
    for d in ast.attrs['decls']:
        if d.kind == 'fn' and d.attrs['cuerpo'] is not None and d.attrs['cuerpo'].kind == 'bloque':
            _desugar_cuerpo(d.attrs['cuerpo'], finales, d.attrs['nombre'], usados)
        elif d.kind == 'impl':
            for m in d.attrs['metodos']:
                if m.attrs['cuerpo'] is not None and m.attrs['cuerpo'].kind == 'bloque':
                    dueno = d.attrs['tipo'] + '_' + m.attrs['nombre']
                    _desugar_cuerpo(m.attrs['cuerpo'], finales, dueno, usados)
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
