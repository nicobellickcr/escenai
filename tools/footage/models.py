"""Contracts between the footage steps. Pure data: every step reads and writes one of these as JSON.

Times are seconds. "Source" times belong to the camera file, "scene" times start at 0 in each scene.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Span = tuple[float, float]


class Word(BaseModel):
    """One spoken word. Punctuation stays on the text: pauses and caption breaks read it."""

    text: str
    start: float
    end: float


class Phrase(BaseModel):
    """What is said between two pauses of the recording. `words` have rough times (the transcriber's)."""

    start: float
    end: float
    words: list[Word] = Field(default_factory=list)

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)


class Chunk(BaseModel):
    """A stretch of the recording that stays. `say` is what gets aligned and captioned: fix spelling here."""

    start: float
    end: float
    say: str
    note: str = ""  # why a person should look at it ("guessed", "off script")


class Candidate(BaseModel):
    """One time the line was said. `coverage` = share of the line's words heard in it."""

    take: int
    coverage: float
    missing: list[str] = Field(default_factory=list)
    chunks: list[Chunk]


class LineTakes(BaseModel):
    id: str
    text: str  # the script's words ("" for footage without a script)
    candidates: list[Candidate]
    pick: int | None  # index into candidates; None = the line was never said


class Dropped(BaseModel):
    start: float
    end: float
    heard: str
    why: str


class TakeReport(BaseModel):
    """What the model (or the person) reviews before cutting: change `pick`, edit or delete a chunk."""

    lines: list[LineTakes]
    dropped: list[Dropped]  # speech that no picked take keeps


class Region(BaseModel):
    """A stretch of speech that stays, and the pause left after it."""

    start: float
    end: float
    pause_after: float


class Scene(BaseModel):
    id: str
    regions: list[Region]
    words: list[Word]  # source times


class CutPlan(BaseModel):
    """The edit decision list. Scenes are in film order, regions in spoken order."""

    source: str
    fps: int
    tail_s: float = 0.0  # the last picture holds this long after the last word
    scenes: list[Scene]


Severity = Literal["fail", "warn"]


class Finding(BaseModel):
    check: str
    severity: Severity
    where: str
    detail: str
