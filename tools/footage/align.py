"""Times for the words we write, from the words that were heard. Pure.

The transcriber hears "Clark Code"; the caption must say "Claude Code". Words both sides agree on keep
the heard time, and the ones in between share the time that was heard there, by length.
"""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel

from tools.footage.models import Phrase, Span, Word
from tools.footage.speech import SpeechConfig, snap_words
from tools.footage.takes import alike, norm, squash, words_of


class FitConfig(BaseModel, frozen=True):
    same_word: float = 0.6
    skip: float = -0.5
    min_word_s: float = 0.04
    glossary_alike: float = 0.72  # "clark code" is this close to "Claude Code"


DEFAULTS = FitConfig()


def pairs(written: Sequence[str], heard: Sequence[str], cfg: FitConfig = DEFAULTS) -> list[tuple[int, int]]:
    """Global alignment (Needleman-Wunsch): which written word is which heard word."""
    rows, cols = len(written), len(heard)
    score = [[0.0] * (cols + 1) for _ in range(rows + 1)]
    for i in range(rows + 1):
        for j in range(cols + 1):
            if i == 0 or j == 0:
                score[i][j] = (i + j) * cfg.skip
                continue
            same = alike(written[i - 1], heard[j - 1])
            hit = score[i - 1][j - 1] + (2 * same if same >= cfg.same_word else -1.0)
            score[i][j] = max(hit, score[i - 1][j] + cfg.skip, score[i][j - 1] + cfg.skip)
    out: list[tuple[int, int]] = []
    i, j = rows, cols
    while i and j:
        same = alike(written[i - 1], heard[j - 1])
        if score[i][j] == score[i - 1][j - 1] + (2 * same if same >= cfg.same_word else -1.0):
            if same >= cfg.same_word:
                out.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif score[i][j] == score[i - 1][j] + cfg.skip:
            i -= 1
        else:
            j -= 1
    return out[::-1]


def _share(texts: Sequence[str], start: float, end: float, cfg: FitConfig) -> list[Word]:
    """Words spread over a stretch in proportion to their length."""
    end = max(end, start + cfg.min_word_s * len(texts))
    sizes = [len(norm(t)) + 1.0 for t in texts]
    out, at = [], start
    for text, size in zip(texts, sizes, strict=True):
        step = (end - start) * size / sum(sizes)
        out.append(Word(text=text, start=at, end=at + step))
        at += step
    return out


def fit(say: str, heard: Sequence[Word], span: Span, cfg: FitConfig = DEFAULTS) -> list[Word]:
    """The written words with times. `span` is where they were said: it bounds words nothing matched."""
    texts = words_of(say)
    heard = [w for w in heard if norm(w.text)]
    anchors = pairs([norm(t) for t in texts], [norm(w.text) for w in heard], cfg)
    out: list[Word] = []
    edges = [(-1, -1), *anchors, (len(texts), len(heard))]
    for (i0, j0), (i1, j1) in zip(edges, edges[1:], strict=False):
        missing = texts[i0 + 1 : i1]
        if missing:
            between = heard[j0 + 1 : j1]
            before = heard[j0].end if j0 >= 0 else span[0]
            after = heard[j1].start if j1 < len(heard) else span[1]
            if between:
                out += _share(missing, between[0].start, between[-1].end, cfg)
            else:
                out += _share(missing, min(before, after), max(before, after), cfg)
        if i1 < len(texts):
            out.append(Word(text=texts[i1], start=heard[j1].start, end=heard[j1].end))
    return out


def exact(
    say: str, heard: Sequence[Word], span: Span, runs: list[Span], speech: SpeechConfig | None = None
) -> list[Word]:
    """`fit`, with every edge moved to where the sound really starts and stops."""
    near = [r for r in runs if r[1] > span[0] - 0.05 and r[0] < span[1] + 0.05]
    words = fit(say, heard, span)
    return snap_words(words, near, speech) if speech else snap_words(words, near)


def spell(phrases: Sequence[Phrase], glossary: Sequence[str], cfg: FitConfig = DEFAULTS) -> list[Phrase]:
    """Fix names the transcriber never gets right, in footage that has no script to compare with."""
    terms = [(t.split(), squash(t)) for t in glossary]
    out = []
    for p in phrases:
        words = list(p.words)
        for parts, flat in terms:
            n = len(parts)
            for i in range(len(words) - n + 1):
                group = words[i : i + n]
                said = "".join(norm(w.text) for w in group)
                if said != flat and alike(said, flat) >= cfg.glossary_alike and said[:1] == flat[:1]:
                    words[i : i + n] = [
                        w.model_copy(update={"text": part + _tail(w.text)})
                        for w, part in zip(group, parts, strict=True)
                    ]
        out.append(p.model_copy(update={"words": words}))
    return out


def _tail(text: str) -> str:
    """The punctuation at the end of a word."""
    return text[len(text.rstrip(".,;:?!…\"'»”)")) :]
