# -*- coding: utf-8 -*-
"""Enlazado de modulos con espacios de nombres para el AST de GENESIS.

Cada modulo declara un espacio de nombres (`module nombre;`). Los simbolos
exportados de un modulo se resuelven por su nombre local y, si hay colision
entre modulos, se les asigna un nombre plano `ns__nombre`. Las referencias
cualificadas `ns::miembro` se resuelven solo contra modulos importados (o el
propio modulo) y se reescriben al nombre plano. Las referencias sin cualificar
buscan primero el modulo actual y despues sus importaciones directas; si dos
modulos importados exportan el mismo nombre se informa de ambiguedad.
"""
from gen_parser import Nodo

CLAVES_TIPO = ('tipo', 'ret', 'tipo_ret', 'tipo_operando', 'tipo_retorno',
               'tipo_valor', 'tipo_var', 'tipo_struct', 'anotacion')


def _decl_nombre(d):
    return d.attrs.get('nombre')


def tabla_enlace(ast):
    """Devuelve (simbolos, planos, importaciones, raiz) sin mutar el AST."""
    raiz = ast.attrs.get('modulo_raiz') or ''
    modulos = ast.attrs.get('modulos') or []
    if not raiz and modulos:
        raiz = modulos[0].get('ns', '')
    importaciones = {}
    for m in modulos:
        ns = m.get('ns', '')
        destinos = []
        for imp in m.get('imports') or []:
            dns = imp.get('ns', '')
            if dns and dns not in destinos:
                destinos.append(dns)
        importaciones[ns] = destinos
    simbolos = {}
    for d in ast.attrs.get('decls') or []:
        if d.kind not in ('fn', 'const', 'struct', 'enum', 'trait'):
            continue
        ns = d.attrs.get('_modulo_ns') or raiz
        nombre = _decl_nombre(d)
        if not nombre:
            continue
        if d.kind == 'fn' and nombre == 'main' and ns != raiz:
            continue
        simbolos.setdefault(ns, {})
        if nombre not in simbolos[ns]:
            simbolos[ns][nombre] = d.kind
    usos = {}
    for ns, syms in simbolos.items():
        for nombre in syms:
            usos[nombre] = usos.get(nombre, 0) + 1
    planos = {}
    for ns, syms in simbolos.items():
        for nombre in syms:
            if ns == raiz:
                plano = nombre
            elif usos.get(nombre, 0) > 1:
                plano = ns + '__' + nombre
            else:
                plano = nombre
            planos[(ns, nombre)] = plano
    return simbolos, planos, importaciones, raiz


def _resolver_cualificado(q, nombre, info, nodo, ErrorTipos, solo_tipo=False):
    simbolos, planos, importaciones, raiz, ns_actual = info
    if q not in simbolos and q not in importaciones:
        raise ErrorTipos('modulo desconocido: %s' % q, nodo=nodo)
    if q != ns_actual and q not in importaciones.get(ns_actual, []):
        raise ErrorTipos('modulo no importado: %s' % q, nodo=nodo)
    if nombre not in simbolos.get(q, {}):
        raise ErrorTipos('no declarado: %s::%s' % (q, nombre), nodo=nodo)
    return planos[(q, nombre)]


def _resolver_simple(nombre, info, nodo, ErrorTipos, solo_tipo=False,
                     genericos=()):
    simbolos, planos, importaciones, raiz, ns_actual = info
    if nombre in genericos:
        return nombre
    locales = simbolos.get(ns_actual, {})
    if nombre in locales:
        return planos[(ns_actual, nombre)]
    candidatos = []
    for ims in importaciones.get(ns_actual, []):
        if nombre in simbolos.get(ims, {}):
            candidatos.append(ims)
    if len(candidatos) == 1:
        return planos[(candidatos[0], nombre)]
    if len(candidatos) > 1:
        raise ErrorTipos('nombre ambiguo: %s (modulos %s)' % (
            nombre, ', '.join(sorted(candidatos))), nodo=nodo)
    return nombre


def _resuelve_tipo(t, info, nodo, ErrorTipos, genericos=()):
    if isinstance(t, str):
        if '::' in t:
            q, nombre = t.split('::', 1)
            if '::' in nombre:
                nombre = nombre.split('::', 1)[0]
            return _resolver_cualificado(q, nombre, info, nodo, ErrorTipos, True)
        return _resolver_simple(t, info, nodo, ErrorTipos, True, genericos)
    if isinstance(t, dict):
        out = {}
        for k, v in t.items():
            if k in ('base', 'array', 'ref'):
                out[k] = _resuelve_tipo(v, info, nodo, ErrorTipos, genericos)
            elif k == 'generico' and isinstance(v, (list, tuple)):
                out[k] = [_resuelve_tipo(x, info, nodo, ErrorTipos, genericos)
                          for x in v]
            else:
                out[k] = v
        return out
    if isinstance(t, tuple):
        if t and t[0] == 'tuple':
            return ('tuple', tuple(_resuelve_tipo(x, info, nodo, ErrorTipos,
                                                   genericos) for x in t[1]))
        if t and t[0] == 'fn':
            return ('fn', _resuelve_tipo(t[1], info, nodo, ErrorTipos, genericos),
                    tuple(_resuelve_tipo(x, info, nodo, ErrorTipos, genericos)
                          for x in t[2]))
        return t
    return t


def _nombres_patron(pat):
    out = set()
    if isinstance(pat, str):
        if pat not in ('_', 'None') and pat and pat[0].isalpha():
            out.add(pat)
        return out
    if isinstance(pat, tuple):
        if pat and pat[0] == 'tuplepat':
            for b in pat[1]:
                out |= _nombres_patron(b)
        elif pat and pat[0] == 'structpat':
            for _, b in pat[2]:
                out |= _nombres_patron(b)
        elif pat and pat[0] == 'enum':
            for b in pat[4]:
                out |= _nombres_patron(b)
        elif len(pat) == 2 and isinstance(pat[0], str) and isinstance(pat[1], str):
            out.add(pat[1])
    return out


def _nombres_ligados(nodo, out):
    if isinstance(nodo, Nodo):
        if nodo.kind in ('fn', 'lambda'):
            for p in nodo.attrs.get('params') or []:
                out.add(p.attrs['nombre'])
        elif nodo.kind in ('let', 'mut'):
            if nodo.attrs.get('nombre'):
                out.add(nodo.attrs['nombre'])
            pat = nodo.attrs.get('patron')
            if pat is not None:
                out |= _nombres_patron(pat)
        elif nodo.kind == 'for':
            out.add(nodo.attrs['var'])
        for v in nodo.attrs.values():
            _nombres_ligados(v, out)
    elif isinstance(nodo, (list, tuple)):
        for x in nodo:
            if isinstance(x, (Nodo, list, tuple)):
                _nombres_ligados(x, out)


def enlaza_modulos(ast, ErrorTipos):
    """Enlaza espacios de nombres y referencias del AST de varios modulos."""
    modulos = ast.attrs.get('modulos') or []
    if len(modulos) <= 1:
        return tabla_enlace(ast)
    simbolos, planos, importaciones, raiz = tabla_enlace(ast)
    # 1) renombrar declaraciones con colision
    for d in ast.attrs.get('decls') or []:
        if d.kind not in ('fn', 'const', 'struct', 'enum', 'trait'):
            continue
        ns = d.attrs.get('_modulo_ns') or raiz
        nombre = _decl_nombre(d)
        if not nombre or (d.kind == 'fn' and nombre == 'main' and ns != raiz):
            continue
        plano = planos.get((ns, nombre), nombre)
        if plano != nombre:
            d.attrs['nombre'] = plano
    # 2) reescribir tipos, referencias y patrones de cada declaracion
    for d in ast.attrs.get('decls') or []:
        if d.kind == 'module' or d.kind == 'use':
            continue
        ns = d.attrs.get('_modulo_ns') or raiz
        info = (simbolos, planos, importaciones, raiz, ns)
        ligados = set()
        _nombres_ligados(d, ligados)

        def resolver_tipo(t, nodo, genericos=()):
            return _resuelve_tipo(t, info, nodo, ErrorTipos, genericos)

        def res_nombre(nombre, nodo, genericos=()):
            return _resolver_simple(nombre, info, nodo, ErrorTipos,
                                    genericos=genericos)

        def enlaza_pat(pat, nodo, genericos=()):
            if isinstance(pat, tuple) and pat:
                if pat[0] == 'tuplepat':
                    binds = tuple(enlaza_pat(b, nodo, genericos) for b in pat[1])
                    return ('tuplepat', binds, pat[2])
                if pat[0] == 'structpat':
                    nm = res_nombre(pat[1], nodo, genericos)
                    binds = tuple((cn, enlaza_pat(b, nodo, genericos))
                                  for cn, b in pat[2])
                    return ('structpat', nm, binds, pat[3])
                if pat[0] == 'enum':
                    en = res_nombre(pat[1], nodo, genericos)
                    binds = tuple(enlaza_pat(b, nodo, genericos) for b in pat[4])
                    return ('enum', en, pat[2], pat[3], binds)
            return pat

        def walk(n, genericos=()):
            if isinstance(n, Nodo):
                k = n.kind
                if k == 'id':
                    nm = n.attrs.get('nombre', '')
                    if nm and nm not in ligados:
                        n.attrs['nombre'] = res_nombre(nm, n, genericos)
                    return n
                if k == 'enumvar':
                    q = n.attrs.get('enum', '')
                    mi = n.attrs.get('variante', '')
                    if q in simbolos or q in importaciones:
                        if q != ns and q not in importaciones.get(ns, []):
                            raise ErrorTipos('modulo no importado: %s' % q,
                                             nodo=n)
                        plano = _resolver_cualificado(
                            q, mi, info, n, ErrorTipos)
                        return Nodo('id', span=n.span, nombre=plano)
                    else:
                        # Puede ser un tipo enum local/importado.
                        if q not in ligados:
                            q2 = res_nombre(q, n, genericos)
                            if q2 in simbolos.get(ns, {}) or any(
                                    q2 in simbolos.get(ims, {})
                                    for ims in importaciones.get(ns, [])):
                                n.attrs['enum'] = q2
                    return n
                if k == 'campo':
                    n.attrs['base'] = walk(n.attrs.get('base'), genericos)
                    return n
                if k == 'structlit':
                    n.attrs['tipo'] = walk(n.attrs.get('tipo'), genericos)
                    n.attrs['campos'] = [
                        (cn, walk(v, genericos))
                        for cn, v in n.attrs.get('campos') or []]
                    return n
                if k == 'llamada':
                    n.attrs['fn'] = walk(n.attrs.get('fn'), genericos)
                    n.attrs['args'] = [walk(a, genericos)
                                       for a in n.attrs.get('args') or []]
                    return n
                if k == 'match':
                    n.attrs['valor'] = walk(n.attrs.get('valor'), genericos)
                    brazos = []
                    for pat, cue in n.attrs.get('brazos') or []:
                        pat2 = enlaza_pat(pat, n, genericos)
                        brazos.append((pat2, walk(cue, genericos)))
                    n.attrs['brazos'] = brazos
                    return n
                if k in ('fn', 'lambda'):
                    gens = tuple((n.attrs.get('genericos') or []) +
                                 list(genericos))
                    for p in n.attrs.get('params') or []:
                        if 'tipo' in p.attrs:
                            p.attrs['tipo'] = resolver_tipo(
                                p.attrs.get('tipo'), p, gens)
                        if 'patron' in p.attrs and p.attrs['patron'] is not None:
                            p.attrs['patron'] = enlaza_pat(
                                p.attrs['patron'], p, gens)
                    if 'ret' in n.attrs:
                        n.attrs['ret'] = resolver_tipo(
                            n.attrs.get('ret'), n, gens)
                    n.attrs['cuerpo'] = walk(n.attrs.get('cuerpo'), gens)
                    return n
                if k in ('struct', 'enum', 'trait'):
                    gens = tuple((n.attrs.get('genericos') or []) +
                                 list(genericos))
                    if k == 'struct':
                        n.attrs['campos'] = [
                            (cn, resolver_tipo(t, n, gens))
                            for cn, t in n.attrs.get('campos') or []]
                    elif k == 'enum':
                        for v in n.attrs.get('variantes') or []:
                            v.attrs['campos'] = [
                                (cn, resolver_tipo(t, v, gens))
                                for cn, t in v.attrs.get('campos') or []]
                    else:
                        n.attrs['metodos'] = [walk(m, gens)
                                              for m in n.attrs.get('metodos') or []]
                    return n
                if k == 'impl':
                    gens = tuple((n.attrs.get('genericos') or []) +
                                 list(genericos))
                    if n.attrs.get('rasgo'):
                        n.attrs['rasgo'] = resolver_tipo(
                            n.attrs['rasgo'], n, gens)
                    n.attrs['tipo'] = resolver_tipo(n.attrs.get('tipo'), n, gens)
                    n.attrs['metodos'] = [walk(m, gens)
                                          for m in n.attrs.get('metodos') or []]
                    return n
                for clave in list(n.attrs.keys()):
                    val = n.attrs[clave]
                    if clave in CLAVES_TIPO and not isinstance(val, Nodo):
                        n.attrs[clave] = resolver_tipo(val, n, genericos)
                    elif isinstance(val, Nodo):
                        n.attrs[clave] = walk(val, genericos)
                    elif isinstance(val, list):
                        n.attrs[clave] = [
                            walk(x, genericos) if isinstance(x, Nodo) else x
                            for x in val]
                return n
            return n

        walk(d)
    return simbolos, planos, importaciones, raiz
