"""Cut a person out of a real background so their hair survives. Pure: numpy and OpenCV, no model.

A person mask is good at bodies and poor at curls: bright background stays trapped between strands and
glows as a halo over a dark scene. Near the outline every pixel is a mix of two colours that can be
read from the picture itself: the background just outside, and the hair just inside. How far the pixel
sits between them is how much of it is person, and the same two colours say what to subtract.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
import numpy.typing as npt
from pydantic import BaseModel

F32 = npt.NDArray[np.float32]
U8 = npt.NDArray[np.uint8]
LUMA = np.array([0.114, 0.587, 0.299], np.float32)  # BGR


class CutoutConfig(BaseModel, frozen=True):
    """Distances in pixels of a 1080-wide frame."""

    scale: int = 4  # local colours are smooth, so they are measured on a small copy
    background_px: int = 60
    background_far_px: int = 220  # when nothing close is background
    hair_px: int = 66
    subject_px: int = 30
    rim_px: int = 14  # how far outside the mask loose strands are looked for
    dark: float = 80.0  # hair is darker than this
    contrast: tuple[float, float] = (70.0, 130.0)  # background and hair must differ this much for the key
    busy: tuple[float, float] = (16.0, 34.0)  # spread of the background's brightness: leaves are not a key
    see: tuple[float, float] = (0.08, 0.70)  # share of background seen through a pixel: hair … hole
    sheen: float = 1.1  # how much lighter than the hair behind it a strand at the edge may stay
    unlit: float = 0.6  # hair at the edge glows with the old background: how much of its light is left


DEFAULTS = CutoutConfig()


@dataclass(frozen=True)
class Cutout:
    alpha: F32
    colour: U8  # BGR, with the background taken out of the edges


def _ramp(x: F32, a: float, b: float) -> F32:
    t = np.clip((x - a) / (b - a), 0, 1)
    return np.asarray(t * t * (3 - 2 * t), np.float32)


def _box(x: F32, r: int) -> F32:
    k = 2 * max(1, r) + 1
    return np.asarray(cv2.blur(x, (k, k), borderType=cv2.BORDER_REPLICATE), np.float32)


def _local(x: F32, weight: F32, r: int) -> tuple[F32, F32]:
    """Mean of `x` over the weighted pixels nearby, and how many of those there are (0-1)."""
    n = _box(weight, r)
    return _box(x * weight[..., None], r) / np.maximum(n, 1e-4)[..., None], n


def _enlarge(x: U8, w: int, h: int) -> U8:
    return np.asarray(cv2.resize(x, (w, h), interpolation=cv2.INTER_NEAREST), np.uint8)


def _sample(maps: F32, at: npt.NDArray[np.intp], width: int, scale: int) -> F32:
    """Values of the small maps at some pixels of the full frame (one row per pixel)."""
    columns = 4096  # OpenCV wants a picture-shaped list
    full = np.concatenate([at, np.repeat(at[-1:], -len(at) % columns)])
    y, x = np.divmod(full, width)
    where = [np.asarray((v + 0.5) / scale - 0.5, np.float32).reshape(-1, columns) for v in (x, y)]
    parts = [
        cv2.remap(maps[..., i : i + 4], where[0], where[1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        for i in range(0, maps.shape[2], 4)
    ]
    return np.asarray(np.concatenate([p.reshape(len(full), -1) for p in parts], 1)[: len(at)], np.float32)


def _near_or_far(x: F32, weight: F32, near: int, far: int, enough: tuple[float, float]) -> tuple[F32, F32]:
    a, n = _local(x, weight, near)
    b, _ = _local(x, weight, far)
    k = _ramp(n, *enough)[..., None]
    return b * (1 - k) + a * k, n


def cut_out(frame: U8, mask: F32, cfg: CutoutConfig = DEFAULTS) -> Cutout:
    """`frame` BGR, `mask` 0-1 from any person segmenter. Only pixels near the outline are touched."""
    h, w = mask.shape
    s = cfg.scale
    small = (w // s, h // s)
    g = np.asarray(cv2.resize(frame, small, interpolation=cv2.INTER_AREA), np.float32)
    m = np.asarray(cv2.resize(mask, small, interpolation=cv2.INTER_AREA), np.float32)
    luma = g @ LUMA

    outside = np.asarray(m < 0.02, np.float32)
    back, near_back = _near_or_far(
        g, outside, cfg.background_px // s, cfg.background_far_px // s, (0.01, 0.06)
    )
    tone, _ = _local(np.dstack([luma, luma * luma]), outside, cfg.background_px // s)
    spread = np.sqrt(np.maximum(tone[..., 1] - tone[..., 0] ** 2, 0))

    inside = np.asarray(cv2.erode(np.asarray(m > 0.98, np.float32), np.ones((7, 7), np.float32)), np.float32)
    hair, near_hair = _local(g, inside * (1 - _ramp(luma, cfg.dark * 0.35, cfg.dark)), cfg.hair_px // s)
    body, _ = _near_or_far(g, inside, cfg.subject_px // s, 3 * cfg.subject_px // s, (0.02, 0.10))

    gap = np.asarray(np.sqrt(((back - hair) ** 2).sum(2)), np.float32)
    keyed = (
        _ramp(near_back, 0.01, 0.05)
        * _ramp(near_hair, 0.05, 0.2)
        * _ramp(gap, *cfg.contrast)
        * (1 - _ramp(np.asarray(np.abs(body - hair).sum(2), np.float32), 60, 140))
        * (1 - _ramp(np.asarray(spread, np.float32), *cfg.busy))
        * _ramp(np.asarray(back @ LUMA - hair @ LUMA, np.float32), 30, 60)
    )
    rim = _box(np.asarray(m > 0.02, np.float32), cfg.rim_px // s)
    deep = np.asarray(cv2.erode(np.asarray(m > 0.98, np.float32), np.ones((3, 3), np.float32)), np.float32)
    active = np.asarray(((rim > 0.01) & (deep < 0.5)) | ((keyed > 0.02) & (m > 0.02)), np.uint8)
    active = np.asarray(cv2.dilate(active, np.ones((3, 3), np.uint8)), np.uint8)
    # away from hair only half-transparent pixels and their neighbours change
    keyed_here = np.asarray(
        cv2.dilate(np.asarray(keyed > 0.005, np.uint8), np.ones((3, 3), np.uint8)), np.uint8
    )
    half = np.asarray((mask > 0.001) & (mask < 0.999), np.uint8)
    half = np.asarray(cv2.dilate(half, np.ones((5, 5), np.uint8)), np.uint8)
    hairy, near = (_enlarge(x, w, h) for x in (keyed_here, active))
    at = np.flatnonzero((half | hairy) & near)
    out_alpha, out_colour = np.asarray(mask, np.float32).copy(), frame.copy()
    if len(at):
        calm = np.asarray(cv2.blur(frame, (3, 3)), np.uint8)  # sensor noise would punch dots in the hair
        alpha, colour = _solve(
            np.asarray(frame.reshape(-1, 3)[at], np.float32),
            np.asarray(calm.reshape(-1, 3)[at], np.float32),
            np.asarray(mask.reshape(-1)[at], np.float32),
            _sample(np.dstack([back, hair, body, keyed, rim]), at, w, s),
            cfg,
        )
        out_alpha.reshape(-1)[at] = alpha
        out_colour.reshape(-1, 3)[at] = np.asarray(colour + 0.5, np.uint8)
    return Cutout(out_alpha, out_colour)


def _solve(px: F32, calm: F32, a: F32, maps: F32, cfg: CutoutConfig) -> tuple[F32, F32]:
    """The mix for a list of pixels. `calm` = without noise, `maps` = background, hair, body, keyed, rim."""
    back, hair, body, keyed, rim = maps[:, :3], maps[:, 3:6], maps[:, 6:9], maps[:, 9], maps[:, 10]
    d = back - hair
    share = ((calm - hair) * d).sum(1) / np.maximum((d * d).sum(1), 1)
    off_line = np.abs(calm - (hair + share[:, None] * d)).sum(1)
    key = keyed * (
        1 - _ramp(np.asarray(off_line, np.float32), 50, 110)
    )  # skin and ears are no mix of the two
    see = _ramp(np.asarray(share, np.float32), *cfg.see)
    alpha = np.clip(a * (1 - key) + key * (1 - see) * np.maximum(_ramp(rim, 0.02, 0.35), a), 0, 1)

    unmixed = (px - (1 - alpha)[:, None] * back) / np.maximum(alpha, 0.3)[:, None]
    sure = _ramp(np.asarray(alpha, np.float32), 0.25, 0.9)[:, None]
    edge = body * (1 - sure) + unmixed * sure
    # hair keeps its own hue; only how light each strand is comes from the picture
    light = np.clip((unmixed @ LUMA) / np.maximum(hair @ LUMA, 6), 0.35, cfg.sheen)[:, None]
    clean = edge * (1 - key[:, None]) + hair * light * cfg.unlit * key[:, None]
    soft = np.maximum(
        _ramp(np.asarray(1 - alpha, np.float32), 0, 0.06),
        key * _ramp(np.asarray(share, np.float32), 0.0, 0.12),
    )
    return np.asarray(alpha, np.float32), np.asarray(
        np.clip(px * (1 - soft[:, None]) + clean * soft[:, None], 0, 255), np.float32
    )


def over(cut: Cutout, background: tuple[float, float, float]) -> U8:
    """The cut-out on a flat colour (BGR), to look at."""
    a = cut.alpha[..., None]
    return np.asarray(np.clip(cut.colour * a + np.array(background, np.float32) * (1 - a), 0, 255), np.uint8)
