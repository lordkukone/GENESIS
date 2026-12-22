# -*- coding: utf-8 -*-
"""Utilidades comunes de los runners de pruebas de GENESIS."""
import re


def esperado(texto):
    m = re.search(r'//\s*esperado:\s*(-?\d+)', texto)
    if m:
        return ('valor', int(m.group(1)))
    m = re.search(r'//\s*error:\s*(\w+)(?:\s+linea\s+(\d+)\s+columna\s+(\d+))?', texto)
    if m:
        linea = int(m.group(2)) if m.group(2) else None
        columna = int(m.group(3)) if m.group(3) else None
        return ('error', (m.group(1), linea, columna))
    m = re.search(r'//\s*panico:\s*(.+)', texto)
    if m:
        return ('panico', m.group(1).strip())
    return (None, None)


def argumentos(texto):
    m = re.search(r'//\s*argv:\s*(.*)', texto)
    return m.group(1).split() if m else []


def ubicacion_correcta(error, valor):
    _, linea, columna = valor
    return linea is None or (error.linea == linea and error.columna == columna)


def panico_correcto(rc, salida, mensaje):
    return rc != 0 and mensaje in salida
