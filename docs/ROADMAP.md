# Roadmap

Short and honest. Dates are not promises.

## v0 — today: script mode in Claude Code
- `/make-video scripts/NNN-slug.md` → 9:16 animated explainer in your cloned voice.
- Typed tools: script check, ElevenLabs TTS (cache, char log, spend cap), captions, SFX bed, finalize (two-pass loudness), QA gate.
- Independent critic subagent; two human approvals (voice, final).
- Hook and story rules for every episode (`docs/ganchos.md`).
- **Modo cine** (`modo: cine`): cinematic story mode with a continuous 3D camera, numbered callouts, counters and a loop ending, in the creator's own palette (`docs/cine.md`).
- **B-roll** (`tools/broll.py`): free stock (Pixabay, Pexels) and your own clips, graded and logged with licence; paid AI generation (Runway) off by default, capped and approved per shot.

- **You on camera** (`tools/footage`, `docs/camara.md`): takes matched to the script, frame-exact cut, clean voice, even colour that respects every skin tone, cut-out with graphics behind you, captions that break where a person would, a check of the finished film. Your video and audio are processed on your computer; what does leave it is listed in the guide.
- **Web pages on screen** (`tools/screen.py`): filmed frame by frame, sharp when zoomed, with private parts kept off camera.

## v0.x — long talking-head videos (16:9)
Bring your own recorded talking-head video; the transcript becomes the script and animated B-roll is inserted.
- Transcript → **paper edit**: the model picks sentence ranges, code resolves exact word-level cuts (`longform/edit.py`).
- A-roll assembly with pause tightening and jump-cut framing (`longform/assemble.py`, `build_aroll.py`).
- **B-roll slots** on the final timeline, sized to the spoken idea (`longform/broll.py`), then composed over the A-roll (`compose.py`).
- Status: modules and tests exist; no `/make-video`-style skill yet. Help wanted.

## v1 — app
- Phone and desktop app with both modes (script → video, talking-head → video with B-roll).
- Cloud render, so no local Chrome/ffmpeg setup.
- Same contracts as v0: the model decides, typed code executes, you approve before anything is published.

Ideas and votes: Discord (https://discord.gg/MaEqa3ztGM) or a feature-request issue.
