"""Build caption groups from real word timestamps and write the captions composition.

python -m tools.captions --project videos/000-plantilla --schedule schedule.json
  schedule.json = {"s01": 0.0, "s02": 5.12, ...}  (scene start offsets in the episode, seconds)
  reads <project>/audio_meta.json (voices[].id/words, relative to each voice file)
  writes <project>/compositions/captions.html and <project>/captions.json
  --modo animado|cine: group size limits (tools/modos.py); default = the mode in <project>/script.json.
  --phrases: break lines where a person would (never inside a name, never on "de" or "la"); for recorded voices.
  --bottom 410 s01=700: px from the bottom edge, to keep the line off the mouth of a person on camera: 410 in the
  film, 700 in s01 (700 is the place under a filmed page).
  The look itself (font, colours, highlight) always comes from the member's estilo CSS variables.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel

from tools.modos import MODOS, project_modo

ROOT = Path(__file__).resolve().parent.parent
MAX_WORDS = 4
MAX_CHARS = 26
PAUSE_BREAK_S = 0.3
FIRST_CAPTION_MIN_S = 0.1
HOLD_AFTER_S = 0.15
SENTENCE_END = (".", ",", ":", ";", "?", "!", "…")
MIN_SHOW_S = 0.45  # a caption shorter than this only flashes
# a line that ends on one of these leaves the reader hanging ("que la | inteligencia")
LEANS_FORWARD = {
    "a", "al", "ante", "con", "contra", "de", "del", "desde", "e", "el", "en", "entre", "es", "esa",
    "ese", "esta", "este", "la", "las", "le", "les", "lo", "los", "me", "mi", "mis", "muy", "más", "ni",
    "no", "nos", "o", "para", "pero", "por", "porque", "que", "se", "si", "sin", "sobre", "son", "su",
    "sus", "te", "tu", "tus", "u", "un", "una", "unas", "uno", "unos", "y",
}  # fmt: skip


class Word(BaseModel):
    text: str
    start: float
    end: float


class Group(BaseModel):
    start: float
    end: float
    words: list[Word]
    bottom: int | None = None  # px from the bottom edge, when it is not the film's


def episode_words(voices: list[dict[str, Any]], schedule: dict[str, float]) -> list[Word]:
    """Shift each scene's words by its start offset → one absolute timeline."""
    out: list[Word] = []
    for v in voices:
        vid = str(v["id"])
        if vid not in schedule:
            raise KeyError(f"voice {vid} has no scene start in the schedule")
        off = schedule[vid]
        raw = v.get("words") or []
        assert isinstance(raw, list)
        out += [Word(text=w["text"], start=w["start"] + off, end=w["end"] + off) for w in raw]
    return sorted(out, key=lambda w: w.start)


def drop_quiet(groups: list[Group], quiet: list[tuple[float, float]]) -> list[Group]:
    """Drop groups that start inside a quiet range (e.g. while an on-screen title says the same words)."""
    return [g for g in groups if not any(a <= g.start < b for a, b in quiet)]


def _bare(text: str) -> str:
    return text.strip(".,;:¿?¡!…\"'()").lower()


def _inside_name(words: list[Word], at: int, names: list[list[str]]) -> bool:
    """True when a break before word `at` would split one of the names."""
    said = [_bare(w.text) for w in words]
    return any(
        said[i : i + len(n)] == n for n in names for i in range(max(0, at - len(n) + 1), at) if len(n) > 1
    )


def _best_split(
    words: list[Word], max_words: int, max_chars: int, names: list[list[str]]
) -> list[list[Word]]:
    """The cheapest way to break one stretch of speech into lines (dynamic programming).

    Costs, in order of weight: splitting a name, a line that only flashes, a line that ends on "de" or "la",
    a word left alone, and lines of very different length.
    """
    ideal = min(max_chars, sum(len(w.text) + 1 for w in words)) * 0.75
    best: list[tuple[float, int]] = [(0.0, 0)] + [(float("inf"), 0)] * len(words)
    for j in range(1, len(words) + 1):
        for i in range(max(0, j - max_words), j):
            line = words[i:j]
            chars = sum(len(w.text) + 1 for w in line) - 1
            if chars > max_chars and len(line) > 1:
                continue
            last = j == len(words)
            until = words[j].start if not last else line[-1].end + HOLD_AFTER_S
            cost = best[i][0] + 1 + ((chars - ideal) / max_chars) ** 2
            cost += 40 * (i > 0 and _inside_name(words, i, names))
            cost += 6 * (until - line[0].start < MIN_SHOW_S)
            cost += 3 * (not last and _bare(line[-1].text) in LEANS_FORWARD)
            cost += 1.5 * (len(line) == 1 and len(words) > 1)
            if cost < best[j][0]:
                best[j] = (cost, i)
    lines, j = [], len(words)
    while j:
        lines.append(words[best[j][1] : j])
        j = best[j][1]
    return lines[::-1]


def _stretches(words: list[Word]) -> list[list[Word]]:
    """Speech between pauses and punctuation: captions never cross these."""
    out: list[list[Word]] = [[]]
    for i, w in enumerate(words):
        out[-1].append(w)
        if i + 1 < len(words) and (
            w.text.endswith(SENTENCE_END) or words[i + 1].start - w.end >= PAUSE_BREAK_S
        ):
            out.append([])
    return [x for x in out if x]


def phrase_groups(
    words: list[Word], max_words: int = MAX_WORDS, max_chars: int = MAX_CHARS, names: list[str] | None = None
) -> list[Group]:
    """Captions that break where a person would, for a recorded voice with its real pauses."""
    split_names = [[_bare(w) for w in n.split()] for n in names or []]
    return _timed([g for x in _stretches(words) for g in _best_split(x, max_words, max_chars, split_names)])


def glossary(path: Path = ROOT / "config.yaml") -> list[str]:
    """Names that stay on one line: the ones the creator lists for the transcriber (footage.glossary)."""
    data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
    return list(((data or {}).get("footage") or {}).get("glossary") or [])


def group_words(words: list[Word], max_words: int = MAX_WORDS, max_chars: int = MAX_CHARS) -> list[Group]:
    groups: list[list[Word]] = []
    cur: list[Word] = []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        chars = sum(len(x.text) + 1 for x in cur)
        full = len(cur) >= max_words or (nxt is not None and chars + len(nxt.text) > max_chars)
        pause = nxt is not None and nxt.start - w.end >= PAUSE_BREAK_S and len(cur) >= 2
        if nxt is None or full or pause or w.text.endswith(SENTENCE_END):
            groups.append(cur)
            cur = []
    return _timed(groups)


def _timed(groups: list[list[Word]]) -> list[Group]:
    result: list[Group] = []
    for k, g in enumerate(groups):
        start = max(g[0].start, FIRST_CAPTION_MIN_S)
        end = g[-1].end + HOLD_AFTER_S
        if k + 1 < len(groups):
            end = min(end, groups[k + 1][0].start)
        result.append(Group(start=round(start, 3), end=round(max(end, start + 0.2), 3), words=g))
    return result


def bottoms(values: list[str]) -> tuple[int | None, dict[str, int]]:
    """`410 s01=700` → 410 px for the film, 700 in s01 (px from the bottom edge)."""
    own = dict(v.split("=", 1) for v in values if "=" in v)
    film = [int(v) for v in values if "=" not in v]
    return (film[-1] if film else None), {k: int(v) for k, v in own.items()}


def placed(groups: list[Group], schedule: dict[str, float], own: dict[str, int]) -> list[Group]:
    """Give the captions of the scenes in `own` their height: under a filmed page, away from a face."""
    if unknown := set(own) - set(schedule):
        raise KeyError(f"no such scene: {', '.join(sorted(unknown))}")
    starts = sorted((at, k) for k, at in schedule.items())
    out = []
    for g in groups:
        scene = [k for at, k in starts if at <= g.start + 0.001][-1]
        out.append(g.model_copy(update={"bottom": own[scene]}) if scene in own else g)
    return out


def render_html(groups: list[Group], total_s: float, bottom_px: int | None = None) -> str:
    divs = []
    for i, g in enumerate(groups):
        spans = "".join(
            f'<span class="cw" id="cap{i}-w{j}">{html.escape(w.text)}</span>' for j, w in enumerate(g.words)
        )
        own = "" if g.bottom is None else f' style="bottom: {g.bottom}px"'
        divs.append(
            f'    <div class="cap clip" id="cap{i}" data-start="{g.start}" '
            f'data-duration="{round(g.end - g.start, 3)}"{own} data-layout-allow-caption-zone>{spans}</div>'
        )
    data = json.dumps([[g.start, g.end, [[w.start, w.end] for w in g.words]] for g in groups])
    template = (
        TEMPLATE if bottom_px is None else TEMPLATE.replace("var(--cap-bottom, 700px)", f"{bottom_px}px")
    )
    return (
        template.replace("{{DIVS}}", "\n".join(divs))
        .replace("{{DATA}}", data)
        .replace("{{TOTAL}}", str(round(total_s, 3)))
    )


TEMPLATE = """<template>
  <style>
    #root { position: absolute; inset: 0; pointer-events: none; }
    /* 9:16 Reels: caption bottom edge ~y 1220, inside the platform-safe band (series/design.md) */
    .cap {
      position: absolute; left: 192px; right: 192px; bottom: var(--cap-bottom, 700px);
      text-align: center; font-family: var(--cap-font, var(--font-body)); font-weight: var(--cap-weight, 700);
      font-size: var(--cap-size, 64px); text-transform: var(--cap-transform, none);
      line-height: 1.15; color: var(--cap-ink, var(--ink)); overflow: visible; opacity: 0;
      text-shadow: var(--cap-shadow, 0 2px 18px rgba(7, 11, 20, 0.9));
    }
    .cap .cw { display: inline-block; margin: 0 0.06em; padding: 0 0.08em; border-radius: 0.18em; }
  </style>
  <!-- GENERATED by tools/captions.py from real word timestamps. Do not hand-edit; re-run the tool. -->
  <div id="root" data-composition-id="captions" data-width="1080" data-height="1920" data-duration="{{TOTAL}}">
{{DIVS}}
  </div>
  <script>
    const tl = gsap.timeline({ paused: true });
    const css = getComputedStyle(document.documentElement);
    const v = (name, fallback) => css.getPropertyValue(name).trim() || fallback;
    const INK = v("--cap-ink", v("--ink", "#ffffff"));
    const HL = v("--cap-hl", v("--accent", "#f2c14e"));
    const MODE = v("--cap-mode", "color");  // color | caja (box behind the active word)
    const ON_HL = v("--cap-on-hl", "#0b0b0f");
    const groups = {{DATA}};
    groups.forEach(([start, end, words], i) => {
      const el = `#cap${i}`;
      tl.fromTo(el, { opacity: 0, y: 14 }, { opacity: 1, y: 0, duration: 0.14, ease: "back.out(2)" }, start);
      words.forEach(([ws, we], j) => {
        const w = `#cap${i}-w${j}`;
        const on = MODE === "caja" ? { color: ON_HL, backgroundColor: HL } : { color: HL };
        const off = MODE === "caja" ? { color: INK, backgroundColor: "rgba(0,0,0,0)" } : { color: INK };
        tl.fromTo(w, { ...off, y: 0 }, { ...on, y: -4, duration: 0.08, ease: "power2.out" }, ws);
        tl.to(w, { ...off, y: 0, duration: 0.08 }, Math.max(ws + 0.08, we));
      });
      tl.to(el, { opacity: 0, duration: 0.1, ease: "power2.in" }, Math.max(start + 0.14, end - 0.1));
      tl.set(el, { opacity: 0 }, end);
    });
    window.__timelines["captions"] = tl;
  </script>
</template>
"""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="captions")
    ap.add_argument("--project", type=Path, required=True)
    ap.add_argument("--schedule", type=Path, required=True)
    ap.add_argument("--total", type=float, required=True, help="episode duration (s)")
    ap.add_argument(
        "--quiet",
        action="append",
        default=[],
        metavar="START,END",
        help="no captions starting in this range (title already on screen); repeatable",
    )
    ap.add_argument("--modo", choices=list(MODOS), help="override the mode read from <project>/script.json")
    ap.add_argument("--phrases", action="store_true", help="break lines where a person would")
    ap.add_argument(
        "--bottom",
        nargs="+",
        default=[],
        metavar="PX|SCENE=PX",
        help="from the bottom edge (default: the look's)",
    )
    args = ap.parse_args(argv)
    spec = project_modo(args.project, args.modo)
    meta = json.loads((args.project / "audio_meta.json").read_text(encoding="utf-8"))
    schedule = {k: float(v) for k, v in json.loads(args.schedule.read_text(encoding="utf-8")).items()}
    quiet = [(float(a), float(b)) for a, b in (q.split(",") for q in args.quiet)]
    words = episode_words(meta["voices"], schedule)
    size = (spec.caption_max_words, spec.caption_max_chars)
    made = phrase_groups(words, *size, glossary()) if args.phrases else group_words(words, *size)
    bottom, own = bottoms(args.bottom)
    groups = placed(drop_quiet(made, quiet), schedule, own)
    (args.project / "compositions").mkdir(exist_ok=True)
    (args.project / "compositions/captions.html").write_text(
        render_html(groups, args.total, bottom), encoding="utf-8"
    )
    (args.project / "captions.json").write_text(
        json.dumps([g.model_dump(exclude_none=True) for g in groups], ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    print(json.dumps({"ok": True, "groups": len(groups)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
