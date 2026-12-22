"""Where the face, eyes and mouth are in every frame, and the colour of the skin.

Used to frame the person, to keep words and drawings off their eyes and mouth, and to anchor the grade.
Positions are pixels of the 1080x1920 plate.
"""

from __future__ import annotations

import importlib
import platform
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path
from typing import Any, Protocol

import numpy as np
import numpy.typing as npt
from pydantic import BaseModel

from tools.footage.media import MediaError, quiet

F64 = npt.NDArray[np.float64]
U8 = npt.NDArray[np.uint8]
WIDTH, HEIGHT = 1080, 1920
LOOK_W, LOOK_H = 540, 960  # the size the detector sees
SKIN = (50, 280, 151, 205, 425)  # cheeks and forehead: no beard, no glasses
MOUTH = (61, 291, 0, 17)
EYES = (468, 473)  # iris centres


class FaceFrame(BaseModel):
    face: tuple[float, float, float, float]  # centre x, centre y, width, height (chin to forehead)
    eyes: tuple[float, float]  # between the eyes
    mouth: tuple[float, float, float, float]  # centre x, centre y, width, height
    skin: tuple[float, float, float]  # RGB 0-255


class FaceFinder(Protocol):
    def find(self, frame: U8, at_ms: int) -> FaceFrame | None:
        """`frame` is RGB, LOOK_W x LOOK_H. Frames of one clip come in order."""
        ...


def mediapipe() -> tuple[Any, Any, Any]:
    """MediaPipe and the two parts of it we use. It takes seconds to load, so only when it is needed."""
    if platform.system() == "Darwin" and int(platform.mac_ver()[0].split(".")[0] or 0) < 15:
        raise MediaError("faces need macOS 15 or newer: MediaPipe does not load on this Mac")
    try:
        names = ("mediapipe", "mediapipe.tasks.python", "mediapipe.tasks.python.vision")
        whole, python, vision = (importlib.import_module(n) for n in names)
    except ImportError as e:
        raise MediaError(
            "faces need MediaPipe: python tools/setup.py --camara (there is none for Intel Macs)"
        ) from e
    return whole, python, vision


class MediaPipeFace:
    """MediaPipe Face Landmarker: 478 points, 16 ms a frame on an M1, every OS."""

    def __init__(self, model: Path) -> None:
        self._mp, python, vision = mediapipe()
        options: Any = vision.FaceLandmarkerOptions(
            base_options=python.BaseOptions(model_asset_path=str(model)),
            running_mode=vision.RunningMode.VIDEO,
            num_faces=1,
            min_face_detection_confidence=0.4,
        )
        with quiet():
            self._finder: Any = vision.FaceLandmarker.create_from_options(options)

    def find(self, frame: U8, at_ms: int) -> FaceFrame | None:
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=np.ascontiguousarray(frame))
        found = self._finder.detect_for_video(image, at_ms).face_landmarks
        if not found:
            return None
        return read_landmarks(np.array([(p.x, p.y) for p in found[0]], np.float64), frame)


def _box(p: F64) -> tuple[float, float, float, float]:
    (x0, y0), (x1, y1) = p.min(0), p.max(0)
    return float((x0 + x1) / 2), float((y0 + y1) / 2), float(x1 - x0), float(y1 - y0)


def read_landmarks(points: F64, frame: U8) -> FaceFrame:
    """`points`: 478 x 2, as shares of the frame."""
    px = points * (WIDTH, HEIGHT)
    h, w = frame.shape[:2]
    r = max(2, int(np.ptp(points[:, 0]) * w * 0.05))
    patches = []
    for i in SKIN:
        x, y = int(points[i, 0] * w), int(points[i, 1] * h)
        patch = frame[max(0, y - r) : y + r, max(0, x - r) : x + r].reshape(-1, 3)
        if len(patch):
            patches.append(np.median(patch, 0))
    skin = np.median(np.array(patches), 0) if patches else np.zeros(3)
    eyes = px[list(EYES)].mean(0)
    return FaceFrame(
        face=_box(px[:468]),
        eyes=(float(eyes[0]), float(eyes[1])),
        mouth=_box(px[list(MOUTH)]),
        skin=(float(skin[0]), float(skin[1]), float(skin[2])),
    )


def follow(
    finder: FaceFinder, frames: Iterable[U8], fps: int, first_ms: int = 0
) -> Iterator[FaceFrame | None]:
    for i, frame in enumerate(frames):
        yield finder.find(frame, first_ms + round(i * 1000 / fps))


def fill(values: Sequence[Sequence[float] | None], fallback: Sequence[float]) -> F64:
    """One row per frame: frames without a face take the values between their neighbours."""
    known = [i for i, v in enumerate(values) if v is not None]
    if not known:
        return np.tile(np.asarray(fallback, np.float64), (len(values), 1))
    rows = np.array([values[i] for i in known], np.float64)
    at = np.arange(len(values))
    return np.stack([np.interp(at, known, rows[:, k]) for k in range(rows.shape[1])], 1)


def smooth(x: F64, sigma: float, cuts: Sequence[int] = ()) -> F64:
    """Gaussian over time, never across a jump cut."""
    if sigma <= 0 or not len(x):
        return x
    reach = int(3 * sigma) + 1
    kernel = np.exp(-0.5 * (np.arange(-reach, reach + 1) / sigma) ** 2)
    kernel /= kernel.sum()
    edges = sorted({0, len(x), *(c for c in cuts if 0 < c < len(x))})
    out = np.empty_like(x)
    for a, b in zip(edges, edges[1:], strict=False):
        for k in range(x.shape[1]):
            out[a:b, k] = np.convolve(np.pad(x[a:b, k], reach, "edge"), kernel, "valid")
    return out
