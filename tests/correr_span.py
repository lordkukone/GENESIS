# -*- coding: utf-8 -*-
"""GENESIS - comprueba que el AST tiene span por nodo y con posiciones correctas."""
import os
import sys

RAIZ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(RAIZ, '..', 'src', 'parser'))
from gen_parser import parsear  # noqa: E402

TEXTO = '''module demo;
fn main() -> i32 {
    let x = 1 + 2;
    return x;
}
'''


def recorre(nodo, errores, cuenta):
    cuenta[0] += 1
    s = getattr(nodo, 'span', None)
    if not s or not all(k in s for k in ('linea', 'columna', 'linea_fin', 'columna_fin')):
        errores.append('nodo %s sin span valido' % nodo.kind)
    elif s['linea'] < 1 or s['columna'] < 1 or s['linea_fin'] < s['linea']:
        errores.append('span invalido en %s: %r' % (nodo.kind, s))
    for valor in nodo.attrs.values():
        if hasattr(valor, 'attrs'):
            recorre(valor, errores, cuenta)
        elif isinstance(valor, (list, tuple)):
            for x in valor:
                if hasattr(x, 'attrs'):
                    recorre(x, errores, cuenta)
                elif isinstance(x, (list, tuple)):
                    for y in x:
                        if hasattr(y, 'attrs'):
                            recorre(y, errores, cuenta)


def main():
    ast = parsear(TEXTO)
    errores = []
    cuenta = [0]
    recorre(ast, errores, cuenta)
    fn = ast.attrs['decls'][1]
    let = fn.attrs['cuerpo'].attrs['sentencias'][0]
    suma = let.attrs['valor']
    casos = [
        ('modulo', ast.attrs['decls'][0].span, (1, 1, 1, 13)),
        ('let', let.span, (3, 5, 3, 19)),
        ('binop', suma.span, (3, 13, 3, 18)),
        ('num_1', suma.attrs['izq'].span, (3, 13, 3, 14)),
        ('num_2', suma.attrs['der'].span, (3, 17, 3, 18)),
        ('return', fn.attrs['cuerpo'].attrs['sentencias'][1].span, (4, 5, 4, 14)),
    ]
    for nombre, span, esperado in casos:
        real = (span['linea'], span['columna'], span['linea_fin'], span['columna_fin'])
        if real != esperado:
            errores.append('%s: span %r, esperaba %r' % (nombre, real, esperado))
    if 'span' not in ast.to_dict():
        errores.append('to_dict no incluye span')
    if errores:
        for e in errores:
            print('FALLO ', e)
        return 1
    print('AST span: OK (%d nodos revisados, posiciones exactas)' % cuenta[0])
    return 0


if __name__ == '__main__':
    sys.exit(main())
