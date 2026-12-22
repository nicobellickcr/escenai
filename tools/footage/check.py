"""Checks on a finished film, for the faults a still picture never shows.

heard      every word of the captions can be heard over the music and the effects
balance    the voice stays above everything else, scene by scene
mouth      no caption sits on the speaker's mouth
blinks     one-frame glitches
phone      banding after a social network compresses the film again, and frames of that copy to look at
spelling   words on screen that lost their accent
sources    the renderer did not skip a missing file

A FAIL has to be fixed. A LOOK needs a person's eyes or ears.
"""

from __future__ import annotations

import html.parser
import importlib
import json
import re
import tempfile
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, Field

from tools.footage import align, hear, takes, voice
from tools.footage.cut import Edl
from tools.footage.face import F64, HEIGHT, LOOK_H, LOOK_W, FaceFinder
from tools.footage.media import SAMPLE_RATE, Audio, frames, probe, read_wav, run, sound

Level = Literal["ok", "LOOK", "FAIL"]


class CheckConfig(BaseModel, frozen=True):
    """`footage.check` in config.yaml."""

    unheard: float = 0.12  # share of a scene's words the transcriber may miss before it is a fault
    voice_min_db: float = 6.0  # voice above everything else in the mix
    voice_low_db: float = 9.0
    blink: float = 12.0  # brightness jump (0-255) of a single frame
    calm: float = 8.0  # what counts as no movement around it
    preview_kbps: int = 2500  # what a social network may leave of the film (an assumption, on the low side)
    banding: float = 5.0  # CAMBI: 0 none, 5 starts to annoy, 24 unwatchable
    faces_per_s: int = 2
    caption_px: int = 70  # height of a caption line
    mouth_covered: float = 0.2  # share of the mouth a caption may touch
    spelling_ok: list[str] = Field(default_factory=list)


DEFAULTS = CheckConfig()


class Finding(BaseModel, frozen=True):
    check: str
    level: Level
    text: str


Check = Callable[[], list[Finding]]


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


# --- sound ---


def unheard(said: Sequence[str], heard: Sequence[str]) -> list[str]:
    """Caption words the transcriber did not find in the mix. Small words don't count: it drops them."""
    found = {i for i, _ in align.pairs([takes.norm(w) for w in said], [takes.norm(w) for w in heard])}
    loose = takes.squash(" ".join(heard))
    return [
        w
        for i, w in enumerate(said)
        if i not in found and len(takes.squash(w)) > 3 and takes.squash(w) not in loose
    ]


def check_heard(
    mix: Audio, project: Path, edl: Edl, ears: hear.Transcriber, cfg: CheckConfig
) -> list[Finding]:
    x = voice.resample(mix, SAMPLE_RATE, hear.RATE)
    lines = {v["id"]: [w["text"] for w in v["words"]] for v in _json(project / "audio_meta.json")["voices"]}
    out = []
    for k, s in edl.scenes.items():
        said = lines.get(k, [])
        cuts = [(s.start + a, s.start + b) for a, b in zip(s.cuts, [*s.cuts[1:], s.dur], strict=True)]
        got = hear.listen(ears, x, [(s.start, s.start + s.dur)], cuts)[0]
        lost = unheard(said, [w.text for w in got.words])
        if lost:
            level: Level = "FAIL" if len(lost) / max(len(said), 1) > cfg.unheard else "LOOK"
            out.append(Finding(check="heard", level=level, text=f"{k} at {s.start:.1f} s: {', '.join(lost)}"))
    return out


def above(mix: F64, stem: F64) -> float:
    """dB between the voice and everything else in the mix. The voice is found in it at any gain and delay."""
    size = 1 << int(np.ceil(np.log2(2 * len(mix))))
    c = np.fft.irfft(np.fft.rfft(mix, size) * np.conj(np.fft.rfft(stem, size)))
    lag = int(np.argmax(np.abs(c)))
    moved = np.roll(stem, lag - size if lag > size // 2 else lag)
    power = float(moved @ moved)
    gain = float(mix @ moved) / max(power, 1e-12)
    rest = mix - gain * moved
    return float(10 * np.log10((gain * gain * power + 1e-12) / (float(rest @ rest) + 1e-12)))


def check_balance(mix: Audio, project: Path, edl: Edl, cfg: CheckConfig) -> list[Finding]:
    stem = read_wav(project / "assets/voice/stem.wav")
    x, v = (np.asarray(voice.resample(a, SAMPLE_RATE, hear.RATE), np.float64) for a in (mix, stem))
    n, out, rows = min(len(x), len(v)), [], []
    for k, s in edl.scenes.items():
        a, b = int(s.start * hear.RATE), min(n, int((s.start + s.dur) * hear.RATE))
        if b - a < hear.RATE // 4 or not np.any(v[a:b]):
            continue
        db = above(x[a:b], v[a:b])
        rows.append(db)
        if db < cfg.voice_low_db:
            level: Level = "FAIL" if db < cfg.voice_min_db else "LOOK"
            out.append(
                Finding(
                    check="balance", level=level, text=f"{k}: the voice is only {db:.0f} dB above the rest"
                )
            )
    if rows and not out:
        out.append(
            Finding(check="balance", level="ok", text=f"voice {min(rows):.0f} dB above the rest or more")
        )
    return out


# --- picture ---


def blinks(small: F64, cfg: CheckConfig) -> list[int]:
    """Frames far from both neighbours in a calm picture. A camera glide changes several in a row."""
    d = np.abs(np.diff(small, axis=0)).mean((1, 2))
    quiet = range(2, len(small) - 2)
    return [n for n in quiet if min(d[n - 1], d[n]) > cfg.blink and max(d[n - 2], d[n + 1]) < cfg.calm]


def check_blinks(film: Path, fps: float, cfg: CheckConfig) -> list[Finding]:
    small = np.array([f.mean(2) for f in frames(film, 54, 96)], np.float64)
    return [
        Finding(check="blinks", level="FAIL", text=f"one frame at {n / fps:.3f} s")
        for n in blinks(small, cfg)
    ]


def on_mouth(mouth: tuple[float, float, float, float], bottom_px: int, cfg: CheckConfig) -> float:
    """Share of the mouth's height under the caption line."""
    top, end = HEIGHT - bottom_px - cfg.caption_px, HEIGHT - bottom_px
    y0, y1 = mouth[1] - mouth[3] / 2, mouth[1] + mouth[3] / 2
    return max(0.0, min(y1, end) - max(y0, top)) / max(y1 - y0, 1.0)


def caption_bottom(project: Path) -> int:
    """Px from the bottom edge to the captions: set in their page (captions --bottom), else by the look."""
    page = (project / "compositions/captions.html").read_text(encoding="utf-8")
    index = project / "index.html"
    look = index.read_text(encoding="utf-8") if index.exists() else ""
    places = (
        (r"bottom: (\d+)px;", page),
        (r"--cap-bottom:\s*(\d+)px", look),
        (r"--cap-bottom, (\d+)px", page),
    )
    return next((int(found[-1]) for how, text in places if (found := re.findall(how, text))), 0)


def check_mouth(film: Path, project: Path, finder: FaceFinder, cfg: CheckConfig) -> list[Finding]:
    page = project / "compositions/captions.html"
    if not page.exists():
        return []
    bottom = caption_bottom(project)
    shown = [(c["start"], c["end"], c.get("bottom", bottom)) for c in _json(project / "captions.json")]
    hits, step = [], 1000 // cfg.faces_per_s
    for i, frame in enumerate(frames(film, LOOK_W, LOOK_H, "rgb24", rate=cfg.faces_per_s)):
        t = (i + 0.5) / cfg.faces_per_s
        seen = finder.find(frame, i * step)
        if seen and any(
            a <= t < b and on_mouth(seen.mouth, px, cfg) > cfg.mouth_covered for a, b, px in shown
        ):
            hits.append(t)
    if not hits:
        return []
    when = ", ".join(f"{t:.1f}" for t in hits[:12]) + (" …" if len(hits) > 12 else "")
    return [
        Finding(
            check="mouth", level="LOOK", text=f"a caption sits on the mouth at {when} s (captions --bottom)"
        )
    ]


def cambi(film: Path, folder: Path, seconds: float, samples: int = 24) -> F64:
    """Banding of some frames spread over the film."""
    raw, out = folder / "s.y4m", folder / "cambi.json"
    pick = f"fps={samples / max(seconds, 1):.4f}"
    run(["ffmpeg", "-v", "error", "-y", "-i", str(film), "-vf", pick, "-pix_fmt", "yuv420p", str(raw)])
    run(["vmaf", "-r", str(raw), "-d", str(raw), "-n", "--feature", "cambi", "--json", "-o", str(out), "-q"])
    raw.unlink()
    return np.array([f["metrics"]["cambi"] for f in _json(out)["frames"]], np.float64)


def check_phone(film: Path, out: Path, seconds: float, cfg: CheckConfig) -> list[Finding]:
    """Compress the film like a social network would, measure banding, leave a sheet of phone-size frames."""
    out.mkdir(parents=True, exist_ok=True)
    copy, sheet = out / "phone_copy.mp4", out / "phone_copy.jpg"
    rate = ["-b:v", f"{cfg.preview_kbps}k", "-maxrate", f"{cfg.preview_kbps * 3 // 2}k", "-bufsize", "5000k"]
    run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-i",
            str(film),
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            *rate,
            "-an",
            str(copy),
        ]
    )
    tiles = f"fps={12 / max(seconds, 1):.4f},scale=360:-2:flags=area,tile=6x2:padding=6"
    run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-i",
            str(copy),
            "-vf",
            tiles,
            "-frames:v",
            "1",
            "-q:v",
            "3",
            str(sheet),
        ]
    )
    look = Finding(
        check="phone", level="LOOK", text=f"{sheet}: grain still grain, small words still readable?"
    )
    try:
        with tempfile.TemporaryDirectory() as tmp:
            ours, theirs = (float(np.sort(cambi(f, Path(tmp), seconds))[-3:].mean()) for f in (film, copy))
    except OSError:
        return [look, Finding(check="phone", level="LOOK", text="banding not measured: install vmaf")]
    level: Level = "FAIL" if ours > cfg.banding else "LOOK" if theirs > cfg.banding else "ok"
    text = f"banding {ours:.1f} in the film, {theirs:.1f} once compressed (annoying from {cfg.banding:g})"
    return [look, Finding(check="phone", level=level, text=text)]


# --- words on screen ---


class _Visible(html.parser.HTMLParser):
    """The text of a page: no styles, no scripts."""

    def __init__(self) -> None:
        super().__init__()
        self.off = 0
        self.text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.off += tag in ("style", "script")

    def handle_endtag(self, tag: str) -> None:
        self.off -= tag in ("style", "script")

    def handle_data(self, data: str) -> None:
        if not self.off and data.strip():
            self.text.append(data.strip())


def visible(page: str) -> str:
    reader = _Visible()
    reader.feed(page)
    return " ".join(reader.text)


def lost_accents(text: str, known: dict[str, str], fine: Callable[[str], bool]) -> dict[str, str]:
    """Words that are only Spanish with an accent they don't have: "tambien" → "también"."""
    words = {w.lower() for w in re.findall(r"[^\W\d_]{3,}", text)}
    return {w: known[takes.norm(w)] for w in sorted(words) if not fine(w) and takes.norm(w) in known}


def check_spelling(project: Path, language: str, cfg: CheckConfig) -> list[Finding]:
    try:
        checker: Any = importlib.import_module("spellchecker").SpellChecker(language=language)
    except (ImportError, ValueError):
        return [Finding(check="spelling", level="LOOK", text="not checked: install pyspellchecker")]
    known = {takes.norm(w): w for w in checker.word_frequency.words() if takes.norm(w) != w}
    allowed = {w.lower() for w in cfg.spelling_ok}
    out = []
    for page in sorted((project / "compositions").glob("*.html")):
        wrong = lost_accents(
            visible(page.read_text(encoding="utf-8")), known, lambda w: w in checker or w in allowed
        )
        for a, b in wrong.items():
            out.append(Finding(check="spelling", level="FAIL", text=f"{page.name}: {a} → {b}"))
    return out


# a bare 404 is usually a frame number: "Capturing frame 404/900"
LOST = r"source is missing|ENOENT|(status of|HTTP) 404|\b404 (\(?not found|loading)|failed to load"
LOST += r"|could not be resolved on disk"


def check_sources(project: Path) -> list[Finding]:
    """A render ends well even when a video or an image was not found: only the log says so."""
    log = project / "renders/render.log"
    if not log.exists():
        return [
            Finding(
                check="sources", level="LOOK", text="no renders/render.log: save the render's output there"
            )
        ]
    lines = [x.strip() for x in log.read_text(encoding="utf-8", errors="replace").splitlines()]
    return [
        Finding(check="sources", level="FAIL", text=x[:200])
        for x in lines
        if re.search(LOST, x, re.IGNORECASE)
    ]


# --- all of them ---


def check(
    film: Path,
    project: Path,
    ears: hear.Transcriber,
    finder: FaceFinder,
    language: str = "es",
    cfg: CheckConfig = DEFAULTS,
) -> Iterator[Finding]:
    """Every check, the slow ones side by side. A check that finds nothing says so."""
    edl = Edl.model_validate(_json(project / "edl.json"))
    info, mix = probe(film), sound(film)
    seconds = info.duration
    slow: dict[str, Check] = {
        "heard": lambda: check_heard(mix, project, edl, ears, cfg),
        "blinks": lambda: check_blinks(film, info.fps, cfg),
        "mouth": lambda: check_mouth(film, project, finder, cfg),
        "phone": lambda: check_phone(film, project / "qa", seconds, cfg),
        "balance": lambda: check_balance(mix, project, edl, cfg),
        "spelling": lambda: check_spelling(project, language, cfg),
        "sources": lambda: check_sources(project),
    }
    with ThreadPoolExecutor(3) as pool:
        jobs = {name: pool.submit(go) for name, go in slow.items()}
        for name, job in jobs.items():
            yield from job.result() or [Finding(check=name, level="ok", text="nothing found")]
