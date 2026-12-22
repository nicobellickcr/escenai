"""Start the film: one page per scene with the camera layers in place, and the index that plays them in order.

The pages come from templates/camara and the page around them from templates/shell.html; `tools.estilo apply`
then colours both with the creator's look.
scene.html          {{ID}} {{DUR}}: the graded shot
scene_behind.html   the same with the cut-out on top, for scenes where something is drawn behind the person
scene_screen.html   {{SHOT}}: a filmed page (tools.screen) on top and the person below
"""

from __future__ import annotations

import math
import re
import shutil
from pathlib import Path

from tools.footage.cut import Edl
from tools.footage.media import MediaError

SOUNDS = (("vo", "assets/voice/stem.wav"), ("bgm", "assets/bgm/track.wav"), ("sfx", "assets/sfx/bed.wav"))
SCRIPTS = ("fx.js", "cam/track.js", "cam.js", "screen/screens.js", "screen.js")
LENGTH, STAGE = 'data-duration="15"', '<div id="bg" data-layout-ignore></div>'


def on_frame(t: float, fps: int) -> float:
    """At or just before the frame, never after: a host that starts late shows one empty frame."""
    return math.floor(round(t * fps) / fps * 1e6) / 1e6


def _host(name: str, start: float, dur: float, track: int, kind: str, z: int) -> str:
    page = f'data-composition-id="{name}" data-composition-src="compositions/{name}.html"'
    when = f'data-start="{start}" data-duration="{dur}" data-track-index="{track}" data-track-kind="{kind}"'
    size = 'data-width="1080" data-height="1920"'
    return f'      <div id="{name}" {page} {when} {size} style="z-index: {z}"></div>'


def index_page(shell: str, edl: Edl, sounds: list[tuple[str, str]], captions: bool) -> str:
    rows = [STAGE]
    for k, s in edl.scenes.items():
        a, b = on_frame(s.start, edl.fps), on_frame(s.start + s.dur, edl.fps)
        rows.append(_host(k, a, round(b - a, 6), 1, "graphics", 10))
    if captions:
        rows.append(_host("captions", 0, edl.total, 5, "captions", 50))
    for i, (name, path) in enumerate(sounds):
        rows.append(
            f'      <audio id="{name}" src="{path}" data-start="0" data-duration="{edl.total}" '
            f'data-track-index="{10 + i}" data-volume="1"></audio>'
        )
    links = ['    <link rel="stylesheet" href="assets/cam.css" />']
    links += [f'    <script src="assets/{s}"></script>' for s in SCRIPTS]
    page = shell
    for mark, new in (
        (LENGTH, f'data-duration="{edl.total}" data-fps="{edl.fps}"'),
        ("  </head>", "\n".join([*links, "  </head>"])),
        (STAGE, "\n".join(rows)),
    ):
        if page.count(mark) != 1:
            raise MediaError(f"templates/shell.html changed: {mark!r} should be in it once")
        page = page.replace(mark, new)
    return page


def _stub(project: Path, scene: str, screens: dict[str, str]) -> str:
    if scene in screens:
        return "scene_screen.html"
    return "scene_behind.html" if (project / "assets/cam" / f"fg_{scene}.webm").exists() else "scene.html"


def _helpers(project: Path, templates: Path, shell: str) -> None:
    """The camera scripts, motion helpers and base fonts, unless the episode already has its own copy."""
    fonts = templates.parent / "assets/fonts"
    needed = {"fx.js": templates / "fx.js"}
    needed |= {p.name: p for p in sorted((templates / "camara/assets").iterdir())}
    needed |= {f"fonts/{f}": fonts / f for f in re.findall(r"assets/fonts/([\w.-]+)", shell)}
    for name, source in needed.items():
        copy = project / "assets" / name
        if not copy.exists():
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, copy)
    recordings = project / "assets/screen/screens.js"
    if not recordings.exists():
        recordings.parent.mkdir(parents=True, exist_ok=True)
        recordings.write_text("window.SCREENS={};\n", encoding="utf-8")


def scaffold(project: Path, templates: Path, screens: dict[str, str] | None = None) -> list[str]:
    """Write index.html and the scene pages that don't exist yet. Returns the pages it made.

    `screens` says which scenes show a filmed page and which shot: {"s02": "demo"}.
    """
    screens = screens or {}
    edl = Edl.model_validate_json((project / "edl.json").read_text(encoding="utf-8"))
    if unknown := set(screens) - set(edl.scenes):
        raise MediaError(f"no such scene: {', '.join(sorted(unknown))}")
    for k, shot in screens.items():
        page = project / "compositions" / f"{k}.html"
        if page.exists() and f"assets/screen/{shot}.mp4" not in page.read_text(encoding="utf-8"):
            raise MediaError(
                f"{page} already exists and doesn't play {shot}: rename it and run again, "
                f"or add the shot by hand and leave out {k}={shot}"
            )
    shell = (templates / "shell.html").read_text(encoding="utf-8")
    _helpers(project, templates, shell)
    (project / "compositions").mkdir(exist_ok=True)
    made = []
    for k, s in edl.scenes.items():
        page = project / "compositions" / f"{k}.html"
        if page.exists():
            continue
        stub = (templates / "camara" / _stub(project, k, screens)).read_text(encoding="utf-8")
        for name, value in (("ID", k), ("DUR", str(s.dur)), ("SHOT", screens.get(k, ""))):
            stub = stub.replace("{{" + name + "}}", value)
        page.write_text(stub, encoding="utf-8")
        made.append(k)
    sounds = [(n, p) for n, p in SOUNDS if (project / p).exists()]
    captions = (project / "compositions/captions.html").exists()
    (project / "index.html").write_text(index_page(shell, edl, sounds, captions), encoding="utf-8")
    return made


def missing_clips(project: Path) -> list[str]:
    """Camera layers the film plays and nobody made: each one stops the render."""
    index = (project / "index.html").read_text(encoding="utf-8")  # a page set aside is not in the film
    names = re.findall(r'data-composition-src="([^"]+)"', index)
    pages = [(project / name).read_text(encoding="utf-8") for name in names]
    played = {c for page in pages for c in re.findall(r'src="(assets/cam/[^"]+)"', page)}
    return sorted(c for c in played if not (project / c).exists())
