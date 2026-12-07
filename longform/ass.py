"""Burned-in reel captions as an ASS file: short groups, the spoken word highlighted in the accent colour.

python -m longform.ass <work> <reel name>  → <work>/reels/<name>/captions.ass
Reads reels/<name>/segments.json (reel timeline) and optional caption_fixes.json:
  {"replace": {"decían": "decidan"}, "drop_between": [[28.39, 28.45]], "insert": [[28.2, 28.34, "me"], ...]}
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from pydantic import BaseModel

from longform.edit import Word, load

MAX_WORDS = 3
MAX_CHARS = 18
PAUSE_S = 0.35
ACCENT = "&H47B5FF&"  # #FFB547 in ASS BGR
WHITE = "&HFFFFFF&"
HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Atkinson Hyperlegible,88,&H00FFFFFF,&H00FFFFFF,&H00120805,&H96000000,-1,0,0,0,100,100,0,0,1,6,2,2,80,80,640,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def ts(t: float) -> str:
    cs = max(0, round(t * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def group(words: list[Word]) -> list[list[Word]]:
    out: list[list[Word]] = []
    cur: list[Word] = []
    for w in words:
        text = " ".join(x.t for x in [*cur, w])
        if cur and (
            len(cur) >= MAX_WORDS or len(text) > MAX_CHARS or w.s - cur[-1].e > PAUSE_S or w.src == -1
        ):
            out.append(cur)
            cur = []
        cur.append(w)
        if w.t.endswith((".", "?", "!")) or (w.t.endswith(",") and len(cur) >= 2):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def events(groups: list[list[Word]], end: float) -> list[str]:
    rows: list[str] = []
    for gi, g in enumerate(groups):
        g_end = min(g[-1].e + 0.25, groups[gi + 1][0].s if gi + 1 < len(groups) else end)
        for i, w in enumerate(g):
            a = w.s
            b = g[i + 1].s if i + 1 < len(g) else g_end
            if b - a < 0.02:
                continue
            text = " ".join(
                (f"{{\\c{ACCENT}}}{x.t}{{\\c{WHITE}}}" if j == i else x.t) for j, x in enumerate(g)
            )
            rows.append(f"Dialogue: 0,{ts(a)},{ts(b)},Cap,,0,0,0,,{text}")
    return rows


def reel_words(work: Path, name: str) -> tuple[list[Word], float]:
    _, words, _, _, sources = load(work)
    stem = {Path(s).stem: i for i, s in enumerate(sources)}
    tl = json.loads((work / "reels" / name / "segments.json").read_text())
    out: list[Word] = []
    for r in tl:
        first = True
        for w in words:
            mid = (w.s + w.e) / 2
            if w.src == stem[r["src"]] and r["t_in"] <= mid <= r["t_in"] + r["dur"]:
                s0 = r["at"] + max(w.s, r["t_in"]) - r["t_in"]
                e0 = r["at"] + min(w.e, r["t_in"] + r["dur"]) - r["t_in"]
                out.append(Word(t=w.t, s=round(s0, 3), e=round(e0, 3), src=-1 if first else 0))
                first = False
    return out, tl[-1]["at"] + tl[-1]["dur"]


class Fixes(BaseModel):
    replace: dict[str, str] = {}
    drop_between: list[tuple[float, float]] = []
    insert: list[tuple[float, float, str]] = []


def apply_fixes(words: list[Word], fixes: Fixes) -> list[Word]:
    kept = [w for w in words if not any(a <= w.s <= b for a, b in fixes.drop_between)]
    kept += [Word(t=t, s=s, e=e, src=0) for s, e, t in fixes.insert]
    kept.sort(key=lambda w: w.s)
    out: list[Word] = []
    for w in kept:
        bare = w.t.rstrip(".,;:!?")
        new = fixes.replace.get(bare, bare)
        if new:
            out.append(w.model_copy(update={"t": new + w.t[len(bare) :]}))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("work", type=Path)
    ap.add_argument("name")
    a = ap.parse_args(argv)
    words, end = reel_words(a.work, a.name)
    fx = a.work / "reels" / a.name / "caption_fixes.json"
    if fx.exists():
        words = apply_fixes(words, Fixes.model_validate_json(fx.read_text()))
    rows = events(group(words), end)
    out = a.work / "reels" / a.name / "captions.ass"
    out.write_text(HEADER + "\n".join(rows) + "\n", encoding="utf-8")
    print(f"{len(rows)} caption events → {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
