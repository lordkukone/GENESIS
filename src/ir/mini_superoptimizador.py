# -*- coding: utf-8 -*-
"""Mini superoptimizador de GENESIS.
Objetivo: dada una funcion f(x), encontrar el programa MAS CORTO que la calcula
exactamente, buscando por fuerza bruta entre todas las secuencias de instrucciones
y VERIFICANDO cada candidato con todos los valores de un rango.

Demo: f(x) = (x+1)*(x+1) - x*x - 2*x   ->  deberia salir "1"
"""
import itertools


def evalua(prog, x):
    pila = []
    for ins in prog:
        if isinstance(ins, int):
            pila.append(ins)
        elif ins == 'x':
            pila.append(x)
        else:
            b = pila.pop()
            a = pila.pop()
            if ins == '+':
                pila.append(a + b)
            elif ins == '-':
                pila.append(a - b)
            elif ins == '*':
                pila.append(a * b)
    return pila[0]


RANGO = range(-25, 26)


def verifica(prog, objetivo):
    for x in RANGO:
        try:
            if evalua(prog, x) != objetivo(x):
                return False
        except Exception:
            return False
    return True


def busca(objetivo, maximo=5):
    piezas = ['x', 1, 2, '+', '-', '*']
    for largo in range(1, maximo + 1):
        vistos = 0
        for prog in itertools.product(piezas, repeat=largo):
            # aridad valida (recorrido de la pila)
            pila = 0
            valido = True
            for ins in prog:
                if ins in ('+', '-', '*'):
                    if pila < 2:
                        valido = False
                        break
                    pila -= 1
                else:
                    pila += 1
            if not valido or pila != 1:
                continue
            vistos += 1
            if verifica(prog, objetivo):
                return prog, vistos
        print('   largo %d: %d programas validos probados, ninguno exacto' % (largo, vistos))
    return None, 0


if __name__ == '__main__':
    objetivo = lambda x: (x + 1) * (x + 1) - x * x - 2 * x
    print('objetivo: f(x) = (x+1)*(x+1) - x*x - 2*x   (verificado en x de -25 a 25)')
    print('valores:', [objetivo(x) for x in (-5, 0, 7, 25)])
    prog, vistos = busca(objetivo, maximo=4)
    if prog:
        print()
        print('OPTIMO ENCONTRADO:', ' '.join(str(i) for i in prog))
        print('(tras probar %d programas en ese nivel)' % vistos)
