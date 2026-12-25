import os, subprocess, sys, tempfile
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
 'percent_despues': 'fn main() -> i32 { println("{} %", 1); return 0; }\n',
 'percent_despues_esc': 'fn main() -> i32 { println("{} %%", 1); return 0; }\n',
 'un_arg_con_ll': 'fn main() -> i32 { println("x"); return 0; }\n',
}
base = tempfile.mkdtemp(prefix='probe_fmt_')
for nombre, codigo in CASOS.items():
    gen = os.path.join(base, nombre + '.gen')
    open(gen, 'w', encoding='utf-8').write(codigo)
    r = subprocess.run([sys.executable, 'src/tools/gen_cli.py', 'run', gen],
                       capture_output=True, text=True, timeout=120)
    print('====', nombre, 'rc', r.returncode)
    print('   stdout:', repr(r.stdout[:160]))
    print('   stderr:', repr(r.stderr[:300]))
