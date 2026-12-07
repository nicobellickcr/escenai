---
name: instalar
description: Install and set up Escenai on this computer for a beginner, step by step, in Spanish. Use when the person types /instalar, says "instálalo", "configúralo", "no me funciona la instalación", or opens Escenai for the first time.
---

# /instalar — guided setup for beginners

The person is probably not technical and is using Claude Code in the Claude desktop app. Speak Spanish (neutral LATAM, tú), short sentences, one step at a time. Never assume they know what a terminal, Python or git is: explain each thing in one line when it first appears ("ffmpeg es el programa que une el audio y el video").

`tools/doctor.py` decides what is missing (deterministic, stdlib only). You follow its report. Never improvise a different install method.

## Loop
1. Run `python3 tools/doctor.py` (Windows: `python tools/doctor.py`, or `py tools/doctor.py`). If no Python answers at all: on Mac, macOS offers the "command line developer tools" → tell them to click **Instalar**, wait, retry; on Windows, run `winget install -e --id Python.Python.3.13 --accept-source-agreements --accept-package-agreements`, then they close and reopen the Claude app.
2. Read the JSON. Say in one line what's ready ✅ and what's missing ⬜, as a short checklist.
3. Fix the FIRST missing item in this order, then go back to step 1:
   `package_manager → git → python → node → ffmpeg → updates → python_env → sfx_bank → hyperframes_skills → elevenlabs_keys`
4. When `"ok": true`, do the smoke test (below).

## How to fix each item
- **`manual: true` items: you do NOT run them.**
  - `package_manager` on Mac (Homebrew): it asks for the Mac password, which you can't type. Tell them: "Abre la terminal de la app (menú **View → Terminal**, o `Ctrl + ``), pega este comando, presiona Enter y escribe la contraseña de tu Mac (no se ve mientras escribes, es normal)." Give the `fix` command in a code block. When it ends, Homebrew prints 2–3 "Next steps" lines (`echo … >> ~/.zprofile` and `eval …`): they must paste those too. Then you continue.
  - `elevenlabs_keys`: run `cp -n .env.example .env`, then `open -e .env` (opens TextEdit). Tell them where to find each value: API key: open https://elevenlabs.io/app/settings/api-keys → create a key (if it offers a scope restriction, allow Text to Speech and Voices read); Voice ID: ElevenLabs → **Voices → My Voices** → their cloned voice → ⋯ (**More actions**) → **Copy voice ID**. (Verified against ElevenLabs docs 2026-12-07; the dashboard can change: if a menu name differs, describe what to look for.) They paste both after the `=`, save (Cmd+S), close. **Never ask them to paste keys in the chat. If they do, tell them to rotate that key in ElevenLabs.** Re-run doctor to confirm (it never prints the values).
  - If they have no cloned voice yet: point them to ElevenLabs → Voices → **Create Voice → Instant Voice Clone** with ~2 min of clean audio (quiet room, natural reading, the energy they want in their videos). Don't continue until they have a Voice ID.
- **Other items:** run the `fix` command yourself (the app asks them to approve: tell them it's safe and what it does in one line). Long ones (`tools/setup.py`) take 1–3 min: say so before starting.
- `updates`: means the folder came from a ZIP. Run `python3 tools/actualizar.py --connect` so `/actualizar` works later.
- `hyperframes_skills`: after `npx -y hyperframes skills update`, tell them to **start a new Claude Code session** (new chat in the Code tab, same folder) and type `/instalar` again: skills only load in a new session.
- **Windows** (native, no WSL needed):
  - `package_manager` = winget. Missing → manual: open the `fix` link (Microsoft Store, "App Installer"), install/update, reopen Claude.
  - Installs use `winget install …` (the `fix` field). You can run them; Windows may show a **"¿Permitir que esta app haga cambios?"** prompt: tell them to click **Sí**.
  - **After each winget install, the new program isn't visible until the Claude app restarts.** Batch: run all missing winget installs (git, python, node, ffmpeg) one after another, then ask them to close and reopen the Claude app (same folder), type `/instalar` again.
  - The `.env` opens in Notepad (`notepad .env`); save with Ctrl+S.
  - Open the test video with `start output/000-plantilla/final_v1.mp4`.
  - Windows is newer than Mac support: if something Windows-specific fails twice, send them to Discord #ayuda-errores with the doctor output.

## Smoke test (≈ 3 min, ≈ 300 ElevenLabs characters)
Tell them what it costs, then run `/make-video scripts/000-plantilla.md` with no stops except the voice check. Success = `output/000-plantilla/final_v1.mp4` exists: run `open output/000-plantilla/final_v1.mp4` (Windows: `start output/000-plantilla/final_v1.mp4`).

## Finish
Short message:
- "¡Listo! Escenai está instalado." + what they just made.
- Next 3 steps: 0) **`/mi-estilo`** para que sus videos tengan su propio look (fondo, colores, fuentes, subtítulos), 1) editar `series/BIBLE.md` con su tema y tono (o pedirte "ayúdame a llenar mi biblia de serie"), 2) escribir su primer guion en `scripts/001-...md` (`scripts/_TEMPLATE.md` es el formato), 3) `/make-video scripts/001-....md`.
- "Para recibir mejoras: `/actualizar`. ¿Dudas? Discord #ayuda-errores."

## If something fails
Show the last error lines, explain in plain words, try the documented fix once. If it fails again: tell them to post in Discord **#ayuda-errores** the output of `python3 tools/doctor.py` and the error (it contains no secrets). Never run `sudo`, never edit system files, never disable security settings.
