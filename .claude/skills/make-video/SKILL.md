---
name: make-video
description: Turn an approved Spanish script (scripts/NNN-slug.md) into a finished 2–2.5 min vertical (9:16) animated explainer (Reels / Shorts / TikTok), narrated with the creator's own cloned voice or their own recording on camera. Use when the creator types /make-video, "haz el video", drops a new script, or hands over a video of themselves to edit.
---

# /make-video <scripts/NNN-slug.md>

Read first: `CLAUDE.md`, `series/LEARNINGS.md`, `docs/ganchos.md` (hook + story rules, both modos), `series/design.md`, `series/estilo.md` (the creator's look), `series/BIBLE.md` (format section), `config.yaml`, and the installed `hyperframes` skill (install: README → Setup) (`SKILL.md`, `references/types/explainer.md`, `references/types/vertical.md`, `references/motion.md`, `references/captions.md`).
Task list: one task per stage below.

**Modo first.** `MODO` = the script's front matter `modo:`, else `modo:` in `series/estilo.yaml`, else `animado` (registry: `tools/modos.py`). **animado** = every step exactly as written. **cine** = also read `docs/cine.md` and `templates/cine/README.md` (shell, helpers, recipes, motion rules), and follow the **cine** branches below.

Conventions
- `EP` = `NNN-slug` (from front matter). Project = `videos/EP/`. `PY` = the project Python: `.venv/bin/python` on Mac/Linux, `.venv/Scripts/python.exe` on Windows (below written as `.venv/bin/python`: swap on Windows).
- `HF` = `node .claude/skills/hyperframes/scripts/plugin-cli.mjs --cli-version 0.10.2`, run **inside** `videos/EP/` as `node ../../.claude/skills/...`. Never `npx hyperframes` directly.
- Format: 1080×1920, 30 fps. **Look = `series/estilo.yaml`** (generated brief: `series/estilo.md`; never hand-pick colours/fonts). Every check uses `--safe-zone reels`.
- Never run `hyperframes tts`, `heygen-tts.mjs`, or the audio engine with `text` lines: narration comes only from `tools/tts_elevenlabs.py` (the creator's cloned voice). If anything tries another voice provider, stop.

## 0. Scaffold (first: `init` refuses a non-empty folder)
`HF init videos/EP --skip-skills` (run from the repo root), then copy `assets/fonts/*` into `videos/EP/assets/fonts/` and the `<head>` (fonts, `:root` vars, themes) + 1080×1920 `#root` shell from `templates/shell.html`. Then `.venv/bin/python -m tools.estilo check` (fix contrast warnings with the creator) and `.venv/bin/python -m tools.estilo apply --project videos/EP` (injects the creator's palette, fonts, background and caption style; copies the fonts). No `series/estilo.yaml` yet → suggest `/mi-estilo` first. Copy `templates/fx.js` → `videos/EP/assets/fx.js` (motion helpers incl. the seam-safe `enter`/`exit`).
- **cine:** instead of `templates/shell.html`, take the `<head>` and the `#root` shell from `templates/cine/index.html`, and copy into `compositions/` only the recipes this episode needs (`templates/cine/README.md` lists them: the hook recipe becomes `s01.html`, the CTA recipe the last scene). Then `.venv/bin/python -m tools.estilo apply --project videos/EP --modo cine` (injects the creator's tokens plus the `--cn-*` aliases and copies `cine.js`, `cine3d.js`, `vendor/` and, if absent, `shot_hook.js` into `videos/EP/assets/`). Never edit `templates/cine/` for one episode: per-episode changes live in `videos/EP/`. The optional `.cn-guia` slot holds the creator's own personaje guía (SVG/PNG from their files) or is deleted when they have none. In the CTA recipe, fill `handle` from `series/serie.yaml` `oferta.cta_pantalla` (the voice says `cta_hablado`, never the @) and paste the hook's exact title into `#cta-hook-title` (the loop seam). The shell's captions host points at `compositions/captions.html`: generate it (§4 Captions) before any preview or `HF check`.

## 1. Check the script (don't build on a broken script)
```
.venv/bin/python -m tools.script_parse scripts/EP.md --out videos/EP
```
Writes `script.json` (with `modo` when it isn't animado) + `lines.json`, prints the report. `blocking` or `warnings` (VOZ over the modo's limit: animado 20, cine 16 words; total outside the `series/serie.yaml` target; missing VISUAL; cine: an unknown `TOMA:` or no `LOOP:` in the last scene; moat risk you spot) → list them and **ask the creator** whether to fix the script or proceed. Don't silently rewrite.
- **Hook check** (`docs/ganchos.md` → "Chequeo del gancho"): read s01–s02 aloud; name the `hook_pattern`, the paradox or before/after, and when the payoff lands (≤ 7 s). Weak → tell the creator in Spanish before any voice is spent.

## 2. Voice (the creator's ElevenLabs clone)
```
.venv/bin/python -m tools.tts_elevenlabs synth --episode EP --lines videos/EP/lines.json
```
- Pronunciation layer, cache and char log (`videos/EP/tts_log.jsonl`) are automatic; unchanged scenes are never re-billed. `over_cap` error → ask the creator; `--allow-over-cap` only after their yes.
- Writes `videos/EP/voice_lines.json` = engine "recording" lines `{id, audio, words}`.
- Build `videos/EP/audio_request.json`: `{"lang": "es", "lines": <voice_lines>, "bgm": {"mode": "none"}}` (music: see §5), then
  `HF --script .claude/skills/media-use/audio/scripts/audio.mjs --request audio_request.json --hyperframes . --out audio_meta.json --only tts` (absolute script path).
  Check every line has a wav in `assets/voice/` and non-empty `words`.
- Stitch a preview `output/EP/voice_preview.mp3` (ffmpeg concat of the scene wavs with the scene gaps) and **STOP**: "Escucha la voz. ¿Aprobada o qué escena corrijo?" (skip the stop only for the `000` smoke test or when the creator said no stops).
- Fixes: edit only that scene's text in `lines.json` (punctuation/emphasis the creator approves) or `series/pronunciation.yaml` (recurring) → re-run synth (only changed scenes bill) → re-run the engine.

## 2b. The creator on camera (replaces §2 when they filmed themselves; guide for them: `docs/camara.md`)
Their recording **is** the narration: cut it, never re-voice it, never patch a word with the clone without asking. Not installed (`tools.doctor` → `camera_tools`)? Offer `python tools/setup.py --camara`. Do §1 first (skip the `script.json` step when there is no script: everything they say is kept), then:
1. `.venv/bin/python -m tools.footage takes <clips or their folder> --project videos/EP` → **read** `takes.md`. Lines said differently from the script, or never said, go to the creator: they pick. To change a pick, edit `pick` in `takes.json`.
2. `… tools.footage cut --project videos/EP` → clips, voice, `schedule.json`, `audio_meta.json`, word times. Send `assets/voice/stem.wav` as the voice preview and **STOP** for their yes, like §2.
3. `… tools.footage picture --project videos/EP` (`--person --places cam noche` for scenes with something drawn behind them). Never change how light or dark their skin is.
4. Pages on screen: `… tools.screen videos/EP/screens/<name>.yaml --project videos/EP --stills`. Put everything private in `hide` and `never` first, then **look at every still**: `never` cannot read text inside images.
5. `… tools.footage scenes --project videos/EP [--screens s02=<shot>]` instead of §0 (it writes `index.html` in the creator's look); edit `compositions/sNN.html` with the helpers at the top of `assets/cam.js` and `assets/screen.js`. Keep eyes and mouth uncovered (`CAM.eyes`, `CAM.mouth`). Run it again after captions, music or effects exist.
6. Captions with `--phrases`; add `--bottom 410 s02=700` when the line would sit on the mouth (410 in the film, 700 in the scenes with a page on top).
7. §8: add `--fps 24` to `tools.finalize` when they filmed at 24; keep the render's output in `videos/EP/renders/render.log`; then `… tools.footage check output/EP/final_vN.mp4 --project videos/EP`: fix every FAIL, look at every LOOK.

Done when: the check has no FAIL, every still was looked at, and the creator approved the voice cut and the final video.

## 3. Plan the visuals
- Scene timing: each scene's slot = its voice duration + 0.35 s breath (first scene starts at 0). Write `videos/EP/schedule.json` `{"s01": 0.0, ...}` and the total.
- Write `videos/EP/section_plan.md`: per scene the VOZ line, the VISUAL brief, the *shape of information* (explainer.md: myth turned over, number that lands, steps, before/after, one-of-many, network…), the device, what appears on which spoken word (use the word timestamps), on-screen text (≤ ~8 words, from PANTALLA when given), and the **sound** (which reveal gets an effect, or none). Vary shapes across scenes; one idea per frame; no scene type repeated back to back.
- Visual brief is a brief, not a cage: make it better if you can, but it must show the same idea.
- **cine:** also write each scene's `TOMA` (broll | 3d | anim | personaje | mix) and, for broll/mix, what must be visible for the line to be true. Map the 7-beat arc of `docs/ganchos.md` onto the scenes.

## 3b. B-roll (cine only; skip in animado)
- Per `broll`/`mix` shot: `.venv/bin/python -m tools.broll search --project videos/EP --query "<concrete English query>"` (the stock source is picked from the keys in `.env`: Pixabay, else Pexels) → **look at** `videos/EP/broll/_candidates/<slug>_sheet.jpg`, pick the clip that shows the line (not a vibe), then `tools.broll get --project videos/EP --candidates <slug>.json --pick N --name sNN_<what> --start <s> --dur <slot>` → `assets/broll/sNN_<what>.mp4` (graded, 9:16, logged with licence in `videos/EP/broll_log.jsonl`). Run `.venv/bin/python -m tools.broll --help` for the exact flags.
- The creator's own clips: `--source local --folder <their folder>`.
- A hero shot stock can't give: `tools.broll gen` (Runway, paid). Paid generation is OFF until the creator sets `broll:` caps in `config.yaml`. **Ask the creator per shot, in Spanish, with the cost**, and only then pass `--approved`. Caps are enforced in code; never raise them yourself.
- Photoreal stills (optional, `docs/cine.md`): only if the creator already set up Z-Image-Turbo; note them in notes.md as AI imagery.
- No stock key → build that shot as `3d`/`anim` instead, note it in notes.md, and tell the creator how to add a free Pixabay key in `.env` (never in chat).

## 4. Build
- One sub-composition per scene in `compositions/sNN.html` (contract in the hyperframes skill; ids prefixed `sNN-`), hosts on track 1 at the schedule offsets. Voice: one `<audio id="vo-sNN" src="assets/voice/sNN.wav" data-start=… data-duration=<voice duration_s> data-volume="1">` per scene on its own track (without `data-duration` the clip is treated as running to the end → overlap warnings).
- **Seams (without this, every cut blinks 1–2 empty frames):** each scene's first element uses `FX.enter(tl, sel)` (visible on frame 0, settles in); the stage leaves with `FX.exit(tl, "#sNN-stage", <scene slot>)`, never `FX.out` on the whole stage. `tools.qa_render` fails any empty seam.
- GSAP can't tween colours written as `rgba(var(--accent-rgb), …)`: fade an overlay element's opacity instead.
- Reveal each part when the voice names it (word timestamps), across the back half of the scene. Motion per design.md, at the energy in estilo.md; scene stages are transparent (the series background lives in `#bg`), colours and fonts only via the CSS variables: springy pop-ins, flowing signal dots, rolling numbers, push-in ≤ 5 %, cuts or ≤ 300 ms wipes. Frame 0 = the hook line on screen (it's the Reels cover).
- **cine motion** (details and helper API: `templates/cine/README.md`): one continuous camera journey (`cine3d.js`, seekable: frames are a pure function of scene time), match cuts, numbered callouts, counters that roll on their spoken word, a visual change every 1–2 s, footage with a scrim behind any text, the personaje guía (if any) only at turning points, the hook's motion starting before 1 s, and the last 0.5 s returning to the frame-0 shot (loop).
- Captions: `.venv/bin/python -m tools.captions --project videos/EP --schedule videos/EP/schedule.json --total <s>` (add `--quiet START,END` while an on-screen title says the same words, e.g. the end card) → `compositions/captions.html` (the modo is read from the episode automatically: cine uses shorter groups), mounted on a host with `data-track-kind="captions"` over the whole episode. Never hand-edit it.
- `HF check --safe-zone reels` → fix every error, weigh every warning.

## 5. Music + sound effects
- **Music:** CC0 only (Openverse/freesound, licence checked per track; credit in `assets/bgm/CREDITS.md`). Offer the creator 2–3 previews in `output/EP/musica_*.mp3`; bake the pick with ffmpeg: fixed gain from a LUFS measurement (≈ 20 dB under the voice), `sidechaincompress` against the voice, fades. Never single-pass `loudnorm` in the chain (it truncates).
- **SFX** (earshot bank, `python tools/setup.py --only-sfx` once): write `videos/EP/sfx_cues.json` from the plan's sound column, cue times scene-local = the reveal's time in the scene's code. Rules (video-director sound.md, enforced by the tool's lint): accent, don't narrate; about half the scene changes silent; one hero impact on the hook payoff and the definition/payoff moments (≤ 5 per film, hero gain 0.25–0.35); support 0.08–0.2; never the same sound twice in a row; a burst of 10 hits = one swoosh; continuous motion silent unless it's the material at work (typing). Film vocabulary: whoosh = camera move, impact = landing, note/mallet = something lights, foley (paper, wood, typing) = matching material. No game bleeps.
  `.venv/bin/python -m tools.sfx --project videos/EP --total <s>` → `assets/sfx/bed.wav`; mount `<audio id="sfx" src="assets/sfx/bed.wav" data-start="0" data-duration="<total>" data-volume="1">` on its own track.

## 6. Stills + self-review
- `HF snapshot --at <mid-point of every scene>` → copy to `videos/EP/stills/sNN.png`, and **look at every one** (Read). Fix: overflow, overlap, text < 28 px, wrong Spanish spelling/accents/¿¡, phonetic spellings leaking on screen (must read Claude/LLM/API), a visual that doesn't show what the voice says, anything that looks like generic AI art.

## 7. Critic
Spawn `video-critic` with the script, `section_plan.md` and `videos/EP/stills/`. REVISE → fix → re-still. Max 2 rounds.

## 8. Render + verify
- `HF render --quality delivery -o renders/render.mp4` (time it).
- `.venv/bin/python -m tools.finalize videos/EP/renders/render.mp4 output/EP/` → two-pass loudnorm (config targets), video copied, `final_vN.mp4` (next free N), and verifies 1080×1920, 30 fps, A/V within 0.05 s, −14 ± 1 LUFS. Exit 1 = fix before reporting.
- **QA gate** (video-director `qa_video.py` + our series rules), run on the FINALIZED file (loudness is only right after finalize): `.venv/bin/python -m tools.qa_render output/EP/final_vN.mp4 --project videos/EP` → `videos/EP/qa/`. The modo is read from `videos/EP/script.json`. Exit 1 (blank seam [animado], dead air over the modo's limit [animado 2.5 s, cine 2.0 s], static cover [cine: hook motion], loop seam [cine: last frame ≠ frame 0], loudness/true peak, frame 0 flat, single-frame flash) = fix and re-render, or explain it in notes.md when it is a designed hit (e.g. a stamp shake). Weigh every WARN (pops, frozen stretches: designed hold or dead air?). **Look at** `qa/hook_sheet.jpg` (0–3 s, sound off: can a stranger say what this is?) and `qa/phone_sheet.jpg` (360 px: still readable?).
- Duration 2:00–2:40: warn outside (smoke test exempt).
- 6 candidate cover frames → `output/EP/cover_frames/` (frame 0 must be one).

## 9. Package
`output/EP/post.md`:
```
## Caption (≤ 2.200 caracteres; la primera línea es el gancho, visible antes de "más")
<gancho en 1 línea>
<qué vas a aprender: 3 líneas cortas>
<CTA de series/BIBLE.md>
## Hashtags (5–8, relevantes, nada genérico tipo #viral)
## Portada sugerida (cover_frames/…)
## Comentario fijado
## Siguiente episodio sugerido
## Etiqueta de IA
<sí / no: sí cuando broll_log.jsonl tiene ai_generated: true o se usaron imágenes fotorrealistas hechas con IA → "Activa la etiqueta de información de IA al publicar en Instagram; revisa las reglas de cada plataforma.">
```
`output/EP/notes.md`: modo + hook pattern, B-roll list with source and licence and any paid spend (from `broll_log.jsonl`; cine), QA gate result (FAIL/WARN fixed or explained), SFX cue count, chars billed (new vs cached, from tts_log.jsonl), render time and × realtime, loudness, critic notes, music status, anything the creator should check.

## 10. Report
Table: episode | duration | version | loudness | chars billed | render time | path. Then: "Míralo y dime feedback o 'aprobado'."

## On feedback
Change only what's needed (one scene's visual, timing, a pronunciation) → re-render → report what changed in 1–2 lines. General preference → propose one line for `series/LEARNINGS.md`, add after the creator's yes.
