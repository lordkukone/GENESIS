# -*- coding: utf-8 -*-
"""Paridad del cargador de modulos de Stage1 contra `parsear_archivo`.

Casos: stage1/casos_modulos/_indice.txt (caso|entrada|rutas_extra).
El oraculo Python ejecuta `parsear_archivo` y compara:
- error de ciclo: codigo SYN002 y ruta relativa del fichero re-entrado;
- grafo cargado: lista unica de ficheros en orden DFS (el diamante no duplica);
- declaraciones aplanadas: lista (kind, nombre) en orden DFS, conservando el
  `module` raiz y eliminando `module`/`use` de los modulos importados.

Cubre resolucion local `a/b.gen` y compatibilidad `a.gen`, rutas relativas al
fichero actual, `rutas_extra`, raiz cuyo basename coincide con el primer
segmento, `std::x` solo con prefijo explicito, `use` no resuelto ignorado,
ciclos directos y autociclo, y diamante cargado una sola vez.

Comando exacto: PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_modulos.py
"""
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(RAIZ, 'src')
CASOS = os.path.join(RAIZ, 'stage1', 'casos_modulos')
sys.path.insert(0, os.path.join(SRC, 'parser'))

from gen_parser import parsear, parsear_archivo, _candidatos_modulo, ErrorSintaxis  # noqa: E402


def _indice():
    casos = []
    with open(os.path.join(CASOS, '_indice.txt'), encoding='utf-8') as f:
        for linea in f.read().splitlines():
            linea = linea.strip()
            if not linea or linea.startswith(';'):
                continue
            p = [x.strip() for x in linea.split('|')]
            caso = p[0]
            entrada = p[1] if len(p) > 1 else ''
            extras = [x.strip() for x in (p[2] if len(p) > 2 else '').split(',') if x.strip()]
            casos.append((caso, entrada, extras))
    return casos


def _abs(rel):
    return os.path.normpath(os.path.join(RAIZ, rel))


def _rel(ruta):
    return os.path.relpath(os.path.abspath(ruta), RAIZ).replace(os.sep, '/')


def _nombre_decl(d):
    a = d.attrs
    if d.kind == 'fn':
        if a.get('receptor'):
            return a['receptor'] + '.' + a['nombre']
        return a['nombre']
    if d.kind == 'impl':
        return (a['rasgo'] + ' for ' if a.get('rasgo') else '') + a['tipo']
    return a['nombre']


def _traza(entrada_abs, extras_abs, orden):
    cargados = set()
    activos = set()

    def rec(ruta):
        ruta = os.path.abspath(ruta)
        if ruta in activos:
            raise ErrorSintaxis('import circular: ' + ruta, codigo='SYN002')
        if ruta in cargados:
            return []
        activos.add(ruta)
        cargados.add(ruta)
        orden.append(ruta)
        with open(ruta, encoding='utf-8') as f:
            ast = parsear(f.read())
        out = []
        for d in ast.attrs['decls']:
            if d.kind == 'use':
                cand = _candidatos_modulo(os.path.dirname(ruta), d.attrs['ruta'], extras_abs)
                if cand:
                    hijo = rec(cand)
                    out.extend(x for x in hijo if x.kind not in ('module', 'use'))
                continue
            out.append(d)
        activos.remove(ruta)
        return out

    rec(entrada_abs)


def oraculo(entrada_rel, extras_rel):
    entrada_abs = _abs(entrada_rel)
    extras_abs = [_abs(x) for x in extras_rel]
    try:
        ast = parsear_archivo(entrada_abs, rutas_extra=extras_abs)
    except ErrorSintaxis as e:
        ruta = ''
        pref = 'import circular: '
        if e.mensaje.startswith(pref):
            ruta = _rel(e.mensaje[len(pref):])
        return {'res': ('ERR', e.codigo, ruta), 'loads': [], 'decls': []}
    orden = []
    _traza(entrada_abs, extras_abs, orden)
    return {
        'res': ('OK',),
        'loads': [_rel(p) for p in orden],
        'decls': [(d.kind, _nombre_decl(d)) for d in ast.attrs['decls']],
    }


def parsea_salida(texto):
    casos = {}
    actual = None
    for linea in texto.splitlines():
        if not linea.startswith('CM|'):
            continue
        p = linea.split('|')
        if len(p) >= 3 and p[1] == 'CASO':
            actual = p[2]
            casos[actual] = {'res': None, 'loads': [], 'decls': []}
        elif actual is None:
            continue
        elif len(p) >= 3 and p[1] == 'LOAD':
            casos[actual]['loads'].append(p[2])
        elif len(p) >= 4 and p[1] == 'DECL':
            casos[actual]['decls'].append((p[2], p[3]))
        elif len(p) >= 3 and p[1] == 'RES':
            if p[2] == 'OK':
                casos[actual]['res'] = ('OK',)
            elif p[2] == 'ERR' and len(p) >= 5:
                casos[actual]['res'] = ('ERR', p[3], p[4])
    return casos


def main():
    cli = os.path.join(RAIZ, 'src', 'tools', 'gen_cli.py')
    cargador = os.path.join(RAIZ, 'stage1', 'cargador_modulos.gen')
    r = subprocess.run([sys.executable, cli, 'run', '--via', 'c', cargador],
                       cwd=RAIZ, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=600)
    if r.returncode != 0:
        print('FALLA cargador_modulos.gen rc=%d' % r.returncode)
        print((r.stderr or '').strip())
        return 1
    salida = parsea_salida(r.stdout or '')
    casos = _indice()
    fallos = 0
    pos_ok = 0
    neg_ok = 0
    if len(salida) != len(casos):
        print('FALLA casos: salida=%d indice=%d' % (len(salida), len(casos)))
        fallos += 1
    for caso, entrada, extras in casos:
        esperado = oraculo(entrada, extras)
        obtenido = salida.get(caso)
        if obtenido is None:
            print('FALLA %s: sin salida' % caso)
            fallos += 1
            continue
        errores = []
        if obtenido['res'] != esperado['res']:
            errores.append('res %r != %r' % (obtenido['res'], esperado['res']))
        if obtenido['loads'] != esperado['loads']:
            errores.append('loads %r != %r' % (obtenido['loads'], esperado['loads']))
        if obtenido['decls'] != esperado['decls']:
            errores.append('decls %r != %r' % (obtenido['decls'], esperado['decls']))
        if errores:
            fallos += 1
            print('FALLA %s: %s' % (caso, '; '.join(errores)))
        else:
            if esperado['res'][0] == 'OK':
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
