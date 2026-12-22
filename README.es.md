# Escenai

**Entra un guion, sale un video animado explicativo, con tu propia voz.** *(escena + AI)* · [English](README.md)

Escenai es un kit gratis y de código abierto para [Claude Code](https://claude.com/claude-code) que convierte un guion escrito en un video vertical (9:16) animado, narrado con **tu voz clonada** (ElevenLabs) y renderizado con [HyperFrames](https://github.com/heygen-com/hyperframes) (HTML → video). Pensado primero para español (LATAM); funciona en cualquier idioma que hable ElevenLabs.

## En 30 segundos

Tú escribes el guion. Claude Code hace de productor: revisa el guion, lo narra con tu voz, planea una idea visual por línea, construye escenas animadas, pone subtítulos y efectos de sonido, un crítico independiente revisa los cuadros, renderiza, masteriza el audio a −14 LUFS y pasa un control de calidad. Tú apruebas dos veces: la voz y el video final.

```
scripts/NNN-slug.md → /make-video → apruebas la voz → escenas + subtítulos + SFX → crítico → render + QA
→ output/NNN-slug/final_v1.mp4 (1080×1920) + post.md → lo subes
```

## Requisitos

- Un Mac, o un PC con Windows 10/11 (beta)
- La **app de escritorio de Claude** con un plan de pago (Pro o superior): Escenai corre en la pestaña **Code**
- Una cuenta de [ElevenLabs](https://elevenlabs.io) con **tu voz clonada** (Instant Voice Clone, ~2 min de audio limpio) y una API key con permiso de Text to Speech

No necesitas saber programar ni abrir VS Code. Claude instala todo lo demás contigo.

## Instalación (≈ 15 minutos)

1. **Descarga Escenai:** en esta página, botón verde **Code → Download ZIP**. Descomprime el ZIP y mueve la carpeta a **Documentos**.
2. **Ábrela en Claude:** app de escritorio de Claude → pestaña **Code** → debajo del cuadro de texto elige **Local** → **Open folder…** → la carpeta de Escenai que tiene **`CLAUDE.md` y `README.md` adentro**. En Windows, "Extraer todo" crea una carpeta dentro de otra (`escenai-master\escenai-master`): abre la de adentro. Escribe `/` y revisa que aparezca `/empezar`.
3. **Escribe `/empezar`** y sigue a Claude. Te lleva en 5 pasos, en español: instalar → tu serie (tema, lo que ofreces, tu CTA) → tu estilo → tu primer guion → tu primer video. Si cierras Claude a la mitad, la próxima vez sigue donde quedaste. Revisa qué te falta (Python, Node, ffmpeg…) y lo instala contigo, paso por paso. En Mac, Homebrew te pide la contraseña (ese paso lo haces tú); en Windows, aceptas los avisos de "¿Permitir cambios?" y reabres la app de Claude cuando te lo diga.
4. **Tus claves de ElevenLabs** van en el archivo `.env` que Claude te abre. **Nunca las pegues en el chat ni en el Discord.**
5. Al final Claude hace un **video de prueba** de 30 segundos con tu voz.

¿Sabes usar git? También puedes `git clone https://github.com/nicobellickcr/escenai.git` y abrir esa carpeta.

**Mantente al día:** escribe `/actualizar`. Trae las mejoras nuevas sin tocar tu serie, tus guiones ni tus videos.

## Tu tema, tu negocio

Escenai sirve para cualquier tema: ventas, fitness, finanzas, cocina, tu SaaS, tu comunidad. Escribe **`/mi-serie`** y Claude arma contigo tu serie: de qué hablas, a quién, qué vendes, qué quieres que haga la gente al final (tu CTA) y cuánto dura cada video (30 s a 2,5 min). Luego **`/guion`** escribe cada episodio contigo, dentro de Claude. Ejemplos en `series/ejemplos/`.

## Tu estilo, no el de nadie más

Cada creador tiene su look: escribe **`/mi-estilo`** y Claude te pregunta qué enseñas y qué sensación quieres, y arma tu fondo, colores, fuentes y subtítulos. Ves una muestra antes de gastar voz. Todo queda en un solo archivo: `series/estilo.yaml`.

8 fondos para empezar (pizarra, tablero blanco, cuaderno, papel, minimal, espacio, neón, cuadrícula), 13 fuentes libres, y tus propios colores de marca:

![Fondos de Escenai](docs/estilos.png)

## Modo cine (nuevo)

¿Quieres que tu video se sienta como una película corta? Activa **`modo: cine`** (para toda la serie en `series/estilo.yaml`, o en el front matter de un guion; `/mi-estilo` lo hace por ti): B-roll real o fotorrealista con su licencia registrada, objetos 3D con una cámara que viaja, etiquetas numeradas, contadores y final en loop, todo con **tus** colores. Stock gratis con una clave de Pixabay; el video pago con IA queda apagado hasta que pongas topes y digas sí a cada toma. Guía: [docs/cine.md](docs/cine.md). Reglas de ganchos e historia para los dos modos: [docs/ganchos.md](docs/ganchos.md).

## Tú en cámara (nuevo)

Grábate con el celular y entrega el video: elige las tomas comparándolas con tu guion, corta al cuadro exacto, limpia tu voz, empareja el color sin cambiar **tu** tono de piel, pone gráficos **detrás** de ti y arma los subtítulos con los tiempos reales de tu voz. También filma una página web o tu app cuadro por cuadro, nítida al acercarse. El video y el audio se procesan en tu computador; Claude lee lo que dijiste y mira cuadros sueltos para revisarlo. Se instala aparte: `python tools/setup.py --camara`. Guía: [docs/camara.md](docs/camara.md).

## Cómo sale un episodio

1. **Escribe el guion** con el formato de `scripts/_TEMPLATE.md` (ejemplo completo: `scripts/001-que-es-un-llm.md`). Lo más fácil: un proyecto en claude.ai con `series/PROJECT_INSTRUCTIONS.md` como instrucciones y `series/BIBLE.md` + `scripts/_TEMPLATE.md` como conocimiento. Un chat = un episodio.
2. Guárdalo como `scripts/NNN-slug.md` y ejecuta `/make-video scripts/NNN-slug.md`.
3. Escucha `output/NNN-slug/voice_preview.mp3` → apruébala o di qué escena corregir (solo esa escena se vuelve a cobrar).
4. Mira `final_v1.mp4` → comentarios o "aprobado". Súbelo con `post.md` (texto, hashtags, portada).

## Mapa de carpetas

| Ruta | Qué es |
|---|---|
| `CLAUDE.md` | Reglas que sigue Claude Code (roles, reglas de oro) |
| `.claude/skills/make-video/` | El pipeline `/make-video`, etapa por etapa |
| `.claude/agents/video-critic.md` | Revisor independiente de los cuadros |
| `series/` | **Tu gusto:** biblia (tono, estructura), sistema de diseño, pronunciación, aprendizajes |
| `scripts/` | Tus guiones (`_TEMPLATE.md`, prueba `000-plantilla.md`, ejemplo `001`) |
| `templates/` | Plantilla HTML del episodio (fuentes, colores, temas) y ayudas de animación (`fx.js`) |
| `tools/` | Pasos en Python tipado: revisión del guion, TTS de ElevenLabs (caché + registro + tope), subtítulos, SFX, finalizado, control de calidad |
| `longform/` | Modo experimental con video tuyo hablando a cámara (ver roadmap) |
| `config.yaml` | Maquinaria: modelo y ajustes de voz, tope de gasto, fps, volumen |
| `videos/`, `output/` | Se generan por episodio (los medios no se suben a git) |

## Dónde cambiar cada cosa

| Quieres cambiar | Edita |
|---|---|
| Fondo, colores, fuentes, subtítulos | `series/estilo.yaml` (o `/mi-estilo`) |
| Modo (animado o cine) | `series/estilo.yaml → modo` (o `modo:` en un guion) |
| Reglas de movimiento y composición | `series/design.md` |
| Una palabra que la voz pronuncia mal | `series/pronunciation.yaml` |
| Tono, estructura, temario | `series/BIBLE.md` |
| Una regla que Claude siempre debe seguir | `series/LEARNINGS.md` |
| Modelo/ajustes de voz, tope de gasto, fps | `config.yaml` |

## Costos

El único servicio pago es ElevenLabs, que cobra por carácter narrado. Un episodio de 2–2,5 min son ~300–380 palabras ≈ **2.000–2.500 caracteres** por narración completa. Cada escena se guarda en caché (texto + voz + modelo + ajustes), así que corregir una línea solo cobra esa línea. `tools/tts_elevenlabs.py` registra cada llamada en `videos/EP/tts_log.jsonl` y se niega a pasar de `config.yaml → tts.max_chars_per_episode` (por defecto 7.500 ≈ 3 narraciones) sin tu sí. Revisa los precios actuales en la página de ElevenLabs. El uso de Claude Code va por tu propio plan de Claude. El render y los efectos corren en tu computador.

## Comunidad

Preguntas, mostrar lo que hiciste, ayuda: **Discord → https://discord.gg/MaEqa3ztGM**. Errores e ideas: issues de GitHub. Lee [CONTRIBUTING.md](CONTRIBUTING.md) y el [roadmap](docs/ROADMAP.md).

## Licencia

MIT (ver `LICENSE`). Componentes de terceros: `THIRD_PARTY_NOTICES.md`. Usa tu propia voz, o una que tengas permiso explícito de clonar.
