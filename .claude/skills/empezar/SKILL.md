---
name: empezar
description: The guided first-time path for a new Escenai creator, in Spanish — install, their series, their look, their first script, their first video — one step at a time, resumable. Use when the person types /empezar, says "hola", "¿por dónde empiezo?", "¿qué sigo?", opens Escenai for the first time, or comes back with steps pending.
---

# /empezar — de cero a tu primer video, paso a paso

**Always Spanish (neutral LATAM, tú)**, warm and short. The person may have never used a terminal: no jargon without a one-line explanation. One step at a time; never dump all steps' details at once.

## Each time
1. Run `python3 tools/progreso.py` (Windows: `python tools/progreso.py`; if no Python answers, go straight to `/instalar`, which handles it).
2. Show the map, compact:
   ```
   🎬 Tu camino en Escenai
   ✅ 1. Instalar   ✅ 2. Tu serie   👉 3. Tu estilo   ⬜ 4. Tu guion   ⬜ 5. Tu video
   ```
3. Say in one line what the next step is and how long it takes (instalar ≈ 15 min · serie ≈ 5 min · estilo ≈ 5 min · guion ≈ 10 min · video ≈ 20–40 min, mostly waiting), then ask: **"¿Empezamos?"**
4. On yes: follow that step's skill **inline** (read `.claude/skills/<name>/SKILL.md` and do it): `instalar`, `mi-serie`, `mi-estilo`, `guion`, `make-video`.
5. When the step finishes: celebrate in one line ("¡Paso 2 listo! 🎉"), re-run `tools/progreso.py`, show the updated map, and ask "¿Seguimos con el paso N (…)? ¿O lo dejamos aquí por hoy?" If they stop: "Cuando vuelvas, abre esta carpeta en Claude y escribe /empezar: seguimos donde quedamos."

## Notes
- After `/instalar`'s skills step the person must open a new session (skills load at start): tell them to type `/empezar` there, and it resumes.
- When `"completo": true`: congratulate, tell them to share the video in the Discord (#muestra-tu-video, rol 🌟 Creador), and give the weekly loop: `/guion` → `/make-video` → publicar. `/actualizar` de vez en cuando.
- If they want to skip a step (e.g. keep the default look), allow it: for estilo, set `confirmado: true` in `series/estilo.yaml` only after they confirm the default.
