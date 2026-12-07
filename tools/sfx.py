"""Sound-effects bed for an episode, from a cue sheet, placed by measured peak.

Sounds come from earshot's bank (Leonxlnx/earshot @ 4ac3d2a, MIT): 252 effects synthesized in code,
no samples, no models, no network, no licence questions. earshot lives in its own venv
(`make sfx-env`, path in config.yaml → sfx.earshot_bin) because its full install pulls torch.

Cue sheet `videos/EP/sfx_cues.json`:
  {"cues": [{"scene": "s02", "at": 0.05, "sound": "pro_impact/short", "role": "hero",
             "gain": 0.3, "note": "'Nunca' lands in the blank"}]}
`at` is scene-local seconds (same clock as the word timestamps), so a retimed schedule retimes every cue.

Placement rule (video-director, references/sound.md §4): start = cue_time - peak_offset_in_file.
Lint rules from the same chapter: accent, don't narrate; never the same sound twice in a row;
hero 0.25-0.35, support 0.08-0.2; at most one riser and ~5 impacts per film; at most two cues per beat.

Usage:
  python -m tools.sfx --project videos/EP --total 161.08 [--check]
Writes videos/EP/assets/sfx/bed.wav (mono, 48 kHz, whole episode) and videos/EP/sfx_log.json.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Literal

import numpy as np
import numpy.typing as npt
import yaml
from pydantic import BaseModel, Field

from tools.envpaths import earshot_bin

SR = 48_000
FADE_S = 0.025  # fade the head of any hit that gets trimmed (an abrupt start clicks in AAC)
MIN_GAP_S = 0.15  # closer than this, two cues read as one beat
GAIN_RANGE = {"hero": (0.25, 0.35), "support": (0.08, 0.2)}
MAX_RISERS = 1
MAX_IMPACTS = 5
IMPACT_FAMILIES = ("impact/", "pro_impact/", "cut_hit/", "sub_drop/", "pro_sub_drop/")
RISER_FAMILIES = ("riser/", "pro_riser/")

Audio = npt.NDArray[np.float32]


class Cue(BaseModel):
    scene: str
    at: float = Field(ge=0)
    sound: str
    role: Literal["hero", "support"] = "support"
    gain: float = Field(gt=0, le=1)
    pitch: str | None = None
    note: str = ""


class CueSheet(BaseModel):
    cues: list[Cue]


class Placed(BaseModel):
    t: float
    sound: str
    gain: float
    pitch: str | None
    role: str
    note: str


def resolve(sheet: CueSheet, schedule: dict[str, float]) -> list[Placed]:
    """Scene-local cue times → episode seconds, sorted."""
    missing = sorted({c.scene for c in sheet.cues} - schedule.keys())
    if missing:
        raise ValueError(f"cues reference scenes not in schedule.json: {missing}")
    placed = [
        Placed(
            t=round(schedule[c.scene] + c.at, 3),
            sound=c.sound,
            gain=c.gain,
            pitch=c.pitch,
            role=c.role,
            note=c.note,
        )
        for c in sheet.cues
    ]
    return sorted(placed, key=lambda p: p.t)


def lint(placed: list[Placed]) -> list[str]:
    """Problems with the cue sheet as a whole. Empty list = clean."""
    errs: list[str] = []
    for p in placed:
        lo, hi = GAIN_RANGE[p.role]
        if not lo <= p.gain <= hi:
            errs.append(f"{p.t:.2f} s {p.sound}: {p.role} gain {p.gain} outside {lo}-{hi}")
    for a, b in zip(placed, placed[1:], strict=False):
        if a.sound == b.sound:
            errs.append(f"{b.t:.2f} s {b.sound}: same sound twice in a row (alternate two)")
        if b.t - a.t < MIN_GAP_S:
            errs.append(f"{b.t:.2f} s: two cues {b.t - a.t:.2f} s apart (one beat, one sound)")
    risers = [p for p in placed if p.sound.startswith(RISER_FAMILIES)]
    impacts = [p for p in placed if p.sound.startswith(IMPACT_FAMILIES)]
    if len(risers) > MAX_RISERS:
        errs.append(f"{len(risers)} risers (max {MAX_RISERS})")
    if len(impacts) > MAX_IMPACTS:
        errs.append(f"{len(impacts)} impacts (max {MAX_IMPACTS}): they stop meaning anything")
    return errs


def place(bed: Audio, clip: Audio, t: float, peak_s: float, gain: float, sr: int = SR) -> None:
    """Add `clip` into `bed` so its loudest moment lands on `t` (in place)."""
    start = round((t - peak_s) * sr)
    head = max(0, -start)
    seg = clip[head:].astype(np.float32) * np.float32(gain)
    if head and len(seg):
        n = min(len(seg), round(FADE_S * sr))
        seg[:n] *= np.linspace(0.0, 1.0, n, dtype=np.float32)
    start = max(0, start)
    end = min(len(bed), start + len(seg))
    if end > start:
        bed[start:end] += seg[: end - start]


def _cache_key(sound: str, pitch: str | None) -> str:
    return hashlib.sha256(f"{sound}|{pitch}".encode()).hexdigest()[:16]


def render_sound(earshot: Path, sound: str, pitch: str | None, cache: Path) -> tuple[Path, float]:
    """Render one bank sound (cached). Returns (wav, peak offset in seconds)."""
    key = _cache_key(sound, pitch)
    wav, meta = cache / f"{key}.wav", cache / f"{key}.json"
    if not (wav.exists() and meta.exists()):
        cmd = [str(earshot), "sfx", "render", sound, "-o", str(wav), "--sr", str(SR), "--json"]
        cmd += ["--pitch", pitch] if pitch else []
        proc = subprocess.run(cmd, capture_output=True, text=True, cwd=cache)
        if proc.returncode != 0:
            raise RuntimeError(
                f"earshot sfx render {sound}: {proc.stderr.strip()[-400:]} (see `earshot sfx list`)"
            )
        meta.write_text(proc.stdout)
    peak = float(json.loads(meta.read_text())["meta"]["peak_s"])
    return wav, peak


def read_mono(path: Path) -> Audio:
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
        capture_output=True,
        check=True,
    ).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def write_wav(bed: Audio, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-"]
        + ["-c:a", "pcm_s24le", str(path)],
        input=bed.astype(np.float32).tobytes(),
        check=True,
    )


def build_bed(placed: list[Placed], total: float, earshot: Path, cache: Path) -> Audio:
    cache.mkdir(parents=True, exist_ok=True)
    bed = np.zeros(round(total * SR), dtype=np.float32)
    for p in placed:
        wav, peak = render_sound(earshot, p.sound, p.pitch, cache)
        place(bed, read_mono(wav), p.t, peak, p.gain)
    return bed


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", type=Path, required=True)
    ap.add_argument("--total", type=float, required=True)
    ap.add_argument("--check", action="store_true", help="lint the cue sheet only")
    a = ap.parse_args(argv)
    cfg = yaml.safe_load(Path("config.yaml").read_text())["sfx"]
    sheet = CueSheet.model_validate_json((a.project / "sfx_cues.json").read_text())
    schedule = {k: float(v) for k, v in json.loads((a.project / "schedule.json").read_text()).items()}
    placed = resolve(sheet, schedule)
    errs = lint(placed)
    for e in errs:
        print(f"LINT {e}")
    if errs or a.check:
        return 1 if errs else 0
    bed = build_bed(placed, a.total, earshot_bin(cfg["earshot_bin"]), Path(cfg["cache_dir"]).resolve())
    peak = float(np.max(np.abs(bed))) if len(bed) else 0.0
    if peak > 1.0:
        print(f"WARN bed peaks at {peak:.2f} (> 0 dBFS): lower the overlapping cues")
    write_wav(bed, a.project / "assets" / "sfx" / "bed.wav")
    (a.project / "sfx_log.json").write_text(json.dumps([p.model_dump() for p in placed], indent=1))
    peak_db = 20 * np.log10(max(peak, 1e-9))
    print(f"{len(placed)} cues → {a.project}/assets/sfx/bed.wav (peak {peak_db:.1f} dBFS)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
