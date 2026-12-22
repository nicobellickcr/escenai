"""Hand-held shake of the background and the outline of the head, from small grey frames and masks. Pure.

Things drawn behind the person look glued to the screen unless they move with the camera.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from tools.footage.face import F64, HEIGHT, WIDTH, smooth

SMALL_W, SMALL_H = 180, 320
SCALE = WIDTH / SMALL_W
MAX_STEP = 14  # pixels of the small frame: a bigger jump is a cut or a mistake
MAX_SHAKE = 60.0


def _peak(r: F64) -> tuple[float, float]:
    """Where the correlation is highest, to a fraction of a pixel, as a signed shift (y, x)."""
    h, w = r.shape
    y, x = (int(v) for v in np.unravel_index(int(r.argmax()), r.shape))

    def part(a: float, b: float, c: float) -> float:
        d = a - 2 * b + c
        return 0.0 if abs(d) < 1e-9 else 0.5 * (a - c) / d

    dy = y + part(r[(y - 1) % h, x], r[y, x], r[(y + 1) % h, x])
    dx = x + part(r[y, (x - 1) % w], r[y, x], r[y, (x + 1) % w])
    return dy - h if dy > h / 2 else dy, dx - w if dx > w / 2 else dx


def shake(grey: Sequence[F64], masks: Sequence[F64], cuts: Sequence[int] = ()) -> F64:
    """[dx, dy] per frame in plate pixels: the jitter of the background around its smooth path."""
    window = np.outer(np.hanning(SMALL_H), np.hanning(SMALL_W))
    steps = np.zeros((len(grey), 2))
    before = None
    for i, (g, m) in enumerate(zip(grey, masks, strict=True)):
        back = 1 - np.clip(m * 1.6, 0, 1)
        flat = (g - (g * back).sum() / max(back.sum(), 1)) * back * window
        now = np.fft.rfft2(flat)
        if before is not None and i not in cuts:
            c = now * np.conj(before)
            dy, dx = _peak(np.fft.irfft2(c / (np.abs(c) + 1e-3), s=(SMALL_H, SMALL_W)))
            if abs(dx) < MAX_STEP and abs(dy) < MAX_STEP:
                steps[i] = (dx * SCALE, dy * SCALE)
        before = now
    path = np.cumsum(steps, 0)
    out: F64 = np.clip(smooth(path, 0.7, cuts) - smooth(path, 14, cuts), -MAX_SHAKE, MAX_SHAKE)
    return out


def head(masks: Sequence[F64], cuts: Sequence[int] = ()) -> F64:
    """[centre x, top of the hair, left, right] per frame in plate pixels."""
    rows = np.zeros((len(masks), 4))
    for i, m in enumerate(masks):
        solid = m > 0.5
        lines = np.flatnonzero(solid.sum(1) > 6)
        columns = (
            np.flatnonzero(solid[lines[0] : lines[0] + 75].sum(0) > 8) if len(lines) else np.array([], int)
        )
        if len(columns):
            rows[i] = [columns.mean() * SCALE, lines[0] * SCALE, columns[0] * SCALE, columns[-1] * SCALE]
        elif i:
            rows[i] = rows[i - 1]
        else:
            rows[i] = [WIDTH / 2, HEIGHT * 0.2, WIDTH * 0.3, WIDTH * 0.7]
    return smooth(rows, 5, cuts)
