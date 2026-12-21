# GENESIS

El lenguaje de programación **AI-native** de KUKIA: un mismo lenguaje para CPU, GPU, Tensor Cores y RT Cores, con una doble interfaz (texto + AST) pensada para que humanos e inteligencias artificiales escriban programas verificables.

Hecho por **Xoxete** para **Kuki (LordKukone)**.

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
| Backend C (gcc) | 17/17 tests |
| Backend LLVM (clang) | 17/17 tests |
| Compilación | ~15.700 líneas/s |
| Bucle 50M (-O3 -march=native) | 9 ms (Rust: 8 ms) |
| Tensor Cores (wmma 1024²) | 11.282 GFLOPS (7,3× sobre CUDA clásico) |
| CUDA suma de vectores | 54× sobre la CPU |
| Suma entre 4 GPUs (2 PCs) | resultado exacto |
| Binario | 31,6 KB (Rust: 121 KB) |

## Componentes

```
src/parser        lexer, parser y AST canonico
src/semantica     tipos, structs, arrays, errores
src/ir            IR de tres direcciones + optimizaciones (SSA, plegado, copias)
                  + e-graphs + superoptimizador + optimizacion estocastica
                  + bucle de IA verificada
src/compiler      backend C (gcc) y backend LLVM (clang)
src/backends      cuda (kernel generado), tensor (wmma), rt (OptiX)
tests             programas .gen con resultado esperado y runners (C y LLVM)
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

# por la via LLVM
python src/compiler/gen_llvm.py programa.gen > programa.ll
clang programa.ll -o programa.exe

# tests
python tests/correr_tests.py        # backend C
python tests/correr_tests_llvm.py   # backend LLVM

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
