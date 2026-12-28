# -*- coding: utf-8 -*-
"""Genera stage1/gen_pipeline.gen: une los seis ports de Stage1 en un programa.

Cada modulo se copia con sus simbolos de nivel superior prefijados (cfg_, ssa_,
ef_, ver_, pas_, opt_) para evitar colisiones. El main unificado llama a las
etapas en orden CFG -> SSA -> efectos -> verificador -> pases -> optimizador y
anade un flujo encadenado sobre el corpus completo de tests/paridad_buffy.

Comando: PYTHONDONTWRITEBYTECODE=1 python stage1/genera_pipeline.py
"""
import os
import re

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULOS = [
    ('cfg', 'stage1/gen_cfg.gen'),
    ('ssa', 'stage1/gen_ssa.gen'),
    ('ef', 'stage1/gen_efectos.gen'),
    ('ver', 'stage1/gen_verificador.gen'),
    ('pas', 'stage1/gen_pases_ssa.gen'),
    ('opt', 'stage1/gen_opt_ssa.gen'),
]

GLUE = r'''
// ===== pipeline unificado (generado por genera_pipeline.py) =====
struct PipeSsa { ok: bool, texto: str, error: str }

fn pipe_emitir(s: str) {
    let mut z: String = String::nuevo();
    z.push_str(s);
    println("{}", z.to_str());
}

fn pipe_emitir1(pref: str, a: str) {
    let mut z: String = String::nuevo();
    z.push_str(pref);
    z.push_str(a);
    pipe_emitir(z.to_str());
}

fn pipe_flag_nl(texto: str) -> i32 {
    if texto.len() > 0 && texto.char_at(texto.len() - 1) == "\n" { return 1; }
    return 0;
}

fn pipe_splitlines(txt: str) -> Vec<str> {
    let crudas = txt.split("\n");
    let mut res: Vec<str> = Vec<str>::nuevo();
    let mut i = 0;
    while i < crudas.len() {
        let mut l = crudas[i];
        if l.ends_with("\r") { l = ssa_trozo(l, 0, l.len() - 1); }
        if i == crudas.len() - 1 && l == "" {
        } else {
            res.push(l);
        }
        i = i + 1;
    }
    return res;
}

fn pipe_texto(pref: str, texto: str) {
    let ls = pipe_splitlines(texto);
    let mut i = 0;
    while i < ls.len() {
        pipe_emitir1(pref, ls[i]);
        i = i + 1;
    }
}

fn pipe_ssa_texto(texto: str) -> PipeSsa {
    let ls = ssa_ssa_lineas_texto(texto);
    let mut prog = ssa_Prog {
        st_nom: Vec<str>::nuevo(), st_campos: Vec<str>::nuevo(),
        funciones: Vec<str>::nuevo(), out: Vec<str>::nuevo()
    };
    let mut i = 0;
    while i < ls.len() {
        let s = ssa_recorta(ls[i]);
        if s.starts_with("struct ") {
            let a = s.index_of(" ");
            let b = s.index_of(" {");
            if a >= 0 && b > a {
                let nom = ssa_recorta(ssa_trozo(s, a + 1, b - a - 1));
                let cfin = s.index_of(" }");
                if cfin > b {
                    let cuerpo_st = ssa_recorta(ssa_trozo(s, b + 2, cfin - b - 2));
                    let mut campos: String = String::nuevo();
                    if cuerpo_st != "" {
                        let pares = cuerpo_st.split(",");
                        let mut k = 0;
                        while k < pares.len() {
                            let par = ssa_recorta(pares[k]);
                            let cp = par.index_of(":");
                            if cp >= 0 {
                                let cn = ssa_recorta(ssa_trozo(par, 0, cp));
                                let ct = ssa_recorta(ssa_trozo(par, cp + 1, par.len() - cp - 1));
                                campos.push_str(cn); campos.push_str(":"); campos.push_str(ct); campos.push_str(";");
                            }
                            k = k + 1;
                        }
                    }
                    prog.st_nom.push(nom);
                    prog.st_campos.push(campos.to_str());
                }
            }
        }
        if s.starts_with("fn ") {
            let par = s.index_of("(");
            if par > 3 {
                let nom = ssa_recorta(ssa_trozo(s, 3, par - 3));
                if nom != "" { prog.funciones.push(nom); }
            }
        }
        i = i + 1;
    }
    let mut error = "";
    i = 0;
    while i < ls.len() && error == "" {
        let raw = ls[i];
        let s = ssa_recorta(raw);
        if s.starts_with("fn ") {
            let mut cuerpo: Vec<str> = Vec<str>::nuevo();
            let mut j = i + 1;
            while j < ls.len() && ssa_recorta(ls[j]) != "}" {
                cuerpo.push(ls[j]);
                j = j + 1;
            }
            let mut sal: Vec<str> = Vec<str>::nuevo();
            let err = ssa_ssa_func(raw, &cuerpo, &prog.st_nom, &prog.st_campos, &prog.funciones, &mut sal);
            if err != "" {
                error = err;
            } else {
                let mut k = 0;
                while k < sal.len() { prog.out.push(sal[k]); k = k + 1; }
                i = j + 1;
            }
        } else {
            prog.out.push(raw);
            i = i + 1;
        }
    }
    if error != "" { return PipeSsa { ok: false, texto: "", error: error }; }
    let mut out: String = String::nuevo();
    i = 0;
    while i < prog.out.len() {
        if i > 0 { out.push_str("\n"); }
        out.push_str(prog.out[i]);
        i = i + 1;
    }
    return PipeSsa { ok: true, texto: out.to_str(), error: "" };
}

fn pipe_flujo() {
    let mut rels: Vec<str> = Vec<str>::nuevo();
    rels.push("ir/cfg_basico.ir");
    rels.push("ir/cfg_bloque_vacio.ir");
    rels.push("ir/cfg_bucle.ir");
    rels.push("ir/cfg_etiqueta_duplicada.ir");
    rels.push("ir/cfg_inalcanzable.ir");
    rels.push("ir/cfg_salto_inexistente.ir");
    rels.push("ssa/malo_phi.ssa");
    rels.push("ssa/malo_slot_ssa.ssa");
    rels.push("ssa/opt_basico.ssa");
    rels.push("ssa/opt_flotantes.ssa");
    rels.push("ssa/opt_ia.ssa");
    rels.push("ssa/pass_cse.ssa");
    rels.push("ssa/pass_phi.ssa");
    rels.push("ssa/pass_sccp.ssa");
    let mut ri = 0;
    while ri < rels.len() {
        let rel = rels[ri];
        let mut ruta: String = String::nuevo();
        ruta.push_str("G:/GENESIS/tests/paridad_buffy/");
        ruta.push_str(rel);
        let texto_in = leer_fichero(ruta.to_str());
        pipe_emitir1("FLUJO|", rel);
        let mut ssa_txt = texto_in;
        let mut ssa_err = "";
        let mut ok_ssa = true;
        if rel.starts_with("ir/") {
            let sr = pipe_ssa_texto(texto_in);
            if !sr.ok {
                ok_ssa = false;
                ssa_err = sr.error;
            } else {
                ssa_txt = sr.texto;
            }
        }
        if !ok_ssa {
            pipe_emitir1("FSSAERR|", ssa_err);
        } else {
            let mut h: String = String::nuevo();
            h.push_str("FSSAOK|");
            h.push_str(ef_entero_a_texto(pipe_flag_nl(ssa_txt)));
            pipe_emitir(h.to_str());
            pipe_texto("LSSA|", ssa_txt);
            let ds = ver_verifica(ssa_txt, true);
            pipe_emitir1("FVSSA|", ef_entero_a_texto(ds.len()));
            let mut di = 0;
            while di < ds.len() {
                pipe_emitir1("V|", ds[di]);
                di = di + 1;
            }
            let rs = pas_procesa_sccp(ssa_txt);
                let rc = pas_procesa_cse(ssa_txt);
                let rr = pas_resumen_ssa(ssa_txt);
                let mut hs: String = String::nuevo();
                hs.push_str("FSCCP|"); hs.push_str(ef_entero_a_texto(rs.cambios)); hs.push_str("|");
                hs.push_str(ef_entero_a_texto(pipe_flag_nl(rs.texto)));
                pipe_emitir(hs.to_str());
                pipe_texto("LSCCP|", rs.texto);
                let mut hc: String = String::nuevo();
                hc.push_str("FCSE|"); hc.push_str(ef_entero_a_texto(rc.cambios)); hc.push_str("|");
                hc.push_str(ef_entero_a_texto(pipe_flag_nl(rc.texto)));
                pipe_emitir(hc.to_str());
                pipe_texto("LCSE|", rc.texto);
                let mut hr: String = String::nuevo();
                hr.push_str("FRES|");
                hr.push_str(ef_entero_a_texto(rr.lineas)); hr.push_str("|");
                hr.push_str(ef_entero_a_texto(rr.bloques)); hr.push_str("|");
                hr.push_str(ef_entero_a_texto(rr.phis)); hr.push_str("|");
                hr.push_str(ef_entero_a_texto(rr.alias)); hr.push_str("|");
                hr.push_str(ef_entero_a_texto(rr.ramas)); hr.push_str("|");
                hr.push_str(ef_entero_a_texto(rr.saltos)); hr.push_str("|");
                hr.push_str(ef_entero_a_texto(rr.funciones)); hr.push_str("|");
                hr.push_str(ef_entero_a_texto(rr.llamadas));
                pipe_emitir(hr.to_str());
                let op = opt_optimiza_ssa(ssa_txt, true, true);
                let mut ho: String = String::nuevo();
                ho.push_str("FOPT|"); ho.push_str(ef_entero_a_texto(pipe_flag_nl(op)));
                pipe_emitir(ho.to_str());
                pipe_texto("LOPT|", op);
                let d2 = ver_verifica(op, true);
                pipe_emitir1("FVEROPT|", ef_entero_a_texto(d2.len()));
                let mut dj = 0;
                while dj < d2.len() {
                    pipe_emitir1("V2|", d2[dj]);
                    dj = dj + 1;
                }
        }
        ri = ri + 1;
    }
}

fn main() -> i32 {
    pipe_emitir("MODULO|cfg");
    let r_cfg = cfg_main_orig();
    pipe_emitir("MODULO|ssa");
    let r_ssa = ssa_main_orig();
    pipe_emitir("MODULO|efectos");
    let r_ef = ef_main_orig();
    pipe_emitir("MODULO|verificador");
    let r_ver = ver_main_orig();
    pipe_emitir("MODULO|pases");
    let r_pas = pas_main_orig();
    pipe_emitir("MODULO|optimizador");
    let r_opt = opt_main_orig();
    pipe_emitir("MODULO|flujo");
    pipe_flujo();
    return 0;
}
'''


def renombra_ids(txt, mapping):
    bs = chr(92)
    out = []
    i = 0
    n = len(txt)
    while i < n:
        c = txt[i]
        if c == '"':
            j = i + 1
            while j < n:
                if txt[j] == bs:
                    j += 2
                    continue
                if txt[j] == '"':
                    j += 1
                    break
                j += 1
            out.append(txt[i:j])
            i = j
            continue
        if c == '/' and i + 1 < n and txt[i + 1] == '/':
            j = txt.find(chr(10), i)
            if j < 0:
                j = n
            out.append(txt[i:j])
            i = j
            continue
        if c.isalpha() or c == '_':
            j = i + 1
            while j < n and (txt[j].isalnum() or txt[j] == '_'):
                j += 1
            w = txt[i:j]
            out.append(mapping.get(w, w))
            i = j
            continue
        out.append(c)
        i += 1
    return ''.join(out)


def main():
    partes = ['// STAGE1 pipeline unificado: generado por stage1/genera_pipeline.py\n']
    for pref, ruta in MODULOS:
        ruta_abs = os.path.join(RAIZ, ruta)
        txt = open(ruta_abs, encoding='utf-8').read()
        txt = txt.replace('\r\n', '\n').lstrip('\ufeff')
        txt = re.sub(r'^module\s+[^;]+;\s*\n', '', txt, flags=re.M)
        decls = re.findall(r'^(fn|struct|enum)\s+([A-Za-z_]\w*)', txt, re.M)
        nombres = sorted({n for _k, n in decls})
        mapping = {n: pref + '_' + n for n in nombres}
        mapping['main'] = pref + '_main_orig'
        txt = renombra_ids(txt, mapping)
        partes.append('\n// ===== ' + ruta + ' =====\n')
        partes.append(txt)
    partes.append(GLUE)
    salida = os.path.join(RAIZ, 'stage1', 'gen_pipeline.gen')
    with open(salida, 'w', encoding='utf-8', newline='\n') as f:
        f.write(''.join(partes))
    print('generado:', os.path.relpath(salida, RAIZ))


if __name__ == '__main__':
    main()
