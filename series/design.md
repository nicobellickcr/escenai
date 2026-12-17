# Design system — starter (edit it to make the series yours)

**The look (background, palette, fonts, captions, energy) is yours: `series/estilo.yaml`** (or `/mi-estilo`). `tools/estilo.py` turns it into CSS variables (`--bg --surface --ink --ink-2 --accent --accent-2 --error --font-display --font-body --font-mono`) and a brief for the builders in `series/estilo.md`. This file holds the rules that make any look work on video.

**`modo: cine`?** These rules are for `modo: animado`. Cine follows `templates/cine/README.md` (engine-owned, updated with `/actualizar`) and the guide `docs/cine.md`; your palette and fonts from estilo.yaml still apply.

## Colour rules
- Max 2 accents per frame: `--accent` (main highlight, active caption word, signal lines) and `--accent-2` (the "aha": numbers, data). `--error` only for myths/wrong.
- Scene stages are transparent: the series background lives in `#bg`. Panels/cards use `--surface`.

## Format — vertical 9:16 (Reels / Shorts / TikTok, full episode)
- 1080×1920, 30 fps. Landscape ideas are recomposed as a vertical stack, never squeezed.
- Everything readable stays inside the platform-safe band: y 288–1248, x 120–888 (`check --safe-zone reels` must pass). Above and below it: background texture/decoration only.
- Captions: size, position, case and highlight from estilo.yaml (default 64 px, bottom edge y ≈ 1220), 2 lines max.
- Frame 0 is the cover: the hook line already on screen, never black.
- Pacing: a new visual beat every 2–4 s.

## Type
Fonts come from estilo.yaml. On-screen keyword ≥ 96 px (9:16). Labels ≥ 36 px; nothing under 28 px. Numbers/code in `--font-mono`.

## Motion
- Ease-out, snappy and alive: elements enter in 250–500 ms, staggered 60–90 ms; key words and blocks pop in with a spring (`back.out(1.6–2.2)`), numbers roll like counters, signal dots keep flowing while a diagram is on screen.
- Landed titles hold still: no floating, breathing or pulsing loops.
- Things **build** (draw, connect, assemble) rather than just fade. Diagrams grow step by step with the narration.
- Camera: slow push-ins (≤ 5 % per scene) for depth; no spinning, no flashy transitions. Scene transitions are clean cuts or short wipes (≤ 300 ms).
- Seams never go empty: the incoming scene shows its anchor on frame 0 (`FX.enter`), the outgoing stage is still visible on its last frame (`FX.exit`). (Without this, cuts blink 1–2 empty frames.)
- Sound accents the motion, never narrates it: a few designed effects (earshot bank) on landings, lights and camera moves; about half the cuts silent.
- One idea per frame. Leave negative space.

## Recurring visual language
Pick 2–3 signature devices for your series in `series/BIBLE.md` (e.g. a recurring object, a level ladder, a character) and reuse them every episode: that's what makes a series recognizable.

## Never
Generic AI stock art, robots with glowing eyes, brains made of circuits, neon overload, more than ~8 words of on-screen text per frame, emoji.
