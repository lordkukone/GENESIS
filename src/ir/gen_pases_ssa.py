# -*- coding: utf-8 -*-
"""GENESIS - pases reales de optimizacion sobre IR SSA textual.

Pases incluidos:
  - `sccp_ssa` (alias `propaga_constantes_ssa`): propagacion esparsa de
    constantes condicional (SCCP) sobre el CFG, plegado de `brfalse` con
    condicion constante y eliminacion de bloques inalcanzables y de entradas
    `phi` de predecesores muertos.
  - `cse_ssa`: eliminacion de subexpresiones comunes (CSE/GVN) usando el
    arbol dominador; conserva el orden de panicos porque solo reutiliza una
    expresion identica que ya domina el uso.
  - `resumen_ssa`: estadisticas simples (lineas, bloques, phis, alias, ramas)
    para pruebas y benchmarks.

Los pases devuelven `(texto_ssa, numero_de_cambios)` y no requieren efectos;
el llamador debe verificar la SSA resultante.
"""
import re

from gen_tipos_ir import I32_MIN, cabe_i32, div_entera
from gen_cfg import construir_cfg

_RE_FN = re.compile(r'^\s*fn\s+(\w+)\((.*?)\)\s*->\s*([^\s{]+)\s*\{')
_RE_ASIG = re.compile(r'^(%t\d+)\s*=\s*(.*)$')
_RE_CONST = re.compile(r'^const\s+(-?\d+)$')
_RE_BOOLCONST = re.compile(r'^boolconst\s+([01])$')
_RE_BIN = re.compile(r'^(\S+)\s+(-?\d+|%[\w]+),\s*(-?\d+|%[\w]+)$')
_RE_UN = re.compile(r'^(-|!|~)\s*(%[\w]+)$')
_RE_ALIAS = re.compile(r'^alias\s+(%[\w]+)$')
_RE_PHI = re.compile(r'^phi\s+(\S+)\s+(.+)$')
_RE_BRFALSE = re.compile(r'^brfalse\s+(.+),\s*(\.[\w]+)$')
_RE_JUMP = re.compile(r'^jump\s+(\.[\w]+)$')
_RE_LABEL = re.compile(r'^(\.[\w]+):$')
_RE_GET = re.compile(r'^getfield\s+(%[\w]+),\s*(\w+)$')

_OPS_BIN_ENTEROS = {
    '+', '-', '*', '/', '%', '<<', '>>', '&', '|', '^',
    '==', '!=', '<', '>', '<=', '>=', '&&', '||',
    'add', 'sub', 'mul', 'div', 'mod', 'shl', 'ashr',
}
_OPS_BIN_BOOL = {'==', '!=', '<', '>', '<=', '>=', '&&', '||'}
_OPS_CONMUTATIVOS = {
    '+', '*', '&', '|', '^', '==', '!=', '&&', '||', 'add', 'mul',
}
_OPS_CSE = {
    '+', '-', '*', '/', '%', '<<', '>>', '&', '|', '^',
    '==', '!=', '<', '>', '<=', '>=', '&&', '||',
    'add', 'sub', 'mul', 'div', 'mod', 'shl', 'ashr',
}
_RE_FBIN_CSE = re.compile(r'^([fd])(add|sub|mul|div)\s+([^,]+),\s*(.+)$')
_RE_FCMP_CSE = re.compile(r'^([fd])cmp_(\w+)\s+([^,]+),\s*(.+)$')
_RE_FUN_CSE = re.compile(r'^(fneg|dneg)\s+(.+)$')
_RE_CAST_CSE = re.compile(
    r'^(sitofp_f32|sitofp_f64|fptosi_f32|fptosi_f64|fpext|fptrunc|bitcast)\s+(.+)$')
_RE_CALL = re.compile(r'^call\s+\w+\(.*\)$', re.S)

_UNDEF = ('u',)
_OVER = ('o',)


def _join(a, b):
    if a is None or a[0] == 'u':
        return b if b is not None else _UNDEF
    if b is None or b[0] == 'u':
        return a
    if a[0] == 'o' or b[0] == 'o':
        return _OVER
    if a[0] == 'c' and b[0] == 'c':
        if a[1] == b[1] and a[2] == b[2]:
            return a
        return _OVER
    return _OVER


def _eval_bin(op, a, b):
    try:
        if op in ('+', 'add'):
            r = a + b
        elif op in ('-', 'sub'):
            r = a - b
        elif op in ('*', 'mul'):
            r = a * b
        elif op in ('/', 'div'):
            if b == 0 or (a == I32_MIN and b == -1):
                return None
            r = div_entera(a, b)
        elif op in ('%', 'mod'):
            if b == 0 or (a == I32_MIN and b == -1):
                return None
            r = a - div_entera(a, b) * b
        elif op in ('<<', 'shl'):
            if not 0 <= b <= 31:
                return None
            r = a << b
        elif op in ('>>', 'ashr'):
            if not 0 <= b <= 31:
                return None
            r = a >> b
        elif op == '&':
            r = a & b
        elif op == '|':
            r = a | b
        elif op == '^':
            r = a ^ b
        elif op == '&&':
            return 1 if (a and b) else 0
        elif op == '||':
            return 1 if (a or b) else 0
        elif op == '==':
            return 1 if a == b else 0
        elif op == '!=':
            return 1 if a != b else 0
        elif op == '<':
            return 1 if a < b else 0
        elif op == '>':
            return 1 if a > b else 0
        elif op == '<=':
            return 1 if a <= b else 0
        elif op == '>=':
            return 1 if a >= b else 0
        else:
            return None
    except (OverflowError, ValueError):
        return None
    return r if cabe_i32(r) else None


def _nombres_params(header):
    m = _RE_FN.match(header)
    if not m or not m.group(2).strip():
        return set()
    res = set()
    for p in m.group(2).split(','):
        if ':' in p:
            res.add(p.split(':', 1)[0].strip())
    return res


def _procesa_funciones(texto, transforma):
    lineas = texto.splitlines()
    salida = []
    i = 0
    cambios = 0
    while i < len(lineas):
        if lineas[i].strip().startswith('fn '):
            header = lineas[i]
            cuerpo = []
            j = i + 1
            while j < len(lineas) and lineas[j].strip() != '}':
                cuerpo.append(lineas[j])
                j += 1
            nuevas, c = transforma(header, cuerpo)
            cambios += c
            salida.append(header)
            salida.extend(nuevas)
            if j < len(lineas):
                salida.append(lineas[j])
            i = j + 1
            continue
        salida.append(lineas[i])
        i += 1
    return '\n'.join(salida), cambios


def _lineas_cuerpo(cuerpo):
    return [l.strip() for l in cuerpo
            if l.strip() and not l.strip().startswith((';', '#'))]


def _operando(ref, valores):
    ref = ref.strip()
    if re.match(r'^-?\d+$', ref):
        return ('c', int(ref), 'i32')
    if ref in valores:
        return valores[ref]
    if re.match(r'^%t\d+$', ref):
        return _UNDEF
    if ref in ('true', 'false'):
        return ('c', 1 if ref == 'true' else 0, 'bool')
    if ref.startswith('%'):
        return _OVER
    return _OVER


def _eval_sccp_linea(s, valores):
    """Devuelve (destino, valor) para una asignacion SSA, o (None, None)."""
    m = _RE_ASIG.match(s)
    if not m:
        return None, None
    dest, resto = m.group(1), m.group(2).strip()
    mc = _RE_CONST.match(resto)
    if mc:
        return dest, ('c', int(mc.group(1)), 'i32')
    mb = _RE_BOOLCONST.match(resto)
    if mb:
        return dest, ('c', int(mb.group(1)), 'bool')
    ma = _RE_ALIAS.match(resto)
    if ma:
        return dest, _operando(ma.group(1), valores)
    mp = _RE_PHI.match(resto)
    if mp:
        return dest, ('phi', mp.group(1), mp.group(2))
    mun = _RE_UN.match(resto)
    if mun:
        op, ref = mun.group(1), mun.group(2)
        v = _operando(ref, valores)
        if v[0] == 'u':
            return dest, _UNDEF
        if v[0] == 'o':
            return dest, _OVER
        x = v[1]
        if op == '-':
            if not cabe_i32(-x):
                return dest, _OVER
            return dest, ('c', -x, 'i32')
        if op == '~':
            if not cabe_i32(~x):
                return dest, _OVER
            return dest, ('c', ~x, 'i32')
        if op == '!':
            return dest, ('c', 0 if x else 1, 'bool')
        return dest, _OVER
    mbin = _RE_BIN.match(resto)
    if mbin and mbin.group(1) in _OPS_BIN_ENTEROS:
        op, ra, rb = mbin.group(1), mbin.group(2), mbin.group(3)
        va, vb = _operando(ra, valores), _operando(rb, valores)
        if va[0] == 'u' or vb[0] == 'u':
            return dest, _UNDEF
        if va[0] == 'o' or vb[0] == 'o':
            return dest, _OVER
        r = _eval_bin(op, va[1], vb[1])
        if r is None:
            return dest, _OVER
        tipo = 'bool' if op in _OPS_BIN_BOOL else 'i32'
        return dest, ('c', r, tipo)
    # fconst/dconst/call/getindex/setindex/getfield/zero/etc.: definido pero
    # desconocido para el reticulado entero.
    return dest, _OVER


def _categorias_efecto(cfg, inicio):
    """Categorias de efectos presentes en el subgrafo alcanzable desde inicio."""
    if inicio is None or inicio not in cfg.mapa:
        return set()
    cats = set()
    vistos = {inicio}
    pila = [inicio]
    while pila:
        b = cfg.mapa[pila.pop()]
        for s in b.lineas:
            if re.search(r'\bcall\s+', s):
                cats.add('call')
            if s.startswith(('panic ', 'assert ')):
                cats.add('panico')
            if s.startswith(('println ', 'printf ', 'lee ')):
                cats.add('io')
            if s.startswith(('argv ', 'lee ')):
                cats.add('entorno')
            if s.startswith('gpu_'):
                cats.add('gpu')
        for d in b.succ:
            if d in cfg.mapa and d not in vistos:
                vistos.add(d)
                pila.append(d)
    return cats


def _transforma_sccp(header, cuerpo):
    params = _nombres_params(header)
    lineas = _lineas_cuerpo(cuerpo)
    if not lineas:
        return [l for l in cuerpo], 0
    cfg = construir_cfg(lineas)
    bloques = cfg.mapa
    valores = {}
    for p in params:
        valores['%' + p] = _OVER
    ejecutables = set()
    if cfg.entrada is not None:
        ejecutables.add(cfg.entrada)
    aristas = set()
    cambio = True
    vueltas = 0
    while cambio and vueltas < 500:
        cambio = False
        vueltas += 1
        for b in cfg.bloques:
            if b.nombre not in ejecutables:
                continue
            # phis: solo entradas de aristas ejecutables
            for s in b.lineas:
                m = _RE_ASIG.match(s)
                if not m:
                    continue
                dest, resto = m.group(1), m.group(2).strip()
                mp = _RE_PHI.match(resto)
                if not mp:
                    continue
                entradas = []
                for par in mp.group(2).split(','):
                    if ':' not in par:
                        continue
                    pred, val = [x.strip() for x in par.split(':', 1)]
                    if (pred, b.nombre) in aristas:
                        entradas.append(_operando(val, valores))
                if not entradas:
                    cand = _UNDEF
                else:
                    cand = entradas[0]
                    for x in entradas[1:]:
                        cand = _join(cand, x)
                nuevo = _join(valores.get(dest, _UNDEF), cand)
                if valores.get(dest, _UNDEF) != nuevo:
                    valores[dest] = nuevo
                    cambio = True
            # instrucciones
            for s in b.lineas:
                dest, cand = _eval_sccp_linea(s, valores)
                if dest is None or cand[0] == 'phi':
                    continue
                nuevo = _join(valores.get(dest, _UNDEF), cand)
                if valores.get(dest, _UNDEF) != nuevo:
                    valores[dest] = nuevo
                    cambio = True
            # terminador: aristas ejecutables (tambien la caida sin terminador)
            _, term = b.terminador()
            destinos = list(b.succ)
            if term is not None:
                mb = _RE_BRFALSE.match(term)
                if mb:
                    cond = _operando(mb.group(1), valores)
                    objetivo = mb.group(2)
                    succ = list(b.succ)
                    caida = succ[1] if len(succ) > 1 else (
                        succ[0] if len(succ) == 1 and succ[0] == objetivo else None)
                    if cond[0] == 'c':
                        if cond[1] != 0:
                            destinos = [caida] if caida else []
                        else:
                            destinos = [objetivo]
                    elif cond[0] == 'o':
                        destinos = list(succ)
                    else:
                        destinos = []
                else:
                    mj = _RE_JUMP.match(term)
                    if mj:
                        destinos = [mj.group(1)] if mj.group(1) in bloques else []
                    # ret/panic: cfg ya deja b.succ vacio
            for d in destinos:
                if d in bloques and (b.nombre, d) not in aristas:
                    aristas.add((b.nombre, d))
                    cambio = True
                if d in bloques and d not in ejecutables:
                    ejecutables.add(d)
                    cambio = True
    # --- transformacion de lineas por bloque
    transformadas = {b.nombre: list(b.lineas) for b in cfg.bloques}
    cambios = 0
    for b in cfg.bloques:
        if b.nombre not in ejecutables:
            continue
        nuevas = []
        for s in transformadas[b.nombre]:
            mb = _RE_BRFALSE.match(s)
            if mb:
                cond = _operando(mb.group(1), valores)
                objetivo = mb.group(2)
                if cond[0] == 'c':
                    succ = list(b.succ)
                    caida = succ[1] if len(succ) > 1 else (
                        succ[0] if len(succ) == 1 and succ[0] == objetivo else None)
                    if cond[1] != 0:
                        destino = caida
                    else:
                        destino = objetivo
                    if destino is not None:
                        if cond[1] != 0:
                            kept_succ, removed_succ = caida, objetivo
                        else:
                            kept_succ, removed_succ = objetivo, caida
                        # Conservar efectos/pánico que el analisis AST ve en
                        # la rama muerta (p.ej. call falla() dentro de if false).
                        cats_rem = _categorias_efecto(cfg, removed_succ)
                        cats_kept = _categorias_efecto(cfg, kept_succ)
                        if 'call' in cats_rem or (cats_rem - cats_kept):
                            destino = None
                    if destino is not None:
                        nueva = 'jump ' + destino
                        if nueva != s:
                            cambios += 1
                        nuevas.append(nueva)
                        continue
            dest, cand = _eval_sccp_linea(s, valores)
            if dest is not None:
                v = valores.get(dest, _UNDEF)
                if v[0] == 'c':
                    nueva = '%s = %s %d' % (
                        dest, 'boolconst' if v[2] == 'bool' else 'const', v[1])
                    if nueva != s:
                        cambios += 1
                    nuevas.append(nueva)
                    continue
            if dest is not None and cand and cand[0] == 'c':
                nueva = '%s = %s %d' % (
                    dest, 'boolconst' if cand[2] == 'bool' else 'const', cand[1])
                if nueva != s:
                    cambios += 1
                nuevas.append(nueva)
                continue
            nuevas.append(s)
        transformadas[b.nombre] = nuevas
    # --- reconstruir para recalcular CFG, quitar bloques muertos y limpiar phis
    inter = []
    for b in cfg.bloques:
        if b.nombre != 'entry':
            inter.append(b.nombre + ':')
        inter.extend(transformadas[b.nombre])
    cfg2 = construir_cfg(inter)
    alcanzables = set(cfg2.alcanzables())
    mfn = _RE_FN.match(header)
    ret_tipo = mfn.group(3) if mfn else 'void'
    if ret_tipo != 'void':
        hay_ret = any(
            any(re.match(r'^ret(\s|$)', x) for x in b.lineas)
            for b in cfg2.bloques if b.nombre in alcanzables)
        if not hay_ret:
            # El verificador exige un ret estructural en funciones no void.
            # Si plegar la rama dejaria la funcion sin ret (p.ej. while true),
            # conservamos la forma original de esta funcion.
            return [l for l in cuerpo], 0
    for b in cfg2.bloques:
        if b.nombre not in alcanzables:
            cambios += len(b.lineas)
    salida = []
    for b in cfg2.bloques:
        if b.nombre not in alcanzables:
            continue
        preds = {p for p in b.pred if p in alcanzables}
        nuevas = []
        for s in b.lineas:
            mp = _RE_PHI.match(s.split('=', 1)[1].strip()) if '=' in s else None
            if mp and _RE_ASIG.match(s):
                dest = _RE_ASIG.match(s).group(1)
                entradas = []
                for par in mp.group(2).split(','):
                    if ':' not in par:
                        continue
                    pred, val = [x.strip() for x in par.split(':', 1)]
                    if pred in preds:
                        entradas.append((pred, val))
                if len(entradas) != len(mp.group(2).split(',')):
                    cambios += 1
                if len(entradas) == 1:
                    val = entradas[0][1]
                    if re.match(r'^%[\w]+$', val):
                        nuevas.append('%s = alias %s' % (dest, val))
                    elif re.match(r'^-?\d+$', val):
                        nuevas.append('%s = const %s' % (dest, val))
                    else:
                        nuevas.append(s)
                    continue
                if len(entradas) == 0:
                    continue
                nueva = '%s = phi %s %s' % (
                    dest, mp.group(1),
                    ', '.join('%s: %s' % (p, v) for p, v in entradas))
                if nueva != s:
                    cambios += 1
                nuevas.append(nueva)
                continue
            nuevas.append(s)
        if b.nombre != 'entry':
            salida.append(b.nombre + ':')
        salida.extend('    ' + l for l in nuevas)
    return salida, cambios


def sccp_ssa(texto):
    """Propagacion esparsa de constantes condicional sobre SSA."""
    return _procesa_funciones(texto, _transforma_sccp)


propaga_constantes_ssa = sccp_ssa


def _clave_expresion(s):
    """Devuelve (clave, destino) si la linea es una expresion CSE-able."""
    m = _RE_ASIG.match(s)
    if not m:
        return None, None
    dest, resto = m.group(1), m.group(2).strip()
    if resto.startswith('alias '):
        return None, None
    if re.match(r'^phi\s', resto) or _RE_CALL.match(resto):
        return None, None
    if re.match(r'^(const|boolconst|fconst|dconst)\s', resto):
        return ('lit', resto), dest
    if re.match(r'^getindex\s', resto) or re.match(r'^setindex\s', resto) \
            or re.match(r'^setfield\s', resto):
        return None, None
    if re.match(r'^zero\s', resto) or re.match(r'^make_closure\s', resto) \
            or re.match(r'^global\s', resto) or re.match(r'^lee\s', resto) \
            or re.match(r'^loadarg\s', resto):
        return None, None
    mg = _RE_GET.match(resto)
    if mg:
        return ('getfield', mg.group(1), mg.group(2)), dest
    mun = _RE_UN.match(resto)
    if mun:
        return ('un', mun.group(1), mun.group(2)), dest
    mbin = _RE_BIN.match(resto)
    if mbin and mbin.group(1) in _OPS_CSE:
        op, a, b = mbin.group(1), mbin.group(2), mbin.group(3)
        for x in (a, b):
            if not (re.match(r'^-?\d+$', x) or re.match(r'^%\w+$', x)):
                return None, None
        if op in _OPS_CONMUTATIVOS and b < a:
            a, b = b, a
        return ('bin', op, a, b), dest
    mfb = _RE_FBIN_CSE.match(resto)
    if mfb:
        return ('fbin', mfb.group(1), mfb.group(2),
                mfb.group(3).strip(), mfb.group(4).strip()), dest
    mfc = _RE_FCMP_CSE.match(resto)
    if mfc:
        return ('fcmp', mfc.group(1), mfc.group(2),
                mfc.group(3).strip(), mfc.group(4).strip()), dest
    mfu = _RE_FUN_CSE.match(resto)
    if mfu:
        return ('fun', mfu.group(1), mfu.group(2).strip()), dest
    mca = _RE_CAST_CSE.match(resto)
    if mca:
        return ('cast', mca.group(1), mca.group(2).strip()), dest
    mst = re.match(r'^streq\s+(.+)$', resto)
    if mst:
        return ('streq', mst.group(1).strip()), dest
    return None, None


def _transforma_cse(header, cuerpo):
    lineas = _lineas_cuerpo(cuerpo)
    if not lineas:
        return [l for l in cuerpo], 0
    cfg = construir_cfg(lineas)
    dom = cfg.dominadores()
    idom = cfg.idom(dom)
    hijos = cfg.arbol_dominador(dom, idom)
    nuevas = {b.nombre: list(b.lineas) for b in cfg.bloques}
    cambios = 0

    def recorre(nombre, disponibles):
        nonlocal cambios
        mapa = dict(disponibles)
        lista = nuevas.get(nombre)
        if lista is None:
            return
        for idx, s in enumerate(lista):
            clave, dest = _clave_expresion(s)
            if clave is None:
                continue
            if clave in mapa:
                lista[idx] = '%s = alias %s' % (dest, mapa[clave])
                cambios += 1
            else:
                mapa[clave] = dest
        for h in hijos.get(nombre, []):
            recorre(h, mapa)

    if cfg.entrada in dom:
        recorre(cfg.entrada, {})
    salida = []
    for b in cfg.bloques:
        if b.nombre != 'entry':
            salida.append(b.nombre + ':')
        salida.extend('    ' + l for l in nuevas[b.nombre])
    return salida, cambios


def cse_ssa(texto):
    """Eliminacion de subexpresiones comunes dominadas en SSA."""
    return _procesa_funciones(texto, _transforma_cse)


def resumen_ssa(texto):
    """Cuenta lineas de instruccion, bloques, phis, alias, ramas y saltos."""
    r = {'lineas': 0, 'bloques': 0, 'phis': 0, 'alias': 0,
         'ramas': 0, 'saltos': 0, 'funciones': 0, 'llamadas': 0}
    for raw in (texto or '').splitlines():
        s = raw.strip()
        if not s or s.startswith((';', '#')) or s == '}':
            continue
        if s.startswith('fn '):
            r['funciones'] += 1
            continue
        if re.match(r'^\.[\w]+:$', s):
            r['bloques'] += 1
            continue
        r['lineas'] += 1
        if ' = phi ' in s:
            r['phis'] += 1
        elif ' = alias ' in s:
            r['alias'] += 1
        elif s.startswith('brfalse '):
            r['ramas'] += 1
        elif s.startswith('jump '):
            r['saltos'] += 1
        if re.search(r'\bcall\s+\w+\(', s):
            r['llamadas'] += 1
    return r
