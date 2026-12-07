"""B-roll slots on the final timeline: where each insert starts, how long, and the words under it."""

from __future__ import annotations

from typing import Any

from longform.assemble import Seg
from longform.edit import Cut, Word, find_phrase

MAX_ANIM_S = 7.0
MAX_FOOTAGE_S = 6.0
MIN_S = 3.0
SNAP_S = 1.5  # an insert ending this close to a cut extends to it: no flash or stub of the speaker
END_CARD_S = 11.0  # starts 6 s before the last word, holds 5 s after: the video ends on it
LEAD_S = 0.15  # cut to the B-roll just before the anchor word


def timeline_words(cut: Cut, words: list[Word], segs: list[tuple[Seg, float]]) -> list[tuple[float, int]]:
    """(timeline time, word index) for every word of the keep that survives pause tightening."""
    out: list[tuple[float, int]] = []
    for g, at in segs:
        for i in range(cut.w_first, cut.w_last + 1):
            w = words[i]
            if w.s >= g.t_in - 0.01 and w.e <= g.t_out + 0.01:
                out.append((round(at + w.s - g.t_in, 3), i))
    return out


def snap_to_cut(st: float, dur: float, cuts: list[float]) -> float:
    """Extend an insert to the next cut when it would otherwise leave a sliver of the speaker."""
    end = st + dur
    nxt = min((c for c in cuts if c >= end - 1e-6), default=None)
    if nxt is not None and nxt - end < SNAP_S:
        return round(nxt - st, 3)
    return dur


def slots(
    cuts: list[Cut], words: list[Word], segs: list[Seg], anchors: dict[tuple[int, int], str | None]
) -> list[dict[str, Any]]:
    pos: list[float] = []
    t = 0.0
    for g in segs:
        pos.append(t)
        t += g.dur
    out: list[dict[str, Any]] = []
    for c in cuts:
        if not c.broll:
            continue
        gs = [(g, p) for g, p in zip(segs, pos, strict=True) if g.section == c.section and g.keep == c.keep]
        tw = timeline_words(c, words, gs)
        k_end = gs[-1][1] + gs[-1][0].dur
        footage = c.broll.startswith("FOOTAGE")
        phrase = anchors.get((c.section, c.keep))
        if c.broll.startswith("END CARD"):
            st, dur = k_end - 6.0, END_CARD_S
        elif c.broll.startswith("LOGO"):
            st, dur = k_end - 3.2, 3.2
        else:
            if phrase:
                wi = find_phrase(words, c.w_first, c.w_last, phrase)
                st = next(x for x, i in tw if i >= wi) - LEAD_S
            else:
                st = gs[0][1] + 0.4
            dur = min(MAX_FOOTAGE_S if footage else MAX_ANIM_S, k_end - st - 0.3)
        dur = max(MIN_S, dur)
        if not c.broll.startswith("END CARD"):
            dur = snap_to_cut(st, dur, [p + g.dur for g, p in zip(segs, pos, strict=True)])
        out.append(
            {
                "id": f"b{len(out) + 1:02d}",
                "section": c.section,
                "keep": c.keep,
                "at": round(st, 2),
                "dur": round(dur, 2),
                "brief": c.broll,
                "footage": footage,
                "words": [[round(x - st, 2), words[i].t] for x, i in tw if st - 0.3 <= x <= st + dur + 0.3],
            }
        )
    return out
