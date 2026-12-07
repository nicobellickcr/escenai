"""Paper edit for long-form footage: sentence ids + optional phrases → exact word-level cuts.

The model writes `edit.json`; it never writes a timestamp. Each keep names a sentence range from
the word-level transcript (tr/transcript.json) and, when a sentence is a long run-on (whisper
merges them in fast speech), a `start_at` / `end_at` phrase inside the first / last sentence.
Code resolves phrases to word indices and word indices to times.

{
  "message": "...",
  "sections": [{"title": "Intro", "keeps": [
     {"s": [1, 1], "why": "hook", "move": "push", "broll": null},
     {"s": [212, 213], "start_at": "lo que estás viendo en", "end_at": "agentes de IA"}
  ]}]
}
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

PRE_PAD_S = 0.10
POST_PAD_S = 0.22
Move = Literal["none", "push", "punch", "pull", "hold_wide"]


class Word(BaseModel):
    t: str
    s: float
    e: float
    src: int


class Sentence(BaseModel):
    id: int
    src: int
    w0: int
    w1: int
    text: str


class Keep(BaseModel):
    s: tuple[int, int]
    start_at: str | None = None
    end_at: str | None = None
    why: str = ""
    move: Move = "none"
    broll: str | None = None
    broll_at: str | None = None  # phrase inside the keep where the B-roll starts
    trim_head: float = 0.0  # measured silence/click before the first word (whisper misplaced it)
    layout: Literal["auto", "cam"] = "auto"  # force full-frame camera inside a screen section


class Section(BaseModel):
    title: str
    keeps: list[Keep]


class Edit(BaseModel):
    message: str
    sections: list[Section]


class Cut(BaseModel):
    section: int
    keep: int
    src: int
    w_first: int
    w_last: int
    t_in: float
    t_out: float
    text: str
    move: Move
    broll: str | None
    why: str
    layout: str = "auto"

    @property
    def dur(self) -> float:
        return self.t_out - self.t_in


def norm(word: str) -> str:
    """Lowercase, no accents, no punctuation: 'Base,' == 'base'."""
    w = unicodedata.normalize("NFKD", word.lower())
    w = "".join(c for c in w if not unicodedata.combining(c))
    return re.sub(r"[^\w]", "", w)


def find_phrase(words: list[Word], lo: int, hi: int, phrase: str, *, last: bool = False) -> int:
    """Index of the first word of `phrase` inside words[lo..hi] (inclusive). `last=True` → last match."""
    target = [norm(p) for p in phrase.split() if norm(p)]
    toks = [norm(w.t) for w in words]
    hits = [i for i in range(lo, hi - len(target) + 2) if [t for t in toks[i : i + len(target)]] == target]
    if not hits:
        raise ValueError(f"phrase not found in words {lo}-{hi}: {phrase!r}")
    return hits[-1] if last else hits[0]


def resolve(edit: Edit, words: list[Word], sentences: list[Sentence], durations: list[float]) -> list[Cut]:
    by_id = {s.id: s for s in sentences}
    cuts: list[Cut] = []
    for si, sec in enumerate(edit.sections):
        for ki, k in enumerate(sec.keeps):
            a, b = by_id[k.s[0]], by_id[k.s[1]]
            if a.src != b.src or a.id > b.id:
                raise ValueError(f"keep {sec.title}#{ki}: sentences {k.s} must be in order, same source")
            w0, w1 = a.w0, b.w1
            if k.start_at:
                w0 = find_phrase(words, a.w0, b.w1, k.start_at)
            if k.end_at:
                n = len([p for p in k.end_at.split() if norm(p)])
                w1 = find_phrase(words, w0, b.w1, k.end_at, last=True) + n - 1
            prev_e = words[w0 - 1].e if w0 > 0 and words[w0 - 1].src == a.src else 0.0
            next_s = (
                words[w1 + 1].s if w1 + 1 < len(words) and words[w1 + 1].src == a.src else durations[a.src]
            )
            t_in = max(prev_e + 0.02, words[w0].s - PRE_PAD_S, 0.0) + k.trim_head
            t_out = min(next_s - 0.02, words[w1].e + POST_PAD_S, durations[a.src])
            text = " ".join(w.t for w in words[w0 : w1 + 1])
            cuts.append(
                Cut(
                    section=si,
                    keep=ki,
                    src=a.src,
                    w_first=w0,
                    w_last=w1,
                    t_in=round(t_in, 3),
                    t_out=round(t_out, 3),
                    text=text,
                    move=k.move,
                    broll=k.broll,
                    why=k.why,
                )
            )
    return cuts


def load(work: Path) -> tuple[Edit, list[Word], list[Sentence], list[float], list[str]]:
    tr = json.loads((work / "tr" / "transcript.json").read_text(encoding="utf-8"))
    edit = Edit.model_validate_json((work / "edit.json").read_text(encoding="utf-8"))
    words = [Word(**w) for w in tr["words"]]
    sents = [Sentence(**{k: s[k] for k in ("id", "src", "w0", "w1", "text")}) for s in tr["sentences"]]
    return edit, words, sents, tr["durations"], tr["sources"]


def paper_edit_md(edit: Edit, cuts: list[Cut], sources: list[str]) -> str:
    total = sum(c.dur for c in cuts)
    out = [f"# Paper edit — {total / 60:.1f} min\n", f"**Message:** {edit.message}\n"]
    t = 0.0
    for si, sec in enumerate(edit.sections):
        secs = [c for c in cuts if c.section == si]
        out.append(f"\n## {sec.title} ({sum(c.dur for c in secs):.0f} s)\n")
        for c in secs:
            m, s = divmod(int(t), 60)
            src = Path(sources[c.src]).stem
            extra = f" · cam: {c.move}" if c.move != "none" else ""
            extra += f" · B-ROLL: {c.broll}" if c.broll else ""
            out.append(f"- `{m}:{s:02d}` [{src} {c.t_in:.1f}–{c.t_out:.1f}]{extra}\n  > {c.text}\n")
            t += c.dur
    return "".join(out)
