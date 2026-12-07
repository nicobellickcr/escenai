"""A-roll assembly: resolved cuts → pause-tightened, zoom-planned sub-segments → rendered, cached, joined.

Pure planning (`plan_segments`, `zoom_expr`) is tested; rendering shells out to ffmpeg.
- Pauses inside a keep longer than GAP_MAX_S become jump cuts, hidden by alternating framing.
- Camera moves: push = slow eased 100→105 %, punch = static 109 %, none = 100 %; jump cuts alternate.
- Zoom maths happens at 4K and is scaled down, so slow pushes have no 1-px stepping.
- Demo (screen) segments: app area of the screen recording in a rounded window on your brand
  background, synced camera picture-in-picture bottom-right, camera audio only; stutter ranges
  are rebuilt with motion interpolation (mpdecimate + minterpolate).
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from longform.edit import Cut, Word

GAP_MAX_S = 0.5  # longer pauses inside a keep are cut out
GAP_PAD_S = 0.15  # breath kept on each side of a removed pause
PUSH_TO = 1.05
PUNCH = 1.09
ALT = 1.06  # framing used to hide a jump cut
FPS = "30000/1001"
Kind = Literal["cam", "screen"]


@dataclass(frozen=True)
class Seg:
    idx: int
    section: int
    keep: int
    src: int
    kind: Kind
    t_in: float
    t_out: float
    z0: float
    z1: float

    @property
    def dur(self) -> float:
        return self.t_out - self.t_in


def split_at_pauses(cut: Cut, words: list[Word]) -> list[tuple[float, float]]:
    """Cut a keep into spans at pauses > GAP_MAX_S, keeping GAP_PAD_S of breath at each edge."""
    spans: list[tuple[float, float]] = []
    start = cut.t_in
    for i in range(cut.w_first, cut.w_last):
        gap = words[i + 1].s - words[i].e
        if gap > GAP_MAX_S:
            spans.append((start, words[i].e + GAP_PAD_S))
            start = words[i + 1].s - GAP_PAD_S
    spans.append((start, cut.t_out))
    return [(round(a, 3), round(b, 3)) for a, b in spans if b - a > 0.2]


def framing(move: str, sub: int, frac0: float, frac1: float) -> tuple[float, float]:
    """(z0, z1) for sub-span `sub` of a keep that covers keep-relative fraction frac0..frac1."""
    if move == "push":
        base = (1.0 + (PUSH_TO - 1.0) * frac0, 1.0 + (PUSH_TO - 1.0) * frac1)
        return base if sub % 2 == 0 else (base[0] + 0.04, base[1] + 0.04)
    if move == "punch":
        return (PUNCH, PUNCH) if sub % 2 == 0 else (1.0, 1.0)
    return (1.0, 1.0) if sub % 2 == 0 else (ALT, ALT)


def plan_segments(
    cuts: list[Cut], words: list[Word], screen_sections: set[int], screen_srcs: set[int] | None = None
) -> list[Seg]:
    """Sub-segments in playback order. A segment uses the demo layout only when it is in a screen
    section, comes from the demo camera (screen_srcs) and isn't forced to `layout: cam`."""
    segs: list[Seg] = []
    for c in cuts:
        spans = split_at_pauses(c, words)
        total = sum(b - a for a, b in spans)
        done = 0.0
        for j, (a, b) in enumerate(spans):
            f0, f1 = done / total, (done + b - a) / total
            done += b - a
            is_screen = c.section in screen_sections and c.layout != "cam"
            if screen_srcs is not None:
                is_screen = is_screen and c.src in screen_srcs
            kind: Kind = "screen" if is_screen else "cam"
            z0, z1 = framing(c.move, j, f0, f1) if kind == "cam" else (1.0, 1.0)
            segs.append(Seg(len(segs), c.section, c.keep, c.src, kind, a, b, round(z0, 4), round(z1, 4)))
    return segs


def zoom_expr(z0: float, z1: float, dur: float) -> str:
    """Per-frame zoom factor, smoothstep-eased from z0 to z1 over the segment."""
    if abs(z1 - z0) < 1e-4:
        return f"{z0:.4f}"
    p = f"min(t/{dur:.3f},1)"
    return f"({z0:.4f}+({z1 - z0:.4f})*({p})*({p})*(3-2*{p}))"


def cam_filter(seg: Seg, anchor: tuple[float, float], phase: int | None = None) -> str:
    z = zoom_expr(seg.z0, seg.z1, seg.dur)
    ax, ay = anchor
    return (
        f"{destutter(phase)},setpts=PTS-STARTPTS,scale=3840:2160:flags=lanczos,"
        f"scale=w='trunc(3840*{z}/2)*2':h='trunc(2160*{z}/2)*2':eval=frame:flags=bicubic,"
        f"crop=3840:2160:x='(iw-3840)*{ax}':y='(ih-2160)*{ay}',"
        f"scale=1920:1080:flags=lanczos,fps={FPS},format=yuv420p"
    )


def seg_key(seg: Seg, extra: str) -> str:
    blob = json.dumps([seg.src, seg.kind, seg.t_in, seg.t_out, seg.z0, seg.z1, extra], sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


AUDIO = [
    "-af",
    "highpass=f=70,afade=t=in:d=0.012,areverse,afade=t=in:d=0.02,areverse",
    "-c:a",
    "pcm_s24le",
    "-ar",
    "48000",
    "-ac",
    "2",
]
VIDEO = ["-c:v", "libx264", "-crf", "14", "-preset", "medium", "-g", "60"]


def render_cam(seg: Seg, src: Path, anchor: tuple[float, float], out: Path, phase: int | None = None) -> None:
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-ss",
        f"{seg.t_in:.3f}",
        "-to",
        f"{seg.t_out:.3f}",
        "-i",
        str(src),
        "-vf",
        cam_filter(seg, anchor, phase),
        *VIDEO,
        *AUDIO,
        str(out),
    ]
    subprocess.run(cmd, check=True)


class ScreenLayout(BaseModel):
    bg: Path  # 1920x1080 brand background
    app_crop: tuple[int, int, int, int]  # w, h, x, y of the app inside the screen recording
    win: tuple[int, int, int, int]  # w, h, x, y of the app window on the canvas
    win_mask: Path  # rounded-rect alpha, size of win
    pip: tuple[int, int, int, int]  # w, h, x, y
    pip_mask: Path
    pip_crop: tuple[int, int, int, int]  # w, h, x, y of the faces inside the camera frame
    shadow: Path  # 1920x1080 RGBA shadows for window + pip
    offset_s: float  # screen_t = cam_t - offset_s


def center_to_anchor(c: float, z: float) -> float:
    """Crop anchor (fraction of the excess) that puts source position `c` (0..1) at the frame centre."""
    if z <= 1.0:
        return 0.5
    return min(1.0, max(0.0, (c * z - 0.5) / (z - 1.0)))


DESTUTTER_KEEP_FPS = "15000/1001"
MCI = "minterpolate=fps=30000/1001:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1"


def dup_phase(src: Path, t_in: float, probe_s: float = 3.0) -> int | None:
    """Office cameras repeated every other frame (auto slow shutter): 15 fps in a 30 fps file.

    Returns which frames to keep from a segment seeked at t_in (0 = even, 1 = odd), or None when
    the footage has no repeat pattern. Measured on the segment's own frames, with the same seek.
    """
    raw = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-ss",
            f"{t_in:.3f}",
            "-t",
            f"{probe_s:.3f}",
            "-i",
            str(src),
            "-vf",
            "scale=320:180,format=gray",
            "-f",
            "rawvideo",
            "-",
        ],
        capture_output=True,
        check=True,
    ).stdout
    import numpy as np  # local: only long-form rendering needs numpy

    fr = np.frombuffer(raw, np.uint8).reshape(-1, 180, 320).astype(np.int16)
    d = np.array([float(np.abs(fr[i] - fr[i - 1]).mean()) for i in range(1, len(fr))])
    return phase_from_diffs(d.tolist())


def phase_from_diffs(d: list[float]) -> int | None:
    """d[i] = |frame i+1 - frame i|. Repeats show as every-other tiny diffs."""
    a = sum(d[0::2]) / max(1, len(d[0::2]))  # f1-f0, f3-f2, …
    b = sum(d[1::2]) / max(1, len(d[1::2]))  # f2-f1, f4-f3, …
    if min(a, b) > 0.5 * max(a, b):
        return None
    return 0 if a < b else 1


def destutter(phase: int | None) -> str:
    """Drop exactly the repeated frames, then rebuild 30 fps by motion interpolation."""
    if phase is None:
        return f"fps={FPS}"
    return f"select='not(mod(n+{phase},2))',setpts=N/({DESTUTTER_KEEP_FPS})/TB,{MCI}"


HEADER_PX = 56  # the demo app's top bar inside the app crop (stats + animated spinner)


def keep_frames(changed: list[int], s_in: float, dur: float, fps: int = 60, thr: int = 50) -> list[int]:
    """Segment-relative indices of the real (non-repeated) frames of a screen recording.

    `changed[i]` = pixels that changed between global frames i and i+1 (640x360, see fps scan).
    A tiny animated spinner in an app header defeats ffmpeg's block-based mpdecimate, so
    repeats are decided on whole-frame changed pixels (<= thr means "same frame").
    """
    g0 = round(s_in * fps)
    n = round(dur * fps)
    keep = [0]
    for k in range(1, n):
        g = g0 + k
        if 0 < g <= len(changed) and changed[g - 1] > thr:
            keep.append(k)
    return keep


def render_app(
    seg: Seg, screen_src: Path, lay: ScreenLayout, interp: bool, out: Path, changed: list[int] | None = None
) -> None:
    """Stage A (cached, the expensive part): the app area of the screen recording at 30 fps.

    Stutter ranges: keep only the real frames (their own timestamps) and rebuild an even
    30 fps by motion interpolation; minterpolate handles the irregular timing well.
    """
    cw, ch, cx, cy = lay.app_crop
    s_in = seg.t_in - lay.offset_s
    hdr = HEADER_PX
    if interp:
        # The header's animated spinner defeats repeat detection: blank it for the dedupe, then lay a
        # frozen copy of the header (static stats) back on top of the interpolated picture.
        graph = (
            f"[0:v]crop={cw}:{ch}:{cx}:{cy},split[a][b];"
            f"[b]trim=end_frame=1,crop={cw}:{hdr}:0:0,loop=-1:1,setpts=N/({FPS})/TB[h];"
            f"[a]drawbox=x=0:y=0:w={cw}:h={hdr}:color=black:t=fill,mpdecimate,{MCI}[m];"
            f"[m][h]overlay=0:0:shortest=1,setpts=PTS-STARTPTS[v]"
        )
    else:
        graph = f"[0:v]crop={cw}:{ch}:{cx}:{cy},fps={FPS},setpts=PTS-STARTPTS[v]"
    script = out.with_suffix(".fc.txt")
    script.write_text(graph, encoding="utf-8")
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-ss",
        f"{s_in:.3f}",
        "-t",
        f"{seg.dur:.3f}",
        "-i",
        str(screen_src),
        "-an",
        "-/filter_complex",
        str(script),
        "-map",
        "[v]",
        *VIDEO,
        str(out),
    ]
    subprocess.run(cmd, check=True)


def render_screen(
    seg: Seg,
    cam_src: Path,
    app: Path,
    lay: ScreenLayout,
    pip_phase: int | None,
    out: Path,
    focus: tuple[float, float, float, float] | None = None,
) -> None:
    """Stage B: app window (slow push or pull) + synced PiP on the brand background; camera audio."""
    cw, ch, _, _ = lay.app_crop
    ww, wh, wx, wy = lay.win
    pw, ph, px, py = lay.pip
    kw, kh, kx, ky = lay.pip_crop
    z0, z1 = (
        (1.0, 1.035) if seg.idx % 2 == 0 else (1.035, 1.0)
    )  # alternate push / pull: the UI never sits dead
    ax, ay = 0.0, 0.0  # default push anchors top-left: the app's own name never gets cropped
    if focus:  # punch in on what matters (the landing-page phone, the results table, the terminal)
        z0, z1, cx, cy = focus
        zmax = max(z0, z1)  # a pull-back ends at 1.0: aim with the tightest framing
        ax, ay = center_to_anchor(cx, zmax), center_to_anchor(cy, zmax)
    z = zoom_expr(z0, z1, seg.dur)
    graph = (
        # zoom maths at 2x so the slow push never steps a whole pixel (QA gate: "pops" on UI text)
        f"[1:v]setpts=PTS-STARTPTS,scale={cw * 2}:{ch * 2}:flags=lanczos,"
        f"scale=w='trunc({cw * 2}*{z}/2)*2':h='trunc({ch * 2}*{z}/2)*2':eval=frame:flags=bicubic,"
        f"crop={cw * 2}:{ch * 2}:x='(iw-{cw * 2})*{ax}':y='(ih-{ch * 2})*{ay}',"
        f"scale={ww}:{wh}:flags=lanczos,format=rgba[app];"
        f"[3:v]format=gray,scale={ww}:{wh}[am];[app][am]alphamerge[appr];"
        f"[2:v]setpts=PTS-STARTPTS,crop={kw}:{kh}:{kx}:{ky},scale={pw}:{ph}:flags=lanczos,{destutter(pip_phase)},"
        f"format=rgba[cam];"
        f"[4:v]format=gray,scale={pw}:{ph}[pm];[cam][pm]alphamerge[camr];"
        f"[0:v]format=rgba[bg];[bg][5:v]overlay=0:0[b1];[b1][appr]overlay={wx}:{wy}:eof_action=repeat[b2];"
        f"[b2][camr]overlay={px}:{py}:eof_action=repeat,fps={FPS},format=yuv420p[v]"
    )
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-loop",
        "1",
        "-framerate",
        FPS,
        "-i",
        str(lay.bg),
        "-i",
        str(app),
        "-ss",
        f"{seg.t_in:.3f}",
        "-t",
        f"{seg.dur:.3f}",
        "-i",
        str(cam_src),
        "-loop",
        "1",
        "-i",
        str(lay.win_mask),
        "-loop",
        "1",
        "-i",
        str(lay.pip_mask),
        "-loop",
        "1",
        "-i",
        str(lay.shadow),
        "-filter_complex",
        graph,
        "-map",
        "[v]",
        "-map",
        "2:a",
        "-t",
        f"{seg.dur:.3f}",
        *VIDEO,
        *AUDIO,
        str(out),
    ]
    subprocess.run(cmd, check=True)


def overlaps(seg_in: float, seg_out: float, ranges: list[tuple[float, float]]) -> bool:
    return any(a < seg_out and b > seg_in for a, b in ranges)


def video_seconds(path: Path) -> float:
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-count_packets",
            "-show_entries",
            "stream=nb_read_packets",
            "-of",
            "csv=p=0",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    return int(out.split()[0]) * 1001 / 30000


def conform_av(part: Path) -> Path:
    """Pad/trim a segment's audio to its exact video length (frames × 1001/30000).

    Video is whole frames, audio is exact: without this, 65 joins drifted lip-sync by 1.1 s.
    """
    out = part.with_name(part.stem + ".av.mov")
    if out.exists():
        return out
    dur = video_seconds(part)
    probe = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=start_time",
        "-of",
        "csv=p=0",
    ]
    v0 = float(
        subprocess.run([*probe, str(part)], capture_output=True, text=True, check=True).stdout.split()[0]
    )
    tmp = out.with_suffix(".tmp.mov")
    # a frame-accurate seek can leave the video starting one frame late; shift it back to 0
    cmd = ["ffmpeg", "-v", "error", "-y", "-itsoffset", f"{-v0:.6f}", "-i", str(part), "-i", str(part)]
    cmd += ["-map", "0:v", "-map", "1:a", "-c:v", "copy"]
    cmd += ["-af", f"apad=whole_dur={dur:.6f},atrim=0:{dur:.6f}", "-c:a", "pcm_s24le", str(tmp)]
    subprocess.run(cmd, check=True)
    tmp.rename(out)
    return out


def concat(parts: list[Path], out: Path) -> None:
    lst = out.with_suffix(".txt")
    lst.write_text("".join(f"file '{p}'\n" for p in parts), encoding="utf-8")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)],
        check=True,
    )
