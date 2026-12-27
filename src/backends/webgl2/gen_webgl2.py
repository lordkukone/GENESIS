# -*- coding: utf-8 -*-
# GENESIS - backend WebGL2 (v1): gpu(cuda) for simple -> HTML + GLSL ES 3.00
# Render a textura float RGBA32F (EXT_color_buffer_float); igual que WebGL1 pero WebGL2:
#   #version 300 es · in/out · texture() · RGBA32F
import os
import re
import subprocess
import sys
import tempfile

HTML = r"""<!doctype html><meta charset="utf-8"><body><pre id="out"></pre><script>
const W=@W@, H=@H@, N=W*H;
const out=document.getElementById('out');
const cv=document.createElement('canvas'); cv.width=W; cv.height=H;
const gl=cv.getContext('webgl2');
if(!gl){ out.textContent='WEBGL2_NO'; }
else {
const ext=gl.getExtension('EXT_color_buffer_float');
const vs='#version 300 es\nin vec2 p; out vec2 v; void main(){ v = p*0.5+0.5; gl_Position=vec4(p,0.0,1.0); }';
const fs='#version 300 es\nprecision highp float; in vec2 v; uniform sampler2D ta; uniform sampler2D tb; out vec4 o; void main(){ o = texture(ta,v) @OP@ texture(tb,v); }';
function sh(t,s){const x=gl.createShader(t);gl.shaderSource(x,s);gl.compileShader(x);if(!gl.getShaderParameter(x,gl.COMPILE_STATUS))throw gl.getShaderInfoLog(x);return x;}
const pr=gl.createProgram(); gl.attachShader(pr,sh(gl.VERTEX_SHADER,vs)); gl.attachShader(pr,sh(gl.FRAGMENT_SHADER,fs)); gl.linkProgram(pr); gl.useProgram(pr);
const q=gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER,q); gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,1,-1,-1,1,1,1]),gl.STATIC_DRAW);
const lp=gl.getAttribLocation(pr,'p'); gl.enableVertexAttribArray(lp); gl.vertexAttribPointer(lp,2,gl.FLOAT,false,0,0);
function tex(v){ const t=gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D,t); gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.NEAREST); gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.NEAREST); gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE); const d=new Float32Array(N*4); for(let i=0;i<N;i++){d[i*4]=v;d[i*4+1]=v;d[i*4+2]=v;d[i*4+3]=1;} gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA32F,W,H,0,gl.RGBA,gl.FLOAT,d); return t; }
const ta=tex(1.0), tb=tex(2.0), tc=gl.createTexture();
gl.bindTexture(gl.TEXTURE_2D,tc); gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA32F,W,H,0,gl.RGBA,gl.FLOAT,null);
const fb=gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER,fb); gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,tc,0);
const st=gl.checkFramebufferStatus(gl.FRAMEBUFFER);
gl.viewport(0,0,W,H);
gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D,ta); gl.uniform1i(gl.getUniformLocation(pr,'ta'),0);
gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D,tb); gl.uniform1i(gl.getUniformLocation(pr,'tb'),1);
gl.drawArrays(gl.TRIANGLE_STRIP,0,4);
const res=new Float32Array(N*4);
gl.readPixels(0,0,W,H,gl.RGBA,gl.FLOAT,res);
let ok=1; for(let i=0;i<N;i++) if(res[i*4]!==@ESP@){ok=0;break;}
out.textContent += 'fb='+(st===36053?'COMPLETE':'0x'+st.toString(16))+' WEBGL2 render-add N=' + N + ': correcto='+ok+' | '+gl.getParameter(gl.VERSION)+' | float='+(ext?1:0);
}
</script></body>"""

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
_ESP = {'+': '3.0', '-': '-1.0', '*': '2.0', '/': '0.5'}


def genera_webgl2_de_fuente(texto, desc=None):
    n = 1048576
    op = '+'
    if desc:
        n = int(desc.get('n') or n)
        op = desc.get('op') or op
    else:
        m = re.search(r"for\s+\w+\s+in\s+0\.\.(\d+)", texto)
        n = int(m.group(1)) if m else 1048576
        mo = re.search(r"=\s*\w+\[i\]\s*([+\-*/])\s*\w+\[i\]", texto)
        if mo:
            op = mo.group(1)
    if op not in _ESP:
        op = '+'
    side = int(round(n ** 0.5))
    if side * side != n:
        side = 1024
    return (HTML.replace("@W@", str(side)).replace("@H@", str(side))
            .replace("@OP@", op).replace("@ESP@", _ESP[op]))


def main(argv):
    if len(argv) < 2:
        print("uso: gen_webgl2.py prog.gen")
        return 2
    texto = open(argv[1], encoding="utf-8").read()
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
        import gpu_desc
        desc = gpu_desc.desc_de_archivo(argv[1])
    except Exception:
        desc = None
    d = tempfile.mkdtemp(prefix="genesis_webgl2_")
    f = os.path.join(d, "prog.html")
    open(f, "w", encoding="utf-8").write(genera_webgl2_de_fuente(texto, desc))
    url = "file:///" + f.replace("\\", "/")
    r = subprocess.run([CHROME, "--headless=new", "--enable-unsafe-swiftshader",
                        "--virtual-time-budget=60000", "--dump-dom", url],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240)
    out = r.stdout or ""
    i = out.find("WEBGL2")
    if i < 0:
        i = out.find("fb=")
    if i < 0:
        print("WEBGL2: sin salida")
        return 1
    t = out[i:out.find("</pre>", i)]
    print(t)
    return 0 if "correcto=1" in t else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
