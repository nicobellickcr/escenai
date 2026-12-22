# Third-party notices

Escenai is MIT-licensed (see `LICENSE`). It includes or installs the following third-party work.

## Vendored (copied into this repo)

| Component | Where | License | Source |
|---|---|---|---|
| video-director `qa_video.py` | `tools/vendor/video_director/` | MIT, © 2026 win4r (copy in that folder's `LICENSE`) | https://github.com/win4r/video-director @ `02d1912` (see `PROVENANCE.md`) |
| Inter (variable) | `assets/fonts/Inter-Variable.ttf` | SIL Open Font License 1.1 (`assets/fonts/OFL-Inter.txt`) | https://github.com/rsms/inter |
| Space Grotesk (variable) | `assets/fonts/SpaceGrotesk-Variable.ttf` | SIL Open Font License 1.1 (`assets/fonts/OFL-SpaceGrotesk.txt`) | https://github.com/floriankarsten/space-grotesk |
| JetBrains Mono (variable) | `assets/fonts/JetBrainsMono-Variable.ttf` | SIL Open Font License 1.1 (`assets/fonts/OFL-JetBrainsMono.txt`) | https://github.com/JetBrains/JetBrainsMono |
| three.js r184 (+ addons `RoundedBoxGeometry`, `RoomEnvironment`) | `templates/cine/assets/vendor/three-r184.min.js` | MIT, © 2010-2026 three.js authors (full text in `templates/cine/assets/vendor/LICENSE-three.txt`, copied into each cine episode with the vendor folder) | https://github.com/mrdoob/three.js (r184), bundled as one esbuild IIFE (`window.THREE`) so cine renders never touch the network |

## Installed, not vendored

| Component | How | License |
|---|---|---|
| HyperFrames skills (`hyperframes`, `hyperframes-cli`, `hyperframes-registry`, `media-use`, …) | `npx skills add heygen-com/hyperframes`; pinned commit in `skills-lock.json`; the CLI sends usage statistics unless you turn them off (`docs/camara.md`) | Apache-2.0 (heygen-com/hyperframes) |
| earshot (SFX bank) | `make sfx-env`, pinned to a commit SHA in the `Makefile`, installed without its ML dependencies | MIT (Leonxlnx/earshot) |
| GSAP | loaded from jsDelivr by `templates/shell.html` and `templates/cine/index.html` | GSAP standard license (free, see gsap.com) |
| Python packages | `requirements.txt`, `requirements-earshot.txt` (pinned) | their own licenses |
| transcribe.cpp (`transcribe-cpp`) | optional, `requirements-camara.txt` | MIT |
| MediaPipe (+ OpenCV) | optional, `requirements-camara.txt`; its face and person models download on first use, checked by SHA-256; it sends usage metrics to Google, not images (`docs/camara.md`) | Apache-2.0 |
| Playwright | optional, `requirements-camara.txt`; drives the Google Chrome already installed | Apache-2.0 |
| pyspellchecker | optional, `requirements-camara.txt` | MIT |
| Cohere Transcribe 2.0 Nano (speech model, 528 MB) | downloads on first use of `tools.footage`, checked by SHA-256 | Apache-2.0 |
| Apple voice isolation and person masks | part of macOS 15+, called by `tools/footage/native/*.swift`; nothing of Apple's is included | macOS licence of the user's own Mac |

ElevenLabs is a paid third-party service used with your own account and API key; its terms apply to your use of it.
