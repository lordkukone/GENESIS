# -*- coding: utf-8 -*-
"""GENESIS - analisis estatico de efectos, alias y seguridad de paralelismo.

Trabaja sobre el AST tipado que produce `gen_tipos.analiza` (con funciones y
metodos genericos ya monomorfizados). No modifica el AST ni la IR.

Modelo de memoria actual: valores por copia y variables locales. No hay
punteros, referencias, heap ni variables globales; por eso dos accesos a una
variable con el mismo nombre raiz pueden solaparse y nombres distintos no
pueden aliasarse. La raiz de `a[i].campo` es `a`.

Efectos de funcion:
  pura            sin IO, entorno, panico explicito, GPU ni llamadas impuras
  io              println / lee
  entorno         argv / lee
  panico          panic(...) o assert(...) explicitos
  panico_aritmetico  operaciones que pueden fallar en ejecucion (enteras,
                     desplazamientos y casts)
  panico_indice    acceso indexado dinamico o no demostrable en rango
  gpu             bloque gpu(...) o rt { ... }; el cuerpo de un rt valido se
                  analiza como host y suma sus efectos
  memoria         liberacion/consulta de memoria interna (solo pruebas)
  llamada_indirecta  llamada a variable fn o a funcion desconocida
  llamadas        nombres de funciones llamadas directamente
  lecturas        variables raiz leidas
  escrituras      variables raiz asignadas
  retorno_temprano   uso de ? (salida anticipada de la funcion)
  bucle_while     contiene un while (puede no terminar; la DCE conserva llamadas)

Seguridad de bucle:
  Un `for` es paralelizable solo si los limites son limpios y el cuerpo no
  tiene IO, entorno, panico explicito, GPU, retorno/break/continue, llamadas
  impuras o indirectas, ni escrituras a variables declaradas fuera del bucle.
  Motivos de rechazo: `bucle_while_no_soportado`, `limites_con_efectos`, `io`,
  `entorno`, `panico`, `gpu`, `break`, `continue`, `retorno`,
  `escritura_compartida:<var>`, `llamada_impura:<fn>`,
  `llamada_desconocida:<fn>` y `llamada_indirecta:<nombre>`.
  Los `while` se rechazan siempre; sus condiciones se analizan con el cuerpo
  porque se evaluan en cada vuelta. Las reducciones sobre variables externas
  se detectan y se informan, pero NO se consideran paralelizables sin una
  bajada de reduccion verificada. El panico aritmetico potencial se informa en
  los efectos de funcion, pero no es un conflicto de memoria ni un motivo de
  rechazo de bucles.
"""

import json
import os
import sys

RAIZ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(RAIZ, '..', 'parser'))
sys.path.insert(0, os.path.join(RAIZ, '..', 'ir'))
from gen_parser import parsear, parsear_archivo, nombres_patron  # noqa: E402
from gen_tipos import analiza, _eval_constante_i32  # noqa: E402
from gen_stdlib_rt import RT_FIRMAS_PRUEBAS  # noqa: E402

BUILTINS = ('println', 'lee', 'argv', 'argv_str', 'leer_fichero', 'escribir_fichero', 'to_str',
            'len', '__rt_str_len')
BUILTINS_METODOS = ('Vec_',)


def _es_builtin(nombre, pruebas_internas=False):
    return (nombre in BUILTINS or nombre.startswith(BUILTINS_METODOS)
            or (pruebas_internas and nombre in RT_FIRMAS_PRUEBAS))


def _indice_en_rango(nodo):
    """True si el indice es constante y cae dentro del array tipado."""
    n = nodo.attrs.get('array_n')
    if not isinstance(n, int) or isinstance(n, bool):
        return False
    v, err = _eval_constante_i32(nodo.attrs['indice'])
    return err is None and v is not None and 0 <= v < n
OPERADORES_REDUCCION = ('+=', '-=', '*=', '/=', '%=')
ASOCIATIVOS = ('+=', '*=')


class _Ef(object):
    """Efectos acumulados de un fragmento de programa."""

    def __init__(self):
        self.io = False
        self.entorno = False
        self.panico = False
        self.gpu = False
        self.memoria = False
        self.panico_aritmetico = False
        self.panico_indice = False
        self.retorno_temprano = False
        self.bucle_while = False
        self.llamadas = set()
        self.llamadas_indirectas = set()
        self.lecturas = set()
        self.escrituras = set()

    def une(self, otro):
        self.io = self.io or otro.io
        self.entorno = self.entorno or otro.entorno
        self.panico = self.panico or otro.panico
        self.gpu = self.gpu or otro.gpu
        self.memoria = self.memoria or otro.memoria
        self.panico_aritmetico = self.panico_aritmetico or otro.panico_aritmetico
        self.panico_indice = self.panico_indice or otro.panico_indice
        self.retorno_temprano = self.retorno_temprano or otro.retorno_temprano
        self.bucle_while = self.bucle_while or otro.bucle_while
        self.llamadas.update(otro.llamadas)
        self.llamadas_indirectas.update(otro.llamadas_indirectas)
        self.lecturas.update(otro.lecturas)
        self.escrituras.update(otro.escrituras)
        return self

    def limpio(self, puras):
        """Sin efectos observables ni llamadas impuras/desconocidas."""
        if (self.io or self.entorno or self.panico or self.gpu
                or self.retorno_temprano or self.llamadas_indirectas
                or self.escrituras):
            return False
        for c in self.llamadas:
            if _es_builtin(c):
                return False
            if c not in puras or not puras[c]:
                return False
        return True


class _Analizador(object):
    def __init__(self, definiciones, pruebas_internas=False):
        self.defs = definiciones
        self.pruebas_internas = bool(pruebas_internas)
        self.id_loop = 0
        self.fn_actual = None
        self.ambitos = []
        self.loops_activos = []
        self._loops = {}
        self._conflictos = {}
        self._reducciones = {}
        self._flags_loop = {}

    # ------------------------------------------------------------- utilidades
    def _busca(self, ambitos, nombre):
        for amb in reversed(ambitos):
            if nombre in amb:
                return amb[nombre]
        return None

    def _declara(self, ambitos, nombre):
        ambitos[-1][nombre] = {'creado_en': set(self.loops_activos)}

    def _marca_salida(self, tipo):
        """Registra return/break/continue/propagar en los bucles activos."""
        if tipo == 'break' or tipo == 'continue':
            if self.loops_activos:
                self._flags_loop[self.loops_activos[-1]].add(tipo)
            return
        for lid in self.loops_activos:
            self._flags_loop[lid].add(tipo)

    def _anota_escritura(self, nombre, op, nodo, ef):
        ef.escrituras.add(nombre)
        binding = self._busca(self.ambitos, nombre)
        for lid in self.loops_activos:
            local = binding is not None and lid in binding['creado_en']
            if not local:
                self._conflictos[lid].add(nombre)
                if op in OPERADORES_REDUCCION:
                    span = nodo.span or {}
                    clave = (nombre, op, span.get('linea'), span.get('columna'))
                    self._reducciones[lid][clave] = {
                        'variable': nombre,
                        'op': op,
                        'asociativa': op in ASOCIATIVOS,
                        'linea': span.get('linea'),
                        'columna': span.get('columna'),
                    }

    # -------------------------------------------------------------------- expr
    def _analiza_expr(self, n):
        ef = _Ef()
        if n is None:
            return ef
        k = n.kind
        if k in ('num', 'float', 'bool', 'str'):
            return ef
        if k == 'lambda':
            # Crear la closure solo lee las capturas; el cuerpo tiene sus
            # propios efectos en la funcion sintetica asociada.
            for cap in n.attrs.get('capturas') or []:
                ef.lecturas.add(cap[0])
            return ef
        if k == 'id':
            nombre = n.attrs.get('alias_de') or n.attrs['nombre']
            if self._busca(self.ambitos, nombre) is not None or nombre not in self.defs:
                ef.lecturas.add(nombre)
            return ef
        if k == 'unop':
            ef.une(self._analiza_expr(n.attrs['valor']))
            if n.attrs.get('op') == '-':
                ef.panico_aritmetico = True
            return ef
        if k == 'binop':
            ef.une(self._analiza_expr(n.attrs['izq']))
            ef.une(self._analiza_expr(n.attrs['der']))
            if n.attrs.get('op') in ('/', '%', '+', '-', '*', '<<', '>>'):
                ef.panico_aritmetico = True
            return ef
        if k == 'cast':
            ef.une(self._analiza_expr(n.attrs['valor']))
            ef.panico_aritmetico = True
            return ef
        if k == 'campo':
            ef.une(self._analiza_expr(n.attrs['base']))
            return ef
        if k == 'index':
            ef.une(self._analiza_expr(n.attrs['base']))
            ef.une(self._analiza_expr(n.attrs['indice']))
            if not _indice_en_rango(n):
                ef.panico_indice = True
            return ef
        if k == 'arraylit':
            for item in n.attrs['items']:
                ef.une(self._analiza_expr(item))
            return ef
        if k == 'structlit':
            for _, val in n.attrs['campos']:
                ef.une(self._analiza_expr(val))
            return ef
        if k == 'constructor':
            ef.une(self._analiza_expr(n.attrs.get('valor')))
            return ef
        if k == 'propagar':
            ef.une(self._analiza_expr(n.attrs['valor']))
            ef.retorno_temprano = True
            self._marca_salida('propagar')
            return ef
        if k == 'spawn' or k == 'await':
            ef.une(self._analiza_expr(n.attrs['expr']))
            ef.llamadas_indirectas.add('<' + k + '>')
            return ef
        if k == 'llamada':
            fn = n.attrs['fn']
            for a in n.attrs['args']:
                ef.une(self._analiza_expr(a))
            if (n.attrs.get('builtin_ctor') and fn.kind == 'enumvar'
                    and fn.attrs.get('enum') == 'Vec'):
                return ef
            if fn.kind == 'id':
                nombre = fn.attrs['nombre']
                if self._busca(self.ambitos, nombre) is not None:
                    ef.llamadas_indirectas.add(nombre)
                elif nombre == 'println':
                    ef.io = True
                    ef.llamadas.add(nombre)
                elif nombre == 'lee':
                    ef.io = True
                    ef.entorno = True
                    ef.llamadas.add(nombre)
                elif nombre == 'argv' or nombre == 'argv_str':
                    ef.entorno = True
                    ef.llamadas.add(nombre)
                elif nombre in ('leer_fichero', 'escribir_fichero',
                                '__rt_fs_leer', '__rt_fs_escribir',
                                '__rt_fs_anexar', '__rt_fs_borrar'):
                    ef.io = True
                    ef.llamadas.add(nombre)
                    ef.llamadas_indirectas.add(nombre)
                elif nombre == 'to_str':
                    ef.llamadas.add(nombre)
                elif nombre == 'len':
                    ef.llamadas.add(nombre)
                elif nombre == '__rt_str_len':
                    ef.llamadas.add(nombre)
                elif self.pruebas_internas and nombre in RT_FIRMAS_PRUEBAS:
                    ef.memoria = True
                    ef.llamadas.add(nombre)
                elif nombre in self.defs:
                    ef.llamadas.add(nombre)
                else:
                    # Llamada directa no resuelta: conservar ambos motivos.
                    ef.llamadas.add(nombre)
                    ef.llamadas_indirectas.add(nombre)
            elif fn.kind == 'campo':
                ef.une(self._analiza_expr(fn.attrs['base']))
                nombre = fn.attrs['nombre']
                ef.llamadas.add(nombre)
                _met_b = n.attrs.get('builtin_metodo', {}).get('metodo')
                if _met_b in ('sort_by', 'map', 'filter', 'sum', 'any', 'all', 'count', 'retain'):
                    # La bajada llama al comparador/predicado/mapa de forma
                    # indirecta y usa aritmetica de indices en el bucle.
                    ef.llamadas_indirectas.add('<' + _met_b + '>')
                    ef.panico_aritmetico = True
                if nombre not in self.defs and not _es_builtin(nombre, self.pruebas_internas):
                    ef.llamadas_indirectas.add(nombre)
            else:
                ef.une(self._analiza_expr(fn))
                ef.llamadas_indirectas.add('<dinamica>')
            return ef
        # Nodo no previsto: recorrer hijos Nodo de forma conservadora.
        for v in n.attrs.values():
            if hasattr(v, 'kind'):
                ef.une(self._analiza_expr(v))
            elif isinstance(v, list):
                for x in v:
                    if hasattr(x, 'kind'):
                        ef.une(self._analiza_expr(x))
        return ef

    def _analiza_lvalue_target(self, target, ef):
        """Analiza los indices de un destino y devuelve su variable raiz."""
        k = target.kind
        if k == 'id':
            return target.attrs.get('alias_de') or target.attrs['nombre']
        if k == 'index':
            raiz = self._analiza_lvalue_target(target.attrs['base'], ef)
            ef.une(self._analiza_expr(target.attrs['indice']))
            if not _indice_en_rango(target):
                ef.panico_indice = True
            return raiz
        if k == 'campo':
            return self._analiza_lvalue_target(target.attrs['base'], ef)
        ef.une(self._analiza_expr(target))
        return '<dinamico>'

    # --------------------------------------------------------------- sentencias
    def _analiza_bloque(self, b):
        ef = _Ef()
        self.ambitos.append({})
        try:
            for s in b.attrs['sentencias']:
                ef.une(self._analiza_sentencia(s))
        finally:
            self.ambitos.pop()
        return ef

    def _analiza_sentencia(self, s):
        ef = _Ef()
        if s is None:
            return ef
        k = s.kind
        if k == 'bloque':
            return self._analiza_bloque(s)
        if k == 'let':
            ef.une(self._analiza_expr(s.attrs['valor']))
            if s.attrs.get('patron') is not None:
                for nombre in nombres_patron(s.attrs['patron']):
                    self._declara(self.ambitos, nombre)
            else:
                self._declara(self.ambitos, s.attrs['nombre'])
            return ef
        if k == 'assign':
            target = s.attrs['target']
            nombre = self._analiza_lvalue_target(target, ef)
            ef.une(self._analiza_expr(s.attrs['valor']))
            op = s.attrs.get('op', '=')
            if op != '=':
                ef.lecturas.add(nombre)
                if op in ('+=', '-=', '*=', '/=', '%='):
                    ef.panico_aritmetico = True
            self._anota_escritura(nombre, op, s, ef)
            return ef
        if k == 'exprstmt':
            return self._analiza_expr(s.attrs['expr'])
        if k == 'if':
            ef.une(self._analiza_expr(s.attrs['cond']))
            ef.une(self._analiza_bloque(s.attrs['si']))
            if s.attrs.get('no'):
                ef.une(self._analiza_bloque(s.attrs['no']))
            return ef
        if k in ('while', 'for'):
            return self._analiza_bucle(s)
        if k == 'match':
            ef.une(self._analiza_expr(s.attrs['valor']))
            for patron, cuerpo in s.attrs['brazos']:
                self.ambitos.append({})
                try:
                    for nombre in nombres_patron(patron):
                        self._declara(self.ambitos, nombre)
                    if cuerpo.kind == 'bloque':
                        ef.une(self._analiza_bloque(cuerpo))
                    else:
                        ef.une(self._analiza_sentencia(cuerpo))
                finally:
                    self.ambitos.pop()
            return ef
        if k == 'break' or k == 'continue':
            self._marca_salida(k)
            return ef
        if k == 'return':
            if s.attrs.get('valor') is not None:
                ef.une(self._analiza_expr(s.attrs['valor']))
            self._marca_salida('return')
            return ef
        if k == 'assert':
            ef.une(self._analiza_expr(s.attrs['cond']))
            ef.panico = True
            return ef
        if k == 'panic':
            ef.une(self._analiza_expr(s.attrs['msg']))
            ef.panico = True
            return ef
        if k == 'gpu':
            if s.attrs.get('unidad') == 'rt' and s.attrs.get('rt_valido'):
                # rt valido es codigo de host: sus efectos son los del cuerpo,
                # sin marcar efecto GPU.
                ef.une(self._analiza_bloque(s.attrs['cuerpo']))
                return ef
            ef.gpu = True
            return ef
        return ef

    def _analiza_bucle(self, s):
        tipo = s.kind
        self.id_loop += 1
        lid = self.id_loop
        span = s.span or {}
        registro = {
            'id': lid,
            'tipo': tipo,
            'funcion': self.fn_actual,
            'linea': span.get('linea'),
            'columna': span.get('columna'),
            'variable': s.attrs.get('var') if tipo == 'for' else None,
        }
        self._loops[lid] = registro
        self._conflictos[lid] = set()
        self._reducciones[lid] = {}
        self._flags_loop[lid] = set()

        ef_total = _Ef()
        ef_limites = _Ef()
        if tipo == 'for':
            ef_limites.une(self._analiza_expr(s.attrs['ini']))
            ef_limites.une(self._analiza_expr(s.attrs['fin']))
        # La condicion del while se evalua en cada vuelta; se analiza dentro
        # del contexto del bucle (junto al cuerpo) para detectar sus efectos.
        registro['efecto_limites'] = ef_limites

        self.loops_activos.append(lid)
        try:
            if tipo == 'for':
                self.ambitos.append({})
                try:
                    self._declara(self.ambitos, s.attrs['var'])
                    ef_cuerpo = self._analiza_bloque(s.attrs['cuerpo'])
                finally:
                    self.ambitos.pop()
            else:
                ef_cuerpo = _Ef()
                ef_cuerpo.une(self._analiza_expr(s.attrs['cond']))
                ef_cuerpo.une(self._analiza_bloque(s.attrs['cuerpo']))
        finally:
            self.loops_activos.pop()

        registro['efecto_cuerpo'] = ef_cuerpo
        registro['conflictos'] = set(self._conflictos[lid])
        registro['reducciones'] = sorted(
            self._reducciones[lid].values(),
            key=lambda r: (r['variable'], r['op'], r['linea'] or 0, r['columna'] or 0))
        registro['flags'] = set(self._flags_loop[lid])
        ef_total.une(ef_limites)
        ef_total.une(ef_cuerpo)
        if tipo == 'while':
            ef_total.bucle_while = True
        return ef_total

    # --------------------------------------------------------------- funciones
    def analiza_fn(self, nombre, d):
        self.fn_actual = nombre
        self.ambitos = [{}]
        self.loops_activos = []
        for p in d.attrs.get('params') or []:
            self._declara(self.ambitos, p.attrs['nombre'])
            for nom in nombres_patron(p.attrs.get('patron')):
                self._declara(self.ambitos, nom)
        cuerpo = d.attrs.get('cuerpo')
        if cuerpo is None:
            return _Ef()
        if cuerpo.kind == 'bloque':
            ef = self._analiza_bloque(cuerpo)
        else:
            ef = self._analiza_expr(cuerpo)
        return ef


def _recolecta_definiciones(ast):
    defs = {}
    orden = []
    for d in ast.attrs.get('decls', []):
        if d.kind == 'fn':
            nombre = d.attrs['nombre']
            if nombre not in defs:
                orden.append(nombre)
            defs[nombre] = d
        elif d.kind == 'impl':
            for m in d.attrs.get('metodos', []):
                nombre = m.attrs['nombre']
                if nombre not in defs:
                    orden.append(nombre)
                defs[nombre] = m
    return defs, orden


def analiza_efectos(ast, pruebas_internas=False):
    """Analiza efectos, alias por raiz y seguridad de bucles del AST tipado.

    Requiere que `gen_tipos.analiza(ast)` se haya ejecutado antes.
    `pruebas_internas` habilita los helpers `__rt_memoria_*` de pruebas.
    Devuelve un dict serializable a JSON.
    """
    defs, orden = _recolecta_definiciones(ast)
    analizador = _Analizador(defs, pruebas_internas=pruebas_internas)
    crudos = {}
    for nombre in orden:
        crudos[nombre] = analizador.analiza_fn(nombre, defs[nombre])

    # Punto fijo de pureza por llamadas directas.
    puras = {}
    for nombre, ef in crudos.items():
        puras[nombre] = not (
            ef.io or ef.entorno or ef.panico or ef.gpu or ef.memoria
            or ef.llamadas_indirectas)
    cambiado = True
    while cambiado:
        cambiado = False
        for nombre, ef in crudos.items():
            if not puras[nombre]:
                continue
            for c in ef.llamadas:
                if _es_builtin(c, pruebas_internas):
                    continue
                if c not in puras or not puras[c]:
                    puras[nombre] = False
                    cambiado = True
                    break

    funciones = {}
    for nombre in sorted(crudos):
        ef = crudos[nombre]
        funciones[nombre] = {
            'pura': puras[nombre],
            'io': ef.io,
            'entorno': ef.entorno,
            'panico': ef.panico,
            'panico_aritmetico': ef.panico_aritmetico,
            'panico_indice': ef.panico_indice,
            'gpu': ef.gpu,
            'memoria': ef.memoria,
            'retorno_temprano': ef.retorno_temprano,
            'bucle_while': ef.bucle_while,
            'llamada_indirecta': bool(ef.llamadas_indirectas),
            'llamadas': sorted(ef.llamadas),
            'llamadas_indirectas': sorted(ef.llamadas_indirectas),
            'lecturas': sorted(ef.lecturas),
            'escrituras': sorted(ef.escrituras),
        }

    bucles = []
    for lid in sorted(analizador._loops):
        reg = analizador._loops[lid]
        ef_c = reg['efecto_cuerpo']
        ef_l = reg['efecto_limites']
        motivos = set()
        if reg['tipo'] == 'while':
            motivos.add('bucle_while_no_soportado')
        elif not ef_l.limpio(puras):
            motivos.add('limites_con_efectos')
        for flag, nombre_flag in (('io', 'io'), ('entorno', 'entorno'),
                                  ('panico', 'panico'), ('gpu', 'gpu'),
                                  ('memoria', 'memoria')):
            if getattr(ef_c, flag):
                motivos.add(nombre_flag)
        for flag in ('break', 'continue', 'return', 'propagar'):
            if flag in reg['flags']:
                motivos.add('retorno' if flag in ('return', 'propagar') else flag)
        for nombre in sorted(reg['conflictos']):
            motivos.add('escritura_compartida:' + nombre)
        for c in sorted(ef_c.llamadas):
            if _es_builtin(c, pruebas_internas):
                continue
            if c not in puras:
                motivos.add('llamada_desconocida:' + c)
            elif not puras[c]:
                motivos.add('llamada_impura:' + c)
        for c in sorted(ef_c.llamadas_indirectas):
            motivos.add('llamada_indirecta:' + c)
        bucles.append({
            'id': reg['id'],
            'tipo': reg['tipo'],
            'funcion': reg['funcion'],
            'linea': reg['linea'],
            'columna': reg['columna'],
            'variable': reg['variable'],
            'paralelizable': not motivos,
            'motivos': sorted(motivos),
            'escrituras_compartidas': sorted(reg['conflictos']),
            'reducciones': reg['reducciones'],
            'llamadas': sorted(ef_c.llamadas),
            'lecturas': sorted(ef_c.lecturas),
            'io': ef_c.io,
            'panico': ef_c.panico,
            'gpu': ef_c.gpu,
        })

    resumen = {
        'funciones': len(funciones),
        'funciones_puras': sum(1 for f in funciones.values() if f['pura']),
        'bucles': len(bucles),
        'bucles_paralelizables': sum(1 for b in bucles if b['paralelizable']),
    }
    return {'funciones': funciones, 'bucles': bucles, 'resumen': resumen}


def analiza_texto(texto, pruebas_internas=False):
    ast = parsear(texto)
    analiza(ast, pruebas_internas=pruebas_internas)
    return analiza_efectos(ast, pruebas_internas=pruebas_internas)


def analiza_archivo(ruta, pruebas_internas=False):
    ast = parsear_archivo(ruta)
    analiza(ast, pruebas_internas=pruebas_internas)
    return analiza_efectos(ast, pruebas_internas=pruebas_internas)


def main():
    if len(sys.argv) != 2:
        sys.stderr.write('uso: gen_efectos.py programa.gen\n')
        return 2
    try:
        resultado = analiza_archivo(sys.argv[1])
    except Exception as e:
        sys.stderr.write('error: %s\n' % e)
        return 1
    print(json.dumps(resultado, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main())
