# Propuesta Linguist para GENESIS (`.gen`)

Estado: propuesta local preparada el 2027-01-01. No se ha abierto PR en
`github/linguist` ni se ha publicado un language_id; Linguist lo asigna al
aceptar la propuesta.

## Alta propuesta para `lib/linguist/languages.yml`

```yaml
Genesis:
  type: programming
  color: "#6A5ACD"
  extensions:
  - ".gen"
  tm_scope: source.genesis
  ace_mode: text
```

## Muestra mínima para `samples/Genesis/`

```genesis
module demo;

fn suma(a: i32, b: i32) -> i32 {
    return a + b;
}

fn main() -> i32 {
    return suma(2, 3);
}
```

## Atributos del repositorio

`.gitattributes` declara `*.gen linguist-language=Genesis
linguist-detectable=true` y mantiene `src/**` como Python histórico de Stage0.
El repositorio externo de Linguist requiere la entrada anterior, muestras `.gen`
y la comprobación de sus tests; esta propuesta no afirma que GitHub ya detecte
el lenguaje con ese nombre.
