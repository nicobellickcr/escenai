"""Person masks for a clip, frame by frame: Apple's Vision on a Mac, MediaPipe everywhere else."""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Protocol

import cv2
import numpy as np

from tools.footage import native_mac
from tools.footage.cutout import F32
from tools.footage.face import mediapipe
from tools.footage.media import MediaError, frames
from tools.footage.weights import fetch


class Masker(Protocol):
    def masks(self, clip: Path, width: int, height: int) -> Iterator[F32]:
        """One mask 0-1 per frame of the clip."""
        ...


class VisionMasks:
    def masks(self, clip: Path, width: int, height: int) -> Iterator[F32]:
        cmd = [str(native_mac.program("person")), str(clip), str(width), str(height)]
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
            assert p.stdout is not None and p.stderr is not None
            while len(raw := p.stdout.read(width * height)) == width * height:
                m = np.frombuffer(raw, np.uint8).reshape(height, width).astype(np.float32)
                yield np.asarray(np.clip((m - 8) / 240, 0, 1), np.float32)
            if p.wait():
                raise MediaError(f"person masks failed: {p.stderr.read().decode()[-300:]}")


class MediaPipeMasks:
    """Softer and slower than Vision (about 0.8 s a frame on an M1 processor), but it runs anywhere."""

    def __init__(self) -> None:
        self._mp, python, vision = mediapipe()
        self._segmenter: Any = vision.ImageSegmenter.create_from_options(
            vision.ImageSegmenterOptions(
                base_options=python.BaseOptions(model_asset_path=str(fetch("person"))),
                output_confidence_masks=True,
                output_category_mask=False,
            )
        )

    def masks(self, clip: Path, width: int, height: int) -> Iterator[F32]:
        for frame in frames(clip, width // 2, height // 2, "rgb24"):
            image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=np.ascontiguousarray(frame))
            back = np.squeeze(self._segmenter.segment(image).confidence_masks[0].numpy_view())
            m = cv2.resize(1 - np.asarray(back, np.float32), (width, height), interpolation=cv2.INTER_CUBIC)
            yield np.asarray(np.clip((m - 0.15) / 0.7, 0, 1), np.float32)


def masker() -> Masker:
    return VisionMasks() if native_mac.available() else MediaPipeMasks()
