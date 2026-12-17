"""Post-render QA gate for an episode.

Runs video-director's `qa_video.py` (vendored, MIT) against the plan we already have
(schedule.json + timing.json), then adds the series rules learned on episode 001:

- blank seam  (FAIL): a near-empty frame at a scene change. Ep 001 had 10: the outgoing scene
  faded out before the incoming one had anything on screen, so every cut "blinked".
- dead air    (FAIL): the picture frozen longer than the mode's limit outside the final hold.

Cine mode (tools/modos.py) adds two frame checks and skips the blank-seam check (it cuts through
near-black on purpose):
- hook motion (FAIL): frame 0 and the frame at HOOK_PROBE_S are the same picture, so the cover never
  comes alive (docs/ganchos.md: the strongest motion lives in the first seconds).
- loop seam   (FAIL): the last frame must return to the frame-0 composition (templates/cine/README.md).
The mode comes from the project's script.json (no `modo` key = animado); `--modo` overrides it.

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

import numpy as np
import numpy.typing as npt
import yaml
from pydantic import BaseModel

from tools.modos import DEFAULT_MODO, MODOS, ModoSpec, project_modo

VENDOR_QA = Path(__file__).parent / "vendor" / "video_director" / "qa_video.py"
SEAM_TOL_S = 0.1  # a flat frame this close to a scene start counts as a blank seam
DEAD_AIR_S = 2.5  # ep 001's longest designed hold was 1.93 s (animado; per mode in tools/modos.py)
HOOK_PROBE_S = 1.0  # by this time the cover must have moved
HOOK_MIN_CHANGE = 0.02  # mean abs gray difference (0-1) that counts as "something moved"
LOOP_MAX_DIFF = 0.08  # mean abs gray difference (0-1) under which the last frame "is" frame 0
PROBE_SIZE = (72, 128)  # gray thumbnails (w, h): compare composition, not detail or grain
MAX_TRUE_PEAK_DB = -1.0  # Reels/Shorts ceiling after the AAC encode

Level = Literal["PASS", "WARN", "FAIL", "INFO"]
Gray = npt.NDArray[np.uint8]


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


def frame_diff(a: Gray, b: Gray) -> float:
    """Mean absolute difference of two gray thumbnails, 0 (same) to 1 (inverted)."""
    if a.shape != b.shape:
        raise ValueError(f"thumbnail shapes differ: {a.shape} vs {b.shape}")
    return float(np.mean(np.abs(a.astype(np.float32) - b.astype(np.float32))) / 255.0)


def hook_check(first: Gray, probe: Gray) -> Check:
    d = frame_diff(first, probe)
    if d < HOOK_MIN_CHANGE:
        return Check(
            level="FAIL",
            check="hook motion",
            detail=f"frame 0 vs {HOOK_PROBE_S:.1f} s differ by {d:.3f} (< {HOOK_MIN_CHANGE}): "
            "the cover is static; start the hook's motion before 1 s (docs/ganchos.md)",
        )
    return Check(
        level="PASS", check="hook motion", detail=f"frame 0 vs {HOOK_PROBE_S:.1f} s differ by {d:.3f}"
    )


def loop_check(first: Gray, last: Gray, spec: ModoSpec) -> Check:
    d = frame_diff(first, last)
    if d <= LOOP_MAX_DIFF:
        return Check(level="PASS", check="loop seam", detail=f"last frame matches frame 0 (diff {d:.3f})")
    level: Level = "FAIL" if spec.loop_ending else "INFO"
    return Check(
        level=level,
        check="loop seam",
        detail=f"last frame differs from frame 0 by {d:.3f} (> {LOOP_MAX_DIFF}); "
        "end on the frame-0 composition for a seamless replay (templates/cine/README.md)",
    )


def dead_air(frozen: list[dict[str, Any]], limit: float = DEAD_AIR_S) -> list[dict[str, Any]]:
    """Frozen stretches longer than `limit`, ignoring the final hold (end card)."""
    return [f for f in frozen if f["secs"] > limit and not f.get("to_end")]


def series_checks(
    report: dict[str, Any], schedule: dict[str, float], spec: ModoSpec = MODOS[DEFAULT_MODO]
) -> list[Check]:
    pic = report["picture"]
    seams = [t for t in schedule.values() if t > 0]
    checks: list[Check] = []
    blank = blank_seams(pic.get("flat", []), seams) if spec.blank_seam_check else []
    if not spec.blank_seam_check:
        checks.append(Check(level="INFO", check="blank seam", detail=f"skipped in modo {spec.name}"))
    elif blank:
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
    limit = spec.dead_air_s
    dead = dead_air(pic.get("frozen", []), limit)
    if dead:
        spans = [f"{d['from']:.2f}-{d['to']:.2f} s" for d in dead]
        checks.append(Check(level="FAIL", check="dead air", detail=f"frozen > {limit} s at {spans}"))
    else:
        checks.append(Check(level="PASS", check="dead air", detail=f"no frozen stretch > {limit} s"))
    return checks


def gray_frame(video: Path, at: float | None) -> Gray:
    """One gray thumbnail at `at` seconds (None = the last frame), via ffmpeg."""
    w, h = PROBE_SIZE
    seek = ["-ss", f"{at:.3f}"] if at is not None else ["-sseof", "-0.1"]
    cmd = ["ffmpeg", "-v", "error", *seek, "-i", str(video), "-frames:v", "1"]
    cmd += ["-vf", f"scale={w}:{h},format=gray", "-f", "rawvideo", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    if len(raw) < w * h:
        raise RuntimeError(f"ffmpeg returned no frame at {at} s from {video}")
    return np.frombuffer(raw[: w * h], dtype=np.uint8).reshape(h, w)


def frame_checks(video: Path, spec: ModoSpec) -> list[Check]:
    first = gray_frame(video, 0.0)
    return [
        hook_check(first, gray_frame(video, HOOK_PROBE_S)),
        loop_check(first, gray_frame(video, None), spec),
    ]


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
    ap.add_argument("--modo", choices=list(MODOS), help="override the mode read from <project>/script.json")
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
    spec = project_modo(a.project, a.modo)
    ours = series_checks(report, schedule, spec)
    if spec.frame_checks:  # animado never ran these: its QA output stays exactly as before
        ours += frame_checks(a.video, spec)
    (out / "qa_series.json").write_text(json.dumps([c.model_dump() for c in ours], indent=1))
    vendor = [Check(**c) for c in report["checks"]]
    for c in ours + [c for c in vendor if c.level in ("FAIL", "WARN")]:
        print(f"{c.level:5} {c.check}: {c.detail}")
    print(f"sheets: {out}/hook_sheet.jpg, beats_sheet.jpg, phone_sheet.jpg (look at all three)")
    return 1 if any(c.level == "FAIL" for c in vendor + ours) else 0


if __name__ == "__main__":
    raise SystemExit(main())
