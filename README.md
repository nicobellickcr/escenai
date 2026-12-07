# Escenai

**Script in, animated explainer out, in your own voice.** *(escena + AI)* · [Español](README.es.md)

Escenai is a free, open-source [Claude Code](https://claude.com/claude-code) kit that turns a written script into a vertical (9:16) animated explainer video, narrated in **your cloned voice** (ElevenLabs) and rendered with [HyperFrames](https://github.com/heygen-com/hyperframes) (HTML → video). Spanish-first (LATAM), works in any language ElevenLabs speaks.

## 30-second pitch

You write the script. Claude Code acts as your producer: it checks the script, narrates it with your voice, plans one visual idea per line, builds animated scenes, adds captions and sound effects, has an independent critic review the frames, renders, masters the audio to −14 LUFS and runs a QA gate. You approve twice: the voice, then the final video.

```
scripts/NNN-slug.md → /make-video → you approve the voice → scenes + captions + SFX → critic → render + QA
→ output/NNN-slug/final_v1.mp4 (1080×1920) + post.md → you upload
```

## Requirements

- macOS or Linux
- Python 3.12+ (`python3`), Node.js LTS, `ffmpeg`, `git`, `git-lfs`
- [Claude Code](https://claude.com/claude-code)
- An [ElevenLabs](https://elevenlabs.io) account with **a cloned voice of yourself** (Instant Voice Clone works; ~2 min of clean audio) and an API key with text-to-speech access

## Setup (< 5 minutes)

```bash
git clone https://github.com/nicobellickcr/escenai.git && cd escenai
make setup                                   # .venv + pinned Python deps
make sfx-env                                 # isolated SFX bank (earshot, pinned, no ML models)
npx skills add heygen-com/hyperframes        # HyperFrames skills into .claude/skills (pins: skills-lock.json)
cp .env.example .env                         # paste your ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID
make check                                   # optional: format + lint + types + tests
```

Then open the folder in Claude Code and run:

```
/make-video scripts/000-plantilla.md
```

That is a 4-scene, ~30 s smoke test. It should end with `output/000-plantilla/final_v1.mp4` in your voice.

First time only (recommended): `.venv/bin/python -m tools.voice_test` renders a few short samples across ElevenLabs models and presets into `output/_voice_test/`; listen and write your pick into `config.yaml → tts`.

## How an episode works

1. **Write the script** in the format of `scripts/_TEMPLATE.md` (full example: `scripts/001-que-es-un-llm.md`). Easiest: a claude.ai project with `series/PROJECT_INSTRUCTIONS.md` as instructions and `series/BIBLE.md` + `scripts/_TEMPLATE.md` as knowledge. One chat = one episode.
2. Save it as `scripts/NNN-slug.md` and run `/make-video scripts/NNN-slug.md`.
3. Listen to `output/NNN-slug/voice_preview.mp3` → approve, or name the scene to fix (only that scene is re-billed).
4. Watch `final_v1.mp4` → feedback or "aprobado". Upload with `post.md` (caption, hashtags, cover frame).

## Folder map

| Path | What |
|---|---|
| `CLAUDE.md` | Rules Claude Code follows (roles, golden rules) |
| `.claude/skills/make-video/` | The `/make-video` pipeline, stage by stage |
| `.claude/agents/video-critic.md` | Independent reviewer of the stills |
| `series/` | **Your taste:** bible (tone, structure), design system, pronunciation, learnings |
| `scripts/` | Your scripts (`_TEMPLATE.md`, `000-plantilla.md` smoke test, `001` example) |
| `templates/` | Episode HTML shell (fonts, colour tokens, themes) and motion helpers (`fx.js`) |
| `tools/` | Typed Python steps: script check, ElevenLabs TTS (cache + char log + cap), captions, SFX, finalize, QA gate |
| `longform/` | Experimental talking-head mode (see roadmap) |
| `config.yaml` | Machinery: TTS model and settings, spend cap, fps, loudness |
| `videos/`, `output/` | Generated per episode (media is gitignored) |

## Where to change things

| Want to change | Edit |
|---|---|
| Colours, fonts, motion | `series/design.md` (+ `templates/shell.html`) |
| A word the voice mispronounces | `series/pronunciation.yaml` |
| Tone, structure, curriculum | `series/BIBLE.md` |
| A rule Claude must always follow | `series/LEARNINGS.md` |
| Voice model/settings, spend cap, fps | `config.yaml` |

## Cost notes

The only paid service is ElevenLabs, billed per character of narration. A 2–2.5 min episode is ~300–380 words ≈ **2,000–2,500 characters** per full narration. Every scene is cached by text + voice + model + settings, so fixing one line re-bills only that line. `tools/tts_elevenlabs.py` logs every call to `videos/EP/tts_log.jsonl` and refuses to go over `config.yaml → tts.max_chars_per_episode` (default 7,500 ≈ 3 full narrations) unless you say yes. Check current ElevenLabs plan prices on their site. Claude Code usage is on your own Claude plan. Rendering and SFX run locally.

## Community

Questions, show-and-tell, help: **Discord → DISCORD_INVITE_URL**. Bugs and feature ideas: GitHub issues. See [CONTRIBUTING.md](CONTRIBUTING.md) and the [roadmap](docs/ROADMAP.md).

## License

MIT (see `LICENSE`). Third-party components: `THIRD_PARTY_NOTICES.md`. Use your own voice, or one you have explicit permission to clone.
