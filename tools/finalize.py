"""Loudness-normalize a render and verify delivery specs.

python -m tools.finalize videos/EP/renders/render.mp4 output/EP/   → output/EP/final_vN.mp4 (next free N)
Two-pass ffmpeg loudnorm to config.yaml audio targets; video stream copied untouched.
Prints a JSON report; exit 1 if a hard spec fails (size, fps, A/V sync, loudness).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
LUFS_TOLERANCE = 1.0
AV_SYNC_TOLERANCE_S = 0.05
LRA = 11


class Spec(BaseModel):
    width: int
    height: int
    fps: int
    lufs: float
    true_peak: float


class Report(BaseModel):
    path: str
    width: int
    height: int
    fps: float
    video_s: float
    audio_s: float
    lufs: float
    ok: bool
    problems: list[str]


def load_spec() -> Spec:
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    w, h = cfg["video"]["resolution"]
    return Spec(
        width=w,
        height=h,
        fps=cfg["video"]["fps"],
        lufs=cfg["audio"]["loudness_lufs"],
        true_peak=cfg["audio"]["true_peak_db"],
    )


def run(cmd: list[str]) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if r.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed: {r.stderr[-400:]}")
    return r.stdout + r.stderr


def next_version(out_dir: Path) -> Path:
    n = 1
    while (out_dir / f"final_v{n}.mp4").exists():
        n += 1
    return out_dir / f"final_v{n}.mp4"


def second_pass_filter(base: str, m: dict[str, str], video_s: float) -> str:
    """Measured loudnorm + 4x-oversampled limiter at -3 dBFS (clipped DJI peaks) + pad/trim to the video.

    loudnorm miscounts the time of the last ~3 s it lets out: it can leave a 33 ms hole in the sound, or run
    the audio ~70 ms past the video, which fails the A/V check. So the clock is counted again from the
    samples, and the audio is cut at the last video frame.
    """
    return (
        f"{base}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
        f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true"
        f",aresample=192000,alimiter=limit=0.708:attack=1:release=50:level=false,aresample=48000"
        f",asetpts=N/SR/TB,apad,atrim=0:{video_s:.3f}"
    )


def aac_encoder() -> list[str]:
    """Apple's AAC (macOS) when present: ffmpeg's native AAC overshot true peak by +4 dB on the
    clipped transients of a camera-mic recording (+1.5 dBTP vs -2.7 dBTP with aac_at at 256k)."""
    enc = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    return ["aac_at", "-b:a", "256k"] if " aac_at " in enc else ["aac", "-b:a", "192k"]


def video_duration(path: Path) -> float:
    out = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)]))
    return float(next(s for s in out["streams"] if s["codec_type"] == "video")["duration"])


def loudnorm(src: Path, dst: Path, spec: Spec) -> None:
    base = f"loudnorm=I={spec.lufs}:TP={spec.true_peak}:LRA={LRA}"
    out = run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            "-i",
            str(src),
            "-af",
            base + ":print_format=json",
            "-f",
            "null",
            "-",
        ]
    )
    m = json.loads(out[out.rindex("{") : out.rindex("}") + 1])
    second = second_pass_filter(base, m, video_duration(src))
    dst.parent.mkdir(parents=True, exist_ok=True)
    run(
        [
            "ffmpeg",
            "-hide_banner",
            "-y",
            "-i",
            str(src),
            "-c:v",
            "copy",
            "-af",
            second,
            "-ar",
            "48000",
            "-c:a",
            *aac_encoder(),
            "-movflags",
            "+faststart",
            str(dst),
        ]
    )


def probe(path: Path) -> tuple[int, int, float, float, float]:
    out = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)]))
    v = next(s for s in out["streams"] if s["codec_type"] == "video")
    a = next(s for s in out["streams"] if s["codec_type"] == "audio")
    num, den = (int(x) for x in v["r_frame_rate"].split("/"))
    return int(v["width"]), int(v["height"]), num / den, float(v["duration"]), float(a["duration"])


def integrated_lufs(path: Path) -> float:
    out = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128", "-f", "null", "-"])
    vals = re.findall(r"I:\s+(-?\d+(?:\.\d+)?) LUFS", out)
    return float(vals[-1])


def sound_holes(path: Path) -> list[float]:
    """Seconds where the sound stops for a moment: a packet that lasts longer than the samples inside it."""
    ask = ["-select_streams", "a", "-show_entries", "packet=pts_time,duration", "-of", "csv=p=0"]
    rows = [x.split(",") for x in run(["ffprobe", "-v", "error", *ask, str(path)]).split()]
    full = max((int(r[1]) for r in rows[:1]), default=0)
    return [round(float(r[0]), 2) for r in rows if int(r[1]) > full]


def verify(path: Path, spec: Spec) -> Report:
    w, h, fps, vs, as_ = probe(path)
    lufs = integrated_lufs(path)
    problems = []
    if (w, h) != (spec.width, spec.height):
        problems.append(f"size {w}x{h} != {spec.width}x{spec.height}")
    if round(fps) != spec.fps:
        problems.append(f"fps {fps} != {spec.fps}")
    if abs(vs - as_) > AV_SYNC_TOLERANCE_S:
        problems.append(f"audio {as_:.3f}s vs video {vs:.3f}s")
    if holes := sound_holes(path):
        problems.append(f"the sound has a hole at {holes} s")
    if abs(lufs - spec.lufs) > LUFS_TOLERANCE:
        problems.append(f"loudness {lufs} LUFS (target {spec.lufs})")
    return Report(
        path=str(path),
        width=w,
        height=h,
        fps=fps,
        video_s=vs,
        audio_s=as_,
        lufs=lufs,
        ok=not problems,
        problems=problems,
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="finalize")
    ap.add_argument("render", type=Path)
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("--size", help="WxH when it differs from config.yaml (e.g. 1920x1080 long-form)")
    ap.add_argument("--fps", type=int, help="when it differs from config.yaml (24 for a film shot at 24)")
    args = ap.parse_args(argv)
    spec = load_spec()
    if args.size:
        w, h = (int(x) for x in args.size.lower().split("x"))
        spec = spec.model_copy(update={"width": w, "height": h})
    if args.fps:
        spec = spec.model_copy(update={"fps": args.fps})
    dst = next_version(args.out_dir)
    loudnorm(args.render, dst, spec)
    report = verify(dst, spec)
    print(report.model_dump_json(indent=1))
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
