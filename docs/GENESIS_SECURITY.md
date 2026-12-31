# GENESIS_SECURITY v0.1

Seguridad, fiabilidad y verificacion de GENESIS. Autor: Xoxete · 20/12/2026.

> **Aviso de estado real:** consulta `docs/ESTADO_REAL.md` para las cifras y
limites medidos. Ya existen tipos, limites de arrays, aritmetica segura,
verificador de IR, ownership/COPY-MOVE de closures y agregados, y prestamos
`&T`/`&mut T` con NLL y retorno de referencia con origen verificado (incluidas
funciones genericas monomorfizadas). NO hay lifetimes nominales, borrow checker
basado en CFG completo, RAII/destructores generales ni `unsafe` general; las
garantias de ownership son reglas especificas con pruebas, no equivalencia
completa con Rust. `Option<T>`, `Result<T, E>` y `?` existen.

## En el lenguaje
```
- Tipado estatico con inferencia local (nada de dynamic por defecto)
- Sin null: Option<T> · errores con Result<T, E> y ?
- Verificacion de prestamos: sin data races ni use-after-free en codigo seguro
- unsafe { } explicito, auditable y con motivo documentado
- Sin conversiones implicitas entre tipos numericos
- Arreglos con limite comprobado (o con `raw` bajo unsafe)
```

## En el compilador y la IR
```
- Cada pase con tests de ida y vuelta
- Fuzzing del parser (entradas aleatorias)
- Property-based testing de transformaciones
- Sanitizers en el codigo nativo generado (asan/ubsan en debug)
- Reproducibilidad: misma entrada -> mismo binario (salvo timestamps)
```

## En el autopilot (codigo generado por IA)
```
- Sandbox de ejecucion
- Reversion de cambios si rompe tests
- No toca el sistema, ni I:\CEREBRO, ni instalaciones existentes
- Acciones destructivas: aprobacion humana
- Dependencias auditadas antes de usar
```

## En el laboratorio
- Ninguna prueba ofensiva fuera de los sistemas propios o con autorizacion escrita.
- Secretos NUNCA en el codigo: variables de entorno o gestor.
- Backups verificados antes de cambios.

## Lo que NO se promete
Cero errores. Se promete reducirlos, detectarlos antes y evitar que lleguen a produccion.

## Plan de pruebas de seguridad
1. Fuzz del parser 24 h (sin panics).
2. Conjunto de programas maliciosos como entrada (no ejecutables): debe rechazarlos o ejecutarlos en sandbox.
3. Revisar todo unsafe del codigo propio.
