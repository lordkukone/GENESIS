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
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'parser'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'semantica'))
from gen_parser import Nodo, parsear, parsear_archivo, nombres_patron  # noqa: E402
from gen_tipos import (analiza, FUNCIONES, normaliza_tipo, nombre_ir_tipo,
                       campos_ir_compuesto)  # noqa: E402
from gen_tipos_ir import (  # noqa: E402
    CONV_FORMATO, PRIMITIVOS_BASE as PRIMITIVOS, es_array as _es_array,
    es_option as _es_option, es_result as _es_result,
    es_struct_generico as _es_struct_generico, es_tipo_fn as _es_tipo_fn,
    es_ref as _es_ref, nombre_array_ir, registra_array_ir)
from gen_stdlib_rt import BUF_METODOS, ELEM_SFX  # noqa: E402


class Baja:
    def __init__(self, nombres_reservados=None):
        self.lineas = []
        self.t = 0
        self.nombres_reservados = {
            n[1:] if n.startswith('%') else n
            for n in (nombres_reservados or ())
        }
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
        self.celdas = {}
        self.capturas = {}
        self.refs_proy = {}
        self.refs_indirect = {}
        self.ref_rebind = {}
        self.firmas_patron = {}
        self.ref_fns = {}
        self.fn_ref_meta = None
        self.mem_registros = []
        self.mem_marcas = {}
        self.mem_pila = []
        self.fn_no_escapa = {}
        self.fn_retorna_param = {}
        self.usa_entornos_closure = False
        self.cl_celdas_mem = {}
        self.cl_closure_info = {}
        self.cl_sobrescritas = []

    # ------------------------------------------------------------ utilidades
    def temp(self):
        while True:
            self.t += 1
            nombre = 't' + str(self.t)
            if (nombre not in self.nombres_reservados
                    and nombre not in self.slots):
                return '%' + nombre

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
        if _es_ref(tipo):
            return self._tipo_ast(tipo[2])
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
        return registra_array_ir(
            nombre_array_ir(elem, n), self.arrays, self.orden_arrays)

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

    # ------------------------------------------------------------ referencias
    def _prepara_ref_fn(self, fn):
        nombre = fn.attrs['nombre']
        if nombre in self.ref_fns:
            return self.ref_fns[nombre]
        params = fn.attrs['params']
        refs = []
        for i, p in enumerate(params):
            tp = normaliza_tipo(p.attrs['tipo'])
            if _es_ref(tp):
                refs.append({'idx': i, 'nombre': p.attrs['nombre'],
                             'slot': p.attrs['nombre'],
                             'mut': bool(tp[1]), 'tipo': self._tipo_ast(tp[2])})
        ret_ast = normaliza_tipo(fn.attrs['ret'] or 'void')
        ret_ref = _es_ref(ret_ast)
        ret_base_ir = self._tipo_ast(ret_ast[2]) if ret_ref else self._tipo_ast(ret_ast)
        ret_ir = ('ref__' + ret_base_ir) if ret_ref else ret_base_ir
        for r in refs:
            r['tipo_ref'] = 'ref__' + r['tipo']
        mut_refs = [r for r in refs if r['mut']]
        abi = None
        if mut_refs and not ret_ref:
            abi = '__refret_' + nombre
            base = abi
            n = 2
            while abi in self.structs:
                abi = '%s_%d' % (base, n)
                n += 1
            campos = []
            if ret_ir != 'void':
                campos.append(('ret', ret_ir))
            for r in mut_refs:
                campos.append(('p_' + r['nombre'], r['tipo']))
            self.structs[abi] = dict(campos)
            self.campos_orden[abi] = campos
            self.orden_structs.append(abi)
        meta = {'nombre': nombre, 'refs': {r['idx']: r for r in refs},
                'mut_refs': mut_refs, 'abi_ret': abi,
                'ret_ir': ret_ir, 'ret_ast': ret_ast,
                'ret_ref': ret_ref, 'ret_base_ir': ret_base_ir}
        self.ref_fns[nombre] = meta
        return meta

    def _emite_ret(self, valor=None, implicito=False):
        meta = self.fn_ref_meta
        if meta is not None and meta['abi_ret']:
            abi = meta['abi_ret']
            slot = self._crea_slot_oculto(abi, 'rr')
            if meta['ret_ir'] != 'void':
                if valor is None:
                    v = self._cero(meta['ret_ir'])
                else:
                    v = valor
                self.emite('setfield %%%s, ret, %s' % (slot, v))
            for r in meta['mut_refs']:
                t = self.temp()
                st = self.ref_rebind.get(r['nombre'])
                if st is not None and st.get('snapshot_slot') is not None:
                    self.emite('%s = load %%%s' % (t, st['snapshot_slot']))
                else:
                    self.emite('%s = load %%%s' % (t, r.get('slot', r['nombre'])))
                self.tipos[t] = r['tipo']
                self.emite('setfield %%%s, p_%s, %s' % (slot, r['nombre'], t))
            rt = self.temp()
            self.emite('%s = load %%%s' % (rt, slot))
            self.tipos[rt] = abi
            self.emite('ret %s' % rt)
            return
        ret_ir = meta['ret_ir'] if meta is not None else None
        if valor is not None:
            self.emite('ret %s' % valor)
            return
        if implicito and ret_ir is not None and ret_ir != 'void':
            if ret_ir in PRIMITIVOS:
                self.emite('ret %s' % self._cero(ret_ir))
            else:
                slot = self._crea_slot_oculto(ret_ir, 'ret')
                t = self.temp()
                self.emite('%s = load %%%s' % (t, slot))
                self.tipos[t] = ret_ir
                self.emite('ret %s' % t)
            return
        self.emite('ret void')

    def _carga_ptr_indirect(self, clave):
        info = self.refs_indirect[clave]
        slot = info['slot']
        t = self.temp()
        self.emite('%s = load %%%s' % (t, slot))
        self.tipos[t] = 'ref__' + info['base']
        return t

    def _raiz_ref_lvalue(self, root_slot, span):
        info_ind = self.refs_indirect.get(root_slot)
        if info_ind is not None:
            return self._carga_ptr_indirect(root_slot), info_ind['base']
        celda = self.celdas.get(root_slot)
        if celda is not None:
            return celda[0], celda[1]
        if not self.busca_slot(root_slot):
            cap = self.capturas.get(root_slot)
            if cap is not None and cap[3]:
                return self._ptr_captura(root_slot, span), cap[2]
        return None, None

    def _ptr_ref_arg(self, info, fallback):
        target = info.get('target') if info else None
        obj = target if target is not None else fallback
        if info and info.get('indirect'):
            nombre = obj.attrs.get('nombre')
            slot = self._slot_visible(nombre)
            if slot in self.refs_indirect:
                return self._carga_ptr_indirect(slot)
        if obj.kind == 'llamada':
            return self.baja_expr(obj)
        if obj.kind == 'ref':
            return self._ptr_de_lvalue(obj.attrs['valor'])
        if obj.kind == 'id':
            slot = self._slot_visible(self._nombre_id(obj))
            if slot in self.refs_indirect:
                return self._carga_ptr_indirect(slot)
            if obj.attrs.get('nombre') in self.refs_proy:
                return self._ptr_de_lvalue(Nodo('id', span=obj.span, nombre=obj.attrs['nombre']))
        return self._ptr_de_lvalue(obj)

    def _temps_llamada(self, args, ref_args):
        refs = {}
        for info in ref_args or []:
            idx = info.get('idx', -2)
            if idx >= 0:
                refs[idx] = info
        temps = []
        for i, a in enumerate(args):
            info = refs.get(i)
            if info is not None:
                temps.append(self._ptr_ref_arg(info, a))
            else:
                temps.append(self.baja_expr(a))
        return temps

    def _temps_valor_llamada(self, args, ref_args):
        """Temporales para ABI por valor; desreferencia refs devueltas por llamada.

        Conserva el puntero en info['ptr_llamada'] para el writeback de &mut.
        """
        refs = {}
        for info in ref_args or []:
            idx = info.get('idx', -2)
            if idx >= 0:
                refs[idx] = info
        temps = []
        for i, a in enumerate(args):
            info = refs.get(i)
            if info is not None and info.get('origen') == 'llamada':
                ptr = self.baja_expr(a)
                tp = self.tipos.get(ptr, '')
                if isinstance(tp, str) and tp.startswith('ref__'):
                    info['ptr_llamada'] = ptr
                    v = self.temp()
                    self.emite('%s = deref %s' % (v, ptr))
                    self.tipos[v] = tp[5:]
                    temps.append(v)
                    continue
                temps.append(ptr)
                continue
            temps.append(self.baja_expr(a))
        return temps

    def _baja_expr_ref(self, n):
        if n.kind == 'llamada':
            return self.baja_expr(n)
        if n.kind == 'id':
            nombre = n.attrs['nombre']
            if n.attrs.get('alias_de'):
                slot = self._slot_visible(n.attrs['alias_de'])
                if slot in self.refs_indirect:
                    return self._carga_ptr_indirect(slot)
            slot = self._slot_visible(self._nombre_id(n))
            if slot in self.refs_indirect:
                return self._carga_ptr_indirect(slot)
            return self._ptr_de_lvalue(n)
        if n.kind == 'ref':
            return self._ptr_de_lvalue(n.attrs['valor'])
        return self._ptr_de_lvalue(n)

    def _escribe_target_ref(self, target, valor):
        if target.kind == 'id' and target.attrs.get('nombre') in self.refs_proy:
            self._escribe_ref_proy(target.attrs['nombre'], valor)
            return
        if target.kind == 'index' and target.attrs.get('builtin_index_vec'):
            tb = target.attrs['builtin_index_vec']
            elem = tb[2][0]
            sfx = ELEM_SFX[elem]
            p = self._extrae_ptr_struct(target.attrs['base'])
            idx = self.baja_expr(target.attrs['indice'])
            self._llama_rt('__rt_vec_set_' + sfx, [p, idx, valor], 'void')
            return
        root_slot, pasos = self._pasos_lvalue(target)
        ptr_raiz, tipo_raiz = self._raiz_ref_lvalue(root_slot, target.span)
        if ptr_raiz is not None:
            pasos_info = self._tipos_lvalue(root_slot, pasos, tipo_raiz)
            ptr, _tipo = self._ptr_lvalue_celda(ptr_raiz, tipo_raiz, pasos_info)
            self.emite('deref_store %s, %s' % (ptr, valor))
            return
        if not pasos:
            self.emite('store %%%s, %s' % (root_slot, valor))
            return
        pasos_info = self._tipos_lvalue(root_slot, pasos)
        self._escribe_lvalue(root_slot, pasos_info, valor)

    def _resultado_llamada(self, t, ret, tipo_ir=None):
        tipo = tipo_ir if tipo_ir is not None else self._tipo_ast(ret)
        self.tipos[t] = tipo
        if _es_tipo_fn(tipo) and self.mem_pila and self.usa_entornos_closure:
            self._registra_mem(t, 'closure')
        return t

    def _llama_con_refs(self, nombre, temps, ret_ast, ref_args, offset, ret_ir):
        meta = self.ref_fns.get(nombre)
        if not meta or not meta['abi_ret']:
            if ret_ir == 'void':
                self.emite('call %s(%s)' % (nombre, ', '.join(temps)))
                return ''
            t = self.temp()
            self.emite('%s = call %s(%s)' % (t, nombre, ', '.join(temps)))
            return self._resultado_llamada(t, ret_ast, ret_ir)
        abi = meta['abi_ret']
        res = self.temp()
        self.emite('%s = call %s(%s)' % (res, nombre, ', '.join(temps)))
        self.tipos[res] = abi
        slot = self._crea_slot_oculto(abi, 'rc')
        self.emite('store %%%s, %s' % (slot, res))
        for info in ref_args or []:
            if not info.get('param_mut'):
                continue
            r = meta['refs'].get(info['idx'] + offset)
            if r is None:
                continue
            v = self.temp()
            self.emite('%s = getfield %%%s, p_%s' % (v, slot, r['nombre']))
            self.tipos[v] = r['tipo']
            ptr = info.get('ptr_llamada')
            if ptr is not None:
                self.emite('deref_store %s, %s' % (ptr, v))
            else:
                self._escribe_target_ref(info['target'], v)
        if meta['ret_ir'] != 'void' and ret_ir != 'void':
            t = self.temp()
            self.emite('%s = getfield %%%s, ret' % (t, slot))
            return self._resultado_llamada(t, ret_ast, ret_ir)
        return ''

    # ------------------------------------------------------------ funciones
    def baja_fn(self, fn):
        meta_ref = self._prepara_ref_fn(fn)
        self.fn_ref_meta = meta_ref
        ret = fn.attrs['ret'] or 'void'
        ret = meta_ref['ret_ir'] if meta_ref.get('ret_ref') else self._tipo_ast(ret)
        ret_hdr = meta_ref['abi_ret'] or ret
        params = fn.attrs['params']
        self.tipos = {}
        self.tipos_slot = {}
        self.slots = []
        self.renombres = {}
        self.mem_registros = []
        self.mem_marcas = {}
        self.mem_pila = []
        self.cl_celdas_mem = {}
        self.cl_closure_info = {}
        self.cl_sobrescritas = []
        base_mem = len(self.lineas)
        self.celdas = {}
        self.capturas = {}
        self.refs_proy = {}
        self.refs_indirect = {}
        self.firmas_patron = {}
        self.contador_ocultos = 0
        plist = []
        capturas = fn.attrs.get('capturas') or []
        if capturas:
            env_tipo = fn.attrs['env_tipo']
            envp = '__env'
            self.tipos_slot[envp] = env_tipo
            self.slots.append(envp)
            plist.append('%s: %s' % (envp, env_tipo))
            for i, cap in enumerate(capturas):
                cn, ct = cap[0], cap[1]
                por_ref = bool(cap[2]) if len(cap) > 2 else False
                self.capturas[cn] = (envp, 'c%d' % i, self._tipo_ast(ct), por_ref)
        params_vis = []
        for i, p in enumerate(params):
            pt = self._tipo_ast(p.attrs['tipo'])
            pn = p.attrs['nombre']
            if pt == 'fn' and pn in FUNCIONES:
                pn_vis = self._reserva_slot_visible(pn, 'fn')
                self.renombres[pn] = pn_vis
                pn = pn_vis
            params_vis.append(pn)
            rinfo = meta_ref['refs'].get(i)
            if rinfo is not None and meta_ref.get('ret_ref'):
                plist.append('%s: %s' % (pn, rinfo['tipo_ref']))
            elif rinfo is not None and rinfo['mut']:
                plist.append('%s: %s' % ('__in_' + pn, pt))
            else:
                plist.append('%s: %s' % (pn, pt))
        self.lineas.append('fn %s(%s) -> %s {' % (fn.attrs['nombre'], ', '.join(plist), ret_hdr))
        for i, p in enumerate(params):
            pn = params_vis[i]
            original = p.attrs['nombre']
            pt = self._tipo_ast(p.attrs['tipo'])
            rinfo = meta_ref['refs'].get(i)
            if rinfo is not None and meta_ref.get('ret_ref'):
                tipo_ref = rinfo['tipo_ref']
                slot = self._reserva_slot_visible('p_' + pn, tipo_ref)
                self.renombres[original] = slot
                self.slots.append(slot)
                self.tipos_slot[slot] = tipo_ref
                self.tipos['%' + slot] = tipo_ref
                self.emite('slot %s %%%s' % (tipo_ref, slot))
                self.emite('store %%%s, %%%s' % (slot, pn))
                self.refs_indirect[slot] = {'slot': slot, 'base': rinfo['tipo']}
                continue
            if rinfo is not None and rinfo['mut']:
                self.slots.append(pn)
                self.tipos_slot[pn] = pt
                self.emite('slot %s %%%s' % (pt, pn))
                self.emite('store %%%s, %%%s' % (pn, '__in_' + pn))
                self.ref_rebind[original] = {'orig_slot': pn, 'snapshot_slot': None}
                continue
            if pt == 'fn':
                self.slots.append(pn)
                self.tipos_slot[pn] = pt
                self.tipos['%p_' + pn] = pt
                self.emite('slot %s %%p_%s' % (pt, pn))
                self.emite('store %%p_%s, %%%s' % (pn, pn))
                if p.attrs.get('firma_fn') is not None:
                    firma = p.attrs['firma_fn']
                    self._declara_firma_fn(pn, firma)
                    self._declara_firma_fn('p_' + pn, firma)
                if p.attrs.get('patron') is not None:
                    self._liga_let_patron(p.attrs['patron'], '%' + pn, pt,
                                          p.attrs.get('firmas_patron') or {})
                continue
            slot = self._reserva_slot_visible('p_' + pn, pt)
            self.renombres[original] = slot
            self.slots.append(slot)
            self.tipos_slot[slot] = pt
            self.tipos['%' + slot] = pt
            self.emite('slot %s %%%s' % (pt, slot))
            self.emite('store %%%s, %%%s' % (slot, pn))
            if rinfo is not None:
                self.ref_rebind[original] = {'orig_slot': slot, 'snapshot_slot': None}
            if p.attrs.get('patron') is not None:
                self._liga_let_patron(p.attrs['patron'], '%' + pn, pt,
                                      p.attrs.get('firmas_patron') or {})
        cuerpo = fn.attrs['cuerpo']
        if cuerpo.kind == 'bloque':
            self.baja_bloque(cuerpo)
        else:
            amb = self._abre_ambito_mem()
            v = self._baja_expr_ref(cuerpo) if meta_ref.get('ret_ref') else self.baja_expr(cuerpo)
            self._cierra_ambito_mem(amb)
            self._emite_ret(v)
        ultimo = ''
        for l in reversed(self.lineas):
            if l.strip():
                ultimo = l.strip()
                break
        if not ultimo.startswith('ret'):
            if meta_ref['abi_ret'] or ret != 'void':
                self._emite_ret(None, implicito=True)
            else:
                self.emite('ret void')
        self.lineas.append('}')
        self.lineas.append('')
        self._cierra_limpieza_mem(base_mem)
        self._aplica_cl_sobrescritas(base_mem)

    def busca_slot(self, nombre):
        return nombre in self.slots

    def _nuevo_oculto(self, prefijo):
        while True:
            self.contador_ocultos += 1
            nombre = '__%s%d' % (prefijo, self.contador_ocultos)
            if (nombre not in self.slots
                    and nombre not in self.nombres_reservados):
                return nombre

    def _crea_slot_oculto(self, tipo, prefijo='tmp'):
        nombre = self._nuevo_oculto(prefijo)
        self.slots.append(nombre)
        self.tipos_slot[nombre] = tipo
        self.emite('slot %s %%%s' % (tipo, nombre))
        return nombre

    def _slot_visible(self, nombre):
        return self.renombres.get(nombre, nombre)

    def _reserva_slot_visible(self, nombre, tipo=None):
        """Devuelve un nombre de slot unico para una variable visible."""
        def ocupado(s):
            return s in self.slots or (tipo == 'fn' and s in FUNCIONES)
        slot = nombre
        if ocupado(slot):
            base = nombre + '__v'
            n = 1
            while ocupado(base + str(n)):
                n += 1
            slot = base + str(n)
        return slot

    def _declara_slot_visible(self, nombre, tipo):
        slot = self._reserva_slot_visible(nombre, tipo)
        self.slots.append(slot)
        self.tipos_slot[slot] = tipo
        self.renombres[nombre] = slot
        return slot

    def _nombre_id(self, nodo):
        return nodo.attrs.get('alias_de') or nodo.attrs['nombre']

    def _ir_contiene_fn(self, tipo, vistos=None):
        if tipo == 'fn':
            return True
        if not isinstance(tipo, str):
            return False
        if vistos is None:
            vistos = set()
        if tipo in vistos:
            return False
        vistos = vistos | {tipo}
        if tipo.startswith('array__'):
            info = self.arrays.get(tipo)
            return bool(info and self._ir_contiene_fn(info[0], vistos))
        campos = self.structs.get(tipo)
        if campos:
            return any(self._ir_contiene_fn(ct, vistos)
                       for ct in campos.values())
        return False

    def _resumen_escape_fn(self, fn):
        params = fn.attrs.get('params') or []
        env_tipo = {}
        env_taint = {}
        for i, p in enumerate(params):
            nombre = p.attrs['nombre']
            try:
                tp = self._tipo_ast(p.attrs.get('tipo'))
            except Exception:
                tp = None
            env_tipo[nombre] = tp
            env_taint[nombre] = {i} if self._ir_contiene_fn(tp) else set()
        escapados = set()
        retornados = set()

        def raiz_var(x):
            while isinstance(x, Nodo) and x.kind in ('campo', 'index'):
                x = x.attrs.get('base')
            if isinstance(x, Nodo) and x.kind == 'id':
                return x.attrs.get('alias_de') or x.attrs.get('nombre')
            return None

        def tipo_de(x):
            if not isinstance(x, Nodo):
                return None
            k = x.kind
            if k == 'id':
                nom = x.attrs.get('alias_de') or x.attrs.get('nombre')
                return env_tipo.get(nom)
            if k == 'campo':
                tb = tipo_de(x.attrs.get('base'))
                if isinstance(tb, str):
                    campos = self.structs.get(tb)
                    if campos:
                        return campos.get(x.attrs.get('nombre'))
                return None
            if k == 'index':
                tb = tipo_de(x.attrs.get('base'))
                if isinstance(tb, str) and tb.startswith('array__'):
                    info = self.arrays.get(tb)
                    if info:
                        return info[0]
                return None
            if k == 'num':
                return 'i32'
            if k == 'float':
                return x.attrs.get('tipo') or 'f32'
            if k == 'bool':
                return 'bool'
            if k == 'str':
                return 'str'
            if k == 'llamada':
                tr = x.attrs.get('tipo_ret')
                if tr is None:
                    return None
                try:
                    return self._tipo_ast(tr)
                except Exception:
                    return None
            if k == 'structlit':
                try:
                    return self._tipo_ast(x.attrs.get('tipo_struct'))
                except Exception:
                    return None
            if k == 'arraylit':
                items = x.attrs.get('items') or []
                if items:
                    te = tipo_de(items[0])
                    if te:
                        try:
                            return self._registra_array_ir(te, len(items))
                        except Exception:
                            return None
                return None
            if k == 'lambda':
                return 'fn'
            if k == 'unop':
                return tipo_de(x.attrs.get('valor'))
            return None

        def taints(x):
            if not isinstance(x, Nodo):
                return set()
            k = x.kind
            if k == 'id':
                nom = x.attrs.get('alias_de') or x.attrs.get('nombre')
                return set(env_taint.get(nom, ()))
            if k in ('campo', 'index'):
                res = taints(x.attrs.get('base'))
                if k == 'index':
                    taints(x.attrs.get('indice'))
                if not self._ir_contiene_fn(tipo_de(x)):
                    return set()
                return res
            if k == 'llamada':
                return taints_llamada(x)
            if k == 'lambda':
                for cap in x.attrs.get('capturas') or []:
                    if cap:
                        escapados.update(env_taint.get(cap[0], ()))
                return set()
            if k == 'spawn':
                expr = x.attrs.get('expr')
                escapados.update(taints(expr))
                if isinstance(expr, Nodo) and expr.kind == 'llamada':
                    escapados.update(taints(expr.attrs.get('fn')))
                return set()
            res = set()
            for kk, v in x.attrs.items():
                if kk == 'capturas':
                    continue
                if isinstance(v, Nodo):
                    res |= taints(v)
                elif isinstance(v, (list, tuple, set)):
                    for it in v:
                        if isinstance(it, Nodo):
                            res |= taints(it)
                        elif isinstance(it, (list, tuple)):
                            for z in it:
                                if isinstance(z, Nodo):
                                    res |= taints(z)
            return res

        def taints_llamada(x):
            fn_n = x.attrs.get('fn')
            callee = None
            if isinstance(fn_n, Nodo) and fn_n.kind == 'id':
                nom = fn_n.attrs.get('alias_de') or fn_n.attrs.get('nombre')
                if nom in env_taint or nom in env_tipo:
                    taints(fn_n)
                else:
                    callee = nom
            elif fn_n is not None:
                taints(fn_n)
            arg_ts = [taints(a) for a in (x.attrs.get('args') or [])]
            if callee is None:
                for ts in arg_ts:
                    escapados.update(ts)
                return set()
            seguros = self.fn_no_escapa.get(callee, set())
            rets = self.fn_retorna_param.get(callee, set())
            res = set()
            for i, ts in enumerate(arg_ts):
                if not ts:
                    continue
                if i in rets:
                    res |= ts
                elif i not in seguros:
                    escapados.update(ts)
            return res

        def fusiona(env_t, env_ti, fuentes):
            for et, eti in fuentes:
                for nom, ts in et.items():
                    env_t.setdefault(nom, set()).update(ts)
                for nom, tp in eti.items():
                    if nom not in env_ti or env_ti[nom] is None:
                        env_ti[nom] = tp

        def procesa_sent(s, env_t, env_ti):
            if not isinstance(s, Nodo):
                return
            k = s.kind
            if k == 'let':
                valor = s.attrs.get('valor')
                ts = taints(valor)
                if s.attrs.get('patron') is not None:
                    escapados.update(ts)
                    return
                nombre = s.attrs.get('nombre')
                if isinstance(nombre, str):
                    env_t[nombre] = set(ts)
                    env_ti[nombre] = tipo_de(valor)
                return
            if k == 'assign':
                target = s.attrs.get('target')
                valor = s.attrs.get('valor')
                ts = taints(valor)
                if isinstance(target, Nodo) and target.kind == 'id':
                    nombre = target.attrs.get('nombre')
                    op = s.attrs.get('op')
                    if op in (None, '='):
                        env_t[nombre] = set(ts)
                    else:
                        env_t.setdefault(nombre, set()).update(ts)
                    env_ti[nombre] = tipo_de(valor)
                else:
                    taints(target)
                    raiz = raiz_var(target)
                    if raiz in env_t:
                        env_t[raiz].update(ts)
                return
            if k == 'return':
                retornados.update(taints(s.attrs.get('valor')))
                return
            if k == 'if':
                taints(s.attrs.get('cond'))
                ramas = []
                for attr in ('si', 'no'):
                    rama = s.attrs.get(attr)
                    if rama is None:
                        continue
                    et = {n: set(v) for n, v in env_t.items()}
                    eti = dict(env_ti)
                    procesa_cuerpo(rama, et, eti)
                    ramas.append((et, eti))
                fusiona(env_t, env_ti, ramas)
                return
            if k == 'while':
                taints(s.attrs.get('cond'))
                et = {n: set(v) for n, v in env_t.items()}
                eti = dict(env_ti)
                procesa_cuerpo(s.attrs.get('cuerpo'), et, eti)
                fusiona(env_t, env_ti, [(et, eti)])
                return
            if k == 'for':
                taints(s.attrs.get('ini'))
                taints(s.attrs.get('fin'))
                et = {n: set(v) for n, v in env_t.items()}
                eti = dict(env_ti)
                var = s.attrs.get('var')
                if isinstance(var, str):
                    et[var] = set()
                    eti[var] = 'i32'
                procesa_cuerpo(s.attrs.get('cuerpo'), et, eti)
                fusiona(env_t, env_ti, [(et, eti)])
                return
            if k == 'match':
                taints(s.attrs.get('valor'))
                ramas = []
                for _pat, cuerpo in s.attrs.get('brazos') or []:
                    et = {n: set(v) for n, v in env_t.items()}
                    eti = dict(env_ti)
                    procesa_cuerpo(cuerpo, et, eti)
                    ramas.append((et, eti))
                fusiona(env_t, env_ti, ramas)
                return
            if k == 'bloque':
                procesa_cuerpo(s, env_t, env_ti)
                return
            if k in ('exprstmt', 'assert', 'panic'):
                for attr in ('expr', 'cond', 'msg'):
                    if attr in s.attrs:
                        taints(s.attrs.get(attr))
                return
            if k in ('break', 'continue'):
                return
            for kk, v in s.attrs.items():
                if kk == 'capturas':
                    continue
                if isinstance(v, Nodo):
                    taints(v)
                elif isinstance(v, (list, tuple, set)):
                    for it in v:
                        if isinstance(it, Nodo):
                            taints(it)
                        elif isinstance(it, (list, tuple)):
                            for z in it:
                                if isinstance(z, Nodo):
                                    taints(z)

        def procesa_cuerpo(cuerpo, env_t, env_ti):
            if not isinstance(cuerpo, Nodo):
                return
            if cuerpo.kind == 'bloque':
                for s in cuerpo.attrs.get('sentencias') or []:
                    procesa_sent(s, env_t, env_ti)
            elif cuerpo.kind in ('let', 'assign', 'return', 'if', 'while',
                                 'for', 'match', 'exprstmt', 'assert',
                                 'panic', 'break', 'continue', 'bloque'):
                procesa_sent(cuerpo, env_t, env_ti)
            else:
                taints(cuerpo)

        cuerpo = fn.attrs.get('cuerpo')
        if isinstance(cuerpo, Nodo):
            if cuerpo.kind == 'bloque':
                procesa_cuerpo(cuerpo, env_taint, env_tipo)
            else:
                retornados.update(taints(cuerpo))
        seguros = set(range(len(params))) - escapados
        return seguros, retornados

    def _tipo_structlit(self, n):
        return self._tipo_ast(n.attrs.get('tipo_struct') or n.attrs['tipo'].attrs['nombre'])

    def _emite_campos_struct(self, slot, campos, tipo=None):
        defs = self.structs.get(tipo, {}) if isinstance(tipo, str) else {}
        for cn, ce in campos:
            ft = defs.get(cn, 'i32')
            if isinstance(ft, str) and ft.startswith('ref__'):
                v = self._ptr_campo_ref(ce)
            else:
                v = self.baja_expr(ce)
            self.emite('setfield %%%s, %s, %s' % (slot, cn, v))

    def _ptr_campo_ref(self, ce):
        """Puntero para un campo &T: desde &lvalue o desde una variable prestamo."""
        if ce.kind == 'ref':
            return self._ptr_de_lvalue(ce.attrs['valor'])
        nombre = ce.attrs['nombre']
        info = self.refs_proy.get(nombre)
        if info is not None:
            ptr_raiz, _tr = self._raiz_ref_lvalue(info['root_slot'], info['span'])
            if ptr_raiz is not None:
                ptr, _t = self._ptr_lvalue_celda(ptr_raiz, info['tipo_raiz'], info['pasos'])
                return ptr
        nom_d = ce.attrs.get('alias_de') or nombre
        slot = self._slot_visible(nom_d)
        ptr_raiz, _tr = self._raiz_ref_lvalue(slot, getattr(ce, 'span', None))
        if ptr_raiz is not None:
            return ptr_raiz
        raise ValueError('campo referencia desde una variable que no vive en celda: %s' % nombre)

    def _ptr_de_lvalue(self, interno):
        """Puntero (ref__T) a un lvalue local: &x, &p.x, &a[i]."""
        root_slot, pasos = self._pasos_lvalue(interno)
        ptr_raiz, tipo_raiz = self._raiz_ref_lvalue(root_slot, getattr(interno, 'span', None))
        if ptr_raiz is None:
            raise ValueError('referencia a variable que no vive en celda: %s' % (
                interno.attrs.get('nombre', '?')))
        if not pasos:
            return ptr_raiz
        pasos_info = self._tipos_lvalue(root_slot, pasos, tipo_raiz)
        ptr, _tipo = self._ptr_lvalue_celda(ptr_raiz, tipo_raiz, pasos_info)
        return ptr

    def _inicializa_array(self, nombre, items, visible=False):
        temps = [self.baja_expr(it) for it in items]
        elem = self.tip(temps[0]) if temps else 'i32'
        tipo = self._registra_array_ir(elem, len(items))
        if visible:
            slot = self._declara_slot_visible(nombre, tipo)
        else:
            slot = nombre
            self.tipos_slot[slot] = tipo
        self.emite('slot array %s[%d] %%%s' % (elem, len(items), slot))
        for i, v in enumerate(temps):
            self.emite('setindex %%%s, %d, %s' % (slot, i, v))
        return slot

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
        if target.attrs.get('nombre') in self.refs_proy:
            info = self.refs_proy[target.attrs['nombre']]
            return info['root_slot'], list(info['pasos']) + pasos
        return self._slot_visible(self._nombre_id(target)), pasos

    def _tipo_raiz_storage(self, root_slot):
        ind = self.refs_indirect.get(root_slot)
        if ind is not None:
            return ind['base']
        celda = self.celdas.get(root_slot)
        if celda is not None:
            return celda[1]
        cap = self.capturas.get(root_slot)
        if cap is not None:
            return cap[2]
        return self.tipos_slot.get(root_slot, 'i32')

    def _registra_ref_proy(self, nombre, interno):
        root_slot, pasos = self._pasos_lvalue(interno)
        tipo_raiz = self._tipo_raiz_storage(root_slot)
        pasos_info = self._tipos_lvalue(root_slot, pasos, tipo_raiz)
        if not pasos_info:
            return
        self.refs_proy[nombre] = {
            'root_slot': root_slot,
            'tipo_raiz': tipo_raiz,
            'pasos': pasos_info,
            'tipo': pasos_info[-1][2],
            'span': interno.span,
        }

    def _lee_ref_proy(self, nombre):
        info = self.refs_proy[nombre]
        ptr_raiz, _tr = self._raiz_ref_lvalue(info['root_slot'], info['span'])
        if ptr_raiz is not None:
            ptr, tipo = self._ptr_lvalue_celda(ptr_raiz, info['tipo_raiz'], info['pasos'])
            t = self.temp()
            self.emite('%s = deref %s' % (t, ptr))
            self.tipos[t] = tipo
            return t
        return self._lee_lvalue(info['root_slot'], info['pasos'])

    def _escribe_ref_proy(self, nombre, valor):
        info = self.refs_proy[nombre]
        ptr_raiz, _tr = self._raiz_ref_lvalue(info['root_slot'], info['span'])
        if ptr_raiz is not None:
            ptr, _tipo = self._ptr_lvalue_celda(ptr_raiz, info['tipo_raiz'], info['pasos'])
            self.emite('deref_store %s, %s' % (ptr, valor))
            return
        self._escribe_lvalue(info['root_slot'], info['pasos'], valor)

    def _tipos_lvalue(self, root_slot, pasos, tipo_raiz=None):
        tipo = tipo_raiz if tipo_raiz is not None else self.tipos_slot.get(root_slot, 'i32')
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

    def _ptr_lvalue_celda(self, celda, tipo_raiz, pasos):
        ptr, tipo = celda, tipo_raiz
        for paso in pasos:
            t = self.temp()
            if paso[0] == 'index':
                self.emite('%s = ref_index %s, %s' % (t, ptr, paso[1]))
                tipo = self.arrays[tipo][0] if tipo in self.arrays else 'i32'
            else:
                campo = paso[1]
                self.emite('%s = ref_field %s, %s' % (t, ptr, campo))
                tipo = self.structs.get(tipo, {}).get(campo, 'i32')
            self.tipos[t] = 'ref__' + tipo
            ptr = t
        return ptr, tipo

    def _ptr_captura(self, nombre, span):
        visible = self._slot_visible(nombre)
        if visible in self.celdas:
            return self.celdas[visible][0]
        if nombre in self.capturas:
            envp, campo, ct, por_ref = self.capturas[nombre]
            if por_ref:
                t = self.temp()
                self.emite('%s = getfield %%%s, %s' % (t, envp, campo))
                self.tipos[t] = 'ref__' + ct
                return t
        raise ValueError('captura por referencia sin celda: %s' % nombre)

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

    def _escribe_campo_ref(self, root_slot, pasos_info, op, valor_nodo):
        """q.r = v / q.r += v a traves de un campo de referencia."""
        ultimo = pasos_info[-1]
        if len(pasos_info) == 1:
            base_slot = root_slot
        else:
            t_prev = self._lee_lvalue(root_slot, pasos_info[:-1])
            base_slot = self._crea_slot_oculto(pasos_info[-2][2], 'cr')
            self.emite('store %%%s, %s' % (base_slot, t_prev))
        ptr = self.temp()
        self.emite('%s = getfield %%%s, %s' % (ptr, base_slot, ultimo[1]))
        self.tipos[ptr] = ultimo[2]
        v = self.baja_expr(valor_nodo)
        if op != '=':
            actual = self.temp()
            self.emite('%s = deref %s' % (actual, ptr))
            tipo = ultimo[2][5:]
            self.tipos[actual] = tipo
            nuevo = self.temp()
            if tipo in ('f32', 'f64'):
                pref = 'f' if tipo == 'f32' else 'd'
                opmap = {'+=': 'add', '-=': 'sub', '*=': 'mul', '/=': 'div'}
                self.emite('%s = %s%s %s, %s' % (nuevo, pref, opmap[op], actual, v))
                self.tipos[nuevo] = tipo
            else:
                sym = {'+=': '+', '-=': '-', '*=': '*', '/=': '/', '%=': '%'}[op]
                self.emite('%s = %s %s, %s' % (nuevo, sym, actual, v))
                self.tipos[nuevo] = 'i32'
            v = nuevo
        self.emite('deref_store %s, %s' % (ptr, v))

    def baja_cuerpo(self, cuerpo):
        if cuerpo.kind == 'bloque':
            self.baja_bloque(cuerpo)
        else:
            self.baja_sentencia(cuerpo)

    def _abre_ambito_mem(self):
        amb = {'inicio': len(self.lineas), 'fin': None, 'registros': []}
        self.mem_pila.append(amb)
        return amb

    def _emite_liberacion(self, ambitos):
        for amb in ambitos:
            for rec in amb['registros']:
                idx = len(self.lineas)
                self.emite('liberar %s' % rec['temp'])
                self.mem_marcas[idx] = rec

    def _cierra_ambito_mem(self, amb):
        self.mem_pila.pop()
        amb['fin'] = len(self.lineas) - 1
        self._emite_liberacion([amb])

    def _registra_mem(self, temp, tipo):
        rec = {'id': len(self.mem_registros), 'tipo': tipo, 'temp': temp,
               'escapada': False, 'ambito': self.mem_pila[-1]}
        self.mem_pila[-1]['registros'].append(rec)
        self.mem_registros.append(rec)
        return rec

    def _rec_closure_de(self, temp):
        """Busca el registro de closure que origina un temporal tras load/alias."""
        vistos = set()
        while temp and temp not in vistos:
            vistos.add(temp)
            info = self.cl_closure_info.get(temp)
            if info is not None and info.get('rec') is not None:
                return info['rec']
            origen = None
            slot = None
            for linea in reversed(self.lineas):
                s = linea.strip()
                if s.startswith(temp + ' = load %'):
                    slot = s.split('= load %', 1)[1].strip()
                    break
                if s.startswith(temp + ' = alias '):
                    origen = s.split('= alias ', 1)[1].strip()
                    break
            if origen is not None:
                temp = origen
                continue
            if slot is None:
                return None
            for linea in reversed(self.lineas):
                s = linea.strip()
                if s.startswith('store %' + slot + ', '):
                    origen = s.split(', ', 1)[1].strip()
                    break
            temp = origen

    def _cl_anota_sobrescritura(self, kind, dest, idx_tok, idx_val, v, nodo):
        if not self.pila_bucles or nodo.kind != 'lambda':
            return
        info = self.cl_closure_info.get(v)
        if info is None:
            return
        cid = len(self.cl_sobrescritas)
        marcador = '# CLOW:%d' % cid
        self.emite(marcador)
        self.cl_sobrescritas.append({
            'marker': marcador, 'kind': kind, 'dest': dest,
            'idx_tok': idx_tok, 'idx_val': idx_val,
            'closure': info, 'v': v,
        })

    def _aplica_cl_sobrescritas(self, base_mem):
        if not self.cl_sobrescritas:
            return
        lineas = self.lineas

        def usa_tok(linea, tok):
            return re.search(r'(?<![A-Za-z0-9_%])' + re.escape(tok)
                             + r'(?![A-Za-z0-9_])', linea) is not None

        def es_global_o_zero(val, antes):
            v = val.strip()
            if v in ('null', '0'):
                return True
            if not v.startswith('%'):
                return False
            for j in range(base_mem + 1, max(base_mem + 1, antes)):
                it = lineas[j].strip()
                if it.startswith(v + ' = '):
                    resto = it[len(v) + 3:].strip()
                    return resto.startswith(('global ', 'zero fn'))
            return False

        def valida_closure(c):
            info = c['closure']
            if info is None or info.get('rec') is None:
                return None
            v = c['v']
            rec = info['rec']
            creaciones = 0
            for j in range(base_mem + 1, len(lineas)):
                if lineas[j].strip().startswith(v + ' = make_closure '):
                    creaciones += 1
            if creaciones != 1:
                return None
            cells = []
            for vo in info.get('ptr_caps') or []:
                crec = self.cl_celdas_mem.get(vo)
                if crec is None or crec['ambito'] is not rec['ambito']:
                    return None
                allocs = 0
                setfields = 0
                for j in range(base_mem + 1, len(lineas)):
                    it = lineas[j].strip()
                    if not usa_tok(it, vo):
                        continue
                    if re.match(r'^' + re.escape(vo) + r' = alloc \w+$', it):
                        allocs += 1
                        continue
                    if it.startswith('deref_store ' + vo + ','):
                        continue
                    if re.match(r'^%t\d+ = deref ' + re.escape(vo) + r'$', it):
                        continue
                    if re.match(r'^setfield %\w+, c\d+, ' + re.escape(vo) + r'$', it):
                        setfields += 1
                        continue
                    return None
                if allocs != 1 or setfields != 1:
                    return None
                if vo not in cells:
                    cells.append(vo)
            return cells

        def valida_destino(c, midx):
            if midx < 0 or midx + 1 >= len(lineas):
                return None
            dest = c['dest']
            v = c['v']
            if c['kind'] == 'var':
                if self.tipos_slot.get(dest) != 'fn':
                    return None
                if lineas[midx + 1].strip() != 'store %%%s, %s' % (dest, v):
                    return None
                stores = []
                for j in range(base_mem + 1, len(lineas)):
                    it = lineas[j].strip()
                    if it.startswith('slot ') or it.startswith('firma_fn '):
                        continue
                    ms = re.match(r'^store %(\w+), (.+)$', it)
                    if ms and ms.group(1) == dest:
                        stores.append((j, ms.group(2).strip()))
                        continue
                    if usa_tok(it, '%' + dest):
                        return None
                if len(stores) != 2:
                    return None
                ini = [x for x in stores if x[0] < midx]
                cand = [x for x in stores if x[0] == midx + 1]
                if len(ini) != 1 or len(cand) != 1:
                    return None
                if not es_global_o_zero(ini[0][1], ini[0][0]):
                    return None
                return 'var'
            if self.tipos_slot.get(dest, '').startswith('array__fn'):
                idx_tok = c['idx_tok']
                if (lineas[midx + 1].strip()
                        != 'setindex %%%s, %s, %s' % (dest, idx_tok, v)):
                    return None
                setidx = []
                for j in range(base_mem + 1, len(lineas)):
                    it = lineas[j].strip()
                    if it.startswith('slot array '):
                        continue
                    ms = re.match(r'^setindex %(\w+), ([^,]+), (.+)$', it)
                    if ms and ms.group(1) == dest:
                        setidx.append((j, ms.group(2).strip(), ms.group(3).strip()))
                        continue
                    if usa_tok(it, '%' + dest):
                        mg = re.match(r'^%t\d+ = getindex ' + re.escape('%' + dest) + r', ', it)
                        if mg:
                            if j < midx:
                                return None
                            continue
                        return None
                if len(setidx) != 2:
                    return None
                ini = [x for x in setidx if x[0] < midx]
                cand = [x for x in setidx if x[0] == midx + 1]
                if len(ini) != 1 or len(cand) != 1:
                    return None
                idx_ini = ini[0][1]
                idx_val = str(c['idx_val'])
                if idx_ini != idx_val:
                    ok_idx = False
                    for j in range(base_mem + 1, ini[0][0]):
                        if lineas[j].strip() == '%s = const %s' % (idx_ini, idx_val):
                            ok_idx = True
                    if not ok_idx:
                        return None
                if not es_global_o_zero(ini[0][2], ini[0][0]):
                    return None
                return 'index'
            return None

        conteo = {}
        for c in self.cl_sobrescritas:
            k = (c['kind'], c['dest'])
            conteo[k] = conteo.get(k, 0) + 1

        validos = []
        ocultos = []
        for c in self.cl_sobrescritas:
            midx = -1
            for j, ln in enumerate(lineas):
                if ln.strip() == c['marker']:
                    midx = j
                    break
            if midx < 0 or conteo.get((c['kind'], c['dest'])) != 1:
                continue
            cells = valida_closure(c)
            if cells is None:
                continue
            if valida_destino(c, midx) is None:
                continue
            validos.append((midx, c, cells))

        if validos:
            for midx, c, cells in sorted(validos, key=lambda x: x[0], reverse=True):
                dest = c['dest']
                oldf = self.temp()
                cl = []
                if c['kind'] == 'var':
                    cl.append('%s = load %%%s' % (oldf, dest))
                else:
                    cl.append('%s = getindex %%%s, %s' % (oldf, dest, c['idx_tok']))
                oldcs = []
                slots_c = []
                for cell in cells:
                    slot = c.setdefault('_slots', {}).get(cell)
                    if slot is None:
                        slot = self._nuevo_oculto('clprev')
                        self.nombres_reservados.add(slot)
                        ocultos.append((self.tipos.get(cell, 'ref__i32'), slot))
                        c['_slots'] = c.get('_slots') or {}
                        c['_slots'][cell] = slot
                    oldc = self.temp()
                    cl.append('%s = load %%%s' % (oldc, slot))
                    oldcs.append(oldc)
                    slots_c.append((slot, cell))
                cl.append('liberar %s' % oldf)
                for oldc in oldcs:
                    cl.append('liberar %s' % oldc)
                for slot, cell in slots_c:
                    cl.append('store %%%s, %s' % (slot, cell))
                lineas[midx:midx + 1] = cl

        lineas[:] = [ln for ln in lineas if not ln.strip().startswith('# CLOW:')]

        if ocultos:
            decls = []
            for tipo_ref, slot in ocultos:
                decls.append('slot %s %%%s' % (tipo_ref, slot))
                z = self.temp()
                decls.append('%s = zero %s' % (z, tipo_ref))
                decls.append('store %%%s, %s' % (slot, z))
            lineas[base_mem + 1:base_mem + 1] = decls

    def _cierra_limpieza_mem(self, base_linea):
        if not self.mem_registros or not self.mem_marcas:
            return
        recs = self.mem_registros
        owners = {r['temp']: {r['id']} for r in recs}

        def ids_de(txt):
            txt = re.sub(r'"(?:\\.|[^"\\])*"', '""', txt)
            ids = set()
            for tok in re.findall(r'%[A-Za-z_]\w*', txt):
                ids.update(owners.get(tok, ()))
            return ids

        def propaga(dest, ids):
            owners.setdefault(dest, set()).update(ids)

        def marca_uso(txt, gi):
            for rid in ids_de(txt):
                rec = recs[rid]
                amb = rec['ambito']
                fin = amb['fin']
                if gi < amb['inicio'] or (fin is not None and gi > fin):
                    rec['escapada'] = True

        def marca_escape(ids):
            for rid in ids:
                recs[rid]['escapada'] = True

        for gi in range(base_linea, len(self.lineas)):
            if gi in self.mem_marcas:
                continue
            raw = self.lineas[gi].strip()
            if (not raw or raw.endswith(':')
                    or raw.startswith(('slot ', 'firma_fn ', '#', ';'))):
                continue
            md = re.match(r'^(%[A-Za-z_]\w*)\s*=\s*(.*)$', raw)
            dest = md.group(1) if md else None
            resto = md.group(2) if md else raw
            if resto.startswith('store '):
                m = re.match(r'^store\s+(%[A-Za-z_]\w*),\s*(.+)$', resto)
                if m:
                    marca_uso(m.group(2), gi)
                    propaga(m.group(1), ids_de(m.group(2)))
                else:
                    marca_uso(resto, gi)
            elif resto.startswith('call '):
                m = re.match(r'^call\s+([%\w]+)\((.*)\)$', resto)
                if not m:
                    marca_uso(resto, gi)
                    continue
                target, args_txt = m.group(1), m.group(2)
                target_tok = target if target.startswith('%') else '%' + target
                marca_uso(resto, gi)
                marca_uso(target_tok, gi)
                seguros = set()
                retornados = set()
                if not target.startswith('%') and target not in self.tipos_slot:
                    seguros = self.fn_no_escapa.get(target, set())
                    retornados = self.fn_retorna_param.get(target, set())
                for i, arg in enumerate(args_txt.split(',')):
                    if not args_txt.strip():
                        break
                    if i not in seguros:
                        marca_escape(ids_de(arg))
                    if dest and i in retornados:
                        propaga(dest, ids_de(arg))
                if dest and self.tipos.get(dest) == 'fn':
                    callee_ids = ids_de(target_tok)
                    for rid in callee_ids:
                        if recs[rid]['tipo'] == 'closure':
                            contenido = set(callee_ids)
                            contenido.discard(rid)
                            marca_escape(contenido)
            elif resto.startswith('deref_store '):
                m = re.match(r'^deref_store\s+(%[A-Za-z_]\w*),\s*(.+)$', resto)
                if m:
                    marca_uso(m.group(1), gi)
                    marca_uso(m.group(2), gi)
                    ids_val = ids_de(m.group(2))
                    marca_escape({rid for rid in ids_val
                                  if recs[rid]['tipo'] == 'closure'})
                else:
                    marca_uso(resto, gi)
            elif dest is None and resto.startswith('ret'):
                marca_uso(resto[3:], gi)
                marca_escape(ids_de(resto[3:]))
            elif dest and resto.startswith('load '):
                m = re.match(r'^load\s+(%[A-Za-z_]\w*)$', resto)
                if m:
                    marca_uso(m.group(1), gi)
                    propaga(dest, ids_de(m.group(1)))
                else:
                    marca_uso(resto, gi)
            elif dest and resto.startswith('alias '):
                src = resto[6:].strip()
                marca_uso(src, gi)
                propaga(dest, ids_de(src))
            elif dest and resto.startswith(('getfield ', 'getindex ')):
                m = re.match(r'^get(?:field|index)\s+(%[A-Za-z_]\w*)', resto)
                if m:
                    marca_uso(resto, gi)
                    propaga(dest, ids_de(m.group(1)))
                else:
                    marca_uso(resto, gi)
            elif resto.startswith(('setfield ', 'setindex ')):
                m = re.match(r'^set(?:field|index)\s+(%[A-Za-z_]\w*),\s*(.+)$', resto)
                if m:
                    base, datos = m.group(1), m.group(2)
                    m2 = re.match(r'^[^,]+,\s*(.+)$', datos)
                    val = m2.group(1) if m2 else datos
                    marca_uso(base, gi)
                    marca_uso(datos, gi)
                    propaga(base, ids_de(val))
                    if dest:
                        propaga(dest, ids_de(base) | ids_de(val))
                else:
                    marca_uso(resto, gi)
            elif dest and resto.startswith('make_closure '):
                m = re.match(r'^make_closure\s+%\w+,\s*(%[A-Za-z_]\w*)$', resto)
                if m:
                    marca_uso(m.group(1), gi)
                    propaga(dest, ids_de(m.group(1)))
                else:
                    marca_uso(resto, gi)
            elif dest and resto.startswith('deref '):
                m = re.match(r'^deref\s+(%[A-Za-z_]\w*)$', resto)
                if m:
                    marca_uso(m.group(1), gi)
                else:
                    marca_uso(resto, gi)
            else:
                marca_uso(resto, gi)

        quitar = {idx for idx, rec in self.mem_marcas.items()
                  if rec['escapada']}
        if quitar:
            self.lineas[base_linea:] = [
                line for i, line in enumerate(self.lineas[base_linea:], base_linea)
                if i not in quitar]

    def baja_bloque(self, b):
        previos = dict(self.renombres)
        amb = self._abre_ambito_mem()
        for s in b.attrs['sentencias']:
            self.baja_sentencia(s)
        self._cierra_ambito_mem(amb)
        self.renombres = previos

    def _nueva_celda(self, nombre, tipo, valor):
        clave = self._nuevo_oculto('celda')
        while clave in self.slots or clave in self.celdas:
            clave = self._nuevo_oculto('celda')
        celda = self.temp()
        self.emite('%s = alloc %s' % (celda, tipo))
        self.tipos[celda] = 'ref__' + tipo
        self.emite('deref_store %s, %s' % (celda, valor))
        self.renombres[nombre] = clave
        self.celdas[clave] = (celda, tipo)
        rec = self._registra_mem(celda, 'celda')
        self.cl_celdas_mem[celda] = rec

    # ------------------------------------------------------------ sentencias
    def baja_sentencia(self, s):
        k = s.kind
        if k == 'let':
            valor = s.attrs['valor']
            if s.attrs.get('patron') is not None:
                v = self.baja_expr(valor)
                if s.attrs.get('tipo') is not None:
                    tipo = self._tipo_ast(s.attrs['tipo'])
                else:
                    tipo = self.tip(v)
                self._liga_let_patron(s.attrs['patron'], v, tipo,
                                      s.attrs.get('firmas_patron') or {})
                return
            nombre = s.attrs['nombre']
            if s.attrs.get('es_referencia'):
                _interno = valor.attrs['valor']
                if _interno.kind != 'id':
                    self._registra_ref_proy(nombre, _interno)
                return
            if s.attrs.get('es_ref_retorno'):
                v = self.baja_expr(valor)
                tr = normaliza_tipo(s.attrs.get('tipo_ref') or s.attrs.get('tipo'))
                base_ir = self._tipo_ast(tr[2])
                ref_t = 'ref__' + base_ir
                slot = self._declara_slot_visible(nombre, ref_t)
                self.emite('slot %s %%%s' % (ref_t, slot))
                self.emite('store %%%s, %s' % (slot, v))
                self.refs_indirect[slot] = {'slot': slot, 'base': base_ir}
                return
            if s.attrs.get('celda_mut'):
                v = self.baja_expr(valor)
                tipo = self._tipo_ast(s.attrs.get('tipo')) if s.attrs.get('tipo') else self.tip(v)
                self._nueva_celda(nombre, tipo, v)
                return
            if valor.kind == 'structlit':
                tipo = self._tipo_structlit(valor)
                slot = self._reserva_slot_visible(nombre)
                self.emite('slot %s %%%s' % (tipo, slot))
                self._emite_campos_struct(slot, valor.attrs['campos'], tipo)
                self.slots.append(slot)
                self.tipos_slot[slot] = tipo
                self.renombres[nombre] = slot
                return
            if valor.kind == 'arraylit':
                self._inicializa_array(nombre, valor.attrs['items'], visible=True)
                return
            v = self.baja_expr(valor)
            tipo = self._tipo_ast(s.attrs.get('tipo')) if s.attrs.get('tipo') else self.tip(v)
            slot = self._declara_slot_visible(nombre, tipo)
            self.emite('slot %s %%%s' % (tipo, slot))
            self.emite('store %%%s, %s' % (slot, v))
            if tipo == 'fn':
                self._declara_firma_fn(slot, s.attrs.get('firma_fn'))
        elif k == 'assign':
            target = s.attrs['target']
            op = s.attrs['op']
            if s.attrs.get('rebind_ref') or target.attrs.get('rebind_ref'):
                nombre_rb = target.attrs.get('nombre')
                st = self.ref_rebind.get(nombre_rb)
                if st is not None and st.get('snapshot_slot') is None:
                    orig = st['orig_slot']
                    tipo = self.tipos_slot.get(orig, 'i32')
                    snap = self._crea_slot_oculto(tipo, 'rbsnap')
                    v_orig = self.temp()
                    self.emite('%s = load %%%s' % (v_orig, orig))
                    self.tipos[v_orig] = tipo
                    self.emite('store %%%s, %s' % (snap, v_orig))
                    st['snapshot_slot'] = snap
                return
            if target.kind == 'id' and target.attrs.get('nombre') in self.refs_proy:
                nombre_r = target.attrs['nombre']
                if op != '=':
                    actual = self._lee_ref_proy(nombre_r)
                    tipo = self.tip(actual)
                    v = self.baja_expr(s.attrs['valor'])
                    nuevo = self.temp()
                    if tipo in ('f32', 'f64'):
                        pref = 'f' if tipo == 'f32' else 'd'
                        opmap = {'+=': 'add', '-=': 'sub', '*=': 'mul', '/=': 'div'}
                        self.emite('%s = %s%s %s, %s' % (nuevo, pref, opmap[op], actual, v))
                    else:
                        sym = {'+=': '+', '-=': '-', '*=': '*', '/=': '/', '%=': '%'}[op]
                        self.emite('%s = %s %s, %s' % (nuevo, sym, actual, v))
                    self.tipos[nuevo] = tipo
                    v = nuevo
                else:
                    v = self.baja_expr(s.attrs['valor'])
                self._escribe_ref_proy(nombre_r, v)
                return
            if target.kind == 'id' and target.attrs.get('ref_campo'):
                _rz, _cp = target.attrs['ref_campo']
                _sz = self._slot_visible(self.renombres.get(_rz, _rz))
                _tc = self._tipo_ast(target.attrs.get('ref_campo_tipo') or 'i32')
                _cur = None
                if op != '=':
                    _cur = self.temp()
                    self.emite('%s = getfield %%%s, %s' % (_cur, _sz, _cp))
                    self.tipos[_cur] = _tc
                _v = self.baja_expr(s.attrs['valor'])
                if op != '=':
                    _opm = {'+=': '+', '-=': '-', '*=': '*', '/=': '/'}
                    _nuevo = self.temp()
                    self.emite('%s = %s %s, %s' % (_nuevo, _opm[op], _cur, _v))
                    self.tipos[_nuevo] = _tc
                    _v = _nuevo
                self.emite('setfield %%%s, %s, %s' % (_sz, _cp, _v))
                return
            if target.kind == 'id':
                nombre_t = self._nombre_id(target)
                destino = self._slot_visible(nombre_t)
                celda = self.celdas.get(destino)
                ptr_raiz = None
                if destino in self.refs_indirect:
                    ptr_raiz = self._carga_ptr_indirect(destino)
                elif celda is None and not self.busca_slot(destino):
                    cap_t = self.capturas.get(nombre_t)
                    if cap_t is not None and cap_t[3]:
                        ptr_raiz = self._ptr_captura(nombre_t, target.span)
                v = self.baja_expr(s.attrs['valor'])
                if op != '=':
                    actual = self.baja_expr(target)
                    tipo = self.tip(actual)
                    nuevo = self.temp()
                    if tipo in ('f32', 'f64'):
                        pref = 'f' if tipo == 'f32' else 'd'
                        opmap = {'+=': 'add', '-=': 'sub', '*=': 'mul', '/=': 'div'}
                        self.emite('%s = %s%s %s, %s' % (nuevo, pref, opmap[op], actual, v))
                        self.tipos[nuevo] = tipo
                    else:
                        sym = {'+=': '+', '-=': '-', '*=': '*', '/=': '/', '%=': '%'}[op]
                        self.emite('%s = %s %s, %s' % (nuevo, sym, actual, v))
                        self.tipos[nuevo] = 'i32'
                    v = nuevo
                if celda is not None:
                    self.emite('deref_store %s, %s' % (celda[0], v))
                elif ptr_raiz is not None:
                    self.emite('deref_store %s, %s' % (ptr_raiz, v))
                else:
                    if (op == '=' and self.tipos_slot.get(destino) == 'fn'
                            and s.attrs['valor'].kind == 'lambda'):
                        self._cl_anota_sobrescritura('var', destino, None, None,
                                                     v, s.attrs['valor'])
                    self.emite('store %%%s, %s' % (destino, v))
            elif target.kind == 'index' and target.attrs.get('builtin_index_vec'):
                tb = target.attrs['builtin_index_vec']
                elem = tb[2][0]
                sfx = ELEM_SFX[elem]
                p = self._extrae_ptr_struct(target.attrs['base'])
                idx = self.baja_expr(target.attrs['indice'])
                v = self.baja_expr(s.attrs['valor'])
                if op != '=':
                    actual = self._llama_rt('__rt_vec_get_' + sfx, [p, idx], elem)
                    nuevo = self.temp()
                    sym = op[0]
                    if elem == 'f64':
                        opmap = {'+': 'add', '-': 'sub', '*': 'mul', '/': 'div'}
                        self.emite('%s = d%s %s, %s' % (nuevo, opmap[sym], actual, v))
                        self.tipos[nuevo] = 'f64'
                    else:
                        sym2 = {'+': '+', '-': '-', '*': '*', '/': '/', '%': '%'}[sym]
                        self.emite('%s = %s %s, %s' % (nuevo, sym2, actual, v))
                        self.tipos[nuevo] = 'i32'
                    v = nuevo
                self._llama_rt('__rt_vec_set_' + sfx, [p, idx, v], 'void')
            else:
                root_slot, pasos = self._pasos_lvalue(target)
                ptr_raiz, tipo_raiz = self._raiz_ref_lvalue(root_slot, target.span)
                if ptr_raiz is not None:
                    pasos_info = self._tipos_lvalue(root_slot, pasos, tipo_raiz)
                    ptr, tipo = self._ptr_lvalue_celda(ptr_raiz, tipo_raiz, pasos_info)
                    v = self.baja_expr(s.attrs['valor'])
                    if op != '=':
                        actual = self.temp()
                        self.emite('%s = deref %s' % (actual, ptr))
                        self.tipos[actual] = tipo
                        nuevo = self.temp()
                        if tipo in ('f32', 'f64'):
                            pref = 'f' if tipo == 'f32' else 'd'
                            opmap = {'+=': 'add', '-=': 'sub', '*=': 'mul', '/=': 'div'}
                            self.emite('%s = %s%s %s, %s' % (nuevo, pref, opmap[op], actual, v))
                            self.tipos[nuevo] = tipo
                        else:
                            sym = {'+=': '+', '-=': '-', '*=': '*', '/=': '/', '%=': '%'}[op]
                            self.emite('%s = %s %s, %s' % (nuevo, sym, actual, v))
                            self.tipos[nuevo] = 'i32'
                        v = nuevo
                    self.emite('deref_store %s, %s' % (ptr, v))
                else:
                    pasos_info = self._tipos_lvalue(root_slot, pasos)
                    if pasos_info and isinstance(pasos_info[-1][2], str) and pasos_info[-1][2].startswith('ref__'):
                        self._escribe_campo_ref(root_slot, pasos_info, op, s.attrs['valor'])
                        return
                    v = self.baja_expr(s.attrs['valor'])
                    if op != '=':
                        actual = self._lee_lvalue(root_slot, pasos_info)
                        tipo = self.tip(actual)
                        nuevo = self.temp()
                        if tipo in ('f32', 'f64'):
                            pref = 'f' if tipo == 'f32' else 'd'
                            opmap = {'+=': 'add', '-=': 'sub', '*=': 'mul', '/=': 'div'}
                            self.emite('%s = %s%s %s, %s' % (nuevo, pref, opmap[op], actual, v))
                            self.tipos[nuevo] = tipo
                        else:
                            sym = {'+=': '+', '-=': '-', '*=': '*', '/=': '/', '%=': '%'}[op]
                            self.emite('%s = %s %s, %s' % (nuevo, sym, actual, v))
                            self.tipos[nuevo] = 'i32'
                        v = nuevo
                    if (op == '=' and target.kind == 'index'
                            and len(pasos_info) == 1
                            and pasos_info[0][0] == 'index'
                            and pasos_info[0][2] == 'fn'
                            and target.attrs['indice'].kind == 'num'
                            and s.attrs['valor'].kind == 'lambda'):
                        self._cl_anota_sobrescritura(
                            'index', root_slot, pasos_info[0][1],
                            target.attrs['indice'].attrs['valor'], v,
                            s.attrs['valor'])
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
                self._emite_liberacion(self.mem_pila[self.pila_bucles[-1][2]:])
                self.emite('jump ' + self.pila_bucles[-1][0])
        elif k == 'continue':
            if self.pila_bucles:
                self._emite_liberacion(self.mem_pila[self.pila_bucles[-1][2]:])
                self.emite('jump ' + self.pila_bucles[-1][1])
        elif k == 'while':
            l_ini = self.etiqueta()
            l_fin = self.etiqueta()
            self.pila_bucles.append((l_fin, l_ini, len(self.mem_pila)))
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
            previos = dict(self.renombres)
            slot_var = self._declara_slot_visible(var, 'i32')
            self.emite('slot i32 %%%s' % slot_var)
            self.emite('store %%%s, %s' % (slot_var, ini))
            l_ini = self.etiqueta()
            l_fin = self.etiqueta()
            l_inc = self.etiqueta()
            self.pila_bucles.append((l_fin, l_inc, len(self.mem_pila)))
            self.lineas.append(l_ini + ':')
            actual = self.temp()
            self.emite('%s = load %%%s' % (actual, slot_var))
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
            self.emite('store %%%s, %s' % (slot_var, sig))
            self.emite('jump ' + l_ini)
            self.lineas.append(l_fin + ':')
            self.pila_bucles.pop()
            self.renombres = previos
        elif k == 'return':
            if s.attrs['valor'] is not None:
                if self.fn_ref_meta is not None and self.fn_ref_meta.get('ret_ref'):
                    v = self._baja_expr_ref(s.attrs['valor'])
                else:
                    v = self.baja_expr(s.attrs['valor'])
            else:
                v = None
            self._emite_liberacion(self.mem_pila)
            self._emite_ret(v)
        elif k == 'gpu':
            # rt { ... } valido se baja como bloque de host; gpu(cuda/tensor)
            # y rt simbolico se bajan a una instruccion descriptora GPU.
            if s.attrs.get('unidad') == 'rt' and s.attrs.get('rt_valido'):
                self.baja_bloque(s.attrs['cuerpo'])
                return
            from gen_gpu_ir import describe_gpu_block, ErrorGpuIR, linea_ir_gpu
            desc = s.attrs.get('gpu_desc')
            if desc is None:
                try:
                    desc = describe_gpu_block(s)
                except ErrorGpuIR as e:
                    raise NotImplementedError(e.mensaje)
            linea = linea_ir_gpu(desc)
            if linea:
                self.emite(linea)
            return
        else:
            self.emite('# (no bajado: %s)' % k)

    def _liga_let_patron(self, pat, valor, tipo_ir, firmas):
        """Baja un `let (a, b) = t`: slot oculto para el patron y visibles
        para cada binding, extrayendo campos con getfield."""
        if pat is None:
            return
        if isinstance(pat, str):
            if pat in ('_', '..'):
                return
            slot = self._declara_slot_visible(pat, tipo_ir)
            self.emite('slot %s %%%s' % (tipo_ir, slot))
            self.emite('store %%%s, %s' % (slot, valor))
            if tipo_ir == 'fn':
                firma = firmas.get(pat)
                if firma is not None:
                    self._declara_firma_fn(slot, firma)
            return
        if not isinstance(pat, (tuple, list)) or not pat:
            return
        if pat[0] == 'tuplepat':
            campos = [('_%d' % i, sub)
                      for i, sub in enumerate(pat[1] or [])
                      if sub is not None and nombres_patron(sub)]
        elif pat[0] == 'structpat':
            campos = [(cn, sub) for cn, sub in pat[2] or []
                      if cn != '..' and sub is not None and nombres_patron(sub)]
        else:
            return
        if not campos:
            return
        fmap = self.structs.get(tipo_ir, {})
        base_slot = self._crea_slot_oculto(tipo_ir, 'lt')
        self.emite('store %%%s, %s' % (base_slot, valor))
        for cn, sub in campos:
            ft = fmap.get(cn, 'i32')
            pv = self.temp()
            self.emite('%s = getfield %%%s, %s' % (pv, base_slot, cn))
            self.tipos[pv] = ft
            self._liga_let_patron(sub, pv, ft, firmas)

    def _liga_patron_valor(self, valor, interior_ir, pat, l_fallo=None):
        if pat is None or pat == ('..', None):
            return
        slot = self._crea_slot_oculto(interior_ir, 'bp')
        self.emite('store %%%s, %s' % (slot, valor))
        self._liga_patron_slot(pat, slot, interior_ir, l_fallo)

    def _liga_patron_variante_enum(self, pat, slot, tipo_ir, l_fallo):
        _, _p_enum, p_var, p_forma, binds = pat
        info = self.enums.get(tipo_ir)
        if info is None:
            raise ValueError('patron de variante sobre tipo IR sin enum: %s' % tipo_ir)
        if l_fallo is None:
            raise ValueError('patron de variante sin etiqueta de fallo')
        vinfo = info['variantes'][p_var]
        tagv = self.temp()
        self.emite('%s = getfield %%%s, tag' % (tagv, slot))
        self.tipos[tagv] = 'i32'
        cond = self.temp()
        self.emite('%s = == %s, %d' % (cond, tagv, vinfo['tag']))
        self.tipos[cond] = 'bool'
        self.emite('brfalse %s, %s' % (cond, l_fallo))
        campos_meta = vinfo['campos']
        if p_forma == 'tupla':
            for (_, fname, ir_ct), sub in zip(campos_meta, list(binds or [])):
                if sub is None or sub == ('..', None):
                    continue
                self._liga_var_patron(slot, fname, ir_ct, sub, l_fallo)
        elif p_forma == 'struct':
            fmap = {cn: (fname, ir_ct) for cn, fname, ir_ct in campos_meta}
            for cn, sub in list(binds or []):
                if cn == '..' or sub is None:
                    continue
                fname, ir_ct = fmap[cn]
                self._liga_var_patron(slot, fname, ir_ct, sub, l_fallo)

    def _liga_patron_variante_builtin(self, pat, slot, tipo_ir, l_fallo):
        variante, sub = pat
        if l_fallo is None:
            raise ValueError('patron de variante sin etiqueta de fallo')
        tag_esp = 1 if variante in ('Some', 'Ok') else 0
        tagv = self.temp()
        self.emite('%s = getfield %%%s, tag' % (tagv, slot))
        self.tipos[tagv] = 'i32'
        cond = self.temp()
        self.emite('%s = == %s, %d' % (cond, tagv, tag_esp))
        self.tipos[cond] = 'bool'
        self.emite('brfalse %s, %s' % (cond, l_fallo))
        if sub is not None:
            campo = 'valor' if variante in ('Some', 'Ok') else 'error'
            ft = self.structs.get(tipo_ir, {}).get(campo, 'i32')
            self._liga_var_patron(slot, campo, ft, sub, l_fallo)

    def _liga_patron_slot(self, pat, slot, tipo_ir, l_fallo=None):
        if pat is None:
            return
        if isinstance(pat, str):
            self.renombres[pat] = slot
            if tipo_ir == 'fn' and pat in self.firmas_patron:
                self._declara_firma_fn(slot, self.firmas_patron[pat])
            return
        if not isinstance(pat, (tuple, list)) or not pat:
            return
        if pat[0] == '..':
            return
        fmap = self.structs.get(tipo_ir, {})
        if pat[0] == 'tuplepat':
            _, binds, _extends = pat
            for i, sub in enumerate(binds or []):
                if sub is None:
                    continue
                cn = '_%d' % i
                ft = fmap.get(cn, 'i32')
                pv = self.temp()
                self.emite('%s = getfield %%%s, %s' % (pv, slot, cn))
                self.tipos[pv] = ft
                self._liga_patron_valor(pv, ft, sub, l_fallo)
            return
        if pat[0] == 'structpat':
            _, _p_nombre, binds, _extends = pat
            for cn, sub in binds or []:
                if cn == '..' or sub is None:
                    continue
                ft = fmap.get(cn, 'i32')
                pv = self.temp()
                self.emite('%s = getfield %%%s, %s' % (pv, slot, cn))
                self.tipos[pv] = ft
                self._liga_patron_valor(pv, ft, sub, l_fallo)
            return
        if pat[0] == 'enum':
            self._liga_patron_variante_enum(pat, slot, tipo_ir, l_fallo)
            return
        if (len(pat) == 2 and isinstance(pat[0], str)
                and pat[0] in ('Some', 'None', 'Ok', 'Err')):
            self._liga_patron_variante_builtin(pat, slot, tipo_ir, l_fallo)

    def _liga_var_patron(self, slot_m, campo, interior_ir, pat, l_fallo=None):
        if pat is None or pat == ('..', None):
            return
        pv = self.temp()
        self.emite('%s = getfield %%%s, %s' % (pv, slot_m, campo))
        self.tipos[pv] = interior_ir
        self._liga_patron_valor(pv, interior_ir, pat, l_fallo)

    def _inicia_match_etiqueta(self, s):
        self.firmas_patron = s.attrs.get('firmas_patron', {})
        tv = normaliza_tipo(s.attrs['tipo_valor'])
        tipo_ir = self._tipo_ast(tv)
        t = self.baja_expr(s.attrs['valor'])
        slot_m = self._crea_slot_oculto(tipo_ir, 'm')
        self.emite('store %%%s, %s' % (slot_m, t))
        tag = self.temp()
        self.emite('%s = getfield %%%s, tag' % (tag, slot_m))
        self.tipos[tag] = 'i32'
        return tv, tipo_ir, slot_m, tag

    def _baja_brazo_comodin(self, patron, cuerpo, l_fin):
        if patron != '_':
            return False
        self.baja_cuerpo(cuerpo)
        self.emite('jump ' + l_fin)
        return True

    def _baja_match_enum(self, s):
        _tv, tipo_ir, slot_m, tag = self._inicia_match_etiqueta(s)
        info = self.enums[tipo_ir]
        l_fin = self.etiqueta()
        for patron, cuerpo in s.attrs['brazos']:
            if self._baja_brazo_comodin(patron, cuerpo, l_fin):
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
                for (_, fname, ir_ct), sub in zip(campos_meta, list(p_binds or [])):
                    if sub is None or sub == ('..', None):
                        continue
                    self._liga_var_patron(slot_m, fname, ir_ct, sub, l_sig)
            elif p_forma == 'struct':
                fmap = {cn: (fname, ir_ct) for cn, fname, ir_ct in campos_meta}
                for cn, sub in list(p_binds or []):
                    if cn == '..' or sub is None:
                        continue
                    fname, ir_ct = fmap[cn]
                    self._liga_var_patron(slot_m, fname, ir_ct, sub, l_sig)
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
        self.firmas_patron = s.attrs.get('firmas_patron', {})
        tv = normaliza_tipo(s.attrs.get('tipo_valor'))
        tipo_ir = self._tipo_ast(tv)
        t = self.baja_expr(s.attrs['valor'])
        slot_m = self._crea_slot_oculto(tipo_ir, 'm')
        self.emite('store %%%s, %s' % (slot_m, t))
        l_fin = self.etiqueta()
        for patron, cuerpo in s.attrs['brazos']:
            if self._baja_brazo_comodin(patron, cuerpo, l_fin):
                break
            l_sig = self.etiqueta()
            previos = dict(self.renombres)
            self._liga_patron_slot(patron, slot_m, tipo_ir, l_sig)
            self.baja_cuerpo(cuerpo)
            self.renombres = previos
            self.emite('jump ' + l_fin)
            self.lineas.append(l_sig + ':')
        self.lineas.append(l_fin + ':')

    def _baja_match_variante(self, s):
        tv, _tipo_ir, slot_m, tag = self._inicia_match_etiqueta(s)
        l_fin = self.etiqueta()
        for patron, cuerpo in s.attrs['brazos']:
            if self._baja_brazo_comodin(patron, cuerpo, l_fin):
                break
            variante, sub = patron
            tag_esperado = 1 if variante in ('Some', 'Ok') else 0
            c = self.temp()
            self.emite('%s = == %s, %d' % (c, tag, tag_esperado))
            self.tipos[c] = 'bool'
            l_sig = self.etiqueta()
            self.emite('brfalse %s, %s' % (c, l_sig))
            previos = dict(self.renombres)
            if sub is not None:
                campo = 'valor' if variante in ('Some', 'Ok') else 'error'
                interior = tv[1] if variante in ('Some', 'Ok') else tv[2]
                self._liga_var_patron(slot_m, campo, self._tipo_ast(interior), sub, l_sig)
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

    # ------------------------------------------------------ stdlib integrada
    def _extrae_ptr_struct(self, expr):
        v = self.baja_expr(expr)
        tipo = self.tip(v)
        slot = self._crea_slot_oculto(tipo, 'sp')
        self.emite('store %%%s, %s' % (slot, v))
        t = self.temp()
        self.emite('%s = getfield %%%s, _ptr' % (t, slot))
        self.tipos[t] = 'str'
        return t

    def _llama_rt(self, nombre, args, ret_tipo=None):
        if ret_tipo in (None, 'void'):
            self.emite('call %s(%s)' % (nombre, ', '.join(args)))
            return ''
        t = self.temp()
        self.emite('%s = call %s(%s)' % (t, nombre, ', '.join(args)))
        self.tipos[t] = ret_tipo
        return t

    def _baja_ctor_stdlib(self, n):
        info = n.attrs['builtin_ctor']
        tipo = n.attrs['tipo_ret']
        tipo_ir = self._tipo_ast(tipo)
        args = [self.baja_expr(a) for a in n.attrs['args']]
        if info['kind'] == 'buf':
            if info['metodo'] == 'nuevo':
                p = self._llama_rt('__rt_buf_nuevo', [], 'str')
            else:
                p = self._llama_rt('__rt_buf_desde', [args[0]], 'str')
        elif info['kind'] == 'canal':
            p = self._llama_rt('__rt_canal_nuevo', [], 'str')
        elif info['kind'] == 'atomico':
            p = self._llama_rt('__rt_atomico_nuevo_i32', [args[0]], 'str')
        elif info['kind'] == 'mutex':
            p = self._llama_rt('__rt_mutex_nuevo_i32', [args[0]], 'str')
        elif info['kind'] == 'mapa':
            p = self._llama_rt('__rt_mapa_nuevo', [], 'str')
        else:
            p = self._llama_rt('__rt_vec_nuevo', [], 'str')
        slot = self._crea_slot_oculto(tipo_ir, 'ctor')
        self.emite('setfield %%%s, _ptr, %s' % (slot, p))
        t = self.temp()
        self.emite('%s = load %%%s' % (t, slot))
        self.tipos[t] = tipo_ir
        return t

    def _baja_metodo_buf(self, n, fn, nombre_completo):
        if nombre_completo.startswith('String_'):
            alias = nombre_completo[len('String_'):]
        else:
            alias = nombre_completo[len('Buffer_'):]
        canon = BUF_METODOS.get(alias, (alias,))[0]
        p = self._extrae_ptr_struct(fn.attrs['base'])
        args = [self.baja_expr(a) for a in n.attrs['args']]
        ret = n.attrs.get('tipo_ret') or 'void'
        rts = {
            'push_str': '__rt_buf_push_str',
            'push': '__rt_buf_push_char',
            'len': '__rt_buf_len',
            'clear': '__rt_buf_limpiar',
            'set_str': '__rt_buf_pon',
            'to_str': '__rt_buf_a_str',
            'contains': '__rt_buf_contiene',
            'equals': '__rt_buf_igual',
            'is_empty': '__rt_buf_vacio',
            'char_at': '__rt_buf_char_en',
            'starts_with': '__rt_buf_empieza',
            'ends_with': '__rt_buf_termina',
            'index_of': '__rt_buf_indice',
            'replace': '__rt_buf_reemplaza',
            'to_upper': '__rt_buf_mayus',
            'to_lower': '__rt_buf_minus',
            'substr': '__rt_buf_substr',
            'trim': '__rt_buf_trim',
            'clone': '__rt_buf_clone',
            'free': '__rt_buf_libre',
        }
        rt = rts.get(canon)
        if rt is None:
            raise NotImplementedError('metodo String/Buffer no soportado: ' + canon)
        if canon == 'clone':
            pv = self._llama_rt(rt, [p] + args, 'str')
            tipo_ir = self._tipo_ast(ret)
            slot = self._crea_slot_oculto(tipo_ir, 'cl')
            self.emite('setfield %%%s, _ptr, %s' % (slot, pv))
            t2 = self.temp()
            self.emite('%s = load %%%s' % (t2, slot))
            self.tipos[t2] = tipo_ir
            return t2
        return self._llama_rt(rt, [p] + args, None if ret == 'void' else ret)

    def _baja_metodo_vec(self, n, fn, info):
        p = self._extrae_ptr_struct(fn.attrs['base'])
        args = [self.baja_expr(a) for a in n.attrs['args']]
        elem = info['elem']
        sfx = ELEM_SFX.get(elem, 'i32')
        canon = info['metodo']
        if canon == 'push':
            self._llama_rt('__rt_vec_push_' + sfx, [p, args[0]], 'void')
            return ''
        if canon == 'pop':
            return self._llama_rt('__rt_vec_pop_' + sfx, [p], elem)
        if canon == 'get':
            return self._llama_rt('__rt_vec_get_' + sfx, [p, args[0]], elem)
        if canon == 'set':
            self._llama_rt('__rt_vec_set_' + sfx, [p, args[0], args[1]], 'void')
            return ''
        if canon == 'len':
            return self._llama_rt('__rt_vec_len', [p], 'i32')
        if canon == 'clear':
            self._llama_rt('__rt_vec_limpiar', [p], 'void')
            return ''
        if canon == 'is_empty':
            l = self._llama_rt('__rt_vec_len', [p], 'i32')
            z = self.temp()
            self.emite('%s = const 0' % z)
            self.tipos[z] = 'i32'
            b = self.temp()
            self.emite('%s = == %s, %s' % (b, l, z))
            self.tipos[b] = 'bool'
            return b
        if canon == 'contains':
            return self._llama_rt('__rt_vec_contiene_' + sfx, [p, args[0]], 'bool')
        if canon == 'reverse':
            self._llama_rt('__rt_vec_rev', [p], 'void')
            return ''
        if canon == 'first':
            _z = self.temp()
            self.emite('%s = const 0' % _z)
            self.tipos[_z] = 'i32'
            return self._llama_rt('__rt_vec_get_' + sfx, [p, _z], elem)
        if canon == 'last':
            _l = self._llama_rt('__rt_vec_len', [p], 'i32')
            _uno = self.temp()
            self.emite('%s = const 1' % _uno)
            self.tipos[_uno] = 'i32'
            _ix = self.temp()
            self.emite('%s = - %s, %s' % (_ix, _l, _uno))
            self.tipos[_ix] = 'i32'
            return self._llama_rt('__rt_vec_get_' + sfx, [p, _ix], elem)
        if canon == 'join':
            return self._llama_rt('__rt_vec_join_str', [p, args[0]], 'str')
        if canon == 'sort':
            self._llama_rt('__rt_vec_sort_' + sfx, [p], 'void')
            return ''
        if canon == 'sort_by':
            return self._baja_vec_sort_by(p, args[0], elem)
        if canon in ('map', 'filter', 'sum', 'any', 'all', 'count'):
            return self._baja_vec_iter(p, args[0] if args else None, elem, canon,
                                       info.get('elem_out'))
        if canon == 'retain':
            return self._baja_vec_retain(p, args[0], elem)
        if canon == 'index_of':
            return self._baja_vec_index_of(p, args[0], elem)
        if canon == 'insert':
            self._llama_rt('__rt_vec_insert_' + sfx, [p, args[0], args[1]], 'void')
            return ''
        if canon == 'remove':
            return self._llama_rt('__rt_vec_remove_' + sfx, [p, args[0]], elem)
        if canon == 'extend':
            otro = self._extrae_ptr_struct(n.attrs['args'][0])
            self._llama_rt('__rt_vec_extend', [p, otro], 'void')
            return ''
        if canon == 'clone':
            pv = self._llama_rt('__rt_vec_clone', [p], 'str')
            tipo_ir = self._tipo_ast(n.attrs['tipo_ret'])
            slot = self._crea_slot_oculto(tipo_ir, 'cl')
            self.emite('setfield %%%s, _ptr, %s' % (slot, pv))
            t2 = self.temp()
            self.emite('%s = load %%%s' % (t2, slot))
            self.tipos[t2] = tipo_ir
            return t2
        if canon == 'free':
            self._llama_rt('__rt_vec_libre', [p], 'void')
            return ''
        raise NotImplementedError('metodo Vec no soportado: ' + canon)

    def _baja_vec_sort_by(self, p, comp, elem):
        """Insercion estable por comparador, bajada a IR comun (funciona con closures)."""
        self.tipos[comp] = 'fn'
        self._declara_firma_fn(comp.lstrip('%'), ('i32', (elem, elem)))
        sfx = ELEM_SFX.get(elem, 'i32')

        def k(n):
            t = self.temp()
            self.emite('%s = const %d' % (t, n))
            self.tipos[t] = 'i32'
            return t

        def bip(op, a, b):
            t = self.temp()
            self.emite('%s = %s %s, %s' % (t, op, a, b))
            self.tipos[t] = 'bool' if op in ('==', '!=', '<', '>', '<=', '>=') else 'i32'
            return t

        def ld(slot, tipo):
            t = self.temp()
            self.emite('%s = load %%%s' % (t, slot))
            self.tipos[t] = tipo
            return t

        len_slot = self._crea_slot_oculto('i32', 'sblen')
        i_slot = self._crea_slot_oculto('i32', 'sbi')
        j_slot = self._crea_slot_oculto('i32', 'sbj')
        cur_slot = self._crea_slot_oculto(elem, 'sbcur')

        v_len = self._llama_rt('__rt_vec_len', [p], 'i32')
        self.emite('store %%%s, %s' % (len_slot, v_len))
        self.emite('store %%%s, %s' % (i_slot, k(1)))

        l_outer = self.etiqueta()
        l_outer_fin = self.etiqueta()
        l_inner = self.etiqueta()
        l_inner_fin = self.etiqueta()

        self.lineas.append(l_outer + ':')
        cond_i = bip('<', ld(i_slot, 'i32'), ld(len_slot, 'i32'))
        self.emite('brfalse %s, %s' % (cond_i, l_outer_fin))

        cur = self._llama_rt('__rt_vec_get_' + sfx, [p, ld(i_slot, 'i32')], elem)
        self.emite('store %%%s, %s' % (cur_slot, cur))
        self.emite('store %%%s, %s' % (j_slot, bip('-', ld(i_slot, 'i32'), k(1))))

        self.lineas.append(l_inner + ':')
        cond_j = bip('>=', ld(j_slot, 'i32'), k(0))
        self.emite('brfalse %s, %s' % (cond_j, l_inner_fin))

        t_j = ld(j_slot, 'i32')
        aj = self._llama_rt('__rt_vec_get_' + sfx, [p, t_j], elem)
        cur_v = ld(cur_slot, elem)
        t_cmp = self.temp()
        self.emite('%s = call %s(%s, %s)' % (t_cmp, comp, aj, cur_v))
        self.tipos[t_cmp] = 'i32'
        cond_cmp = bip('>', t_cmp, k(0))
        self.emite('brfalse %s, %s' % (cond_cmp, l_inner_fin))

        self._llama_rt('__rt_vec_set_' + sfx,
                       [p, bip('+', ld(j_slot, 'i32'), k(1)), aj], 'void')
        self.emite('store %%%s, %s' % (j_slot, bip('-', ld(j_slot, 'i32'), k(1))))
        self.emite('jump ' + l_inner)
        self.lineas.append(l_inner_fin + ':')

        self._llama_rt('__rt_vec_set_' + sfx,
                       [p, bip('+', ld(j_slot, 'i32'), k(1)), ld(cur_slot, elem)], 'void')
        self.emite('store %%%s, %s' % (i_slot, bip('+', ld(i_slot, 'i32'), k(1))))
        self.emite('jump ' + l_outer)
        self.lineas.append(l_outer_fin + ':')
        return ''

    def _baja_vec_iter(self, p, comp, elem, canon, elem_out):
        """Iteradores de Vec bajados a IR comun: map/filter/sum/any/all."""
        if comp is not None:
            self.tipos[comp] = 'fn'
            ret_sig = elem_out if canon == 'map' else 'bool'
            self._declara_firma_fn(comp.lstrip('%'), (ret_sig, (elem,)))
        sfx = ELEM_SFX.get(elem, 'i32')

        def k(n):
            t = self.temp()
            self.emite('%s = const %d' % (t, n))
            self.tipos[t] = 'i32'
            return t

        def boolk(n):
            t = self.temp()
            self.emite('%s = boolconst %d' % (t, n))
            self.tipos[t] = 'bool'
            return t

        def bip(op, a, b, tipo='i32'):
            t = self.temp()
            self.emite('%s = %s %s, %s' % (t, op, a, b))
            self.tipos[t] = 'bool' if op.startswith(('==', '!=', '<', '>', '<=', '>=')) or op.endswith('cmp_gt') else tipo
            return t

        def ld(slot, tipo):
            t = self.temp()
            self.emite('%s = load %%%s' % (t, slot))
            self.tipos[t] = tipo
            return t

        len_slot = self._crea_slot_oculto('i32', 'itlen')
        i_slot = self._crea_slot_oculto('i32', 'iti')

        out_slot = None
        p_out = None
        out_sfx = None
        if canon in ('map', 'filter'):
            out_elem = elem_out if canon == 'map' else elem
            out_sfx = ELEM_SFX.get(out_elem, 'i32')
            out_tipo = self._tipo_ast(('struct', 'Vec', (out_elem,)))
            out_slot = self._crea_slot_oculto(out_tipo, 'itout')
            pv = self._llama_rt('__rt_vec_nuevo', [], 'str')
            self.emite('setfield %%%s, _ptr, %s' % (out_slot, pv))
            slot_sp = self._crea_slot_oculto(out_tipo, 'itsp')
            self.emite('store %%%s, %s' % (slot_sp, ld(out_slot, out_tipo)))
            p_out = self.temp()
            self.emite('%s = getfield %%%s, _ptr' % (p_out, slot_sp))
            self.tipos[p_out] = 'str'

        acc_slot = None
        if canon in ('sum', 'count'):
            acc_tipo = elem if canon == 'sum' else 'i32'
            acc_slot = self._crea_slot_oculto(acc_tipo, 'itacc')
            self.emite('store %%%s, %s' % (acc_slot, self._cero(acc_tipo)))

        res_slot = None
        if canon in ('any', 'all'):
            res_slot = self._crea_slot_oculto('bool', 'itres')
            self.emite('store %%%s, %s' % (res_slot, boolk(1 if canon == 'all' else 0)))

        v_len = self._llama_rt('__rt_vec_len', [p], 'i32')
        self.emite('store %%%s, %s' % (len_slot, v_len))
        self.emite('store %%%s, %s' % (i_slot, k(0)))

        l_loop = self.etiqueta()
        l_end = self.etiqueta()
        l_next = self.etiqueta()

        self.lineas.append(l_loop + ':')
        cond_i = bip('<', ld(i_slot, 'i32'), ld(len_slot, 'i32'))
        self.emite('brfalse %s, %s' % (cond_i, l_end))

        t_i = ld(i_slot, 'i32')
        v = self._llama_rt('__rt_vec_get_' + sfx, [p, t_i], elem)

        if canon == 'map':
            r = self.temp()
            self.emite('%s = call %s(%s)' % (r, comp, v))
            self.tipos[r] = elem_out
            self._llama_rt('__rt_vec_push_' + out_sfx, [p_out, r], 'void')
        elif canon == 'filter':
            ok = self.temp()
            self.emite('%s = call %s(%s)' % (ok, comp, v))
            self.tipos[ok] = 'bool'
            self.emite('brfalse %s, %s' % (ok, l_next))
            self._llama_rt('__rt_vec_push_' + out_sfx, [p_out, v], 'void')
        elif canon == 'sum':
            acc = ld(acc_slot, elem)
            if elem == 'f64':
                add_op, add_tipo = 'dadd', 'f64'
            elif elem == 'f32':
                add_op, add_tipo = 'fadd', 'f32'
            else:
                add_op, add_tipo = '+', 'i32'
            nuevo = bip(add_op, acc, v, add_tipo)
            self.emite('store %%%s, %s' % (acc_slot, nuevo))
        elif canon == 'any':
            ok = self.temp()
            self.emite('%s = call %s(%s)' % (ok, comp, v))
            self.tipos[ok] = 'bool'
            self.emite('brfalse %s, %s' % (ok, l_next))
            self.emite('store %%%s, %s' % (res_slot, boolk(1)))
            self.emite('jump ' + l_end)
        elif canon == 'all':
            ok = self.temp()
            self.emite('%s = call %s(%s)' % (ok, comp, v))
            self.tipos[ok] = 'bool'
            l_fail = self.etiqueta()
            self.emite('brfalse %s, %s' % (ok, l_fail))
            self.emite('jump ' + l_next)
            self.lineas.append(l_fail + ':')
            self.emite('store %%%s, %s' % (res_slot, boolk(0)))
            self.emite('jump ' + l_end)
        elif canon == 'count':
            ok = self.temp()
            self.emite('%s = call %s(%s)' % (ok, comp, v))
            self.tipos[ok] = 'bool'
            self.emite('brfalse %s, %s' % (ok, l_next))
            acc = ld(acc_slot, 'i32')
            self.emite('store %%%s, %s' % (acc_slot, bip('+', acc, k(1))))
        self.lineas.append(l_next + ':')
        self.emite('store %%%s, %s' % (i_slot, bip('+', ld(i_slot, 'i32'), k(1))))
        self.emite('jump ' + l_loop)
        self.lineas.append(l_end + ':')

        if canon in ('map', 'filter'):
            return ld(out_slot, self._tipo_ast(('struct', 'Vec', (
                elem_out if canon == 'map' else elem,))))
        if canon == 'sum':
            return ld(acc_slot, elem)
        if canon == 'count':
            return ld(acc_slot, 'i32')
        return ld(res_slot, 'bool')

    def _baja_vec_retain(self, p, comp, elem):
        """Retain in-place: conserva elementos donde predicado devuelve true."""
        self.tipos[comp] = 'fn'
        self._declara_firma_fn(comp.lstrip('%'), ('bool', (elem,)))
        sfx = ELEM_SFX.get(elem, 'i32')
        def k(n):
            t = self.temp(); self.emite('%s = const %d' % (t, n)); self.tipos[t] = 'i32'; return t
        def bip(op, a, b, tipo='i32'):
            t = self.temp(); self.emite('%s = %s %s, %s' % (t, op, a, b)); self.tipos[t] = 'bool' if op[0] in '<>!=' else tipo; return t
        def ld(slot, tipo):
            t = self.temp(); self.emite('%s = load %%%s' % (t, slot)); self.tipos[t] = tipo; return t
        len_slot = self._crea_slot_oculto('i32', 'rtlen')
        i_slot = self._crea_slot_oculto('i32', 'rti')
        w_slot = self._crea_slot_oculto('i32', 'rtw')
        n_slot = self._crea_slot_oculto('i32', 'rtn')
        v_len = self._llama_rt('__rt_vec_len', [p], 'i32')
        self.emite('store %%%s, %s' % (len_slot, v_len))
        self.emite('store %%%s, %s' % (i_slot, k(0)))
        self.emite('store %%%s, %s' % (w_slot, k(0)))
        self.emite('store %%%s, %s' % (n_slot, k(0)))
        l_loop = self.etiqueta(); l_end = self.etiqueta(); l_next = self.etiqueta()
        self.lineas.append(l_loop + ':')
        self.emite('brfalse %s, %s' % (bip('<', ld(i_slot, 'i32'), ld(len_slot, 'i32')), l_end))
        t_i = ld(i_slot, 'i32')
        v = self._llama_rt('__rt_vec_get_' + sfx, [p, t_i], elem)
        ok = self.temp(); self.emite('%s = call %s(%s)' % (ok, comp, v)); self.tipos[ok] = 'bool'
        self.emite('brfalse %s, %s' % (ok, l_next))
        w = ld(w_slot, 'i32')
        self._llama_rt('__rt_vec_set_' + sfx, [p, w, v], 'void')
        self.emite('store %%%s, %s' % (w_slot, bip('+', w, k(1))))
        self.emite('store %%%s, %s' % (n_slot, bip('+', ld(n_slot, 'i32'), k(1))))
        self.lineas.append(l_next + ':')
        self.emite('store %%%s, %s' % (i_slot, bip('+', ld(i_slot, 'i32'), k(1))))
        self.emite('jump ' + l_loop)
        self.lineas.append(l_end + ':')
        l_pop = self.etiqueta(); l_pop_end = self.etiqueta()
        self.lineas.append(l_pop + ':')
        cur_len = self._llama_rt('__rt_vec_len', [p], 'i32')
        self.emite('brfalse %s, %s' % (bip('>', cur_len, ld(n_slot, 'i32')), l_pop_end))
        self._llama_rt('__rt_vec_pop_' + sfx, [p], elem)
        self.emite('jump ' + l_pop)
        self.lineas.append(l_pop_end + ':')
        return ''


    def _baja_vec_index_of(self, p, buscado, elem):
        sfx = ELEM_SFX.get(elem, 'i32')
        def k(n):
            t=self.temp(); self.emite('%s = const %d' % (t,n)); self.tipos[t]='i32'; return t
        def bip(op,a,b,tipo='i32'):
            t=self.temp(); self.emite('%s = %s %s, %s' % (t,op,a,b)); self.tipos[t]='bool' if op in ('==','!=','<','>','<=','>=') else tipo; return t
        def ld(slot,tipo):
            t=self.temp(); self.emite('%s = load %%%s' % (t,slot)); self.tipos[t]=tipo; return t
        len_slot=self._crea_slot_oculto('i32','io_len')
        i_slot=self._crea_slot_oculto('i32','io_i')
        r_slot=self._crea_slot_oculto('i32','io_r')
        self.emite('store %%%s, %s' % (len_slot, self._llama_rt('__rt_vec_len',[p],'i32')))
        self.emite('store %%%s, %s' % (i_slot, k(0)))
        self.emite('store %%%s, %s' % (r_slot, k(-1)))
        l_loop=self.etiqueta(); l_end=self.etiqueta(); l_next=self.etiqueta()
        self.lineas.append(l_loop+':')
        self.emite('brfalse %s, %s' % (bip('<', ld(i_slot,'i32'), ld(len_slot,'i32')), l_end))
        v=self._llama_rt('__rt_vec_get_'+sfx,[p, ld(i_slot,'i32')], elem)
        if elem=='str':
            eq=self.temp(); self.emite('%s = streq %s, %s' % (eq,v,buscado)); self.tipos[eq]='bool'
            self.emite('brfalse %s, %s' % (eq,l_next))
        else:
            self.emite('brfalse %s, %s' % (bip('==', v, buscado), l_next))
        self.emite('store %%%s, %s' % (r_slot, ld(i_slot,'i32')))
        self.emite('jump '+l_end)
        self.lineas.append(l_next+':')
        self.emite('store %%%s, %s' % (i_slot, bip('+', ld(i_slot,'i32'), k(1))))
        self.emite('jump '+l_loop)
        self.lineas.append(l_end+':')
        return ld(r_slot,'i32')
    def _baja_metodo_canal(self, n, fn, info):
        p = self._extrae_ptr_struct(fn.attrs['base'])
        args = [self.baja_expr(a) for a in n.attrs['args']]
        elem = info.get('elem', 'i32')
        sfx = ELEM_SFX.get(elem, 'i32')
        if info.get('metodo') == 'enviar':
            self._llama_rt('__rt_canal_enviar_' + sfx, [p, args[0]], 'void')
            return ''
        return self._llama_rt('__rt_canal_recibir_' + sfx, [p], elem)

    def _baja_metodo_mapa(self, n, fn, info):
        p = self._extrae_ptr_struct(fn.attrs['base'])
        args = [self.baja_expr(a) for a in n.attrs['args']]
        m = info.get('metodo')
        tb = info.get('tipo')
        if tb is not None and len(tb[2]) == 2:
            k_t, v_t = tb[2][0], tb[2][1]
        else:
            k_t, v_t = 'i32', info.get('elem', 'i32')
        suf = '_i32' if (k_t, v_t) == ('i32', 'i32') else '_%s_%s' % (k_t, v_t)
        if m == 'insertar':
            self._llama_rt('__rt_mapa_insertar' + suf, [p, args[0], args[1]], 'void')
            return ''
        if m == 'obtener':
            return self._llama_rt('__rt_mapa_obtener' + suf, [p, args[0]], v_t)
        if m == 'quitar':
            return self._llama_rt('__rt_mapa_quitar' + suf, [p, args[0]], v_t)
        if m == 'contiene':
            return self._llama_rt('__rt_mapa_contiene' + suf, [p, args[0]], 'bool')
        return self._llama_rt('__rt_mapa_len' + suf, [p], 'i32')

    def _baja_metodo_mutex(self, n, fn, info):
        p = self._extrae_ptr_struct(fn.attrs['base'])
        args = [self.baja_expr(a) for a in n.attrs['args']]
        if info.get('metodo') == 'guardar':
            self._llama_rt('__rt_mutex_guardar_i32', [p, args[0]], 'void')
            return ''
        return self._llama_rt('__rt_mutex_cargar_i32', [p], 'i32')

    def _baja_metodo_str(self, n, fn, info):
        base = self.baja_expr(fn.attrs['base'])
        args = [self.baja_expr(a) for a in n.attrs['args']]
        canon = info.get('metodo')
        rts = {'len': '__rt_str_len', 'contains': '__rt_str_contiene',
               'index_of': '__rt_str_indice', 'starts_with': '__rt_str_empieza',
               'ends_with': '__rt_str_termina', 'parse_i32': '__rt_str_parse_i32',
               'parse_f64': '__rt_str_parse_f64', 'char_at': '__rt_str_char_at',
               'split': '__rt_str_split'}
        rt = rts.get(canon)
        if rt is None:
            raise NotImplementedError('metodo str no soportado: ' + str(canon))
        ret = n.attrs.get('tipo_ret') or 'void'
        if ret == 'void':
            return self._llama_rt(rt, [base] + args, None)
        ret_ir = self._tipo_ast(ret)
        if isinstance(ret, tuple):
            pv = self._llama_rt(rt, [base] + args, 'str')
            slot = self._crea_slot_oculto(ret_ir, 'ctor')
            self.emite('setfield %%%s, _ptr, %s' % (slot, pv))
            t2 = self.temp()
            self.emite('%s = load %%%s' % (t2, slot))
            self.tipos[t2] = ret_ir
            return t2
        return self._llama_rt(rt, [base] + args, ret_ir)

    def _baja_metodo_atomico(self, n, fn, info):
        p = self._extrae_ptr_struct(fn.attrs['base'])
        args = [self.baja_expr(a) for a in n.attrs['args']]
        m = info.get('metodo')
        if m == 'cargar':
            return self._llama_rt('__rt_atomico_cargar_i32', [p], 'i32')
        if m in ('cargar_relajado', 'cargar_adquirir'):
            return self._llama_rt('__rt_atomico_%s_i32' % m, [p], 'i32')
        if m == 'sumar':
            self._llama_rt('__rt_atomico_sumar_i32', [p, args[0]], 'void')
            return ''
        self._llama_rt('__rt_atomico_%s_i32' % m, [p, args[0]], 'void')
        return ''

    # ------------------------------------------------------------ expresiones
    def baja_expr(self, n):
        k = n.kind
        if k == 'ref':
            return self.baja_expr(n.attrs['valor'])
        if k == 'ifexpr':
            cond = self.baja_expr(n.attrs['cond'])
            tipo_ir = self._tipo_ast(n.attrs['tipo'])
            self.t += 1
            slot = '__ie%d' % self.t
            self.slots.append(slot)
            self.tipos_slot[slot] = tipo_ir
            self.emite('slot %s %%%s' % (tipo_ir, slot))
            l_no = self.etiqueta()
            l_fin = self.etiqueta()
            self.emite('brfalse %s, %s' % (cond, l_no))
            mem_ini = len(self.mem_registros)
            vs = self.baja_expr(n.attrs['si'])
            self.emite('store %%%s, %s' % (slot, vs))
            self.emite('jump ' + l_fin)
            self.lineas.append(l_no + ':')
            vn = self.baja_expr(n.attrs['no'])
            self.emite('store %%%s, %s' % (slot, vn))
            self.lineas.append(l_fin + ':')
            te = self.temp()
            self.emite('%s = load %%%s' % (te, slot))
            self.tipos[te] = tipo_ir
            recs_rama = [r for r in self.mem_registros[mem_ini:]
                         if r['tipo'] == 'closure']
            if tipo_ir == 'fn' and recs_rama and self.mem_pila:
                for r in recs_rama:
                    r['escapada'] = True
                for v in (vs, vn):
                    rec = self._rec_closure_de(v)
                    if rec is not None:
                        rec['escapada'] = True
                self._registra_mem(te, 'closure')
            return te
        if k == 'spawn':
            llam_sp = n.attrs['expr']
            nom_sp = llam_sp.attrs['fn'].attrs['nombre']
            tf_sp = self.temp()
            self.emite('%s = global %%%s' % (tf_sp, nom_sp))
            self.tipos[tf_sp] = 'fn'
            if llam_sp.attrs['args']:
                varg = self.baja_expr(llam_sp.attrs['args'][0])
                return self._llama_rt('__rt_tarea_lanzar_arg_i32', [tf_sp, varg], 'str')
            return self._llama_rt('__rt_tarea_lanzar_i32', [tf_sp], 'str')
        if k == 'await':
            v_aw = self.baja_expr(n.attrs['expr'])
            return self._llama_rt('__rt_tarea_esperar_i32', [v_aw], 'i32')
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
        if k == 'lambda':
            nombre = n.attrs['nombre']
            capturas = n.attrs.get('capturas') or []
            if not capturas:
                t = self.temp()
                self.emite('%s = global %%%s' % (t, nombre))
                self.tipos[t] = 'fn'
                return t
            env_tipo = n.attrs['env_tipo']
            slot = self._crea_slot_oculto(env_tipo, 'env')
            ptr_caps = []
            for i, cap in enumerate(capturas):
                orig = cap[0]
                por_ref = bool(cap[2]) if len(cap) > 2 else False
                if por_ref:
                    vo = self._ptr_captura(orig, n.span)
                    ptr_caps.append(vo)
                else:
                    vo = self.baja_expr(Nodo('id', span=n.span, nombre=orig))
                self.emite('setfield %%%s, c%d, %s' % (slot, i, vo))
            ev = self.temp()
            self.emite('%s = load %%%s' % (ev, slot))
            self.tipos[ev] = env_tipo
            t = self.temp()
            self.emite('%s = make_closure %%%s, %s' % (t, nombre, ev))
            self.tipos[t] = 'fn'
            rec = self._registra_mem(t, 'closure')
            self.cl_closure_info[t] = {'temp': t, 'rec': rec,
                                       'ptr_caps': ptr_caps}
            return t
        if k == 'id' and n.attrs.get('nombre') in self.refs_proy:
            return self._lee_ref_proy(n.attrs['nombre'])
        if k == 'id' and n.attrs.get('ref_campo'):
            _rz, _cp = n.attrs['ref_campo']
            _sz = self._slot_visible(self.renombres.get(_rz, _rz))
            _t = self.temp()
            self.emite('%s = getfield %%%s, %s' % (_t, _sz, _cp))
            self.tipos[_t] = self._tipo_ast(n.attrs.get('ref_campo_tipo') or 'i32')
            return _t
        if k == 'id':
            nombre = self._nombre_id(n)
            slot = self._slot_visible(nombre)
            if slot in self.refs_indirect:
                ptr = self._carga_ptr_indirect(slot)
                t = self.temp()
                self.emite('%s = deref %s' % (t, ptr))
                self.tipos[t] = self.refs_indirect[slot]['base']
                return t
            celda = self.celdas.get(slot)
            if celda is not None:
                t = self.temp()
                self.emite('%s = deref %s' % (t, celda[0]))
                self.tipos[t] = celda[1]
                return t
            if self.busca_slot(slot):
                t = self.temp()
                self.emite('%s = load %%%s' % (t, slot))
                self.tipos[t] = self.tipos_slot.get(slot, 'i32')
                return t
            if nombre in self.capturas:
                envp, campo, ct, por_ref = self.capturas[nombre]
                t = self.temp()
                self.emite('%s = getfield %%%s, %s' % (t, envp, campo))
                self.tipos[t] = ('ref__' + ct) if por_ref else ct
                if por_ref:
                    d = self.temp()
                    self.emite('%s = deref %s' % (d, t))
                    self.tipos[d] = ct
                    return d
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
            if op == '??':
                t_op = normaliza_tipo(n.attrs['tipo_operando'])
                t_res = normaliza_tipo(n.attrs['tipo'])
                op_ir = self._tipo_ast(t_op)
                res_ir = self._tipo_ast(t_res)
                vop = self.baja_expr(n.attrs['izq'])
                slot_op = self._crea_slot_oculto(op_ir, 'qq')
                self.emite('store %%%s, %s' % (slot_op, vop))
                tag = self.temp()
                self.emite('%s = getfield %%%s, tag' % (tag, slot_op))
                self.tipos[tag] = 'i32'
                bueno = self.temp()
                self.emite('%s = == %s, 1' % (bueno, tag))
                self.tipos[bueno] = 'bool'
                slot_res = self._crea_slot_oculto(res_ir, 'qr')
                l_def = self.etiqueta()
                l_fin = self.etiqueta()
                self.emite('brfalse %s, %s' % (bueno, l_def))
                vv = self.temp()
                self.emite('%s = getfield %%%s, valor' % (vv, slot_op))
                self.tipos[vv] = res_ir
                self.emite('store %%%s, %s' % (slot_res, vv))
                self.emite('jump ' + l_fin)
                self.lineas.append(l_def + ':')
                vd = self.baja_expr(n.attrs['der'])
                self.emite('store %%%s, %s' % (slot_res, vd))
                self.lineas.append(l_fin + ':')
                tt = self.temp()
                self.emite('%s = load %%%s' % (tt, slot_res))
                self.tipos[tt] = res_ir
                return tt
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
            if ta == 'str' and tb == 'str' and op == '+':
                return self._llama_rt('__rt_str_concat', [a, b], 'str')
            if ta == 'str' and tb == 'str' and op in ('==', '!='):
                self.emite('%s = streq %s, %s' % (t, a, b))
                self.tipos[t] = 'bool'
                if op == '!=':
                    u = self.temp()
                    self.emite('%s = !%s' % (u, t))
                    self.tipos[u] = 'bool'
                    return u
                return t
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
            if n.attrs.get('builtin_index_vec'):
                tb = n.attrs['builtin_index_vec']
                elem = tb[2][0]
                sfx = ELEM_SFX.get(elem, 'i32')
                p = self._extrae_ptr_struct(base)
                idx = self.baja_expr(n.attrs['indice'])
                return self._llama_rt('__rt_vec_get_' + sfx, [p, idx], elem)
            idx = self.baja_expr(n.attrs['indice'])
            base_nombre = self._nombre_id(base) if base.kind == 'id' else None
            visible = self._slot_visible(base_nombre) if base.kind == 'id' else None
            base_ref_proy = base.kind == 'id' and base.attrs.get('nombre') in self.refs_proy
            if (base.kind == 'id' and not base_ref_proy and visible not in self.celdas
                    and visible not in self.refs_indirect
                    and not (base_nombre in self.capturas
                             and not self.busca_slot(visible))):
                nombre = visible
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
            base_nombre = self._nombre_id(base) if base.kind == 'id' else None
            visible = self._slot_visible(base_nombre) if base.kind == 'id' else None
            base_ref_proy = base.kind == 'id' and base.attrs.get('nombre') in self.refs_proy
            if (base.kind == 'id' and not base_ref_proy and visible not in self.celdas
                    and visible not in self.refs_indirect
                    and not (base_nombre in self.capturas
                             and not self.busca_slot(visible))):
                nombre = visible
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
            if isinstance(ft, str) and ft.startswith('ref__'):
                d = self.temp()
                self.emite('%s = deref %s' % (d, t))
                self.tipos[d] = ft[5:]
                return d
            return t
        if k == 'tuplelit':
            tipo = self._tipo_ast(normaliza_tipo(n.attrs.get('tipo')))
            slot = self._crea_slot_oculto(tipo, 'tp')
            for i, it in enumerate(n.attrs['items']):
                v = self.baja_expr(it)
                self.emite('setfield %%%s, _%d, %s' % (slot, i, v))
            t = self.temp()
            self.emite('%s = load %%%s' % (t, slot))
            self.tipos[t] = tipo
            return t
        if k == 'structlit':
            tipo = self._tipo_structlit(n)
            slot = self._crea_slot_oculto(tipo, 'st')
            self._emite_campos_struct(slot, n.attrs['campos'], tipo)
            t = self.temp()
            self.emite('%s = load %%%s' % (t, slot))
            self.tipos[t] = tipo
            return t
        if k == 'llamada':
            if n.attrs.get('math_rt'):
                argm = [self.baja_expr(a) for a in n.attrs['args']]
                return self._llama_rt(n.attrs['math_rt'], argm, n.attrs.get('tipo_ret'))
            fn = n.attrs['fn']
            if n.attrs.get('builtin_ctor'):
                return self._baja_ctor_stdlib(n)
            if fn.kind == 'campo' and n.attrs.get('builtin_metodo'):
                info = n.attrs['builtin_metodo']
                if info.get('kind') == 'vec':
                    return self._baja_metodo_vec(n, fn, info)
                if info.get('kind') == 'canal':
                    return self._baja_metodo_canal(n, fn, info)
                if info.get('kind') == 'atomico':
                    return self._baja_metodo_atomico(n, fn, info)
                if info.get('kind') == 'mutex':
                    return self._baja_metodo_mutex(n, fn, info)
                if info.get('kind') == 'mapa':
                    return self._baja_metodo_mapa(n, fn, info)
                if info.get('kind') == 'str':
                    return self._baja_metodo_str(n, fn, info)
            if fn.kind == 'campo' and n.attrs.get('campo_fn'):
                cfn = Nodo('campo', span=fn.span, base=fn.attrs['base'], nombre=fn.attrs['nombre'])
                callee = self.baja_expr(cfn)
                temps = [self.baja_expr(a) for a in n.attrs['args']]
                firma = n.attrs.get('firma_callee')
                if firma is not None:
                    self._declara_firma_fn(callee.lstrip('%'), firma)
                ret = n.attrs['tipo_ret']
                if ret == 'void':
                    self.emite('call %s(%s)' % (callee, ', '.join(temps)))
                    return ''
                t = self.temp()
                self.emite('%s = call %s(%s)' % (t, callee, ', '.join(temps)))
                return self._resultado_llamada(t, ret)
            if fn.kind == 'campo':
                base = fn.attrs['base']
                nombre = fn.attrs['nombre']
                if nombre.startswith('String_') or nombre.startswith('Buffer_'):
                    return self._baja_metodo_buf(n, fn, nombre)
                ret = n.attrs['tipo_ret']
                meta_m = self.ref_fns.get(nombre)
                if meta_m and meta_m.get('ret_ref'):
                    base_t = self._ptr_ref_arg(None, base)
                    temps = [base_t] + self._temps_llamada(n.attrs['args'], n.attrs.get('ref_args'))
                    return self._llama_con_refs(nombre, temps, ret, n.attrs.get('ref_args'), 1, meta_m['ret_ir'])
                base_t = self.baja_expr(base)
                temps = [base_t] + self._temps_valor_llamada(
                    n.attrs['args'], n.attrs.get('ref_args'))
                if meta_m and meta_m['abi_ret']:
                    ret_ir_m = self._tipo_ast(ret)
                    return self._llama_con_refs(nombre, temps, ret, n.attrs.get('ref_args'), 1, ret_ir_m)
                if ret == 'void':
                    self.emite('call %s(%s)' % (nombre, ', '.join(temps)))
                    return ''
                t = self.temp()
                self.emite('%s = call %s(%s)' % (t, nombre, ', '.join(temps)))
                return self._resultado_llamada(t, ret)
            if fn.kind != 'id':
                callee = self.baja_expr(fn)
                temps = [self.baja_expr(a) for a in n.attrs['args']]
                firma = n.attrs.get('firma_callee')
                if firma is not None:
                    self._declara_firma_fn(callee.lstrip('%'), firma)
                ret = n.attrs['tipo_ret']
                if ret == 'void':
                    self.emite('call %s(%s)' % (callee, ', '.join(temps)))
                    return ''
                t = self.temp()
                self.emite('%s = call %s(%s)' % (t, callee, ', '.join(temps)))
                return self._resultado_llamada(t, ret)
            nombre = self._nombre_id(fn)
            visible = self._slot_visible(nombre)
            if ((nombre in self.capturas and not self.busca_slot(visible))
                    or visible in self.celdas):
                callee = self.baja_expr(fn)
                temps = [self.baja_expr(a) for a in n.attrs['args']]
                firma = n.attrs.get('firma_callee')
                if firma is not None:
                    self._declara_firma_fn(callee.lstrip('%'), firma)
                ret = n.attrs['tipo_ret']
                if ret == 'void':
                    self.emite('call %s(%s)' % (callee, ', '.join(temps)))
                    return ''
                t = self.temp()
                self.emite('%s = call %s(%s)' % (t, callee, ', '.join(temps)))
                return self._resultado_llamada(t, ret)
            if visible != nombre:
                nombre = visible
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
            if nombre == 'argv_str':
                if n.attrs['args']:
                    idx = self.baja_expr(n.attrs['args'][0])
                else:
                    idx = self._cero('i32')
                self.emite('argv %s' % idx)
                t = self.temp()
                self.emite('%s = loadargstr' % t)
                self.tipos[t] = 'str'
                return t
            if nombre == 'lee':
                t = self.temp()
                self.emite('%s = lee' % t)
                self.tipos[t] = 'i32'
                return t
            if nombre == 'leer_fichero':
                argf = self.baja_expr(n.attrs['args'][0])
                return self._llama_rt('__rt_fs_leer', [argf], 'str')
            if nombre == 'escribir_fichero':
                rutaf = self.baja_expr(n.attrs['args'][0])
                textof = self.baja_expr(n.attrs['args'][1])
                return self._llama_rt('__rt_fs_escribir', [rutaf, textof], 'i32')
            if nombre == 'to_str':
                argt = self.baja_expr(n.attrs['args'][0])
                return self._llama_rt('__rt_i32_a_str', [argt], 'str')
            if nombre in ('to_f64', 'to_f32', 'to_i32'):
                argf = self.baja_expr(n.attrs['args'][0])
                if nombre == 'to_f64':
                    return self._llama_rt('__rt_i32_a_f64', [argf], 'f64')
                if nombre == 'to_f32':
                    return self._llama_rt('__rt_i32_a_f32', [argf], 'f32')
                return self._llama_rt('__rt_f64_a_i32', [argf], 'i32')
            if nombre == 'len':
                argl = self.baja_expr(n.attrs['args'][0])
                return self._llama_rt('__rt_str_len', [argl], 'i32')
            if nombre in ('u32_add', 'u32_shr', 'u32_shl', 'u32_rotr'):
                argsu = [self.baja_expr(a) for a in n.attrs['args']]
                return self._llama_rt('__rt_' + nombre, argsu, 'i32')
            if nombre == 'ord':
                argo = self.baja_expr(n.attrs['args'][0])
                return self._llama_rt('__rt_ord', [argo], 'i32')
            ret = n.attrs['tipo_ret']
            meta_d = self.ref_fns.get(nombre)
            if meta_d and meta_d.get('ret_ref'):
                temps = self._temps_llamada(n.attrs['args'], n.attrs.get('ref_args'))
                return self._llama_con_refs(nombre, temps, ret, n.attrs.get('ref_args'), 0, meta_d['ret_ir'])
            temps = self._temps_valor_llamada(n.attrs['args'], n.attrs.get('ref_args'))
            if meta_d and meta_d['abi_ret']:
                ret_ir_d = self._tipo_ast(ret)
                return self._llama_con_refs(nombre, temps, ret, n.attrs.get('ref_args'), 0, ret_ir_d)
            if ret == 'void':
                self.emite('call %s(%s)' % (nombre, ', '.join(temps)))
                return ''
            t = self.temp()
            self.emite('%s = call %s(%s)' % (t, nombre, ', '.join(temps)))
            return self._resultado_llamada(t, ret)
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
            texto = ''
            for i, parte in enumerate(partes):
                j = 0
                while j < len(parte):
                    if parte[j] == '%':
                        if j + 1 < len(parte) and parte[j + 1] == '%':
                            j += 2
                            continue
                        raise ValueError(
                            'println: un % literal en el formato debe ir como %%')
                    j += 1
                if i > 0:
                    conv = CONV_FORMATO.get(tipos_args[i - 1] if i - 1 < len(tipos_args) else 'i32', '%d')
                    texto += conv
                texto += parte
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


def _recolecta_temporales_reservados(ast):
    """Nombres de usuario que los temporales y slots internos no deben usar."""
    res = set()
    vistos = set()
    pila = [ast]
    while pila:
        x = pila.pop()
        if isinstance(x, str):
            if x.isidentifier():
                res.add(x)
            continue
        if x is None or isinstance(x, (int, float, bool)):
            continue
        oid = id(x)
        if oid in vistos:
            continue
        vistos.add(oid)
        if isinstance(x, Nodo):
            if x.kind == 'str':
                continue
            pila.extend(x.attrs.values())
        elif isinstance(x, dict):
            pila.extend(x.keys())
            pila.extend(x.values())
        elif isinstance(x, (list, tuple, set)):
            pila.extend(x)
    return res


def _usa_entornos_closure(ast):
    """True si el AST contiene alguna closure con entorno capturado."""
    pila = [ast]
    vistos = set()
    while pila:
        x = pila.pop()
        if isinstance(x, Nodo):
            if id(x) in vistos:
                continue
            vistos.add(id(x))
            if x.attrs.get('capturas'):
                return True
            pila.extend(x.attrs.values())
        elif isinstance(x, dict):
            pila.extend(x.values())
        elif isinstance(x, (list, tuple, set)):
            pila.extend(x)
    return False


def a_ir(ast):
    b = Baja(_recolecta_temporales_reservados(ast))
    b.usa_entornos_closure = _usa_entornos_closure(ast)
    for d in ast.attrs['decls']:
        if d.kind == 'struct':
            nombre = d.attrs['nombre']
            campos = []
            for c, t in d.attrs['campos']:
                tt = normaliza_tipo(t)
                if _es_ref(tt):
                    campos.append((c, 'ref__' + b._tipo_ast(tt[2])))
                else:
                    campos.append((c, b._tipo_ast(t)))
            b.structs[nombre] = dict(campos)
            b.campos_orden[nombre] = campos
            b.orden_structs.append(nombre)
    for d in ast.attrs['decls']:
        if d.kind == 'enum':
            _registra_enum_ir(b, d)
    for d in ast.attrs['decls']:
        if d.kind == 'fn' and d.attrs.get('capturas'):
            env_tipo = d.attrs['env_tipo']
            campos = []
            for i, cap in enumerate(d.attrs['capturas']):
                ct = b._tipo_ast(cap[1])
                if len(cap) > 2 and cap[2]:
                    ct = 'ref__' + ct
                campos.append(('c%d' % i, ct))
            b.structs[env_tipo] = dict(campos)
            b.campos_orden[env_tipo] = campos
            b.orden_structs.append(env_tipo)
    por_nombre = {}
    for d in ast.attrs['decls']:
        if d.kind == 'fn':
            por_nombre.setdefault(d.attrs['nombre'], []).append(d)
        elif d.kind == 'impl':
            for m in d.attrs['metodos']:
                por_nombre.setdefault(m.attrs['nombre'], []).append(m)
    for _ in range(len(por_nombre) + 2):
        cambio = False
        for nombre, defs in por_nombre.items():
            seguros = None
            retornados = set()
            for d in defs:
                s, r = b._resumen_escape_fn(d)
                seguros = set(s) if seguros is None else (seguros & s)
                retornados |= r
            if (b.fn_no_escapa.get(nombre) != seguros
                    or b.fn_retorna_param.get(nombre, set()) != retornados):
                b.fn_no_escapa[nombre] = seguros
                b.fn_retorna_param[nombre] = retornados
                cambio = True
        if not cambio:
            break
    for d in ast.attrs['decls']:
        if d.kind == 'fn':
            b._prepara_ref_fn(d)
        elif d.kind == 'impl':
            for m in d.attrs['metodos']:
                b._prepara_ref_fn(m)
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
