# -*- coding: utf-8 -*-
"""GENESIS - construccion de SSA con nodos phi sobre la IR de slots.

Pipeline:
  1) CFG de la funcion (gen_cfg)
  2) dominadores, idom y fronteras de dominancia
  3) insercion de phi en las fronteras de cada slot escalar
  4) renombrado sobre el arbol dominador (Cytron)
  5) salida: IR SSA con nodos `%tN = phi <tipo> .L1: %v1, .L2: %v2`
     y sin load/store de slots escalares. Los slots de valor de structs,
     arrays y fn (sin acceso por campos/indices ni llamada indirecta directa)
     tambien se promueven; los agregados mutados en memoria siguen con slots

API:
    ssa = a_ssa(ir_texto)
    exige_ir_valida(ssa, exigir_ssa=True)
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_cfg import construir_cfg, es_etiqueta  # noqa: E402

RE_FN = re.compile(r'^fn (\w+)\((.*?)\) -> ([^\s{]+) \{$')
RE_SLOT = re.compile(r'^slot (\w+) %(\w+)$')
RE_STORE = re.compile(r'^store %(\w+), (.+)$')
RE_LOAD = re.compile(r'^(%t\d+) = load %(\w+)$')
RE_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|(%t\d+)')
RE_FIRMA_FN = re.compile(r'^firma_fn (\w+):')


def _valor_cero(tipo):
    if tipo in ('f32', 'f64'):
        return '0.0'
    if tipo == 'str':
        return 'null'
    if tipo == 'bool':
        return 'false'
    return '0'


def _ssa_func(header, cuerpo, structs):
    mf = RE_FN.match(header.strip())
    params = []
    if mf.group(2).strip():
        for p in mf.group(2).split(','):
            pn, pt = [x.strip() for x in p.split(':', 1)]
            params.append((pn, pt))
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

    # --- slots escalares promovibles
    params_nombres = {pn for pn, _ in params}
    slots_decl = {}
    for s in lineas:
        ms = RE_SLOT.match(s)
        if ms:
            slots_decl[ms.group(2)] = ms.group(1)

    # Usos que obligan a mantener el slot en memoria: base de campo/indice,
    # destino de llamada indirecta o slot interno p_<param>.
    no_promovibles = {'p_' + pn for pn in params_nombres}
    for s in lineas:
        mb = re.match(r'^(?:%t\d+ = )?(?:getindex|setindex|getfield|setfield) %(\w+)', s)
        if mb:
            no_promovibles.add(mb.group(1))
        mc = re.match(r'^(?:%t\d+ = )?call (\w+)\(', s)
        if mc:
            no_promovibles.add(mc.group(1))

    # Un slot de valor agregado/fn debe inicializarse en la entrada antes de
    # cualquier load; si no, permanece en memoria como hasta ahora.
    pos_store = {}
    pos_load = {}
    for idx, s in enumerate(cfg.mapa[cfg.entrada].lineas):
        ms = RE_STORE.match(s)
        if ms:
            pos_store.setdefault(ms.group(1), idx)
        ml = RE_LOAD.match(s)
        if ml:
            pos_load.setdefault(ml.group(2), idx)

    scalars = {}
    for nom, tipo in slots_decl.items():
        if tipo not in structs and tipo != 'fn':
            scalars[nom] = tipo
        elif (nom not in no_promovibles and nom in pos_store
              and pos_load.get(nom, len(cfg.mapa[cfg.entrada].lineas) + 1)
              > pos_store[nom]):
            scalars[nom] = tipo

    # numeracion nueva de temporales
    max_t = 0
    for mt in RE_TOKEN.finditer('\n'.join(lineas)):
        if mt.group(1):
            max_t = max(max_t, int(mt.group(1)[2:]))
    contador = [max_t]

    def nuevo_temp():
        contador[0] += 1
        return '%%t%d' % contador[0]

    # --- bloques que definen cada slot
    def_blocks = {s: set() for s in scalars}
    for b in cfg.bloques:
        for s in b.lineas:
            ms = RE_STORE.match(s)
            if ms and ms.group(1) in def_blocks:
                def_blocks[ms.group(1)].add(b.nombre)

    # --- insercion de phis (Cytron)
    phis = {}   # bloque -> lista de dict {dest, tipo, slot, entradas}
    for slot in scalars:
        defs = set(db for db in def_blocks[slot] if db in alcanzables)
        if not defs:
            continue
        has_phi = set()
        work = set(defs)
        while work:
            b = work.pop()
            for d in df.get(b, ()):
                if d not in alcanzables or d in has_phi:
                    continue
                reales = [p for p in cfg.mapa[d].pred if p in alcanzables]
                if len(reales) < 2:
                    continue
                has_phi.add(d)
                phis.setdefault(d, []).append({
                    'dest': nuevo_temp(), 'tipo': scalars[slot], 'slot': slot, 'entradas': []})
                if d not in defs:
                    work.add(d)

    # --- renombrado sobre el arbol dominador
    stacks = {}
    for slot, tipo in scalars.items():
        stacks[slot] = [_valor_cero(tipo)]
    for pn, pt in params:
        stacks[pn] = ['%' + pn]
    sustitucion = {}

    def resolver(v):
        v = v.strip()
        vistos = set()
        while v in sustitucion and v not in vistos:
            vistos.add(v)
            v = sustitucion[v]
        return v

    def sustituir(linea):
        return RE_TOKEN.sub(lambda m: m.group(0) if m.group(1) is None else resolver(m.group(1)), linea)

    salida_bloques = {}

    def renombra(bnombre):
        b = cfg.mapa[bnombre]
        largos = {k: len(v) for k, v in stacks.items()}
        undo = []
        for phi in phis.get(bnombre, []):
            stacks[phi['slot']].append(phi['dest'])
        emitidas = []
        for s in b.lineas:
            ms = RE_STORE.match(s)
            if ms and ms.group(1) in scalars:
                val = resolver(ms.group(2).strip())
                stacks[ms.group(1)].append(val)
                continue
            ml = RE_LOAD.match(s)
            if ml and ml.group(2) in scalars:
                destino, slot = ml.group(1), ml.group(2)
                undo.append((destino, sustitucion.get(destino)))
                sustitucion[destino] = resolver(stacks[slot][-1])
                continue
            if ml and ml.group(2) in params_nombres:
                destino, pn = ml.group(1), ml.group(2)
                undo.append((destino, sustitucion.get(destino)))
                sustitucion[destino] = resolver(stacks[pn][-1])
                continue
            mslot = RE_SLOT.match(s)
            if mslot and mslot.group(2) in scalars:
                continue
            mff = RE_FIRMA_FN.match(s)
            if mff and mff.group(1) in scalars:
                continue
            emitidas.append(sustituir(s))
        # operandos de phi en los sucesores (estado al final del bloque)
        for succ in b.succ:
            if succ not in cfg.mapa or succ not in alcanzables:
                continue
            for phi in phis.get(succ, []):
                val = resolver(stacks[phi['slot']][-1])
                phi['entradas'].append((bnombre, val))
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
        for ln in salida_bloques.get(b.nombre, []):
            out.append('    ' + ln)
    out.append('}')
    out.append('')
    return out


def a_ssa(ir_texto):
    structs = set(re.findall(r'^struct (\w+)', ir_texto, re.M))
    structs.update(re.findall(r'\barray__\w+', ir_texto))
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
            out.extend(_ssa_func(header, cuerpo, structs))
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
