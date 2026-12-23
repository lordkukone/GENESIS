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
    firma_fn f: i32(i32)  firma real de un parametro o local fn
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
from gen_tipos import (analiza, FUNCIONES, normaliza_tipo, nombre_ir_tipo,
                       campos_ir_compuesto)  # noqa: E402
from gen_tipos_ir import (  # noqa: E402
    CONV_FORMATO, PRIMITIVOS_BASE as PRIMITIVOS, es_array as _es_array,
    es_option as _es_option, es_result as _es_result,
    es_struct_generico as _es_struct_generico, es_tipo_fn as _es_tipo_fn,
    nombre_array_ir)


class Baja:
    def __init__(self):
        self.lineas = []
        self.t = 0
        self.etiquetas = 0
        self.slots = []
        self.pila_bucles = []
        self.tipos = {}        # '%t1' -> tipo genesis
        self.tipos_slot = {}   # 'x' -> tipo canonico de la IR
        self.structs = {}      # nombre -> {campo: tipo}
        self.campos_orden = {}  # nombre -> [(campo, tipo)] en orden
        self.orden_structs = []
        self.enums = {}        # nombre -> {'orden': [...], 'variantes': {...}}
        self.arrays = {}       # nombre IR -> (elem IR, n)
        self.orden_arrays = []
        self.contador_ocultos = 0
        self.renombres = {}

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
        return self.tipos.get(valor, 'i32')

    def _tipo_ast(self, tipo):
        if tipo is None:
            return 'i32'
        tipo = normaliza_tipo(tipo)
        if _es_option(tipo) or _es_result(tipo):
            return self._registra_compuesto(tipo)
        if _es_struct_generico(tipo):
            return nombre_ir_tipo(tipo)
        if _es_tipo_fn(tipo):
            return 'fn'
        if _es_array(tipo):
            return self._registra_array_ir(self._tipo_ast(tipo['array']), tipo.get('n'))
        if isinstance(tipo, dict):
            return 'i32'
        return tipo or 'i32'

    def _registra_array_ir(self, elem, n):
        nombre = nombre_array_ir(elem, n)
        if nombre not in self.arrays:
            self.arrays[nombre] = (elem, n)
            self.orden_arrays.append(nombre)
        return nombre

    def _registra_compuesto(self, tipo):
        nombre = nombre_ir_tipo(tipo)
        if not (_es_option(tipo) or _es_result(tipo)):
            return nombre
        if nombre in self.structs:
            return nombre
        for interno in ((tipo[1],) if _es_option(tipo) else (tipo[1], tipo[2])):
            if _es_option(interno) or _es_result(interno):
                self._registra_compuesto(interno)
        campos = campos_ir_compuesto(tipo)
        self.structs[nombre] = dict(campos)
        self.campos_orden[nombre] = campos
        self.orden_structs.append(nombre)
        return nombre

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

    def _declara_firma_fn(self, nombre, sig):
        if sig is None:
            return
        ret, params = sig
        ret_ir = self._tipo_ast(ret)
        params_ir = [self._tipo_ast(p) for p in params]
        self.emite('firma_fn %s: %s(%s)' % (nombre, ret_ir, ', '.join(params_ir)))

    # ------------------------------------------------------------ funciones
    def baja_fn(self, fn):
        ret = fn.attrs['ret'] or 'void'
        ret = self._tipo_ast(ret)
        params = fn.attrs['params']
        self.tipos = {}
        self.tipos_slot = {}
        self.slots = []
        self.renombres = {}
        self.contador_ocultos = 0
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
            if pt == 'fn' and p.attrs.get('firma_fn') is not None:
                firma = p.attrs['firma_fn']
                self._declara_firma_fn(pn, firma)
                self._declara_firma_fn('p_' + pn, firma)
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
        if not ultimo.startswith('ret'):
            if ret == 'void':
                self.emite('ret void')
            elif ret in PRIMITIVOS:
                self.emite('ret %s' % self._cero(ret))
            else:
                slot = self._crea_slot_oculto(ret, 'ret')
                t = self.temp()
                self.emite('%s = load %%%s' % (t, slot))
                self.tipos[t] = ret
                self.emite('ret %s' % t)
        self.lineas.append('}')
        self.lineas.append('')

    def busca_slot(self, nombre):
        return nombre in self.slots

    def _nuevo_oculto(self, prefijo):
        self.contador_ocultos += 1
        return '__%s%d' % (prefijo, self.contador_ocultos)

    def _crea_slot_oculto(self, tipo, prefijo='tmp'):
        nombre = self._nuevo_oculto(prefijo)
        self.slots.append(nombre)
        self.tipos_slot[nombre] = tipo
        self.emite('slot %s %%%s' % (tipo, nombre))
        return nombre

    def _slot_visible(self, nombre):
        return self.renombres.get(nombre, nombre)

    def _tipo_structlit(self, n):
        return self._tipo_ast(n.attrs.get('tipo_struct') or n.attrs['tipo'].attrs['nombre'])

    def _emite_campos_struct(self, slot, campos):
        for cn, ce in campos:
            v = self.baja_expr(ce)
            self.emite('setfield %%%s, %s, %s' % (slot, cn, v))

    def _inicializa_array(self, nombre, items):
        temps = [self.baja_expr(it) for it in items]
        elem = self.tip(temps[0]) if temps else 'i32'
        self.tipos_slot[nombre] = self._registra_array_ir(elem, len(items))
        self.emite('slot array %s[%d] %%%s' % (elem, len(items), nombre))
        for i, v in enumerate(temps):
            self.emite('setindex %%%s, %d, %s' % (nombre, i, v))

    def _pasos_lvalue(self, target):
        pasos = []
        while target.kind != 'id':
            if target.kind == 'index':
                idx = self.baja_expr(target.attrs['indice'])
                pasos.append(('index', idx))
                target = target.attrs['base']
            elif target.kind == 'campo':
                pasos.append(('campo', target.attrs['nombre']))
                target = target.attrs['base']
            else:
                raise NotImplementedError('lvalue no soportado: ' + target.kind)
        pasos.reverse()
        return self._slot_visible(target.attrs['nombre']), pasos

    def _tipos_lvalue(self, root_slot, pasos):
        tipo = self.tipos_slot.get(root_slot, 'i32')
        res = []
        for paso in pasos:
            if paso[0] == 'index':
                info = self.arrays.get(tipo)
                elem = info[0] if info else 'i32'
                res.append(('index', paso[1], elem))
                tipo = elem
            else:
                campo = paso[1]
                ft = self.structs.get(tipo, {}).get(campo, 'i32')
                res.append(('campo', campo, ft))
                tipo = ft
        return res

    def _lee_lvalue(self, root_slot, pasos_info):
        actual = root_slot
        t = None
        for i, paso in enumerate(pasos_info):
            t = self.temp()
            if paso[0] == 'index':
                self.emite('%s = getindex %%%s, %s' % (t, actual, paso[1]))
            else:
                self.emite('%s = getfield %%%s, %s' % (t, actual, paso[1]))
            self.tipos[t] = paso[2]
            if i < len(pasos_info) - 1:
                actual = self._crea_slot_oculto(paso[2], 'lr')
                self.emite('store %%%s, %s' % (actual, t))
        return t

    def _escribe_lvalue(self, root_slot, pasos_info, valor):
        actual = root_slot
        intermedios = []
        for paso in pasos_info[:-1]:
            t = self.temp()
            if paso[0] == 'index':
                self.emite('%s = getindex %%%s, %s' % (t, actual, paso[1]))
            else:
                self.emite('%s = getfield %%%s, %s' % (t, actual, paso[1]))
            self.tipos[t] = paso[2]
            hijo = self._crea_slot_oculto(paso[2], 'lw')
            self.emite('store %%%s, %s' % (hijo, t))
            intermedios.append((actual, paso, hijo, paso[2]))
            actual = hijo
        ultimo = pasos_info[-1]
        if ultimo[0] == 'index':
            self.emite('setindex %%%s, %s, %s' % (actual, ultimo[1], valor))
        else:
            self.emite('setfield %%%s, %s, %s' % (actual, ultimo[1], valor))
        for base, paso, hijo, tipo_hijo in reversed(intermedios):
            t = self.temp()
            self.emite('%s = load %%%s' % (t, hijo))
            self.tipos[t] = tipo_hijo
            if paso[0] == 'index':
                self.emite('setindex %%%s, %s, %s' % (base, paso[1], t))
            else:
                self.emite('setfield %%%s, %s, %s' % (base, paso[1], t))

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
            self.renombres.pop(nombre, None)
            if valor.kind == 'structlit':
                tipo = self._tipo_structlit(valor)
                self.slots.append(nombre)
                self.tipos_slot[nombre] = tipo
                self.emite('slot %s %%%s' % (tipo, nombre))
                self._emite_campos_struct(nombre, valor.attrs['campos'])
                return
            if valor.kind == 'arraylit':
                self.slots.append(nombre)
                self._inicializa_array(nombre, valor.attrs['items'])
                return
            v = self.baja_expr(valor)
            tipo = self._tipo_ast(s.attrs.get('tipo')) if s.attrs.get('tipo') else self.tip(v)
            self.slots.append(nombre)
            self.tipos_slot[nombre] = tipo
            self.emite('slot %s %%%s' % (tipo, nombre))
            self.emite('store %%%s, %s' % (nombre, v))
            if tipo == 'fn':
                self._declara_firma_fn(nombre, s.attrs.get('firma_fn'))
        elif k == 'assign':
            target = s.attrs['target']
            op = s.attrs['op']
            if target.kind == 'id':
                destino = self._slot_visible(target.attrs['nombre'])
                v = self.baja_expr(s.attrs['valor'])
                if op != '=':
                    actual = self.baja_expr(target)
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
            else:
                root_slot, pasos = self._pasos_lvalue(target)
                pasos_info = self._tipos_lvalue(root_slot, pasos)
                v = self.baja_expr(s.attrs['valor'])
                if op != '=':
                    actual = self._lee_lvalue(root_slot, pasos_info)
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
                self._escribe_lvalue(root_slot, pasos_info, v)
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
            tv = normaliza_tipo(s.attrs.get('tipo_valor'))
            if _es_option(tv) or _es_result(tv):
                self._baja_match_variante(s)
            elif self._tipo_ast(tv) in self.enums:
                self._baja_match_enum(s)
            elif self._tipo_ast(tv) in self.structs:
                self._baja_match_struct(s)
            else:
                t = self.baja_expr(s.attrs['valor'])
                l_fin = self.etiqueta()
                for patron, cuerpo in s.attrs['brazos']:
                    if patron == '_':
                        self.baja_cuerpo(cuerpo)
                        self.emite('jump ' + l_fin)
                        break
                    c = self.temp()
                    self.emite('%s = == %s, %d' % (c, t, patron))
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
            self.renombres.pop(var, None)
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

    def _liga_var_patron(self, slot_m, campo, interior_ir, var):
        pv = self.temp()
        self.emite('%s = getfield %%%s, %s' % (pv, slot_m, campo))
        self.tipos[pv] = interior_ir
        slot_b = self._crea_slot_oculto(interior_ir, 'bd')
        self.emite('store %%%s, %s' % (slot_b, pv))
        self.renombres[var] = slot_b

    def _inicia_match_etiqueta(self, s):
        tv = normaliza_tipo(s.attrs['tipo_valor'])
        tipo_ir = self._tipo_ast(tv)
        t = self.baja_expr(s.attrs['valor'])
        slot_m = self._crea_slot_oculto(tipo_ir, 'm')
        self.emite('store %%%s, %s' % (slot_m, t))
        tag = self.temp()
        self.emite('%s = getfield %%%s, tag' % (tag, slot_m))
        self.tipos[tag] = 'i32'
        return tv, tipo_ir, slot_m, tag

    def _baja_match_enum(self, s):
        _tv, tipo_ir, slot_m, tag = self._inicia_match_etiqueta(s)
        info = self.enums[tipo_ir]
        l_fin = self.etiqueta()
        for patron, cuerpo in s.attrs['brazos']:
            if patron == '_':
                self.baja_cuerpo(cuerpo)
                self.emite('jump ' + l_fin)
                break
            _, _p_enum, p_var, p_forma, p_binds = patron
            vinfo = info['variantes'][p_var]
            c = self.temp()
            self.emite('%s = == %s, %d' % (c, tag, vinfo['tag']))
            self.tipos[c] = 'bool'
            l_sig = self.etiqueta()
            self.emite('brfalse %s, %s' % (c, l_sig))
            previos = dict(self.renombres)
            campos_meta = vinfo['campos']
            if p_forma == 'tupla':
                for (_, fname, ir_ct), var in zip(campos_meta, list(p_binds or [])):
                    if var is not None:
                        self._liga_var_patron(slot_m, fname, ir_ct, var)
            elif p_forma == 'struct':
                fmap = {cn: (fname, ir_ct) for cn, fname, ir_ct in campos_meta}
                for cn, var in list(p_binds or []):
                    if var is not None:
                        fname, ir_ct = fmap[cn]
                        self._liga_var_patron(slot_m, fname, ir_ct, var)
            self.baja_cuerpo(cuerpo)
            self.renombres = previos
            self.emite('jump ' + l_fin)
            self.lineas.append(l_sig + ':')
        self.lineas.append(l_fin + ':')

    def _baja_valor_etiquetado(self, tipo_ir, tag_valor, campos, prefijo):
        slot = self._crea_slot_oculto(tipo_ir, prefijo)
        tag = self.temp()
        self.emite('%s = const %d' % (tag, tag_valor))
        self.tipos[tag] = 'i32'
        self.emite('setfield %%%s, tag, %s' % (slot, tag))
        for campo, expr in campos:
            v = self.baja_expr(expr)
            self.emite('setfield %%%s, %s, %s' % (slot, campo, v))
        t = self.temp()
        self.emite('%s = load %%%s' % (t, slot))
        self.tipos[t] = tipo_ir
        return t

    def _baja_enumctor(self, n):
        tipo_ir = self._tipo_ast(normaliza_tipo(n.attrs['tipo']))
        vinfo = self.enums[tipo_ir]['variantes'][n.attrs['variante']]
        fmap = {cn: fname for cn, fname, _ in vinfo['campos']}
        campos = [(fmap[cn], ce) for cn, ce in n.attrs.get('valores') or []]
        return self._baja_valor_etiquetado(tipo_ir, vinfo['tag'], campos, 'e')

    def _baja_match_struct(self, s):
        tv = normaliza_tipo(s.attrs.get('tipo_valor'))
        tipo_ir = self._tipo_ast(tv)
        t = self.baja_expr(s.attrs['valor'])
        slot_m = self._crea_slot_oculto(tipo_ir, 'm')
        self.emite('store %%%s, %s' % (slot_m, t))
        l_fin = self.etiqueta()
        for patron, cuerpo in s.attrs['brazos']:
            if patron == '_':
                self.baja_cuerpo(cuerpo)
                self.emite('jump ' + l_fin)
                break
            _, _p_nombre, binds, _extends = patron
            previos = dict(self.renombres)
            fmap = self.structs.get(tipo_ir, {})
            for cn, var in binds:
                if cn == '..' or var is None:
                    continue
                self._liga_var_patron(slot_m, cn, fmap.get(cn, 'i32'), var)
            self.baja_cuerpo(cuerpo)
            self.renombres = previos
            self.emite('jump ' + l_fin)
            break
        self.lineas.append(l_fin + ':')

    def _baja_match_variante(self, s):
        tv, _tipo_ir, slot_m, tag = self._inicia_match_etiqueta(s)
        l_fin = self.etiqueta()
        for patron, cuerpo in s.attrs['brazos']:
            if patron == '_':
                self.baja_cuerpo(cuerpo)
                self.emite('jump ' + l_fin)
                break
            variante, var = patron
            tag_esperado = 1 if variante in ('Some', 'Ok') else 0
            c = self.temp()
            self.emite('%s = == %s, %d' % (c, tag, tag_esperado))
            self.tipos[c] = 'bool'
            l_sig = self.etiqueta()
            self.emite('brfalse %s, %s' % (c, l_sig))
            previos = dict(self.renombres)
            if var is not None:
                campo = 'valor' if variante in ('Some', 'Ok') else 'error'
                interior = tv[1] if variante in ('Some', 'Ok') else tv[2]
                self._liga_var_patron(slot_m, campo, self._tipo_ast(interior), var)
            self.baja_cuerpo(cuerpo)
            self.renombres = previos
            self.emite('jump ' + l_fin)
            self.lineas.append(l_sig + ':')
        self.lineas.append(l_fin + ':')

    def _baja_constructor(self, n):
        tipo_ir = self._tipo_ast(normaliza_tipo(n.attrs['tipo']))
        variante = n.attrs['variante']
        if variante == 'None':
            tag_valor, campos = 0, []
        elif variante in ('Some', 'Ok'):
            tag_valor, campos = 1, [('valor', n.attrs['valor'])]
        else:
            tag_valor, campos = 0, [('error', n.attrs['valor'])]
        return self._baja_valor_etiquetado(tipo_ir, tag_valor, campos, 'c')

    def _baja_propagar(self, n):
        t_ret = normaliza_tipo(n.attrs['tipo_retorno'])
        t_op = normaliza_tipo(n.attrs['tipo_operando'])
        ret_ir = self._tipo_ast(t_ret)
        op_ir = self._tipo_ast(t_op)
        v = self.baja_expr(n.attrs['valor'])
        slot_op = self._crea_slot_oculto(op_ir, 'q')
        self.emite('store %%%s, %s' % (slot_op, v))
        tag = self.temp()
        self.emite('%s = getfield %%%s, tag' % (tag, slot_op))
        self.tipos[tag] = 'i32'
        mal = self.temp()
        self.emite('%s = == %s, 0' % (mal, tag))
        self.tipos[mal] = 'bool'
        l_ok = self.etiqueta()
        self.emite('brfalse %s, %s' % (mal, l_ok))
        slot_ret = self._crea_slot_oculto(ret_ir, 'qr')
        cero = self.temp()
        self.emite('%s = const 0' % cero)
        self.tipos[cero] = 'i32'
        self.emite('setfield %%%s, tag, %s' % (slot_ret, cero))
        if _es_result(t_op):
            ev = self.temp()
            self.emite('%s = getfield %%%s, error' % (ev, slot_op))
            self.tipos[ev] = self._tipo_ast(t_op[2])
            self.emite('setfield %%%s, error, %s' % (slot_ret, ev))
        rv = self.temp()
        self.emite('%s = load %%%s' % (rv, slot_ret))
        self.tipos[rv] = ret_ir
        self.emite('ret %s' % rv)
        self.lineas.append(l_ok + ':')
        good = self.temp()
        self.emite('%s = getfield %%%s, valor' % (good, slot_op))
        self.tipos[good] = self._tipo_ast(t_op[1])
        return good

    # ------------------------------------------------------------ expresiones
    def baja_expr(self, n):
        k = n.kind
        if k == 'constructor':
            return self._baja_constructor(n)
        if k == 'enumctor':
            return self._baja_enumctor(n)
        if k == 'propagar':
            return self._baja_propagar(n)
        if k == 'float':
            tipo = n.attrs.get('tipo') or 'f32'
            t = self.temp()
            if tipo == 'f64':
                self.emite('%s = dconst %s' % (t, n.attrs['valor']))
            else:
                tipo = 'f32'
                self.emite('%s = fconst %s' % (t, n.attrs['valor']))
            self.tipos[t] = tipo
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
            return t
        if k == 'str':
            t = self.temp()
            self.emite('%s = const "%s"' % (t, n.attrs['valor']))
            self.tipos[t] = 'str'
            return t
        if k == 'id':
            nombre = n.attrs['nombre']
            slot = self._slot_visible(nombre)
            if self.busca_slot(slot):
                t = self.temp()
                self.emite('%s = load %%%s' % (t, slot))
                self.tipos[t] = self.tipos_slot.get(slot, 'i32')
                return t
            t = self.temp()
            self.emite('%s = global %%%s' % (t, nombre))
            self.tipos[t] = 'fn' if nombre in FUNCIONES else 'i32'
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
            elif op == '~':
                self.emite('%s = ~%s' % (t, v))
                self.tipos[t] = 'i32'
            else:
                if tv == 'f32':
                    self.emite('%s = fneg %s' % (t, v))
                    self.tipos[t] = 'f32'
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
                    self.emite('store %%%s, %s' % (slot, uno))
                    self.emite('jump ' + l_fin)
                    self.lineas.append(l_eval + ':')
                    b = self.baja_expr(n.attrs['der'])
                    self.emite('store %%%s, %s' % (slot, b))
                self.lineas.append(l_fin + ':')
                t = self.temp()
                self.emite('%s = load %%%s' % (t, slot))
                self.tipos[t] = 'bool'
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
                else:
                    cmpmap = {'<': 'lt', '>': 'gt', '==': 'eq', '!=': 'ne', '<=': 'le', '>=': 'ge'}
                    self.emite('%s = %scmp_%s %s, %s' % (t, pref, cmpmap.get(op, 'eq'), a, b))
                    self.tipos[t] = 'bool'
            else:
                self.emite('%s = %s %s, %s' % (t, op, a, b))
                if op in ('==', '!=', '<', '>', '<=', '>=', '&&', '||'):
                    self.tipos[t] = 'bool'
                else:
                    self.tipos[t] = 'i32'
            return t
        if k == 'arraylit':
            slot = self._nuevo_oculto('arr')
            self.slots.append(slot)
            self._inicializa_array(slot, n.attrs['items'])
            t = self.temp()
            self.emite('%s = load %%%s' % (t, slot))
            self.tipos[t] = self.tipos_slot[slot]
            return t
        if k == 'index':
            base = n.attrs['base']
            idx = self.baja_expr(n.attrs['indice'])
            if base.kind == 'id':
                nombre = self._slot_visible(base.attrs['nombre'])
                ts = self.tipos_slot.get(nombre)
            else:
                bv = self.baja_expr(base)
                ts = self.tip(bv)
                nombre = self._crea_slot_oculto(ts, 'ix')
                self.emite('store %%%s, %s' % (nombre, bv))
            elem = self.arrays[ts][0] if ts in self.arrays else 'i32'
            t = self.temp()
            self.emite('%s = getindex %%%s, %s' % (t, nombre, idx))
            self.tipos[t] = elem
            return t
        if k == 'campo':
            base = n.attrs['base']
            campo = n.attrs['nombre']
            if base.kind == 'id':
                nombre = self._slot_visible(base.attrs['nombre'])
                tb = self.tipos_slot.get(nombre, 'i32')
            else:
                bv = self.baja_expr(base)
                tb = self.tip(bv)
                nombre = self._crea_slot_oculto(tb, 'g')
                self.emite('store %%%s, %s' % (nombre, bv))
            t = self.temp()
            self.emite('%s = getfield %%%s, %s' % (t, nombre, campo))
            ft = self.structs.get(tb, {}).get(campo, 'i32')
            self.tipos[t] = ft
            return t
        if k == 'structlit':
            tipo = self._tipo_structlit(n)
            slot = self._crea_slot_oculto(tipo, 'st')
            self._emite_campos_struct(slot, n.attrs['campos'])
            t = self.temp()
            self.emite('%s = load %%%s' % (t, slot))
            self.tipos[t] = tipo
            return t
        if k == 'llamada':
            fn = n.attrs['fn']
            if fn.kind == 'campo':
                base = fn.attrs['base']
                nombre = fn.attrs['nombre']
                base_t = self.baja_expr(base)
                temps = [base_t]
                for a in n.attrs['args']:
                    temps.append(self.baja_expr(a))
                ret = n.attrs['tipo_ret']
                if ret == 'void':
                    self.emite('call %s(%s)' % (nombre, ', '.join(temps)))
                    return ''
                t = self.temp()
                self.emite('%s = call %s(%s)' % (t, nombre, ', '.join(temps)))
                self.tipos[t] = self._tipo_ast(ret)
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
            for a in n.attrs['args']:
                temps.append(self.baja_expr(a))
            ret = n.attrs['tipo_ret']
            if ret == 'void':
                self.emite('call %s(%s)' % (nombre, ', '.join(temps)))
                return ''
            t = self.temp()
            self.emite('%s = call %s(%s)' % (t, nombre, ', '.join(temps)))
            self.tipos[t] = self._tipo_ast(ret)
            return t
        return 'undef'

    def _baja_println(self, n):
        nodos = n.attrs['args']
        if not nodos:
            t = self.temp()
            self.emite('%s = const ""' % t)
            self.tipos[t] = 'str'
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
        else:
            fmt = self.baja_expr(primero)
        self.emite('printf %s, %s' % (fmt, ', '.join(temps)))
        return ''


def _registra_enum_ir(b, d):
    nombre = d.attrs['nombre']
    variantes = {}
    orden_vars = []
    campos_ir = [('tag', 'i32')]
    for idx, v in enumerate(d.attrs['variantes']):
        vn = v.attrs['nombre']
        forma = v.attrs.get('forma', 'unit')
        vcampos = []
        for cn, ct in v.attrs['campos']:
            ir_ct = b._tipo_ast(ct)
            fname = 'v%d_%s' % (idx, cn)
            vcampos.append((cn, fname, ir_ct))
            campos_ir.append((fname, ir_ct))
        variantes[vn] = {'tag': idx, 'forma': forma, 'campos': vcampos}
        orden_vars.append(vn)
    b.enums[nombre] = {'orden': orden_vars, 'variantes': variantes}
    b.structs[nombre] = dict(campos_ir)
    b.campos_orden[nombre] = campos_ir
    b.orden_structs.append(nombre)


def a_ir(ast):
    b = Baja()
    for d in ast.attrs['decls']:
        if d.kind == 'struct':
            nombre = d.attrs['nombre']
            campos = []
            for c, t in d.attrs['campos']:
                campos.append((c, b._tipo_ast(t)))
            b.structs[nombre] = dict(campos)
            b.campos_orden[nombre] = campos
            b.orden_structs.append(nombre)
    for d in ast.attrs['decls']:
        if d.kind == 'enum':
            _registra_enum_ir(b, d)
    for d in ast.attrs['decls']:
        if d.kind == 'fn':
            b.baja_fn(d)
        elif d.kind == 'impl':
            for m in d.attrs['metodos']:
                b.baja_fn(m)
    orden = []
    visitados = set()

    def visita(nombre, pila):
        if nombre in visitados or nombre in pila:
            return
        pila.add(nombre)
        for _, ct in b.campos_orden.get(nombre, []):
            if ct in b.campos_orden and ct != nombre:
                visita(ct, pila)
        pila.remove(nombre)
        visitados.add(nombre)
        orden.append(nombre)

    for nombre in b.orden_structs:
        visita(nombre, set())
    cabecera = []
    for nombre in orden:
        campos = b.campos_orden[nombre]
        cabecera.append('struct %s { %s }' % (
            nombre, ', '.join('%s: %s' % (c, t) for c, t in campos)))
        cabecera.append('')
    return '\n'.join(cabecera + b.lineas)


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
