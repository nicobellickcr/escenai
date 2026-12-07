"""Final picture: lay B-roll inserts (animated clips + footage) over the A-roll at their slots.

python -m longform.compose <work>   (reads <work>/inserts.json, writes <work>/picture.mov, video only)
inserts.json: [{"id": "b01", "file": ".../b01.mov", "at": 26.94, "dur": 3.2}, ...] — files are
1920x1080 30000/1001 clips of exactly `dur` seconds.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from pydantic import BaseModel

FPS = "30000/1001"


class Insert(BaseModel):
    id: str
    file: Path
    at: float
    dur: float
    fade: bool = False  # transparent PNG super: alpha fade in/out instead of a hard cut


def overlay_graph(inserts: list[Insert]) -> str:
    """Each insert shifted to its slot and shown only inside [at, at+dur): hard cut in and out."""
    parts = ["[0:v]tpad=stop_mode=clone:stop_duration=8[base]"]  # the end card outlasts the last word
    last = "base"
    for i, ins in enumerate(inserts, start=1):
        src = f"[{i}:v]fps={FPS}"
        if ins.fade:
            out_at = max(0.0, ins.dur - 0.25)
            src += f",format=rgba,fade=t=in:st=0:d=0.25:alpha=1,fade=t=out:st={out_at:.3f}:d=0.25:alpha=1"
        parts.append(f"{src},setpts=PTS-STARTPTS+{ins.at:.4f}/TB[i{i}]")
        on = f"between(t,{ins.at:.4f},{ins.at + ins.dur - 0.001:.4f})"
        parts.append(f"[{last}][i{i}]overlay=0:0:enable='{on}':eof_action=pass[v{i}]")
        last = f"v{i}"
    parts.append(f"[{last}]format=yuv420p[vout]")
    return ";".join(parts)


def cut_clip(src: Path, start: float, dur: float, out: Path, push: bool = False) -> None:
    """A frame-exact insert clip; optional slow 100→105 % push for live footage."""
    # tpad: hold the last frame when the slot outlasts the clip
    vf = f"fps={FPS},scale=1920:1080:flags=lanczos,tpad=stop_mode=clone:stop_duration=6"
    if push:
        vf = (
            f"scale=3840:2160:flags=lanczos,scale=w='trunc(3840*(1+0.05*t/{dur:.3f})/2)*2':"
            f"h='trunc(2160*(1+0.05*t/{dur:.3f})/2)*2':eval=frame,crop=3840:2160,scale=1920:1080:flags=lanczos,fps={FPS}"
        )
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-ss",
            f"{start:.3f}",
            "-i",
            str(src),
            "-t",
            f"{dur:.3f}",
            "-an",
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-crf",
            "14",
            "-preset",
            "medium",
            str(out),
        ],
        check=True,
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("work", type=Path)
    a = ap.parse_args(argv)
    work: Path = a.work
    inserts = [Insert(**x) for x in json.loads((work / "inserts.json").read_text())]
    total_txt = work / "total.txt"  # cut the picture exactly here (a copy-mux can only cut on keyframes)
    total = ["-t", total_txt.read_text().strip()] if total_txt.exists() else []
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(work / "aroll.mov")]
    for ins in inserts:
        if ins.fade:
            cmd += ["-loop", "1", "-framerate", FPS, "-t", f"{ins.dur:.3f}", "-i", str(ins.file)]
        else:
            cmd += ["-i", str(ins.file)]
    cmd += [
        "-filter_complex",
        overlay_graph(inserts),
        "-map",
        "[vout]",
        *total,
        "-an",
        "-c:v",
        "libx264",
        "-crf",
        "16",
        "-preset",
        "medium",
        "-g",
        "60",
        str(work / "picture.mov"),
    ]
    subprocess.run(cmd, check=True)
    print(f"{len(inserts)} inserts → {work / 'picture.mov'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
