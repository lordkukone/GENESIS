# -*- coding: utf-8 -*-
"""GENESIS - pruebas del analisis de efectos, alias y seguridad de bucles."""
import json
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(RAIZ, '..', 'src')
sys.path.insert(0, os.path.join(SRC, 'semantica'))
from gen_efectos import analiza_texto, analiza_archivo  # noqa: E402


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
    pruebas.append((f['doble']['pura'] and f['doble']['panico_aritmetico'],
                     'funcion aritmetica pura con panico aritmetico potencial'))
    pruebas.append((f['doble']['lecturas'] == ['x'] and not f['doble']['escrituras'],
                     'lecturas/escrituras basicas'))
    pruebas.append((f['imprime']['io'] and not f['imprime']['pura'],
                     'println marca io e impureza'))
    pruebas.append((not f['llama']['pura'] and 'imprime' in f['llama']['llamadas'],
                     'impureza transitiva por llamada'))
    pruebas.append((f['divisor']['pura'] and f['divisor']['panico_aritmetico'],
                     'division tiene panico aritmetico'))
    pruebas.append((f['usa_lee']['io'] and f['usa_lee']['entorno'] and not f['usa_lee']['pura'],
                     'lee marca io y entorno'))
    pruebas.append((f['usa_argv']['entorno'] and not f['usa_argv']['pura'],
                     'argv marca entorno'))
    pruebas.append((f['asegura']['panico'] and not f['asegura']['pura'],
                     'assert marca panico'))
    pruebas.append((f['con_panico']['panico'] and not f['con_panico']['pura'],
                     'panic marca panico'))
    pruebas.append((f['fact']['pura'] and 'fact' in f['fact']['llamadas'],
                     'recursion pura en punto fijo'))
    pruebas.append((not f['fact_io']['pura'] and f['fact_io']['io'],
                     'recursion impura se propaga'))
    pruebas.append(('id__i32' in f and f['id__i32']['pura'],
                     'especializacion generica analizada'))
    pruebas.append(('P_imp' in f and f['P_imp']['io'] and not f['P_imp']['pura'],
                     'metodo de impl impuro'))
    pruebas.append((f['P_puro']['pura'] and 'self' in f['P_puro']['lecturas'],
                     'metodo de impl puro lee self'))
    pruebas.append((not f['main']['pura'] and 'llama' in f['main']['llamadas'],
                     'main hereda impureza'))
    pruebas.append((isinstance(json.dumps(base), str), 'resultado serializable a JSON'))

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
    pruebas.append((b is not None and b['paralelizable'] and b['motivos'] == [],
                     'for puro con lectura de struct es paralelizable'))
    pruebas.append((b['linea'] == 4 and b['columna'] == 5,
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
    pruebas.append((b is not None and not b['paralelizable'],
                     'reduccion sobre variable externa no se paraleliza sola'))
    pruebas.append(('escritura_compartida:total' in b['motivos'],
                     'motivo de escritura compartida'))
    pruebas.append((len(b['reducciones']) == 1
                     and b['reducciones'][0]['variable'] == 'total'
                     and b['reducciones'][0]['op'] == '+='
                     and b['reducciones'][0]['asociativa'],
                     'detecta reduccion += asociativa'))
    pruebas.append((acumula['funciones']['f']['escrituras'] == ['total'],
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
    pruebas.append((not b['paralelizable']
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
    pruebas.append((b['paralelizable'] and b['escrituras_compartidas'] == [],
                     'mut local dentro del for es seguro'))
    pruebas.append(('a' in b['lecturas'] and 's' in b['lecturas'],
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
    pruebas.append((not b['paralelizable'] and 'llamada_impura:malo' in b['motivos'],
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
    pruebas.append((b['paralelizable'] and b['llamadas'] == ['bueno'],
                    'llamada pura permite paralelismo'))

    entorno_loop = analiza_texto('''module t;
fn f(n: i32) -> i32 {
    for i in 0..n {
        let a = argv(i);
    }
    return 0;
}
fn main() -> i32 = 0
''')
    b = _primer_bucle(entorno_loop, 'f')
    pruebas.append((not b['paralelizable'] and b['motivos'] == ['entorno'],
                    'argv en bucle bloquea con motivo entorno'))

    limites_impuros = analiza_texto('''module t;
fn malo(x: i32) -> i32 { println("{}", x); return x; }
fn f(n: i32) -> i32 {
    for i in 0..malo(n) {
        let y = i;
    }
    return 0;
}
fn main() -> i32 = 0
''')
    b = _primer_bucle(limites_impuros, 'f')
    pruebas.append((not b['paralelizable'] and b['motivos'] == ['limites_con_efectos'],
                    'limites impuros bloquean con motivo limites_con_efectos'))

    limites_puros = analiza_texto('''module t;
fn bueno(x: i32) -> i32 = x + 1
fn f(n: i32) -> i32 {
    for i in 0..bueno(n) {
        let y = i;
    }
    return 0;
}
fn main() -> i32 = 0
''')
    b = _primer_bucle(limites_puros, 'f')
    pruebas.append((b['paralelizable'] and b['motivos'] == [],
                    'limites con funcion pura permiten paralelizar'))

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
    pruebas.append((not b['paralelizable']
                    and b['motivos'] == ['llamada_indirecta:g'],
                    'llamada indirecta bloquea con motivo exacto'))
    pruebas.append((not indirecto['funciones']['f']['pura']
                    and indirecto['funciones']['f']['llamada_indirecta']
                    and indirecto['funciones']['f']['llamadas'] == []
                    and indirecto['funciones']['f']['llamadas_indirectas'] == ['g'],
                    'llamada indirecta se separa de las directas'))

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
    pruebas.append((not b['paralelizable'] and 'io' in b['motivos'],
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
    pruebas.append(('break' in _primer_bucle(control, 'con_break')['motivos'],
                     'break en bucle bloquea paralelismo'))
    pruebas.append(('continue' in _primer_bucle(control, 'con_continue')['motivos'],
                     'continue en bucle bloquea paralelismo'))
    pruebas.append(('retorno' in _primer_bucle(control, 'con_return')['motivos'],
                     'return en bucle bloquea paralelismo'))
    pruebas.append(('panico' in _primer_bucle(control, 'con_panico')['motivos'],
                     'panic en bucle bloquea paralelismo'))
    pruebas.append(('panico' in _primer_bucle(control, 'con_assert')['motivos'],
                    'assert en bucle bloquea paralelismo'))

    propaga = analiza_texto('''module t;
fn f(x: Option<i32>, n: i32) -> Option<i32> {
    for i in 0..n {
        let y = x?;
    }
    return Some(0);
}
fn main() -> i32 = 0
''')
    b = _primer_bucle(propaga, 'f')
    pruebas.append((not b['paralelizable'] and b['motivos'] == ['retorno']
                    and propaga['funciones']['f']['retorno_temprano'],
                    'operador ? en bucle bloquea con motivo retorno'))

    gpu_loop = analiza_texto('''module t;
fn f(n: i32) -> i32 {
    for i in 0..n {
        gpu(cuda) { }
    }
    return 0;
}
fn main() -> i32 = 0
''')
    b = _primer_bucle(gpu_loop, 'f')
    pruebas.append((not b['paralelizable'] and b['motivos'] == ['gpu'] and b['gpu'],
                    'bloque gpu en bucle bloquea con motivo gpu'))

    sombra = analiza_texto('''module t;
fn f(n: i32) -> i32 {
    mut x = 0;
    for i in 0..n {
        mut x = i;
        x += 1;
    }
    return x;
}
fn main() -> i32 = 0
''')
    b = _primer_bucle(sombra, 'f')
    pruebas.append((b['paralelizable'] and b['escrituras_compartidas'] == []
                    and b['reducciones'] == [],
                    'variable local que sombrea una externa no bloquea el for'))

    anidado_ctrl = analiza_texto('''module t;
fn con_break_interno(n: i32) -> i32 {
    for i in 0..n {
        while i < 0 {
            break;
        }
    }
    return 0;
}
fn con_return_interno(n: i32) -> i32 {
    for i in 0..n {
        for j in 0..n {
            return i;
        }
    }
    return 0;
}
fn main() -> i32 = 0
''')
    exterior_break = [b for b in anidado_ctrl['bucles']
                      if b['funcion'] == 'con_break_interno' and b['variable'] == 'i'][0]
    interior_while = [b for b in anidado_ctrl['bucles']
                      if b['funcion'] == 'con_break_interno' and b['tipo'] == 'while'][0]
    pruebas.append((exterior_break['paralelizable'] and exterior_break['motivos'] == [],
                    'break de un while interno no bloquea el for exterior'))
    pruebas.append(('break' in interior_while['motivos'],
                    'break bloquea el while interno'))
    exterior_return = [b for b in anidado_ctrl['bucles']
                       if b['funcion'] == 'con_return_interno' and b['variable'] == 'i'][0]
    interior_return = [b for b in anidado_ctrl['bucles']
                       if b['funcion'] == 'con_return_interno' and b['variable'] == 'j'][0]
    pruebas.append((not exterior_return['paralelizable']
                    and 'retorno' in exterior_return['motivos']
                    and 'retorno' in interior_return['motivos'],
                    'return en for interno bloquea ambos bucles'))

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
    pruebas.append((not b['paralelizable']
                    and 'bucle_while_no_soportado' in b['motivos']
                    and 'escritura_compartida:i' in b['motivos']
                    and while_res['funciones']['f']['bucle_while'],
                    'while se informa como no soportado y conserva conflictos'))

    while_cond = analiza_texto('''module t;
fn f() -> i32 {
    while lee() > 0 {
    }
    return 0;
}
fn main() -> i32 = 0
''')
    b = _primer_bucle(while_cond, 'f')
    pruebas.append((not b['paralelizable']
                    and b['motivos'] == ['bucle_while_no_soportado', 'entorno', 'io'],
                    'condicion del while se analiza con el cuerpo'))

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
    pruebas.append((len(exteriores) == 1 and len(interiores) == 1,
                     'detecta bucles anidados'))
    pruebas.append((exteriores[0]['paralelizable'],
                     'bucle exterior independiente pese al bucle interno'))
    pruebas.append((not interiores[0]['paralelizable']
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
    pruebas.append((not b['paralelizable']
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
    pruebas.append((not b['paralelizable']
                    and b['motivos'] == ['llamada_impura:P_imp'],
                    'metodo impuro bloquea paralelismo'))

    gpu_res = analiza_texto('''module t;
fn kernel() -> void {
    gpu(cuda) { }
}
fn main() -> i32 = 0
''')
    pruebas.append((gpu_res['funciones']['kernel']['gpu']
                    and not gpu_res['funciones']['kernel']['pura'],
                    'bloque gpu se marca como efecto'))
    pruebas.append((gpu_res['resumen']['bucles'] == 0,
                    'resumen de bucles vacio'))

    arit = analiza_texto('''module t;
fn desp(x: i32, n: i32) -> i32 = x << n
fn conv(x: f64) -> i32 = x as i32
fn acumula(n: i32) -> i32 {
    mut s = 0;
    s += n;
    return s;
}
fn main() -> i32 {
    let z = 1.5f64;
    return desp(1, 2) + conv(z) + acumula(3);
}
''')
    pruebas.append((arit['funciones']['desp']['panico_aritmetico'],
                    'desplazamiento marca panico aritmetico'))
    pruebas.append((arit['funciones']['conv']['panico_aritmetico'],
                    'cast marca panico aritmetico'))
    pruebas.append((arit['funciones']['acumula']['panico_aritmetico'],
                    'asignacion compuesta marca panico aritmetico'))

    indices = analiza_texto('''module t;
fn seguro() -> i32 {
    let a = [1, 2, 3];
    return a[0] + a[1 + 1];
}
fn escribe() -> void {
    mut a: [i32; 2] = [1, 2];
    a[1] = 7;
}
fn parametro(a: [i32; 3]) -> i32 = a[2]
struct Caja { v: [i32; 2] }
fn campo(c: Caja) -> i32 = c.v[1]
fn matriz(m: [[i32; 2]; 3]) -> i32 = m[2][1]
fn dinamico(i: i32) -> i32 {
    let a = [1, 2, 3];
    return a[i];
}
fn vec(v: Vec<i32>) -> i32 = v[0]
fn main() -> i32 = seguro()
''')
    pruebas.append((not indices['funciones']['seguro']['panico_indice'],
                    'indice constante dentro de rango no marca panico_indice'))
    pruebas.append((not indices['funciones']['escribe']['panico_indice'],
                    'asignacion con indice constante en rango es segura'))
    pruebas.append((not indices['funciones']['parametro']['panico_indice']
                    and not indices['funciones']['campo']['panico_indice']
                    and not indices['funciones']['matriz']['panico_indice'],
                    'parametro, campo y matriz con indice constante son seguros'))
    pruebas.append((indices['funciones']['dinamico']['panico_indice'],
                    'indice dinamico conserva panico_indice'))
    pruebas.append((indices['funciones']['vec']['panico_indice'],
                    'indice de Vec conserva panico_indice'))

    cierre = analiza_texto('''module t;
fn crear() -> fn(i32) -> void {
    return |x: i32| { println("{}", x); };
}
fn main() -> i32 {
    let f = crear();
    f(1);
    return 0;
}
''')
    pruebas.append((not cierre['funciones']['crear']['io']
                    and cierre['funciones']['crear']['pura'],
                    'crear closure no hereda el IO de su cuerpo'))
    pruebas.append((any(nombre.startswith('__gen_lam') and datos['io']
                        for nombre, datos in cierre['funciones'].items()),
                    'la funcion sintetica de la lambda conserva su IO'))

    oculto = False
    try:
        analiza_texto('''module t;
fn main() -> i32 = __rt_memoria_viva()
''')
    except Exception as e:  # noqa: BLE001
        oculto = 'funcion no declarada: __rt_memoria_viva' in str(e)
    pruebas.append((oculto, 'helpers memoria ocultos sin pruebas_internas'))

    memoria = analiza_texto('''module t;
fn libera() -> void { __rt_memoria_liberar(); }
fn contador() -> i32 = __rt_memoria_viva()
fn llama() -> i32 { contador(); return 0; }
fn main() -> i32 { libera(); return llama(); }
''', pruebas_internas=True)
    pruebas.append((memoria['funciones']['libera']['memoria']
                    and not memoria['funciones']['libera']['pura'],
                    'liberar memoria se clasifica como efecto memoria'))
    pruebas.append((memoria['funciones']['contador']['memoria']
                    and not memoria['funciones']['llama']['pura'],
                    'contador de memoria impuro y transitivo'))

    # Contrato de resumen y archivo/CLI.
    ruta = os.path.join(RAIZ, 'programas', 'bucle_for.gen')
    por_archivo = analiza_archivo(ruta)
    pruebas.append((por_archivo['resumen']['bucles'] == 1
                    and por_archivo['bucles'][0]['funcion'] == 'main',
                    'analiza_archivo funciona con un .gen real'))
    pruebas.append((por_archivo['funciones']['main']['pura']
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
    pruebas.append((ok_cli, 'CLI emite JSON valido'))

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
