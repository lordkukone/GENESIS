# -*- coding: utf-8 -*-
"""GENESIS - verificador de invariantes de la IR tipada.

Comprueba, por funcion:
  - sintaxis de instrucciones y etiquetas
  - declaracion de slots y tipos validos
  - definicion unica de temporales
  - tipos de operandos y resultados (sin mezclas implicitas)
  - dominancia de definiciones sobre sus usos
  - destinos de salto y terminadores
  - firmas de llamadas y genericos
  - en modo SSA: phi al inicio de bloque, predecesores validos y sin load/store escalar

API:
    diagnosticos = verificar_ir(texto, exigir_ssa=False)   # lista de Diagnosticos
    exige_ir_valida(texto, exigir_ssa=False)                # lanza ErrorIR si hay fallos
    programa = analizar_ir(texto)                           # representacion estructurada
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_cfg import construir_cfg, es_etiqueta  # noqa: E402
from gen_tipos_ir import (  # noqa: E402
    I32_MIN, I32_MAX, PRIMITIVOS_IR as PRIMITIVOS, cabe_i32 as _cabe_i32,
    desplazamiento_valido as _desplazamiento_valido,
    valor_desplazamiento as _valor_desplazamiento,
    div_entera as _div_entera, elem_array, info_array_tipo, longitud_array)

CONST_INT = re.compile(r'^-?\d+$')
CONST_FLT = re.compile(r'^-?\d+\.\d+([eE][+-]?\d+)?$')


def _info_array_tipo(tipo):
    return info_array_tipo(tipo, permitir_legado=True)


def _longitud_array(tipo):
    return longitud_array(tipo, permitir_legado=True)


def _elem_array(tipo):
    return elem_array(tipo, permitir_legado=True)


def _texto_firma(firma):
    return '%s(%s)' % (firma[0], ', '.join(firma[1]))


class Diagnostico:
    def __init__(self, linea, codigo, mensaje):
        self.linea = linea
        self.codigo = codigo
        self.mensaje = mensaje

    def __str__(self):
        return 'linea %s [%s]: %s' % (self.linea or '?', self.codigo, self.mensaje)

    def __repr__(self):
        return 'Diagnostico(%r, %r, %r)' % (self.linea, self.codigo, self.mensaje)


class ErrorIR(Exception):
    def __init__(self, diagnosticos):
        self.diagnosticos = diagnosticos
        super().__init__('; '.join(str(d) for d in diagnosticos))


def analizar_ir(texto):
    """Parsea el texto IR en structs y funciones con numeros de linea."""
    structs = []       # [(nombre, [(campo, tipo)], linea)]
    funcs = []         # [{'nombre','params','ret','cuerpo':[(linea, texto)],'linea'}]
    actual = None
    for nro, raw in enumerate(texto.splitlines(), 1):
        s = raw.strip()
        if not s or s.startswith(';') or s.startswith('#'):
            continue
        if actual is not None:
            if s == '}':
                funcs.append(actual)
                actual = None
            else:
                actual['cuerpo'].append((nro, s))
            continue
        ms = re.match(r'struct (\w+) \{ (.*) \}$', s)
        if ms:
            campos = []
            if ms.group(2).strip():
                for par in ms.group(2).split(','):
                    if ':' not in par:
                        raise ErrorIR([Diagnostico(nro, 'IR001', 'campo de struct mal formado: %r' % par.strip())])
                    cn, ct = [x.strip() for x in par.split(':', 1)]
                    campos.append((cn, ct))
            structs.append((ms.group(1), campos, nro))
            continue
        mf = re.match(r'fn (\w+)\((.*?)\) -> ([^\s{]+) \{', s)
        if mf:
            params = []
            if mf.group(2).strip():
                for par in mf.group(2).split(','):
                    if ':' not in par:
                        raise ErrorIR([Diagnostico(nro, 'IR002', 'parametro mal formado: %r' % par.strip())])
                    pn, pt = [x.strip() for x in par.split(':', 1)]
                    params.append((pn, pt))
            actual = {'nombre': mf.group(1), 'params': params, 'ret': mf.group(3),
                      'cuerpo': [], 'linea': nro}
            continue
        raise ErrorIR([Diagnostico(nro, 'IR003', 'linea inesperada fuera de funcion: %r' % s)])
    if actual is not None:
        raise ErrorIR([Diagnostico(actual['linea'], 'IR004', 'funcion sin cerrar: %s' % actual['nombre'])])
    return {'structs': structs, 'funcs': funcs}


def _clasificar(s):
    """Devuelve un dict con {op, dest, args, ...} o None si la linea no es valida."""
    if es_etiqueta(s):
        return {'op': 'label'}
    m = re.match(r'^jump (\.\w+)$', s)
    if m:
        return {'op': 'jump', 'target': m.group(1)}
    m = re.match(r'^brfalse (.+), (\.\w+)$', s)
    if m:
        return {'op': 'brfalse', 'args': [m.group(1).strip()], 'target': m.group(2)}
    m = re.match(r'^ret(?:\s+(.+))?$', s)
    if m:
        v = (m.group(1) or '').strip()
        return {'op': 'ret', 'args': [] if v in ('', 'void') else [v], 'void': v in ('', 'void')}
    m = re.match(r'^assert (.+)$', s)
    if m:
        return {'op': 'assert', 'args': [m.group(1).strip()]}
    m = re.match(r'^panic (.+)$', s)
    if m:
        return {'op': 'panic', 'args': [m.group(1).strip()]}
    m = re.match(r'^println (.+)$', s)
    if m:
        return {'op': 'println', 'args': [m.group(1).strip()]}
    m = re.match(r'^printf (.+)$', s)
    if m:
        return {'op': 'printf', 'args': [x.strip() for x in m.group(1).split(',')]}
    m = re.match(r'^argv (.+)$', s)
    if m:
        return {'op': 'argv', 'args': [m.group(1).strip()]}
    m = re.match(r'^firma_fn (\w+): (\w+)\((.*)\)$', s)
    if m:
        return {'op': 'firma_fn', 'nombre': m.group(1), 'ret': m.group(2),
                'params': [x.strip() for x in m.group(3).split(',') if x.strip()], 'args': []}
    m = re.match(r'^slot array (\w+)\[(\d+)\] %(\w+)$', s)
    if m:
        return {'op': 'slot', 'tipo': 'array__%s__%s' % (m.group(1), m.group(2)),
                'nombre': m.group(3), 'args': [], 'array': True}
    m = re.match(r'^slot (\w+) %(\w+)$', s)
    if m:
        return {'op': 'slot', 'tipo': m.group(1), 'nombre': m.group(2), 'args': []}
    m = re.match(r'^setindex %(\w+), ([^,]+), (.+)$', s)
    if m:
        idx = m.group(2).strip()
        if re.match(r'^-?\d+$', idx):
            return {'op': 'setindex', 'base': m.group(1), 'indice': idx,
                    'idx_arg': None, 'args': [m.group(3).strip()]}
        return {'op': 'setindex', 'base': m.group(1), 'indice': None,
                'idx_arg': idx, 'args': [m.group(3).strip()]}
    m = re.match(r'^setfield %(\w+), (\w+), (.+)$', s)
    if m:
        return {'op': 'setfield', 'base': m.group(1), 'campo': m.group(2), 'args': [m.group(3).strip()]}
    m = re.match(r'^store %(\w+), (.+)$', s)
    if m:
        return {'op': 'store', 'base': m.group(1), 'args': [m.group(2).strip()]}
    m = re.match(r'^call (%?\w+)\((.*)\)$', s)
    if m:
        return {'op': 'call', 'fn': m.group(1), 'dest': None,
                'args': [x.strip() for x in m.group(2).split(',') if x.strip()]}
    m = re.match(r'^(%\w+) = (.+)$', s)
    if not m:
        return None
    dest, resto = m.group(1), m.group(2).strip()
    mphi = re.match(r'^phi (\S+) (.+)$', resto)
    if mphi:
        preds = []
        for par in mphi.group(2).split(','):
            if ':' not in par:
                return None
            pred, val = par.split(':', 1)
            pred, val = pred.strip(), val.strip()
            if not pred or not val or not re.match(r'^[\w.]+$', pred):
                return None
            preds.append((pred, val))
        return {'op': 'phi', 'dest': dest, 'tipo': mphi.group(1), 'preds': preds,
                'args': [v for _, v in preds]}
    mc = re.match(r'^call (%?\w+)\((.*)\)$', resto)
    if mc:
        return {'op': 'call', 'fn': mc.group(1), 'dest': dest,
                'args': [x.strip() for x in mc.group(2).split(',') if x.strip()]}
    mc = re.match(r'^const (".*"|-?\d+)$', resto)
    if mc:
        val = mc.group(1)
        return {'op': 'const', 'dest': dest, 'tipo': 'str' if val.startswith('"') else 'i32',
                'valor': val, 'args': []}
    mc = re.match(r'^(fconst|dconst) (.+)$', resto)
    if mc:
        return {'op': 'const', 'dest': dest, 'tipo': 'f32' if mc.group(1) == 'fconst' else 'f64',
                'valor': mc.group(2), 'args': []}
    mc = re.match(r'^boolconst ([01])$', resto)
    if mc:
        return {'op': 'const', 'dest': dest, 'tipo': 'bool', 'args': []}
    mc = re.match(r'^load %(\w+)$', resto)
    if mc:
        return {'op': 'load', 'dest': dest, 'base': mc.group(1), 'args': []}
    mc = re.match(r'^getindex %(\w+), (.+)$', resto)
    if mc:
        return {'op': 'getindex', 'dest': dest, 'base': mc.group(1), 'args': [mc.group(2).strip()]}
    mc = re.match(r'^getfield %(\w+), (\w+)$', resto)
    if mc:
        return {'op': 'getfield', 'dest': dest, 'base': mc.group(1), 'campo': mc.group(2), 'args': []}
    mc = re.match(r'^setindex %(\w+), ([^,]+), (.+)$', resto)
    if mc:
        idx = mc.group(2).strip()
        if re.match(r'^-?\d+$', idx):
            return {'op': 'setindex', 'dest': dest, 'base': mc.group(1), 'indice': idx,
                    'idx_arg': None, 'args': [mc.group(3).strip()]}
        return {'op': 'setindex', 'dest': dest, 'base': mc.group(1), 'indice': None,
                'idx_arg': idx, 'args': [mc.group(3).strip()]}
    mc = re.match(r'^setfield %(\w+), (\w+), (.+)$', resto)
    if mc:
        return {'op': 'setfield', 'dest': dest, 'base': mc.group(1),
                'campo': mc.group(2), 'args': [mc.group(3).strip()]}
    mc = re.match(r'^zero (\S+)$', resto)
    if mc:
        return {'op': 'zero', 'dest': dest, 'tipo': mc.group(1), 'args': []}
    if resto == 'lee':
        return {'op': 'lee', 'dest': dest, 'args': []}
    if resto == 'loadarg':
        return {'op': 'loadarg', 'dest': dest, 'args': []}
    mc = re.match(r'^alias (.+)$', resto)
    if mc:
        return {'op': 'alias', 'dest': dest, 'args': [mc.group(1).strip()]}
    mc = re.match(r'^global %(\w+)$', resto)
    if mc:
        return {'op': 'global', 'dest': dest, 'fn': mc.group(1), 'args': []}
    mc = re.match(r'^([fd])(add|sub|mul|div) (.+), (.+)$', resto)
    if mc:
        tipo = 'f32' if mc.group(1) == 'f' else 'f64'
        return {'op': 'arith_f', 'dest': dest, 'tipo': tipo, 'args': [mc.group(3).strip(), mc.group(4).strip()]}
    mc = re.match(r'^(fneg|dneg) (.+)$', resto)
    if mc:
        tipo = 'f32' if mc.group(1) == 'fneg' else 'f64'
        return {'op': 'neg_f', 'dest': dest, 'tipo': tipo, 'args': [mc.group(2).strip()]}
    mc = re.match(r'^([fd])cmp_(\w+) (.+), (.+)$', resto)
    if mc:
        tipo = 'f32' if mc.group(1) == 'f' else 'f64'
        return {'op': 'cmp_f', 'dest': dest, 'tipo': tipo, 'pred': mc.group(2),
                'args': [mc.group(3).strip(), mc.group(4).strip()]}
    mc = re.match(r'^(sitofp_f32|sitofp_f64|fptosi_f32|fptosi_f64|fpext|fptrunc|bitcast) (.+)$', resto)
    if mc:
        mapa = {'sitofp_f32': ('i32', 'f32'), 'sitofp_f64': ('i32', 'f64'),
                'fptosi_f32': ('f32', 'i32'), 'fptosi_f64': ('f64', 'i32'),
                'fpext': ('f32', 'f64'), 'fptrunc': ('f64', 'f32')}
        op = mc.group(1)
        return {'op': 'cast', 'dest': dest, 'tipo': mapa.get(op, (None, None)),
                'cast_op': op, 'args': [mc.group(2).strip()]}
    mc = re.match(r'^(!|~|-)(%\w+)$', resto)
    if mc:
        return {'op': 'unop', 'dest': dest, 'simbolo': mc.group(1), 'args': [mc.group(2)]}
    mc = re.match(r'^(\S+) (.+)$', resto)
    if mc and mc.group(1) in ('+', '-', '*', '/', '%', '<<', '>>', '&', '|', '^',
                              '==', '!=', '<', '>', '<=', '>=', '&&', '||'):
        args = [x.strip() for x in mc.group(2).split(',', 1)]
        if len(args) != 2:
            return None
        return {'op': 'binop', 'dest': dest, 'simbolo': mc.group(1), 'args': args}
    return None


def _tipo_literal(v):
    v = v.strip()
    if v in ('true', 'false'):
        return 'bool'
    if CONST_INT.match(v):
        return 'i32'
    if CONST_FLT.match(v):
        return 'f32'
    if v == 'null':
        return 'str'
    return None


def verificar_ir(texto, exigir_ssa=False):
    diagnosticos = []
    programa = analizar_ir(texto)
    structs = {}
    for nombre, campos, linea in programa['structs']:
        if nombre in structs:
            diagnosticos.append(Diagnostico(linea, 'IR010', 'struct duplicado: %s' % nombre))
        vistos = set()
        for cn, ct in campos:
            if cn in vistos:
                diagnosticos.append(Diagnostico(linea, 'IR011', 'campo duplicado %s.%s' % (nombre, cn)))
            vistos.add(cn)
        structs[nombre] = dict(campos)
    def tipo_array_conocido(t, extra=()):
        info = _info_array_tipo(t)
        if not info:
            return False
        elem = info[0]
        if _info_array_tipo(elem):
            return tipo_array_conocido(elem, extra)
        return elem in PRIMITIVOS or elem in structs or elem in extra

    for nombre, campos, linea in programa['structs']:
        for cn, ct in campos:
            if ct not in PRIMITIVOS and ct not in structs and not tipo_array_conocido(ct):
                diagnosticos.append(Diagnostico(linea, 'IR012',
                                                'struct %s: tipo desconocido %s en %s' % (nombre, ct, cn)))

    nombres_fn = set()
    for f in programa['funcs']:
        if f['nombre'] in nombres_fn:
            diagnosticos.append(Diagnostico(f['linea'], 'IR020', 'funcion duplicada: %s' % f['nombre']))
        nombres_fn.add(f['nombre'])

    # definiciones de funciones: primero recoger genericos (tipos no conocidos en la firma)
    firmas = {}
    for f in programa['funcs']:
        gen = set()
        for pn, pt in f['params']:
            if pt not in PRIMITIVOS and pt not in structs and not _info_array_tipo(pt):
                gen.add(pt)
        if f['ret'] not in PRIMITIVOS and f['ret'] not in structs and not _info_array_tipo(f['ret']):
            gen.add(f['ret'])
        firmas[f['nombre']] = {'ret': f['ret'], 'params': [pt for _, pt in f['params']],
                               'gen': gen}

    for f in programa['funcs']:
        nombre = f['nombre']
        genericos = set(firmas[nombre]['gen'])

        def conocido(t):
            info = _info_array_tipo(t)
            if info:
                elem = info[0]
                return (elem in PRIMITIVOS or elem in structs or elem in genericos
                        or conocido(elem))
            return t in PRIMITIVOS or t in structs or t in genericos

        # ---- firma
        vistos_p = set()
        for pn, pt in f['params']:
            if pn in vistos_p:
                diagnosticos.append(Diagnostico(f['linea'], 'IR021', 'parametro duplicado: %s' % pn))
            vistos_p.add(pn)
            if not conocido(pt):
                diagnosticos.append(Diagnostico(f['linea'], 'IR022', 'tipo desconocido en parametro %s: %s' % (pn, pt)))
        if f['ret'] != 'void' and not conocido(f['ret']):
            diagnosticos.append(Diagnostico(f['linea'], 'IR023', 'tipo de retorno desconocido: %s' % f['ret']))

        cuerpo = [s for _, s in f['cuerpo']]
        nums = [n for n, _ in f['cuerpo']]
        firmas_fn = {}
        for nro, s in zip(nums, cuerpo):
            c = _clasificar(s)
            if not c or c['op'] != 'firma_fn':
                continue
            nombre_fn = c['nombre']
            ret_fn, params_fn = c['ret'], c['params']
            if not conocido(ret_fn):
                diagnosticos.append(Diagnostico(nro, 'IR097',
                    'firma_fn %s: tipo de retorno invalido: %s' % (nombre_fn, ret_fn)))
            for i, pt in enumerate(params_fn):
                if pt == 'void' or not conocido(pt):
                    diagnosticos.append(Diagnostico(nro, 'IR097',
                        'firma_fn %s: tipo invalido en parametro %d: %s' % (nombre_fn, i + 1, pt)))
            if nombre_fn in firmas_fn:
                diagnosticos.append(Diagnostico(nro, 'IR096',
                    'firma_fn duplicada: %s' % nombre_fn))
                continue
            firmas_fn[nombre_fn] = {'ret': ret_fn, 'params': params_fn, 'gen': set(),
                                     'firma': (ret_fn, tuple(params_fn))}
        etiquetas = set()
        if cuerpo and not es_etiqueta(cuerpo[0]):
            etiquetas.add('entry')
        duplicadas = False
        for idx, s in enumerate(cuerpo):
            if es_etiqueta(s):
                nom_et = s[:-1]
                if nom_et in etiquetas:
                    duplicadas = True
                    diagnosticos.append(Diagnostico(nums[idx] if idx < len(nums) else f['linea'],
                                                    'IR087', 'etiqueta duplicada: %s' % nom_et))
                etiquetas.add(nom_et)
        if duplicadas:
            continue
        cfg = construir_cfg(cuerpo, nums)
        if not cfg.bloques:
            diagnosticos.append(Diagnostico(f['linea'], 'IR084', 'funcion %s sin bloques' % nombre))
            continue
        alcanzables = set(cfg.alcanzables())
        dom = cfg.dominadores(alcanzables)
        mapa_bloques = cfg.mapa

        # ---- slots y definiciones (pasada de recogida)
        slots = {}
        defs = {}   # nombre valor -> (bloque, tipo, indice, linea)
        for pn, pt in f['params']:
            defs['%' + pn] = (cfg.entrada, pt, -1, f['linea'])
            slots[pn] = pt   # los parametros se leen como slots implicito (load %param)
        for b in cfg.bloques:
            bnums = b.numeros
            for idx, s in enumerate(b.lineas):
                nro = bnums[idx] if idx < len(bnums) else f['linea']
                c = _clasificar(s)
                if c is None:
                    diagnosticos.append(Diagnostico(nro, 'IR040', 'instruccion invalida: %r' % s))
                    continue
                if c['op'] == 'label':
                    continue
                if c['op'] == 'slot':
                    nom, tipo = c['nombre'], c['tipo']
                    if nom in slots:
                        diagnosticos.append(Diagnostico(nro, 'IR041', 'slot duplicado: %%%s' % nom))
                    if not conocido(tipo):
                        diagnosticos.append(Diagnostico(nro, 'IR042', 'tipo de slot desconocido: %s' % tipo))
                    if exigir_ssa:
                        diagnosticos.append(Diagnostico(nro, 'IR105',
                            'slot %%%s prohibido en modo SSA' % nom))
                    slots[nom] = tipo
                    continue
                dest = c.get('dest')
                if dest and not re.match(r'^%t\d+$', dest):
                    diagnosticos.append(Diagnostico(nro, 'IR043', 'temporal con nombre reservado o invalido: %s' % dest))
                if dest:
                    if dest in defs:
                        diagnosticos.append(Diagnostico(nro, 'IR044', 'temporal redefinido: %s' % dest))
                    else:
                        defs[dest] = (b.nombre, None, idx, nro)

        # ---- firmas de valores fn (global/load/alias/phi) para contrastar firma_fn
        firmas_valor = {}
        for pn, pt in f['params']:
            if pt == 'fn' and pn in firmas_fn:
                firmas_valor['%' + pn] = firmas_fn[pn]['firma']
        cambiado = True
        while cambiado:
            cambiado = False
            for b in cfg.bloques:
                for s in b.lineas:
                    c = _clasificar(s)
                    if not c or not c.get('dest'):
                        continue
                    dest = c['dest']
                    sig = None
                    if c['op'] == 'global':
                        fs = firmas.get(c['fn'])
                        if fs and not fs['gen']:
                            sig = (fs['ret'], tuple(fs['params']))
                    elif c['op'] == 'alias':
                        sig = firmas_valor.get(c['args'][0].strip())
                    elif c['op'] == 'load':
                        if slots.get(c['base']) == 'fn':
                            ff = firmas_fn.get(c['base'])
                            if ff:
                                sig = ff['firma']
                    elif c['op'] == 'phi' and c['tipo'] == 'fn':
                        vals = [firmas_valor.get(v.strip()) for _, v in c['preds']]
                        if vals and all(x is not None for x in vals) and len(set(vals)) == 1:
                            sig = vals[0]
                    if sig is not None and firmas_valor.get(dest) != sig:
                        firmas_valor[dest] = sig
                        cambiado = True

        # ---- inferencia de tipos (punto fijo)
        def tipo_de(v):
            v = v.strip()
            if v.startswith('%'):
                info = defs.get(v)
                return info[1] if info else None
            if v.startswith('"'):
                return 'str'
            return _tipo_literal(v)

        def tipo_base(base):
            if base in slots:
                return slots[base]
            v = '%' + base
            info = defs.get(v)
            return info[1] if info else None

        cambiado = True
        vistos_tipos = set()
        while cambiado:
            cambiado = False
            firma_tipos = tuple(sorted((k, v[1]) for k, v in defs.items() if v[1] is not None))
            if firma_tipos in vistos_tipos:
                break
            vistos_tipos.add(firma_tipos)
            for b in cfg.bloques:
                bnums = b.numeros
                for idx, s in enumerate(b.lineas):
                    c = _clasificar(s)
                    if not c or not c.get('dest'):
                        continue
                    dest = c['dest']
                    if dest not in defs:
                        continue
                    tipo_prev = defs[dest][1]
                    op = c['op']
                    tipo = tipo_prev
                    if op == 'const':
                        tipo = c['tipo']
                    elif op == 'arith_f':
                        tipo = c['tipo']
                    elif op == 'neg_f':
                        tipo = c['tipo']
                    elif op == 'cmp_f':
                        tipo = 'bool'
                    elif op == 'binop':
                        if c['simbolo'] in ('==', '!=', '<', '>', '<=', '>=', '&&', '||'):
                            tipo = 'bool'
                        else:
                            tipo = 'i32'
                    elif op == 'unop':
                        tipo = 'bool' if c['simbolo'] == '!' else 'i32'
                    elif op == 'cast':
                        tipo = c['tipo'][1] if c['cast_op'] != 'bitcast' else tipo_de(c['args'][0])
                    elif op == 'load':
                        if c['base'] not in slots:
                            tipo = None
                        else:
                            tipo = slots[c['base']]
                    elif op == 'getindex':
                        st = tipo_base(c['base'])
                        if _info_array_tipo(st):
                            tipo = _elem_array(st)
                    elif op == 'getfield':
                        st = tipo_base(c['base'])
                        if st in structs and c['campo'] in structs[st]:
                            tipo = structs[st][c['campo']]
                    elif op == 'setindex':
                        st = tipo_base(c['base'])
                        if _info_array_tipo(st):
                            tipo = st
                    elif op == 'setfield':
                        st = tipo_base(c['base'])
                        if st in structs and c['campo'] in structs[st]:
                            tipo = st
                    elif op == 'zero':
                        tipo = c['tipo'] if conocido(c['tipo']) else None
                    elif op == 'call':
                        fs = firmas.get(c['fn'])
                        if fs:
                            binds = {}
                            for i, a in enumerate(c['args']):
                                if i >= len(fs['params']):
                                    break
                                pt = fs['params'][i]
                                ta = tipo_de(a)
                                if pt in fs['gen'] and ta:
                                    binds.setdefault(pt, ta)
                            rt = fs['ret']
                            tipo = rt if rt not in fs['gen'] else binds.get(rt)
                        elif c['fn'].startswith('%'):
                            sig = firmas_valor.get(c['fn'])
                            rt = sig[0] if sig else None
                            tipo = rt if rt and rt != 'void' else None
                        elif slots.get(c['fn']) == 'fn':
                            fs_fn = firmas_fn.get(c['fn'])
                            rt = fs_fn['ret'] if fs_fn else None
                            tipo = rt if rt and rt != 'void' else None
                        else:
                            tipo = None
                    elif op == 'global':
                        tipo = 'fn'
                    elif op == 'lee':
                        tipo = 'i32'
                    elif op == 'loadarg':
                        tipo = 'i32'
                    elif op == 'alias':
                        tipo = tipo_de(c['args'][0])
                    elif op == 'phi':
                        tipo = c['tipo'] if c['tipo'] != 'array' else None
                    if tipo and tipo != tipo_prev:
                        defs[dest] = (defs[dest][0], tipo, defs[dest][2], defs[dest][3])
                        cambiado = True

        # ---- valores constantes i32 (para indices y division/resto)
        valores_const = {}
        for b in cfg.bloques:
            for s in b.lineas:
                c = _clasificar(s)
                if (c and c['op'] == 'const' and c.get('tipo') == 'i32'
                        and CONST_INT.match(c.get('valor', ''))):
                    valores_const[c['dest']] = int(c['valor'])

        def valor_constante(v):
            v = v.strip()
            if CONST_INT.match(v):
                return int(v)
            return valores_const.get(v)

        for _ in range(len(cfg.bloques) * 8 + 8):
            cambio = False
            for b in cfg.bloques:
                for s in b.lineas:
                    c = _clasificar(s)
                    if not c or not c.get('dest'):
                        continue
                    dest = c['dest']
                    if dest in valores_const:
                        continue
                    res = None
                    if c['op'] == 'unop' and c['simbolo'] == '-':
                        v = valor_constante(c['args'][0])
                        if v is not None and _cabe_i32(-v):
                            res = -v
                    elif c['op'] == 'binop' and c['simbolo'] in ('+', '-', '*', '/', '%', '<<', '>>'):
                        a = valor_constante(c['args'][0])
                        b = valor_constante(c['args'][1])
                        if a is not None and b is not None:
                            sim = c['simbolo']
                            if sim in ('/', '%') and (b == 0 or (a == I32_MIN and b == -1)):
                                res = None
                            elif sim in ('<<', '>>'):
                                if _desplazamiento_valido(b):
                                    res = _valor_desplazamiento(sim, a, b)
                            elif sim == '+':
                                res = a + b
                            elif sim == '-':
                                res = a - b
                            elif sim == '*':
                                res = a * b
                            else:
                                q = _div_entera(a, b)
                                res = q if sim == '/' else a - q * b
                    if res is not None and _cabe_i32(res):
                        valores_const[dest] = res
                        cambio = True
            if not cambio:
                break

        # ---- comprobaciones de instrucciones
        for b in cfg.bloques:
            bnums = b.numeros
            for idx, s in enumerate(b.lineas):
                nro = bnums[idx] if idx < len(bnums) else f['linea']
                c = _clasificar(s)
                if c is None:
                    continue
                op = c['op']
                if op in ('label', 'slot'):
                    continue
                if op == 'firma_fn':
                    nom_f = c['nombre']
                    es_slot_fn = slots.get(nom_f) == 'fn'
                    vf = '%' + nom_f
                    es_valor_fn = (vf in defs and defs[vf][1] == 'fn')
                    if not es_slot_fn and not es_valor_fn:
                        diagnosticos.append(Diagnostico(nro, 'IR098',
                            'firma_fn %s: no hay slot o parametro fn con ese nombre' % nom_f))
                    continue

                def comprueba_arg(v, esperado, ctx):
                    v = v.strip()
                    es_flt = False
                    if v.startswith('%'):
                        if v not in defs or defs[v][1] is None:
                            if v in defs:
                                diagnosticos.append(Diagnostico(nro, 'IR050', '%s: tipo desconocido de %s' % (ctx, v)))
                            else:
                                diagnosticos.append(Diagnostico(nro, 'IR051', '%s: valor no definido %s' % (ctx, v)))
                            return None
                        t = defs[v][1]
                    elif v.startswith('"'):
                        t = 'str'
                    elif v == 'null':
                        t = 'str'
                    elif v in ('true', 'false'):
                        t = 'bool'
                    elif CONST_INT.match(v):
                        t = 'i32'
                    elif CONST_FLT.match(v):
                        t = 'f32'
                        es_flt = True
                    else:
                        diagnosticos.append(Diagnostico(nro, 'IR052', '%s: operando invalido %r' % (ctx, v)))
                        return None
                    if esperado is None:
                        return t
                    if isinstance(esperado, tuple):
                        ok = t in esperado or (es_flt and ('f32' in esperado or 'f64' in esperado))
                    elif esperado in genericos:
                        ok = True
                    elif esperado.startswith('array:'):
                        ok = t == esperado
                    elif es_flt and esperado in ('f32', 'f64'):
                        ok = True
                    else:
                        ok = (t == esperado)
                    if not ok:
                        diagnosticos.append(Diagnostico(nro, 'IR053', '%s: esperaba %s, recibe %s' % (ctx, esperado, t)))
                    return t

                if op == 'store':
                    base = c['base']
                    if exigir_ssa:
                        diagnosticos.append(Diagnostico(nro, 'IR106',
                            'store %%%s prohibido en modo SSA' % base))
                        continue
                    if base not in slots:
                        diagnosticos.append(Diagnostico(nro, 'IR060', 'store sobre slot no declarado: %%%s' % base))
                    else:
                        st = slots[base]
                        v = c['args'][0]
                        if st == 'bool' and CONST_INT.match(v.strip()) and v.strip() in ('0', '1'):
                            pass
                        else:
                            comprueba_arg(v, st, 'store %%%s' % base)
                        if st == 'fn' and base in firmas_fn:
                            sig = firmas_valor.get(v.strip())
                            if sig is not None and sig != firmas_fn[base]['firma']:
                                diagnosticos.append(Diagnostico(nro, 'IR099',
                                    'store %%%s: firma %s no coincide con firma_fn %s: %s' % (
                                        base, _texto_firma(sig), base,
                                        _texto_firma(firmas_fn[base]['firma']))))
                    continue
                if op == 'setindex':
                    base = c['base']
                    if exigir_ssa and not c.get('dest'):
                        diagnosticos.append(Diagnostico(nro, 'IR107',
                            'setindex en memoria prohibido en modo SSA: %%%s' % base))
                        continue
                    st = tipo_base(base)
                    if not _info_array_tipo(st):
                        diagnosticos.append(Diagnostico(nro, 'IR061', 'setindex sobre algo que no es array: %%%s' % base))
                    else:
                        n = _longitud_array(st)
                        if c.get('indice') is not None:
                            idx = int(c['indice'])
                            if n is not None and (idx < 0 or idx >= n):
                                diagnosticos.append(Diagnostico(nro, 'IR094',
                                    'setindex %%%s: indice %d fuera de limites para array[%d]' % (base, idx, n)))
                        else:
                            idx_txt = c.get('idx_arg')
                            comprueba_arg(idx_txt, 'i32', 'setindex %%%s' % base)
                            if not exigir_ssa:
                                idx = valor_constante(idx_txt)
                                if n is not None and idx is not None and (idx < 0 or idx >= n):
                                    diagnosticos.append(Diagnostico(nro, 'IR094',
                                        'setindex %%%s: indice %d fuera de limites para array[%d]' % (base, idx, n)))
                        comprueba_arg(c['args'][0], _elem_array(st), 'setindex %%%s' % base)
                    continue
                if op == 'setfield':
                    base, campo = c['base'], c['campo']
                    if exigir_ssa and not c.get('dest'):
                        diagnosticos.append(Diagnostico(nro, 'IR107',
                            'setfield en memoria prohibido en modo SSA: %%%s' % base))
                        continue
                    st = tipo_base(base)
                    if st not in structs:
                        diagnosticos.append(Diagnostico(nro, 'IR062', 'setfield sobre algo que no es struct: %%%s' % base))
                    elif campo not in structs[st]:
                        diagnosticos.append(Diagnostico(nro, 'IR063', '%s no tiene el campo %s' % (st, campo)))
                    else:
                        comprueba_arg(c['args'][0], structs[st][campo], 'setfield %%%s.%s' % (base, campo))
                    continue
                if op == 'jump':
                    if c['target'] not in mapa_bloques:
                        diagnosticos.append(Diagnostico(nro, 'IR064', 'salto a etiqueta inexistente: %s' % c['target']))
                    continue
                if op == 'brfalse':
                    comprueba_arg(c['args'][0], 'bool', 'brfalse')
                    if c['target'] not in mapa_bloques:
                        diagnosticos.append(Diagnostico(nro, 'IR065', 'salto a etiqueta inexistente: %s' % c['target']))
                    continue
                if op == 'assert':
                    comprueba_arg(c['args'][0], 'bool', 'assert')
                    continue
                if op == 'panic':
                    comprueba_arg(c['args'][0], 'str', 'panic')
                    continue
                if op == 'println':
                    comprueba_arg(c['args'][0], 'str', 'println')
                    continue
                if op == 'printf':
                    comprueba_arg(c['args'][0], 'str', 'printf formato')
                    for a in c['args'][1:]:
                        comprueba_arg(a, None, 'printf')
                    continue
                if op == 'ret':
                    if f['ret'] == 'void':
                        if not c.get('void'):
                            diagnosticos.append(Diagnostico(nro, 'IR066', 'ret con valor en funcion void'))
                    else:
                        if c.get('void'):
                            diagnosticos.append(Diagnostico(nro, 'IR067', 'ret sin valor en funcion -> %s' % f['ret']))
                        else:
                            comprueba_arg(c['args'][0], f['ret'], 'ret')
                    continue
                if op == 'phi':
                    ft = c['tipo']
                    if not conocido(ft):
                        diagnosticos.append(Diagnostico(nro, 'IR068', 'phi con tipo desconocido: %s' % ft))
                    if ft == 'fn':
                        firmas_phi = {firmas_valor.get(val.strip()) for _, val in c['preds']}
                        firmas_phi.discard(None)
                        if len(firmas_phi) > 1:
                            diagnosticos.append(Diagnostico(nro, 'IR100',
                                'phi %s: firmas fn incompatibles: %s' % (
                                    c['dest'], ', '.join(sorted(_texto_firma(x) for x in firmas_phi)))))
                    if exigir_ssa:
                        # phi debe ir al inicio del bloque
                        for k in range(idx):
                            ck = _clasificar(b.lineas[k])
                            if ck and ck['op'] != 'phi' and ck['op'] != 'label':
                                diagnosticos.append(Diagnostico(nro, 'IR069', 'phi despues de instrucciones en %s' % b.nombre))
                                break
                        preds_ir = []
                        for pred, val in c['preds']:
                            if pred not in mapa_bloques:
                                diagnosticos.append(Diagnostico(nro, 'IR070', 'phi con predecesor inexistente: %s' % pred))
                                continue
                            preds_ir.append(pred)
                            comprueba_arg(val, ft, 'phi %s' % c['dest'])
                            # el valor debe dominar el final del predecesor
                            info = defs.get(val.strip())
                            if info and info[0] != pred and info[0] not in dom.get(pred, set()):
                                diagnosticos.append(Diagnostico(nro, 'IR071',
                                    'phi %s: %s no domina al predecesor %s' % (c['dest'], val, pred)))
                        if len(preds_ir) != len(set(preds_ir)):
                            diagnosticos.append(Diagnostico(nro, 'IR090',
                                'phi %s: predecesor duplicado' % c['dest']))
                        preds_reales = {p for p in b.pred if p in alcanzables}
                        if set(preds_ir) != preds_reales:
                            diagnosticos.append(Diagnostico(nro, 'IR072',
                                'phi %s: predecesores %s no coinciden con el CFG %s' % (
                                    c['dest'], sorted(set(preds_ir)), sorted(preds_reales))))
                    else:
                        for _, val in c['preds']:
                            comprueba_arg(val, ft, 'phi %s' % c['dest'])
                    continue

                if op == 'call':
                    fs = firmas.get(c['fn'])
                    if not fs and c['fn'].startswith('%'):
                        info = defs.get(c['fn'])
                        if info is None:
                            diagnosticos.append(Diagnostico(nro, 'IR051',
                                'call %s: valor no definido' % c['fn']))
                            continue
                        if info[1] != 'fn':
                            diagnosticos.append(Diagnostico(nro, 'IR093',
                                'call indirecto %s no es un valor fn' % c['fn']))
                            continue
                        sig = firmas_valor.get(c['fn'])
                        if sig:
                            fs = {'ret': sig[0], 'params': list(sig[1]), 'gen': set(),
                                  'firma': sig}
                        else:
                            for a in c['args']:
                                comprueba_arg(a, None, 'call %s' % c['fn'])
                            diagnosticos.append(Diagnostico(nro, 'IR093',
                                'call indirecto %s sin firma_fn' % c['fn']))
                            continue
                    if not fs:
                        if slots.get(c['fn']) != 'fn':
                            diagnosticos.append(Diagnostico(nro, 'IR073', 'funcion no declarada: %s' % c['fn']))
                            continue
                        fs = firmas_fn.get(c['fn'])
                        if not fs:
                            for a in c['args']:
                                comprueba_arg(a, None, 'call %s' % c['fn'])
                            diagnosticos.append(Diagnostico(nro, 'IR093',
                                'call indirecto %s sin firma_fn' % c['fn']))
                            continue
                    if c.get('dest') and fs['ret'] == 'void':
                        diagnosticos.append(Diagnostico(nro, 'IR088',
                            'call %s devuelve void, no se puede asignar a %s' % (c['fn'], c['dest'])))
                    if len(c['args']) != len(fs['params']):
                        diagnosticos.append(Diagnostico(nro, 'IR074',
                            '%s espera %d argumentos, recibe %d' % (c['fn'], len(fs['params']), len(c['args']))))
                    binds = {}
                    for i, a in enumerate(c['args']):
                        ta = comprueba_arg(a, None, 'call %s' % c['fn'])
                        if i >= len(fs['params']):
                            continue
                        pt = fs['params'][i]
                        if not ta:
                            continue
                        if pt in fs['gen']:
                            if pt in binds and binds[pt] != ta:
                                diagnosticos.append(Diagnostico(nro, 'IR075',
                                    'generico %s inconsistente en %s (%s vs %s)' % (pt, c['fn'], binds[pt], ta)))
                            binds[pt] = ta
                        elif ta != pt:
                            diagnosticos.append(Diagnostico(nro, 'IR053',
                                'call %s arg %d: esperaba %s, recibe %s' % (c['fn'], i + 1, pt, ta)))
                    rt = fs['ret']
                    if rt in fs['gen']:
                        rt = binds.get(rt)
                    if c.get('dest') and rt and rt != 'void':
                        info = defs.get(c['dest'])
                        if info and info[1] and info[1] != rt:
                            diagnosticos.append(Diagnostico(nro, 'IR076',
                                'call %s devuelve %s, asignado a %s (%s)' % (c['fn'], rt, c['dest'], info[1])))
                    continue
                if op == 'global':
                    if c['fn'] not in firmas:
                        diagnosticos.append(Diagnostico(nro, 'IR092',
                            'global de funcion no declarada: %s' % c['fn']))
                    continue
                if op == 'load':
                    if c['base'] not in slots:
                        diagnosticos.append(Diagnostico(nro, 'IR077', 'load de slot no declarado: %%%s' % c['base']))
                    elif exigir_ssa:
                        diagnosticos.append(Diagnostico(nro, 'IR078',
                            'load %%%s prohibido en modo SSA' % c['base']))
                    continue
                if op == 'getindex':
                    st = tipo_base(c['base'])
                    if not _info_array_tipo(st):
                        diagnosticos.append(Diagnostico(nro, 'IR079', 'getindex sobre algo que no es array: %%%s' % c['base']))
                    else:
                        idx_txt = c['args'][0].strip()
                        n = _longitud_array(st)
                        if exigir_ssa:
                            idx = int(idx_txt) if CONST_INT.match(idx_txt) else None
                        else:
                            idx = valor_constante(idx_txt)
                        if n is not None and idx is not None:
                            if idx < 0 or idx >= n:
                                diagnosticos.append(Diagnostico(nro, 'IR095',
                                    'getindex %%%s: indice %d fuera de limites para array[%d]' % (c['base'], idx, n)))
                    comprueba_arg(c['args'][0], 'i32', 'getindex')
                    continue
                if op == 'getfield':
                    st = tipo_base(c['base'])
                    if st not in structs:
                        diagnosticos.append(Diagnostico(nro, 'IR080', 'getfield sobre algo que no es struct: %%%s' % c['base']))
                    elif c['campo'] not in structs[st]:
                        diagnosticos.append(Diagnostico(nro, 'IR081', '%s no tiene el campo %s' % (st, c['campo'])))
                    continue
                if op == 'zero':
                    if not conocido(c['tipo']):
                        diagnosticos.append(Diagnostico(nro, 'IR068',
                            'zero con tipo desconocido: %s' % c['tipo']))
                    continue
                if op in ('const', 'lee', 'loadarg'):
                    continue
                if op == 'argv':
                    comprueba_arg(c['args'][0], 'i32', 'argv')
                    continue
                if op == 'alias':
                    comprueba_arg(c['args'][0], None, 'alias')
                    continue
                if op == 'arith_f':
                    for a in c['args']:
                        comprueba_arg(a, c['tipo'], 'operacion %s' % s)
                    continue
                if op == 'neg_f':
                    comprueba_arg(c['args'][0], c['tipo'], 'negacion')
                    continue
                if op == 'cmp_f':
                    if c['pred'] not in ('lt', 'gt', 'eq', 'ne', 'le', 'ge'):
                        diagnosticos.append(Diagnostico(nro, 'IR089',
                            'predicado de comparacion flotante invalido: %s' % c['pred']))
                    for a in c['args']:
                        comprueba_arg(a, c['tipo'], 'comparacion')
                    continue
                if op == 'cast':
                    src = c['tipo'][0]
                    if c['cast_op'] == 'bitcast':
                        src = None
                    comprueba_arg(c['args'][0], src, 'cast %s' % c['cast_op'])
                    continue
                if op == 'unop':
                    if c['simbolo'] == '!':
                        comprueba_arg(c['args'][0], 'bool', '!')
                    elif c['simbolo'] == '~':
                        comprueba_arg(c['args'][0], 'i32', '~')
                    else:
                        comprueba_arg(c['args'][0], 'i32', '-')
                        if not exigir_ssa:
                            v = valor_constante(c['args'][0])
                            if v is not None and not _cabe_i32(-v):
                                diagnosticos.append(Diagnostico(nro, 'IR103',
                                    'desbordamiento aritmetico constante: -(%d)' % v))
                    continue
                if op == 'binop':
                    sim = c['simbolo']
                    va, vb = c['args']
                    if sim in ('+', '-', '*', '/', '%', '<<', '>>', '&', '|', '^'):
                        ta = comprueba_arg(va, 'i32', 'operacion %s' % sim)
                        comprueba_arg(vb, 'i32', 'operacion %s' % sim)
                        if not exigir_ssa:
                            ca, cb = valor_constante(va), valor_constante(vb)
                            if sim in ('/', '%'):
                                nombre_op = 'division' if sim == '/' else 'modulo'
                                if cb == 0:
                                    diagnosticos.append(Diagnostico(nro, 'IR101',
                                        '%s por cero constante' % nombre_op))
                                elif ca is not None and cb is not None and ca == I32_MIN and cb == -1:
                                    diagnosticos.append(Diagnostico(nro, 'IR102',
                                        'desbordamiento en %s constante' % nombre_op))
                            elif sim in ('+', '-', '*') and ca is not None and cb is not None:
                                if sim == '+':
                                    r = ca + cb
                                elif sim == '-':
                                    r = ca - cb
                                else:
                                    r = ca * cb
                                if not _cabe_i32(r):
                                    diagnosticos.append(Diagnostico(nro, 'IR103',
                                        'desbordamiento aritmetico constante: %d %s %d' % (ca, sim, cb)))
                            elif (sim in ('<<', '>>') and cb is not None
                                  and not _desplazamiento_valido(cb)):
                                diagnosticos.append(Diagnostico(nro, 'IR104',
                                    'desplazamiento fuera de rango 0..31: %s %d' % (sim, cb)))
                    elif sim in ('&&', '||'):
                        comprueba_arg(va, 'bool', 'operacion %s' % sim)
                        comprueba_arg(vb, 'bool', 'operacion %s' % sim)
                    else:
                        ta = comprueba_arg(va, None, 'comparacion %s' % sim)
                        if ta is None:
                            continue
                        comprueba_arg(vb, ta, 'comparacion %s' % sim)
                    continue

            # ---- terminador / retorno
            _, term = b.terminador()
            if term is None and b.succ == []:
                diagnosticos.append(Diagnostico(bnums[-1] if bnums else f['linea'], 'IR084',
                                                'bloque %s sin terminador' % b.nombre))
            elif (term and re.match(r'^brfalse ', term)
                  and b is cfg.bloques[-1]):
                diagnosticos.append(Diagnostico(bnums[-1] if bnums else f['linea'], 'IR091',
                                                'brfalse sin bloque de caida en %s' % b.nombre))

        # ---- dominancia de usos
        for b in cfg.bloques:
            if b.nombre not in alcanzables:
                continue
            bnums = b.numeros
            for idx, s in enumerate(b.lineas):
                nro = bnums[idx] if idx < len(bnums) else f['linea']
                c = _clasificar(s)
                if not c:
                    continue
                usados = list(c.get('args', []))
                if c['op'] in ('getfield', 'getindex', 'setfield', 'setindex'):
                    usados.append('%' + c['base'])
                if c['op'] == 'call' and c['fn'].startswith('%'):
                    usados.append(c['fn'])
                for a in usados:
                    a = a.strip()
                    if not a.startswith('%'):
                        continue
                    info = defs.get(a)
                    if not info or info[1] is None:
                        continue
                    db, didx = info[0], info[2]
                    if c['op'] == 'phi':
                        continue  # comprobado por predecesor
                    if db == b.nombre:
                        if didx >= idx:
                            diagnosticos.append(Diagnostico(nro, 'IR082',
                                'uso de %s antes de su definicion en %s' % (a, b.nombre)))
                    elif db not in dom.get(b.nombre, set()):
                        diagnosticos.append(Diagnostico(nro, 'IR083',
                            'definicion de %s (%s) no domina su uso en %s' % (a, db, b.nombre)))
        # ret (o panic) presente en funciones no void
        if f['ret'] != 'void':
            hay_ret = any(any(re.match(r'^(?:ret\s+|panic\s+)', s) for s in b.lineas)
                          for b in cfg.bloques if b.nombre in alcanzables)
            if not hay_ret:
                diagnosticos.append(Diagnostico(f['linea'], 'IR085',
                                                'funcion %s -> %s sin ningun ret' % (nombre, f['ret'])))
        # roturas de CFG
        for b in cfg.bloques:
            for s in b.succ:
                if s not in mapa_bloques:
                    nro = b.numeros[-1] if b.numeros else f['linea']
                    diagnosticos.append(Diagnostico(nro, 'IR086', 'sucesor inexistente %s' % s))
    return diagnosticos


def exige_ir_valida(texto, exigir_ssa=False):
    diags = verificar_ir(texto, exigir_ssa=exigir_ssa)
    if diags:
        raise ErrorIR(diags)
    return True


if __name__ == '__main__':
    ruta = sys.argv[1] if len(sys.argv) > 1 else None
    datos = open(ruta, encoding='utf-8').read() if ruta else sys.stdin.read()
    exigir = '--ssa' in sys.argv
    ds = verificar_ir(datos, exigir_ssa=exigir)
    if ds:
        for d in ds:
            print(d)
        raise SystemExit(1)
    print('IR VALIDA' + (' (SSA)' if exigir else ''))
