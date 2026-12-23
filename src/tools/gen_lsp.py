#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GENESIS LSP basico (JSON-RPC por stdio)."""
import json
import sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.stdin.reconfigure(encoding='utf-8', errors='replace')
DOCT = {}
PALABRAS = ['module', 'use', 'struct', 'trait', 'impl', 'fn', 'let', 'mut', 'if',
            'else', 'for', 'in', 'while', 'match', 'return', 'break', 'continue',
            'assert', 'panic', 'println', 'lee', 'argv', 'gpu', 'rt', 'i32', 'f32', 'f64',
            'bool', 'str', 'void']

def envia(obj):
    cuerpo = json.dumps(obj).encode('utf-8')
    sys.stdout.buffer.write(b'Content-Length: %d\r\n\r\n' % len(cuerpo) + cuerpo)
    sys.stdout.buffer.flush()

def responde(id_, resultado):
    envia({'jsonrpc': '2.0', 'id': id_, 'result': resultado})

def procesa(msg):
    metodo = msg.get('method')
    id_ = msg.get('id')
    if metodo == 'initialize':
        responde(id_, {'capabilities': {'hoverProvider': True,
                                        'completionProvider': {'triggerCharacters': [' ', '.']},
                                        'textDocumentSync': 1},
                       'serverInfo': {'name': 'genesis-lsp', 'version': '0.1'}})
    elif metodo == 'textDocument/didOpen':
        doc = msg['params']['textDocument']
        DOCT[doc['uri']] = doc.get('text', '')
    elif metodo == 'textDocument/didChange':
        uri = msg['params']['textDocument']['uri']
        cambios = msg['params'].get('contentChanges') or []
        if cambios:
            DOCT[uri] = cambios[-1].get('text', DOCT.get(uri, ''))
    elif metodo == 'textDocument/hover':
        uri = msg['params']['textDocument']['uri']
        pos = msg['params']['position']
        lineas = DOCT.get(uri, '').splitlines()
        texto = lineas[pos['line']] if pos['line'] < len(lineas) else ''
        palabra = ''
        for p in texto.replace('(', ' ').replace(')', ' ').split():
            if p.isidentifier():
                palabra = p
        if palabra in PALABRAS:
            responde(id_, {'contents': {'kind': 'markdown', 'value': '**%s** - palabra de GENESIS' % palabra}})
        else:
            responde(id_, None)
    elif metodo == 'textDocument/completion':
        responde(id_, {'isIncomplete': False, 'items': [{'label': p, 'kind': 14} for p in PALABRAS]})
    elif metodo == 'shutdown':
        responde(id_, None)

def main():
    while True:
        cabecera = b''
        while not cabecera.endswith(b'\r\n\r\n'):
            b = sys.stdin.buffer.read(1)
            if not b:
                return
            cabecera += b
        longitud = 0
        for l in cabecera.decode('ascii', 'replace').split('\r\n'):
            if l.lower().startswith('content-length:'):
                longitud = int(l.split(':')[1])
        cuerpo = sys.stdin.buffer.read(longitud)
        try:
            msg = json.loads(cuerpo)
        except Exception:
            continue
        if msg.get('method') == 'exit':
            return
        procesa(msg)


if __name__ == '__main__':
    main()
