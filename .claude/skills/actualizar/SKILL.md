---
name: actualizar
description: Update Escenai to the newest engine version without losing the person's own work (series, scripts, videos, config). Use when the person types /actualizar, asks "¿hay actualizaciones?", "actualiza Escenai", or an announcement says a new version is out.
---

# /actualizar — get the latest engine, keep your work

Speak Spanish (tú), short and calm. `tools/actualizar.py` does all git work with a fixed rule; you never run raw git merge/reset/checkout yourself.

The rule (explain it in one line if they ask): **tus carpetas son tuyas** (`series/`, `scripts/`, `videos/`, `output/`, `config.yaml`, `.env`) — si chocan, gana tu versión; **el motor es de Escenai** (`tools/`, `templates/`, `.claude/`, …) — si chocan, gana la versión nueva. Antes de actualizar se guarda una copia de tu trabajo en el historial.

`<py>` = `python3` on Mac/Linux, `python` (or `py`) on Windows.

## Steps
1. `<py> tools/actualizar.py --check`
   - error mentions `--connect` → the folder came from a ZIP: run `<py> tools/actualizar.py --connect`, then repeat step 1.
   - `"updates": []` → "Ya tienes la última versión ✅". Stop.
   - otherwise list the updates in plain Spanish (one line each, from the commit titles) and ask: "¿Actualizo?".
2. After their yes: `<py> tools/actualizar.py`
3. Report:
   - what's new (the `updates` lines, translated to plain words),
   - `saved_your_work: true` → "guardé tu trabajo antes de actualizar",
   - `kept_yours` non-empty → "estos archivos tuyos se quedaron como los tenías: …",
   - `took_update` non-empty → "estos archivos del motor que habías cambiado se reemplazaron por la versión nueva: … (tu versión quedó guardada en el historial; pídemela si la necesitas)".
4. `needs_setup: true` → run `<py> tools/setup.py` (add `--sfx` if `requirements-earshot.txt` changed). Then `<py> tools/doctor.py`; fix anything missing like `/instalar` does.
5. If `.claude/` files changed: tell them to start a new Claude Code session so the new skills load.

## If something fails
Show the error in plain words. Don't try other git commands. Tell them to post the JSON output in Discord **#ayuda-errores** (it contains no secrets).
