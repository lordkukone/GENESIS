# GENESIS

El lenguaje de programación **AI-native** de KUKIA: un mismo lenguaje para CPU, GPU, Tensor Cores y RT Cores, con una doble interfaz (texto + AST) pensada para que humanos e inteligencias artificiales escriban programas verificables.

## Qué es

GENESIS es un lenguaje de propósito general, de tipado estático con inferencia local, seguro por defecto y de doble representación: el texto que lees y el AST canónico JSON que las IA pueden generar sin ambigüedad.

```genesis
module demo;

struct Punto { x: i32, y: i32 }

fn suma(a: i32, b: i32) -> i32 = a + b

fn main() -> i32 {
    let p = Punto { x: 3, y: 4 };
    let v = [2, 3, 4];
    mut total = 0;
    for i in 0..10 {
        total += suma(i, 2);
    }
    if total > 20 && total < 100 {
        println("grande");
    } else if total == 20 {
        println("justo");
    }
    return total + p.x + v[0];
}
```

```genesis
gpu(cuda) { for i in 0..N { c[i] = a[i] + b[i]; } }   // kernel CUDA generado
gpu(tensor) { c = a @ b; }                            // Tensor Cores (wmma)
```

## Estado (lo medido)

| Área | Resultado |
|---|---|
| Backend C (gcc) | 46/46 tests |
| Backend LLVM (clang) | 46/46 tests (f32 y f64; estricto: 0 no soportados) |
| IR SSA + LLVM (clang) | 46/46 tests · 28 nodos phi |
| Diferencial C vs LLVM vs SSA | 46/46 programas con mismo código y salida |
| Verificador de IR | 41/41 IR válidas + 10 casos inválidos rechazados |
| Compilación | ~15.700 líneas/s |
| Bucle 50M (-O3 -march=native) | 9 ms (Rust: 8 ms) |
| Tensor Cores (wmma 1024²) | 11.282 GFLOPS (7,3× sobre CUDA clásico) |
| CUDA suma de vectores | 54× sobre la CPU |
| Suma entre 4 GPUs (2 PCs) | resultado exacto |
| Binario | 31,6 KB (Rust: 121 KB) |

Nota: las filas de rendimiento (compilación, bucle 50M, GPU, binario) son cifras
históricas del proyecto; en la fase P1 solo se re-midieron las pruebas de corrección.

## Componentes

```
src/parser        lexer, parser y AST canonico
src/semantica     tipos, structs, arrays, errores
src/ir            IR tipada de tres direcciones (gen_ir), verificador de invariantes
                  (gen_verificador), CFG y dominancia (gen_cfg), SSA con phi (gen_ssa)
                  + optimizaciones (plegado, copias), e-graphs, superoptimizador,
                  optimizacion estocastica y bucle de IA verificada
src/compiler      backend C (gcc) y backend LLVM (clang, f32/f64 y phi)
src/backends      cuda (kernel generado), tensor (wmma), rt (OptiX)
tests             programas .gen con resultado esperado; runners C, LLVM, SSA+LLVM,
                  verificador y diferencial C vs LLVM vs SSA
docs              20 documentos de diseño
dataset           ejemplos para entrenar una LoRA del lenguaje
benchmarks        medidas reproducibles
```

## Requisitos

- Python 3.10+ para el compilador (sin dependencias externas).
- GCC o Clang para el código nativo.
- NVIDIA CUDA Toolkit para la GPU (opcional).
- OptiX SDK para RT Cores (opcional).

## Uso

```bash
# compilar y ejecutar un programa
python src/compiler/gen_c.py programa.gen --run

# por la via LLVM (verifica la IR; --ssa pasa por CFG + SSA con phi)
python src/compiler/gen_llvm.py programa.gen > programa.ll
python src/compiler/gen_llvm.py programa.gen --ssa > programa.ll
clang programa.ll -o programa.exe

# verificar la IR de un fichero .ll/.ir
python src/ir/gen_verificador.py programa.ll --ssa

# tests
python tests/correr_tests.py        # backend C
python tests/correr_tests_llvm.py   # backend LLVM
python tests/correr_tests_ssa.py    # SSA con phi + LLVM
python tests/correr_verificador.py  # invariantes de la IR
python tests/correr_diferencial.py  # C vs LLVM vs SSA: mismo resultado y salida

# kernel CUDA desde GENESIS
python src/backends/cuda/gen_cuda.py programa.gen > kernel.cu
nvcc kernel.cu -o kernel.exe -arch=sm_120
```

## Filosofía

- La IA **propone**; el compilador y los tests **disponen**.
- Nada se documenta como hecho sin haberlo medido.
- Seguro por defecto: préstamos verificados, `Option`/`Result`, sin carreras de datos.
- GPU, Tensor Cores y RT Cores como parte del lenguaje, no como bibliotecas aparte.

## Licencia

Por decidir (documento de licencias en `docs/GENESIS_DEPENDENCIES_AND_LICENSES.md`).
