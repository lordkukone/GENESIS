# -*- coding: utf-8 -*-
"""Pasa el lexer GENESIS (lexer3 con split t.0.1) por TODOS los tests/programas/*.gen
y compara con el lex() de Python: mismo tipo|valor|linea|columna + EOF.
Uso: python lex_paridad_lote.py
"""
import glob, os, subprocess, sys

sys.path.insert(0, r"G:\GENESIS\src\parser")
from gen_parser import lex, ErrorSintaxis

TEMPLATE = r"H:\Xoxete\workspace\lexer3_genesis.gen"
SALIDA = r"H:\Xoxete\workspace\lexlote"
os.makedirs(SALIDA, exist_ok=True)

t = open(TEMPLATE, encoding="utf-8").read()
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


def main():
    archivos = sorted(glob.glob(r"G:\GENESIS\tests\programas\*.gen"))
    ok = dif = skip = 0
    fallos = []
    for ruta in archivos:
        nombre = os.path.basename(ruta)
        fuente = open(ruta, encoding="utf-8").read()
        if fuente.startswith("\ufeff"):
            skip += 1; continue           # BOM: carencia conocida del lexer GENESIS
        try:
            tk = lex(fuente)
        except ErrorSintaxis:
            skip += 1; continue            # fuente con error de lex: no es comparable
        except Exception:
            skip += 1; continue
        esperado = ["%s|%s|%d|%d" % (a, b, c, d) for a, b, c, d in tk if a != "EOF"]
        esperado.append("EOF||%d|%d" % (tk[-1][2], tk[-1][3]))
        codigo = HEAD + "    mut src: String = String::nuevo();\n" + bloque(fuente) + "\n" + TAIL
        f = os.path.join(SALIDA, nombre.replace(".gen", "_lex.gen"))
        open(f, "w", encoding="utf-8", newline="\n").write(codigo)
        r = subprocess.run([sys.executable, r"G:\GENESIS\src\tools\gen_cli.py", "run", f, "--via", "c"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        obtenido = [l.strip() for l in r.stdout.splitlines() if l.strip()]
        if obtenido == esperado:
            ok += 1
        else:
            dif += 1
            if len(fallos) < 8:
                det = "len %d/%d" % (len(obtenido), len(esperado))
                for i, (a, b) in enumerate(zip(esperado, obtenido)):
                    if a != b:
                        det = "pos %d: py=%r gen=%r" % (i, a, b); break
                fallos.append((nombre, det))
    print("LOTE lexer: %d archivos · OK %d · DIF %d · skip %d" % (len(archivos), ok, dif, skip))
    for n, d in fallos:
        print("  DIF", n, "->", d)


if __name__ == "__main__":
    main()
