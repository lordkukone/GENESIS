# -*- coding: utf-8 -*-
"""GENESIS - explicaciones de errores generadas y comprobadas.

Cada explicacion sale de un diagnostico real del frontend. Si se pasa el
codigo fuente, se vuelve a analizar y se comprueba que el diagnostico existe
(mismo codigo/fase/linea y mensaje) y que la reparacion propuesta, si existe,
deja el fuente sin diagnosticos.
"""
import os
import re
import sys

RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.abspath(os.path.join(RAIZ, '..'))
for _sub in ('', 'parser', 'semantica', 'ir', 'tools', 'compiler'):
    _p = os.path.join(SRC, _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from diagnostico import analiza_fuente, DiagnosticoUniforme  # noqa: E402


def _normaliza(d):
    if isinstance(d, DiagnosticoUniforme):
        return d.to_dict()
    if isinstance(d, dict):
        return {
            'fase': d.get('fase', 'desconocida'),
            'codigo': d.get('codigo', 'GEN001'),
            'linea': d.get('linea'),
            'columna': d.get('columna'),
            'mensaje': d.get('mensaje', str(d)),
        }
    # excepcion
    from diagnostico import desde_excepcion
    dd = desde_excepcion(d)
    return dd[0].to_dict() if dd else {
        'fase': 'desconocida', 'codigo': 'GEN001', 'linea': None,
        'columna': None, 'mensaje': str(d)}


def _causa_y_sugerencia(mensaje, fase):
    m = mensaje.strip()
    if 'no declarado:' in m:
        nombre = m.split('no declarado:', 1)[1].strip()
        return ('Se usa `%s` antes de declararlo en este ambito.' % nombre,
                'Declara `%s` con `let`, anade un parametro o corrige el nombre.' % nombre,
                'let %s: i32 = 0;' % nombre)
    if 'ya declarado:' in m:
        nombre = m.split('ya declarado:', 1)[1].strip()
        return ('La variable `%s` ya existe en este ambito.' % nombre,
                'Usa otro nombre o reasigna la variable existente.', 'let %s2 = 0;' % nombre)
    if 'import circular' in m:
        return ('Dos modulos se importan mutuamente con `use`.',
                'Rompe el ciclo moviendo la declaracion comun a un modulo base.',
                'module comun;\nfn aux() -> i32 = 0')
    if 'se esperaba' in m or 'inesperada' in m or fase == 'sintaxis':
        return ('La sintaxis no coincide con la estructura esperada.',
                'Revisa el token indicado, falta un separador o un cierre.',
                'let x = 1;')
    if 'no exhaustivo' in m or 'falta ' in m and 'patron' not in m:
        return ('El `match` no cubre todos los casos posibles.',
                'Anade los brazos que faltan o un brazo comodin `_`.',
                '_ => 0,')
    if 'requiere comodin' in m:
        return ('Un `match` sin patrones estructurales necesita `_`.',
                'Anade un brazo `_ => valor` o patrones completos.',
                '_ => 0,')
    if 'no es mutable' in m or 'mutable' in m:
        return ('Se asigna a una variable declarada sin `mut`.',
                'Declara la variable con `let mut` o evita reasignarla.',
                'let mut x = 0;')
    if 'puede no retornar' in m or 'falta retorno' in m:
        return ('La funcion declara un tipo de retorno, pero hay un camino sin `return`.',
                'Anade un `return` en todos los caminos o al final del bloque.',
                'return 0;')
    if 'tipo' in m or fase in ('semantica', 'ir', 'verificador'):
        return ('Los tipos o la forma de la expresion no coinciden con lo esperado.',
                'Revisa la anotacion de tipo y los tipos de los operandos.',
                'let x: i32 = 1;')
    return ('El compilador rechazo el programa en la fase %s.' % fase,
            'Revisa la linea y el mensaje; usa `reparar` para probar una correccion verificada.',
            '')


def explica_diagnostico(d, texto=None):
    """Genera explicacion de un diagnostico y la comprueba contra el fuente."""
    info = _normaliza(d)
    causa, sugerencia, ejemplo = _causa_y_sugerencia(info['mensaje'], info['fase'])
    exp = {
        'fase': info['fase'],
        'codigo': info['codigo'],
        'linea': info['linea'],
        'columna': info['columna'],
        'mensaje': info['mensaje'],
        'causa': causa,
        'sugerencia': sugerencia,
        'ejemplo': ejemplo,
        'comprobada': False,
        'reparacion_verificada': False,
    }
    if texto is not None:
        diags = analiza_fuente(texto)[0]
        coincide = any(
            x.fase == info['fase'] and x.codigo == info['codigo']
            and x.mensaje == info['mensaje'] and x.linea == info['linea']
            for x in diags)
        exp['comprobada'] = coincide
        if coincide:
            try:
                from gen_repair import repara
                rep = repara(texto)
                if rep.get('nueva_verificada'):
                    exp['reparacion_verificada'] = True
                    exp['reparacion'] = rep
            except Exception:
                pass
    return exp


def explica_texto(texto, ruta='<memoria>'):
    """Diagnostica el fuente y devuelve una explicacion comprobada por error."""
    diags, _ = analiza_fuente(texto, ruta)
    return [explica_diagnostico(d, texto) for d in diags]


def verifica_explicacion(exp, texto):
    """Recomprueba una explicacion contra el fuente (para tests y agentes)."""
    diags = analiza_fuente(texto)[0]
    existe = any(
        d.fase == exp.get('fase') and d.codigo == exp.get('codigo')
        and d.mensaje == exp.get('mensaje') and d.linea == exp.get('linea')
        for d in diags)
    if not existe:
        return False
    if exp.get('reparacion_verificada'):
        nuevo = (exp.get('reparacion') or {}).get('texto')
        if not nuevo or analiza_fuente(nuevo)[0]:
            return False
    return True
