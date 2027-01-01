# -*- coding: utf-8 -*-
# GENESIS - backend PhysX 5 (v0): CPU (PxDefaultCpuDispatcher, TODOS los hilos) o GPU (CUDA)
import os, subprocess, sys, tempfile

CPU = r'''#include "PxPhysicsAPI.h"
#include <cstdio>
#include <thread>
using namespace physx;
static PxDefaultAllocator gAlloc; static PxDefaultErrorCallback gErr;
int main() {
    PxFoundation* foundation = PxCreateFoundation(PX_PHYSICS_VERSION, gAlloc, gErr);
    if (!foundation) { printf("FOUNDATION FAIL\n"); return 1; }
    PxPhysics* physics = PxCreatePhysics(PX_PHYSICS_VERSION, *foundation, PxTolerancesScale(), false, NULL);
    if (!physics) { printf("PHYSICS FAIL\n"); return 1; }
    PxSceneDesc sd(physics->getTolerancesScale());
    sd.gravity = PxVec3(0.0f, -9.81f, 0.0f);
    PxDefaultCpuDispatcher* disp = PxDefaultCpuDispatcherCreate(std::thread::hardware_concurrency());
    sd.cpuDispatcher = disp;
    sd.filterShader = PxDefaultSimulationFilterShader;
    PxScene* scene = physics->createScene(sd);
    PxMaterial* mat = physics->createMaterial(0.5f, 0.5f, 0.6f);
    PxRigidDynamic* ball = PxCreateDynamic(*physics, PxTransform(PxVec3(0.0f, 10.0f, 0.0f)), PxSphereGeometry(0.5f), *mat, 1.0f);
    scene->addActor(*ball);
    float y0 = ball->getGlobalPose().p.y;
    for (int i = 0; i < 60; i++) { scene->simulate(1.0f/60.0f); scene->fetchResults(true); }
    float y1 = ball->getGlobalPose().p.y;
    printf("PhysX CPU (%u hilos): y0=%.2f -> y1=%.2f  (%s)\n", (unsigned)std::thread::hardware_concurrency(), y0, y1, (y1 < y0 ? "cae OK" : "NO cae"));
    return (y1 < y0) ? 0 : 2;
}
'''

GPU = r'''#include "PxPhysicsAPI.h"
#include "cudamanager/PxCudaContextManager.h"
#include <cstdio>
#include <thread>
using namespace physx;
static PxDefaultAllocator gAlloc; static PxDefaultErrorCallback gErr;
int main() {
    PxFoundation* foundation = PxCreateFoundation(PX_PHYSICS_VERSION, gAlloc, gErr);
    if (!foundation) { printf("FOUNDATION FAIL\n"); return 1; }
    PxCudaContextManagerDesc cd;
    PxCudaContextManager* cuda = PxCreateCudaContextManager(*foundation, cd, NULL);
    printf("cudaContextManager=%s valid=%d\n", cuda ? "OK" : "NULL", cuda ? (int)cuda->contextIsValid() : 0);
    PxPhysics* physics = PxCreatePhysics(PX_PHYSICS_VERSION, *foundation, PxTolerancesScale(), false, NULL);
    if (!physics) { printf("PHYSICS FAIL\n"); return 1; }
    PxSceneDesc sd(physics->getTolerancesScale());
    sd.gravity = PxVec3(0.0f, -9.81f, 0.0f);
    sd.cpuDispatcher = PxDefaultCpuDispatcherCreate(std::thread::hardware_concurrency());
    sd.cudaContextManager = cuda;
    sd.flags |= PxSceneFlag::eENABLE_GPU_DYNAMICS;
    sd.broadPhaseType = PxBroadPhaseType::eGPU;
    sd.filterShader = PxDefaultSimulationFilterShader;
    PxScene* scene = physics->createScene(sd);
    if (!scene) { printf("SCENE FAIL (gpu)\n"); return 2; }
    PxMaterial* mat = physics->createMaterial(0.5f, 0.5f, 0.6f);
    PxRigidDynamic* ball = PxCreateDynamic(*physics, PxTransform(PxVec3(0.0f, 10.0f, 0.0f)), PxSphereGeometry(0.5f), *mat, 1.0f);
    scene->addActor(*ball);
    float y0 = ball->getGlobalPose().p.y;
    for (int i = 0; i < 60; i++) { scene->simulate(1.0f/60.0f); scene->fetchResults(true); }
    float y1 = ball->getGlobalPose().p.y;
    printf("PhysX GPU (CUDA): y0=%.2f -> y1=%.2f (%s)\n", y0, y1, (y1 < y0 ? "cae OK" : "NO cae"));
    return (y1 < y0) ? 0 : 3;
}
'''


_SRC = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)
from gen_entorno import vcvars_path  # noqa: E402
RAIZ_P = os.environ.get('GENESIS_PHYSX_DIR', '')
INC = os.path.join(RAIZ_P, "physx", "include")
LIB = os.path.join(RAIZ_P, "physx", "lib", "bin", "win.x86_64.vc143.md", "release")
VCV = vcvars_path()
LIBS_CPU = ["PhysX_64.lib", "PhysXCommon_64.lib", "PhysXFoundation_64.lib", "PhysXExtensions_static_64.lib"]
LIBS_GPU = LIBS_CPU + ["PhysXCudaContextManager_static_64.lib", "PhysXGpu_64.lib"]

def main(argv):
    if len(argv) < 2:
        print("uso: gen_physx.py prog.gen [--gpu]"); return 2
    if not RAIZ_P or not VCV:
        print('physx: defina GENESIS_PHYSX_DIR y GENESIS_VCVARS (o instale Visual Studio)')
        return 2
    texto = open(argv[1], encoding="utf-8").read()
    es_gpu = ("--gpu" in argv) or ("physx_gpu" in texto)
    codigo = GPU if es_gpu else CPU
    d = tempfile.mkdtemp(prefix="genesis_physx_")
    cf = os.path.join(d, "demo.cpp"); exe = os.path.join(d, "physx.exe")
    open(cf, "w", encoding="utf-8").write(codigo)
    libs = LIBS_GPU if es_gpu else LIBS_CPU
    libs_abs = " ".join('"%s"' % os.path.join(LIB, l) for l in libs)
    cmd = 'cmd /c ""%s" >nul 2>&1 && cd /d %s && cl /nologo /O2 /EHsc /MD /DNDEBUG /I"%s" demo.cpp /Fe:physx.exe /link %s' % (VCV, d, INC, libs_abs)
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    if r.returncode != 0:
        sys.stderr.write(((r.stdout or "") + (r.stderr or ""))[-600:]); return 1
    env = dict(os.environ); env["PATH"] = LIB + os.pathsep + env.get("PATH", "")
    return subprocess.run([exe], env=env).returncode

if __name__ == "__main__":
    sys.exit(main(sys.argv))
