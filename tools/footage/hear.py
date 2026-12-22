"""What is said in a recording, word by word. One small local model for every OS, behind a Protocol.

Phrases are transcribed one at a time. Given a whole recording, a transcriber tidies up repeated
sentences (which hides retakes), and long silences make it drift or invent words.
"""

from __future__ import annotations

import importlib
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol

from tools.footage.media import quiet
from tools.footage.models import Phrase, Span, Word
from tools.footage.speech import Audio

RATE = 16000  # what speech models listen to
PAD_S = 0.2
MAX_S = 28.0  # the model takes 30 s
BLIP_S = 0.15  # nobody says a word this fast, but a model hears "gracias" in a knock


class Transcriber(Protocol):
    def words(self, x: Audio) -> list[Word]:
        """Words of a short 16 kHz mono clip, times from the start of the clip."""
        ...


class CohereNano:
    """Cohere Transcribe 2.0 Nano through transcribe.cpp (Metal, CUDA, Vulkan or CPU).

    Chosen on 2026-12-22 against 307 hand-timed Spanish words: 20 ms median error before snapping (whisper
    turbo 470, Qwen3-ForcedAligner 30-70), 21 times faster than real time on an M1.
    """

    def __init__(self, model: Path, language: str = "es") -> None:
        with quiet():
            tc = importlib.import_module("transcribe_cpp")
            tc.set_log_callback(None)
            self._model: Any = tc.Model(str(model))
            self._session: Any = self._model.session()
        self._language = language

    def words(self, x: Audio) -> list[Word]:
        r = self._session.run(x, language=self._language, transcript_style="verbatim", timestamps="word")
        return [Word(text=w.text.strip(), start=w.t0_ms / 1000, end=w.t1_ms / 1000) for w in r.words]


def _pieces(span: Span, runs: Sequence[Span]) -> list[Span]:
    """A span the model can take: split at the widest pause until every piece is short enough."""
    a, b = span
    if b - a <= MAX_S:
        return [span]
    inside = [r for r in runs if r[0] >= a - 0.01 and r[1] <= b + 0.01]
    gaps = [(right[0] - left[1], left[1], right[0]) for left, right in zip(inside, inside[1:], strict=False)]
    if not gaps:
        mid = (a + b) / 2
        return [*_pieces((a, mid), runs), *_pieces((mid, b), runs)]
    _, left, right = max(gaps)
    return [*_pieces((a, left), runs), *_pieces((right, b), runs)]


def listen(ears: Transcriber, x: Audio, spans: Sequence[Span], runs: Sequence[Span]) -> list[Phrase]:
    """Every span with its words, in recording time. `x` is the whole recording at 16 kHz."""
    out = []
    for span in spans:
        words: list[Word] = []
        for a, b in _pieces(span, runs) if span[1] - span[0] >= BLIP_S else []:
            first = max(0, round((a - PAD_S) * RATE))
            clip = x[first : round((b + PAD_S) * RATE)]
            shift = first / RATE
            words += [
                w.model_copy(update={"start": w.start + shift, "end": w.end + shift})
                for w in ears.words(clip)
            ]
        out.append(Phrase(start=span[0], end=span[1], words=words))
    return out
