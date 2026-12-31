# -*- coding: utf-8 -*-
"""Ensena GENESIS al Qwen4 pidiendole un programa, y VALIDA su respuesta con
nuestro propio parser. El circulo: IA escribe -> compilador verifica.
"""
import json
import os
import sys
import urllib.request

_RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_RAIZ, 'src', 'parser'))
sys.path.insert(0, os.path.join(_RAIZ, 'src', 'semantica'))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from gen_parser import parsear  # noqa: E402
from gen_tipos import analiza, ErrorTipos  # noqa: E402

_ruta_spec = os.environ.get('GENESIS_QWEN_SPEC', '')
if not _ruta_spec:
    print('falta GENESIS_QWEN_SPEC con el prompt del modelo')
    raise SystemExit(2)
SPEC = open(_ruta_spec, encoding='utf-8').read()
_url = os.environ.get('GENESIS_LLM_URL', '')
if not _url:
    print('falta GENESIS_LLM_URL (compatible OpenAI)')
    raise SystemExit(2)
if not _url.rstrip('/').endswith('/v1'):
    _url = _url.rstrip('/') + '/v1'
_url = _url.rstrip('/') + '/chat/completions'

PETICION = ('Escribe SOLO el codigo de un programa GENESIS que calcule la suma de los '
            'numeros del 1 al 100 en un bucle for y devuelva el total. Sin explicacion.')

cuerpo = {
    'model': 'qwen4',
    'max_tokens': 500,
    'messages': [
        {'role': 'system', 'content': SPEC},
        {'role': 'user', 'content': PETICION},
    ],
}
req = urllib.request.Request(_url,
                             data=json.dumps(cuerpo).encode(),
                             headers={'Content-Type': 'application/json'})
try:
    r = json.load(urllib.request.urlopen(req, timeout=600))
except Exception as e:
    print('ERROR llamando al Qwen4:', e)
    raise SystemExit(1)

msg = r['choices'][0]['message']
texto = (msg.get('content') or '').strip()
if not texto:
    texto = (msg.get('reasoning_content') or '').strip()
print('--- lo que escribe el Qwen4 ---')
print(texto[:1500])
print()

# quitar bloques de markdown si los pone
if '```' in texto:
    import re
    m = re.search(r'```\w*\n(.*?)```', texto, re.S)
    if m:
        texto = m.group(1)

print('--- validacion con NUESTRO parser ---')
try:
    ast = parsear(texto)
    print('PARSEA OK: %s' % ast.kind)
    from gen_tipos import analiza, ErrorTipos
    try:
        analiza(ast)
        print('TIPOS OK')
    except ErrorTipos as e:
        print('ERROR DE TIPOS:', e)
except Exception as e:
    print('NO PARSEA:', str(e)[:300])
