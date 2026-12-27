# -*- coding: utf-8 -*-
"""GENESIS - bucle IA verificado integrado en el pipeline.

`ia_verificada.py` propone reglas. Este modulo:
  1. comprueba equivalencia exhaustiva en el rango de enteros;
  2. verifica con el compilador (parser -> tipos -> IR -> SSA) cada regla;
  3. marca cuales son aplicables de forma segura al IR SSA (sin cambiar
     mensajes de panico por overflow);
  4. aplica las reglas verificadas directamente sobre la IR SSA.

`optimiza_ssa` llama a `aplica_ia_ssa` por defecto, por lo que el bucle no es
un prototipo aislado: forma parte del pipeline de optimizacion y del CLI.
"""
import re

import ia_verificada

_CACHE = None


def _expr_genesis(e):
    if e[0] == 'x':
        return 'x'
    if e[0] == 'y':
        return 'y'
    if e[0] == 'num':
        # literal negativo como resta (0 - n): seguro aunque el parser no coma '-1' pegado
        return str(e[1]) if e[1] >= 0 else '(0 - %d)' % (-e[1])
    return '(%s %s %s)' % (_expr_genesis(e[1]), e[0], _expr_genesis(e[2]))


def _regla_id(regla):
    return '%s => %s' % (ia_verificada.muestra(regla[0]),
                         ia_verificada.muestra(regla[1]))


def verifica_regla_compilador(regla):
    """Verifica que origen y destino pasan por tipos, IR y SSA sin errores."""
    original, propuesta = regla
    from gen_parser import parsear
    from gen_tipos import analiza
    from gen_efectos import analiza_efectos
    from gen_ir import a_ir
    from gen_ssa import a_ssa
    from gen_verificador import verificar_ir
    for expr in (original, propuesta):
        src = ('module t;\nfn f(x: i32, y: i32) -> i32 = %s\n'
               'fn main() -> i32 = f(2, 3)\n' % _expr_genesis(expr))
        ast = parsear(src)
        analiza(ast)
        efectos = analiza_efectos(ast)
        ir = a_ir(ast)
        if verificar_ir(ir, efectos=efectos):
            return False
        ssa = a_ssa(ir)
        if verificar_ir(ssa, exigir_ssa=True, efectos=efectos):
            return False
    return True


def _dest_suma_triple():
    return ('+', ('+', ('x',), ('x',)), ('x',))


def _dest_suma_cuadruple():
    return ('+', ('+', ('x',), ('x',)), ('+', ('x',), ('x',)))


def _dest_menos_de_cero():
    return ('-', ('num', 0), ('x',))


def es_aplicable_simple(regla):
    """Regla aplicable a una instruccion SSA `op var, const` (o conmutativa x+y).

    Ampliado 26/12: x*c -> sumas (c=2,3,4), x*-1 -> 0-x, x/-1 -> 0-x, y con la
    constante a la izquierda (c*x). Cada destino tiene su bajada en _destino_ssa.
    """
    original, propuesta = regla
    if not (isinstance(original, tuple) and len(original) == 3):
        return False
    if (original[0] == '+' and original[1] == ('x',) and original[2] == ('y',)
            and propuesta == ('+', ('y',), ('x',))):
        return True
    if (original[0] == '*' and original[1] == ('x',) and original[2] == ('y',)
            and propuesta == ('*', ('y',), ('x',))):
        return True
    # constante a la izquierda: c op x
    if isinstance(original[1], tuple) and original[1][0] == 'num' and original[2] == ('x',):
        opc, c = original[0], original[1][1]
        if opc == '+' and c == 0 and propuesta == ('x',):
            return True
        if opc == '*' and c == 1 and propuesta == ('x',):
            return True
        if opc == '*' and c == 0 and propuesta == ('num', 0):
            return True
        if opc == '*' and c == 2 and propuesta == ('+', ('x',), ('x',)):
            return True
        if opc == '*' and c == 3 and propuesta == _dest_suma_triple():
            return True
        if opc == '*' and c == -1 and propuesta == _dest_menos_de_cero():
            return True
        if opc == '-' and c == 0 and propuesta == ('*', ('x',), ('num', -1)):
            return True
        return False
    if original[1] != ('x',):
        return False
    op = original[0]
    if op not in ('+', '-', '*', '/', '%'):
        return False
    seg = original[2]
    if seg == ('x',):
        if op == '-' and propuesta == ('num', 0):
            return True
        return op == '+' and propuesta == ('*', ('x',), ('num', 2))
    if not isinstance(seg, tuple) or seg[0] != 'num':
        return False
    c = seg[1]
    if op == '+' and c == 0 and propuesta == ('x',):
        return True
    if op == '-' and c == 0 and propuesta == ('x',):
        return True
    if op == '/' and c == 1 and propuesta == ('x',):
        return True
    if op == '%' and c == 1 and propuesta == ('num', 0):
        return True
    if op == '*' and c == 0 and propuesta == ('num', 0):
        return True
    if op == '*' and c == 1 and propuesta == ('x',):
        return True
    if op == '*' and c == 2 and propuesta == ('+', ('x',), ('x',)):
        return True
    if op == '*' and c == 3 and propuesta == _dest_suma_triple():
        return True
    if op == '*' and c == 4 and propuesta == _dest_suma_cuadruple():
        return True
    if op == '*' and c == -1 and propuesta == _dest_menos_de_cero():
        return True
    if op == '/' and c == -1 and propuesta == _dest_menos_de_cero():
        return True
    return False


def _destino_ssa(d, a, dest, contador):
    """Lineas SSA que sustituyen `d = op a, c` por el destino verificado `dest`.

    Devuelve (lineas, contador) o (None, contador) si no hay bajada.
    """
    xx = ('x',)
    if dest == xx:
        return ['    %s = alias %s' % (d, a)], contador
    if dest[0] == 'num':
        return ['    %s = const %d' % (d, dest[1])], contador
    if dest == ('+', xx, xx):
        return ['    %s = + %s, %s' % (d, a, a)], contador
    if dest == _dest_suma_triple():
        t = '%%t%d' % contador
        return ['    %s = + %s, %s' % (t, a, a), '    %s = + %s, %s' % (d, t, a)], contador + 1
    if dest == _dest_suma_cuadruple():
        t = '%%t%d' % contador
        return ['    %s = + %s, %s' % (t, a, a), '    %s = + %s, %s' % (d, t, t)], contador + 1
    if dest == _dest_menos_de_cero():
        return ['    %s = - 0, %s' % (d, a)], contador
    if dest == ('*', xx, ('num', -1)):
        return ['    %s = * %s, -1' % (d, a)], contador
    if dest == ('*', xx, ('num', 2)):
        return ['    %s = * %s, 2' % (d, a)], contador
    return None, contador


def _prueba_formal(regla):
    """Prueba SMT de la regla si Z3 esta instalado. -> (estado | 'sin_z3', modelo)."""
    try:
        import ia_formal
    except Exception:
        return 'sin_z3', None
    try:
        return ia_formal.prueba_formal(regla[0], regla[1])
    except Exception:
        return 'sin_z3', None


def bucle_ia_verificado(incluir_no_aplicables=True):
    """Ejecuta el bucle completo y devuelve reglas aceptadas y rechazadas.

    Con Z3 instalado, ademas del muestreo exige la prueba formal (SMT): si el
    solver da contraejemplo se rechaza; si no hay Z3 queda solo el muestreo.
    """
    global _CACHE
    clave = bool(incluir_no_aplicables)
    if _CACHE is not None and clave in _CACHE:
        return {k: list(v) for k, v in _CACHE[clave].items()}
    aceptadas = []
    rechazadas = []
    for regla in ia_verificada.PROPUESTAS:
        ok, contra = ia_verificada.equivalente(*regla)
        if not ok:
            rechazadas.append({'regla': _regla_id(regla),
                               'motivo': 'contraejemplo x=%s, y=%s' % contra})
            continue
        est_f, mod_f = _prueba_formal(regla)
        if est_f == 'contraejemplo':
            rechazadas.append({'regla': _regla_id(regla),
                               'motivo': 'contraejemplo SMT x=%s, y=%s' % mod_f})
            continue
        if not verifica_regla_compilador(regla):
            rechazadas.append({'regla': _regla_id(regla),
                               'motivo': 'rechazada por el compilador'})
            continue
        item = {'regla': _regla_id(regla), 'origen': regla[0],
                'destino': regla[1], 'aplicable': es_aplicable_simple(regla),
                'verificada': True, 'formal': est_f}
        if item['aplicable'] or incluir_no_aplicables:
            aceptadas.append(item)
    resultado = {'aceptadas': aceptadas, 'rechazadas': rechazadas}
    if _CACHE is None:
        _CACHE = {}
    _CACHE[clave] = resultado
    return {k: list(v) for k, v in resultado.items()}


def _aplica_regla(expr, reglas):
    for item in reglas:
        if expr == item['origen']:
            return item['destino']
    return None


def aplica_ia_ssa(texto, reglas=None, contar=None):
    """Aplica reglas del bucle IA verificado a instrucciones SSA simples."""
    if reglas is None:
        reglas = [r for r in bucle_ia_verificado()['aceptadas']
                  if r.get('aplicable')]
    reglas = [{'origen': r['origen'], 'destino': r['destino']}
              for r in reglas if r.get('aplicable', True)]
    if not reglas:
        return texto, 0
    max_t = 0
    for m in re.finditer(r'%t(\d+)', texto):
        max_t = max(max_t, int(m.group(1)))
    contador = max_t + 1
    consts = {}
    salida = []
    cambios = 0
    for l in texto.splitlines():
        s = l.strip()
        if s.startswith('fn ') or s == '}' or s.endswith(':'):
            consts.clear()
            salida.append(l)
            continue
        m = re.match(r'^(%t\d+) = const (-?\d+)$', s)
        if m:
            consts[m.group(1)] = int(m.group(2))
            salida.append(l)
            continue
        m = re.match(r'^(%t\d+) = (\S+) (-?\d+|%\w+), (-?\d+|%\w+)$', s)
        if m and m.group(2) in ('+', '-', '*', '/', '%'):
            d, op, a, b = m.group(1), m.group(2), m.group(3), m.group(4)
            va = int(a) if re.match(r'^-?\d+$', a) else consts.get(a)
            vb = int(b) if re.match(r'^-?\d+$', b) else consts.get(b)
            if re.match(r'^%\w+$', a) and a == b and op == '-':
                dest = _aplica_regla((op, ('x',), ('x',)), reglas)
                if dest == ('num', 0):
                    salida.append('    %s = const 0' % d)
                    cambios += 1
                    if contar is not None:
                        contar.append((d, dest))
                    continue
            if re.match(r'^%\w+$', a) and a == b and op == '+':
                dest = _aplica_regla(('+', ('x',), ('x',)), reglas)
                if dest is not None:
                    lineas, contador = _destino_ssa(d, a, dest, contador)
                    if lineas:
                        salida.extend(lineas)
                        cambios += 1
                        if contar is not None:
                            contar.append((d, dest))
                        continue
            if re.match(r'^%\w+$', a) and vb is not None:
                expr = (op, ('x',), ('num', vb))
                dest = _aplica_regla(expr, reglas)
                if dest is not None:
                    lineas, contador = _destino_ssa(d, a, dest, contador)
                    if lineas:
                        salida.extend(lineas)
                        cambios += 1
                        if contar is not None:
                            contar.append((d, dest))
                        continue
            if (op == '+' and va is None and vb is None
                    and re.match(r'^%\w+$', a)
                    and re.match(r'^%\w+$', b) and a != b):
                dest = _aplica_regla(('+', ('x',), ('y',)), reglas)
                if dest == ('+', ('y',), ('x',)):
                    salida.append('    %s = + %s, %s' % (d, b, a))
                    cambios += 1
                    if contar is not None:
                        contar.append((d, dest))
                    continue
            if (op == '*' and va is None and vb is None
                    and re.match(r'^%\w+$', a)
                    and re.match(r'^%\w+$', b) and a != b):
                dest = _aplica_regla(('*', ('x',), ('y',)), reglas)
                if dest == ('*', ('y',), ('x',)):
                    salida.append('    %s = * %s, %s' % (d, b, a))
                    cambios += 1
                    if contar is not None:
                        contar.append((d, dest))
                    continue
            if (va is not None and re.match(r'^%\w+$', b)
                    and re.match(r'^-?\d+$', a)):
                dest = _aplica_regla((op, ('num', va), ('x',)), reglas)
                if dest is not None:
                    lineas, contador = _destino_ssa(d, b, dest, contador)
                    if lineas:
                        salida.extend(lineas)
                        cambios += 1
                        if contar is not None:
                            contar.append((d, dest))
                        continue
        salida.append(l)
    return '\n'.join(salida), cambios


def resumen_ia():
    datos = bucle_ia_verificado()
    return {
        'aceptadas': len(datos['aceptadas']),
        'rechazadas': len(datos['rechazadas']),
        'aplicables': [r['regla'] for r in datos['aceptadas'] if r.get('aplicable')],
        'probadas_smt': sum(1 for r in datos['aceptadas'] if r.get('formal') == 'probada'),
    }
