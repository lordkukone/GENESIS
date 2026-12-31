# -*- coding: utf-8 -*-
"""GENESIS - construccion de SSA con nodos phi sobre la IR de slots.

Pipeline:
  1) CFG de la funcion (gen_cfg)
  2) dominadores, idom y fronteras de dominancia
  3) insercion de phi en las fronteras de cada slot promovido
  4) renombrado sobre el arbol dominador (Cytron)
  5) salida: IR SSA sin slots, load ni store. Los agregados (structs y arrays)
     se actualizan con setfield/setindex funcionales que devuelven un valor SSA;
     los valores fn se llaman indirectamente con `call %valor(...)`; los
     valores sin inicializar se materializan con `%t = zero <tipo>`.

API:
    ssa = a_ssa(ir_texto)
    exige_ir_valida(ssa, exigir_ssa=True)
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_cfg import construir_cfg, es_etiqueta  # noqa: E402
from gen_tipos_ir import info_array_ir  # noqa: E402

RE_FN = re.compile(r'^fn (\w+)\((.*?)\) -> ([^\s{]+) \{$')
RE_SLOT = re.compile(r'^slot (\w+) %(\w+)$')
RE_SLOT_ARRAY = re.compile(r'^slot array (\w+)\[(\d+)\] %(\w+)$')
RE_STORE = re.compile(r'^store %(\w+), (.+)$')
RE_LOAD = re.compile(r'^(%t\d+) = load %(\w+)$')
RE_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|(%t\d+)')
RE_FIRMA_FN = re.compile(r'^firma_fn (\w+):')
RE_FIRMA_FN_SIG = re.compile(r'^firma_fn (\w+): (.+)$')
RE_GETFIELD = re.compile(r'^(%t\d+) = getfield %(\w+), (\w+)$')
RE_GETINDEX = re.compile(r'^(%t\d+) = getindex %(\w+), (.+)$')
RE_SETFIELD = re.compile(r'^(?:(%t\d+) = )?setfield %(\w+), (\w+), (.+)$')
RE_SETINDEX = re.compile(r'^(?:(%t\d+) = )?setindex %(\w+), ([^,]+), (.+)$')
RE_CALL = re.compile(r'^(?:(%t\d+) = )?call (\w+)\((.*)\)$')


def _valor_cero(tipo):
    if tipo in ('f32', 'f64'):
        return '0.0'
    if tipo == 'str':
        return 'null'
    if tipo == 'bool':
        return 'false'
    if tipo.startswith('ref__'):
        return 'null'
    return '0'


def _ssa_func(header, cuerpo, structs, funciones):
    mf = RE_FN.match(header.strip())
    params = []
    if mf.group(2).strip():
        for p in mf.group(2).split(','):
            pn, pt = [x.strip() for x in p.split(':', 1)]
            params.append((pn, pt))
    params_tipo = {pn: pt for pn, pt in params}
    params_nombres = set(params_tipo)
    lineas = [s.strip() for s in cuerpo if s.strip() and not s.strip().startswith((';', '#'))]
    if lineas and es_etiqueta(lineas[0]) and lineas[0].startswith('.'):
        # bloque de entrada = cabecera de bucle: crear preheader explicito
        lineas = ['jump ' + lineas[0][:-1]] + lineas
    cfg = construir_cfg(lineas)
    alcanzables = set(cfg.alcanzables())
    dom = cfg.dominadores(alcanzables)
    idom = cfg.idom(dom)
    df = cfg.fronteras(dom, idom)
    hijos = cfg.arbol_dominador(dom, idom)

    # --- declaraciones de slots y firmas de valores fn
    slots_decl = {}
    for s in lineas:
        ms = RE_SLOT_ARRAY.match(s)
        if ms:
            slots_decl[ms.group(3)] = 'array__%s__%s' % (ms.group(1), ms.group(2))
            continue
        ms = RE_SLOT.match(s)
        if ms:
            slots_decl[ms.group(2)] = ms.group(1)
    firmas_slots = {}
    for s in lineas:
        mfs = RE_FIRMA_FN_SIG.match(s)
        if mfs:
            firmas_slots[mfs.group(1)] = mfs.group(2).strip()

    # numeracion nueva de temporales
    max_t = 0
    for mt in RE_TOKEN.finditer('\n'.join(lineas)):
        if mt.group(1):
            max_t = max(max_t, int(mt.group(1)[2:]))
    contador = [max_t]

    def nuevo_temp():
        contador[0] += 1
        return '%%t%d' % contador[0]

    def es_agregado(tipo):
        return bool(tipo) and (tipo in structs or bool(info_array_ir(tipo)))

    def tipo_campo(tbase, campo):
        return structs.get(tbase, {}).get(campo, 'i32')

    def tipo_elem(tbase):
        info = info_array_ir(tbase)
        return info[0] if info else 'i32'

    # --- bloques que definen cada slot (store y mutaciones de agregados)
    def_blocks = {s: set() for s in slots_decl}
    for b in cfg.bloques:
        for s in b.lineas:
            ms = RE_STORE.match(s)
            if ms and ms.group(1) in def_blocks:
                def_blocks[ms.group(1)].add(b.nombre)
                continue
            mfset = re.match(r'^(?:%t\d+ = )?(?:setfield|setindex) %(\w+)', s)
            if mfset and mfset.group(1) in def_blocks:
                def_blocks[mfset.group(1)].add(b.nombre)

    # --- insercion de phis (Cytron)
    phis = {}   # bloque -> lista de dict {dest, tipo, slot, entradas}
    for slot in slots_decl:
        defs = {db for db in def_blocks[slot] if db in alcanzables}
        if not defs:
            continue
        has_phi = set()
        work = sorted(defs)
        while work:
            b = work.pop()
            for d in sorted(df.get(b, ())):
                if d not in alcanzables or d in has_phi:
                    continue
                reales = [p for p in cfg.mapa[d].pred if p in alcanzables]
                if len(reales) < 2:
                    continue
                has_phi.add(d)
                phis.setdefault(d, []).append({
                    'dest': nuevo_temp(), 'tipo': slots_decl[slot],
                    'slot': slot, 'entradas': []})
                if d not in defs:
                    work.append(d)

    # --- renombrado sobre el arbol dominador
    tipos_val = {'%' + pn: pt for pn, pt in params}
    ceros = {}
    zeros_lineas = []
    firmas_generadas = {}
    firmas_emitidas = set()
    firmas_alias = {}
    stacks = {slot: [None] for slot in slots_decl}
    sustitucion = {}

    def inicial(slot):
        if slot in ceros:
            return ceros[slot]
        tipo = slots_decl[slot]
        if es_agregado(tipo) or tipo == 'fn':
            t = nuevo_temp()
            ceros[slot] = t
            zeros_lineas.append((t, tipo))
            tipos_val[t] = tipo
            return t
        return _valor_cero(tipo)

    def resolver(v):
        v = v.strip()
        vistos = set()
        while v in sustitucion and v not in vistos:
            vistos.add(v)
            v = sustitucion[v]
        return v

    def sustituir(linea):
        return RE_TOKEN.sub(lambda m: m.group(0) if m.group(1) is None else resolver(m.group(1)), linea)

    def tipo_de_base(base):
        if base in slots_decl:
            return slots_decl[base]
        if base in params_tipo:
            return params_tipo[base]
        v = '%' + base
        if v in tipos_val:
            return tipos_val[v]
        if v in sustitucion:
            t = resolver(v)
            return tipos_val.get(t)
        return None

    def valor_actual(base):
        if base in slots_decl:
            v = stacks[base][-1]
            if v is None:
                v = inicial(base)
            return v
        if base in params_nombres:
            return '%' + base
        return resolver('%' + base)

    def resuelve_idx(txt):
        txt = txt.strip()
        if txt.startswith('%') or (txt.startswith('%t') and re.match(r'^%t\d+$', txt)):
            return resolver(txt)
        return txt

    salida_bloques = {}

    def renombra(bnombre):
        b = cfg.mapa[bnombre]
        largos = {k: len(v) for k, v in stacks.items()}
        undo = []
        for phi in phis.get(bnombre, []):
            stacks[phi['slot']].append(phi['dest'])
        emitidas = []
        for s in b.lineas:
            if RE_SLOT.match(s) or RE_SLOT_ARRAY.match(s):
                continue
            mff = RE_FIRMA_FN.match(s)
            if mff:
                nombre_f = mff.group(1)
                if nombre_f in slots_decl:
                    continue
                nombre_f = firmas_alias.get(nombre_f, nombre_f)
                if nombre_f in firmas_emitidas:
                    continue
                firmas_emitidas.add(nombre_f)
                emitidas.append(re.sub(r'^firma_fn \w+:', 'firma_fn %s:' % nombre_f, s))
                continue
            ms = RE_STORE.match(s)
            if ms:
                slot = ms.group(1)
                if slot in slots_decl:
                    val = resolver(ms.group(2).strip())
                    stacks[slot].append(val)
                    continue
                emitidas.append(sustituir(s))
                continue
            ml = RE_LOAD.match(s)
            if ml:
                destino, base = ml.group(1), ml.group(2)
                if base in slots_decl:
                    undo.append((destino, sustitucion.get(destino)))
                    val = resolver(valor_actual(base))
                    sustitucion[destino] = val
                    if slots_decl.get(base) == 'fn' and val.startswith('%t'):
                        firmas_alias[destino.lstrip('%')] = val.lstrip('%')
                    continue
                if base in params_nombres:
                    undo.append((destino, sustitucion.get(destino)))
                    sustitucion[destino] = '%' + base
                    continue
                emitidas.append(sustituir(s))
                continue
            mfset = RE_SETFIELD.match(s)
            if mfset:
                dest_orig = mfset.group(1)
                base, campo, val_txt = mfset.group(2), mfset.group(3), mfset.group(4)
                val = resolver(val_txt.strip())
                if base in slots_decl:
                    base_val = valor_actual(base)
                    new = nuevo_temp()
                    emitidas.append('%s = setfield %s, %s, %s' % (new, base_val, campo, val))
                    tipos_val[new] = slots_decl[base]
                    stacks[base].append(new)
                    continue
                base_val = valor_actual(base)
                bt = tipo_de_base(base)
                if dest_orig:
                    emitidas.append('%s = setfield %s, %s, %s' % (dest_orig, base_val, campo, val))
                    if bt:
                        tipos_val[dest_orig] = bt
                else:
                    new = nuevo_temp()
                    emitidas.append('%s = setfield %s, %s, %s' % (new, base_val, campo, val))
                    if bt:
                        tipos_val[new] = bt
                continue
            miset = RE_SETINDEX.match(s)
            if miset:
                dest_orig = miset.group(1)
                base, idx_txt, val_txt = miset.group(2), miset.group(3), miset.group(4)
                idx = resuelve_idx(idx_txt)
                val = resolver(val_txt.strip())
                if base in slots_decl:
                    base_val = valor_actual(base)
                    new = nuevo_temp()
                    emitidas.append('%s = setindex %s, %s, %s' % (new, base_val, idx, val))
                    tipos_val[new] = slots_decl[base]
                    stacks[base].append(new)
                    continue
                base_val = valor_actual(base)
                bt = tipo_de_base(base)
                if dest_orig:
                    emitidas.append('%s = setindex %s, %s, %s' % (dest_orig, base_val, idx, val))
                    if bt:
                        tipos_val[dest_orig] = bt
                else:
                    new = nuevo_temp()
                    emitidas.append('%s = setindex %s, %s, %s' % (new, base_val, idx, val))
                    if bt:
                        tipos_val[new] = bt
                continue
            mgf = RE_GETFIELD.match(s)
            if mgf:
                destino, base, campo = mgf.group(1), mgf.group(2), mgf.group(3)
                base_val = valor_actual(base)
                emitidas.append('%s = getfield %s, %s' % (destino, base_val, campo))
                bt = tipo_de_base(base)
                if bt:
                    tipos_val[destino] = tipo_campo(bt, campo)
                continue
            mgi = RE_GETINDEX.match(s)
            if mgi:
                destino, base, idx_txt = mgi.group(1), mgi.group(2), mgi.group(3)
                base_val = valor_actual(base)
                idx = resuelve_idx(idx_txt)
                emitidas.append('%s = getindex %s, %s' % (destino, base_val, idx))
                bt = tipo_de_base(base)
                if bt:
                    tipos_val[destino] = tipo_elem(bt)
                continue
            mc = RE_CALL.match(s)
            if mc:
                destino, target, args_txt = mc.group(1), mc.group(2), mc.group(3)
                args = [resolver(a.strip()) for a in args_txt.split(',') if a.strip()]
                target_emit = target
                if target not in funciones and target in slots_decl:
                    target_emit = valor_actual(target)
                    sig = firmas_slots.get(target)
                    nombre_val = target_emit.lstrip('%')
                    if sig and re.match(r'^t\d+$', nombre_val):
                        firmas_generadas[nombre_val] = sig
                elif target not in funciones and target in params_nombres:
                    target_emit = '%' + target
                pref = ('%s = ' % destino) if destino else ''
                emitidas.append('%scall %s(%s)' % (pref, target_emit, ', '.join(args)))
                continue
            emitidas.append(sustituir(s))
        # operandos de phi en los sucesores (estado al final del bloque)
        for succ in b.succ:
            if succ not in cfg.mapa or succ not in alcanzables:
                continue
            for phi in phis.get(succ, []):
                val = stacks[phi['slot']][-1]
                if val is None:
                    val = inicial(phi['slot'])
                phi['entradas'].append((bnombre, resolver(val)))
        salida_bloques[bnombre] = emitidas
        for succ in hijos.get(bnombre, []):
            renombra(succ)
        # restaurar estado
        for k in list(stacks):
            del stacks[k][largos.get(k, 0):]
        for k, old in reversed(undo):
            if old is None:
                sustitucion.pop(k, None)
            else:
                sustitucion[k] = old

    if cfg.entrada in alcanzables:
        renombra(cfg.entrada)

    # --- ensamblar la funcion
    out = [header]
    for b in cfg.bloques:
        if b.nombre not in alcanzables:
            continue
        if b.nombre != 'entry':
            out.append(b.nombre + ':')
        for phi in phis.get(b.nombre, []):
            entradas = ', '.join('%s: %s' % (pred, val) for pred, val in phi['entradas'])
            out.append('    %s = phi %s %s' % (phi['dest'], phi['tipo'], entradas))
        if b.nombre == cfg.entrada:
            for t, tipo in zeros_lineas:
                out.append('    %s = zero %s' % (t, tipo))
            for nombre_f, sig in firmas_generadas.items():
                if nombre_f in firmas_emitidas:
                    continue
                firmas_emitidas.add(nombre_f)
                out.append('    firma_fn %s: %s' % (nombre_f, sig))
        for ln in salida_bloques.get(b.nombre, []):
            out.append('    ' + ln)
    out.append('}')
    out.append('')
    return out


def a_ssa(ir_texto):
    structs = {}
    funciones = set()
    for raw in ir_texto.splitlines():
        s = raw.strip()
        ms = re.match(r'^struct (\w+) \{ (.*) \}$', s)
        if ms:
            campos = {}
            if ms.group(2).strip():
                for par in ms.group(2).split(','):
                    if ':' in par:
                        cn, ct = [x.strip() for x in par.split(':', 1)]
                        campos[cn] = ct
            structs[ms.group(1)] = campos
        mf = re.match(r'^fn (\w+)\(', s)
        if mf:
            funciones.add(mf.group(1))
    lineas = ir_texto.splitlines()
    out = []
    i = 0
    while i < len(lineas):
        s = lineas[i].strip()
        if s.startswith('fn '):
            header = lineas[i]
            cuerpo = []
            j = i + 1
            while j < len(lineas) and lineas[j].strip() != '}':
                cuerpo.append(lineas[j])
                j += 1
            out.extend(_ssa_func(header, cuerpo, structs, funciones))
            i = j + 1
            continue
        out.append(lineas[i])
        i += 1
    return '\n'.join(out)


if __name__ == '__main__':
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'parser'))
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'semantica'))
    from gen_parser import parsear_archivo
    from gen_tipos import analiza
    from gen_ir import a_ir
    ast = parsear_archivo(sys.argv[1])
    analiza(ast)
    ir = a_ir(ast)
    print(a_ssa(ir))
