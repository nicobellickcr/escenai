"""Thin ffmpeg/ffprobe adapter: probe a camera file, decode its sound, run a command and fail loudly."""

from __future__ import annotations

import json
import os
import platform
import subprocess
import wave
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import numpy.typing as npt
from pydantic import BaseModel

Audio = npt.NDArray[np.float32]
SAMPLE_RATE = 48000  # the film's rate: every fps we use divides it


class MediaError(RuntimeError):
    pass


class Media(BaseModel):
    path: Path
    width: int  # as displayed, rotation applied
    height: int
    fps: float
    duration: float
    transfer: str
    full_range: bool
    has_audio: bool

    @property
    def hdr(self) -> bool:
        return self.transfer in {"arib-std-b67", "smpte2084"}

    @property
    def film_fps(self) -> int:
        """The camera's own rate, rounded: never convert 24 to 30, it stutters."""
        return round(self.fps)


@contextmanager
def quiet() -> Iterator[None]:
    """Native libraries print pages of GPU details straight to stderr while they load."""
    keep, null = os.dup(2), os.open(os.devnull, os.O_WRONLY)
    os.dup2(null, 2)
    try:
        yield
    finally:
        os.dup2(keep, 2)
        os.close(keep)
        os.close(null)


def run(cmd: Sequence[str], stdin: bytes | None = None) -> bytes:
    done = subprocess.run(list(cmd), input=stdin, capture_output=True, check=False)
    if done.returncode:
        raise MediaError(f"{cmd[0]} failed: {done.stderr.decode(errors='replace')[-600:]}")
    return done.stdout


def fast_decode() -> list[str]:
    """Let the Mac's video chip read the camera file: the same pixels, a quarter less time on 4K."""
    return ["-hwaccel", "videotoolbox"] if platform.system() == "Darwin" else []


def _rate(text: str) -> float:
    num, _, den = text.partition("/")
    return float(num) / float(den or 1) if float(den or 1) else 0.0


def probe(path: Path) -> Media:
    if not path.exists():
        raise MediaError(f"no such file: {path}")
    out = run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)])
    data = json.loads(out)
    video = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    if video is None:
        raise MediaError(f"{path.name} has no picture")
    turn = next((abs(int(d["rotation"])) for d in video.get("side_data_list", []) if "rotation" in d), 0)
    w, h = int(video["width"]), int(video["height"])
    if turn in (90, 270):
        w, h = h, w
    return Media(
        path=path, width=w, height=h, fps=_rate(video["r_frame_rate"]),
        duration=float(data["format"]["duration"]), transfer=video.get("color_transfer", "unknown"),
        full_range=video.get("color_range") == "pc",
        has_audio=any(s["codec_type"] == "audio" for s in data["streams"]),
    )  # fmt: skip


def sound(path: Path, rate: int = SAMPLE_RATE, filters: str = "") -> Audio:
    """The file's sound as mono float samples."""
    extra = ["-af", filters] if filters else []
    raw = run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(path),
            "-vn",
            *extra,
            "-ac",
            "1",
            "-ar",
            str(rate),
            "-f",
            "f32le",
            "-",
        ]
    )
    return np.frombuffer(raw, np.float32)


def frames(
    path: Path, width: int, height: int, pixels: str = "bgr24", rate: int | None = None
) -> Iterator[npt.NDArray[np.uint8]]:
    """Every frame of a clip (or `rate` a second) as full-range BT.709 pixels, scaled to width x height."""
    look = f"scale={width}:{height}:flags=area:in_color_matrix=bt709:out_range=pc,format={pixels}"
    some = f"fps={rate}," if rate else ""
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-vf", some + look, "-f", "rawvideo", "-"]
    size = width * height * 3
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
        assert p.stdout is not None and p.stderr is not None
        while len(raw := p.stdout.read(size)) == size:
            yield np.frombuffer(raw, np.uint8).reshape(height, width, 3)
        if p.wait():
            raise MediaError(
                f"decoding {path.name} failed: {p.stderr.read().decode(errors='replace')[-300:]}"
            )


def write_wav(path: Path, x: Audio) -> None:
    """16-bit mono at the film's rate."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SAMPLE_RATE)
        f.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())


def read_wav(path: Path) -> Audio:
    with wave.open(str(path), "rb") as f:
        if f.getframerate() != SAMPLE_RATE or f.getsampwidth() != 2:
            raise MediaError(f"{path.name}: expected 16-bit at {SAMPLE_RATE} Hz")
        x = np.frombuffer(f.readframes(f.getnframes()), np.int16).reshape(-1, f.getnchannels())
    return np.asarray(x.mean(1) / 32768, np.float32)
