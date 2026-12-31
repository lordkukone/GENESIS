
import os
import sys
_RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_RAIZ, 'src', 'parser'))
from gen_parser import parsear

def ttxt(t):
    if isinstance(t, str): return t
    if t is None: return "None"
    if isinstance(t, dict):
        if "ref" in t: return ("&mut " if t["mut"] else "&") + ttxt(t["ref"])
        if "array" in t: return "[" + ttxt(t["array"]) + ("]" if t["n"] is None else "; %d]" % t["n"])
        if "base" in t: return t["base"] + "<" + ", ".join(ttxt(a) for a in t["generico"]) + ">"
    if isinstance(t, tuple):
        if t[0] == "tuple": return "(" + ", ".join(ttxt(x) for x in t[1]) + ")"
        if t[0] == "fn": return "fn(" + ", ".join(ttxt(x) for x in t[2]) + ") -> " + ttxt(t[1])
    return str(t)

def sx(n):
    if n is None: return "()"
    k = n.kind; a = n.attrs
    if k == "num": return str(a["valor"])
    if k == "float": return str(a["valor"]) + ("f64" if a.get("tipo") == "f64" else "")
    if k == "bool": return "true" if a["valor"] else "false"
    if k == "str": return '"' + a["valor"] + '"'
    if k == "id": return a["nombre"]
    if k == "binop": return "(%s %s %s)" % (a["op"], sx(a["izq"]), sx(a["der"]))
    if k == "unop": return "(%s %s)" % (a["op"], sx(a["valor"]))
    if k == "cast": return "(as %s %s)" % (sx(a["valor"]), ttxt(a["tipo"]))
    if k == "campo": return "(campo %s %s)" % (sx(a["base"]), a["nombre"])
    if k == "index": return "(index %s %s)" % (sx(a["base"]), sx(a["indice"]))
    if k == "arraylit": return "(arraylit %s)" % " ".join(sx(x) for x in a["items"])
    if k == "structlit":
        t = a["tipo"]; tn = t.attrs["nombre"] if t.kind == "id" else "?"
        return "(structlit %s %s)" % (tn, " ".join("(%s %s)" % (c, sx(v)) for c, v in a["campos"]))
    if k == "llamada":
        f = a["fn"]
        if f.kind == "enumvar": return "(enumvar %s %s%s)" % (f.attrs["enum"], f.attrs["variante"], "".join(" " + sx(x) for x in a["args"]))
        cs = " ".join(sx(x) for x in a["args"])
        return ("(call %s %s)" % (sx(f), cs)) if cs else ("(call %s)" % sx(f))
    if k in ("spawn", "await"): return sx(a["expr"])
    if k == "let":
        pre = "mut" if a["mutable"] else "let"
        tip = ("(t %s) " % ttxt(a["tipo"])) if a.get("tipo") else ""
        return "(%s %s %s%s)" % (pre, a["nombre"], tip, sx(a["valor"]))
    if k == "return": return "(return %s)" % (sx(a["valor"]) if a.get("valor") is not None else "()")
    if k in ("break", "continue"): return "(%s)" % k
    if k == "assert": return "(assert %s)" % sx(a["cond"])
    if k == "panic": return "(panic %s)" % sx(a["msg"])
    if k == "gpu": return "(gpu %s %s)" % (a["unidad"], sx(a["cuerpo"]))
    if k == "exprstmt": return "(exprstmt %s)" % sx(a["expr"])
    if k == "while": return "(while %s %s)" % (sx(a["cond"]), sx(a["cuerpo"]))
    if k == "for": return "(for %s %s %s %s)" % (a["var"], sx(a["ini"]), sx(a["fin"]), sx(a["cuerpo"]))
    if k == "if":
        no = sx(a["no"]) if a.get("no") is not None else "()"
        return "(if %s %s %s)" % (sx(a["cond"]), sx(a["si"]), no)
    if k == "match":
        def sp(pat):
            if isinstance(pat, int): return str(pat)
            if isinstance(pat, str): return pat
            if isinstance(pat, tuple) and pat and pat[0] == "enum":
                return "%s %s (%s)" % (pat[1], pat[2], " ".join(sp(b) if b is not None else "_" for b in pat[4]))
            return str(pat)
        return "(match %s %s)" % (sx(a["valor"]), " ".join("(brazo (pat %s) %s)" % (sp(p), sx(c)) for p, c in a["brazos"]))
    if k == "assign":
        tgt = sx(a["target"]); val = sx(a["valor"]); op = a.get("op", "=")
        return "(assign %s %s)" % (tgt, val) if op == "=" else "(assign %s %s %s)" % (tgt, op, val)
    if k == "bloque": return "(bloque %s)" % " ".join(sx(s) for s in a["sentencias"])
    return "(?" + k + ")"

def fntxt(d):
    a = d.attrs
    nombre = a["nombre"]
    if a.get("receptor"): nombre = a["receptor"] + "." + nombre
    if a.get("genericos"): nombre += "<" + ",".join(a["genericos"]) + ">"
    ps = "".join("(%s %s)" % (p.attrs["nombre"], ttxt(p.attrs["tipo"])) for p in a["params"])
    ret = ttxt(a["ret"]) if a.get("ret") is not None else "void"
    cuerpo = sx(a["cuerpo"]) if a.get("cuerpo") is not None else "()"
    pre = "async " if a.get("async") else ""
    return "(fn %s%s (%s) %s %s)" % (pre, nombre, ps, ret, cuerpo)

SRC = "module t; use io::fs; const DIEZ: i32 = 10; struct P { x: i32, y: i32 } struct Caja<T> { valor: T } enum Forma { Circulo(i32), Rect(i32, i32), Vacio } enum Opt<T> { Nada, Algo(T) } trait Sonar { fn sonar(self) -> i32; } impl Sonar for P { fn sonar(self) -> i32 { return 1; } } impl P { fn get(self) -> i32 { return self.x; } } fn doble(x: i32) -> i32 = x * 2 async fn trabajo() -> i32 { return 42; } fn suma(a: i32) -> i32 { return a + 1; } fn area(f: Forma) -> i32 { match f { Forma::Circulo(r) => return r, Forma::Rect(a, b) => return a * b, Forma::Vacio => return 0, } } fn main() -> i32 { let o = \"hola\"; let c = 'a'; let f = 1.5; let d = 2.5f64; let b = true; let z: i32 = 5; mut x = 0; let p = P { x: 3, y: 4 }; let v = [1, 2, 3]; if x < 5 { x = x + 1; } else if x < 9 { x = 7; } else { x = 2; } while x < 10 { if x == 5 { break; } x += 1; } for i in 0..3 { if i == 2 { continue; } x = x + i; } let r = -x + v[0] * 2 - 1; let q = !b || (x >= 5 && x != 7); let w = x % 3 << 1 | 1; let y = x as i64; assert x > 0; if x == 3 { panic(\"no\"); } gpu(cuda) { x = 1; } x *= 2; let tt = spawn trabajo(); let rr = await tt; return suma(p.x) + r + v[1] + area(Forma::Circulo(3)); }"

ast = parsear(SRC)
partes = []
for d in ast.attrs["decls"]:
    k = d.kind; a = d.attrs
    if k == "module": partes.append("(module %s)" % a["nombre"])
    elif k == "use": partes.append("(use %s)" % a["ruta"])
    elif k == "const": partes.append("(const %s (t %s) %s)" % (a["nombre"], ttxt(a["tipo"]), sx(a["valor"])))
    elif k == "struct":
        n = a["nombre"] + (("<" + ",".join(a["genericos"]) + ">") if a.get("genericos") else "")
        partes.append("(struct %s %s)" % (n, " ".join("(%s %s)" % (c, ttxt(t)) for c, t in a["campos"])))
    elif k == "enum":
        n = a["nombre"] + (("<" + ",".join(a["genericos"]) + ">") if a.get("genericos") else "")
        vs = []
        for v in a["variantes"]:
            if v.attrs["forma"] == "tupla": vs.append("(%s (%s))" % (v.attrs["nombre"], " ".join(ttxt(c[1]) for c in v.attrs["campos"])))
            else: vs.append("(%s)" % v.attrs["nombre"])
        partes.append("(enum %s %s)" % (n, " ".join(vs)))
    elif k == "trait": partes.append("(trait %s %s)" % (a["nombre"], " ".join(fntxt(m) for m in a["metodos"])))
    elif k == "impl":
        head = ("%s for %s" % (a["rasgo"], a["tipo"])) if a.get("rasgo") else a["tipo"]
        if a.get("genericos"): head += "<" + ",".join(a["genericos"]) + ">"
        partes.append("(impl %s %s)" % (head, " ".join(fntxt(m) for m in a["metodos"])))
    elif k == "fn": partes.append(fntxt(d))
esperado = "".join(partes)
ruta_gen = os.environ.get('GENESIS_PARSER_GEN_OUT') or (sys.argv[1] if len(sys.argv) > 1 else '')
if not ruta_gen:
    print("DIF: falta la salida del parser en GENESIS (use GENESIS_PARSER_GEN_OUT o un argumento)")
    sys.exit(2)
obtenido = open(ruta_gen, encoding="utf-8", errors="replace").read().strip()
print("PARIDAD EXACTA" if esperado == obtenido else "DIF")
if esperado != obtenido:
    for i in range(min(len(esperado), len(obtenido))):
        if esperado[i] != obtenido[i]:
            print("primer DIF en", i); print("py :", esperado[max(0,i-70):i+90]); print("gen:", obtenido[max(0,i-70):i+90]); break
    else:
        print("len py", len(esperado), "len gen", len(obtenido))
