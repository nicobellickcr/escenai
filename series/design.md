# Design system — starter (edit it to make the series yours)

Brand direction: cinematic base on the moon. Dark space, precise and luminous. Feels like a mission control screen explaining how intelligence works.

## Palette
| Role | Hex |
|---|---|
| Background (deep space) | #070B14 |
| Surface / panels | #111827 |
| Grid / lines (subtle) | #1F2A3D |
| Primary text | #F5F7FA |
| Secondary text | #9AA4B2 |
| Accent 3 — soft violet (secondary data series) | #8B7CFF |
| Error / myth | #FF5C7A |

### Accent themes (one switch per video: `data-theme` on `<html>`)
| Theme | `--accent` (main highlight, active elements, signal lines, active caption word) | `--accent-2` (emphasis, data, numbers, "aha") |
|---|---|---|
| **oro** — default | lunar gold #F2C14E | signal cyan #3BE8FF |
| cyan — alternate | signal cyan #3BE8FF | moon amber #FFB547 |

Never mix the two themes in one video. Max 2 accents per frame. Shell with fonts, tokens and themes: `templates/shell.html`.

## Format — vertical 9:16 (Reels / Shorts / TikTok, full episode)
- 1080×1920, 30 fps. Landscape ideas are recomposed as a vertical stack, never squeezed.
- Everything readable stays inside the platform-safe band: y 288–1248, x 120–888 (`check --safe-zone reels` must pass). Above and below it: texture/decoration only (starfield, lunar horizon, grid).
- Captions: Inter Bold 64 px, centred, bottom edge at y ≈ 1220 (`bottom: 700px`), 2 lines max.
- Frame 0 is the cover: the hook line already on screen, never black.
- Pacing: a new visual beat every 2–4 s.

## Type (Google Fonts, OFL)
- Headlines / keywords: **Space Grotesk** Bold
- Body / labels / captions: **Inter** Semibold
- Code / tokens / numbers: **JetBrains Mono**
On-screen keyword ≥ 96 px (9:16). Labels ≥ 36 px; nothing under 28 px. Captions bottom of the safe band, 2 lines max, the active word in `--accent`.

## Motion
- Ease-out, snappy and alive: elements enter in 250–500 ms, staggered 60–90 ms; key words and blocks pop in with a spring (`back.out(1.6–2.2)`), numbers roll like counters, signal dots keep flowing while a diagram is on screen.
- Landed titles hold still: no floating, breathing or pulsing loops.
- Things **build** (draw, connect, assemble) rather than just fade. Diagrams grow step by step with the narration.
- Camera: slow push-ins (≤ 5 % per scene) for depth; no spinning, no flashy transitions. Scene transitions are clean cuts or short wipes (≤ 300 ms).
- Seams never go empty: the incoming scene shows its anchor on frame 0 (`FX.enter`), the outgoing stage is still visible on its last frame (`FX.exit`). (Without this, cuts blink 1–2 empty frames.)
- Sound accents the motion, never narrates it: a few designed effects (earshot bank) on landings, lights and camera moves; about half the cuts silent.
- One idea per frame. Leave negative space.

## Recurring visual language (series identity)
- Subtle starfield + faint lunar horizon on title/hook scenes only.
- "Signal" lines in `--accent` connect concepts (data flowing = glowing dots on lines).
- Tokens shown as rounded mono-font blocks.
- Myths/errors: crossed in error red, then corrected in `--accent`.
- End card: next-episode title + level badge ("Nivel 1 · Fundamentos").

## Never
Generic AI stock art, robots with glowing eyes, brains made of circuits, neon overload, more than ~8 words of on-screen text per frame, emoji.
