"""The voice: how noisy the place was, the street taken out, and one repeatable sound for every video.

The recording is only cleaned and levelled. Words are never changed, moved or generated.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Literal, Protocol

import numpy as np
from pydantic import BaseModel

from tools.footage import native_mac
from tools.footage.media import SAMPLE_RATE, Audio, read_wav, run, sound, write_wav
from tools.footage.speech import levels

Room = Literal["indoor", "outdoor"]


class VoiceConfig(BaseModel, frozen=True):
    """ffmpeg chains. Write gains with "dB": a bare number multiplies, it does not add decibels."""

    quiet_db: float = 38.0  # speech this far above the pauses = a quiet room, nothing to take out
    room_tone: float = 0.07  # share of the real street left under an isolated voice, so it is not a studio
    room_band: str = "highpass=f=140,lowpass=f=7000"
    indoor: str = (
        "highpass=f=80,equalizer=f=250:t=q:w=1:g=-2,equalizer=f=3500:t=q:w=1.2:g=2,"
        "acompressor=threshold=-24dB:ratio=2.5:attack=8:release=140:makeup=3dB,deesser=i=0.3"
    )
    outdoor: str = (
        "highpass=f=90,equalizer=f=220:t=q:w=1:g=-1.5,equalizer=f=3800:t=q:w=1.1:g=2,"
        "acompressor=threshold=-26dB:ratio=3:attack=6:release=140:makeup=5dB,deesser=i=0.25"
    )
    speech_db: float = -20.0  # RMS of the speech after the chain, so every video starts from one level
    ceiling: float = 0.8


DEFAULTS = VoiceConfig()


class Isolator(Protocol):
    def isolate(self, x: Audio) -> Audio:
        """The voice alone, same length, not moved in time."""
        ...


class AppleIsolation:
    """macOS 15+: the high-quality voice model. Keeps the highs the standard model cuts at 11 kHz."""

    def isolate(self, x: Audio) -> Audio:
        with tempfile.TemporaryDirectory() as d:
            raw, clean = Path(d) / "raw.wav", Path(d) / "clean.wav"
            write_wav(raw, x)
            run([str(native_mac.program("isolate")), str(raw), str(clean)])
            return read_wav(clean)


class FfmpegDenoise:
    """Every other computer: spectral noise reduction. Weaker, but it never eats a word."""

    def isolate(self, x: Audio) -> Audio:
        return process(x, "afftdn=nr=14:nf=-38:tn=1")


def isolator() -> Isolator:
    return AppleIsolation() if native_mac.available(macos=15) else FfmpegDenoise()


def process(x: Audio, chain: str) -> Audio:
    """Run samples through an ffmpeg chain; the result has exactly the same length."""
    raw = run(
        ["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(SAMPLE_RATE), "-ac", "1", "-i", "-", "-af", chain,
         "-ar", str(SAMPLE_RATE), "-ac", "1", "-f", "f32le", "-"],
        stdin=x.astype(np.float32).tobytes(),
    )  # fmt: skip
    y = np.frombuffer(raw, np.float32)
    return np.pad(y, (0, max(0, len(x) - len(y))))[: len(x)]


def resample(x: Audio, rate: int, to: int) -> Audio:
    raw = run(
        ["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(rate), "-ac", "1", "-i", "-", "-ar", str(to),
         "-f", "f32le", "-"],
        stdin=x.astype(np.float32).tobytes(),
    )  # fmt: skip
    return np.frombuffer(raw, np.float32)


def clearance(x: Audio) -> float:
    """dB between the speech and the pauses: about 50 in a quiet room, 20 in the street."""
    db = levels(x, SAMPLE_RATE)
    return float(np.percentile(db, 85) - np.percentile(db, 8)) if len(db) else 0.0


def room_of(x: Audio, cfg: VoiceConfig = DEFAULTS) -> Room:
    return "indoor" if clearance(x) >= cfg.quiet_db else "outdoor"


def _level(x: Audio, target_db: float) -> Audio:
    db = levels(x, SAMPLE_RATE)
    speech = db[db > np.percentile(db, 60)] if len(db) else db
    if not len(speech):
        return x
    now = 10 * np.log10(np.mean(10 ** (speech / 10)))
    return np.asarray(x * 10 ** ((target_db - now) / 20), np.float32)


def master(
    raw: Audio, room: Room, ears: Isolator | None = None, cfg: VoiceConfig = DEFAULTS
) -> tuple[Audio, Audio]:
    """(finished voice, clean voice to measure speech edges on), both as long as the recording."""
    if room == "indoor":
        clean, body, chain = raw, raw, cfg.indoor
    else:
        clean = (ears or isolator()).isolate(raw)
        body, chain = clean + cfg.room_tone * process(raw, cfg.room_band), cfg.outdoor
    done = _level(process(_level(body, cfg.speech_db - 4), chain), cfg.speech_db)
    return process(done, f"alimiter=limit={cfg.ceiling}:level=false:attack=3:release=60"), clean


def recording(path: Path) -> Audio:
    """The camera's sound, mono, without rumble."""
    return sound(path, SAMPLE_RATE, "highpass=f=70")
