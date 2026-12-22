# -*- coding: utf-8 -*-
"""GENESIS IR v0.1 - representacion intermedia en forma de codigo de tres direcciones.
Baja el AST (ya tipado) a una IR lineal con etiquetas y saltos, lista para LLVM.

Formato:
    fn nombre(args) -> ret {
    .L0:                     etiquetas
    %t1 = add %t2, %t3        temporales infinitos
    slot i32 %x              variables como slots en memoria
    firma_fn f: i32(i32)    firma real de un parametro o local fn
    store %x, %t1            / %t1 = load %x
    brfalse %cond, .L1
    jump .L0
    ret %t1
    }
Sin dependencias. Uso: python gen_ir.py [archivo.gen]
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'parser'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'semantica'))
from gen_parser import parsear  # noqa: E402
from gen_tipos import analiza, FUNCIONES  # noqa: E402


class Baja:
    def __init__(self):
        self.lineas = []
        self.t = 0
        self.etiquetas = 0
        self.slots = []
        self.floats = set()   # temporales de tipo f32
        self.bools = set()    # temporales de tipo bool
        self.pila_bucles = []  # (etiqueta_break, etiqueta_continue)
        self.cadenas = set()   # temporales de tipo str
        self.fns = set()       # temporales de tipo fn
        self.fn_slots = set()  # slots de tipo fn
        self.fn_sig_actual = {}  # nombre local/parametro -> firma real de fn

    def firma_fn(self, nombre):
        if nombre in FUNCIONES:
            ret, params = FUNCIONES[nombre]
            return ('fn', ret or 'void', tuple(params))
        return self.fn_sig_actual.get(nombre)

    def emite_firma_fn(self, nombre, sig):
        if sig is None:
            return
        _, ret, params = sig
        self.emite('firma_fn %s: %s(%s)' % (nombre, ret, ', '.join(params)))

    def marca_resultado(self, t, tipo):
        if tipo == 'f32':
            self.floats.add(t)
        elif tipo == 'bool':
            self.bools.add(t)
        elif tipo == 'str':
            self.cadenas.add(t)
        elif tipo == 'fn' or isinstance(tipo, tuple):
            self.fns.add(t)

    def temp(self):
        self.t += 1
        return '%t' + str(self.t)

    def etiqueta(self):
        self.etiquetas += 1
        return '.L%d' % self.etiquetas

    def emite(self, s):
        self.lineas.append('    ' + s)

    def baja_fn(self, fn):
        ret = fn.attrs['ret'] or 'void'
        params = ', '.join('%s: %s' % (p.attrs['nombre'], p.attrs['tipo']) for p in fn.attrs['params'])
        self.lineas.append('fn %s(%s) -> %s {' % (fn.attrs['nombre'], params, ret))
        self.fn_sig_actual.clear()
        for p in fn.attrs['params']:
            self.slots.append(p.attrs['nombre'])
            self.emite('slot %s %%p_%s' % (p.attrs['tipo'], p.attrs['nombre']))
            self.emite('store %%p_%s, %%%s' % (p.attrs['nombre'], p.attrs['nombre']))
            if p.attrs['tipo'] == 'fn' and p.attrs.get('firma_fn') is not None:
                sig = p.attrs['firma_fn']
                self.fn_sig_actual[p.attrs['nombre']] = sig
                self.emite_firma_fn(p.attrs['nombre'], sig)
        cuerpo = fn.attrs['cuerpo']
        if cuerpo.kind == 'bloque':
            self.baja_bloque(cuerpo)
        else:
            v = self.baja_expr(cuerpo)
            self.emite('ret %s' % v)
        if ret != 'void' and (not self.lineas or not self.lineas[-1].strip().startswith('ret')):
            self.emite('ret 0')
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

    def baja_sentencia(self, s):
        k = s.kind
        if k == 'let':
            valor = s.attrs['valor']
            nombre = s.attrs['nombre']
            if valor.kind == 'structlit':
                tipo = valor.attrs['tipo'].attrs['nombre']
                self.slots.append(nombre)
                self.emite('slot %s %%%s' % (tipo, nombre))
                for cn, ce in valor.attrs['campos']:
                    v = self.baja_expr(ce)
                    self.emite('setfield %%%s, %s, %s' % (nombre, cn, v))
                return
            if valor.kind == 'arraylit':
                items = valor.attrs['items']
                self.slots.append(nombre)
                self.emite('slot array i32[%d] %%%s' % (len(items), nombre))
                for i, it in enumerate(items):
                    v = self.baja_expr(it)
                    self.emite('setindex %%%s, %d, %s' % (nombre, i, v))
                return
            v = self.baja_expr(valor)
            self.slots.append(nombre)
            if v in self.fns:
                tipo_slot = 'fn'
                self.fn_slots.add(nombre)
                if valor.kind == 'id':
                    sig = self.firma_fn(valor.attrs['nombre'])
                    if sig is not None:
                        self.fn_sig_actual[nombre] = sig
            else:
                tipo_slot = 'f32' if v in self.floats else ('bool' if v in self.bools else ('str' if v in self.cadenas else 'i32'))
            self.emite('slot %s %%%s' % (tipo_slot, nombre))
            self.emite('store %%%s, %s' % (nombre, v))
            if tipo_slot == 'fn':
                self.emite_firma_fn(nombre, self.fn_sig_actual.get(nombre))
        elif k == 'assign':
            v = self.baja_expr(s.attrs['valor'])
            destino = s.attrs['target'].attrs['nombre']
            if s.attrs['op'] == '+=':
                actual = self.baja_expr(s.attrs['target'])
                suma = self.temp()
                self.emite('%s = add %s, %s' % (suma, actual, v))
                v = suma
            elif s.attrs['op'] in ('*=', '/=', '%=', '-='):
                actual = self.baja_expr(s.attrs['target'])
                op = {'*=': 'mul', '/=': 'div', '%=': 'srem', '-=': 'sub'}[s.attrs['op']]
                nuevo = self.temp()
                self.emite('%s = %s %s, %s' % (nuevo, op, actual, v))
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
                self.emite('%s = eq %s, %d' % (c, t, patron))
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
            self.emite('slot i32 %%%s' % var)
            self.emite('store %%%s, %s' % (var, ini))
            l_ini = self.etiqueta()
            l_fin = self.etiqueta()
            l_inc = self.etiqueta()
            self.pila_bucles.append((l_fin, l_inc))
            self.lineas.append(l_ini + ':')
            actual = self.temp()
            self.emite('%s = load %%%s' % (actual, var))
            cond = self.temp()
            self.emite('%s = lt %s, %s' % (cond, actual, fin))
            self.emite('brfalse %s, %s' % (cond, l_fin))
            self.baja_bloque(s.attrs['cuerpo'])
            self.lineas.append(l_inc + ':')
            sig = self.temp()
            self.emite('%s = add %s, 1' % (sig, actual))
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
        else:
            self.emite('# (no bajado: %s)' % k)

    def baja_expr(self, n):
        k = n.kind
        if k == 'float':
            t = self.temp()
            self.emite('%s = fconst %s' % (t, n.attrs['valor']))
            self.floats.add(t)
            return t
        if k == 'num':
            t = self.temp()
            self.emite('%s = const %d' % (t, n.attrs['valor']))
            return t
        if k == 'bool':
            t = self.temp()
            self.emite('%s = boolconst %d' % (t, n.attrs['valor']))
            self.bools.add(t)
            return t
        if k == 'str':
            t = self.temp()
            self.emite('%s = const "%s"' % (t, n.attrs['valor']))
            self.cadenas.add(t)
            return t
        if k == 'id':
            nombre = n.attrs['nombre']
            if self.busca_slot(nombre):
                t = self.temp()
                self.emite('%s = load %%%s' % (t, nombre))
                if nombre in self.fn_slots or nombre in self.fn_sig_actual:
                    self.fns.add(t)
                return t
            t = self.temp()
            self.emite('%s = global %%%s' % (t, nombre))
            self.fns.add(t)
            return t
        if k == 'binop':
            if n.attrs['op'] in ('&&', '||'):
                a = self.baja_expr(n.attrs['izq'])
                self.t += 1
                slot = '__sc%d' % self.t
                self.slots.append(slot)
                self.emite('slot bool %%%s' % slot)
                self.emite('store %%%s, 0' % slot)
                l_fin = self.etiqueta()
                if n.attrs['op'] == '&&':
                    self.emite('brfalse %s, %s' % (a, l_fin))
                    b = self.baja_expr(n.attrs['der'])
                    self.emite('store %%%s, %s' % (slot, b))
                else:
                    l_eval = self.etiqueta()
                    self.emite('brfalse %s, %s' % (a, l_eval))
                    self.emite('store %%%s, 1' % slot)
                    self.emite('jump ' + l_fin)
                    self.lineas.append(l_eval + ':')
                    b = self.baja_expr(n.attrs['der'])
                    self.emite('store %%%s, %s' % (slot, b))
                self.lineas.append(l_fin + ':')
                t = self.temp()
                self.emite('%s = load %%%s' % (t, slot))
                self.bools.add(t)
                return t
            a = self.baja_expr(n.attrs['izq'])
            b = self.baja_expr(n.attrs['der'])
            t = self.temp()
            es_float = a in self.floats or b in self.floats
            op = n.attrs['op']
            if es_float:
                self.floats.add(t)
                if op in ('+', '-', '*', '/'):
                    self.emite('%s = f%s %s, %s' % (t, {'+': 'add', '-': 'sub', '*': 'mul', '/': 'div'}[op], a, b))
                else:
                    self.emite('%s = fcmp_%s %s, %s' % (t, {'<': 'lt', '>': 'gt', '==': 'eq', '!=': 'ne', '<=': 'le', '>=': 'ge'}.get(op, 'eq'), a, b))
                    self.floats.discard(t)  # el resultado de comparar es bool
                    self.bools.add(t)
            else:
                self.emite('%s = %s %s, %s' % (t, op, a, b))
                if op in ('==', '!=', '<', '>', '<=', '>=', '&&', '||'):
                    self.bools.add(t)
            return t
        if k == 'unop':
            v = self.baja_expr(n.attrs['valor'])
            t = self.temp()
            self.emite('%s = %s%s' % (t, n.attrs['op'], v))
            if n.attrs['op'] == '!':
                self.bools.add(t)
            return t
        if k == 'arraylit':
            return 'undef'
        if k == 'index':
            base = n.attrs['base']
            idx = self.baja_expr(n.attrs['indice'])
            if base.kind != 'id':
                return 'undef'
            t = self.temp()
            self.emite('%s = getindex %%%s, %s' % (t, base.attrs['nombre'], idx))
            return t
        if k == 'campo':
            base = n.attrs['base']
            if base.kind != 'id':
                return 'undef'
            t = self.temp()
            self.emite('%s = getfield %%%s, %s' % (t, base.attrs['nombre'], n.attrs['nombre']))
            return t
        if k == 'structlit':
            return 'undef'
        if k == 'llamada':
            if n.attrs['fn'].kind == 'campo':
                base = n.attrs['base'] if 'base' in n.attrs else n.attrs['fn'].attrs['base']
                nombre = n.attrs['fn'].attrs['nombre']
                args = [self.baja_expr(base)] + [self.baja_expr(a) for a in n.attrs['args']]
                t = self.temp()
                self.emite('%s = call %s(%s)' % (t, nombre, ', '.join(args)))
                if nombre in FUNCIONES and FUNCIONES[nombre][0]:
                    self.marca_resultado(t, FUNCIONES[nombre][0])
                return t
            args = [self.baja_expr(a) for a in n.attrs['args']]
            nombre = n.attrs['fn'].attrs['nombre']
            if nombre == 'println':
                if len(args) > 1:
                    # formato: {} -> %d en el literal y printf con argumentos
                    primero = n.attrs['args'][0]
                    if primero.kind == 'str':
                        fmt_vals = primero.attrs['valor']
                        for a in args[1:]:
                            marcador = '%f' if a in self.floats else '%d'
                            fmt_vals = fmt_vals.replace('{}', marcador, 1)
                        primero.attrs['valor'] = fmt_vals + '\\n'
                        fmt = self.baja_expr(primero)
                    else:
                        fmt = args[0]
                    self.emite('printf %s' % ', '.join([fmt] + args[1:]))
                    return ''
                self.emite('println %s' % (args[0] if args else '""'))
                return ''
            if nombre == 'argv':
                self.emite('argv %s' % (args[0] if args else '0'))
                t = self.temp()
                self.emite('%s = loadarg' % t)
                return t
            if nombre == 'lee':
                t = self.temp()
                self.emite('%s = lee' % t)
                return t
            t = self.temp()
            self.emite('%s = call %s(%s)' % (t, nombre, ', '.join(args)))
            ret_t = None
            if nombre in FUNCIONES:
                ret_t = FUNCIONES[nombre][0]
            else:
                sig = self.fn_sig_actual.get(nombre)
                if sig is not None:
                    ret_t = sig[1]
            if ret_t:
                self.marca_resultado(t, ret_t)
            return t
        return 'undef'


def a_ir(ast):
    b = Baja()
    for d in ast.attrs['decls']:
        if d.kind == 'struct':
            b.lineas.append('struct %s { %s }' % (d.attrs['nombre'], ', '.join('%s: %s' % (c, t) for c, t in d.attrs['campos'])))
            b.lineas.append('')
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
    texto = open(sys.argv[1], encoding='utf-8').read() if len(sys.argv) > 1 else PROGRAMA
    ast = parsear(texto)
    analiza(ast)
    print(a_ir(ast))
