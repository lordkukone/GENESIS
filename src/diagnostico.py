# -*- coding: utf-8 -*-
"""GENESIS - diagnósticos uniformes para todas las fases del compilador.

Formato estable:
    ruta:linea:columna: fase[codigo] mensaje

Las fases existentes conservan sus excepciones (SyntaxError, ErrorTipos,
ErrorIR, DiagnosticoAST); este módulo las convierte a un objeto común y ofrece
una ejecución completa del frontend que nunca lanza excepciones.
"""
import json
import os
import re
import sys

RAIZ = os.path.dirname(os.path.abspath(__file__))
for _sub in ('parser', 'semantica', 'ir', 'compiler'):
    _ruta = os.path.join(RAIZ, _sub)
    if _ruta not in sys.path:
        sys.path.insert(0, _ruta)

_RE_LINEA = re.compile(r'linea\s+(\d+)(?:,\s*columna\s+(\d+))?')
_RE_PREFIJO = re.compile(r'^linea\s+\d+(?:,\s*columna\s+\d+)?:\s*')


class ErrorBackend(Exception):
    """Error de backend con codigo, mensaje y posicion uniformes."""
    fase = 'backend'
    codigo_defecto = 'BKD001'

    def __init__(self, mensaje, linea=None, columna=1, codigo=None,
                 fase=None):
        self.fase = fase or type(self).fase
        self.codigo = codigo or type(self).codigo_defecto
        self.mensaje = mensaje
        self.linea = linea
        self.columna = columna
        if self.linea is not None and self.columna is None:
            self.columna = 1
        super().__init__(self._formato())

    def _formato(self):
        if self.linea is not None:
            return 'linea %s, columna %s [%s]: %s' % (
                self.linea, self.columna, self.codigo, self.mensaje)
        return '[%s]: %s' % (self.codigo, self.mensaje)

    def __str__(self):
        return self._formato()

    def to_dict(self):
        return {'fase': self.fase, 'codigo': self.codigo,
                'mensaje': self.mensaje, 'linea': self.linea,
                'columna': self.columna, 'ruta': ''}


class ErrorBackendNoSoportado(ErrorBackend, NotImplementedError):
    """Error de backend por una construccion no soportada."""
    codigo_defecto = 'BKD002'


class ErrorBackendParametros(ErrorBackend, ValueError):
    """Error de backend por parametros invalidos."""
    codigo_defecto = 'BKD003'


class ErrorBackendRuntime(ErrorBackend, RuntimeError):
    """Error de backend por fallo de herramienta o compilacion."""
    codigo_defecto = 'BKD001'


class DiagnosticoUniforme(object):
    def __init__(self, fase, codigo, mensaje, ruta='', linea=None,
                 columna=None, severidad='error'):
        self.fase = fase
        self.codigo = codigo
        self.mensaje = mensaje
        self.ruta = ruta
        self.linea = linea
        self.columna = columna
        self.severidad = severidad

    def to_dict(self):
        return {
            'fase': self.fase,
            'codigo': self.codigo,
            'severidad': self.severidad,
            'ruta': self.ruta,
            'linea': self.linea,
            'columna': self.columna,
            'mensaje': self.mensaje,
        }

    def __str__(self):
        pos = self.ruta or '<memoria>'
        if self.linea is not None:
            pos += ':%s' % self.linea
            if self.columna is not None:
                pos += ':%s' % self.columna
        return '%s: %s[%s] %s' % (pos, self.fase, self.codigo, self.mensaje)

    def __repr__(self):
        return 'DiagnosticoUniforme(%r)' % self.to_dict()


def _extrae(exc):
    """Obtiene linea, columna y mensaje limpio de una excepcion o diagnostico."""
    linea = getattr(exc, 'linea', None)
    columna = getattr(exc, 'columna', None)
    mensaje = getattr(exc, 'mensaje', None) or str(exc)
    if linea is None:
        m = _RE_LINEA.search(mensaje)
        if m:
            linea = int(m.group(1))
            columna = int(m.group(2)) if m.group(2) else None
    return linea, columna, _RE_PREFIJO.sub('', mensaje)


def _codigo_desde_excepcion(exc, codigo=None):
    return getattr(exc, 'codigo', None) or codigo or {
        'SyntaxError': 'SYN001',
        'NotImplementedError': 'BKD002',
        'FileNotFoundError': 'IO001',
    }.get(type(exc).__name__, 'GEN001')


def _convierte_diagnostico(d, fase, ruta, codigo=None):
    linea, columna, mensaje = _extrae(d)
    return DiagnosticoUniforme(
        getattr(d, 'fase', None) or fase,
        getattr(d, 'codigo', None) or codigo or 'GEN001',
        mensaje, ruta, linea, columna)


def desde_excepcion(exc, fase='desconocida', ruta='', codigo=None):
    """Convierte cualquier excepcion del compilador en diagnostico uniforme."""
    diagnosticos = getattr(exc, 'diagnosticos', None)
    if diagnosticos:
        return [_convierte_diagnostico(d, fase, ruta, codigo)
                for d in diagnosticos]
    linea, columna, mensaje = _extrae(exc)
    return [DiagnosticoUniforme(
        getattr(exc, 'fase', None) or fase,
        _codigo_desde_excepcion(exc, codigo), mensaje, ruta,
        linea, columna)]


def analiza_fuente(texto, ruta='<memoria>', efectos=False, rutas_extra=None):
    """Ejecuta parser -> AST -> semántica -> IR -> verificador.

    Devuelve (diagnosticos, artefactos). Nunca lanza excepciones.
    `artefactos` contiene las claves `ast`, `ir`, `efectos` cuando se alcanzan.
    Si `rutas_extra` no es None y `ruta` es un fichero, usa parsear_archivo
    para resolver modulos con espacios de nombres y enlazado.
    """
    from gen_parser import parsear, parsear_archivo
    from gen_verificador_ast import verificar_ast
    from gen_tipos import analiza
    from gen_ir import a_ir
    from gen_verificador import verificar_ir

    art = {}
    try:
        if rutas_extra is not None and os.path.isfile(ruta):
            ast = parsear_archivo(ruta, rutas_extra=rutas_extra)
        else:
            ast = parsear(texto)
    except Exception as e:
        return desde_excepcion(e, 'sintaxis', ruta, 'SYN001'), art
    art['ast'] = ast
    d_ast = verificar_ast(ast)
    if d_ast:
        return [_convierte_diagnostico(d, 'ast', ruta) for d in d_ast], art
    try:
        analiza(ast)
    except Exception as e:
        return desde_excepcion(e, 'semantica', ruta, 'SEM001'), art
    d_ast = verificar_ast(ast)
    if d_ast:
        return [_convierte_diagnostico(d, 'ast', ruta) for d in d_ast], art
    if efectos:
        try:
            from gen_efectos import analiza_efectos
            art['efectos'] = analiza_efectos(ast)
        except Exception as e:
            return desde_excepcion(e, 'efectos', ruta, 'EF001'), art
    try:
        ir = a_ir(ast)
    except Exception as e:
        return desde_excepcion(e, 'ir', ruta, 'IR000'), art
    art['ir'] = ir
    try:
        d_ir = verificar_ir(ir, efectos=art.get('efectos'))
    except Exception as e:
        return desde_excepcion(e, 'verificador', ruta), art
    return ([_convierte_diagnostico(d, 'verificador', ruta) for d in d_ir],
            art)


def analiza_backend(ir_texto, backend='c', ruta='<memoria>'):
    """Valida la IR por un backend y devuelve diagnosticos uniformes."""
    try:
        if backend == 'c':
            from gen_c import c_de_ir
            c_de_ir(ir_texto)
        elif backend == 'llvm':
            from gen_llvm import llvm_de_ir
            llvm_de_ir(ir_texto)
        elif backend in ('ssa', 'ssa-opt'):
            from gen_ssa import a_ssa
            from gen_llvm import llvm_de_ir
            llvm_de_ir(a_ssa(ir_texto))
        elif backend == 'mlir':
            from gen_mlir import mlir_de_ir
            mlir_de_ir(ir_texto)
        else:
            raise ErrorBackend('backend desconocido: %s' % backend,
                               codigo='BKD003', fase='backend')
    except Exception as e:
        return desde_excepcion(e, 'backend_%s' % backend, ruta)
    return []


def formatea_diagnosticos(diagnosticos):
    return '\n'.join(str(d) for d in diagnosticos)


def a_json(diagnosticos):
    return json.dumps([d.to_dict() for d in diagnosticos],
                      ensure_ascii=False, indent=2)
