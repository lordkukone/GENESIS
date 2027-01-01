# -*- coding: utf-8 -*-
"""Regresion permanente: palabras reservadas C renombradas por gen_c.gen.

Compila con Stage1 un programa con identificadores GENESIS que son palabras
reservadas de C (inline, restrict, auto, register, signed, unsigned, switch,
long, ...), verifica el renombrado en declaracion y usos, compila el C con gcc
y ejecuta el binario esperando rc=4.
"""
import os
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(RAIZ, 'src', 'tools', 'gen_cli.py')
COMPILADOR = os.path.join(RAIZ, 'stage1', 'compilador.gen')

PROGRAMA = '''module reservadas;

struct inline {
    inline: i32,
    restrict: i32
}

fn auto(inline: i32, register: i32) -> i32 {
    let signed = inline + register;
    let mut unsigned = signed;
    unsigned = unsigned + 1;
    return unsigned;
}

fn main() -> i32 {
    let s = inline { inline: 1, restrict: 2 };
    let mut switch = s.inline;
    let mut long = auto(switch, s.restrict);
    return long;
}
'''


def main():
    env = dict(os.environ)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    env['PYTHONIOENCODING'] = 'utf-8'
    with tempfile.TemporaryDirectory(prefix='gen_reservadas_') as td:
        exe = os.path.join(td, 'stage1_res.exe' if os.name == 'nt' else 'stage1_res')
        r = subprocess.run([sys.executable, CLI, 'build', '--via', 'c',
                            '-o', exe, COMPILADOR], cwd=RAIZ, env=env,
                           capture_output=True, text=True, encoding='utf-8',
                           errors='replace', timeout=600)
        if r.returncode != 0:
            print('FALLA construir Stage1:', ((r.stderr or '') + (r.stdout or ''))[:1000])
            return 1
        prog_dir = os.path.join(td, 'tests', 'programas')
        os.makedirs(prog_dir, exist_ok=True)
        with open(os.path.join(prog_dir, 'reservadas.gen'), 'w',
                  encoding='utf-8', newline='\n') as f:
            f.write(PROGRAMA)
        with open(os.path.join(prog_dir, '_indice.txt'), 'w',
                  encoding='utf-8', newline='\n') as f:
            f.write('reservadas.gen\n')
        rc = subprocess.run([exe, '1'], cwd=td, env=env, capture_output=True,
                            text=True, encoding='utf-8', errors='replace',
                            timeout=60)
        if rc.returncode != 0:
            print('FALLA Stage1->C rc=%d %s' % (rc.returncode, rc.stderr[:500]))
            return 1
        c_texto = rc.stdout
        if '__gen_id_inline' not in c_texto or '__gen_id_auto' not in c_texto:
            print('FALLA no se renombraron palabras reservadas C')
            return 1
        c_path = os.path.join(td, 'reservadas.c')
        with open(c_path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(c_texto)
        cc = 'gcc' if os.name == 'nt' else 'cc'
        r2 = subprocess.run([cc, '-std=c11', '-O0', '-o',
                             os.path.join(td, 'reservadas.exe'), c_path],
                            cwd=td, env=env, capture_output=True, text=True,
                            encoding='utf-8', errors='replace', timeout=120)
        if r2.returncode != 0:
            print('FALLA gcc C generado:', ((r2.stderr or '') + (r2.stdout or ''))[:1000])
            return 1
        r3 = subprocess.run([os.path.join(td, 'reservadas.exe')], cwd=td,
                            env=env, capture_output=True, text=True,
                            encoding='utf-8', errors='replace', timeout=60)
        ok = r3.returncode == 4 and r3.stdout == ''
        print('RESERVADAS C: ejecucion rc=%d stdout=%r %s' % (
            r3.returncode, r3.stdout, 'OK' if ok else 'FALLA'))
        return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
