"""Finish a long-form edit after the A-roll is built: slots → inserts → supers → SFX → beds → mix → master.

python -m longform.finish <work>      (reads aroll.mov, segments.json, edit.json, finish.json)

finish.json (episode-specific):
  {"broll_render": ".../renders/broll.mp4", "broll_offsets": ".../offsets.json",
   "footage": {"b04": [["raw/cam/take01.mp4", 0.2, 4.7]], "b08": [[...], [...]]},
   "supers": [{"id": "hook", "kind": "hook", "title": "...", "anchor": [section, keep],
               "offset": 0.3, "dur": 3.3}],
   "brand": "raw/brand"}
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path
from typing import Any

from longform.assemble import Seg
from longform.broll import slots
from longform.compose import cut_clip
from longform.edit import load, resolve
from longform.supers import Super, render


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def hold(src: Path, dur: float, out: Path) -> None:
    """Pad a clip with its last frame up to `dur` (slot longer than the rendered animation)."""
    run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-i",
            str(src),
            "-vf",
            "tpad=stop_mode=clone:stop_duration=10",
            "-t",
            f"{dur:.3f}",
            "-c:v",
            "libx264",
            "-crf",
            "14",
            "-preset",
            "medium",
            str(out),
        ]
    )


def actual_segments(work: Path, sources: list[str]) -> tuple[list[Seg], list[dict[str, Any]]]:
    stem = {Path(x).stem: i for i, x in enumerate(sources)}
    rows = json.loads((work / "segments.json").read_text())
    segs = [
        Seg(r["idx"], r["section"], r["keep"], stem[r["src"]], r["kind"], r["t_in"], r["t_out"], 1.0, 1.0)
        for r in rows
    ]
    return segs, rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("work", type=Path)
    work: Path = ap.parse_args(argv).work
    cfg = json.loads((work / "finish.json").read_text())
    edit, words, sents, durs, sources = load(work)
    cuts = resolve(edit, words, sents, durs)
    segs, rows = actual_segments(work, sources)
    anchors = {(si, ki): k.broll_at for si, sec in enumerate(edit.sections) for ki, k in enumerate(sec.keeps)}
    sl = slots(cuts, words, segs, anchors)
    (work / "broll_slots.json").write_text(json.dumps(sl, ensure_ascii=False, indent=1))
    ins_dir = work / "inserts"
    ins_dir.mkdir(exist_ok=True)
    offsets = json.loads(Path(cfg["broll_offsets"]).read_text())
    inserts: list[dict[str, Any]] = []
    for b in sl:
        if b["footage"]:
            t = b["at"]
            for j, (src, start, dur) in enumerate(cfg["footage"][b["id"]]):
                out = ins_dir / f"{b['id']}_{j}.mov"
                cut_clip(work.parent / src, start, dur, out, push=True)
                inserts.append({"id": f"{b['id']}_{j}", "file": str(out), "at": round(t, 3), "dur": dur})
                t += dur
            continue
        o = offsets[b["id"]]
        raw = ins_dir / f"{b['id']}_raw.mov"
        cut_clip(Path(cfg["broll_render"]), o["start"], o["dur"], raw)
        out = ins_dir / f"{b['id']}.mov"
        hold(raw, b["dur"], out)
        inserts.append({"id": b["id"], "file": str(out), "at": b["at"], "dur": b["dur"]})
    first = {(r["section"], r["keep"]): r["at"] for r in reversed(rows)}
    brand = work.parent / cfg["brand"]
    for s in cfg["supers"]:
        sup = Super(
            id=s["id"],
            kind=s["kind"],
            title=s["title"],
            sub=s.get("sub", ""),
            at=round(first[tuple(s["anchor"])] + s["offset"], 3),
            dur=s["dur"],
        )
        png = ins_dir / f"super_{sup.id}.png"
        render(sup, brand, png)
        inserts.append({"id": sup.id, "file": str(png), "at": sup.at, "dur": sup.dur, "fade": True})
    inserts.sort(key=lambda x: x["at"])
    (work / "inserts.json").write_text(json.dumps(inserts, indent=1))
    end_card = next(b for b in sl if b["brief"].startswith("END CARD"))
    total = round(end_card["at"] + end_card["dur"], 3)
    (work / "total.txt").write_text(f"{total}\n")
    print(f"{len(inserts)} inserts; total {total} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
