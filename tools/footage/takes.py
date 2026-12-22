"""Which time each script line was said best, found by matching what was heard to the script. Pure.

Every line is aligned to the whole recording (local alignment over fuzzy words), so half sentences,
repeats and lines recorded out of order are all found. The default pick is the last take that is as
complete as the best one: people stop repeating a line once it comes out right.

Off-script words are kept, because the speaker chose them: only false starts, spoken cut marks
("corte") and abandoned takes go, and each one is listed with its reason.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from functools import lru_cache
from itertools import takewhile

from pydantic import BaseModel

from tools.footage.models import Candidate, Chunk, Dropped, LineTakes, Phrase, TakeReport, Word

NUMBERS = tuple("cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce".split())  # noqa: SIM905


class TakeConfig(BaseModel, frozen=True):
    same_word: float = 0.6  # two spellings at least this alike are the same word ("cloud" / "claude")
    misheard: float = (
        0.45  # a swapped word this alike is the transcriber's spelling, not the speaker's choice
    )
    skip_script: float = 0.7  # cost of a script word that was not heard
    skip_heard: float = 0.35  # cost of a heard word that is not in the script
    min_coverage: float = 0.3  # less of the line than this is not an attempt at it
    good_as_best: float = 0.06  # takes this close to the most complete one count as equally complete
    max_takes: int = 12
    restart_alike: float = 0.72
    near_s: float = 1.3  # loose speech this close to a take can belong to it
    scene_s: float = 3.5  # footage without a script: a sentence end closes a scene this long
    scene_gap_s: float = 1.2  # and so does a silence this long
    cut_words: tuple[str, ...] = ("scratch that", "corte", "otra vez", "repito", "de nuevo")
    sighs: tuple[str, ...] = ("no", "ay", "perdon")  # said around a cut word they change nothing
    said_inside: tuple[str, ...] = ("scratch that", "corte")  # marks even in the middle of a phrase
    refused: float = 0.5  # what a take loses when a cut mark comes right after it


DEFAULTS = TakeConfig()
TRIP_PHRASES = 3  # how many phrases back a trip can begin
ATTEMPT_WORDS = 3
EDGE_WORDS = 2  # how many words at the start or end of a line can be misheard


@dataclass(frozen=True)
class _Match:
    score: float
    pairs: tuple[tuple[int, int], ...]  # (script word, heard word), both rising


@dataclass
class _Take:
    pairs: tuple[tuple[int, int], ...]
    first: int  # heard-word range, inclusive
    last: int
    guessed: list[tuple[int, str]] = field(default_factory=list)  # (phrase index, script words it must be)


@dataclass(frozen=True)
class _Heard:
    """The recording as one list of words, each with the phrase it was said in."""

    words: list[Word]
    toks: list[str]
    phrase: list[int]
    marks: frozenset[int] = frozenset()  # words that only say "cut"


def norm(text: str) -> str:
    """Lower case, no accents, no punctuation; a lone digit becomes its Spanish word."""
    flat = "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if c.isalnum())
    return NUMBERS[int(flat)] if flat.isdecimal() and int(flat) < len(NUMBERS) else flat


def squash(text: str) -> str:
    return "".join(norm(w) for w in text.split())


def words_of(text: str) -> list[str]:
    return [w for w in text.split() if norm(w)]


@lru_cache(maxsize=65536)
def alike(a: str, b: str) -> float:
    """How similar two spellings are, 0 to 1."""
    return 1.0 if a == b else SequenceMatcher(None, a, b, autojunk=False).ratio()


def _flatten(phrases: Sequence[Phrase], cfg: TakeConfig) -> _Heard:
    rows = [(w, norm(w.text), i) for i, p in enumerate(phrases) for w in p.words if norm(w.text)]
    marks: set[int] = set()
    at = 0
    for p in phrases:
        said = [w.text for w in p.words if norm(w.text)]
        marks |= {at + j for j in _marks(said, cfg)}
        at += len(said)
    return _Heard([r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows], frozenset(marks))


def _align(script: Sequence[str], heard: Sequence[str], free: Sequence[bool], cfg: TakeConfig) -> _Match:
    """Best local alignment (Smith-Waterman) of the line inside the heard words that are still free."""
    rows, cols = len(script), len(heard)
    score = [[0.0] * (cols + 1) for _ in range(rows + 1)]
    move = [[0] * (cols + 1) for _ in range(rows + 1)]
    best, at = 0.0, (0, 0)
    for i in range(1, rows + 1):
        for j in range(1, cols + 1):
            if not free[j - 1]:
                continue
            same = alike(script[i - 1], heard[j - 1])
            pair = score[i - 1][j - 1] + (2 * same - 0.6 if same >= cfg.same_word else -1.2)
            up, left = score[i - 1][j] - cfg.skip_script, score[i][j - 1] - cfg.skip_heard
            top = max(0.0, pair, up, left)
            score[i][j] = top
            move[i][j] = 0 if top == 0.0 else 1 if top == pair else 2 if top == up else 3
            if top > best:
                best, at = top, (i, j)
    pairs: list[tuple[int, int]] = []
    i, j = at
    while move[i][j]:
        if move[i][j] == 1:
            if alike(script[i - 1], heard[j - 1]) >= cfg.same_word:
                pairs.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif move[i][j] == 2:
            i -= 1
        else:
            j -= 1
    return _Match(best, tuple(reversed(pairs)))


def _latest(
    pairs: Sequence[tuple[int, int]], line: Sequence[str], heard: _Heard, cfg: TakeConfig
) -> tuple[tuple[int, int], ...]:
    """Words said twice in a row count the second time: the cut then falls before the retry, not inside it."""
    said = dict(pairs)
    for (_, left), (script, right) in zip(pairs, pairs[1:], strict=False):
        i, j = script - 1, right - 1
        while i >= 0 and j > left and alike(line[i], heard.toks[j]) >= cfg.same_word:
            said[i] = j
            i, j = i - 1, j - 1
    return tuple(sorted(said.items()))


def _edges(
    pairs: Sequence[tuple[int, int]], size: int, heard: _Heard, free: Sequence[bool]
) -> tuple[int, int]:
    """First and last word of a take. A first or last word nobody understood is still part of the line."""
    (skipped, first), (final, last) = pairs[0], pairs[-1]
    unsaid = size - 1 - final

    def loose(j: int, at: int) -> bool:
        return heard.phrase[j] == heard.phrase[at] and free[j] and j not in heard.marks

    head = list(takewhile(lambda j: loose(j, first), range(first - 1, -1, -1)))
    tail = list(takewhile(lambda j: loose(j, last), range(last + 1, len(heard.toks))))
    return (
        first - len(head) if len(head) <= skipped <= EDGE_WORDS else first,
        last + len(tail) if len(tail) <= unsaid <= EDGE_WORDS else last,
    )


def _find(line: Sequence[str], heard: _Heard, cfg: TakeConfig) -> list[_Take]:
    free = [True] * len(heard.toks)
    out: list[_Take] = []
    while line and len(out) < cfg.max_takes:
        m = _align(line, heard.toks, free, cfg)
        if not m.pairs or len(m.pairs) / len(line) < cfg.min_coverage:
            break
        pairs = _latest(m.pairs, line, heard, cfg)
        take = _Take(pairs, *_edges(pairs, len(line), heard, free))
        out.append(take)
        for j in range(m.pairs[0][1], take.last + 1):
            free[j] = False
    return sorted(out, key=lambda t: t.first)


def choose(coverage: Sequence[float], cfg: TakeConfig = DEFAULTS) -> int | None:
    """The last take among the most complete ones (takes are in recording order)."""
    if not coverage:
        return None
    return max(i for i, c in enumerate(coverage) if c >= max(coverage) - cfg.good_as_best)


def _is_mark(text: str, cfg: TakeConfig) -> bool:
    """Nothing but cut words: "Corte.", "Corte, otra vez", "No, corte"."""
    left, marks, cut = squash(text), [squash(w) for w in cfg.cut_words], False
    while left and (hit := next((m for m in (*marks, *cfg.sighs) if left.startswith(m)), "")):
        left, cut = left[len(hit) :], cut or hit in marks
    return cut and not left


def _marks(said: Sequence[str], cfg: TakeConfig) -> set[int]:
    """Which words of a phrase are a cut mark: all of them, or a "corte" that closes a sentence inside it."""
    known = {norm(w) for m in (*cfg.cut_words, *cfg.sighs) for w in m.split()}
    out: set[int] = set()
    a = 0
    while a < len(said):
        stop = next((b for b in range(a, len(said)) if norm(said[b]) not in known), len(said))
        ends = (b for b in range(stop, a, -1) if _is_mark(" ".join(said[a:b]), cfg))
        b = next(ends, a)
        aloud = any(squash(m) in squash(" ".join(said[a:b])) for m in cfg.said_inside)
        if b - a == len(said) or (aloud and (b == len(said) or not said[b - 1][-1:].isalnum())):
            out |= set(range(a, b))
        a = max(b, a + 1)
    return out


def _refused(last: int, heard: _Heard, cfg: TakeConfig) -> bool:
    """A cut mark comes right after this word, with nothing but a sigh in between."""
    after = range(last + 1, len(heard.toks))
    return next((j for j in after if j in heard.marks or heard.toks[j] not in cfg.sighs), -1) in heard.marks


def _worth(take: _Take, size: int, heard: _Heard, cfg: TakeConfig) -> float:
    """Share of the line's words said in the take, less when the speaker refused it ("corte")."""
    here = heard.phrase[take.last]
    rest = " ".join(w.text for j, w in enumerate(heard.words) if j > take.last and heard.phrase[j] == here)
    refused = _is_mark(rest, cfg) or _refused(take.last, heard, cfg)
    return len(take.pairs) / size - (cfg.refused if refused else 0.0)


def _repeats(chunk: str, following: str, cfg: TakeConfig) -> bool:
    """The chunk says the beginning of what follows: a false start."""
    n = len(chunk)
    return (
        n >= 3
        and max(alike(chunk, following[:k]) for k in {n, int(n * 0.85), int(n * 1.15)}) >= cfg.restart_alike
    )


def _again(words: Sequence[str], following: Sequence[str], cfg: TakeConfig) -> bool:
    """`_repeats`, and also a single short word: "El... El pan"."""
    whole = list(words) == list(following[: len(words)])
    return bool(words) and (whole or _repeats("".join(words), "".join(following), cfg))


def false_starts(take: _Take, heard: _Heard, cfg: TakeConfig) -> dict[int, str]:
    """Heard words inside a take that must go, with the reason."""
    used = {j for _, j in take.pairs}
    drop: dict[int, str] = {}
    j = take.first
    while j <= take.last:
        if j in used:
            j += 1
            continue
        k = j
        while k <= take.last and k not in used:
            k += 1
        if marks := heard.marks.intersection(range(j, k)):
            drop |= dict.fromkeys(range(j, max(marks) + 1), "cut mark")  # with what it refuses
            j = max(marks) + 1
            continue
        chunk = "".join(heard.toks[j:k])
        before = "".join(heard.toks[take.first : j])[-len(chunk) :]
        if _is_mark(" ".join(w.text for w in heard.words[j:k]), cfg):
            drop |= dict.fromkeys(range(j, k), "cut mark")
        elif _again(heard.toks[j:k], heard.toks[k : take.last + 1], cfg) or (
            len(chunk) >= 3 and alike(chunk, before) >= cfg.restart_alike
        ):
            drop |= dict.fromkeys(range(j, k), "false start")
        j = k
    return drop


def _tripped(near: int, step: int, take: _Take, heard: _Heard, cfg: TakeConfig) -> bool:
    """The phrase beside a take is said again: before it, the start of this line; after it, of the next one.
    A trip can be several phrases, so the ones around it are read together."""
    here = [heard.toks[j] for j, p in enumerate(heard.phrase) if p == near]
    for n in range(TRIP_PHRASES):
        first, last = (near - n, near) if step < 0 else (near, near + n)
        trip = [j for j, p in enumerate(heard.phrase) if first <= p <= last]
        if not trip:
            continue
        again = heard.toks[take.first if step < 0 else trip[-1] + 1 :]
        before = sum(heard.phrase[j] < near for j in trip)
        # its own words too: a few extra ones beside a long trip are the speaker's
        if _again([heard.toks[j] for j in trip], again, cfg) and _again(here, again[before:], cfg):
            return True
    return False


def _grow(
    take: _Take,
    line: Sequence[str],
    raw: Sequence[str],
    phrases: Sequence[Phrase],
    heard: _Heard,
    claimed: set[int],
    drops: dict[int, str],
    tried: set[int],
    cfg: TakeConfig,
) -> None:
    """Take in the speech around a match that belongs to it: the rest of its phrases, off-script phrases
    beside it, and a phrase the transcriber could not read when the line still misses words there."""
    by_phrase: dict[int, list[int]] = {}
    for j, p in enumerate(heard.phrase):
        by_phrase.setdefault(p, []).append(j)

    for step in (-1, 1):
        edge = take.first if step < 0 else take.last
        beside = [j for j in by_phrase[heard.phrase[edge]] if (j - edge) * step > 0][::step]
        wall = next((n for n, j in enumerate(beside) if j in claimed), len(beside))
        same = sorted(beside[:wall])
        if same and (
            heard.marks.intersection(same) or _is_mark(" ".join(heard.words[j].text for j in same), cfg)
        ):
            drops |= dict.fromkeys(same, "cut mark")
            continue  # what is beyond the mark is not this take
        if same and not (
            any(j in tried for j in same)
            or (step > 0 and _refused(same[-1], heard, cfg))
            or _again([heard.toks[j] for j in same], heard.toks[edge if step < 0 else same[-1] + 1 :], cfg)
        ):
            take.first, take.last = min(take.first, *same), max(take.last, *same)
            claimed |= set(same)
        elif same:
            drops |= dict.fromkeys(same, "false start")
        if wall < len(beside):
            continue  # never across another line's take
        while True:
            edge = take.first if step < 0 else take.last
            here = heard.phrase[edge]
            near = here + step
            if not 0 <= near < len(phrases):
                break
            gap = (
                phrases[here].start - phrases[near].end
                if step < 0
                else phrases[near].start - phrases[here].end
            )
            words = by_phrase.get(near, [])
            if gap > cfg.near_s or any(j in claimed or j in drops or j in tried for j in words):
                break
            missing = raw[: take.pairs[0][0]] if step < 0 else raw[take.pairs[-1][0] + 1 :]
            chunk = "".join(heard.toks[j] for j in words)
            if (
                missing
                and not any(p == near for p, _ in take.guessed)
                and (not words or alike("".join(map(norm, missing)), chunk) >= 0.3 or not chunk.isascii())
            ):
                take.guessed.append((near, " ".join(missing)))
                claimed |= set(words)
                if words:
                    take.first, take.last = min(take.first, *words), max(take.last, *words)
                break
            refused = heard.marks.intersection(words) or (
                step > 0 and words and _refused(words[-1], heard, cfg)
            )
            if not words or refused or _tripped(near, step, take, heard, cfg):
                break
            take.first, take.last = min(take.first, *words), max(take.last, *words)
            claimed |= set(words)


def _ends(word: str) -> bool:
    """The word closes a sentence."""
    return word.rstrip("\"'»”)")[-1:] in tuple(".?!…:")


def _sentence_case(said: list[str], before: Sequence[str], script: Sequence[str]) -> list[str]:
    """The transcriber starts every phrase with a capital. Inside a sentence only names keep it."""
    names = {
        norm(w) for left, w in zip(script, script[1:], strict=False) if not _ends(left) and w[:1].isupper()
    }
    out: list[str] = []
    for word in said:
        plain = word.strip("¿¡\"'«“(")
        if not _ends((out or list(before) or ["."])[-1]) and plain[1:].islower() and norm(word) not in names:
            word = word.replace(plain[:1], plain[:1].lower(), 1)
        out.append(word)
    return out


def _say(
    take: _Take, raw: Sequence[str], heard: _Heard, span: Sequence[int], cfg: TakeConfig
) -> tuple[str, str]:
    """The words of a stretch (the script's spelling where it was followed, the speaker's where not), and
    what a person should look at in them."""
    script_at = {j: i for i, j in take.pairs}
    out: list[str] = []
    other: list[str] = []
    off, k = False, 0
    while k < len(span):
        if span[k] in script_at:
            out.append(raw[script_at[span[k]]])
            if norm(out[-1]) != heard.toks[span[k]]:
                other.append(f'"{heard.words[span[k]].text}" for "{out[-1]}"')
            k += 1
            continue
        n = k
        while n < len(span) and span[n] not in script_at:
            n += 1
        said = _sentence_case([heard.words[j].text for j in span[k:n]], out, raw)
        left = script_at[span[k - 1]] if k else -1
        right = script_at[span[n]] if n < len(span) else len(raw)
        swapped = raw[left + 1 : right]
        if swapped and alike(squash(" ".join(swapped)), squash(" ".join(said))) >= cfg.misheard:
            out += swapped
            other.append(f'"{" ".join(said)}" for "{" ".join(swapped)}"')
        else:
            out += said
            off = True
        k = n
    notes = ["off script"] * (off and bool(raw)) + [f"heard {', '.join(other)}"] * bool(other)
    return " ".join(out), "; ".join(notes)


def _chunks(
    take: _Take,
    raw: Sequence[str],
    phrases: Sequence[Phrase],
    heard: _Heard,
    drops: dict[int, str],
    cfg: TakeConfig,
) -> list[Chunk]:
    guessed = dict(take.guessed)
    runs: list[list[int]] = [[]]
    for j in range(take.first, take.last + 1):
        if j in drops or heard.phrase[j] in guessed:
            if runs[-1]:
                runs.append([])
        else:
            runs[-1].append(j)
    out = []
    for run in runs:
        if not run:
            continue
        a, b = heard.phrase[run[0]], heard.phrase[run[-1]]
        starts_phrase = run[0] == 0 or heard.phrase[run[0] - 1] != a
        ends_phrase = run[-1] + 1 == len(heard.words) or heard.phrase[run[-1] + 1] != b
        say, note = _say(take, raw, heard, run, cfg)
        out.append(
            Chunk(
                start=phrases[a].start if starts_phrase else heard.words[run[0]].start,
                end=phrases[b].end if ends_phrase else heard.words[run[-1]].end,
                say=say,
                note=note,
            )
        )
    out += [
        Chunk(start=phrases[p].start, end=phrases[p].end, say=text, note="guessed")
        for p, text in guessed.items()
    ]
    return sorted(out, key=lambda c: c.start)


def _span(take: _Take) -> set[int]:
    return set(range(take.first, take.last + 1))


def _own(found: Sequence[list[_Take]]) -> list[list[_Take]]:
    """Without the "takes" that are only a few words shared with another line, inside a take of that line."""
    every = [t for takes in found for t in takes]
    return [
        [t for t in takes if not any(len(o.pairs) > len(t.pairs) and _span(t) <= _span(o) for o in every)]
        for takes in found
    ]


def _tried(takes: Sequence[_Take], found: Sequence[list[_Take]], claimed: set[int]) -> set[int]:
    """Words of attempts nobody picked. Two words in common with another line are not an attempt at it."""
    others = [t for row in found for t in row if len(t.pairs) >= ATTEMPT_WORDS]
    return {j for t in [*takes, *others] if not _span(t) & claimed for j in _span(t)}


def report(
    lines: Sequence[tuple[str, str]], phrases: Sequence[Phrase], cfg: TakeConfig = DEFAULTS
) -> TakeReport:
    """Every take of every line, the default picks, and all speech the picks leave out."""
    heard = _flatten(phrases, cfg)
    raws = [words_of(text) for _, text in lines]
    found = _own([_find([norm(w) for w in raw], heard, cfg) for raw in raws])
    picks = [
        choose([_worth(t, len(raw), heard, cfg) for t in takes], cfg)
        for raw, takes in zip(raws, found, strict=True)
    ]
    claimed = {
        j
        for takes, p in zip(found, picks, strict=True)
        if p is not None
        for j in range(takes[p].first, takes[p].last + 1)
    }
    drops: dict[int, str] = {}
    rows = []
    for (line_id, text), raw, takes, pick in zip(lines, raws, found, picks, strict=True):
        tried = _tried(takes, found, claimed)
        candidates = []
        for n, take in enumerate(takes):
            mine = false_starts(take, heard, cfg)
            if n == pick:
                _grow(take, [norm(w) for w in raw], raw, phrases, heard, claimed, mine, tried, cfg)
                drops |= mine
            hit = {i for i, _ in take.pairs}
            candidates.append(
                Candidate(
                    take=n + 1,
                    coverage=round(len(hit) / len(raw), 3),
                    missing=[w for i, w in enumerate(raw) if i not in hit],
                    chunks=_chunks(take, raw, phrases, heard, mine, cfg),
                )
            )
        rows.append(LineTakes(id=line_id, text=text, candidates=candidates, pick=pick))
    return TakeReport(lines=rows, dropped=_dropped(rows, phrases, heard, drops, cfg))


def free(phrases: Sequence[Phrase], cfg: TakeConfig = DEFAULTS) -> TakeReport:
    """Footage without a script: everything stays, grouped into scenes at sentence ends.

    Only a spoken cut mark and a start that is said again right after are left out. What came before a
    cut mark is flagged, not dropped: only a reader knows how far back "scratch that" reaches.
    """
    said = [p for p in phrases if any(norm(w.text) for w in p.words)]
    dropped: list[Dropped] = []
    scenes: list[list[Chunk]] = [[]]
    for i, p in enumerate(said):
        after = "".join(squash(q.text) for q in said[i + 1 : i + 3])
        if _is_mark(p.text, cfg):
            dropped.append(Dropped(start=p.start, end=p.end, heard=p.text, why="cut mark"))
            if scenes[-1]:
                scenes[-1][-1].note = "before a cut mark"
            continue
        if after and _repeats(squash(p.text), after, cfg):
            dropped.append(Dropped(start=p.start, end=p.end, heard=p.text, why="false start"))
            continue
        last = scenes[-1]
        if last and (
            p.start - last[-1].end >= cfg.scene_gap_s
            or (_ends(last[-1].say) and last[-1].end - last[0].start >= cfg.scene_s)
        ):
            scenes.append([])
        scenes[-1].append(Chunk(start=p.start, end=p.end, say=p.text))
    rows = [
        LineTakes(id=f"s{n:02d}", text="", candidates=[Candidate(take=1, coverage=1.0, chunks=c)], pick=0)
        for n, c in enumerate((s for s in scenes if s), start=1)
    ]
    return TakeReport(lines=rows, dropped=dropped)


def _dropped(
    rows: Sequence[LineTakes],
    phrases: Sequence[Phrase],
    heard: _Heard,
    drops: dict[int, str],
    cfg: TakeConfig,
) -> list[Dropped]:
    kept = [c for r in rows if r.pick is not None for c in r.candidates[r.pick].chunks]
    out = [
        Dropped(start=heard.words[j].start, end=heard.words[j].end, heard=heard.words[j].text, why=why)
        for j, why in sorted(drops.items())
    ]
    for p in phrases:
        if p.words and not any(c.start < p.end - 0.02 and p.start + 0.02 < c.end for c in kept):
            why = "cut mark" if _is_mark(p.text, cfg) else "not in any picked take"
            out.append(Dropped(start=p.start, end=p.end, heard=p.text, why=why))
    return sorted(out, key=lambda d: d.start)


def markdown(r: TakeReport) -> str:
    """The review sheet: one block per line, the picked take marked."""
    out = ["# Takes", "", "To change one: edit `takes.json` (`pick`, or a chunk's `say`), then cut.", ""]
    for row in r.lines:
        out.append(f"## {row.id}: {row.text}".rstrip(": "))
        if row.pick is None:
            out += ["**NEVER SAID.** Record it, or drop the line.", ""]
            continue
        for i, c in enumerate(row.candidates):
            notes = [f"{round(c.coverage * 100)} % of the line"]
            notes += [f"script words not heard: {' '.join(c.missing)}"] if c.missing else []
            out.append(f"- {'**picked** ' if i == row.pick else ''}take {c.take}: {'; '.join(notes)}")
            out += [
                f"  - {k.start:.2f}-{k.end:.2f} {k.say}{f' **[{k.note}]**' if k.note else ''}"
                for k in c.chunks
            ]
        out.append("")
    if r.dropped:
        out.append("## Left out")
        out += [f"- {d.start:.2f}-{d.end:.2f} {d.heard} ({d.why})" for d in r.dropped]
    return "\n".join(out) + "\n"
