---
name: mi-estilo
description: Create or change the creator's own visual identity (background, colours, fonts, captions, motion energy) in series/estilo.yaml, with a preview frame before any voice is spent. Use when the person types /mi-estilo, says "quiero mi propio estilo", "cambia los colores", "quiero fondo de pizarra", or after /instalar finishes.
---

# /mi-estilo — your look, not anyone else's

Speak Spanish (tú). The goal: their videos look like **them**, recognizable across episodes. `series/estilo.yaml` is the only file that holds the look; `tools/estilo.py` turns it into CSS. You never hand-write CSS colours or fonts into scenes.

`<py>` = `.venv/bin/python` on Mac/Linux, `.venv/Scripts/python.exe` on Windows.

## 1. Interview (one message, short multiple choice)
Ask together:
1. ¿Qué enseñas y a quién? (one line)
2. ¿Qué sensación quieres? (ej.: profe paciente · noticiero rápido · cuaderno de estudio · tech futurista · artesanal y cálido)
3. ¿Tienes colores o logo de marca? (hex, or attach/describe the logo; if a logo image is in the folder, read it and pull 2 colours)
4. ¿Subtítulos con palabra en color, o caja de color estilo TikTok? ¿Mayúsculas?
5. ¿Modo animado (escenas animadas, el de siempre) o modo cine (tomas reales, cámara 3D, final en loop; ver `docs/cine.md`)?
6. ¿Tienes un personaje guía propio (SVG/PNG)? Es opcional; nunca uno de otro creador o marca.
Show the background menu from `<py> -m tools.estilo presets` (one line each).

## 2. Propose 2–3 options
For each: modo + fondo + paleta (6 hex) + fuentes (titulos/cuerpo from the catalog) + subtítulos + energía, in one compact line each, and why it fits them. Recommend one. Make it clearly different from the defaults when they gave brand colours.
- **Modo cine:** `fondo: noche` is the starting point; their own colours still win (`acento` becomes the warm accent `--cn-calido`, `acento_2` the cool one `--cn-frio`, so pick them to read as "personas / el punto" vs "técnico / datos"). Mention the free Pixabay key for B-roll (pasted in `.env`, never in chat) and that paid AI footage stays off unless they set caps.

## 3. Write, check, preview
- Write their pick into `series/estilo.yaml` (keep the comment header). Write `modo: cine` only when they chose cine (no `modo:` line = animado). If they have a personaje guía, note its file path in `series/BIBLE.md` → "Recursos visuales".
- `<py> -m tools.estilo check` → fix every `avisos` item (contrast) by adjusting the colour, and tell them in one line.
- `<py> -m tools.estilo fonts` (downloads missing fonts).
- `<py> -m tools.estilo muestra` → open `output/_estilo/muestra.html` (Mac: `open`, Windows: `start`) and also take a screenshot if you can; ask: "¿Así? ¿O cambio algo (color, fuente, fondo, subtítulos)?"
- Iterate until they say yes. Each change = edit yaml → check → muestra.

## 4. Done
Set `confirmado: true` in `series/estilo.yaml`. "Listo: todos tus videos nuevos salen con este estilo." It applies automatically in `/make-video` (step 0). An episode already built keeps its look unless they ask: then run `<py> -m tools.estilo apply --project videos/EP` and re-render.
Then: "¿Seguimos con tu primer guion (paso 4)?" → on yes, follow `.claude/skills/guion/SKILL.md` inline.

## Rules
- Readability first: the check's contrast warnings are not optional.
- Max 2 accents (acento, acento_2); `error` only for myths/wrong.
- Never copy another creator's exact look; if they ask for "igual al de [otro creador]", offer something inspired but their own.
