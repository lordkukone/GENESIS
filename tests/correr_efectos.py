# -*- coding: utf-8 -*-
"""GENESIS - pruebas del analisis de efectos, alias y seguridad de bucles."""
import json
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(RAIZ, '..', 'src')
sys.path.insert(0, os.path.join(SRC, 'parser'))
sys.path.insert(0, os.path.join(SRC, 'semantica'))
sys.path.insert(0, os.path.join(SRC, 'ir'))
from gen_efectos import analiza_efectos, analiza_texto, analiza_archivo  # noqa: E402
from gen_parser import parsear  # noqa: E402
from gen_tipos import analiza  # noqa: E402


def _ok(cond, detalle):
    return (cond, detalle)


def _primer_bucle(res, funcion, variable=None):
    for b in res['bucles']:
        if b['funcion'] == funcion and (variable is None or b['variable'] == variable):
            return b
    return None


def main():
    pruebas = []

    base = analiza_texto('''module t;
fn doble(x: i32) -> i32 = x * 2
fn imprime(x: i32) -> void { println("{}", x); }
fn llama(x: i32) -> void { imprime(x); }
fn divisor(a: i32, b: i32) -> i32 = a / b
fn usa_lee() -> i32 = lee()
fn usa_argv(i: i32) -> i32 = argv(i)
fn asegura(x: i32) -> i32 { assert x > 0; return x; }
fn con_panico() -> i32 { panic("mal"); return 0; }
fn fact(n: i32) -> i32 { if n <= 1 { return 1; } return n * fact(n - 1); }
fn fact_io(n: i32) -> i32 { if n <= 1 { println("fin"); return 1; } return n * fact_io(n - 1); }
fn id<T>(x: T) -> T = x
struct P { x: i32 }
impl P {
    fn puro(self) -> i32 = self.x
    fn imp(self) -> void { println("p"); }
}
fn main() -> i32 {
    let a = id(3);
    let p = P { x: 2 };
    llama(a);
    return p.puro() + doble(a);
}
''')
    f = base['funciones']
    pruebas.append(_ok(f['doble']['pura'] and f['doble']['panico_aritmetico'],
                       'funcion aritmetica pura con panico aritmetico potencial'))
    pruebas.append(_ok(f['doble']['lecturas'] == ['x'] and not f['doble']['escrituras'],
                       'lecturas/escrituras basicas'))
    pruebas.append(_ok(f['imprime']['io'] and not f['imprime']['pura'],
                       'println marca io e impureza'))
    pruebas.append(_ok(not f['llama']['pura'] and 'imprime' in f['llama']['llamadas'],
                       'impureza transitiva por llamada'))
    pruebas.append(_ok(f['divisor']['pura'] and f['divisor']['panico_aritmetico'],
                       'division tiene panico aritmetico'))
    pruebas.append(_ok(f['usa_lee']['io'] and f['usa_lee']['entorno'] and not f['usa_lee']['pura'],
                       'lee marca io y entorno'))
    pruebas.append(_ok(f['usa_argv']['entorno'] and not f['usa_argv']['pura'],
                       'argv marca entorno'))
    pruebas.append(_ok(f['asegura']['panico'] and not f['asegura']['pura'],
                       'assert marca panico'))
    pruebas.append(_ok(f['con_panico']['panico'] and not f['con_panico']['pura'],
                       'panic marca panico'))
    pruebas.append(_ok(f['fact']['pura'] and 'fact' in f['fact']['llamadas'],
                       'recursion pura en punto fijo'))
    pruebas.append(_ok(not f['fact_io']['pura'] and f['fact_io']['io'],
                       'recursion impura se propaga'))
    pruebas.append(_ok('id__i32' in f and f['id__i32']['pura'],
                       'especializacion generica analizada'))
    pruebas.append(_ok('P_imp' in f and f['P_imp']['io'] and not f['P_imp']['pura'],
                       'metodo de impl impuro'))
    pruebas.append(_ok(f['P_puro']['pura'] and 'self' in f['P_puro']['lecturas'],
                       'metodo de impl puro lee self'))
    pruebas.append(_ok(not f['main']['pura'] and 'llama' in f['main']['llamadas'],
                       'main hereda impureza'))
    pruebas.append(_ok(isinstance(json.dumps(base), str), 'resultado serializable a JSON'))

    directo = analiza_texto('''module t;
fn metodo(z: i32) -> i32 {
    let p = P { x: 1 };
    for i in 0..z {
        let q = p.x;
    }
    return 0;
}
struct P { x: i32 }
fn main() -> i32 = metodo(3)
''')
    b = _primer_bucle(directo, 'metodo')
    pruebas.append(_ok(b is not None and b['paralelizable'] and b['motivos'] == [],
                       'for puro con lectura de struct es paralelizable'))
    pruebas.append(_ok(b['linea'] == 4 and b['columna'] == 5,
                       'bucle conserva linea y columna'))

    acumula = analiza_texto('''module t;
fn f(n: i32) -> i32 {
    mut total = 0;
    for i in 0..n {
        total += i;
    }
    return total;
}
fn main() -> i32 = f(4)
''')
    b = _primer_bucle(acumula, 'f')
    pruebas.append(_ok(b is not None and not b['paralelizable'],
                       'reduccion sobre variable externa no se paraleliza sola'))
    pruebas.append(_ok('escritura_compartida:total' in b['motivos'],
                       'motivo de escritura compartida'))
    pruebas.append(_ok(len(b['reducciones']) == 1
                       and b['reducciones'][0]['variable'] == 'total'
                       and b['reducciones'][0]['op'] == '+='
                       and b['reducciones'][0]['asociativa'],
                       'detecta reduccion += asociativa'))
    pruebas.append(_ok(acumula['funciones']['f']['escrituras'] == ['total'],
                       'resumen de funcion registra escritura local'))

    asigna = analiza_texto('''module t;
fn f(n: i32) -> i32 {
    mut x = 0;
    for i in 0..n {
        x = i;
    }
    return x;
}
fn main() -> i32 = f(3)
''')
    b = _primer_bucle(asigna, 'f')
    pruebas.append(_ok(not b['paralelizable']
                       and 'escritura_compartida:x' in b['motivos']
                       and b['reducciones'] == [],
                       'asignacion simple a variable externa rechazada'))

    local = analiza_texto('''module t;
fn f(n: i32) -> i32 {
    let a = [1, 2, 3];
    for i in 0..n {
        mut s = 0;
        s += a[i] + i;
    }
    return a[0];
}
fn main() -> i32 = f(3)
''')
    b = _primer_bucle(local, 'f')
    pruebas.append(_ok(b['paralelizable'] and b['escrituras_compartidas'] == [],
                       'mut local dentro del for es seguro'))
    pruebas.append(_ok('a' in b['lecturas'] and 's' in b['lecturas'],
                       'lecturas conservan raices'))

    impuro = analiza_texto('''module t;
fn malo(x: i32) -> i32 { println("{}", x); return x; }
fn f(n: i32) -> i32 {
    for i in 0..n {
        let y = malo(i);
    }
    return 0;
}
fn main() -> i32 = f(3)
''')
    b = _primer_bucle(impuro, 'f')
    pruebas.append(_ok(not b['paralelizable'] and 'llamada_impura:malo' in b['motivos'],
                       'llamada impura bloquea paralelismo'))

    puro = analiza_texto('''module t;
fn bueno(x: i32) -> i32 = x + 1
fn f(n: i32) -> i32 {
    for i in 0..n {
        let y = bueno(i);
    }
    return 0;
}
fn main() -> i32 = f(3)
''')
    b = _primer_bucle(puro, 'f')
    pruebas.append(_ok(b['paralelizable'] and b['llamadas'] == ['bueno'],
                       'llamada pura permite paralelismo'))

    indirecto = analiza_texto('''module t;
fn f(g: fn(i32) -> i32, n: i32) -> i32 {
    for i in 0..n {
        let y = g(i);
    }
    return 0;
}
fn main() -> i32 = f(doble, 3)
fn doble(x: i32) -> i32 = x * 2
''')
    b = _primer_bucle(indirecto, 'f')
    pruebas.append(_ok(not b['paralelizable']
                       and any(m.startswith('llamada_indirecta:') for m in b['motivos']),
                       'llamada indirecta bloquea paralelismo'))
    pruebas.append(_ok(not indirecto['funciones']['f']['pura']
                       and indirecto['funciones']['f']['llamada_indirecta'],
                       'funcion con llamada indirecta no es pura'))

    io_loop = analiza_texto('''module t;
fn f(n: i32) -> i32 {
    for i in 0..n {
        println("{}", i);
    }
    return 0;
}
fn main() -> i32 = f(2)
''')
    b = _primer_bucle(io_loop, 'f')
    pruebas.append(_ok(not b['paralelizable'] and 'io' in b['motivos'],
                       'IO en bucle bloquea paralelismo'))

    control = analiza_texto('''module t;
fn con_break(n: i32) -> i32 {
    for i in 0..n {
        if i == 2 { break; }
    }
    return 0;
}
fn con_continue(n: i32) -> i32 {
    for i in 0..n {
        if i == 2 { continue; }
    }
    return 0;
}
fn con_return(n: i32) -> i32 {
    for i in 0..n {
        return i;
    }
    return 0;
}
fn con_panico(n: i32) -> i32 {
    for i in 0..n {
        panic("mal");
    }
    return 0;
}
fn con_assert(n: i32) -> i32 {
    for i in 0..n {
        assert i >= 0;
    }
    return 0;
}
fn main() -> i32 = 0
''')
    pruebas.append(_ok('break' in _primer_bucle(control, 'con_break')['motivos'],
                       'break en bucle bloquea paralelismo'))
    pruebas.append(_ok('continue' in _primer_bucle(control, 'con_continue')['motivos'],
                       'continue en bucle bloquea paralelismo'))
    pruebas.append(_ok('retorno' in _primer_bucle(control, 'con_return')['motivos'],
                       'return en bucle bloquea paralelismo'))
    pruebas.append(_ok('panico' in _primer_bucle(control, 'con_panico')['motivos'],
                       'panic en bucle bloquea paralelismo'))
    pruebas.append(_ok('panico' in _primer_bucle(control, 'con_assert')['motivos'],
                       'assert en bucle bloquea paralelismo'))

    while_res = analiza_texto('''module t;
fn f(n: i32) -> i32 {
    mut i = 0;
    while i < n {
        i += 1;
    }
    return i;
}
fn main() -> i32 = f(3)
''')
    b = _primer_bucle(while_res, 'f')
    pruebas.append(_ok(not b['paralelizable']
                       and 'bucle_while_no_soportado' in b['motivos'],
                       'while se informa como no soportado para paralelizar'))

    anidado = analiza_texto('''module t;
fn f(n: i32) -> i32 {
    for i in 0..n {
        mut local = 0;
        for j in 0..n {
            local += j;
        }
    }
    return 0;
}
fn main() -> i32 = f(3)
''')
    exteriores = [b for b in anidado['bucles'] if b['variable'] == 'i']
    interiores = [b for b in anidado['bucles'] if b['variable'] == 'j']
    pruebas.append(_ok(len(exteriores) == 1 and len(interiores) == 1,
                       'detecta bucles anidados'))
    pruebas.append(_ok(exteriores[0]['paralelizable'],
                       'bucle exterior independiente pese al bucle interno'))
    pruebas.append(_ok(not interiores[0]['paralelizable']
                       and 'escritura_compartida:local' in interiores[0]['motivos'],
                       'bucle interno con variable del exterior no se paraleliza'))

    bloques = analiza_texto('''module t;
fn f(n: i32) -> i32 {
    mut total = 0;
    for i in 0..n {
        if i > 1 {
            total += i;
        } else {
            let z = i * 2;
        }
        match i {
            0 => { total += 1; },
            _ => { total += 2; },
        }
    }
    return total;
}
fn main() -> i32 = f(3)
''')
    b = _primer_bucle(bloques, 'f')
    pruebas.append(_ok(not b['paralelizable']
                       and 'escritura_compartida:total' in b['motivos'],
                       'escrituras en if y match se detectan'))

    metodos = analiza_texto('''module t;
struct P { x: i32 }
impl P {
    fn imp(self) -> void { println("p"); }
}
fn usa(n: i32, p: P) -> i32 {
    for i in 0..n {
        p.imp();
    }
    return 0;
}
fn main() -> i32 {
    let p = P { x: 1 };
    return usa(2, p);
}
''')
    b = _primer_bucle(metodos, 'usa')
    pruebas.append(_ok(not b['paralelizable']
                       and 'llamada_impura:P_imp' in b['motivos'],
                       'metodo impuro bloquea paralelismo'))

    gpu_res = analiza_texto('''module t;
fn kernel() -> void {
    gpu(cuda) { }
}
fn main() -> i32 = 0
''')
    pruebas.append(_ok(gpu_res['funciones']['kernel']['gpu']
                       and not gpu_res['funciones']['kernel']['pura'],
                       'bloque gpu se marca como efecto'))
    pruebas.append(_ok(gpu_res['resumen']['bucles'] == 0,
                       'resumen de bucles vacio'))

    # Contrato de resumen y archivo/CLI.
    ruta = os.path.join(RAIZ, 'programas', 'bucle_for.gen')
    por_archivo = analiza_archivo(ruta)
    pruebas.append(_ok(por_archivo['resumen']['bucles'] == 1
                       and por_archivo['bucles'][0]['funcion'] == 'main',
                       'analiza_archivo funciona con un .gen real'))
    pruebas.append(_ok(por_archivo['funciones']['main']['pura']
                       and por_archivo['bucles'][0]['paralelizable'] is False,
                       'programa real con reduccion no se declara paralelo'))
    modulo = os.path.join(SRC, 'semantica', 'gen_efectos.py')
    r = subprocess.run([sys.executable, modulo, ruta],
                       capture_output=True, text=True, encoding='utf-8')
    ok_cli = False
    if r.returncode == 0:
        try:
            datos = json.loads(r.stdout)
            ok_cli = 'funciones' in datos and 'bucles' in datos
        except Exception:
            ok_cli = False
    pruebas.append(_ok(ok_cli, 'CLI emite JSON valido'))

    fallos = 0
    for ok, detalle in pruebas:
        if ok:
            print('OK     %-42s %s' % (detalle, ''))
        else:
            fallos += 1
            print('FALLO  %-42s %s' % (detalle, ''))
    print()
    print('Efectos y paralelismo: %d pruebas · %d fallos' % (len(pruebas), fallos))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
