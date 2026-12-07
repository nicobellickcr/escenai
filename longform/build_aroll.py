"""Build the A-roll for a long-form edit: python -m longform.build_aroll <work> [--only N,M] [--jobs 3]

Reads <work>/edit.json + tr/transcript.json + <work>/aroll.json (sources, anchors, screen layout,
stutter ranges). Renders each sub-segment once into <work>/segments/ (cached by content hash) and
concatenates them into <work>/aroll.mov. Writes <work>/segments.json (the timeline the B-roll and
music use).
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from longform.assemble import (
    ScreenLayout,
    Seg,
    concat,
    conform_av,
    dup_phase,
    overlaps,
    plan_segments,
    render_app,
    render_cam,
    render_screen,
    seg_key,
    video_seconds,
)
from longform.edit import load, resolve


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("work", type=Path)
    ap.add_argument("--only", help="comma-separated segment indices (preview)")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--out", default="aroll.mov")
    a = ap.parse_args(argv)
    work: Path = a.work
    cfg = json.loads((work / "aroll.json").read_text())
    edit, words, sents, durs, sources = load(work)
    cuts = resolve(edit, words, sents, durs)
    screen_srcs = {i for i, x in enumerate(sources) if Path(x).stem in set(cfg.get("screen_cam_sources", []))}
    segs = plan_segments(cuts, words, set(cfg["screen_sections"]), screen_srcs or None)
    lay = ScreenLayout(
        **{
            k: (Path(v) if isinstance(v, str) else tuple(v) if isinstance(v, list) else v)
            for k, v in cfg["layout"].items()
        }
    )
    stutter = [tuple(r) for r in cfg["stutter_cam_ranges"]]
    (work / "segments").mkdir(exist_ok=True)

    destut = set(cfg.get("destutter_sources", []))
    changed: list[int] | None = None
    if cfg.get("screen_changed"):
        import numpy as np

        changed = [int(x) for x in np.load(cfg["screen_changed"])]

    def cached(key: str, make: Callable[[Path], None]) -> Path:
        out = work / "segments" / f"{key}.mov"
        if not out.exists():
            tmp = out.with_suffix(".tmp.mov")
            make(tmp)
            tmp.rename(out)
        return out

    def job(seg: Seg) -> Path:
        src = Path(sources[seg.src])
        phase = dup_phase(src, seg.t_in) if src.stem in destut else None
        if seg.kind == "screen":
            excluded = any(a - 0.5 <= seg.t_in <= b + 0.5 for a, b in cfg.get("interp_except_t", []))
            interp = overlaps(seg.t_in, seg.t_out, stutter) or (
                bool(cfg.get("interp_all_screen")) and not excluded
            )
            app = cached(
                seg_key(seg, f"app3{interp}"),
                lambda o: render_app(seg, Path(cfg["screen_src"]), lay, interp, o, changed),
            )
            fz = next(
                (f[2:] for f in cfg.get("screen_focus_t", []) if f[0] - 0.5 <= seg.t_in <= f[1] + 0.5), None
            )
            focus = (float(fz[0]), float(fz[1]), float(fz[2]), float(fz[3])) if fz else None
            out = cached(
                seg_key(seg, f"v4screen{interp}{phase}{focus}{app.name}"),
                lambda o: render_screen(seg, src, app, lay, phase, o, focus),
            )
        else:
            ax, ay = cfg["anchors"].get(src.stem, [0.5, 0.42])
            anchor = (float(ax), float(ay))
            out = cached(seg_key(seg, f"v2{anchor}{phase}"), lambda o: render_cam(seg, src, anchor, o, phase))
        return conform_av(out)

    chosen = [segs[int(i)] for i in a.only.split(",")] if a.only else segs
    with ThreadPoolExecutor(max_workers=a.jobs) as ex:
        parts = list(ex.map(job, chosen))
    concat(parts, work / a.out)
    t = 0.0
    rows = []
    for s, part in zip(chosen, parts, strict=True):
        real = video_seconds(part)  # actual frames after conform; plan durations drift by up to 0.4 s
        rows.append(
            {
                "idx": s.idx,
                "section": s.section,
                "keep": s.keep,
                "kind": s.kind,
                "src": Path(sources[s.src]).stem,
                "t_in": s.t_in,
                "t_out": round(s.t_in + real, 3),
                "at": round(t, 4),
                "dur": round(real, 4),
            }
        )
        t += real
    (work / ("segments.json" if not a.only else "segments_preview.json")).write_text(
        json.dumps(rows, indent=1)
    )
    print(f"{len(chosen)} segments → {work / a.out} ({t / 60:.2f} min)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
