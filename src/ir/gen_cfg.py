# -*- coding: utf-8 -*-
"""GENESIS - CFG y analisis de dominancia sobre funciones de la IR textual.
Modulo sin dependencias, usado por el verificador de IR y por la construccion SSA.
"""

import re

RE_ETIQUETA = re.compile(r'^(?:\.[A-Za-z_]\w*|[A-Za-z_]\w*):$')
RE_JUMP = re.compile(r'^jump (\.\w+)$')
RE_BRFALSE = re.compile(r'^brfalse (.+), (\.\w+)$')
RE_RET = re.compile(r'^ret(\s|$)')
RE_PANIC = re.compile(r'^panic(\s|$)')


def es_etiqueta(s):
    return bool(RE_ETIQUETA.match(s))


def es_terminador(s):
    return bool(RE_JUMP.match(s) or RE_BRFALSE.match(s) or RE_RET.match(s) or RE_PANIC.match(s))


class Bloque:
    def __init__(self, nombre, lineas, explicita, inicio, numeros=None):
        self.nombre = nombre
        self.lineas = lineas          # instrucciones sin etiqueta
        self.explicita = explicita    # True si lleva etiqueta propia en la IR
        self.inicio = inicio          # indice en la lista de lineas limpias
        self.numeros = numeros or []
        self.succ = []
        self.pred = []

    def terminador(self):
        for idx, s in enumerate(self.lineas):
            if es_terminador(s):
                return idx, s
        return None, None

    def __repr__(self):
        return 'Bloque(%s, %r, succ=%r)' % (self.nombre, self.lineas, self.succ)


class CFG:
    def __init__(self, bloques):
        self.bloques = bloques
        self.mapa = {b.nombre: b for b in bloques}
        self.entrada = 'entry' if 'entry' in self.mapa else (bloques[0].nombre if bloques else None)

    def alcanzables(self):
        if not self.entrada:
            return []
        vistos = {self.entrada}
        pila = [self.entrada]
        while pila:
            b = pila.pop()
            for s in self.mapa[b].succ:
                if s in self.mapa and s not in vistos:
                    vistos.add(s)
                    pila.append(s)
        return [b.nombre for b in self.bloques if b.nombre in vistos]

    def dominadores(self, alcanzables=None):
        """dom[b] = conjunto de bloques que dominan b (incluido b)."""
        alcanzables = set(alcanzables if alcanzables is not None else self.alcanzables())
        if self.entrada not in alcanzables:
            return {}
        dom = {b: set(alcanzables) for b in alcanzables}
        dom[self.entrada] = {self.entrada}
        cambio = True
        while cambio:
            cambio = False
            for b in self.bloques:
                if b.nombre not in alcanzables or b.nombre == self.entrada:
                    continue
                preds = [p for p in b.pred if p in alcanzables]
                if not preds:
                    nuevo = {b.nombre}
                else:
                    inter = set(dom[preds[0]])
                    for p in preds[1:]:
                        inter &= dom[p]
                    nuevo = inter | {b.nombre}
                if nuevo != dom[b.nombre]:
                    dom[b.nombre] = nuevo
                    cambio = True
        return dom

    def idom(self, dom=None):
        dom = dom if dom is not None else self.dominadores()
        idom = {self.entrada: None} if self.entrada in dom else {}
        for b, d in dom.items():
            if b == self.entrada:
                continue
            estrictos = d - {b}
            if estrictos:
                idom[b] = max(estrictos, key=lambda x: len(dom.get(x, ())))
        return idom

    def fronteras(self, dom=None, idom=None):
        dom = dom if dom is not None else self.dominadores()
        idom = idom if idom is not None else self.idom(dom)
        df = {b: set() for b in dom}
        for b in dom:
            preds = [p for p in self.mapa[b].pred if p in dom]
            if len(preds) >= 2 and b in idom:
                for p in preds:
                    runner = p
                    while runner is not None and runner != idom.get(b):
                        df[runner].add(b)
                        runner = idom.get(runner)
        return df

    def arbol_dominador(self, dom=None, idom=None):
        dom = dom if dom is not None else self.dominadores()
        idom = idom if idom is not None else self.idom(dom)
        hijos = {b: [] for b in dom}
        for b, p in idom.items():
            if p in hijos:
                hijos[p].append(b)
        return hijos


def construir_cfg(cuerpo, numeros=None):
    """Construye el CFG de una funcion a partir de sus lineas de IR (sin llaves).

    cuerpo: lista de lineas ya limpias (sin comentarios ni vacias).
    numeros: lista paralela con el numero de linea original (opcional).
    """
    lineas = [s.strip() for s in cuerpo if s.strip() and not s.strip().startswith((';', '#'))]
    if numeros is not None:
        nums = [n for s, n in zip(cuerpo, numeros)
                if s.strip() and not s.strip().startswith((';', '#'))]
    else:
        nums = [0] * len(lineas)
    n = len(lineas)
    leaders = set()
    if n:
        leaders.add(0)
    for i, s in enumerate(lineas):
        if RE_ETIQUETA.match(s):
            leaders.add(i)
        if es_terminador(s) and i + 1 < n:
            leaders.add(i + 1)
    leaders = sorted(leaders)
    bloques = []
    nombres_usados = set()
    for bi, ini in enumerate(leaders):
        fin = leaders[bi + 1] if bi + 1 < len(leaders) else n
        seg = lineas[ini:fin]
        seg_nums = nums[ini:fin]
        if seg and RE_ETIQUETA.match(seg[0]):
            nombre = seg[0][:-1]
            if nombre in nombres_usados:
                raise ValueError('etiqueta duplicada: %s' % nombre)
            nombres_usados.add(nombre)
            explicita = True
            seg = seg[1:]
            seg_nums = seg_nums[1:]
        else:
            nombre = 'entry' if ini == 0 else None
            explicita = False
            if nombre is not None:
                nombres_usados.add(nombre)
        bloques.append(Bloque(nombre, seg, explicita, ini, seg_nums))
    usados = set(nombres_usados)
    cont = 0
    for b in bloques:
        if b.nombre is None:
            cont += 1
            while '.B%d' % cont in usados:
                cont += 1
            b.nombre = '.B%d' % cont
            usados.add(b.nombre)
            b.explicita = True
    cfg = CFG(bloques)
    for idx, b in enumerate(bloques):
        if not b.lineas:
            # bloque vacio: solo puede caer al siguiente
            if idx + 1 < len(bloques):
                b.succ = [bloques[idx + 1].nombre]
            continue
        ti, term = b.terminador()
        mj = RE_JUMP.match(term) if term else None
        mb = RE_BRFALSE.match(term) if term else None
        if mj:
            b.succ = [mj.group(1)]
        elif mb:
            destino = mb.group(2)
            sig = bloques[idx + 1].nombre if idx + 1 < len(bloques) else None
            succ = [destino]
            if sig and sig != destino:
                succ.append(sig)
            b.succ = succ
        elif term and (RE_RET.match(term) or RE_PANIC.match(term)):
            b.succ = []
        else:
            # sin terminador: cae al siguiente bloque si existe
            if idx + 1 < len(bloques):
                b.succ = [bloques[idx + 1].nombre]
    for b in bloques:
        for s in b.succ:
            if s in cfg.mapa and b.nombre not in cfg.mapa[s].pred:
                cfg.mapa[s].pred.append(b.nombre)
    return cfg


if __name__ == '__main__':
    import sys
    datos = sys.stdin.read().splitlines()
    cuerpo = [l.strip() for l in datos if l.strip() and not l.strip().startswith(('fn ', 'struct ', '}'))]
    cfg = construir_cfg(cuerpo)
    dom = cfg.dominadores()
    for b in cfg.bloques:
        print(b.nombre, 'succ=', b.succ, 'pred=', b.pred, 'dom=', sorted(dom.get(b.nombre, ())))
