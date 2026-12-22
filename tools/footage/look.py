"""The grade: the person's own skin decides it. Pure (numpy).

Light changes from shot to shot, and one fixed filter makes the same face pink in one place and grey in the
next. So every shot is first corrected until the skin looks like that person's skin in even light, and only
then styled. The tone itself is theirs: nobody is made lighter or darker. The result is baked into a .cube
file, which ffmpeg applies the same way on every computer.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import numpy.typing as npt
from pydantic import BaseModel, Field

F64 = npt.NDArray[np.float64]
LUMA = np.array([0.2126, 0.7152, 0.0722])
GAMMA = 2.2
SKIN_LINE = 121.0  # hue of healthy skin on the vectorscope, the same for every skin tone (degrees)


class SkinTarget(BaseModel, frozen=True):
    """The skin we want on screen. `pull` 1 = exactly that colour, 0 = leave the shot as it was filmed.

    Without `rgb` it is measured in the recording itself (see `own_tone`).
    """

    rgb: str | None = None
    pull: float = 0.85
    exposure: tuple[float, float] = (0.75, 2.4)  # limits of the brightness correction (linear light)
    balance: tuple[float, float] = (0.64, 1.4)  # limits per channel


class Look(BaseModel, frozen=True):
    """A style, applied after the correction. Colours are hex."""

    contrast: float = 0.10
    saturation: float = 1.0
    cool: float = 0.0  # how far blues and greens lose their colour (dusk sky, trees, a green wall)
    cool_tint: tuple[float, float, float] = (1.0, 1.0, 1.0)  # what they turn into instead of grey
    unify: float = (
        0.0  # pull every skin-like hue towards the target's: a lamp on one cheek, the sky on the other
    )
    vivid: float = 1.0  # colours stronger than this (0-1) are held back
    shadow_colour: float = 0.45  # colour left in the darkest tones: lifted noise and dark cloth stay calm
    shadow: str = "#08080a"  # what black turns into
    shadow_mix: float = 0.3
    ramp: list[str] = Field(default_factory=list)  # dark to light: the picture redrawn in these colours
    ramp_mix: float = 0.0
    level: float = 1.0


class Correction(BaseModel, frozen=True):
    """What one shot needs so the skin lands on the target, in linear light."""

    gain: tuple[float, float, float] = (1.0, 1.0, 1.0)


def hex_rgb(text: str) -> F64:
    t = text.lstrip("#")
    return np.array([int(t[i : i + 2], 16) / 255 for i in (0, 2, 4)])


def ramp(x: F64, a: float, b: float) -> F64:
    t = np.clip((x - a) / (b - a), 0, 1)
    out: F64 = t * t * (3 - 2 * t)
    return out


def skin_angle(rgb: Sequence[float]) -> float:
    """Hue on the vectorscope in degrees. Healthy skin of any tone sits near 118-123."""
    r, g, b = (c / 255 for c in rgb)
    y = float(np.dot((r, g, b), LUMA))
    return float(np.degrees(np.arctan2((r - y) / 1.5748, (b - y) / 1.8556)) % 360)


def own_tone(skin: Sequence[float]) -> str:
    """A measured skin (RGB 0-255) without the colour cast of the light: as light and as strong as it was."""
    x = np.clip(np.asarray(skin, np.float64) / 255, 0, 1)
    tone = np.clip(_even_skin(x, 1.0, SKIN_LINE, reach=150.0), 0, 1)
    return "#" + "".join(f"{round(float(c) * 255):02x}" for c in tone)


def wanted(target: SkinTarget) -> F64:
    if target.rgb is None:
        raise ValueError("measure the skin first: SkinTarget(rgb=own_tone(...))")
    return hex_rgb(target.rgb)


def exposure(luma: float, target: SkinTarget) -> float:
    """Linear gain that brings a skin brightness (0-1, as displayed) to the target's."""
    want = float(wanted(target) @ LUMA)
    full = (want / max(luma, 0.02)) ** GAMMA
    return float(np.clip(full**target.pull, *target.exposure))


def solve(skin: Sequence[float], target: SkinTarget) -> Correction:
    """White balance from the measured skin (RGB 0-255). Brightness is left out: it can change per frame."""
    now = np.maximum(np.asarray(skin, np.float64) / 255, 0.02) ** GAMMA
    want = wanted(target) ** GAMMA
    g = (want / now) ** target.pull
    g = g * float(now @ LUMA) / float((now * g) @ LUMA)  # same brightness, other colour
    g = np.clip(g, *target.balance)
    return Correction(gain=(float(g[0]), float(g[1]), float(g[2])))


def _even_skin(x: F64, amount: float, angle: float, reach: float = 45.0) -> F64:
    """Turn hues near the skin's towards it, keeping how light and how strong each colour is."""
    y = x @ LUMA
    cr, cb = (x[..., 0] - y) / 1.5748, (x[..., 2] - y) / 1.8556
    off = (np.degrees(np.arctan2(cr, cb)) - angle + 180) % 360 - 180
    turn = np.radians(-off * amount * (1 - ramp(np.abs(off), reach * 0.5, reach)))
    r = y + 1.5748 * (cr * np.cos(turn) + cb * np.sin(turn))
    b = y + 1.8556 * (cb * np.cos(turn) - cr * np.sin(turn))
    return np.stack([r, (y - LUMA[0] * r - LUMA[2] * b) / LUMA[1], b], -1)


def _hold_back(x: F64, limit: float) -> F64:
    top = np.maximum(x.max(-1, keepdims=True), 1e-4)
    strong = (top - x.min(-1, keepdims=True)) / top
    calm = np.where(strong > limit, (limit + (strong - limit) * 0.35) / np.maximum(strong, 1e-4), 1.0)
    y = (x @ LUMA)[..., None]
    out: F64 = y + (x - y) * calm
    return out


def grade(rgb: F64, fix: Correction, look: Look, skin: str | None = None) -> F64:
    """Colours 0-1 (… x 3) → graded colours 0-1."""
    x = np.clip(rgb, 0, 1) ** GAMMA * np.array(fix.gain)
    x = np.maximum(x, 0) ** (1 / GAMMA)
    x = np.where(x > 0.8, 0.8 + 0.2 * (1 - np.exp(-(x - 0.8) / 0.2)), x)  # lamps roll off, they don't clip
    if look.unify:
        angle = skin_angle([float(c) for c in hex_rgb(skin) * 255]) if skin else SKIN_LINE
        x = np.maximum(_even_skin(x, look.unify, angle), 0)
    if look.vivid < 1:
        x = np.maximum(_hold_back(x, look.vivid), 0)
    y = (x @ LUMA)[..., None]
    if look.cool:
        r, g, b = x[..., 0:1], x[..., 1:2], x[..., 2:3]
        cold = look.cool * ramp(np.maximum(b, g) - r, -0.02, 0.08)
        x = y * (1 + (np.array(look.cool_tint) - 1) * cold) + (x - y) * (1 - cold)
    top = min(0.38, 0.8 * float(hex_rgb(skin) @ LUMA)) if skin else 0.38  # dark skin is not a shadow
    calm = look.shadow_colour + (1 - look.shadow_colour) * ramp(y, min(0.08, top / 2), top)
    x = y + (x - y) * look.saturation * calm
    if look.ramp and look.ramp_mix:
        stops = np.array([hex_rgb(c) for c in look.ramp])
        at = np.linspace(0, 1, len(stops))
        drawn = np.stack([np.interp(y[..., 0], at, stops[:, k]) for k in range(3)], -1)
        x = x * (1 - look.ramp_mix) + drawn * look.ramp_mix
    x = np.clip(x, 0, 1)
    x = np.clip(x + look.contrast * 4 * (x - 0.5) * x * (1 - x), 0, 1) * look.level
    black = hex_rgb(look.shadow)
    deep = (1 - ramp((x @ LUMA)[..., None], 0.0, 0.22)) * look.shadow_mix
    out: F64 = np.clip(x + deep * black * (1 - x), 0, 1)
    return out


def cube(fix: Correction, look: Look, size: int = 33, skin: str | None = None) -> str:
    """The grade as a .cube file (red changes fastest)."""
    axis = np.linspace(0, 1, size)
    b, g, r = np.meshgrid(axis, axis, axis, indexing="ij")
    table = grade(np.stack([r, g, b], -1).reshape(-1, 3), fix, look, skin)
    rows = "\n".join(f"{a:.6f} {c:.6f} {d:.6f}" for a, c, d in table)
    return f"LUT_3D_SIZE {size}\n{rows}\n"
