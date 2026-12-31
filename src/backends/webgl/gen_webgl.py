# -*- coding: utf-8 -*-
# GENESIS - backend WebGL2 (v0): gpu(cuda) for simple -> HTML + GLSL ES 3.00 (transform feedback)
import os, re, shutil, subprocess, sys, tempfile

HTML = r"""<!doctype html><meta charset="utf-8"><body><pre id="out"></pre><script>
const N = @N@;
const out = document.getElementById('out');
const gl = document.createElement('canvas').getContext('webgl2');
if (!gl) { out.textContent = 'WEBGL2_NO'; }
else {
const vs = `#version 300 es
precision highp float;
in float a; in float b; out float c;
void main(){ c = a @OP@ b; }`;
const fs = `#version 300 es
precision highp float; out vec4 color; void main(){ color = vec4(1.0); }`;
function sh(t, s){ const x = gl.createShader(t); gl.shaderSource(x, s); gl.compileShader(x); if (!gl.getShaderParameter(x, gl.COMPILE_STATUS)) throw gl.getShaderInfoLog(x); return x; }
const prog = gl.createProgram();
gl.attachShader(prog, sh(gl.VERTEX_SHADER, vs)); gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, fs));
gl.transformFeedbackVaryings(prog, ['c'], gl.INTERLEAVED_ATTRIBS);
gl.linkProgram(prog);
if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw gl.getProgramInfoLog(prog);
const aa = new Float32Array(N).fill(1.0), bb = new Float32Array(N).fill(2.0);
function vbo(data){ const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW); return b; }
const ba = vbo(aa), bb2 = vbo(bb), bc = gl.createBuffer();
gl.bindBuffer(gl.ARRAY_BUFFER, bc); gl.bufferData(gl.ARRAY_BUFFER, N*4, gl.DYNAMIC_COPY);
gl.useProgram(prog);
const la = gl.getAttribLocation(prog, 'a'), lb = gl.getAttribLocation(prog, 'b');
gl.bindBuffer(gl.ARRAY_BUFFER, ba); gl.enableVertexAttribArray(la); gl.vertexAttribPointer(la, 1, gl.FLOAT, false, 0, 0);
gl.bindBuffer(gl.ARRAY_BUFFER, bb2); gl.enableVertexAttribArray(lb); gl.vertexAttribPointer(lb, 1, gl.FLOAT, false, 0, 0);
gl.enable(gl.TRANSFORM_FEEDBACK);
gl.bindBufferBase(gl.TRANSFORM_FEEDBACK_BUFFER, 0, bc);
gl.beginTransformFeedback(gl.POINTS);
const t0 = performance.now();
gl.drawArrays(gl.POINTS, 0, N);
gl.finish();
const t1 = performance.now();
gl.endTransformFeedback();
gl.bindBufferBase(gl.TRANSFORM_FEEDBACK_BUFFER, 0, null);
const res = new Float32Array(N);
gl.bindBuffer(gl.ARRAY_BUFFER, bc);
gl.getBufferSubData(gl.ARRAY_BUFFER, 0, res);
let ok = 1; for (let i = 0; i < N; i++) if (res[i] !== 3.0) { ok = 0; break; }
out.textContent = 'WEBGL2 transform-feedback add N=' + N + ': ' + (t1 - t0).toFixed(2) + ' ms, correcto=' + ok + ' | ' + gl.getParameter(gl.VERSION);
}
</script></body>"""

def _chrome_path():
    p = os.environ.get('GENESIS_CHROME') or shutil.which('chrome') or shutil.which('google-chrome') or shutil.which('chromium')
    if p:
        return p
    base = os.environ.get('ProgramFiles', '')
    return os.path.join(base, 'Google', 'Chrome', 'Application', 'chrome.exe') if base else 'chrome'

CHROME = _chrome_path()

def genera_webgl_de_fuente(texto, desc=None):
    n = 1048576
    op = '+'
    if desc:
        n = int(desc.get('n') or n)
        op = desc.get('op') or op
    else:
        m = re.search(r"for\s+\w+\s+in\s+0\.\.(\d+)", texto)
        n = int(m.group(1)) if m else 1048576
        mo = re.search(r"=\s*\w+\[i\]\s*([+\-*])\s*\w+\[i\]", texto)
        if mo: op = mo.group(1)
    return HTML.replace("@N@", str(n)).replace("@OP@", op)

def main(argv):
    if len(argv) < 2:
        print("uso: gen_webgl.py prog.gen"); return 2
    texto = open(argv[1], encoding="utf-8").read()
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
        import gpu_desc
        desc = gpu_desc.desc_de_archivo(argv[1])
    except Exception:
        desc = None
    html = genera_webgl_de_fuente(texto, desc)
    d = tempfile.mkdtemp(prefix="genesis_webgl_")
    f = os.path.join(d, "prog.html")
    open(f, "w", encoding="utf-8").write(html)
    url = "file:///" + f.replace("\\", "/")
    r = subprocess.run([CHROME, "--headless=new", "--enable-unsafe-swiftshader", "--virtual-time-budget=30000", "--dump-dom", url], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    out = r.stdout or ""
    i = out.find("WEBGL2")
    if i < 0:
        j = out.find("WEBGL2_NO")
        sys.stdout.write("WEBGL2_NO (sin contexto WebGL2)\n")
        return 1
    texto_out = out[i:out.find("</pre>", i)]
    print(texto_out)
    if "correcto=1" in texto_out:
        return 0
    return 2

if __name__ == "__main__":
    sys.exit(main(sys.argv))
