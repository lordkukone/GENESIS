# -*- coding: utf-8 -*-
"""Pasa el lexer GENESIS (lexer3 con split t.0.1) por tests/programas/*.gen
y compara con el lex() de Python: mismo tipo|valor|linea|columna + EOF.

Uso:
  python stage1/paridad_lexer.py
  python stage1/paridad_lexer.py --lotes 4 --lote 0
"""
import argparse
import glob
import os
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, 'src', 'parser'))
from gen_parser import lex, ErrorSintaxis  # noqa: E402

TEMPLATE = os.path.join(RAIZ, 'stage1', 'lexer.gen')
CLI = os.path.join(RAIZ, 'src', 'tools', 'gen_cli.py')
PROGRAMAS = os.path.join(RAIZ, 'tests', 'programas')

with open(TEMPLATE, encoding="utf-8") as _f:
    t = _f.read()
i0 = t.index("    mut src: String = String::nuevo();")
i1 = t.index("    let n = src.len();", i0)
HEAD, TAIL = t[:i0], t[i1:]


def bloque(texto):
    lineas = []
    crudas = texto.split("\n")
    termina_nl = texto.endswith("\n")
    if termina_nl:
        crudas = crudas[:-1]          # el elemento vacio tras el ultimo \n no lleva linea
    for idx, linea in enumerate(crudas):
        segs = linea.split('"')
        parts = []
        for k, seg in enumerate(segs):
            if k % 2 == 0:
                if seg:
                    parts.append('src.push_str("%s");' % seg)
            else:
                if seg:
                    parts.append('src.push(34); src.push_str("%s"); src.push(34);' % seg)
                else:
                    parts.append('src.push(34);')
        if idx < len(crudas) - 1 or termina_nl:
            parts.append("src.push(10);")
        lineas.append("    " + " ".join(parts))
    return "\n".join(lineas)


def main(argv=None):
    ap = argparse.ArgumentParser(description='Paridad del lexer GENESIS contra Python por lotes.')
    ap.add_argument('--lotes', type=int, default=1, help='numero total de lotes (por defecto 1)')
    ap.add_argument('--lote', type=int, default=0, help='lote a ejecutar, desde 0')
    ap.add_argument('--timeout', type=int, default=300, help='segundos maximos por archivo')
    args = ap.parse_args(argv)
    if args.lotes < 1 or not (0 <= args.lote < args.lotes):
        ap.error('se requiere 0 <= --lote < --lotes y --lotes >= 1')

    archivos = sorted(glob.glob(os.path.join(PROGRAMAS, '*.gen')))
    total = len(archivos)
    if args.lotes > 1:
        ini = total * args.lote // args.lotes
        fin = total * (args.lote + 1) // args.lotes
        archivos = archivos[ini:fin]

    ok = dif = skip = 0
    fallos = []
    with tempfile.TemporaryDirectory(prefix='genesis_lex_') as salida:
        for ruta in archivos:
            nombre = os.path.basename(ruta)
            with open(ruta, encoding="utf-8") as f:
                fuente = f.read()
            if fuente.startswith("\ufeff"):
                skip += 1
                continue           # BOM: carencia conocida del lexer GENESIS
            try:
                tk = lex(fuente)
            except ErrorSintaxis:
                skip += 1
                continue            # fuente con error de lex: no es comparable
            except Exception:
                skip += 1
                continue
            esperado = ["%s|%s|%d|%d" % (a, b, c, d) for a, b, c, d in tk if a != "EOF"]
            esperado.append("EOF||%d|%d" % (tk[-1][2], tk[-1][3]))
            codigo = HEAD + "    mut src: String = String::nuevo();\n" + bloque(fuente) + "\n" + TAIL
            f = os.path.join(salida, nombre.replace(".gen", "_lex.gen"))
            with open(f, "w", encoding="utf-8", newline="\n") as fs:
                fs.write(codigo)
            try:
                r = subprocess.run(
                    [sys.executable, CLI, "run", f, "--via", "c"],
                    cwd=RAIZ, capture_output=True, text=True, encoding="utf-8",
                    errors="replace", timeout=args.timeout)
            except Exception as e:
                dif += 1
                if len(fallos) < 8:
                    fallos.append((nombre, "error: %s" % e))
                continue
            obtenido = [l.strip() for l in r.stdout.splitlines() if l.strip()]
            if r.returncode == 0 and obtenido == esperado:
                ok += 1
            else:
                dif += 1
                if len(fallos) < 8:
                    if r.returncode != 0:
                        det = "rc %d: %s" % (r.returncode, r.stderr.strip()[:300])
                    else:
                        det = "len %d/%d" % (len(obtenido), len(esperado))
                        for i, (a, b) in enumerate(zip(esperado, obtenido)):
                            if a != b:
                                det = "pos %d: py=%r gen=%r" % (i, a, b)
                                break
                    fallos.append((nombre, det))
    etiqueta = "LOTE lexer"
    if args.lotes > 1:
        etiqueta = "LOTE lexer %d/%d" % (args.lote + 1, args.lotes)
    print("%s: %d archivos · OK %d · DIF %d · skip %d" % (
        etiqueta, len(archivos), ok, dif, skip))
    for n, d in fallos:
        print("  DIF", n, "->", d)
    return 1 if dif else 0


if __name__ == "__main__":
    sys.exit(main())
