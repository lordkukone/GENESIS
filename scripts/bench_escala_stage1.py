#!/usr/bin/env python3
# Benchmark de escala para compilador Stage1 nativo.
# Genera un programa con N funciones/lineas y mide tiempo + memoria pico.
# Uso: python scripts/bench_escala_stage1.py --exe build/stage2.exe --n 1000
import argparse, os, subprocess, sys, tempfile, time

def gen_program(n):
    out = ["module bench_escala;", ""]
    for i in range(n):
        out.append(f"fn f{i}(x: i32) -> i32 " + "{")
        out.append(f"    return x + {i};")
        out.append("}")
    out.append("")
    out.append("fn main() -> i32 {")
    out.append("    mut s: i32 = 0;")
    for i in range(min(n, 2000)):
        out.append(f"    s = s + f{i}({i});")
    out.append("    return s;")
    out.append("}")
    return "\n".join(out) + "\n"

def peak_rss_bytes(proc):
    # Windows: use psutil if available, else 0
    try:
        import psutil
        return psutil.Process(proc.pid).memory_info().peak_wset
    except Exception:
        return 0

def run_one(exe, n, tmp):
    src = os.path.join(tmp, f"bench_{n}.gen")
    c_out = os.path.join(tmp, f"bench_{n}.c")
    with open(src, "w", encoding="utf-8", newline="\n") as f:
        f.write(gen_program(n))
    t0 = time.perf_counter()
    r = subprocess.run([exe, src, c_out], capture_output=True, text=True, encoding="utf-8", errors="replace")
    dt = time.perf_counter() - t0
    return r.returncode, dt, c_out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--n", type=int, nargs="+", default=[100,250,500,1000,2000])
    args = ap.parse_args()
    tmp = tempfile.mkdtemp(prefix="bench_escala_")
    print("exe=", args.exe)
    for n in args.n:
        rc, dt, c_out = run_one(args.exe, n, tmp)
        size = os.path.getsize(c_out) if os.path.exists(c_out) else 0
        print(f"N={n} rc={rc} time_s={dt:.3f} c_bytes={size}")
        if rc != 0:
            return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
