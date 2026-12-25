# -*- coding: utf-8 -*-
"""GENESIS - gestor minimo de paquetes locales (`genesis.json`).

Un proyecto tiene `genesis.json` en su raiz:
    {"nombre": "demo", "version": "0.1.0", "deps": {"alias": "../ruta"}}

`rutas_busqueda(raiz)` devuelve los directorios donde `parsear_archivo` debe
buscar modulos importados con `use alias::modulo;`. Los paquetes son rutas
locales (sin descarga de red), suficiente para proyectos y biblioteca estandar.
"""
import json
import os

MANIFIESTO = 'genesis.json'


def ruta_manifest(raiz):
    return os.path.join(os.path.abspath(raiz), MANIFIESTO)


def carga(raiz):
    ruta = ruta_manifest(raiz)
    if not os.path.isfile(ruta):
        return None
    with open(ruta, encoding='utf-8') as f:
        datos = json.load(f)
    datos.setdefault('nombre', os.path.basename(os.path.abspath(raiz)) or 'demo')
    datos.setdefault('version', '0.1.0')
    datos.setdefault('deps', {})
    return datos


def guarda(raiz, datos):
    with open(ruta_manifest(raiz), 'w', encoding='utf-8') as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
        f.write('\n')


def init(raiz, nombre=None):
    raiz = os.path.abspath(raiz)
    os.makedirs(raiz, exist_ok=True)
    datos = carga(raiz)
    if datos is None:
        datos = {'nombre': nombre or os.path.basename(raiz) or 'demo',
                 'version': '0.1.0', 'deps': {}}
        guarda(raiz, datos)
    return datos


def add(raiz, alias, ruta_dep):
    raiz = os.path.abspath(raiz)
    datos = init(raiz)
    if not (alias.replace('_', '').isalnum() and alias and alias[0].isalpha()):
        raise ValueError('alias de paquete invalido: %r' % alias)
    destino = os.path.abspath(os.path.join(raiz, ruta_dep))
    if not os.path.isdir(destino):
        raise ValueError('la ruta de dependencia no existe: %s' % destino)
    rel = os.path.relpath(destino, raiz).replace(os.sep, '/')
    datos['deps'][alias] = rel
    guarda(raiz, datos)
    return datos


def listar(raiz):
    datos = carga(raiz)
    if datos is None:
        return []
    salida = []
    for alias, dep in sorted(datos.get('deps', {}).items()):
        ruta = os.path.normpath(os.path.join(os.path.abspath(raiz), dep))
        salida.append({'alias': alias, 'ruta': ruta, 'existe': os.path.isdir(ruta)})
    return salida


def rutas_busqueda(raiz):
    """Directorios de modulos: raiz/src, raiz y raiz/src de cada dependencia."""
    raiz = os.path.abspath(raiz)
    rutas = [os.path.join(raiz, 'src'), raiz]
    datos = carga(raiz)
    if datos:
        for alias, dep in sorted(datos.get('deps', {}).items()):
            base = os.path.normpath(os.path.join(raiz, dep))
            rutas.extend([os.path.join(base, 'src'), base])
            # permite `use alias::modulo` cuando el paquete usa subcarpeta alias
            enlace = os.path.join(raiz, 'src', alias)
            if os.path.isdir(enlace):
                rutas.append(enlace)
    # sin duplicados y conservando orden
    vistas = set()
    salida = []
    for r in rutas:
        if r not in vistas:
            vistas.add(r)
            salida.append(r)
    return salida
