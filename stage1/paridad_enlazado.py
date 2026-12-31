# -*- coding: utf-8 -*-
"""Paridad de espacios de nombres y enlazado de modulos de Stage1.

Usa los casos `enlace_*` de stage1/casos_modulos/_indice.txt y compara contra
el oraculo Python (parsear_archivo + tabla_enlace/enlaza_modulos + analiza +
a_ir):
- cargador_modulos.gen: NS, IMP, SYM, FLAT y resultado ENL (OK o error exacto);
- parser.gen: S-expr del fuente enlazado o error de enlace;
- semantica.gen: resultado semantico del fuente enlazado y AST emitido;
- gen_ir.gen: IR de los AST enlazados guardados en stage1/casos_enlace_ast/;
- CLI Python: `modulos --json` y `check` con nombres planos y ambiguos.

Comando exacto: PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_enlazado.py
"""
import json
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(RAIZ, 'src')
CASOS = os.path.join(RAIZ, 'stage1', 'casos_modulos')
AST_ENL = os.path.join(RAIZ, 'stage1', 'casos_enlace_ast')
sys.path.insert(0, os.path.join(SRC, 'parser'))
sys.path.insert(0, os.path.join(SRC, 'semantica'))
sys.path.insert(0, os.path.join(SRC, 'ir'))

from gen_parser import parsear_archivo  # noqa: E402
from gen_enlace import tabla_enlace, enlaza_modulos  # noqa: E402
from gen_tipos import analiza, ErrorTipos  # noqa: E402
from gen_ir import a_ir  # noqa: E402


def _abs(rel):
    return os.path.normpath(os.path.join(RAIZ, rel))


def _rel(ruta):
    return os.path.relpath(os.path.abspath(ruta), RAIZ).replace(os.sep, '/')


def _casos():
    out = []
    with open(os.path.join(CASOS, '_indice.txt'), encoding='utf-8') as f:
        for linea in f.read().splitlines():
            linea = linea.strip()
            if not linea or linea.startswith(';'):
                continue
            p = [x.strip() for x in linea.split('|')]
            if p[0].startswith('enlace_'):
                out.append((p[0], p[1]))
    return out


def _oraculo(entrada_rel):
    ruta = _abs(entrada_rel)
    ast = parsear_archivo(ruta)
    mods = []
    for m in ast.attrs.get('modulos') or []:
        imps = [imp.get('ns', '') for imp in m.get('imports') or []
                if imp.get('ns')]
        mods.append((m.get('ns', ''), _rel(m.get('ruta', '')), imps))
    imports = []
    for m in ast.attrs.get('modulos') or []:
        for imp in m.get('imports') or []:
            if imp.get('ns'):
                imports.append((m.get('ns', ''), imp.get('ruta', ''),
                                imp.get('ns', '')))
    simbolos, planos, _, _ = tabla_enlace(ast)
    syms = sorted((ns, simbolos[ns][n], n)
                  for ns in simbolos for n in simbolos[ns])
    flats = sorted((ns, n, planos[(ns, n)])
                   for ns in simbolos for n in simbolos[ns])
    try:
        enlaza_modulos(ast, ErrorTipos)
        link = ('OK',)
    except ErrorTipos as e:
        link = ('ERR', e.codigo, e.linea or 0, e.columna or 0, e.mensaje)
    ast2 = parsear_archivo(ruta)
    try:
        analiza(ast2)
        sem = ('OK',)
    except ErrorTipos as e:
        sem = ('ERR', e.codigo, e.linea or 0, e.columna or 0, e.mensaje)
    return {
        'mods': mods, 'imports': imports, 'syms': syms, 'flats': flats,
        'link': link, 'sem': sem,
    }


def _divide(linea, n):
    p = linea.split('|')
    if len(p) < n:
        return None
    return p


def _parsea_cargador(texto):
    casos = {}
    actual = None
    for linea in texto.splitlines():
        if not linea.startswith('CM|'):
            continue
        p = linea.split('|')
        if len(p) >= 3 and p[1] == 'CASO':
            actual = p[2]
            casos[actual] = {'ns': [], 'imp': [], 'sym': [], 'flat': [],
                             'enl': None}
        elif actual is None:
            continue
        elif len(p) >= 4 and p[1] == 'NS':
            casos[actual]['ns'].append((p[2], p[3]))
        elif len(p) >= 5 and p[1] == 'IMP':
            casos[actual]['imp'].append((p[2], p[3], p[4]))
        elif len(p) >= 5 and p[1] == 'SYM':
            casos[actual]['sym'].append((p[2], p[3], p[4]))
        elif len(p) >= 5 and p[1] == 'FLAT':
            casos[actual]['flat'].append((p[2], p[3], p[4]))
        elif len(p) >= 3 and p[1] == 'ENL':
            if p[2] == 'OK':
                casos[actual]['enl'] = ('OK',)
            elif p[2] == 'ERR' and len(p) >= 7:
                casos[actual]['enl'] = ('ERR', p[3], int(p[4]), int(p[5]),
                                        '|'.join(p[6:]))
    return casos


def _parsea_sem(texto):
    casos = {}
    asts = {}
    actual_sem = None
    actual_ast = None
    for linea in texto.splitlines():
        if linea.startswith('ENL|SEM|'):
            p = linea.split('|')
            if len(p) >= 4:
                actual_sem = p[2]
                if p[3] == 'OK':
                    casos[actual_sem] = ('OK',)
                elif p[3] == 'ERR' and len(p) >= 8:
                    casos[actual_sem] = ('ERR', p[4], int(p[5]), int(p[6]),
                                         '|'.join(p[7:]))
            actual_ast = None
        elif linea.startswith('ENL|AST|CASE|'):
            actual_ast = linea.split('|', 3)[3]
            asts[actual_ast] = []
        elif actual_ast is not None and linea.startswith('AST|'):
            asts[actual_ast].append(linea)
        elif linea.startswith('ENL|'):
            actual_ast = None
    return casos, asts


def _parsea_ir(texto):
    casos = {}
    actual = None
    for linea in texto.splitlines():
        if linea.startswith('IR|CASO|'):
            actual = linea.split('|', 2)[2]
            casos[actual] = []
        elif actual is not None and linea.startswith('IR|L|'):
            casos[actual].append(linea[5:])
    return casos


def _parsea_parse(texto):
    casos = {}
    for linea in texto.splitlines():
        if not linea.startswith('ENL|PARSE|'):
            continue
        p = linea.split('|')
        if len(p) < 5:
            continue
        caso = p[2]
        if p[3] == 'OK':
            casos[caso] = ('OK', '|'.join(p[4:]))
        elif p[3] == 'ERR' and len(p) >= 7:
            casos[caso] = ('ERR', int(p[4]), int(p[5]), '|'.join(p[6:]))
    return casos


def _ejecuta(cli, prog, timeout=600):
    return subprocess.run([sys.executable, cli, 'run', '--via', 'c', prog],
                          cwd=RAIZ, capture_output=True, text=True,
                          encoding='utf-8', errors='replace', timeout=timeout)


def main():
    cli = os.path.join(RAIZ, 'src', 'tools', 'gen_cli.py')
    casos = _casos()
    fallos = 0
    pos_ok = 0
    neg_ok = 0
    errores = []

    def falla(caso, msg):
        nonlocal fallos
        fallos += 1
        errores.append('%s: %s' % (caso, msg))

    oraculos = {}
    for caso, entrada in casos:
        oraculos[caso] = _oraculo(entrada)

    # 1) Cargador: tablas de espacio de nombres y resultado de enlazado
    r = _ejecuta(cli, os.path.join(RAIZ, 'stage1', 'cargador_modulos.gen'))
    if r.returncode != 0:
        print('FALLA cargador_modulos.gen rc=%d' % r.returncode)
        print((r.stderr or '').strip()[:1000])
        return 1
    carg = _parsea_cargador(r.stdout or '')
    for caso, _ in casos:
        o = oraculos[caso]
        g = carg.get(caso)
        if g is None:
            falla(caso, 'sin salida del cargador')
            continue
        if g['ns'] != [(ns, ruta) for ns, ruta, _ in o['mods']]:
            falla(caso, 'NS %r != %r' % (
                g['ns'], [(ns, ruta) for ns, ruta, _ in o['mods']]))
        if g['imp'] != o['imports']:
            falla(caso, 'IMP %r != %r' % (g['imp'], o['imports']))
        if sorted(g['sym']) != o['syms']:
            falla(caso, 'SYM %r != %r' % (sorted(g['sym']), o['syms']))
        if sorted(g['flat']) != o['flats']:
            falla(caso, 'FLAT %r != %r' % (sorted(g['flat']), o['flats']))
        if g['enl'] != o['link']:
            falla(caso, 'ENL %r != %r' % (g['enl'], o['link']))

    # 2) Parser: fuente enlazada -> S-expr (o error de enlace)
    rp = _ejecuta(cli, os.path.join(RAIZ, 'stage1', 'parser.gen'))
    if rp.returncode != 0:
        print('FALLA parser.gen rc=%d' % rp.returncode)
        print((rp.stderr or '').strip()[:1000])
        return 1
    parse = _parsea_parse(rp.stdout or '')
    req = {
        'enlace_colision': ['(call a__doble 4)', '(call b__doble 5)',
                            '(call uso 2)', '(fn a__doble', '(fn b__doble'],
        'enlace_unico': ['(call doble 3)', '(fn doble'],
        'enlace_tipo': ['(t a__P)', '(structlit a__P (x 4))', '(t b__P)',
                        '(call a__valor p)', '(call b__valor q)'],
        'enlace_main_importado': ['(fn uno', '(fn main'],
    }
    for caso, _ in casos:
        o = oraculos[caso]
        if o['link'][0] == 'ERR':
            esperado = ('ERR',) + tuple(o['link'][2:])
        else:
            esperado = ('OK',)
        g = parse.get(caso)
        if g is None:
            falla(caso, 'sin salida de parser.gen')
            continue
        if o['link'][0] == 'ERR':
            if g != esperado:
                falla(caso, 'PARSE %r != %r' % (g, esperado))
        else:
            if g[0] != 'OK':
                falla(caso, 'PARSE %r != OK' % (g,))
            else:
                for frag in req.get(caso, []):
                    if frag not in g[1]:
                        falla(caso, 'PARSE sin %r' % frag)

    # 3) Semantica: resultado y AST de los casos enlazados
    rs = _ejecuta(cli, os.path.join(RAIZ, 'stage1', 'semantica.gen'))
    if rs.returncode != 0:
        print('FALLA semantica.gen rc=%d' % rs.returncode)
        print((rs.stderr or '').strip()[:1000])
        return 1
    sem, asts = _parsea_sem(rs.stdout or '')
    for caso, _ in casos:
        o = oraculos[caso]
        g = sem.get(caso)
        if g is None:
            falla(caso, 'sin ENL|SEM en semantica.gen')
            continue
        if g != o['sem']:
            falla(caso, 'SEM %r != %r' % (g, o['sem']))
    for nombre in open(os.path.join(AST_ENL, '_indice.txt'),
                       encoding='utf-8').read().splitlines():
        nombre = nombre.strip()
        if not nombre or nombre.startswith(';'):
            continue
        ruta = os.path.join(AST_ENL, nombre)
        if not os.path.isfile(ruta):
            falla(nombre, 'falta AST guardado')
            continue
        guardado = open(ruta, encoding='utf-8').read().splitlines()
        gen = asts.get(nombre)
        if gen is None:
            falla(nombre, 'sin ENL|AST en semantica.gen')
        elif guardado[1:] != gen:
            falla(nombre, 'AST enlazado guardado no coincide')

    # 4) IR: AST enlazado -> IR igual al oraculo Python
    ri = _ejecuta(cli, os.path.join(RAIZ, 'stage1', 'gen_ir.gen'))
    if ri.returncode != 0:
        print('FALLA gen_ir.gen rc=%d' % ri.returncode)
        print((ri.stderr or '').strip()[:1000])
        return 1
    ir = _parsea_ir(ri.stdout or '')
    for nombre in open(os.path.join(AST_ENL, '_indice.txt'),
                       encoding='utf-8').read().splitlines():
        nombre = nombre.strip()
        if not nombre or nombre.startswith(';'):
            continue
        ruta_rel = 'stage1/casos_modulos/%s/entrada.gen' % nombre
        ast = parsear_archivo(_abs(ruta_rel))
        try:
            analiza(ast)
            exp = a_ir(ast).split('\n')
        except Exception as e:
            falla(nombre, 'oraculo IR fallo: %s' % e)
            continue
        if nombre not in ir:
            falla(nombre, 'sin IR|CASO')
        elif ir[nombre] != exp:
            falla(nombre, 'IR no coincide (%d vs %d lineas)' % (
                len(ir[nombre]), len(exp)))

    # 5) CLI Python: tabla de modulos y check con enlace/ambiguedad
    rm = subprocess.run([sys.executable, cli, 'modulos',
                         'stage1/casos_modulos/enlace_colision/entrada.gen',
                         '--json'], cwd=RAIZ, capture_output=True, text=True,
                        encoding='utf-8', errors='replace', timeout=120)
    if rm.returncode != 0:
        falla('cli_modulos', 'rc=%d %s' % (rm.returncode, (rm.stderr or '')[:300]))
    else:
        try:
            datos = json.loads(rm.stdout)
            planos = {s['plano'] for s in datos.get('simbolos', [])}
            if not datos.get('ok') or 'a__doble' not in planos or 'b__doble' not in planos:
                falla('cli_modulos', 'salida inesperada %r' % datos)
        except Exception as e:
            falla('cli_modulos', 'json invalido: %s' % e)
    rc = subprocess.run([sys.executable, cli, 'check',
                         'stage1/casos_modulos/enlace_ambiguo/entrada.gen',
                         '--no-reparar'], cwd=RAIZ, capture_output=True,
                        text=True, encoding='utf-8', errors='replace',
                        timeout=120)
    if rc.returncode == 0 or 'nombre ambiguo' not in ((rc.stdout or '') + (rc.stderr or '')):
        falla('cli_check_ambiguo', 'rc=%d salida=%r' % (
            rc.returncode, (rc.stdout or '')[:300]))

    for e in errores:
        print('FALLA ' + e)
    for caso, _ in casos:
        if oraculos[caso]['link'][0] == 'OK':
            pos_ok += 1
        else:
            neg_ok += 1
    if fallos:
        print('TOTAL=%d FALLOS=%d POSITIVOS=%d NEGATIVAS=%d' % (
            len(casos), fallos, pos_ok, neg_ok))
        return 1
    print('TOTAL=%d FALLOS=0 POSITIVOS=%d NEGATIVAS=%d' % (
        len(casos), pos_ok, neg_ok))
    return 0


if __name__ == '__main__':
    sys.exit(main())
