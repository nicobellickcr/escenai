# ADR 001 — Los modos son datos: `modo: animado | cine`

- Fecha: 2026-12-17 · Estado: aceptado

## Contexto

- Escenai ya convierte el look de cada creador en datos: `series/estilo.yaml` → `tools/estilo.py` (fondos, paleta, fuentes, subtítulos) → variables CSS.
- Queremos un segundo lenguaje visual, **cine**: B-roll real o fotorrealista, una cámara 3D continua, etiquetas numeradas, contadores y final en loop. No es solo otra paleta: cambia la estructura de la escena (capa de video, cámara 3D), los límites del guion (VOZ ≤ 16 palabras, `TOMA:`, `LOOP:`), los subtítulos (grupos más cortos) y el control de calidad (movimiento del gancho, costura del loop, menos aire muerto).
- `tools/actualizar.py` define rutas del creador (`USER_PATHS`: `series/`, `scripts/`, `videos/`, `output/`, `config.yaml`, `.env`). En un conflicto gana la versión del creador; en el resto gana el motor.
- Los creadores que ya tienen su serie no deben notar ningún cambio si no activan cine.

## Decisión

- **Cine es un modo del sistema de estilo existente**, no un sistema paralelo. Campo nuevo `modo: animado | cine` en `series/estilo.yaml` (`Estilo.modo`, por defecto `animado`), con anulación opcional `modo:` en el front matter del guion. Orden: guion → `estilo.yaml` → `animado`.
- **`tools/modos.py` es el único registro**, puro y sin E/S: un `ModoSpec` por modo (plantilla, guía, límite de palabras por VOZ, límites de subtítulos, tipos de `TOMA`, final en loop, chequeos del QA, aire muerto). Los valores de `animado` son exactamente las constantes de hoy. El parser, los subtítulos, el QA, `/make-video` y el crítico leen el registro; ninguno codifica un look a mano.
- **La paleta de cine es la del creador.** `estilo.css()` emite alias `--cn-*` solo en modo cine (`--cn-calido` = `acento`, `--cn-frio` = `acento_2`, etc.). El fondo nuevo `noche` es la recomendación, no una obligación.
- **Lo que todo creador debe recibir vive en rutas del motor:** la plantilla en `templates/cine/`, las guías en `docs/cine.md` y `docs/ganchos.md`. Los cambios en `series/` y `config.yaml` son solo plantillas de inicio para creadores nuevos; ningún comportamiento del motor depende de ellos (sin `modo` = animado; sin sección `broll:` = valores por defecto en código, con la generación paga apagada).
- **B-roll es un puerto** (`tools/broll.py`) con fuentes de stock (Pixabay, Pexels), clips locales y generación (Runway, paga). Cada toma paga necesita el sí del creador y queda bajo topes que en el código son 0 por defecto.

## Consecuencias

- **Bueno:**
  - Un tercer modo es un `ModoSpec`, una guía y una plantilla, sin tocar el motor.
  - Los creadores que no activan cine quedan byte a byte iguales; lo garantizan pruebas golden (CSS de cada fondo, `script.json` de la plantilla, HTML de subtítulos, chequeos del QA).
  - Las correcciones a la plantilla y a las guías llegan a todos con `/actualizar`.
- **Costo:** dos guías de diseño que mantener (`series/design.md` para animado, `templates/cine/README.md` para cine). El crítico debe leer la guía del modo del guion, no una ruta fija.
- **Riesgo:** el B-roll puede caer en "stock genérico". La regla 4 de `CLAUDE.md` sigue: cada toma muestra lo que dice la línea, y el crítico lo revisa (chequeo 11).

## Alternativas rechazadas

- **Un sistema de estilos paralelo junto a `estilo.yaml`** (un campo independiente con su propio registro de paletas): dos fuentes de verdad para el look, y los creadores tendrían que configurar su marca dos veces.
- **Poner la plantilla o la guía de ganchos dentro de `videos/` o `series/`:** son rutas del creador según `USER_PATHS` de `tools/actualizar.py`. Si un creador las toca, su versión gana en cada conflicto y nunca vuelve a recibir correcciones del motor.
- **Codificar una paleta fija de cine** en vez de usar los colores del creador: todos los videos en cine se verían iguales, perderían la marca de cada creador y caerían en contenido de plantilla que las plataformas castigan.
