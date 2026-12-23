import os
import sys

RAIZ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(RAIZ, '..', 'src', 'tools'))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from gen_format import formatea  # noqa: E402

ENTRADA = '''module t;
fn main( ) -> i32 {
if 1==1 {
return 5;
}
   return 0;
}'''

salida = formatea(ENTRADA)
print(salida)

fallos = 0
if '    if 1==1 {' not in salida:
    print('FALLO: el if no esta indentado a 4 espacios')
    fallos += 1
if '        return 5;' not in salida:
    print('FALLO: el return interno no esta a 8 espacios')
    fallos += 1
if formatea(salida) != salida:
    print('FALLO: no es idempotente (formatear dos veces cambia)')
    fallos += 1

print()
print('formateador: %d fallos' % fallos)
sys.exit(1 if fallos else 0)
