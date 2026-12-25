import sys, os, json
sys.path.insert(0, os.path.abspath('src'))
for _sub in ('parser', 'semantica', 'ir', 'compiler', 'tools'):
    sys.path.insert(0, os.path.abspath(os.path.join('src', _sub)))
from gen_parser import parsear
from ast_api import carga_ast, ast_resumen, renombra_ast, clona_ast, edita_ast, valida_ast, simbolos, busca, sustituye_nodo
from gen_parser import Nodo
from ast_api import ast_a_dict

CODIGO = ('module t;\n'
          'fn suma(a: i32, b: i32) -> i32 { let q: i32 = a + b; return q; }\n'
          'fn doble(x: i32) -> i32 { return x + x; }\n'
          'fn main() -> i32 { let total = suma(2, 3); return total; }\n')
ast = parsear(CODIGO)
print('1) renombre suma->sumar')
clon = edita_ast(ast, lambda a: renombra_ast(a, 'suma', 'sumar'))
print('   valido:', valida_ast(clon)[0] == [], valida_ast(clon)[0][:1])
print('   resumen:', ast_resumen(clon)['funciones'])
print('2) renombre invalido')
for bad in ['1var', '_x', 'x y', 'suma!', 'sumá']:
    try:
        renombra_ast(ast, 'suma', bad)
        print('   rechaza', repr(bad))
        print('   rechaza', repr(bad))
print('3h) nuevo nodo:', Nodo('fn', nombre='zzz').attrs)
print('3) renombre inexistente ->', renombra_ast(ast, 'noexiste', 'x'))
print('3f) ast original decls:', [d.attrs.get('nombre') for d in ast.attrs.get('decls', [])])
print('3c) ast tiene suma?', any(n.kind == 'fn' and n.attrs.get('nombre') == 'suma' for n in busca(ast, 'fn')))
print('3d) declaraciones:', [d.attrs.get('nombre') for d in ast.attrs.get('decls', [])])
print('3e) ast (renombrado) decls:', [d.attrs.get('nombre') for d in ast.attrs.get('decls', [])])
print('4) valida_ast con error semanticos:')
print('   ', valida_ast(parsear('module t;\nfn main() -> i32 { let q = 3; return r; }\n'))[0][:1])
print('5) sustituye no encontrado:', sustituye_nodo(ast, Nodo('x'), Nodo('y')))
print('5b) sustituye un nodo anidado y valida')
print('3e) ast (renombrado) decls:', [d.attrs.get('nombre') for d in ast.attrs.get('decls', [])])
ret = busca(ast, 'return')[0]
nuevo = Nodo('return', span=ret.span, valor=Nodo('num', span=ret.span, valor=7))
print('   sustituye return con num 7:', sustituye_nodo(ast, ret, nuevo))
print('   valido:', valida_ast(ast)[0] == [])
print('6b) renombre sin hit no muta')
antes = ast_a_dict(ast) if False else None
c4 = edita_ast(ast, lambda a: renombra_ast(a, 'noexiste', 'zzz'))
print('   resumen igual:', ast_resumen(c4)['funciones'] == ['suma', 'doble', 'main'])
print('7) renombre sin validar semantica: rename de let q a total en main')
c5 = edita_ast(ast, lambda a: renombra_ast(a, 'q', 'total'))
print('   funcs originales:', ast_resumen(ast)['funciones'])
print('   funcs c5:', ast_resumen(c5)['funciones'])
print('   valido (debe fallar si q quedara sin uso?):', valida_ast(c5)[0])
print('   funciones:', ast_resumen(c5)['funciones'])
print('6) renombre dentro de patron de let:')
ast6 = parsear(CODIGO)
print('60) ast6 funcs antes:', ast_resumen(ast6)['funciones'])
print('60b) ast6 suma node?', [n.kind for n in busca(ast6, 'fn')])
ast6 = parsear(CODIGO)
print('60c) ast6 suma?', ast6.attrs.keys())
print('60d) suma attrs', ast6.attrs['decls'][0].attrs.keys())
print('60f) types keys', list(ast6.attrs.keys()))
print('60d) suma attrs', ast6.attrs['decls'][0].attrs.keys())
print('   antes:', ast_resumen(ast6)['funciones'], 'reparacion:', renombra_ast(ast6, 'suma', 'sumar'))
print('   despues:', ast_resumen(ast6)['funciones'])
ast3 = parsear('module t;\nfn main() -> i32 { let (a, b) = (1, 2); return a; }\n')
c3 = edita_ast(ast3, lambda a: renombra_ast(a, 'a', 'alpha'))
print('   valido:', valida_ast(c3)[0] == [])
s = busca(c3, 'let')[0]
print('   let attrs:', list(s.attrs.keys()))
print('   patron:', s.attrs.get('patron'))
print('   expr:', s.attrs.get('expr') if 'expr' in s.attrs else None)
