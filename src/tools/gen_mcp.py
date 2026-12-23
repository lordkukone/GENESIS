
def envia(obj):
    cuerpo = json.dumps(obj).encode('utf-8')
    sys.stdout.buffer.write(b'Content-Length: %d\r\n\r\n' % len(cuerpo) + cuerpo)
    sys.stdout.buffer.flush()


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
        try:
            msg = json.loads(sys.stdin.buffer.read(longitud))
        except Exception:
            continue
        metodo = msg.get('method')
        id_ = msg.get('id')
        if metodo == 'initialize':
            envia({'jsonrpc': '2.0', 'id': id_, 'result': {'protocolVersion': '2025-06-18',
                                                          'capabilities': {'tools': {}},
                                                          'serverInfo': {'name': 'genesis-mcp', 'version': '0.1'}}})
        elif metodo == 'tools/list':
            envia({'jsonrpc': '2.0', 'id': id_, 'result': {'tools': HERRAMIENTAS}})
        elif metodo == 'tools/call':
            nombre = msg['params']['name']
            args = msg['params'].get('arguments') or {}
            try:
                texto = ejecuta(nombre, args)
                envia({'jsonrpc': '2.0', 'id': id_, 'result': {'content': [{'type': 'text', 'text': texto}]}})
            except Exception as e:
                envia({'jsonrpc': '2.0', 'id': id_, 'result': {'isError': True,
                                                              'content': [{'type': 'text', 'text': str(e)[:800]}]}})
        elif id_ is not None:
            envia({'jsonrpc': '2.0', 'id': id_, 'result': None})


if __name__ == '__main__':
    main()
