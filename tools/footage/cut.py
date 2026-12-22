"""Render a cut plan: scene clips, scene voices, the voice stem and the timing files the film is built on.

Everything is counted in whole frames, so picture, voice and scene starts can never drift apart.
"""

from __future__ import annotations

import json
import tempfile
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
from pydantic import BaseModel

from tools.footage import cache, hdr
from tools.footage.media import SAMPLE_RATE, Audio, Media, fast_decode, run, write_wav
from tools.footage.models import CutPlan, Scene
from tools.footage.plan import DEFAULTS, PauseConfig, frame_segments, scene_words

FADE_S = 0.010  # at every cut of the voice: no clicks
WIDTH, HEIGHT = 1080, 1920
HDR_TABLE = "to_sdr.cube"
BT709 = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]


class SceneCut(BaseModel):
    start: float
    dur: float
    frames: int
    segments: list[tuple[float, float]]  # source seconds
    cuts: list[float]  # scene seconds where each segment starts: the jump cuts
    tail: int = 0  # frames the last picture holds


class Edl(BaseModel):
    total: float
    fps: int = 30
    source: str = ""
    scenes: dict[str, SceneCut]


def edl(plan: CutPlan, cfg: PauseConfig = DEFAULTS) -> Edl:
    fps, done, rows = plan.fps, 0, {}
    for i, scene in enumerate(plan.scenes):
        segs = frame_segments(scene.regions, fps, cfg)
        tail = round(plan.tail_s * fps) if i == len(plan.scenes) - 1 else 0
        cuts, t = [], 0
        for a, b in segs:
            cuts.append(round(t / fps, 4))
            t += b - a
        rows[scene.id] = SceneCut(
            start=round(done / fps, 4),
            dur=round((t + tail) / fps, 4),
            frames=t + tail,
            segments=[(a / fps, b / fps) for a, b in segs],
            cuts=cuts,
            tail=tail,
        )
        done += t + tail
    return Edl(total=round(done / fps, 4), fps=fps, source=plan.source, scenes=rows)


def cut_voice(voice: Audio, scene: SceneCut, fps: int) -> Audio:
    """The scene's voice, sample-exact to its frames, with a short fade at every cut."""
    per_frame, n = SAMPLE_RATE // fps, round(FADE_S * SAMPLE_RATE)
    ramp = np.linspace(0, 1, n, dtype=np.float32)
    parts = []
    for a, b in scene.segments:
        i, j = round(a * fps) * per_frame, round(b * fps) * per_frame
        part = np.zeros(j - i, np.float32)
        have = voice[i:j]
        part[: len(have)] = have
        part[:n] *= ramp
        part[-n:] *= ramp[::-1]
        parts.append(part)
    parts.append(np.zeros(scene.tail * per_frame, np.float32))
    return np.concatenate(parts)


def to_film(media: Media) -> str:
    """The filter from the camera's picture to the film's: 9:16, normal BT.709 colour, otherwise untouched."""
    fit = f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase:flags=lanczos,crop={WIDTH}:{HEIGHT}"
    sdr = (
        f"scale=in_color_matrix=bt2020,format=gbrp10le,lut3d={HDR_TABLE}:interp=tetrahedral,"
        "setparams=color_primaries=bt709:color_trc=bt709,"
    )
    done = "scale=out_color_matrix=bt709:out_range=tv,setsar=1,format=yuv420p"
    return f"{fit},{sdr if media.hdr else ''}{done}"


def run_with_table(media: Media, cmd: Sequence[str]) -> None:
    """Run a command that uses `to_film`. ffmpeg finds the HDR table by name in the folder it works in: a full
    path inside a filter breaks on Windows. So for HDR every path in the command must be absolute."""
    if not media.hdr:
        run(cmd)
        return
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / HDR_TABLE).write_text(hdr.cube(media.transfer), encoding="ascii")
        run(cmd, cwd=Path(d))


def clip_command(media: Media, scene: SceneCut, fps: int, out: Path) -> list[str]:
    """One ffmpeg call per scene: its segments back to back, as the film needs them."""
    inputs, chain = [], ""
    for i, (a, b) in enumerate(scene.segments):
        span = ["-ss", f"{max(a - 0.0005, 0):.4f}", "-t", f"{b - a + 0.2:.4f}"]
        inputs += [*fast_decode(), *span, "-i", str(media.path)]
        frames = round((b - a) * fps)
        chain += f"[{i}:v:0]fps={fps},trim=end_frame={frames},setpts=PTS-STARTPTS[c{i}];"
    joined = "".join(f"[c{i}]" for i in range(len(scene.segments)))
    # fps again: ffmpeg before 7.1 forgets it at setpts, and the held frames would then last no time
    hold = f",fps={fps},tpad=stop_mode=clone:stop={scene.tail}" if scene.tail else ""
    chain += f"{joined}concat=n={len(scene.segments)}:v=1:a=0{hold},{to_film(media)}[v]"
    return [
        "ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", chain, "-map", "[v]", "-c:v", "libx264",
        "-preset", "veryfast", "-crf", "12", "-g", str(fps // 2), *BT709, "-r", str(fps), str(out),
    ]  # fmt: skip


def write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def write_timing(project: Path, plan: CutPlan, cut: Edl, cfg: PauseConfig = DEFAULTS) -> None:
    """edl.json, schedule.json, audio_meta.json (what tools.captions reads), lines.json and words.txt."""
    voices, lines, sheet = [], [], []
    for scene in plan.scenes:
        row = cut.scenes[scene.id]
        words = scene_words(scene, frame_segments(scene.regions, plan.fps, cfg), plan.fps)
        voices.append(
            {
                "id": scene.id,
                "path": f"assets/voice/{scene.id}.wav",
                "duration_s": row.dur,
                "words": [{"id": f"w{i}", **w.model_dump()} for i, w in enumerate(words)],
            }
        )
        lines.append({"id": scene.id, "text": " ".join(w.text for w in words)})
        said = " ".join(f"{w.text}@{w.start:.2f}" for w in words)
        sheet.append(f"{scene.id} (video start {row.start}, dur {row.dur}, jump cuts {row.cuts[1:]}): {said}")
    write_json(project / "edl.json", cut.model_dump())
    write_json(project / "schedule.json", {k: v.start for k, v in cut.scenes.items()})
    write_json(project / "audio_meta.json", {"tts_provider": "recording", "voices": voices})
    write_json(project / "lines.json", lines)
    (project / "words.txt").write_text("\n".join(sheet) + "\n", encoding="utf-8")


def render(
    project: Path,
    plan: CutPlan,
    media: Media,
    voice: Audio,
    only: Sequence[str] = (),
    jobs: int = 3,
    picture: bool = True,
    say: Callable[[str], None] = print,
) -> Edl:
    """Write the timing, the voices and (for `only`, or every scene) the ungraded clips in src/plain/.

    A clip whose cut did not change is left alone.
    """
    cut = edl(plan)
    write_timing(project, plan, cut)
    pieces = {s.id: cut_voice(voice, cut.scenes[s.id], plan.fps) for s in plan.scenes}
    for scene_id, x in pieces.items():
        write_wav(project / "assets/voice" / f"{scene_id}.wav", x)
    write_wav(project / "assets/voice/stem.wav", np.concatenate(list(pieces.values())))
    if not picture:
        return cut
    if media.hdr:  # see run_with_table
        project, media = project.resolve(), media.model_copy(update={"path": media.path.resolve()})
    clips = project / "src/plain"
    clips.mkdir(parents=True, exist_ok=True)

    def one(scene: Scene) -> str:
        out, mark = clips / f"{scene.id}.mp4", clips / f"{scene.id}.key"
        cmd = clip_command(media, cut.scenes[scene.id], plan.fps, out)
        made = cache.key(cmd, cache.stamp(media.path), *([cache.code(hdr)] if media.hdr else []))
        if cache.fresh(mark, made, [out]):
            return f"{scene.id}: unchanged"
        run_with_table(media, cmd)
        cache.remember(mark, made)
        return f"{scene.id}: cut"

    todo = [s for s in plan.scenes if not only or s.id in only]
    with ThreadPoolExecutor(jobs) as pool:
        for line in pool.map(one, todo):
            say(line)
    return cut
