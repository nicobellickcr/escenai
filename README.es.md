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

- macOS o Linux
- Python 3.12+ (`python3`), Node.js LTS, `ffmpeg`, `git`, `git-lfs`
- [Claude Code](https://claude.com/claude-code)
- Una cuenta de [ElevenLabs](https://elevenlabs.io) con **un clon de tu voz** (sirve Instant Voice Clone; unos 2 min de audio limpio) y una API key con acceso a text-to-speech

## Instalación (< 5 minutos)

```bash
git clone https://github.com/nicobellickcr/escenai.git && cd escenai
make setup                                   # .venv + dependencias de Python fijadas
make sfx-env                                 # banco de efectos aislado (earshot, fijado, sin modelos de ML)
npx skills add heygen-com/hyperframes        # skills de HyperFrames en .claude/skills (versión: skills-lock.json)
cp .env.example .env                         # pega tu ELEVENLABS_API_KEY y tu ELEVENLABS_VOICE_ID
make check                                   # opcional: formato + lint + tipos + tests
```

Abre la carpeta en Claude Code y ejecuta:

```
/make-video scripts/000-plantilla.md
```

Es una prueba de 4 escenas (~30 s). Debe terminar en `output/000-plantilla/final_v1.mp4` con tu voz.

Solo la primera vez (recomendado): `.venv/bin/python -m tools.voice_test` genera muestras cortas con varios modelos y ajustes de ElevenLabs en `output/_voice_test/`; escúchalas y escribe tu elección en `config.yaml → tts`.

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
| Colores, fuentes, movimiento | `series/design.md` (+ `templates/shell.html`) |
| Una palabra que la voz pronuncia mal | `series/pronunciation.yaml` |
| Tono, estructura, temario | `series/BIBLE.md` |
| Una regla que Claude siempre debe seguir | `series/LEARNINGS.md` |
| Modelo/ajustes de voz, tope de gasto, fps | `config.yaml` |

## Costos

El único servicio pago es ElevenLabs, que cobra por carácter narrado. Un episodio de 2–2,5 min son ~300–380 palabras ≈ **2.000–2.500 caracteres** por narración completa. Cada escena se guarda en caché (texto + voz + modelo + ajustes), así que corregir una línea solo cobra esa línea. `tools/tts_elevenlabs.py` registra cada llamada en `videos/EP/tts_log.jsonl` y se niega a pasar de `config.yaml → tts.max_chars_per_episode` (por defecto 7.500 ≈ 3 narraciones) sin tu sí. Revisa los precios actuales en la página de ElevenLabs. El uso de Claude Code va por tu propio plan de Claude. El render y los efectos corren en tu computador.

## Comunidad

Preguntas, mostrar lo que hiciste, ayuda: **Discord → DISCORD_INVITE_URL**. Errores e ideas: issues de GitHub. Lee [CONTRIBUTING.md](CONTRIBUTING.md) y el [roadmap](docs/ROADMAP.md).

## Licencia

MIT (ver `LICENSE`). Componentes de terceros: `THIRD_PARTY_NOTICES.md`. Usa tu propia voz, o una que tengas permiso explícito de clonar.
