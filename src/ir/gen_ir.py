# -*- coding: utf-8 -*-
"""GENESIS IR v0.2 - IR tipada en forma de codigo de tres direcciones.
Baja el AST (ya tipado) a una IR lineal con etiquetas y saltos.

Tipos: i32, f32, f64, bool, str, structs y arrays.
Opcodes:
    %t = const N | fconst F | dconst F | boolconst B | const "s"
    %t = fadd/fsub/fmul/fdiv/fcmp_* (f32)   dadd/dsub/dmul/ddiv/dcmp_* (f64)
    %t = fneg/dneg (float unario)           %t = <op> a, b (enteros/comparaciones)
    %t = sitofp_f32/sitofp_f64/fptosi_f32/fptosi_f64/fpext/fptrunc
    slot <tipo> %x / slot array <tipo>[N] %a
    store %x, v / %t = load %x
    %t = call fn(args) / printf fmt, args... / println v
    brfalse cond, .L / jump .L / ret v / ret void
Sin dependencias. Uso: python gen_ir.py [archivo.gen]
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'parser'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'semantica'))
from gen_parser import parsear, parsear_archivo  # noqa: E402
from gen_tipos import analiza  # noqa: E402

PRIMITIVOS = ('i32', 'f32', 'f64', 'bool', 'str', 'void')
CONV_FORMATO = {'str': '%s', 'f32': '%f', 'f64': '%f', 'bool': '%d'}


class Baja:
    def __init__(self):
        self.lineas = []
        self.t = 0
        self.etiquetas = 0
        self.slots = []
        self.floats = set()    # temporales f32 (compatibilidad)
        self.bools = set()     # temporales bool (compatibilidad)
        self.pila_bucles = []
        self.cadenas = set()
        self.tipos = {}        # '%t1' -> tipo genesis
        self.tipos_slot = {}   # 'x' -> tipo genesis (o 'array:<tipo>:<n>')
        self.structs = {}      # nombre -> {campo: tipo}
        self.firmas = {}       # nombre -> {'ret': tipo, 'params': [tipos], 'gen': [nombres]}

    # ------------------------------------------------------------ utilidades
    def temp(self):
        self.t += 1
        return '%t' + str(self.t)

    def etiqueta(self):
        self.etiquetas += 1
        return '.L%d' % self.etiquetas

    def emite(self, s):
        self.lineas.append('    ' + s)

    def tip(self, valor):
        if valor in self.tipos:
            return self.tipos[valor]
        if valor.startswith('%'):
            return self.tipos.get(valor, 'i32')
        return 'i32'

    def _tipo_ast(self, tipo):
        if isinstance(tipo, dict):
            return 'i32'
        return tipo or 'i32'

    def _cero(self, tipo):
        if tipo == 'f32':
            v = self.temp()
            self.emite('%s = fconst 0.0' % v)
            self.tipos[v] = 'f32'
            return v
        if tipo == 'f64':
            v = self.temp()
            self.emite('%s = dconst 0.0' % v)
            self.tipos[v] = 'f64'
            return v
        if tipo == 'bool':
            v = self.temp()
            self.emite('%s = boolconst 0' % v)
            self.tipos[v] = 'bool'
            return v
        if tipo == 'str':
            v = self.temp()
            self.emite('%s = const ""' % v)
            self.tipos[v] = 'str'
            return v
        v = self.temp()
        self.emite('%s = const 0' % v)
        self.tipos[v] = 'i32'
        return v

    def _tipo_ret_llamada(self, nombre, tipos_args):
        f = self.firmas.get(nombre)
        if not f:
            return 'i32'
        ret = f['ret']
        params = f['params']
        gen = f.get('gen') or []
        mapa = {}
        for i, pt in enumerate(params):
            if i >= len(tipos_args):
                break
            if pt in gen:
                if pt in mapa and mapa[pt] != tipos_args[i]:
                    pass  # la semantica ya valida los genericos
                mapa.setdefault(pt, tipos_args[i])
        if ret in mapa:
            return mapa[ret]
        return ret or 'void'

    # ------------------------------------------------------------ funciones
    def baja_fn(self, fn):
        ret = fn.attrs['ret'] or 'void'
        ret = self._tipo_ast(ret)
        params = fn.attrs['params']
        self.tipos = {}
        self.tipos_slot = {}
        self.slots = []
        plist = []
        for p in params:
            pt = self._tipo_ast(p.attrs['tipo'])
            plist.append('%s: %s' % (p.attrs['nombre'], pt))
        self.lineas.append('fn %s(%s) -> %s {' % (fn.attrs['nombre'], ', '.join(plist), ret))
        for p in params:
            pn = p.attrs['nombre']
            pt = self._tipo_ast(p.attrs['tipo'])
            self.slots.append(pn)
            self.tipos_slot[pn] = pt
            self.tipos['%p_' + pn] = pt
            self.emite('slot %s %%p_%s' % (pt, pn))
            self.emite('store %%p_%s, %%%s' % (pn, pn))
        cuerpo = fn.attrs['cuerpo']
        if cuerpo.kind == 'bloque':
            self.baja_bloque(cuerpo)
        else:
            v = self.baja_expr(cuerpo)
            self.emite('ret %s' % v)
        ultimo = ''
        for l in reversed(self.lineas):
            if l.strip():
                ultimo = l.strip()
                break
        if ret == 'void' and not ultimo.startswith('ret'):
            self.emite('ret void')
        elif ret != 'void' and not ultimo.startswith('ret'):
            if ret in PRIMITIVOS:
                v = self._cero(ret)
                self.emite('ret %s' % v)
            else:
                v = self._cero('i32')
                self.emite('ret %s' % v)
        self.lineas.append('}')
        self.lineas.append('')

    def busca_slot(self, nombre):
        return nombre in self.slots

    def baja_cuerpo(self, cuerpo):
        if cuerpo.kind == 'bloque':
            self.baja_bloque(cuerpo)
        else:
            self.baja_sentencia(cuerpo)

    def baja_bloque(self, b):
        for s in b.attrs['sentencias']:
            self.baja_sentencia(s)

    # ------------------------------------------------------------ sentencias
    def baja_sentencia(self, s):
        k = s.kind
        if k == 'let':
            valor = s.attrs['valor']
            nombre = s.attrs['nombre']
            if valor.kind == 'structlit':
                tipo = valor.attrs['tipo'].attrs['nombre']
                self.slots.append(nombre)
                self.tipos_slot[nombre] = tipo
                self.emite('slot %s %%%s' % (tipo, nombre))
                for cn, ce in valor.attrs['campos']:
                    v = self.baja_expr(ce)
                    self.emite('setfield %%%s, %s, %s' % (nombre, cn, v))
                return
            if valor.kind == 'arraylit':
                items = valor.attrs['items']
                temps = [self.baja_expr(it) for it in items]
                elem = self.tip(temps[0]) if temps else 'i32'
                self.slots.append(nombre)
                self.tipos_slot[nombre] = 'array:%s:%d' % (elem, len(items))
                self.emite('slot array %s[%d] %%%s' % (elem, len(items), nombre))
                for i, v in enumerate(temps):
                    self.emite('setindex %%%s, %d, %s' % (nombre, i, v))
                return
            v = self.baja_expr(valor)
            tipo = self._tipo_ast(s.attrs.get('tipo')) if s.attrs.get('tipo') else self.tip(v)
            if v == 'undef':
                tipo = self._tipo_ast(s.attrs.get('tipo')) if s.attrs.get('tipo') else 'i32'
            self.slots.append(nombre)
            self.tipos_slot[nombre] = tipo
            self.emite('slot %s %%%s' % (tipo, nombre))
            self.emite('store %%%s, %s' % (nombre, v))
        elif k == 'assign':
            destino = s.attrs['target'].attrs['nombre']
            op = s.attrs['op']
            v = self.baja_expr(s.attrs['valor'])
            if op != '=':
                actual = self.baja_expr(s.attrs['target'])
                tipo = self.tip(actual)
                nuevo = self.temp()
                if tipo in ('f32', 'f64'):
                    pref = 'f' if tipo == 'f32' else 'd'
                    opmap = {'+=': 'add', '-=': 'sub', '*=': 'mul', '/=': 'div'}
                    self.emite('%s = %s%s %s, %s' % (nuevo, pref, opmap.get(op, 'add'), actual, v))
                    self.tipos[nuevo] = tipo
                else:
                    sym = {'+=': '+', '-=': '-', '*=': '*', '/=': '/', '%=': '%'}[op]
                    self.emite('%s = %s %s, %s' % (nuevo, sym, actual, v))
                    self.tipos[nuevo] = 'i32'
                v = nuevo
            self.emite('store %%%s, %s' % (destino, v))
        elif k == 'exprstmt':
            self.baja_expr(s.attrs['expr'])
        elif k == 'if':
            cond = self.baja_expr(s.attrs['cond'])
            l_si = self.etiqueta()
            l_no = self.etiqueta()
            l_fin = self.etiqueta()
            self.emite('brfalse %s, %s' % (cond, l_no))
            self.lineas.append(l_si + ':')
            self.baja_bloque(s.attrs['si'])
            self.emite('jump ' + l_fin)
            self.lineas.append(l_no + ':')
            if s.attrs['no']:
                self.baja_bloque(s.attrs['no'])
            self.emite('jump ' + l_fin)
            self.lineas.append(l_fin + ':')
        elif k == 'assert':
            c = self.baja_expr(s.attrs['cond'])
            self.emite('assert %s' % c)
        elif k == 'panic':
            v = self.baja_expr(s.attrs['msg'])
            self.emite('panic %s' % v)
        elif k == 'match':
            t = self.baja_expr(s.attrs['valor'])
            l_fin = self.etiqueta()
            for patron, cuerpo in s.attrs['brazos']:
                if patron == '_':
                    self.baja_cuerpo(cuerpo)
                    self.emite('jump ' + l_fin)
                    break
                c = self.temp()
                if isinstance(patron, int):
                    self.emite('%s = == %s, %d' % (c, t, patron))
                else:
                    p = self.temp()
                    self.emite('%s = const "%s"' % (p, patron))
                    self.tipos[p] = 'str'
                    self.emite('%s = == %s, %s' % (c, t, p))
                self.tipos[c] = 'bool'
                l_sig = self.etiqueta()
                self.emite('brfalse %s, %s' % (c, l_sig))
                self.baja_cuerpo(cuerpo)
                self.emite('jump ' + l_fin)
                self.lineas.append(l_sig + ':')
            self.lineas.append(l_fin + ':')
        elif k == 'break':
            if self.pila_bucles:
                self.emite('jump ' + self.pila_bucles[-1][0])
        elif k == 'continue':
            if self.pila_bucles:
                self.emite('jump ' + self.pila_bucles[-1][1])
        elif k == 'while':
            l_ini = self.etiqueta()
            l_fin = self.etiqueta()
            self.pila_bucles.append((l_fin, l_ini))
            self.lineas.append(l_ini + ':')
            cond = self.baja_expr(s.attrs['cond'])
            self.emite('brfalse %s, %s' % (cond, l_fin))
            self.baja_bloque(s.attrs['cuerpo'])
            self.emite('jump ' + l_ini)
            self.lineas.append(l_fin + ':')
            self.pila_bucles.pop()
        elif k == 'for':
            var = s.attrs['var']
            ini = self.baja_expr(s.attrs['ini'])
            fin = self.baja_expr(s.attrs['fin'])
            self.slots.append(var)
            self.tipos_slot[var] = 'i32'
            self.emite('slot i32 %%%s' % var)
            self.emite('store %%%s, %s' % (var, ini))
            l_ini = self.etiqueta()
            l_fin = self.etiqueta()
            l_inc = self.etiqueta()
            self.pila_bucles.append((l_fin, l_inc))
            self.lineas.append(l_ini + ':')
            actual = self.temp()
            self.emite('%s = load %%%s' % (actual, var))
            self.tipos[actual] = 'i32'
            cond = self.temp()
            self.emite('%s = < %s, %s' % (cond, actual, fin))
            self.tipos[cond] = 'bool'
            self.emite('brfalse %s, %s' % (cond, l_fin))
            self.baja_bloque(s.attrs['cuerpo'])
            self.lineas.append(l_inc + ':')
            sig = self.temp()
            self.emite('%s = + %s, 1' % (sig, actual))
            self.tipos[sig] = 'i32'
            self.emite('store %%%s, %s' % (var, sig))
            self.emite('jump ' + l_ini)
            self.lineas.append(l_fin + ':')
            self.pila_bucles.pop()
        elif k == 'return':
            if s.attrs['valor'] is not None:
                v = self.baja_expr(s.attrs['valor'])
                self.emite('ret %s' % v)
            else:
                self.emite('ret void')
        elif k == 'gpu':
            # bloque GPU: lo trata el backend CUDA; aqui no se baja
            return
        else:
            self.emite('# (no bajado: %s)' % k)

    # ------------------------------------------------------------ expresiones
    def baja_expr(self, n):
        k = n.kind
        if k == 'float':
            tipo = n.attrs.get('tipo') or 'f32'
            t = self.temp()
            if tipo == 'f64':
                self.emite('%s = dconst %s' % (t, n.attrs['valor']))
            else:
                tipo = 'f32'
                self.emite('%s = fconst %s' % (t, n.attrs['valor']))
            self.tipos[t] = tipo
            if tipo == 'f32':
                self.floats.add(t)
            return t
        if k == 'num':
            t = self.temp()
            self.emite('%s = const %d' % (t, n.attrs['valor']))
            self.tipos[t] = 'i32'
            return t
        if k == 'bool':
            t = self.temp()
            self.emite('%s = boolconst %d' % (t, n.attrs['valor']))
            self.tipos[t] = 'bool'
            self.bools.add(t)
            return t
        if k == 'str':
            t = self.temp()
            self.emite('%s = const "%s"' % (t, n.attrs['valor']))
            self.tipos[t] = 'str'
            self.cadenas.add(t)
            return t
        if k == 'id':
            nombre = n.attrs['nombre']
            if self.busca_slot(nombre):
                t = self.temp()
                self.emite('%s = load %%%s' % (t, nombre))
                self.tipos[t] = self.tipos_slot.get(nombre, 'i32')
                return t
            t = self.temp()
            self.emite('%s = global %%%s' % (t, nombre))
            self.tipos[t] = 'i32'
            return t
        if k == 'cast':
            v = self.baja_expr(n.attrs['valor'])
            src = self.tip(v)
            dst = self._tipo_ast(n.attrs['tipo'])
            if src == dst:
                return v
            t = self.temp()
            op = None
            if src == 'i32' and dst == 'f32':
                op = 'sitofp_f32'
            elif src == 'i32' and dst == 'f64':
                op = 'sitofp_f64'
            elif src == 'f32' and dst == 'i32':
                op = 'fptosi_f32'
            elif src == 'f64' and dst == 'i32':
                op = 'fptosi_f64'
            elif src == 'f32' and dst == 'f64':
                op = 'fpext'
            elif src == 'f64' and dst == 'f32':
                op = 'fptrunc'
            if op is None:
                op = 'bitcast'
            self.emite('%s = %s %s' % (t, op, v))
            self.tipos[t] = dst
            return t
        if k == 'unop':
            v = self.baja_expr(n.attrs['valor'])
            tv = self.tip(v)
            op = n.attrs['op']
            t = self.temp()
            if op == '!':
                self.emite('%s = !%s' % (t, v))
                self.tipos[t] = 'bool'
                self.bools.add(t)
            elif op == '~':
                self.emite('%s = ~%s' % (t, v))
                self.tipos[t] = 'i32'
            else:
                if tv == 'f32':
                    self.emite('%s = fneg %s' % (t, v))
                    self.tipos[t] = 'f32'
                    self.floats.add(t)
                elif tv == 'f64':
                    self.emite('%s = dneg %s' % (t, v))
                    self.tipos[t] = 'f64'
                else:
                    self.emite('%s = -%s' % (t, v))
                    self.tipos[t] = 'i32'
            return t
        if k == 'binop':
            op = n.attrs['op']
            if op in ('&&', '||'):
                a = self.baja_expr(n.attrs['izq'])
                self.t += 1
                slot = '__sc%d' % self.t
                self.slots.append(slot)
                self.tipos_slot[slot] = 'bool'
                self.emite('slot bool %%%s' % slot)
                cero = self.temp()
                self.emite('%s = boolconst 0' % cero)
                self.tipos[cero] = 'bool'
                self.bools.add(cero)
                self.emite('store %%%s, %s' % (slot, cero))
                l_fin = self.etiqueta()
                if op == '&&':
                    self.emite('brfalse %s, %s' % (a, l_fin))
                    b = self.baja_expr(n.attrs['der'])
                    self.emite('store %%%s, %s' % (slot, b))
                else:
                    l_eval = self.etiqueta()
                    self.emite('brfalse %s, %s' % (a, l_eval))
                    uno = self.temp()
                    self.emite('%s = boolconst 1' % uno)
                    self.tipos[uno] = 'bool'
                    self.bools.add(uno)
                    self.emite('store %%%s, %s' % (slot, uno))
                    self.emite('jump ' + l_fin)
                    self.lineas.append(l_eval + ':')
                    b = self.baja_expr(n.attrs['der'])
                    self.emite('store %%%s, %s' % (slot, b))
                self.lineas.append(l_fin + ':')
                t = self.temp()
                self.emite('%s = load %%%s' % (t, slot))
                self.tipos[t] = 'bool'
                self.bools.add(t)
                return t
            a = self.baja_expr(n.attrs['izq'])
            b = self.baja_expr(n.attrs['der'])
            ta = self.tip(a)
            tb = self.tip(b)
            t = self.temp()
            if ta in ('f32', 'f64') or tb in ('f32', 'f64'):
                ft = ta if ta in ('f32', 'f64') else tb
                pref = 'f' if ft == 'f32' else 'd'
                if op in ('+', '-', '*', '/'):
                    opmap = {'+': 'add', '-': 'sub', '*': 'mul', '/': 'div'}
                    self.emite('%s = %s%s %s, %s' % (t, pref, opmap[op], a, b))
                    self.tipos[t] = ft
                    if ft == 'f32':
                        self.floats.add(t)
                else:
                    cmpmap = {'<': 'lt', '>': 'gt', '==': 'eq', '!=': 'ne', '<=': 'le', '>=': 'ge'}
                    self.emite('%s = %scmp_%s %s, %s' % (t, pref, cmpmap.get(op, 'eq'), a, b))
                    self.tipos[t] = 'bool'
                    self.bools.add(t)
            else:
                self.emite('%s = %s %s, %s' % (t, op, a, b))
                if op in ('==', '!=', '<', '>', '<=', '>=', '&&', '||'):
                    self.tipos[t] = 'bool'
                    self.bools.add(t)
                else:
                    self.tipos[t] = 'i32'
            return t
        if k == 'arraylit':
            return 'undef'
        if k == 'index':
            base = n.attrs['base']
            idx = self.baja_expr(n.attrs['indice'])
            if base.kind != 'id':
                return 'undef'
            nombre = base.attrs['nombre']
            ts = self.tipos_slot.get(nombre, 'array:i32:0')
            partes = ts.split(':')
            elem = partes[1] if len(partes) >= 2 else 'i32'
            t = self.temp()
            self.emite('%s = getindex %%%s, %s' % (t, nombre, idx))
            self.tipos[t] = elem
            return t
        if k == 'campo':
            base = n.attrs['base']
            if base.kind != 'id':
                return 'undef'
            nombre = base.attrs['nombre']
            tb = self.tipos_slot.get(nombre, 'i32')
            campo = n.attrs['nombre']
            t = self.temp()
            self.emite('%s = getfield %%%s, %s' % (t, nombre, campo))
            ft = self.structs.get(tb, {}).get(campo, 'i32')
            self.tipos[t] = ft
            return t
        if k == 'structlit':
            return 'undef'
        if k == 'llamada':
            fn = n.attrs['fn']
            if fn.kind == 'campo':
                base = fn.attrs['base']
                nombre = fn.attrs['nombre']
                base_t = self.baja_expr(base)
                tipos_args = [self.tip(base_t)]
                temps = [base_t]
                for a in n.attrs['args']:
                    tv = self.baja_expr(a)
                    temps.append(tv)
                    tipos_args.append(self.tip(tv))
                ret = self._tipo_ret_llamada(nombre, tipos_args)
                if ret == 'void':
                    self.emite('call %s(%s)' % (nombre, ', '.join(temps)))
                    return ''
                t = self.temp()
                self.emite('%s = call %s(%s)' % (t, nombre, ', '.join(temps)))
                self.tipos[t] = ret
                return t
            if fn.kind != 'id':
                return 'undef'
            nombre = fn.attrs['nombre']
            if nombre == 'println':
                return self._baja_println(n)
            if nombre == 'argv':
                if n.attrs['args']:
                    idx = self.baja_expr(n.attrs['args'][0])
                else:
                    idx = self._cero('i32')
                self.emite('argv %s' % idx)
                t = self.temp()
                self.emite('%s = loadarg' % t)
                self.tipos[t] = 'i32'
                return t
            if nombre == 'lee':
                t = self.temp()
                self.emite('%s = lee' % t)
                self.tipos[t] = 'i32'
                return t
            temps = []
            tipos_args = []
            for a in n.attrs['args']:
                tv = self.baja_expr(a)
                temps.append(tv)
                tipos_args.append(self.tip(tv))
            ret = self._tipo_ret_llamada(nombre, tipos_args)
            if ret == 'void':
                self.emite('call %s(%s)' % (nombre, ', '.join(temps)))
                return ''
            t = self.temp()
            self.emite('%s = call %s(%s)' % (t, nombre, ', '.join(temps)))
            self.tipos[t] = ret
            return t
        return 'undef'

    def _baja_println(self, n):
        nodos = n.attrs['args']
        if not nodos:
            t = self.temp()
            self.emite('%s = const ""' % t)
            self.tipos[t] = 'str'
            self.cadenas.add(t)
            self.emite('println %s' % t)
            return ''
        if len(nodos) == 1:
            v = self.baja_expr(nodos[0])
            self.emite('println %s' % v)
            return ''
        temps = [self.baja_expr(a) for a in nodos[1:]]
        tipos_args = [self.tip(t) for t in temps]
        primero = nodos[0]
        if primero.kind == 'str':
            partes = primero.attrs['valor'].split('{}')
            texto = partes[0]
            for i, parte in enumerate(partes[1:]):
                conv = CONV_FORMATO.get(tipos_args[i] if i < len(tipos_args) else 'i32', '%d')
                texto += conv + parte
            texto += '\\n'
            fmt = self.temp()
            self.emite('%s = const "%s"' % (fmt, texto))
            self.tipos[fmt] = 'str'
            self.cadenas.add(fmt)
        else:
            fmt = self.baja_expr(primero)
        self.emite('printf %s, %s' % (fmt, ', '.join(temps)))
        return ''


def a_ir(ast):
    b = Baja()
    # structs y firmas primero (para tipar campos y llamadas)
    for d in ast.attrs['decls']:
        if d.kind == 'struct':
            campos = {}
            for c, t in d.attrs['campos']:
                campos[c] = t if isinstance(t, str) else 'i32'
            b.structs[d.attrs['nombre']] = campos
    for d in ast.attrs['decls']:
        metodos = []
        if d.kind == 'fn':
            metodos = [d]
        elif d.kind == 'impl':
            metodos = d.attrs['metodos']
        for m in metodos:
            gen = m.attrs.get('genericos') or []
            params = [p.attrs['tipo'] if isinstance(p.attrs['tipo'], str) else 'i32'
                      for p in m.attrs['params']]
            ret = m.attrs['ret'] if isinstance(m.attrs['ret'], str) else None
            b.firmas[m.attrs['nombre']] = {'ret': ret, 'params': params, 'gen': list(gen)}
    b.firmas['println'] = {'ret': 'void', 'params': ['str'], 'gen': []}
    b.firmas['lee'] = {'ret': 'i32', 'params': [], 'gen': []}
    b.firmas['argv'] = {'ret': 'i32', 'params': ['i32'], 'gen': []}
    for d in ast.attrs['decls']:
        if d.kind == 'struct':
            b.lineas.append('struct %s { %s }' % (
                d.attrs['nombre'], ', '.join('%s: %s' % (c, t) for c, t in d.attrs['campos'])))
            b.lineas.append('')
    for d in ast.attrs['decls']:
        if d.kind == 'fn':
            b.baja_fn(d)
        elif d.kind == 'impl':
            for m in d.attrs['metodos']:
                b.baja_fn(m)
    return '\n'.join(b.lineas)


PROGRAMA = '''
module demo;
fn suma(a: i32, b: i32) -> i32 = a + b
fn main() -> i32 {
    mut total = 0;
    for i in 0..10 {
        total += suma(i, 2);
    }
    if total > 20 {
        total = 0;
    }
    return total;
}
'''

if __name__ == '__main__':
    ast = parsear_archivo(sys.argv[1]) if len(sys.argv) > 1 else parsear(PROGRAMA)
    analiza(ast)
    print(a_ir(ast))
