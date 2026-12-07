"""Spanish .srt for the long-form edit, from word timestamps mapped onto the final timeline.

python -m longform.srt <work>  → <work>/out/subtitles_es.srt
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from longform.edit import Word, load

MAX_CHARS = 42  # per line; two lines max per cue
MAX_CUE_S = 6.0
PAUSE_BREAK_S = 0.45
ENDS = (".", "?", "!", "…")


def timeline_words(
    segs: list[dict[str, float | int | str]], words: list[Word], src_of: dict[str, int]
) -> list[Word]:
    """Every spoken word that survived the edit, with its time on the final timeline."""
    out: list[Word] = []
    for g in segs:
        src = src_of[str(g["src"])]
        t_in, t_out, at = float(g["t_in"]), float(g["t_out"]), float(g["at"])
        first = True
        for w in words:
            mid = (w.s + w.e) / 2  # whisper can stretch a first word back to 0.0: judge by its midpoint
            if w.src == src and t_in <= mid <= t_out:
                s0, e0 = max(w.s, t_in), min(w.e, t_out)
                # src=-1 marks the first word after a cut: a cue never spans two takes or speakers
                out.append(
                    Word(
                        t=w.t,
                        s=round(at + s0 - t_in, 3),
                        e=round(at + e0 - t_in, 3),
                        src=-1 if first else src,
                    )
                )
                first = False
    return out


def group(words: list[Word]) -> list[list[Word]]:
    cues: list[list[Word]] = []
    cur: list[Word] = []
    for w in words:
        text = " ".join(x.t for x in cur + [w])
        if cur and (
            len(text) > 2 * MAX_CHARS
            or w.e - cur[0].s > MAX_CUE_S
            or w.s - cur[-1].e > PAUSE_BREAK_S
            or w.src == -1
        ):
            cues.append(cur)
            cur = []
        cur.append(w)
        if w.t.endswith(ENDS) and len(" ".join(x.t for x in cur)) > MAX_CHARS // 2:
            cues.append(cur)
            cur = []
    if cur:
        cues.append(cur)
    return cues


def wrap(text: str) -> str:
    if len(text) <= MAX_CHARS:
        return text
    mid = len(text) // 2
    cut = min((i for i, c in enumerate(text) if c == " "), key=lambda i: abs(i - mid))
    return text[:cut] + "\n" + text[cut + 1 :]


def ts(t: float) -> str:
    ms = round(t * 1000)
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


# Capitalised words whisper may emit mid-sentence that must stay capitalised. Add your own names,
# brands and places per edit in <work>/keep_caps.json (a JSON list of words).
KEEP_CAPS: frozenset[str] = frozenset(
    {"IA", "LATAM", "Estados", "Unidos", "Let's", "Claude", "ChatGPT", "Instagram", "YouTube", "EE.", "UU."}
)


def tidy(words: list[str], keep: frozenset[str] = KEEP_CAPS) -> str:
    """Lowercase whisper's stray mid-sentence capitals (keeps names and sentence starts)."""
    out: list[str] = []
    for i, w in enumerate(words):
        prev = out[-1] if out else ""
        starts = i == 0 or prev.endswith(ENDS)
        bare = w.rstrip(".,;:!?…")
        if w[:1].isupper() and not starts and bare not in keep and not bare.isupper():
            w = w[0].lower() + w[1:]
        out.append(w)
    return " ".join(out)


def merge_orphans(cues: list[list[Word]]) -> list[list[Word]]:
    """One-word cues flash by unread: fold them into the previous cue of the same take."""
    out: list[list[Word]] = []
    for c in cues:
        if len(c) == 1 and out and c[0].src != -1 and c[0].s - out[-1][-1].e < PAUSE_BREAK_S * 2:
            out[-1] = out[-1] + c
        else:
            out.append(c)
    return out


def to_srt(
    cues: list[list[Word]], fixes: dict[str, str] | None = None, keep: frozenset[str] = KEEP_CAPS
) -> str:
    rows = []
    for i, c in enumerate(cues, 1):
        nxt = cues[i][0].s if i < len(cues) else c[-1].e + 1.0
        end = min(c[-1].e + 0.35, nxt - 0.04)
        text = tidy([w.t for w in c], keep)
        for wrong, right in sorted((fixes or {}).items(), key=lambda kv: -len(kv[0])):
            text = text.replace(wrong, right)
        rows.append(f"{i}\n{ts(c[0].s)} --> {ts(end)}\n{wrap(text)}\n")
    return "\n".join(rows)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("work", type=Path)
    a = ap.parse_args(argv)
    work: Path = a.work
    _, words, _, _, sources = load(work)
    src_of = {Path(s).stem: i for i, s in enumerate(sources)}
    segs = json.loads((work / "segments.json").read_text())
    cues = merge_orphans(group(timeline_words(segs, words, src_of)))
    fixes_path = work / "srt_fixes.json"  # display-only spelling fixes for whisper's brand/name mistakes
    fixes = json.loads(fixes_path.read_text()) if fixes_path.exists() else None
    caps_path = work / "keep_caps.json"
    extra = json.loads(caps_path.read_text()) if caps_path.exists() else []
    text = to_srt(cues, fixes, KEEP_CAPS | frozenset(extra))
    (work / "out").mkdir(exist_ok=True)
    (work / "out" / "subtitles_es.srt").write_text(text, encoding="utf-8")
    print(f"{len(cues)} cues → {work / 'out' / 'subtitles_es.srt'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
