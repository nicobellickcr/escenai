"""Several camera clips as one recording, so every later step works on a single file.

The picture is copied, not encoded again, unless the clips differ. The sound is decoded clip by clip and
laid on the same clock: in every clip it ends some milliseconds before or after the picture, and a plain
`-c copy` join adds those up until the lips are off.
"""

from __future__ import annotations

import math
import re
import shutil
import sys
import tempfile
from collections import Counter
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np

from tools.footage import cache, hdr
from tools.footage.cut import BT709, run_with_table, to_film
from tools.footage.media import (
    SAMPLE_RATE,
    Audio,
    Media,
    MediaError,
    fast_decode,
    probe,
    run,
    sound,
    write_wav,
)

VIDEOS = {".mov", ".mp4", ".m4v", ".mkv", ".webm", ".avi", ".mts", ".m2ts", ".3gp"}
X264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "12", *BT709]
CONVERTED_BYTES_S = 8_000_000  # measured: 5.4 million a second at 60 fps, several times an iPhone's HEVC
SPARE_BYTES = 2 * 10**9  # room the disk must keep for everything that comes after


def _by_name(path: Path) -> list[str | int]:
    """IMG_9 before IMG_10."""
    return [int(t) if t.isdecimal() else t for t in re.split(r"(\d+)", path.name.lower())]


def in_folder(folder: Path, skip: Path) -> list[Media]:
    """Every video in a folder, in the order it was filmed; by name when a clip does not say when."""
    names = [p for p in folder.iterdir() if p.suffix.lower() in VIDEOS and not p.name.startswith(".")]
    found = [probe(p) for p in sorted(names, key=_by_name) if p.resolve() != skip.resolve()]
    if not found:
        raise MediaError(f"no videos in {folder}")
    times = [m.recorded for m in found if m.recorded]
    if len(times) < len(found):
        return found
    return [m for _, m in sorted(zip(times, found, strict=True), key=lambda pair: pair[0])]


def joined(paths: Sequence[Path], project: Path, say: Callable[[str], None] = print) -> Path:
    """The recording to work on: the clip itself when there is one, or all of them in src/joined.mov."""
    out = project / "src/joined.mov"
    found = [m for p in paths for m in (in_folder(p, out) if p.is_dir() else [probe(p)])]
    clips = [m for m in found if m.has_audio] or found[:1]
    if silent := [m.path.name for m in found if m not in clips]:
        say(f"left out, no sound: {', '.join(silent)}")
    if len(clips) == 1:
        return clips[0].path
    fps = Counter(m.film_fps for m in clips).most_common(1)[0][0]
    slots = [math.ceil(m.duration * fps - 0.01) for m in clips]  # whole frames: every clip starts on one
    starts = [sum(slots[:i]) / fps for i in range(len(clips))]
    say(f"{len(clips)} clips joined in this order (time in the recording):")
    say("\n".join(f"  {t:7.1f} s  {m.path.name}" for t, m in zip(starts, clips, strict=True)))
    made = cache.key(*(cache.stamp(m.path) for m in clips), cache.code(hdr, sys.modules[__name__]))
    mark = out.with_suffix(".key")
    if not cache.fresh(mark, made, [out]):
        out.parent.mkdir(parents=True, exist_ok=True)
        _need_room(clips, out.parent)
        _join(clips, slots, fps, out, say)
        cache.remember(mark, made)
    return out


def _need_room(clips: Sequence[Media], folder: Path) -> None:
    size = sum(m.path.stat().st_size for m in clips)
    if _odd(clips):  # the converted clips and the joined copy are on the disk at the same time
        size = round(2 * CONVERTED_BYTES_S * sum(m.duration for m in clips))
    need = size + SPARE_BYTES
    if shutil.disk_usage(folder).free < need:
        raise MediaError(
            f"joining the clips needs {need / 1e9:.0f} GB free on the disk: make room and run it again"
        )


def _odd(clips: Sequence[Media]) -> list[Media]:
    """The clips whose picture cannot follow the others' without encoding it again."""
    usual = Counter(m.stream for m in clips).most_common(1)[0][0]
    return [m for m in clips if m.stream != usual]


def _join(
    clips: Sequence[Media], slots: Sequence[int], fps: int, out: Path, say: Callable[[str], None]
) -> None:
    with tempfile.TemporaryDirectory(dir=out.parent) as d:
        work = Path(d)
        pictures = [(m.path, m.start) for m in clips]
        if odd := _odd(clips):
            usual = next(m for m in clips if m not in odd)
            say(f"most clips are {usual.format}. Different:")
            say("\n".join(f"  {m.path.name}: {m.format}" for m in odd))
            say("so every clip is converted to one format first, which takes a while")
            pictures = [(_same_format(m, fps, work / f"{i}.mp4"), 0.0) for i, m in enumerate(clips)]
        voice = work / "voice.wav"
        write_wav(
            voice, np.concatenate([_slot(sound(m.path), n, fps) for m, n in zip(clips, slots, strict=True)])
        )
        rows = [
            f"file '{_quoted(p)}'\ninpoint {start:.6f}\nduration {n / fps:.6f}\n"
            for (p, start), n in zip(pictures, slots, strict=True)
        ]
        (work / "list.txt").write_text("ffconcat version 1.0\n" + "".join(rows), encoding="utf-8")
        # copyts and inpoint: ffmpeg starts counting at the clip's first sound packet, which begins before the
        # picture does, and every frame would be up to 50 ms late
        run(
            ["ffmpeg", "-v", "error", "-y", "-copyts", "-f", "concat", "-safe", "0", "-i",
             str(work / "list.txt"), "-i", str(voice), "-map", "0:v:0", "-map", "1:a:0", "-c", "copy",
             str(work / "all.mov")]
        )  # fmt: skip
        (work / "all.mov").replace(out)


def _slot(x: Audio, frames: int, fps: int) -> Audio:
    """A clip's sound, exactly as long as its picture."""
    n = frames * SAMPLE_RATE // fps
    return np.pad(x[:n], (0, max(0, n - len(x))))


def _quoted(path: Path) -> str:
    return path.resolve().as_posix().replace("'", "'\\''")


def _same_format(clip: Media, fps: int, out: Path) -> Path:
    """The clip as the film needs it: upright, 1080x1920, normal colour, the film's frame rate."""
    # no B-frames: a clip that starts exactly at 0 keeps its place when it is joined
    look = f"fps={fps},{to_film(clip)}"
    run_with_table(
        clip,
        ["ffmpeg", "-v", "error", "-y", *fast_decode(), "-i", str(clip.path.resolve()), "-an", "-vf", look,
         *X264, "-bf", "0", "-g", str(fps // 2), str(out.resolve())],
    )  # fmt: skip
    return out
