---
name: guion
description: Write an episode script with the creator, inside Claude Code, from their series bible — hooks, outline, full script in the exact scripts/NNN-slug.md format, checked and ready for /make-video. Use when the person types /guion, "escribe un guion", "nuevo episodio sobre…", or asks for episode ideas.
---

# /guion — from idea to a script ready for /make-video

Speak Spanish (tú). Read first: `series/BIBLE.md`, `series/serie.yaml` (`python -m tools.serie check` gives the word/scene targets), `scripts/_TEMPLATE.md`, and the last 2 scripts in `scripts/` (continuity, don't repeat hooks or analogies). The creator decides; you propose and write. **The words are theirs to approve**: never send a script to /make-video without their explicit "aprobado".

## 1. Topic
They give a topic, or ask for ideas → propose 3 next episodes from the bible's temario (one line each + why now). They pick.

## 2. Hooks + analogy (one message)
3 hooks (first 2–3 s: a surprising claim, a real objection, a before/after) and 1 main analogy from their audience's world. Recommend one. They pick or tweak.

## 3. Outline
One line per block of the bible's structure (short format: gancho → idea → ejemplo → CTA). Adjust with them.

## 4. Full script
- Write `scripts/NNN-slug.md` (next free number; slug = short, lowercase, hyphens) in the template's exact format: front matter (`id`, `slug`, `titulo`, `nivel` only if `estructura: niveles`, `episodio_anterior`, `episodio_siguiente`, `duracion_objetivo`), then `## Escena N — Bloque` with `VOZ:` (≤ 20 words, written to be spoken; numbers as words), `VISUAL:` (concrete and animatable: what appears, builds, compares — never "stock image"), optional `PANTALLA:` (≤ 6 words).
- End with the summary line, the bridge to the next episode and the bible's CTA (spoken CTA from serie.yaml; the @handle only in PANTALLA).
- One line of the creator's own perspective, general.
- Run `.venv/bin/python -m tools.script_parse scripts/NNN-slug.md --out videos/NNN-slug` → fix every blocking item; fix word-count warnings by trimming, not by padding.

## 5. Show and approve
Show a table: scene | VOZ (so they can read it aloud in 1 minute), plus totals (words, scenes, estimated seconds) and anything to [VERIFICAR]. Ask: "¿Aprobado o qué escena cambio?" On "aprobado": "¿Hacemos el video ahora (paso 5, ≈ 20–40 min, casi todo es esperar)?" → on yes, follow `.claude/skills/make-video/SKILL.md` inline with this script.

## Rules
- No income promises, no fake testimonials, no real client data. If their topic needs a claim, phrase it as a skill or a process.
- Facts that may have changed (prices, laws, platform rules) → [VERIFICAR], never guessed.
- Their voice, not yours: match the bible's tone and their vocabulary.
