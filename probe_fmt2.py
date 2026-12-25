import sys, os
sys.path.insert(0, os.path.abspath('src'))
for _sub in ('parser', 'semantica', 'ir', 'compiler', 'tools'):
    sys.path.insert(0, os.path.abspath(os.path.join('src', _sub)))
from gen_parser import parsear
from gen_tipos import analiza
from gen_ir import a_ir
from gen_verificador import verificar_ir
CODIGOS = {
 'con_s': 'fn main() -> i32 { println("%s", 1); return 0; }\n',
 'con_n': 'fn main() -> i32 { println("%n", 1); return 0; }\n',
 'dinamico': 'fn main() -> i32 { let f = "hola"; println(f, 1); return 0; }\n',
 'lleno': 'fn main() -> i32 { println("{}", 1); return 0; }\n',
 'dos_placeholders': 'fn main() -> i32 { println("{} {}", 1); return 0; }\n',
}
for nombre, codigo in CODIGOS.items():
    ast = parsear(codigo)
    analiza(ast)
    ir = a_ir(ast)
    print('====', nombre)
    for linea in ir.splitlines():
        if 'printf' in linea or 'println' in linea:
            print('   ', linea)
    print('   errores IR:', [e for e in verificar_ir(ir) if e.get('codigo') not in (None,)][:3])
