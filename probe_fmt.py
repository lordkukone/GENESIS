import sys, os
sys.path.insert(0, os.path.abspath('src'))
for _sub in ('parser', 'semantica', 'ir', 'compiler', 'tools'):
    sys.path.insert(0, os.path.abspath(os.path.join('src', _sub)))
from diagnostico import analiza_fuente
from gen_parser import parsear
from gen_tipos import analiza
CASOS = {
 'pleno': 'fn main() -> i32 { println("hola"); return 0; }\n',
 'dos_lit': 'fn main() -> i32 { println("{} {}", 1, 2); return 0; }\n',
 'con_s': 'fn main() -> i32 { println("%s", 1); return 0; }\n',
 'con_n': 'fn main() -> i32 { println("%n", 1); return 0; }\n',
 'dinamico': 'fn main() -> i32 { let f = "hola"; println(f, 1); return 0; }\n',
 'lleno': 'fn main() -> i32 { println("{}", 1); return 0; }\n',
 'dos_placeholders': 'fn main() -> i32 { println("{} {}", 1); return 0; }\n',
 'percentual': 'fn main() -> i32 { println("100%"); return 0; }\n',
 'percent_escape': 'fn main() -> i32 { println("100%%"); return 0; }\n',
}
for nombre, codigo in CASOS.items():
    diags, _ = analiza_fuente(codigo, nombre)
    print(nombre, '->', [(getattr(d, 'codigo', None), str(getattr(d, 'mensaje', d))[:80]) for d in diags])
