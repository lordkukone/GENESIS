# -*- coding: utf-8 -*-
# GENESIS - backend DirectX 12 compute (v0): HLSL cs_6_0 -> DXIL (dxc) -> D3D12
import os, re, shutil, subprocess, sys, tempfile
_SRC = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)
from gen_entorno import gxx_path, entorno_con  # noqa: E402

HLSL = r'''RWStructuredBuffer<float> A : register(u0);
RWStructuredBuffer<float> B : register(u1);
RWStructuredBuffer<float> C : register(u2);
[numthreads(64,1,1)]
void main(uint3 id : SV_DispatchThreadID) { uint i = id.x; C[i] = A[i] @OP@ B[i]; }
'''

HOST = r'''#include <d3d12.h>
#include <dxgi1_6.h>
#include <cstdio>
#include <cstring>
#include <vector>
#include <windows.h>

static const UINT N = @N@;
static const UINT BYTES = N * 4;

static bool espera(ID3D12CommandQueue* q, ID3D12Fence* f, UINT64 v) {
    HANDLE ev = CreateEvent(nullptr, FALSE, FALSE, nullptr);
    q->Signal(f, v);
    if (f->GetCompletedValue() < v) { f->SetEventOnCompletion(v, ev); WaitForSingleObject(ev, INFINITE); }
    CloseHandle(ev); return true;
}

int main(int argc, char** argv) {
    FILE* fo = fopen(argv[1], "rb"); if (!fo) { printf("no cso\n"); return 1; }
    fseek(fo, 0, SEEK_END); long csz = ftell(fo); fseek(fo, 0, SEEK_SET);
    std::vector<unsigned char> cso(csz); fread(cso.data(), 1, csz, fo); fclose(fo);

    ID3D12Device* dev = nullptr;
    HRESULT hr = D3D12CreateDevice(nullptr, D3D_FEATURE_LEVEL_12_1, IID_PPV_ARGS(&dev));
    if (FAILED(hr)) hr = D3D12CreateDevice(nullptr, D3D_FEATURE_LEVEL_12_0, IID_PPV_ARGS(&dev));
    if (FAILED(hr)) { printf("D3D12CreateDevice fail 0x%08x\n", (unsigned)hr); return 1; }

    D3D12_COMMAND_QUEUE_DESC qd = {}; qd.Type = D3D12_COMMAND_LIST_TYPE_DIRECT;
    ID3D12CommandQueue* queue = nullptr; dev->CreateCommandQueue(&qd, IID_PPV_ARGS(&queue));

    D3D12_DESCRIPTOR_RANGE range = {}; range.RangeType = D3D12_DESCRIPTOR_RANGE_TYPE_UAV; range.NumDescriptors = 3; range.BaseShaderRegister = 0;
    D3D12_ROOT_PARAMETER rp = {}; rp.ParameterType = D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE; rp.DescriptorTable.NumDescriptorRanges = 1; rp.DescriptorTable.pDescriptorRanges = &range;
    D3D12_ROOT_SIGNATURE_DESC rsd = {}; rsd.NumParameters = 1; rsd.pParameters = &rp;
    ID3DBlob *sig = nullptr, *err = nullptr;
    hr = D3D12SerializeRootSignature(&rsd, D3D_ROOT_SIGNATURE_VERSION_1, &sig, &err);
    if (FAILED(hr)) { printf("rootsig fail 0x%08x %s\n", (unsigned)hr, err ? (char*)err->GetBufferPointer() : ""); return 1; }
    ID3D12RootSignature* rs = nullptr; dev->CreateRootSignature(0, sig->GetBufferPointer(), sig->GetBufferSize(), IID_PPV_ARGS(&rs));

    D3D12_COMPUTE_PIPELINE_STATE_DESC pd = {}; pd.pRootSignature = rs; pd.CS.pShaderBytecode = cso.data(); pd.CS.BytecodeLength = cso.size();
    ID3D12PipelineState* pso = nullptr; hr = dev->CreateComputePipelineState(&pd, IID_PPV_ARGS(&pso));
    if (FAILED(hr)) { printf("pso fail 0x%08x\n", (unsigned)hr); return 1; }

    D3D12_DESCRIPTOR_HEAP_DESC hd = {}; hd.NumDescriptors = 3; hd.Type = D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV; hd.Flags = D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE;
    ID3D12DescriptorHeap* heap = nullptr; dev->CreateDescriptorHeap(&hd, IID_PPV_ARGS(&heap));
    UINT inc = dev->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV);

    D3D12_RESOURCE_DESC bdesc = {}; bdesc.Dimension = D3D12_RESOURCE_DIMENSION_BUFFER; bdesc.Width = BYTES; bdesc.Height = 1; bdesc.DepthOrArraySize = 1; bdesc.MipLevels = 1; bdesc.SampleDesc.Count = 1; bdesc.Layout = D3D12_TEXTURE_LAYOUT_ROW_MAJOR; bdesc.Flags = D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS;
    D3D12_HEAP_PROPERTIES hpdef = {}; hpdef.Type = D3D12_HEAP_TYPE_DEFAULT;
    ID3D12Resource *A = nullptr, *B = nullptr, *C = nullptr;
    dev->CreateCommittedResource(&hpdef, D3D12_HEAP_FLAG_NONE, &bdesc, D3D12_RESOURCE_STATE_COMMON, nullptr, IID_PPV_ARGS(&A));
    dev->CreateCommittedResource(&hpdef, D3D12_HEAP_FLAG_NONE, &bdesc, D3D12_RESOURCE_STATE_COMMON, nullptr, IID_PPV_ARGS(&B));
    dev->CreateCommittedResource(&hpdef, D3D12_HEAP_FLAG_NONE, &bdesc, D3D12_RESOURCE_STATE_COMMON, nullptr, IID_PPV_ARGS(&C));

    D3D12_HEAP_PROPERTIES hpup = {}; hpup.Type = D3D12_HEAP_TYPE_UPLOAD;
    D3D12_RESOURCE_DESC udesc = bdesc; udesc.Flags = D3D12_RESOURCE_FLAG_NONE;
    ID3D12Resource *upA = nullptr, *upB = nullptr;
    dev->CreateCommittedResource(&hpup, D3D12_HEAP_FLAG_NONE, &udesc, D3D12_RESOURCE_STATE_GENERIC_READ, nullptr, IID_PPV_ARGS(&upA));
    dev->CreateCommittedResource(&hpup, D3D12_HEAP_FLAG_NONE, &udesc, D3D12_RESOURCE_STATE_GENERIC_READ, nullptr, IID_PPV_ARGS(&upB));
    void* p = nullptr; upA->Map(0, nullptr, &p); { float* f = (float*)p; for (UINT i = 0; i < N; i++) f[i] = 1.0f; } upA->Unmap(0, nullptr);
    upB->Map(0, nullptr, &p); { float* f = (float*)p; for (UINT i = 0; i < N; i++) f[i] = 2.0f; } upB->Unmap(0, nullptr);

    D3D12_HEAP_PROPERTIES hprb = {}; hprb.Type = D3D12_HEAP_TYPE_READBACK;
    D3D12_RESOURCE_DESC rdesc = bdesc; rdesc.Flags = D3D12_RESOURCE_FLAG_NONE;
    ID3D12Resource* rb = nullptr; dev->CreateCommittedResource(&hprb, D3D12_HEAP_FLAG_NONE, &rdesc, D3D12_RESOURCE_STATE_COPY_DEST, nullptr, IID_PPV_ARGS(&rb));

    D3D12_UNORDERED_ACCESS_VIEW_DESC uav = {}; uav.Format = DXGI_FORMAT_UNKNOWN; uav.ViewDimension = D3D12_UAV_DIMENSION_BUFFER; uav.Buffer.NumElements = N; uav.Buffer.StructureByteStride = 4;
    D3D12_CPU_DESCRIPTOR_HANDLE h0 = heap->GetCPUDescriptorHandleForHeapStart();
    dev->CreateUnorderedAccessView(A, nullptr, &uav, h0);
    D3D12_CPU_DESCRIPTOR_HANDLE h1 = h0; h1.ptr += inc; dev->CreateUnorderedAccessView(B, nullptr, &uav, h1);
    D3D12_CPU_DESCRIPTOR_HANDLE h2 = h0; h2.ptr += inc * 2; dev->CreateUnorderedAccessView(C, nullptr, &uav, h2);

    ID3D12CommandAllocator* alloc = nullptr; dev->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT, IID_PPV_ARGS(&alloc));
    ID3D12GraphicsCommandList* cmd = nullptr; dev->CreateCommandList(0, D3D12_COMMAND_LIST_TYPE_DIRECT, alloc, nullptr, IID_PPV_ARGS(&cmd));
    cmd->CopyBufferRegion(A, 0, upA, 0, BYTES); cmd->CopyBufferRegion(B, 0, upB, 0, BYTES);
    D3D12_RESOURCE_BARRIER bar = {}; bar.Type = D3D12_RESOURCE_BARRIER_TYPE_TRANSITION; bar.Transition.pResource = A; bar.Transition.StateBefore = D3D12_RESOURCE_STATE_COPY_DEST; bar.Transition.StateAfter = D3D12_RESOURCE_STATE_UNORDERED_ACCESS; bar.Transition.Subresource = D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;
    bar.Transition.pResource = A; cmd->ResourceBarrier(1, &bar);
    bar.Transition.pResource = B; cmd->ResourceBarrier(1, &bar);
    bar.Transition.pResource = C; bar.Transition.StateBefore = D3D12_RESOURCE_STATE_COMMON; cmd->ResourceBarrier(1, &bar);
    cmd->SetDescriptorHeaps(1, &heap); cmd->SetComputeRootSignature(rs); cmd->SetComputeRootDescriptorTable(0, heap->GetGPUDescriptorHandleForHeapStart()); cmd->SetPipelineState(pso);
    cmd->Dispatch((N + 63) / 64, 1, 1);
    bar.Transition.pResource = C; bar.Transition.StateBefore = D3D12_RESOURCE_STATE_UNORDERED_ACCESS; bar.Transition.StateAfter = D3D12_RESOURCE_STATE_COPY_SOURCE; cmd->ResourceBarrier(1, &bar);
    cmd->CopyBufferRegion(rb, 0, C, 0, BYTES);
    cmd->Close();
    ID3D12Fence* fence = nullptr; dev->CreateFence(0, D3D12_FENCE_FLAG_NONE, IID_PPV_ARGS(&fence));
    LARGE_INTEGER fr, t0, t1; QueryPerformanceFrequency(&fr);
    QueryPerformanceCounter(&t0);
    ID3D12CommandList* cls[] = { cmd }; queue->ExecuteCommandLists(1, cls);
    espera(queue, fence, 1);
    QueryPerformanceCounter(&t1);
    float* rc = nullptr; rb->Map(0, nullptr, (void**)&rc);
    int ok = 1; for (UINT i = 0; i < N; i++) if (rc[i] != 3.0f) { ok = 0; break; }
    double ms = (double)(t1.QuadPart - t0.QuadPart) * 1000.0 / (double)fr.QuadPart;
    D3D12_FEATURE_DATA_D3D12_OPTIONS opts = {};
    printf("D3D12 compute add N=%u: %.3f ms, %.1f GB/s, correcto=%d\n", N, ms, (3.0 * BYTES) / (ms / 1000.0) / 1e9, ok);
    return ok ? 0 : 2;
}
'''


DXC = os.environ.get('GENESIS_DXC') or shutil.which('dxc') or ''
GXX = gxx_path()

def genera_dx12_de_fuente(texto, desc=None):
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
    return HLSL.replace("@OP@", op), HOST.replace("@N@", str(n))

def main(argv):
    if len(argv) < 2:
        print("uso: gen_dx12.py prog.gen"); return 2
    texto = open(argv[1], encoding="utf-8").read()
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
        import gpu_desc
        desc = gpu_desc.desc_de_archivo(argv[1])
    except Exception:
        desc = None
    hl, ho = genera_dx12_de_fuente(texto, desc)
    d = tempfile.mkdtemp(prefix="genesis_dx12_")
    hf = os.path.join(d, "k.hlsl"); cso = os.path.join(d, "k.cso"); cf = os.path.join(d, "host.cpp"); exe = os.path.join(d, "dx12.exe")
    open(hf, "w", encoding="utf-8").write(hl); open(cf, "w", encoding="utf-8").write(ho)
    r = subprocess.run([DXC, "-T", "cs_6_0", "-E", "main", hf, "-Fo", cso], capture_output=True, text=True)
    if r.returncode != 0:
        sys.stderr.write((r.stdout or r.stderr or "")[-400:]); return 1
    env = entorno_con(GXX)
    r = subprocess.run([GXX, "-O2", cf, "-o", exe, "-ld3d12", "-ldxgi"], capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    if r.returncode != 0:
        sys.stderr.write((r.stderr or "")[-600:]); return 1
    return subprocess.run([exe, cso]).returncode

if __name__ == "__main__":
    sys.exit(main(sys.argv))
