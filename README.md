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

- A Mac, or a Windows 10/11 PC (beta)
- The **Claude desktop app** on a paid plan (Pro or above): Escenai runs in its **Code** tab
- An [ElevenLabs](https://elevenlabs.io) account with **your cloned voice** (Instant Voice Clone, ~2 min of clean audio) and an API key with Text to Speech access

No coding or terminal needed: Claude installs the rest with you.

## Install (≈ 15 minutes)

1. **Download:** green **Code → Download ZIP** on this page; unzip and move the folder to **Documents**.
2. **Open it in Claude:** Claude desktop app → **Code** tab → under the prompt box pick **Local** → **Open folder…** → the Escenai folder that has **`CLAUDE.md` and `README.md` directly inside**. On Windows, "Extract all" nests a folder inside another (`escenai-master\escenai-master`): open the inner one. Type `/` and check that `/empezar` shows up.
3. **Type `/empezar`** and follow along. Claude guides you, in Spanish, through 5 steps: install → your series (topic, offer, CTA) → your look → your first script → your first video. Close it halfway and it resumes where you left off. Claude checks what's missing (Python, Node, ffmpeg…) and installs it with you. On Mac, Homebrew asks for your password (you type it); on Windows, you accept the "allow changes?" prompts and reopen the Claude app when asked.
4. **Your ElevenLabs keys** go in the `.env` file Claude opens for you. **Never paste them in a chat or in Discord.**
5. Claude finishes with a 30-second **test video** in your voice.

Comfortable with git? `git clone https://github.com/nicobellickcr/escenai.git` and open that folder instead.

**Stay up to date:** type `/actualizar`. It brings in engine improvements without touching your series, scripts or videos.

## Your topic, your business

Escenai works for any topic: sales, fitness, finance, cooking, your SaaS, your community. Type **`/mi-serie`** and Claude sets up your series with you: what you talk about, for whom, what you sell, what viewers should do at the end (your CTA) and how long each video is (30 s to 2.5 min). Then **`/guion`** writes each episode with you, inside Claude. Examples in `series/ejemplos/`.

## Your look, not anyone else's

Type **`/mi-estilo`**: Claude asks what you teach and the feel you want, then sets your background, colours, fonts and captions, and shows a preview frame before any voice is spent. It all lives in one file: `series/estilo.yaml`.

8 starter backgrounds (chalkboard, whiteboard, notebook, paper, minimal, space, neon, grid), 13 free fonts, and your own brand colours:

![Escenai backgrounds](docs/estilos.png)

## Cinema mode (new)

Want your video to feel like a short film? Set **`modo: cine`** (for the whole series in `series/estilo.yaml`, or in one script's front matter; `/mi-estilo` does it for you): real or photoreal B-roll with its licence logged, 3D objects with a continuous camera, numbered callouts, counters and a loop ending, all in **your** colours. Free stock via a Pixabay key; paid AI footage stays off until you set caps and say yes per shot. Guide (Spanish): [docs/cine.md](docs/cine.md). Hook and story rules for both modes: [docs/ganchos.md](docs/ganchos.md).

## You on camera (new)

Film yourself with your phone and hand over the video: takes matched to your script, frame-exact cuts, clean voice, even colour that keeps **your** skin tone, graphics **behind** you, and captions with the real timing of your voice. It can also film a web page or your app frame by frame, sharp when zoomed. Your video and audio are processed on your computer; Claude reads what you said and looks at single frames to review it. One extra install: `python tools/setup.py --camara`. Guide (Spanish): [docs/camara.md](docs/camara.md).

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
| Background, colours, fonts, captions | `series/estilo.yaml` (or `/mi-estilo`) |
| Mode (animated or cinema) | `series/estilo.yaml → modo` (or `modo:` in one script) |
| Motion and layout rules | `series/design.md` |
| A word the voice mispronounces | `series/pronunciation.yaml` |
| Tone, structure, curriculum | `series/BIBLE.md` |
| A rule Claude must always follow | `series/LEARNINGS.md` |
| Voice model/settings, spend cap, fps | `config.yaml` |

## Cost notes

The only paid service is ElevenLabs, billed per character of narration. A 2–2.5 min episode is ~300–380 words ≈ **2,000–2,500 characters** per full narration. Every scene is cached by text + voice + model + settings, so fixing one line re-bills only that line. `tools/tts_elevenlabs.py` logs every call to `videos/EP/tts_log.jsonl` and refuses to go over `config.yaml → tts.max_chars_per_episode` (default 7,500 ≈ 3 full narrations) unless you say yes. Check current ElevenLabs plan prices on their site. Claude Code usage is on your own Claude plan. Rendering and SFX run locally.

## Community

Questions, show-and-tell, help: **Discord → https://discord.gg/MaEqa3ztGM**. Bugs and feature ideas: GitHub issues. See [CONTRIBUTING.md](CONTRIBUTING.md) and the [roadmap](docs/ROADMAP.md).

## License

MIT (see `LICENSE`). Third-party components: `THIRD_PARTY_NOTICES.md`. Use your own voice, or one you have explicit permission to clone.
