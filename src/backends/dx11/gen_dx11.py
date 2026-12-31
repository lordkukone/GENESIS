# -*- coding: utf-8 -*-
# GENESIS - backend DirectX 11 compute (v0): gpu(cuda) for simple -> HLSL -> D3DCompile -> Dispatch
import os, re, subprocess, sys, tempfile
_SRC = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)
from gen_entorno import gxx_path, entorno_con  # noqa: E402

HOST = r'''#include <d3d11.h>
#include <d3dcompiler.h>
#include <cstdio>
#include <cstring>
#include <vector>
#include <windows.h>

static const char* HLSL =
"RWStructuredBuffer<float> A : register(u0);\n"
"RWStructuredBuffer<float> B : register(u1);\n"
"RWStructuredBuffer<float> C : register(u2);\n"
"[numthreads(64,1,1)] void main(uint3 id : SV_DispatchThreadID) { uint i = id.x; C[i] = A[i] @OP@ B[i]; }\n";

int main() {
    const UINT N = @N@;
    ID3D11Device* dev = NULL; ID3D11DeviceContext* ctx = NULL;
    D3D_FEATURE_LEVEL fl;
    HRESULT hr = D3D11CreateDevice(NULL, D3D_DRIVER_TYPE_HARDWARE, NULL, 0, NULL, 0, D3D11_SDK_VERSION, &dev, &fl, &ctx);
    if (FAILED(hr)) { printf("D3D11 device fail 0x%08x\n", (unsigned)hr); return 1; }
    ID3DBlob* cs = NULL; ID3DBlob* err = NULL;
    hr = D3DCompile(HLSL, strlen(HLSL), "k", NULL, NULL, "main", "cs_5_0", 0, 0, &cs, &err);
    if (FAILED(hr)) { printf("D3DCompile fail 0x%08x %s\n", (unsigned)hr, err ? (char*)err->GetBufferPointer() : ""); return 1; }
    ID3D11ComputeShader* sh = NULL;
    dev->CreateComputeShader(cs->GetBufferPointer(), cs->GetBufferSize(), NULL, &sh);

    D3D11_BUFFER_DESC bd; memset(&bd, 0, sizeof(bd));
    bd.ByteWidth = N * 4; bd.Usage = D3D11_USAGE_DEFAULT;
    bd.BindFlags = D3D11_BIND_UNORDERED_ACCESS | D3D11_BIND_SHADER_RESOURCE;
    bd.MiscFlags = D3D11_RESOURCE_MISC_BUFFER_STRUCTURED; bd.StructureByteStride = 4;
    ID3D11Buffer *A = NULL, *B = NULL, *C = NULL;
    dev->CreateBuffer(&bd, NULL, &A); dev->CreateBuffer(&bd, NULL, &B); dev->CreateBuffer(&bd, NULL, &C);
    std::vector<float> ha(N, 1.0f), hb(N, 2.0f);
    ctx->UpdateSubresource(A, 0, NULL, ha.data(), 0, 0);
    ctx->UpdateSubresource(B, 0, NULL, hb.data(), 0, 0);

    D3D11_UNORDERED_ACCESS_VIEW_DESC ud; memset(&ud, 0, sizeof(ud));
    ud.Format = DXGI_FORMAT_UNKNOWN; ud.ViewDimension = D3D11_UAV_DIMENSION_BUFFER; ud.Buffer.NumElements = N;
    ID3D11UnorderedAccessView *ua = NULL, *ub = NULL, *uc = NULL;
    dev->CreateUnorderedAccessView(A, &ud, &ua); dev->CreateUnorderedAccessView(B, &ud, &ub); dev->CreateUnorderedAccessView(C, &ud, &uc);
    ID3D11UnorderedAccessView* uavs[3] = {ua, ub, uc};
    ctx->CSSetShader(sh, NULL, 0);
    ctx->CSSetUnorderedAccessViews(0, 3, uavs, NULL);
    LARGE_INTEGER fr, t0, t1; QueryPerformanceFrequency(&fr);
    QueryPerformanceCounter(&t0);
    ctx->Dispatch(N / 64, 1, 1);
    ctx->Flush();
    QueryPerformanceCounter(&t1);

    D3D11_BUFFER_DESC sd = bd; sd.Usage = D3D11_USAGE_STAGING; sd.BindFlags = 0; sd.CPUAccessFlags = D3D11_CPU_ACCESS_READ; sd.MiscFlags = 0;
    ID3D11Buffer* S = NULL; dev->CreateBuffer(&sd, NULL, &S);
    ctx->CopyResource(S, C);
    D3D11_MAPPED_SUBRESOURCE m; ctx->Map(S, 0, D3D11_MAP_READ, 0, &m);
    float* c = (float*)m.pData;
    int ok = 1; for (UINT i = 0; i < N; i++) if (c[i] != 3.0f) { ok = 0; break; }
    double ms = (double)(t1.QuadPart - t0.QuadPart) * 1000.0 / (double)fr.QuadPart;
    printf("DirectX11 compute add N=%u: %.3f ms, %.1f GB/s, correcto=%d (feature level 0x%x)\n", N, ms, (3.0 * N * 4) / (ms / 1000.0) / 1e9, ok, (unsigned)fl);
    return ok ? 0 : 2;
}
'''


GXX = gxx_path()

def genera_dx11_de_fuente(texto, desc=None):
    n = 16777216
    op = '+'
    if desc:
        n = int(desc.get('n') or n)
        op = desc.get('op') or op
    else:
        m = re.search(r"for\s+\w+\s+in\s+0\.\.(\d+)", texto)
        n = int(m.group(1)) if m else 16777216
        mo = re.search(r"=\s*\w+\[i\]\s*([+\-*])\s*\w+\[i\]", texto)
        if mo: op = mo.group(1)
    return HOST.replace("@N@", str(n)).replace("@OP@", op)

def main(argv):
    if len(argv) < 2:
        print("uso: gen_dx11.py prog.gen"); return 2
    texto = open(argv[1], encoding="utf-8").read()
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
        import gpu_desc
        desc = gpu_desc.desc_de_archivo(argv[1])
    except Exception:
        desc = None
    d = tempfile.mkdtemp(prefix="genesis_dx11_")
    cf = os.path.join(d, "host.cpp"); exe = os.path.join(d, "dx.exe")
    open(cf, "w", encoding="utf-8").write(genera_dx11_de_fuente(texto, desc))
    env = entorno_con(GXX)
    r = subprocess.run([GXX, "-O2", cf, "-o", exe, "-ld3d11", "-ld3dcompiler"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    if r.returncode != 0:
        sys.stderr.write((r.stderr or "")[-600:]); return 1
    return subprocess.run([exe]).returncode

if __name__ == "__main__":
    sys.exit(main(sys.argv))
