"""HDR recordings (an iPhone films HDR unless it is switched off) to normal video. Pure (numpy).

The conversion is baked into a .cube file: every ffmpeg can apply one, while its own HDR filters (zscale,
libplacebo) are missing from the build most Macs have.

The brightness is the one Apple's own converter gives, so a face looks as it does when the phone shares the
clip as normal video. The greys were measured on 2026-12-22 with macOS `avconvert` on a chart; on seven real
iPhone clips the result is on average 3 levels of 255 away from Apple's. The textbook mapping (white at
203 nits, ITU-R BT.2408) burned the same faces: phones expose HDR brighter than studios do.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

F64 = npt.NDArray[np.float64]
SCREEN_GAMMA = 2.2
TO_BT709 = np.array(
    [[1.660491, -0.587641, -0.072850], [-0.124550, 1.132900, -0.008349], [-0.018151, -0.100579, 1.118730]]
)
# what a grey at 0, 1/32, 2/32 ... 1 of the HDR signal becomes in normal video, 0-255
GREYS = {
    "arib-std-b67": [0, 2, 10, 18, 26, 33, 40, 47, 53, 59, 65, 70, 76, 81, 87, 91, 96, 101, 107, 113, 120,
                     127, 136, 144, 153, 162, 173, 185, 197, 210, 224, 238, 252],
    "smpte2084": [0, 4, 9, 15, 20, 27, 35, 44, 54, 65, 76, 89, 104, 120, 139, 160, 183, 203, 221, 233, 243,
                  247, 251, *[252] * 10],
}  # fmt: skip


def hlg_light(signal: F64) -> F64:
    """Hybrid log-gamma (iPhone) to linear light, ITU-R BT.2100."""
    a, b, c = 0.17883277, 0.28466892, 0.55991073
    out: F64 = np.where(signal <= 0.5, signal**2 / 3, (np.exp((signal - c) / a) + b) / 12)
    return out


def pq_light(signal: F64) -> F64:
    """Perceptual quantizer (HDR10, some Android phones) to linear light, SMPTE ST 2084."""
    p = signal ** (1 / 78.84375)
    out: F64 = (np.maximum(p - 0.8359375, 0) / (18.8515625 - 18.6875 * p)) ** (1 / 0.1593017578125)
    return out


def to_sdr(signal: F64, transfer: str) -> F64:
    """BT.2020 HDR colours 0-1 (… x 3) → BT.709 colours 0-1. One gain for the three channels: hues stay."""
    light = (hlg_light if transfer == "arib-std-b67" else pq_light)(signal)
    share = light / np.maximum(light.max(-1, keepdims=True), 1e-9)
    greys = np.array(GREYS[transfer]) / 255
    grey = np.interp(signal.max(-1, keepdims=True), np.linspace(0, 1, len(greys)), greys)
    out: F64 = np.clip(share * grey**SCREEN_GAMMA @ TO_BT709.T, 0, 1) ** (1 / SCREEN_GAMMA)
    return out


def cube(transfer: str, size: int = 33) -> str:
    """The conversion as a .cube file (red changes fastest)."""
    axis = np.linspace(0, 1, size)
    b, g, r = np.meshgrid(axis, axis, axis, indexing="ij")
    table = to_sdr(np.stack([r, g, b], -1).reshape(-1, 3), transfer)
    return f"LUT_3D_SIZE {size}\n" + "".join(f"{x:.6f} {y:.6f} {z:.6f}\n" for x, y, z in table)
