# Third-party notices

Escenai is MIT-licensed (see `LICENSE`). It includes or installs the following third-party work.

## Vendored (copied into this repo)

| Component | Where | License | Source |
|---|---|---|---|
| video-director `qa_video.py` | `tools/vendor/video_director/` | MIT, © 2026 win4r (copy in that folder's `LICENSE`) | https://github.com/win4r/video-director @ `02d1912` (see `PROVENANCE.md`) |
| Inter (variable) | `assets/fonts/Inter-Variable.ttf` | SIL Open Font License 1.1 (`assets/fonts/OFL-Inter.txt`) | https://github.com/rsms/inter |
| Space Grotesk (variable) | `assets/fonts/SpaceGrotesk-Variable.ttf` | SIL Open Font License 1.1 (`assets/fonts/OFL-SpaceGrotesk.txt`) | https://github.com/floriankarsten/space-grotesk |
| JetBrains Mono (variable) | `assets/fonts/JetBrainsMono-Variable.ttf` | SIL Open Font License 1.1 (`assets/fonts/OFL-JetBrainsMono.txt`) | https://github.com/JetBrains/JetBrainsMono |

## Installed, not vendored

| Component | How | License |
|---|---|---|
| HyperFrames skills (`hyperframes`, `hyperframes-cli`, `hyperframes-registry`, `media-use`, …) | `npx skills add heygen-com/hyperframes`; pinned commit in `skills-lock.json` | Apache-2.0 (heygen-com/hyperframes) |
| earshot (SFX bank) | `make sfx-env`, pinned to a commit SHA in the `Makefile`, installed without its ML dependencies | MIT (Leonxlnx/earshot) |
| GSAP | loaded from jsDelivr by `templates/shell.html` | GSAP standard license (free, see gsap.com) |
| Python packages | `requirements.txt`, `requirements-earshot.txt` (pinned) | their own licenses |

ElevenLabs is a paid third-party service used with your own account and API key; its terms apply to your use of it.
