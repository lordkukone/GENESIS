# -*- coding: utf-8 -*-
"""Genera stage1/gen_pipeline.gen y stage1/gen_opt_ssa.gen.

Cada modulo se copia con sus simbolos de nivel superior prefijados (ssa_, ef_,
ver_, pas_, opt_) para evitar colisiones; gen_cfg.gen queda fuera porque sus
funciones no son alcanzables desde el pipeline. El GLUE expone funciones de
etapa que reciben y devuelven resultados y ejecuta una unica cadena integrada:
SSA -> efectos -> verificador -> pases -> optimizador -> verificador final,
con efectos reales en los casos que tienen fuente .gen. El optimizador escrito
a mano vive en stage1/gen_opt_ssa_base.gen; el generador compone
stage1/gen_opt_ssa.gen (base + verificador filtrado) y compone el pipeline
desde el base, sin leer ni reescribir el artefacto generado.

Oráculo Python de paridad: el generador oficial es stage1/genera_pipeline.gen
(el GLUE vive en stage1/pipeline_glue.txt y es la unica copia versionada).
Comando oficial: PYTHONDONTWRITEBYTECODE=1 python src/tools/gen_cli.py run stage1/genera_pipeline.gen --via c
Comando de paridad: PYTHONDONTWRITEBYTECODE=1 python stage1/paridad_genera_pipeline.py
"""
import os
import re

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULOS = [
    ('ssa', 'stage1/gen_ssa.gen'),
    ('ef', 'stage1/gen_efectos.gen'),
    ('ver', 'stage1/gen_verificador.gen'),
    ('pas', 'stage1/gen_pases_ssa.gen'),
    ('opt', 'stage1/gen_opt_ssa_base.gen'),
]

with open(os.path.join(RAIZ, 'stage1', 'pipeline_glue.txt'), encoding='utf-8') as _fg:
    GLUE = _fg.read()



def renombra_ids(txt, mapping):
    bs = chr(92)
    out = []
    i = 0
    n = len(txt)
    while i < n:
        c = txt[i]
        if c == '"':
            j = i + 1
            while j < n:
                if txt[j] == bs:
                    j += 2
                    continue
                if txt[j] == '"':
                    j += 1
                    break
                j += 1
            out.append(txt[i:j])
            i = j
            continue
        if c == '/' and i + 1 < n and txt[i + 1] == '/':
            j = txt.find(chr(10), i)
            if j < 0:
                j = n
            out.append(txt[i:j])
            i = j
            continue
        if c.isalpha() or c == '_':
            j = i + 1
            while j < n and (txt[j].isalnum() or txt[j] == '_'):
                j += 1
            w = txt[i:j]
            out.append(mapping.get(w, w))
            i = j
            continue
        out.append(c)
        i += 1
    return ''.join(out)


def quita_main(txt):
    """Elimina la funcion main() del modulo antes de renombrar: el pipeline solo usa sus etapas."""
    return re.sub(r'(?ms)^fn main\(\) -> i32 \{\n.*?^\}\n?', '', txt, count=1)


def _es_letra(c):
    return ('a' <= c <= 'z') or ('A' <= c <= 'Z') or c == '_'


def _es_word(c):
    return _es_letra(c) or ('0' <= c <= '9')


def _palabras(txt):
    res = []
    i = 0
    n = len(txt)
    while i < n:
        c = txt[i]
        if c == '"':
            i += 1
            while i < n:
                if txt[i] == chr(92):
                    i += 2
                    continue
                if txt[i] == '"':
                    i += 1
                    break
                i += 1
            continue
        if c == '/' and i + 1 < n and txt[i + 1] == '/':
            j = txt.find('\n', i)
            i = n if j < 0 else j
            continue
        if _es_letra(c):
            j = i + 1
            while j < n and _es_word(txt[j]):
                j += 1
            res.append(txt[i:j])
            i = j
            continue
        i += 1
    return res


def _decls(txt):
    ls = txt.split('\n')
    res = []
    i = 0
    while i < len(ls):
        l = ls[i]
        if not (l.startswith('fn ') or l.startswith('struct ')
                or l.startswith('enum ')):
            i += 1
            continue
        m = re.match(r'^(fn|struct|enum)\s+([A-Za-z_]\w*)', l)
        if not m:
            i += 1
            continue
        fin = i
        if not l.rstrip().endswith('}'):
            fin = i + 1
            while fin < len(ls) and ls[fin] != '}':
                fin += 1
        res.append((m.group(1), m.group(2), i, fin,
                    '\n'.join(ls[i:fin + 1])))
        i = fin + 1
    return res


def _filtra_modulo(txt, vivas):
    ls = txt.split('\n')
    borrar = set()
    queda = False
    for kind, name, ini, fin, _body in _decls(txt):
        if kind == 'fn' and name not in vivas:
            for k in range(ini, fin + 1):
                borrar.add(k)
        else:
            queda = True
    if not queda:
        return None
    return '\n'.join(l for i, l in enumerate(ls) if i not in borrar)


def _alcanzables(funciones, raiz):
    vivas = set()
    cola = [raiz]
    while cola:
        fn = cola.pop()
        if fn in vivas or fn not in funciones:
            continue
        vivas.add(fn)
        for w in _palabras(funciones[fn]):
            if w in funciones and w not in vivas:
                cola.append(w)
    return vivas


def main():
    modulos = []
    ver_mod = ''
    opt_base = ''
    for pref, ruta in MODULOS:
        ruta_abs = os.path.join(RAIZ, ruta)
        with open(ruta_abs, encoding='utf-8') as f:
            txt = f.read()
        txt = txt.replace('\r\n', '\n').lstrip('\ufeff')
        if ruta == 'stage1/gen_opt_ssa_base.gen':
            opt_base = txt.rstrip('\n')
        txt = re.sub(r'^module\s+[^;]+;\s*\n', '', txt, flags=re.M)
        txt = quita_main(txt)
        decls = re.findall(r'^(fn|struct|enum)\s+([A-Za-z_]\w*)', txt, re.M)
        nombres = {n for _k, n in decls}
        mapping = {n: pref + '_' + n for n in nombres}
        txt = renombra_ids(txt, mapping)
        modulos.append((ruta, txt))
        if ruta == 'stage1/gen_verificador.gen':
            ver_mod = txt
    ver_funcs = {name: body for kind, name, _i, _f, body in _decls(ver_mod)
                 if kind == 'fn'}
    ver_mod = _filtra_modulo(
        ver_mod, _alcanzables(ver_funcs, 'ver_verifica_con_efectos_pruebas'))
    opt_salida = os.path.join(RAIZ, 'stage1', 'gen_opt_ssa.gen')
    opt_out = (opt_base + '\n\n// INICIO verificador embebido (generado; no editar a mano)\n'
               + ver_mod + '// FIN verificador embebido\n')
    with open(opt_salida, 'w', encoding='utf-8', newline='\n') as f:
        f.write(opt_out)
    funciones = {}
    for _ruta, txt in modulos + [('glue', GLUE)]:
        for kind, name, _ini, _fin, body in _decls(txt):
            if kind == 'fn':
                funciones[name] = body
    vivas = _alcanzables(funciones, 'main')
    partes = ['// STAGE1 pipeline unificado: generado por stage1/genera_pipeline.gen\n']
    for ruta, txt in modulos:
        filtrado = _filtra_modulo(txt, vivas)
        if filtrado is not None:
            partes.append('\n// ===== ' + ruta + ' =====\n')
            partes.append(filtrado)
    partes.append(GLUE)
    salida = os.path.join(RAIZ, 'stage1', 'gen_pipeline.gen')
    with open(salida, 'w', encoding='utf-8', newline='\n') as f:
        f.write(''.join(partes))
    print('generado:', os.path.relpath(salida, RAIZ))


if __name__ == '__main__':
    main()
