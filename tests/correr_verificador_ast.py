# -*- coding: utf-8 -*-
"""GENESIS - pruebas del verificador estructural del AST y del AST JSON."""
import json
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(RAIZ, '..', 'src')
sys.path.insert(0, os.path.join(SRC, 'parser'))
sys.path.insert(0, os.path.join(SRC, 'semantica'))
sys.path.insert(0, os.path.join(SRC, 'ir'))
from gen_parser import Nodo, parsear, parsear_archivo  # noqa: E402
from gen_verificador_ast import (  # noqa: E402
    DiagnosticoAST, ErrorAST, exige_ast_valida, verificar_ast,
)
from gen_tipos import analiza  # noqa: E402

CARPETA = os.path.join(RAIZ, 'programas')
SPAN_OK = {'linea': 1, 'columna': 1, 'linea_fin': 1, 'columna_fin': 2}


def _fuente_minima():
    return '''module t;
fn main() -> i32 {
    let x = 1 + 2;
    return x;
}
'''


def main():
    pruebas = []

    # Todos los .gen deben parsear a un AST estructuralmente valido y JSON.
    total = 0
    malos = []
    no_json = []
    archivos = [n for n in sorted(os.listdir(CARPETA)) if n.endswith('.gen')]
    for nombre in archivos:
        total += 1
        ruta = os.path.join(CARPETA, nombre)
        try:
            ast = parsear(open(ruta, encoding='utf-8').read())
            ds = verificar_ast(ast)
            if ds:
                malos.append((nombre, str(ds[0])))
            texto_json = json.dumps(ast.to_dict(), ensure_ascii=False)
            datos = json.loads(texto_json)
            if not isinstance(datos, dict) or datos.get('kind') != 'programa':
                no_json.append((nombre, 'estructura JSON inesperada'))
        except Exception as e:
            malos.append((nombre, '%s: %s' % (type(e).__name__, e)))
    pruebas.append((total == len(archivos),
                    'se revisaron los %d programas .gen (%d)' % (len(archivos), total)))
    pruebas.append((not malos, 'todos los AST parseados son validos %r' % (malos[:2],)))
    pruebas.append((not no_json, 'todos los AST son JSON canonico %r' % (no_json[:2],)))

    # Valido simple, antes y despues de analiza.
    ast = parsear(_fuente_minima())
    pruebas.append((verificar_ast(ast) == [], 'AST valido simple sin diagnosticos'))
    try:
        analiza(ast)
        ds = verificar_ast(ast)
        ok = ds == []
    except Exception as e:
        ok = False
        ds = [str(e)]
    pruebas.append((ok, 'AST tipado sigue siendo valido %r' % (ds[:1],)))

    # AST con modulo importado real.
    ruta_imp = os.path.join(CARPETA, 'import_real.gen')
    try:
        ast_imp = parsear_archivo(ruta_imp)
        analiza(ast_imp)
        ds = verificar_ast(ast_imp)
        ok = ds == []
    except Exception as e:
        ok = False
        ds = [str(e)]
    pruebas.append((ok, 'AST de programa con use modulo valido %r' % (ds[:1],)))

    # Negativos estructurales.
    ast = parsear(_fuente_minima())
    ast.attrs['decls'].append(Nodo('fn', span=SPAN_OK, nombre='x'))
    ds = verificar_ast(ast)
    pruebas.append((any(d.codigo == 'AST002' for d in ds),
                    'detecta atributos requeridos ausentes'))
    try:
        exige_ast_valida(ast)
        lanzo = False
    except ErrorAST as e:
        lanzo = bool(e.diagnosticos)
    pruebas.append((lanzo, 'exige_ast_valida lanza ErrorAST'))

    ast = parsear(_fuente_minima())
    nodo_num = ast.attrs['decls'][1].attrs['cuerpo'].attrs['sentencias'][0]
    nodo_num.span = {'linea': 1, 'columna': 1, 'linea_fin': 1, 'columna_fin': 0}
    ok_col0 = any(d.codigo == 'AST003' for d in verificar_ast(ast))
    ast = parsear(_fuente_minima())
    ast.span = [1]
    ok_nodict = any(d.codigo == 'AST003' for d in verificar_ast(ast))
    pruebas.append((ok_col0 and ok_nodict,
                    'detecta spans invalidos: columna_fin 0 y span no dict'))

    ast = parsear(_fuente_minima())
    ast.attrs['decls'].append(Nodo('constructor', span=SPAN_OK,
                                   variante='Some', tipo='Option<i32>'))
    ds = verificar_ast(ast)
    pruebas.append((any(d.codigo == 'AST002' and 'valor' in d.mensaje
                        for d in ds),
                    'detecta constructor sin valor'))

    ast = parsear(_fuente_minima())
    ast.attrs['decls'].append(Nodo('structlit', span=SPAN_OK,
                                   tipo='P', campos=[('x', 'no_nodo')]))
    ds = verificar_ast(ast)
    pruebas.append((any(d.codigo == 'AST004' for d in ds),
                    'detecta par de structlit sin Nodo'))

    ast = parsear(_fuente_minima())
    ast.attrs['decls'].append(Nodo('inventado', span=SPAN_OK))
    ds = verificar_ast(ast)
    pruebas.append((any(d.codigo == 'AST001' for d in ds),
                    'detecta kind desconocido'))

    ast = parsear(_fuente_minima())
    ast.attrs['decls'].append(Nodo('bloque', span=SPAN_OK, sentencias=[]))
    hijo = ast.attrs['decls'][-1]
    hijo.attrs['sentencias'].append(hijo)
    ds = verificar_ast(ast)
    pruebas.append((any(d.codigo == 'AST005' for d in ds),
                    'detecta ciclo en AST'))

    ast = parsear(_fuente_minima())
    ast.attrs['extra'] = object()
    ds = verificar_ast(ast)
    pruebas.append((any(d.codigo == 'AST006' for d in ds),
                    'detecta AST no serializable a JSON'))
    ast = parsear(_fuente_minima())
    ast.span = None
    pruebas.append((
        any(d.codigo == 'AST003' for d in verificar_ast(ast)) and
        verificar_ast(ast, exigir_span=False) == [],
        'modo sin exigir span acepta raiz sin span'))

    # Diagnostico serializable y CLI.
    d = DiagnosticoAST('AST000', 'prueba', 1, 2)
    pruebas.append((d.to_dict()['codigo'] == 'AST000' and 'AST000' in str(d),
                    'DiagnosticoAST serializable y legible'))
    modulo = os.path.join(SRC, 'parser', 'gen_verificador_ast.py')
    r = subprocess.run([sys.executable, modulo,
                        os.path.join(CARPETA, 'structs.gen')],
                       capture_output=True, text=True, encoding='utf-8')
    ok_cli = False
    if r.returncode == 0:
        try:
            ok_cli = json.loads(r.stdout) == []
        except Exception:
            ok_cli = False
    pruebas.append((ok_cli, 'CLI del verificador AST devuelve []'))

    fallos = 0
    for ok, detalle in pruebas:
        if ok:
            print('OK     %s' % detalle)
        else:
            fallos += 1
            print('FALLO  %s' % detalle)
    print()
    print('Verificador AST: %d pruebas · %d fallos' % (len(pruebas), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
