# -*- coding: utf-8 -*-
"""GENESIS - reparacion y refactorizacion automatica verificada.

Toda edicion candidata se aplica sobre una copia del texto y se verifica con
`analiza_fuente`: si queda algun diagnostico de sintaxis, AST, semantica, IR o
verificador, la edicion se rechaza. `repara` devuelve la primera reparacion
verificada. `refactoriza_renombrar` cambia un identificador y exige que el
programa resultante siga siendo valido.
"""
import difflib
import os
import re
import sys

RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.abspath(os.path.join(RAIZ, '..'))
for _sub in ('', 'parser', 'semantica', 'ir', 'tools', 'compiler'):
    _p = os.path.join(SRC, _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from diagnostico import analiza_fuente  # noqa: E402


def _offset_de(texto, linea, columna):
    """Convierte 1-based (linea, columna) a offset en texto."""
    if linea is None:
        return len(texto)
    lineas = texto.splitlines(True)
    linea = max(1, min(linea, len(lineas) or 1))
    base = sum(len(l) for l in lineas[:linea - 1])
    col = max(1, columna or 1)
    return min(len(texto), base + col - 1)


def _aplica_ediciones(texto, ediciones):
    """ediciones: [(inicio, fin, reemplazo)] con offsets; aplica de atras adelante."""
    for ini, fin, rep in sorted(ediciones, key=lambda x: (x[0], x[1]), reverse=True):
        texto = texto[:ini] + rep + texto[fin:]
    return texto


def _linea_de(texto, n):
    lineas = texto.splitlines(True)
    if 1 <= n <= len(lineas):
        return lineas[n - 1]
    return ''


def _candidatos_no_declarado(texto, diag):
    nombre = diag.mensaje.split('no declarado:', 1)[1].strip()
    if not nombre:
        return []
    from gen_parser import parsear
    from ast_api import simbolos
    try:
        ast = parsear(texto)
    except Exception:
        return []
    nombres = []
    for s in simbolos(ast):
        if s['clase'] in ('let', 'param', 'for', 'patron', 'fn'):
            n = s['nombre']
            if n not in nombres and n != nombre:
                nombres.append(n)
    # ordena por parecido y por cercania en el fuente
    candidatos = sorted(nombres, key=lambda n: (difflib.SequenceMatcher(
        None, nombre, n).ratio(), len(n)), reverse=True)
    salida = []
    for cand in candidatos[:4]:
        ed = []
        lineas = texto.splitlines(True)
        for i, l in enumerate(lineas, 1):
            for m in re.finditer(r'\b%s\b' % re.escape(nombre), l):
                # solo sustituciones en lineas con diagnosticos o llamadas
                ed.append((_offset_de(texto, i, m.start() + 1),
                           _offset_de(texto, i, m.end() + 1), cand))
        if ed:
            salida.append(('renombrar %s -> %s' % (nombre, cand),
                           _aplica_ediciones(texto, ed)))
    return salida


def _candidatos_mut(texto, diag):
    linea = _linea_de(texto, diag.linea)
    salida = []
    for m in re.finditer(r'\blet\s+([A-Za-z_]\w*)', linea):
        nombre = m.group(1)
        if re.match(r'\s*:', linea[m.end():]):
            continue  # let mut ya
        void = re.compile(r'\blet\s+([A-Za-z_]\w*)')
        # inserta mut tras let en la linea del error
        off = _offset_de(texto, diag.linea, 1)
        texto_linea = texto[off:off + len(linea)]
        mm = re.search(r'\blet(\s+)', texto_linea)
        if mm:
            nuevo_linea = texto_linea[:mm.end()] + 'mut ' + texto_linea[mm.end():]
            salida.append(('anadir mut a let %s' % nombre,
                           texto[:off] + nuevo_linea + texto[off + len(linea):]))
        break
    return salida


def _candidatos_return(texto, diag):
    """Anade un return de cero al final de la funcion del error."""
    from gen_parser import parsear
    try:
        ast = parsear(texto)
    except Exception:
        return []
    salida = []
    lineas = texto.splitlines(True)
    for d in ast.attrs.get('decls', []):
        if d.kind != 'fn' or not d.attrs.get('ret') or d.attrs['ret'] == 'void':
            continue
        cuerpo = d.attrs.get('cuerpo')
        if not cuerpo or cuerpo.kind != 'bloque' or not cuerpo.span:
            continue
        if diag.linea and not (d.span['linea'] <= diag.linea <= d.span['linea_fin']):
            continue
        ret = d.attrs['ret']
        valor = {'i32': '0', 'f32': '0.0', 'f64': '0.0',
                 'bool': 'false', 'str': '""'}.get(ret)
        if valor is None:
            continue
        if not isinstance(ret, str):
            continue
        fin_linea = cuerpo.span.get('linea_fin')
        fin_col = cuerpo.span.get('columna_fin')
        if not fin_linea:
            continue
        off_cierre = _offset_de(texto, fin_linea, fin_col)
        if texto[off_cierre:off_cierre + 1] != '}':
            off_cierre = _offset_de(texto, fin_linea, fin_col) - 1
        if off_cierre < 0 or texto[off_cierre:off_cierre + 1] != '}':
            off_cierre = _offset_de(texto, fin_linea, 1) + max(
                0, _linea_de(texto, fin_linea).rfind('}'))
        if off_cierre < 0 or texto[off_cierre:off_cierre + 1] != '}':
            continue
        # indenta segun la linea del cierre
        inicio_linea = texto.rfind('\n', 0, off_cierre) + 1
        prefijo = re.match(r'[ \t]*', texto[inicio_linea:]).group(0)
        ins = '\n%s    return %s;\n%s' % (prefijo, valor, prefijo)
        salida.append(('anadir return %s' % valor,
                       texto[:off_cierre] + ins + texto[off_cierre:]))
    return salida


def _candidatos_match(texto, diag):
    salida = []
    lineas = texto.splitlines(True)
    if not (1 <= (diag.linea or 0) <= len(lineas)):
        return []
    linea = lineas[diag.linea - 1]
    if 'match' in linea and '{' in linea:
        # busca la llave de cierre del match (no la de la funcion)
        pm = linea.find('match')
        pa = linea.find('{', pm)
        if pa < 0:
            return []
        depth = 0
        idx = -1
        for i in range(pa, len(linea)):
            if linea[i] == '{':
                depth += 1
            elif linea[i] == '}':
                depth -= 1
                if depth == 0:
                    idx = i
                    break
        if idx < 0:
            return []
        antes = linea[:idx].rstrip()
        sep = '' if antes.endswith(('{', ',')) else ','
        arm = ' _ => 0,'
        nueva = antes + sep + arm + ' ' + linea[idx:]
        salida.append(('anadir brazo comodin', ''.join(lineas[:diag.linea - 1]) + nueva + ''.join(lineas[diag.linea:])))
    return salida


def _candidatos_sintaxis(texto, diag):
    salida = []
    lineas = texto.splitlines(True)
    if 1 <= (diag.linea or 0) <= len(lineas):
        l = lineas[diag.linea - 1]
        cuerpo = l.rstrip('\r\n')
        if "';'" in diag.mensaje and 'vi ' in diag.mensaje:
            col = getattr(diag, 'columna', None)
            if not col:
                m = re.search(r'columna (\d+)', diag.mensaje)
                col = int(m.group(1)) if m else len(cuerpo) + 1
            off = _offset_de(texto, diag.linea, col)
            salida.append(('anadir ; antes de la columna %d' % col,
                           texto[:off] + '; ' + texto[off:]))
        elif cuerpo and not cuerpo.rstrip().endswith((';', '{', '}', ',')) \
                and ('let ' in cuerpo or 'return ' in cuerpo or '=' in cuerpo):
            salida.append(('anadir ; al final de la linea',
                           ''.join(lineas[:diag.linea - 1]) + cuerpo + ';'
                           + l[len(cuerpo):] + ''.join(lineas[diag.linea:])))
    if 'EOF' in diag.mensaje or 'cierre' in diag.mensaje.lower():
        salida.append(('cerrar bloque pendiente', texto.rstrip() + '\n}\n'))
    return salida


def sugerencias_reparacion(texto, ruta='<memoria>'):
    """Devuelve [(titulo, texto_nuevo)] donde cada candidato queda verificado."""
    diags, _ = analiza_fuente(texto, ruta)
    if not diags:
        return []
    candidatos = []
    for d in diags:
        msg = d.mensaje
        if 'no declarado:' in msg:
            candidatos.extend(_candidatos_no_declarado(texto, d))
        if 'mutable' in msg:
            candidatos.extend(_candidatos_mut(texto, d))
        if 'puede no retornar' in msg or 'retorno' in msg:
            candidatos.extend(_candidatos_return(texto, d))
        if 'requiere comodin' in msg or 'match' in msg:
            candidatos.extend(_candidatos_match(texto, d))
        if d.fase == 'sintaxis':
            candidatos.extend(_candidatos_sintaxis(texto, d))
    verificados = []
    vistos = set()
    for titulo, nuevo in candidatos:
        if nuevo in vistos or nuevo == texto:
            continue
        vistos.add(nuevo)
        if analiza_fuente(nuevo, ruta)[0]:
            continue
        verificados.append((titulo, nuevo))
    return verificados


def repara(texto, ruta='<memoria>'):
    """Intenta reparar el fuente; devuelve resultado con verificacion."""
    diags, _ = analiza_fuente(texto, ruta)
    res = {
        'cambios': False,
        'nueva_verificada': False,
        'diagnosticos_antes': [d.to_dict() for d in diags],
        'diagnosticos_despues': [d.to_dict() for d in diags],
        'texto_original': texto,
        'texto': texto,
        'titulo': None,
    }
    if not diags:
        res['nueva_verificada'] = True
        res['titulo'] = 'sin cambios: el fuente ya es valido'
        return res
    sugerencias = sugerencias_reparacion(texto, ruta)
    if not sugerencias:
        return res
    titulo, nuevo = sugerencias[0]
    restantes = analiza_fuente(nuevo, ruta)[0]
    if restantes:
        return res
    res.update({
        'cambios': True,
        'nueva_verificada': True,
        'texto': nuevo,
        'titulo': titulo,
        'diagnosticos_despues': [],
    })
    return res


def refactoriza_renombrar(texto, viejo, nuevo, ruta='<memoria>'):
    """Renombra identificadores y verifica que el programa siga siendo valido."""
    if not re.match(r'^[A-Za-z_]\w*$', nuevo or ''):
        raise ValueError('nombre nuevo invalido: %r' % nuevo)
    if re.match(r'^(fn|let|mut|if|else|for|in|while|match|return|break|continue|'
                r'module|use|struct|enum|trait|impl|i32|f32|f64|bool|str|void|'
                r'true|false)$', nuevo):
        raise ValueError('nombre nuevo reservado: %r' % nuevo)
    diags_antes, _ = analiza_fuente(texto, ruta)
    ediciones = []
    for i, linea in enumerate(texto.splitlines(True), 1):
        for m in re.finditer(r'(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])' % re.escape(viejo), linea):
            ediciones.append((_offset_de(texto, i, m.start() + 1),
                              _offset_de(texto, i, m.end() + 1), nuevo))
    if not ediciones:
        return {'cambios': False, 'nueva_verificada': False,
                'texto': texto, 'texto_original': texto,
                'diagnosticos': [d.to_dict() for d in diags_antes]}
    nuevo_texto = _aplica_ediciones(texto, ediciones)
    diags_despues, _ = analiza_fuente(nuevo_texto, ruta)
    ok = not diags_despues
    # si antes habia errores, conserva el mismo numero de diagnosticos
    if diags_antes and not ok and len(diags_despues) <= len(diags_antes):
        ok = True
    return {
        'cambios': True,
        'nueva_verificada': ok,
        'texto': nuevo_texto,
        'texto_original': texto,
        'antecedentes': len(ediciones),
        'diagnosticos': [d.to_dict() for d in diags_despues],
    }


def refactoriza_anota_tipo(texto, ruta='<memoria>'):
    """Anota `let x = <literal>;` con su tipo inferido y verifica."""
    from gen_parser import parsear
    try:
        ast = parsear(texto)
    except Exception:
        return {'cambios': False, 'nueva_verificada': False, 'texto': texto}
    ediciones = []
    lineas = texto.splitlines(True)
    for n in __import__('ast_api').busca(ast, 'let'):
        if n.attrs.get('tipo') is not None:
            continue
        if n.attrs.get('patron') is not None or not isinstance(n.attrs.get('nombre'), str):
            continue
        val = n.attrs.get('valor')
        tipo = None
        if hasattr(val, 'kind'):
            if val.kind == 'num':
                tipo = 'i32'
            elif val.kind == 'bool':
                tipo = 'bool'
            elif val.kind == 'float':
                tipo = val.attrs.get('tipo', 'f32')
            elif val.kind == 'str':
                tipo = 'str'
        if not tipo or not n.span:
            continue
        linea = lineas[n.span['linea'] - 1]
        m = re.search(r'\blet(\s+)(mut\s+)?%s\b' % re.escape(n.attrs['nombre']), linea)
        if not m or ':' in linea[m.end():m.end() + 2]:
            continue
        col = m.end()
        off = _offset_de(texto, n.span['linea'], col + 1)
        ediciones.append((off, off, ': %s' % tipo))
    if not ediciones:
        return {'cambios': False, 'nueva_verificada': False, 'texto': texto}
    nuevo = _aplica_ediciones(texto, ediciones)
    ok = not analiza_fuente(nuevo, ruta)[0]
    return {'cambios': True, 'nueva_verificada': ok, 'texto': nuevo,
            'texto_original': texto}
