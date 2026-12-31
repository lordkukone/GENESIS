# -*- coding: utf-8 -*-
"""Paridad de stage1/gen_verificador.gen contra gen_verificador.py.

Corpus: tests/paridad_buffy/ir/*.ir y tests/paridad_buffy/ssa/*.ssa,
mas los casos extra de stage1/casos_verificador/ y los casos con efectos de
stage1/casos_verificador_ef/ (indices en _indice.txt).
Comando exacto: PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_verificador.py
"""
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(RAIZ, 'tests')
sys.path.insert(0, TESTS)
sys.path.insert(0, os.path.join(RAIZ, 'src', 'ir'))
sys.path.insert(0, os.path.join(RAIZ, 'src', 'parser'))
sys.path.insert(0, os.path.join(RAIZ, 'src', 'semantica'))

import paridad_buffy  # noqa: E402
import gen_verificador  # noqa: E402

CASOS = os.path.join(RAIZ, 'stage1', 'casos_verificador')
CASOS_EF = os.path.join(RAIZ, 'stage1', 'casos_verificador_ef')
CASOS_PRUEBAS = os.path.join(RAIZ, 'stage1', 'casos_opt_pruebas')


def _diag(txt):
    # linea|columna|codigo|mensaje
    p = txt.split('|', 3)
    if len(p) < 4:
        return None
    return {
        'fase': 'verificador',
        'codigo': p[2],
        'mensaje': p[3],
        'linea': int(p[0]),
        'columna': int(p[1]),
    }


def _lineas_indice(ruta):
    with open(ruta, encoding='utf-8') as f:
        lineas = f.read().splitlines()
    return [l.strip() for l in lineas
            if l.strip() and not l.strip().startswith(';')]


def _lee(ruta):
    with open(ruta, encoding='utf-8') as f:
        return f.read()


def _esperados(texto, **opts):
    return {
        clave: [d.to_dict() for d in gen_verificador.verificar_ir(
            texto, exigir_ssa=ssa, **opts)]
        for clave, ssa in (('normal', False), ('ssa', True))}


def _ef_flag(valor):
    return '1' if valor else '0'


def _ef_csv(valores):
    return ','.join(sorted(valores))


def _ef_entero(valor):
    return 0 if valor is None else valor


def _ef_pad5(valor):
    return '%05d' % _ef_entero(valor)


def _ef_reduccion(red):
    return '%s:%s:%s:%s:%s' % (
        red['variable'], red['op'], _ef_flag(red['asociativa']),
        _ef_pad5(red['linea']), _ef_pad5(red['columna']))


def serializa_efectos(ef):
    """Serializa el dict de gen_efectos.py al formato textual de los .ef."""
    lineas = []
    for nombre in sorted(ef['funciones']):
        f = ef['funciones'][nombre]
        lineas.append('F|' + '|'.join([
            nombre,
            _ef_flag(f['pura']),
            _ef_flag(f['io']),
            _ef_flag(f['entorno']),
            _ef_flag(f['panico']),
            _ef_flag(f['panico_aritmetico']),
            _ef_flag(f['panico_indice']),
            _ef_flag(f['gpu']),
            _ef_flag(f['memoria']),
            _ef_flag(f['retorno_temprano']),
            _ef_flag(f['bucle_while']),
            _ef_flag(f['llamada_indirecta']),
            _ef_csv(f['llamadas']),
            _ef_csv(f['llamadas_indirectas']),
            _ef_csv(f['lecturas']),
            _ef_csv(f['escrituras']),
        ]))
    for b in sorted(ef['bucles'], key=lambda x: x['id']):
        reducciones = sorted(_ef_reduccion(r) for r in b['reducciones'])
        lineas.append('B|' + '|'.join([
            str(_ef_entero(b['id'])),
            b['tipo'],
            b['funcion'],
            str(_ef_entero(b['linea'])),
            str(_ef_entero(b['columna'])),
            b['variable'] or '-',
            _ef_flag(b['paralelizable']),
            _ef_csv(b['motivos']),
            _ef_csv(b['escrituras_compartidas']),
            ';'.join(reducciones),
            _ef_csv(b['llamadas']),
            _ef_csv(b['lecturas']),
            _ef_flag(b['io']),
            _ef_flag(b['panico']),
            _ef_flag(b['gpu']),
        ]))
    r = ef['resumen']
    lineas.append('R|%d|%d|%d|%d' % (
        r['funciones'], r['funciones_puras'],
        r['bucles'], r['bucles_paralelizables']))
    return '\n'.join(lineas) + '\n'


def revisa_casos_ef():
    """Comprueba que cada .ef coincide con la serializacion Python."""
    fallos = 0
    nombres = sorted(n for n in os.listdir(CASOS_EF) if n.endswith('.ef'))
    for nombre in nombres:
        ruta = os.path.join(CASOS_EF, nombre)
        base = nombre[:-3]
        fuente = _lee(os.path.join(CASOS_EF, base + '.gen'))
        esperado = serializa_efectos(
            paridad_buffy.efectos_de_texto(fuente))
        with open(ruta, 'rb') as f:
            obtenido = f.read().decode('utf-8')
        if obtenido == esperado:
            print('OK    %-28s .ef exacto' % ('ef-serial/' + nombre))
            continue
        le = esperado.splitlines()
        lo = obtenido.splitlines()
        detalle = ''
        for i in range(max(len(le), len(lo))):
            a = lo[i] if i < len(lo) else '<falta>'
            b = le[i] if i < len(le) else '<sobra>'
            if a != b:
                detalle = 'linea %d: .ef=%r python=%r' % (i + 1, a, b)
                break
        print('FALLA %-28s .ef no coincide con la serializacion Python; %s'
              % ('ef-serial/' + nombre, detalle))
        fallos += 1
    return fallos


def esperado_casos_ef():
    res = {}
    indice = os.path.join(CASOS_EF, '_indice.txt')
    for s in _lineas_indice(indice):
        p = s.split('|')
        if len(p) < 2:
            continue
        caso = p[0].strip()
        base = p[1].strip()
        efectos = paridad_buffy.efectos_de_texto(
            _lee(os.path.join(CASOS_EF, base + '.gen')))
        res['ef/' + caso] = _esperados(
            _lee(os.path.join(CASOS_EF, caso)), efectos=efectos)
    return res


def esperado_pruebas():
    ast = paridad_buffy.parsear(
        _lee(os.path.join(CASOS_PRUEBAS, 'viva.gen')))
    paridad_buffy.analiza(ast, pruebas_internas=True)
    efectos = paridad_buffy.analiza_efectos(ast, pruebas_internas=True)
    res = {}
    casos = (
        ('pruebas/viva_false.ssa', 'viva.ssa', False),
        ('pruebas/viva_true.ssa', 'viva.ssa', True),
        ('pruebas/viva_aridad_true.ssa', 'viva_aridad.ssa', True),
    )
    for clave, nombre, flag in casos:
        res[clave] = _esperados(
            _lee(os.path.join(CASOS_PRUEBAS, nombre)),
            efectos=efectos, pruebas_internas=flag)
    return res


def parsear_salida(texto):
    res = {}
    archivo = None
    for linea in texto.splitlines():
        if not linea:
            continue
        if linea.startswith('FICHERO|'):
            archivo = linea[len('FICHERO|'):]
            res[archivo] = {'normal': [], 'ssa': []}
            continue
        if archivo is None:
            continue
        if linea.startswith('N|') or linea.startswith('S|'):
            d = _diag(linea[2:])
            if d is not None:
                clave = 'normal' if linea[0] == 'N' else 'ssa'
                res[archivo][clave].append(d)
    return res


def main():
    cli = os.path.join(RAIZ, 'src', 'tools', 'gen_cli.py')
    programa = os.path.join(RAIZ, 'stage1', 'gen_verificador.gen')
    r = subprocess.run([sys.executable, cli, 'run', programa, '--via', 'c'],
                       cwd=RAIZ, capture_output=True, text=True, encoding='utf-8')
    if r.returncode != 0:
        print('FALLA gen_verificador.gen rc=%d' % r.returncode)
        print(r.stderr.strip())
        return 1
    obtenido = parsear_salida(r.stdout)
    esperado = paridad_buffy.actual_verificador()
    indice = os.path.join(CASOS, '_indice.txt')
    for nom in _lineas_indice(indice):
        esperado['casos/' + nom] = _esperados(_lee(os.path.join(CASOS, nom)))
    esperado.update(esperado_casos_ef())
    esperado.update(esperado_pruebas())
    fallos = 0
    ds_aridad = esperado.get('pruebas/viva_aridad_true.ssa', {}).get('ssa') or []
    if (not ds_aridad or ds_aridad[0].get('codigo') != 'IR074'
            or ds_aridad[0].get('mensaje') != '__rt_memoria_viva espera 0 argumentos, recibe 1'):
        print('FALLA %-28s diagnostico Python inesperado: %r' % (
            'pruebas/viva_aridad_true.ssa', ds_aridad[:1]))
        fallos += 1
    for archivo in sorted(esperado):
        if archivo not in obtenido:
            print('FALLA %-28s falta en la salida del port' % archivo)
            fallos += 1
            continue
        d = paridad_buffy._diferencia(obtenido[archivo], esperado[archivo])
        if d:
            print('FALLA %-28s %s' % (archivo, d))
            fallos += 1
        else:
            print('OK    %-28s normal=%d ssa=%d' % (
                archivo, len(esperado[archivo]['normal']),
                len(esperado[archivo]['ssa'])))
    for archivo in sorted(obtenido):
        if archivo not in esperado:
            print('FALLA %-28s sobra en la salida del port' % archivo)
            fallos += 1
    fallos += revisa_casos_ef()
    print('TOTAL=%d FALLOS=%d' % (len(esperado), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
