"""Vertical (9:16) A-roll for a reel cut from the long-form edit: python -m longform.reel <work> <reel.json>

reel.json: {"name": "clip1", "segments": [21, 22, ...], "face_x": 0.46, "zooms": [1.0, 1.07, ...]}
Each segment is re-rendered from the RAW camera file (crop 9:16 around the speaker, upscaled once
with lanczos), framing alternates between segments to hide the jump cuts; audio conformed per segment.
Writes <work>/reels/<name>/aroll.mov + segments.json (reel-local timeline).
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from longform.assemble import AUDIO, FPS, VIDEO, concat, conform_av, video_seconds


def vertical_filter(zoom: float, face_x: float, face_y: float = 0.36) -> str:
    h = int(1920 * zoom / 2) * 2
    return (
        f"scale=-2:{h}:flags=lanczos,"
        f"crop=1080:1920:x='min(max(iw*{face_x}-540,0),iw-1080)':y='(ih-1920)*{face_y}',"
        f"unsharp=5:5:0.5,fps={FPS},format=yuv420p"
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("work", type=Path)
    ap.add_argument("reel", type=Path)
    a = ap.parse_args(argv)
    cfg = json.loads(a.reel.read_text())
    rows = {r["idx"]: r for r in json.loads((a.work / "segments.json").read_text())}
    sources = {
        Path(s).stem: s for s in json.loads((a.work / "tr" / "transcript.json").read_text())["sources"]
    }
    out_dir = a.work / "reels" / cfg["name"]
    (out_dir / "segments").mkdir(parents=True, exist_ok=True)
    parts: list[Path] = []
    for i, idx in enumerate(cfg["segments"]):
        r = rows[idx]
        out = out_dir / "segments" / f"{idx}.mov"
        if not out.exists():
            cmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{r['t_in']:.3f}", "-to", f"{r['t_out']:.3f}"]
            cmd += ["-i", sources[r["src"]], "-vf", vertical_filter(cfg["zooms"][i], cfg["face_x"])]
            subprocess.run([*cmd, *VIDEO, *AUDIO, str(out)], check=True)
        parts.append(conform_av(out))
    concat(parts, out_dir / "aroll.mov")
    t = 0.0
    tl = []
    for idx, p in zip(cfg["segments"], parts, strict=True):
        d = video_seconds(p)
        tl.append(
            {
                "idx": idx,
                "src": rows[idx]["src"],
                "t_in": rows[idx]["t_in"],
                "at": round(t, 4),
                "dur": round(d, 4),
            }
        )
        t += d
    (out_dir / "segments.json").write_text(json.dumps(tl, indent=1))
    print(f"{len(parts)} segments → {out_dir / 'aroll.mov'} ({t:.2f} s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
