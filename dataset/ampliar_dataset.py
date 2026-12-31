# -*- coding: utf-8 -*-
"""Amplia el dataset de GENESIS con variaciones VALIDADAS por nuestro parser/tipos.
- Renombra variables y constantes.
- Solo entra lo que nuestro compilador acepta.
Salida: dataset/dataset_ampliado.jsonl
"""
import json
import os
import random
import re
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, 'src', 'parser'))
sys.path.insert(0, os.path.join(RAIZ, 'src', 'semantica'))
from gen_parser import parsear  # noqa: E402
from gen_tipos import ErrorTipos, analiza  # noqa: E402

random.seed(7)
PROGS = os.path.join(RAIZ, 'tests', 'programas')
SALIDA = os.path.join(RAIZ, 'dataset', 'dataset_ampliado.jsonl')

NOMBRES = ['valor', 'dato', 'x1', 'cuenta', 'tmp', 'res', 'n', 'cantidad']


def variar(texto):
    # renombrar variables sencillas (las declaradas con let/mut y parametros)
    declaradas = re.findall(r'\b(?:let|mut)\s+(\w+)\s*=', texto)
    declaradas += re.findall(r'fn\s+\w+\(([^)]*)\)', texto)
    cambio = dict()
    for d in set(re.findall(r'\b[a-zA-Z_]\w*\b', texto)):
        if d in ('fn', 'let', 'mut', 'if', 'else', 'for', 'in', 'while', 'return', 'module', 'i32', 'println', 'gpu', 'cuda', 'tensor'):
            continue
        if d in ('main', 'suma'):
            continue
        if random.random() < 0.4:
            cambio[d] = random.choice(NOMBRES) + str(random.randint(1, 9))
    for viejo, nuevo in cambio.items():
        if nuevo == viejo:
            continue
        texto = re.sub(r'\b%s\b' % re.escape(viejo), nuevo, texto)
    # cambiar numeros pequeños
    def cambia_num(m):
        n = int(m.group(0))
        if 0 < n < 20 and random.random() < 0.5:
            return str(max(1, n + random.choice([-1, 1])))
        return m.group(0)
    texto = re.sub(r'(?<![\w.])\d+(?![\w.])', cambia_num, texto)
    return texto


def valido(texto):
    try:
        ast = parsear(texto)
        analiza(ast)
        return True
    except Exception:
        return False


filas = []
for n in sorted(os.listdir(PROGS)):
    if not n.endswith('.gen'):
        continue
    original = open(os.path.join(PROGS, n), encoding='utf-8').read()
    lineas = [l for l in original.splitlines() if not l.strip().startswith('//')]
    base = '\n'.join(lineas)
    if not valido(base):
        continue
    filas.append({'instruccion': 'Escribe el programa GENESIS del archivo %s.' % n, 'respuesta': base.strip(), 'fuente': n})
    generadas = 0
    for _ in range(30):
        if generadas >= 6:
            break
        v = variar(base)
        if v.strip() == base.strip() or not valido(v):
            continue
        filas.append({'instruccion': 'Escribe una variante valida de un programa GENESIS (mismo estilo, otros nombres y numeros).',
                      'respuesta': v.strip(), 'fuente': n + ' (variante)'})
        generadas += 1

os.makedirs(os.path.dirname(SALIDA), exist_ok=True)
with open(SALIDA, 'w', encoding='utf-8') as f:
    for fila in filas:
        f.write(json.dumps({'messages': [
            {'role': 'user', 'content': fila['instruccion']},
            {'role': 'assistant', 'content': fila['respuesta']}],
            'fuente': fila['fuente']}, ensure_ascii=False) + '\n')

print('ejemplos:', len(filas))
print('escrito:', SALIDA)
