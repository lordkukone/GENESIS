# -*- coding: utf-8 -*-
"""Genera el dataset de instruccion para la LoRA de GENESIS.
Fuentes: tests/programas/*.gen (con su resultado esperado) y docs.
Salida: dataset/dataset.jsonl (formato chat para unsloth)
"""
import json
import os
import re

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROGS = os.path.join(RAIZ, 'tests', 'programas')
DOCS = os.path.join(RAIZ, 'docs')
SALIDA = os.path.join(RAIZ, 'dataset')
os.makedirs(SALIDA, exist_ok=True)

ejemplos = []


def describe(texto, nombre):
    m = re.search(r'//\s*esperado:\s*(-?\d+)', texto)
    if m:
        return 'Escribe un programa GENESIS que devuelva %s al ejecutarse.' % m.group(1)
    m = re.search(r'//\s*error:\s*(\w+)', texto)
    if m:
        return 'Escribe un programa GENESIS que provoque un error de %s (para probar el compilador).' % m.group(1)
    return 'Escribe un programa GENESIS de ejemplo (%s).' % nombre


# 1) programas de test
for n in sorted(os.listdir(PROGS)):
    if not n.endswith('.gen'):
        continue
    texto = open(os.path.join(PROGS, n), encoding='utf-8').read()
    ejemplos.append({
        'instruccion': describe(texto, n),
        'respuesta': texto.strip(),
        'fuente': n,
    })

# 2) snippets de los documentos: bloques ```genesis ... ```
for d in sorted(os.listdir(DOCS)):
    if not d.endswith('.md'):
        continue
    doc = open(os.path.join(DOCS, d), encoding='utf-8', errors='replace').read()
    for bloque in re.findall(r'```genesis\n(.*?)```', doc, re.S):
        if len(bloque.strip()) > 40:
            ejemplos.append({
                'instruccion': 'Escribe un ejemplo de GENESIS para: %s' % os.path.splitext(d)[0].replace('GENESIS_', '').replace('_', ' ').lower(),
                'respuesta': bloque.strip(),
                'fuente': d,
            })

# formato chat (el que espera unsloth)
with open(os.path.join(SALIDA, 'dataset.jsonl'), 'w', encoding='utf-8') as f:
    for e in ejemplos:
        fila = {'messages': [
            {'role': 'user', 'content': e['instruccion']},
            {'role': 'assistant', 'content': e['respuesta']},
        ], 'fuente': e['fuente']}
        f.write(json.dumps(fila, ensure_ascii=False) + '\n')

print('ejemplos generados:', len(ejemplos))
from collections import Counter
print('por fuente:', dict(Counter(e['fuente'] for e in ejemplos)))
print('escrito en:', os.path.join(SALIDA, 'dataset.jsonl'))
