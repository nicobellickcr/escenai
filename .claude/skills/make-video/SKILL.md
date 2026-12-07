---
name: make-video
description: Turn an approved Spanish script (scripts/NNN-slug.md) into a finished 2–2.5 min vertical (9:16) animated explainer (Reels / Shorts / TikTok), narrated with the creator's own cloned voice. Use when the creator types /make-video, "haz el video", or drops a new script.
---

# /make-video <scripts/NNN-slug.md>

Read first: `CLAUDE.md`, `series/LEARNINGS.md`, `series/design.md`, `series/estilo.md` (the creator's look), `series/BIBLE.md` (format section), `config.yaml`, and the installed `hyperframes` skill (install: README → Setup) (`SKILL.md`, `references/types/explainer.md`, `references/types/vertical.md`, `references/motion.md`, `references/captions.md`).
Task list: one task per stage below.

Conventions
- `EP` = `NNN-slug` (from front matter). Project = `videos/EP/`. `PY` = the project Python: `.venv/bin/python` on Mac/Linux, `.venv/Scripts/python.exe` on Windows (below written as `.venv/bin/python`: swap on Windows).
- `HF` = `node .claude/skills/hyperframes/scripts/plugin-cli.mjs --cli-version 0.10.2`, run **inside** `videos/EP/` as `node ../../.claude/skills/...`. Never `npx hyperframes` directly.
- Format: 1080×1920, 30 fps. **Look = `series/estilo.yaml`** (generated brief: `series/estilo.md`; never hand-pick colours/fonts). Every check uses `--safe-zone reels`.
- Never run `hyperframes tts`, `heygen-tts.mjs`, or the audio engine with `text` lines: narration comes only from `tools/tts_elevenlabs.py` (the creator's cloned voice). If anything tries another voice provider, stop.

## 0. Scaffold (first: `init` refuses a non-empty folder)
`HF init videos/EP --skip-skills` (run from the repo root), then copy `assets/fonts/*` into `videos/EP/assets/fonts/` and the `<head>` (fonts, `:root` vars, themes) + 1080×1920 `#root` shell from `templates/shell.html`. Then `.venv/bin/python -m tools.estilo check` (fix contrast warnings with the creator) and `.venv/bin/python -m tools.estilo apply --project videos/EP` (injects the creator's palette, fonts, background and caption style; copies the fonts). No `series/estilo.yaml` yet → suggest `/mi-estilo` first. Copy `templates/fx.js` → `videos/EP/assets/fx.js` (motion helpers incl. the seam-safe `enter`/`exit`).

## 1. Check the script (don't build on a broken script)
```
.venv/bin/python -m tools.script_parse scripts/EP.md --out videos/EP
```
Writes `script.json` + `lines.json`, prints the report. `blocking` or `warnings` (VOZ > 20 words, total outside 300–380, missing VISUAL, moat risk you spot) → list them and **ask the creator** whether to fix the script or proceed. Don't silently rewrite.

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

## 3. Plan the visuals
- Scene timing: each scene's slot = its voice duration + 0.35 s breath (first scene starts at 0). Write `videos/EP/schedule.json` `{"s01": 0.0, ...}` and the total.
- Write `videos/EP/section_plan.md`: per scene the VOZ line, the VISUAL brief, the *shape of information* (explainer.md: myth turned over, number that lands, steps, before/after, one-of-many, network…), the device, what appears on which spoken word (use the word timestamps), on-screen text (≤ ~8 words, from PANTALLA when given), and the **sound** (which reveal gets an effect, or none). Vary shapes across scenes; one idea per frame; no scene type repeated back to back.
- Visual brief is a brief, not a cage: make it better if you can, but it must show the same idea.

## 4. Build
- One sub-composition per scene in `compositions/sNN.html` (contract in the hyperframes skill; ids prefixed `sNN-`), hosts on track 1 at the schedule offsets. Voice: one `<audio id="vo-sNN" src="assets/voice/sNN.wav" data-start=… data-duration=<voice duration_s> data-volume="1">` per scene on its own track (without `data-duration` the clip is treated as running to the end → overlap warnings).
- **Seams (without this, every cut blinks 1–2 empty frames):** each scene's first element uses `FX.enter(tl, sel)` (visible on frame 0, settles in); the stage leaves with `FX.exit(tl, "#sNN-stage", <scene slot>)`, never `FX.out` on the whole stage. `tools.qa_render` fails any empty seam.
- GSAP can't tween colours written as `rgba(var(--accent-rgb), …)`: fade an overlay element's opacity instead.
- Reveal each part when the voice names it (word timestamps), across the back half of the scene. Motion per design.md, at the energy in estilo.md; scene stages are transparent (the series background lives in `#bg`), colours and fonts only via the CSS variables: springy pop-ins, flowing signal dots, rolling numbers, push-in ≤ 5 %, cuts or ≤ 300 ms wipes. Frame 0 = the hook line on screen (it's the Reels cover).
- Captions: `.venv/bin/python -m tools.captions --project videos/EP --schedule videos/EP/schedule.json --total <s>` (add `--quiet START,END` while an on-screen title says the same words, e.g. the end card) → `compositions/captions.html`, mounted on a host with `data-track-kind="captions"` over the whole episode. Never hand-edit it.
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
- **QA gate** (video-director `qa_video.py` + our series rules), run on the FINALIZED file (loudness is only right after finalize): `.venv/bin/python -m tools.qa_render output/EP/final_vN.mp4 --project videos/EP` → `videos/EP/qa/`. Exit 1 (blank seam, dead air > 2.5 s, loudness/true peak, frame 0 flat, single-frame flash) = fix and re-render, or explain it in notes.md when it is a designed hit (e.g. a stamp shake). Weigh every WARN (pops, frozen stretches: designed hold or dead air?). **Look at** `qa/hook_sheet.jpg` (0–3 s, sound off: can a stranger say what this is?) and `qa/phone_sheet.jpg` (360 px: still readable?).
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
```
`output/EP/notes.md`: QA gate result (FAIL/WARN fixed or explained), SFX cue count, chars billed (new vs cached, from tts_log.jsonl), render time and × realtime, loudness, critic notes, music status, anything the creator should check.

## 10. Report
Table: episode | duration | version | loudness | chars billed | render time | path. Then: "Míralo y dime feedback o 'aprobado'."

## On feedback
Change only what's needed (one scene's visual, timing, a pronunciation) → re-render → report what changed in 1–2 lines. General preference → propose one line for `series/LEARNINGS.md`, add after the creator's yes.
