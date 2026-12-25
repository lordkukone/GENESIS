# GENESIS_LANGUAGE_SPEC v0.1

Lenguaje universal, de tipado estático con inferencia, seguro por defecto y de doble interfaz (texto + AST).
Autor: Xoxete · 20/12/2026 · Estado: propuesta, pendiente de aprobación de Kuki.

> **Aviso de estado real:** este documento es una propuesta de diseño, no una lista
de características implementadas. Hoy no existen referencias, préstamos ni lifetimes completos
(solo reglas mínimas de ownership y asignación indexada mutable), `async`/`await`,
tensores ni inferencia global. `Option<T>`, `Result<T, E>` y `?`
ya existen; los enums generales definidos por el usuario (unitarios, de tupla y
de struct), las tuplas y el `match` exhaustivo con patrones anidados de structs,
tuplas y variantes con `..` también están implementados en el subconjunto actual. Lo implementado y lo que falta está en `docs/ESTADO_REAL.md`.

## Principios
1. Menos código para lo mismo, sin perder control.
2. Seguro por defecto, crudo cuando se pide (con `unsafe`).
3. Todo expresable en texto Y en AST estructurado (las IA generan AST sin ambigüedad).
4. Alto nivel para apps, bajo nivel para kernels y drivers.
5. Heterogéneo: CPU, CUDA, Tensor Cores y RT Cores son destinos del MISMO lenguaje.

## Sintaxis (resumen)
```genesis
module escena

use math::vec3

// tipos
struct Material {
    color: vec3 = vec3(1, 1, 1),
    bruto: f32 = 0.5,
}

trait Renderizable {
    fn render(self, cam: &Camera) -> Image
}

enum Luz {
    Sol { intensidad: f32 },
    Punto { pos: vec3, radio: f32 },
}

// funciones con inferencia local
fn suma(a: i32, b: i32) -> i32 = a + b

fn main() {
    mut total = 0
    for i in 0..10 {
        total += suma(i, 2)
    }
    println("total = {total}")
}

// tensores y GPU en el mismo lenguaje
fn matmul_gpu(a: tensor<f16>[1024, 1024], b: tensor<f16>[1024, 1024]) -> tensor<f16>[1024, 1024] {
    gpu(tensor) { return a @ b }   // el compilador decide tensor cores
}

// ray tracing anotado
fn primera_hit(escena: &Scene, rayo: Ray) -> Option<Hit> {
    rt { escena.trace(rayo) }
}

// asincronía
fn cargar(n: i32) -> async Result<Data, Error> {
    let d = await red::get("http://...").catch(e => return Err(e))
    Ok(d.parse())
}
```

## Sistema de tipos
- Primitivos: `bool`, `i8..i128`, `u8..u128`, `f16`, `bf16`, `f32`, `f64`, `char`, `str`.
- Compuestos: `struct`, `enum` (con datos), `tuple`, arrays `[T; N]` de longitud fija y `[T]` de longitud abierta en firmas, `slice &[T]`, `tensor<T>[dim...]`.
- Genéricos con restricciones: `fn max<T: Ord>(a: T, b: T) -> T`.
- Traits/interfaces con implementaciones explícitas (`impl Trait for Tipo`).
- Inferencia LOCAL (dentro de una función); las firmas siempre se escriben.
- Sin `null`: `Option<T>`. Errores: `Result<T, E>` con `?`.
- Sin conversiones implícitas entre tipos numéricos.

## Memoria
- Valores por defecto (move semantics), referencias `&` / `&mut`.
- Verificación de préstamos estática (estilo Rust pero con errores más simples).
- `box` para heap, `arena` explícita para lotes.
- `unsafe { }` para punteros crudos, FFI y kernels.

## Concurrencia
- `async`/`await` con runtime propio.
- `spawn` para tareas independientes (se reparten entre nodos por la red).
- Canales tipados: `canal<T>(capacidad)`.
- Sin data races: el compilador lo comprueba.

## GPU y unidades
Anotaciones de destino en el MISMO lenguaje:
- `gpu(cuda) { }` .. paralelismo general
- `gpu(tensor) { }` .. operaciones matriciales (mma)
- `rt { }` ........... geometría, BVH, intersecciones
- `cpu { }` .......... forzar CPU
El compilador y el planificador heterogéneo eligen la unidad según capacidades del hardware real.

## Doble interfaz
Todo programa tiene dos representaciones equivalentes:
1. Texto (arriba).
2. AST canónico en JSON: cada nodo con `kind`, `span`, `hijos` y `attrs`.

```json
{
  "kind": "fn",
  "name": "suma",
  "params": [{"kind": "param", "name": "a", "type": "i32"}, {"kind": "param", "name": "b", "type": "i32"}],
  "ret": "i32",
  "body": {"kind": "binop", "op": "+", "l": {"kind": "id", "name": "a"}, "r": {"kind": "id", "name": "b"}}
}
```
Regla: `parse(print(ast)) == ast` (round-trip exacto). Así las IA modifican programas sin ambigüedad.

## Efectos (opt-in)
Se puede anotar efectos en funciones (`async`, `io`, `gpu`, `unsafe`) para análisis estático y para el autopilot.

## Metas de rendimiento (a demostrar, no prometidas)
- Compilación incremental.
- Cero coste para abstracciones (monomorficación donde compense).
- Kernels GPU generados desde el mismo código.

## Lo que NO promete
- Que los RT Cores aceleren código general (solo operaciones geométricas compatibles).
- Cero errores: el objetivo es detectarlos antes.

## Pendiente de decidir (para Kuki)
- Indentación significativa o llaves obligatorias.
- Nombre de la extensión: `.gen`.
