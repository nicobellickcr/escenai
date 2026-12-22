"""Where speech starts and ends, measured on the waveform in 10 ms frames. Pure (numpy only).

Transcribers and aligners put a word's edge somewhere inside the pause next to it. A cut needs the
real edge, so words are snapped to the energy of the recording. Outdoors, run it on the isolated
voice: traffic hides the edges of the raw one.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt
from pydantic import BaseModel

from tools.footage.models import Phrase, Span, Word

F64 = npt.NDArray[np.float64]
Audio = npt.NDArray[np.float32]
FRAMES_PER_S = 100
SILENCE = 1e-6  # RMS floor, so digital silence is -120 dB instead of -inf


class SpeechConfig(BaseModel, frozen=True):
    window_s: float = 6.0  # the noise floor and the loud level are measured in a moving window
    over_floor_db: float = 12.0
    under_loud_db: float = 32.0  # quieter than this under the loud level is not speech
    close_gap_s: float = 0.09  # shorter holes are stop consonants, not pauses
    min_run_s: float = 0.04
    phrase_gap_s: float = 0.35
    attach_gap_s: float = 0.16  # a loose bit of speech this close to a word belongs to it
    snap_s: float = 0.07  # an edge this close to a speech edge moves onto it
    fill_s: float = (
        0.35  # sound at the edge of a run that no word covers, up to this long, joins the nearest word
    )


DEFAULTS = SpeechConfig()


def levels(x: Audio, sr: int) -> F64:
    """RMS level in dB per 10 ms frame."""
    hop = sr // FRAMES_PER_S
    n = len(x) // hop
    power = (x[: n * hop].astype(np.float64).reshape(n, hop) ** 2).mean(1)
    out: F64 = 20 * np.log10(np.sqrt(power) + SILENCE)
    return out


def _moving_percentile(db: F64, pct: float, half: int) -> F64:
    step = FRAMES_PER_S // 4
    at = np.arange(0, len(db), step)
    vals = [float(np.percentile(db[max(0, i - half) : i + half + 1], pct)) for i in at]
    out: F64 = np.interp(np.arange(len(db)), at, vals)
    return out


def speech_runs(db: F64, cfg: SpeechConfig = DEFAULTS) -> list[Span]:
    """Stretches of speech in seconds, with holes shorter than `close_gap_s` closed."""
    if not len(db):
        return []
    half = int(cfg.window_s * FRAMES_PER_S / 2)
    floor = _moving_percentile(db, 10, half)
    loud = _moving_percentile(db, 95, half)
    on = db > np.maximum(floor + cfg.over_floor_db, loud - cfg.under_loud_db)
    edges = np.flatnonzero(np.diff(np.r_[0, on.astype(np.int8), 0]))
    merged: list[list[int]] = []
    for a, b in zip(edges[::2].tolist(), edges[1::2].tolist(), strict=True):
        if merged and a - merged[-1][1] <= cfg.close_gap_s * FRAMES_PER_S:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    keep = cfg.min_run_s * FRAMES_PER_S
    return [(a / FRAMES_PER_S, b / FRAMES_PER_S) for a, b in merged if b - a >= keep]


def phrases(runs: list[Span], cfg: SpeechConfig = DEFAULTS) -> list[Phrase]:
    """Runs joined over pauses shorter than `phrase_gap_s`: the units that get transcribed.

    Transcribing phrase by phrase stops a transcriber from tidying up a repeated sentence, which
    would hide a retake.
    """
    out: list[Phrase] = []
    for a, b in runs:
        if out and a - out[-1].end < cfg.phrase_gap_s:
            out[-1].end = b
        else:
            out.append(Phrase(start=a, end=b))
    return out


def _overlap(a: Span, b: Span) -> float:
    return min(a[1], b[1]) - max(a[0], b[0])


def _snap_word(w: Word, runs: list[Span], cfg: SpeechConfig) -> Word:
    touching = [r for r in runs if _overlap((w.start, w.end), r) > 0]
    if not touching:
        return w
    a, b = max(touching, key=lambda r: _overlap((w.start, w.end), r))
    start = a if w.start - a <= cfg.snap_s else w.start
    end = b if b - w.end <= cfg.snap_s else w.end
    return w.model_copy(update={"start": start, "end": max(end, start + 0.01)})


def _attach_loose(words: list[Word], runs: list[Span], cfg: SpeechConfig) -> list[Word]:
    """Speech that no word covers joins the word beside it (an aligner often starts a sentence late)."""
    out = [w.model_copy() for w in words]
    for a, b in runs:
        if any(_overlap((w.start, w.end), (a, b)) > 0 for w in out):
            continue
        after = next((w for w in out if 0 <= w.start - b <= cfg.attach_gap_s), None)
        before = next((w for w in reversed(out) if 0 <= a - w.end <= cfg.attach_gap_s), None)
        if after is not None and (before is None or after.start - b <= a - before.end):
            after.start = a
        elif before is not None:
            before.end = b
    return out


def _fill_runs(words: list[Word], runs: list[Span], cfg: SpeechConfig) -> list[Word]:
    """The first and last word of a run reach its edges: aligners tend to start a sentence late."""
    out = [w.model_copy() for w in words]
    for a, b in runs:
        inside = [w for w in out if _overlap((w.start, w.end), (a, b)) > 0]
        if not inside:
            continue
        if 0 < inside[0].start - a <= cfg.fill_s:
            inside[0].start = a
        if 0 < b - inside[-1].end <= cfg.fill_s:
            inside[-1].end = b
    return out


def snap_words(words: list[Word], runs: list[Span], cfg: SpeechConfig = DEFAULTS) -> list[Word]:
    """Move word edges that sit in silence (or almost on an edge) to where the sound really is."""
    snapped = _fill_runs([_snap_word(w, runs, cfg) for w in words], runs, cfg)
    snapped = _attach_loose(snapped, runs, cfg)
    for left, right in zip(snapped, snapped[1:], strict=False):
        if left.end > right.start:  # two words of one run: they meet, they never overlap
            left.end = max(left.start + 0.01, min(left.end, right.start))
    return snapped
