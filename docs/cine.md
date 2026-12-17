# Modo cine: historias con tomas reales, cámara 3D y final en loop

Escenai tiene dos modos. Los dos usan tu voz, tu estilo (`series/estilo.yaml`) y las reglas de `docs/ganchos.md`.

| | `modo: animado` (por defecto) | `modo: cine` |
|---|---|---|
| Qué es | Escenas animadas sobre tu fondo: diagramas, metáforas, datos que se construyen | Una historia cinematográfica: B-roll real o fotorrealista, objetos 3D con una cámara que viaja, etiquetas numeradas, contadores, final en loop |
| Ritmo | Un cambio visual cada 2–4 s | Un cambio visual cada 1–2 s, escenas cortas (2–5 s) |
| Voz por escena | Máximo 20 palabras | Máximo 16 palabras |
| Sirve para | Explicar ideas, procesos, conceptos abstractos; cuando no hay nada real que filmar | Temas que pasan en el mundo real (una tienda, una cocina, un gimnasio, un celular, una fábrica); cuando quieres que la gente se detenga con una toma que parece película |

Si no haces nada, sigues en `animado` y todo funciona exactamente igual que antes.

## Cómo activarlo

- **Para toda la serie:** en `series/estilo.yaml` agrega `modo: cine`.
- **Para un solo guion:** en el front matter del guion agrega `modo: cine`. El guion manda sobre `estilo.yaml`.
- **Fondo recomendado:** `fondo: noche` (azul noche profundo). Es un punto de partida: cualquier fondo funciona, y **tus colores siempre ganan**. Los acentos del modo cine salen de tu paleta: `--cn-calido` es tu `acento` (lo humano, el punto clave) y `--cn-frio` es tu `acento_2` (lo técnico, los datos).
- **La forma fácil:** escribe `/mi-estilo` y di que quieres modo cine. Claude lo escribe por ti y te muestra una muestra antes de gastar voz.

El orden es: front matter del guion → `series/estilo.yaml` → `animado`.

## Reglas del guion en cine

- **VOZ:** máximo 16 palabras por escena. Escenas cortas (2–5 s). El total de palabras sigue saliendo de tu formato en `series/serie.yaml`.
- **TOMA:** en cada escena, qué tipo de plano es:
  - `broll`: toma real o fotorrealista de la acción o el lugar (una mano en un celular, una cocina, una bodega);
  - `3d`: un objeto estilizado con un movimiento de cámara continuo (acercarse, girar, vista explotada, alejarse);
  - `anim`: gráficos limpios en 2D: cajas de vidrio, contadores, checklists;
  - `personaje`: tu personaje guía en escena (opcional, ver abajo);
  - `mix`: B-roll o 3D con una capa animada encima.
- **LOOP:** en la última escena, escribe `LOOP:` y cómo empalma con la escena 1. Sin `LOOP:` el chequeo te avisa.
- Cada toma muestra **exactamente** lo que dice la línea. Una toma que solo da "ambiente" se corta.

`/guion` ya escribe así cuando tu serie o tu guion están en cine. El formato completo está comentado en `scripts/_TEMPLATE.md`.

## B-roll (tomas reales)

Claude busca, te muestra una hoja de contactos, elige la toma que muestra la línea, la recorta a 9:16 y le aplica la corrección de color del modo cine. Cada clip queda registrado con su fuente y su licencia en `videos/EP/broll_log.jsonl`.

- **Stock gratis (recomendado): Pixabay.** Crea una cuenta gratis en pixabay.com, copia tu API key y pégala en tu archivo `.env` como `PIXABAY_API_KEY=…`. **Nunca la pegues en el chat ni en el Discord.**
- **Pexels (opcional):** también funciona con `PEXELS_API_KEY` en `.env`. Ojo: las claves nuevas de Pexels pueden estar pausadas; si no te dan una, usa Pixabay.
- **Tus propios clips:** guarda tus videos en `assets/footage/` (git la ignora, así que tus archivos nunca se suben ni se tocan al actualizar) o en otra carpeta, y pídele a Claude que los use (`--source local`, o `--folder <tu carpeta>`). Es lo más auténtico: tu tienda, tu cocina, tus manos.
- **Generado con IA (Runway): pago y APAGADO por defecto.** Para encenderlo:
  1. pon `RUNWAY_API_KEY` en `.env`;
  2. pon tus topes en `config.yaml`, sección `broll:` (`monthly_cap_usd` y `episode_cap_usd`; en 0 = apagado);
  3. aun así, **cada toma pagada necesita tu sí**, y Claude te dice el costo antes.

  Revisa los precios actuales en la página de Runway.
- **Sin ninguna clave:** no pasa nada. Claude hace esas escenas como `3d` o `anim` y lo anota en `notes.md`.

## Imágenes fotorrealistas gratis con Z-Image-Turbo

Z-Image-Turbo es un modelo abierto (licencia Apache-2.0) que hace imágenes fotorrealistas. Sirve para una toma fija que no encuentras en stock; Claude luego le da movimiento de cámara. Es opcional y no viene instalado: lo instalas tú si lo quieres.

- **Opción A, en la nube (más fácil):** el Space de Hugging Face `Tongyi-MAI/Z-Image-Turbo` (ZeroGPU), usando la librería de Python `gradio_client`. Sin cuenta te da unas 3 imágenes; con un `HF_TOKEN` gratis de huggingface.co en tu `.env`, la cuota sube.
- **Opción B, en tu Mac con Apple Silicon:** con `mflux`:
  ```
  mflux-generate-z-image-turbo --model mflux-community/z-image-turbo-mflux-bf16 --low-ram
  ```
  En un M1 de 16 GB tarda unos 8 minutos por imagen de 576×1024.
- **Truco para apps y pantallas:** genera un celular con la **pantalla en blanco** y arma la interfaz de la app en HTML encima. El texto queda nítido, con tus colores y tus fuentes, y no depende de que la IA escriba bien.

## Etiqueta de IA

Instagram exige activar la etiqueta de **información de IA** cuando publicas imágenes o video fotorrealistas hechos con IA (Runway, Z-Image-Turbo). Actívala al publicar. `/make-video` te lo recuerda en `post.md`, en la sección `## Etiqueta de IA`. Las reglas cambian: revisa las reglas actuales de cada plataforma donde publiques.

## Personaje guía (opcional)

Muchas series tienen un personaje que acompaña al espectador. En cine aparece **solo en los puntos de giro** (la pregunta, el fallo, la revelación, tu línea, el CTA), nunca en todas las escenas.

- Trae el tuyo: un SVG o PNG con fondo transparente. La plantilla tiene un espacio vacío (`.cn-guia`) con luz de borde y sombra de contacto para que se vea parado en la escena, no flotando.
- ¿No tienes personaje? Borra ese espacio. El modo cine funciona igual sin él.
- Nunca uses un personaje de otro creador o de una marca que no es tuya.

## Qué es tuyo y qué es del motor

`/actualizar` trae mejoras sin tocar lo tuyo. Si algo choca, en tus carpetas gana tu versión.

| Tuyo (tú lo editas; tu versión gana) | Del motor (llega con cada `/actualizar`) |
|---|---|
| `series/` (incluye `estilo.yaml` con tu `modo`) | `templates/cine/`: la plantilla del modo cine (no la edites: se reemplaza al actualizar) |
| `scripts/`, `videos/`, `output/` | `docs/cine.md` (esta guía) y `docs/ganchos.md` |
| `config.yaml` (tus topes de B-roll), `.env` (tus claves) | `tools/` (`modos`, `broll`, `estilo`…), skills y el crítico |

¿Quieres cambiar algo del look en un episodio? Se cambia en `videos/EP/`, que es tuyo. ¿Quieres cambiarlo para siempre? Dilo y Claude te propone una línea para `series/LEARNINGS.md`.
