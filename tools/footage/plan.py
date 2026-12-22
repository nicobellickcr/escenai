"""Picked takes + exact word times → the cut plan: what stays, and how long each pause lasts. Pure."""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel

from tools.footage.models import CutPlan, Region, Scene, Span, Word


class PauseConfig(BaseModel, frozen=True):
    """Pauses shorter than `keep_s` are natural and stay. Longer ones shrink to a beat that follows the
    punctuation, so the rhythm still sounds like a person."""

    keep_s: float = 0.28
    word_s: float = 0.10
    comma_s: float = 0.13
    sentence_s: float = 0.20
    scene_s: float = 0.25
    pre_s: float = 0.05  # room tone kept before a word
    post_s: float = 0.10  # and after it: consonant tails live here


DEFAULTS = PauseConfig()


def pause_for(word: str, cfg: PauseConfig) -> float:
    mark = word.rstrip("\"'»”)")[-1:]
    return cfg.sentence_s if mark in ".?!…" else cfg.comma_s if mark in ",;:" else cfg.word_s


def regions(words: Sequence[Word], runs: Sequence[Span], cfg: PauseConfig = DEFAULTS) -> list[Region]:
    """Speech stretches of one scene. A sound no word covers (a breath, a chair) is not a stretch."""
    out: list[Region] = []
    for i, w in enumerate(words):
        touching = [r for r in runs if min(r[1], w.end) - max(r[0], w.start) > 0]
        a = min([w.start, *(max(r[0], w.start) for r in touching)])
        b = max([w.end, *(min(r[1], w.end) for r in touching)])
        jumped = bool(out) and a < out[-1].start  # a line recorded out of order
        if out and not jumped and a - out[-1].end < cfg.keep_s:
            out[-1].end = max(out[-1].end, b)
            continue
        if out:
            out[-1].pause_after = pause_for(words[i - 1].text, cfg)
        out.append(Region(start=a, end=b, pause_after=0.0))
    if out:
        out[-1].pause_after = cfg.scene_s
    return out


def frame_segments(rs: Sequence[Region], fps: int, cfg: PauseConfig = DEFAULTS) -> list[tuple[int, int]]:
    """Source frame ranges [first, last) to play back to back.

    The pause left after a stretch is the real room tone that follows it, never digital silence, and it
    stops before the next kept word starts.
    """
    out: list[tuple[int, int]] = []
    for i, r in enumerate(rs):
        a = max(0, round((r.start - cfg.pre_s) * fps))
        b = max(round((r.end + cfg.post_s) * fps), round((r.end + max(0.0, r.pause_after - cfg.pre_s)) * fps))
        if i + 1 < len(rs) and rs[i + 1].start >= r.end:
            b = min(b, round((rs[i + 1].start - cfg.pre_s) * fps))
        if out and 0 <= a - out[-1][1] <= 1:  # nothing worth cutting between the two
            out[-1] = (out[-1][0], b)
        else:
            out.append((a, max(b, a + 1)))
    return out


def to_scene_time(t: float, segments: Sequence[tuple[int, int]], fps: int) -> float | None:
    """A source time → its time in the cut scene; None when that moment was cut out."""
    done = 0
    for a, b in segments:
        if a / fps - 0.02 <= t <= b / fps + 0.02:
            return round(done / fps + min(max(t - a / fps, 0.0), (b - a) / fps), 4)
        done += b - a
    return None


def scene_words(scene: Scene, segments: Sequence[tuple[int, int]], fps: int) -> list[Word]:
    out = []
    for w in scene.words:
        start = to_scene_time(w.start, segments, fps)
        if start is None:
            continue
        end = to_scene_time(w.end, segments, fps)
        out.append(Word(text=w.text, start=start, end=round(max(end or 0.0, start + 0.04), 4)))
    return out


def build(
    source: str,
    fps: int,
    scenes: Sequence[tuple[str, Sequence[Word]]],
    runs: Sequence[Span],
    tail_s: float = 0.0,
    cfg: PauseConfig = DEFAULTS,
) -> CutPlan:
    rows = [Scene(id=i, regions=regions(ws, runs, cfg), words=list(ws)) for i, ws in scenes if ws]
    if rows:
        rows[-1].regions[-1].pause_after = 0.0
    return CutPlan(source=source, fps=fps, tail_s=tail_s, scenes=rows)
