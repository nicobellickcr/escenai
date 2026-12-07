"""Post-render QA gate for an episode.

Runs video-director's `qa_video.py` (vendored, MIT) against the plan we already have
(schedule.json + timing.json), then adds the series rules learned on episode 001:

- blank seam  (FAIL): a near-empty frame at a scene change. Ep 001 had 10: the outgoing scene
  faded out before the incoming one had anything on screen, so every cut "blinked".
- dead air    (FAIL): the picture frozen longer than DEAD_AIR_S outside the final hold.

Usage:
  python -m tools.qa_render videos/EP/renders/render.mp4 --project videos/EP [--out videos/EP/qa]
Exit 1 if any check FAILs. Writes report.md/json + beats/phone/hook sheets + qa_series.json.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel

VENDOR_QA = Path(__file__).parent / "vendor" / "video_director" / "qa_video.py"
SEAM_TOL_S = 0.1  # a flat frame this close to a scene start counts as a blank seam
DEAD_AIR_S = 2.5  # ep 001's longest designed hold was 1.93 s
MAX_TRUE_PEAK_DB = -1.0  # Reels/Shorts ceiling after the AAC encode

Level = Literal["PASS", "WARN", "FAIL", "INFO"]


class Check(BaseModel):
    level: Level
    check: str
    detail: str


def build_timeline(
    schedule: dict[str, float], total: float, size: tuple[int, int], fps: float
) -> dict[str, Any]:
    """video-director timeline from our schedule: every scene start is a beat.

    No planned `cuts`: our scenes change by a short exit/entry, not a hard cut, so the vendor's
    cut detector would report every seam as missing. Seams are judged by `blank_seams` instead.
    """
    starts = sorted(schedule.items(), key=lambda kv: kv[1])
    return {
        "meta": {"w": size[0], "h": size[1], "fps": fps, "dur": round(total, 3), "clock": "voice"},
        "scenes": [{"id": sid, "start": t} for sid, t in starts],
    }


def blank_seams(flat: list[dict[str, float]], seams: list[float], tol: float = SEAM_TOL_S) -> list[float]:
    """Scene starts that land on a near-uniform (empty) frame."""
    return sorted({s for s in seams for f in flat if f["from"] - tol <= s <= f["to"] + tol})


def dead_air(frozen: list[dict[str, Any]], limit: float = DEAD_AIR_S) -> list[dict[str, Any]]:
    """Frozen stretches longer than `limit`, ignoring the final hold (end card)."""
    return [f for f in frozen if f["secs"] > limit and not f.get("to_end")]


def series_checks(report: dict[str, Any], schedule: dict[str, float]) -> list[Check]:
    pic = report["picture"]
    seams = [t for t in schedule.values() if t > 0]
    checks: list[Check] = []
    blank = blank_seams(pic.get("flat", []), seams)
    if blank:
        checks.append(
            Check(
                level="FAIL",
                check="blank seam",
                detail=f"empty frame at scene change {blank}: incoming scene must show its anchor on frame 0 "
                "(FX.enter) and the outgoing scene must hold until the cut",
            )
        )
    else:
        checks.append(
            Check(level="PASS", check="blank seam", detail=f"{len(seams)} scene changes, none empty")
        )
    dead = dead_air(pic.get("frozen", []))
    if dead:
        spans = [f"{d['from']:.2f}-{d['to']:.2f} s" for d in dead]
        checks.append(Check(level="FAIL", check="dead air", detail=f"frozen > {DEAD_AIR_S} s at {spans}"))
    else:
        checks.append(Check(level="PASS", check="dead air", detail=f"no frozen stretch > {DEAD_AIR_S} s"))
    return checks


def run_vendor(video: Path, timeline: Path, out: Path) -> dict[str, Any]:
    cmd = [sys.executable, "-I", str(VENDOR_QA), str(video), "--out", str(out), "--beats", str(timeline)]
    cmd += ["--tp", str(MAX_TRUE_PEAK_DB)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode == 2:
        raise RuntimeError(f"qa_video could not read the film: {proc.stderr[-600:]}")
    report: dict[str, Any] = json.loads((out / "report.json").read_text())
    return report


def load_plan(project: Path) -> tuple[dict[str, float], float, tuple[int, int], float]:
    cfg = yaml.safe_load(Path("config.yaml").read_text())["video"]
    schedule = {k: float(v) for k, v in json.loads((project / "schedule.json").read_text()).items()}
    total = float(json.loads((project / "timing.json").read_text())["total"])
    w, h = cfg["resolution"]
    return schedule, total, (int(w), int(h)), float(cfg["fps"])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", type=Path)
    ap.add_argument("--project", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--size", help="WxH when it differs from config.yaml (e.g. 1920x1080 long-form)")
    a = ap.parse_args(argv)
    out: Path = a.out or a.project / "qa"
    out.mkdir(parents=True, exist_ok=True)
    schedule, total, size, fps = load_plan(a.project)
    if a.size:
        w, h = (int(x) for x in a.size.lower().split("x"))
        size = (w, h)
    tl_path = out / "timeline.json"
    tl_path.write_text(json.dumps(build_timeline(schedule, total, size, fps), indent=1))
    report = run_vendor(a.video, tl_path, out)
    ours = series_checks(report, schedule)
    (out / "qa_series.json").write_text(json.dumps([c.model_dump() for c in ours], indent=1))
    vendor = [Check(**c) for c in report["checks"]]
    for c in ours + [c for c in vendor if c.level in ("FAIL", "WARN")]:
        print(f"{c.level:5} {c.check}: {c.detail}")
    print(f"sheets: {out}/hook_sheet.jpg, beats_sheet.jpg, phone_sheet.jpg (look at all three)")
    return 1 if any(c.level == "FAIL" for c in vendor + ours) else 0


if __name__ == "__main__":
    raise SystemExit(main())
