"""Model files the footage tools use: pinned revision, checksum, licence. Downloaded once, outside git.

Every entry was checked at its source: code and weights both allow commercial use.
"""

from __future__ import annotations

import hashlib
import os
import urllib.request
from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel

CHUNK = 1 << 20


class Weights(BaseModel, frozen=True):
    file: str
    url: str
    sha256: str
    megabytes: int
    licence: str


HF = "https://huggingface.co"
MP = "https://storage.googleapis.com/mediapipe-models"
STORE = {
    "speech": Weights(  # Cohere Transcribe 2.0 Nano: words with times, Spanish and 13 more languages
        file="cohere-transcribe-2.0-nano-Q8_0.gguf",
        url=f"{HF}/handy-computer/cohere-transcribe-2.0-nano-gguf/resolve/"
        "e964315c3683c5c767418452ccce0819f455ac11/cohere-transcribe-2.0-nano-Q8_0.gguf",
        sha256="2afb16bce03e75f2c25aefc3dbc0eaba8734a98a6ddb3bba50147d6b6fcbcd89",
        megabytes=528,
        licence="Apache-2.0",
    ),
    "face": Weights(  # MediaPipe Face Landmarker
        file="face_landmarker.task",
        url=f"{MP}/face_landmarker/face_landmarker/float16/1/face_landmarker.task",
        sha256="64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff",
        megabytes=4,
        licence="Apache-2.0",
    ),
    "person": Weights(  # MediaPipe multiclass selfie segmenter: person masks on computers without Vision
        file="selfie_multiclass_256x256.tflite",
        url=f"{MP}/image_segmenter/selfie_multiclass_256x256/float32/1/selfie_multiclass_256x256.tflite",
        sha256="c6748b1253a99067ef71f7e26ca71096cd449baefa8f101900ea23016507e0e0",
        megabytes=16,
        licence="Apache-2.0",
    ),
}


class WeightsError(RuntimeError):
    pass


def models_dir() -> Path:
    """FOOTAGE_MODELS, or a cache folder shared by every project on this computer."""
    return Path(os.environ.get("FOOTAGE_MODELS") or Path.home() / ".cache" / "footage-models")


def _download(url: str, to: Path) -> None:
    with urllib.request.urlopen(url, timeout=60) as src, to.open("wb") as out:
        while chunk := src.read(CHUNK):
            out.write(chunk)


def fetch(
    name: str,
    folder: Path | None = None,
    download: Callable[[str, Path], None] = _download,
    say: Callable[[str], None] = print,
    store: dict[str, Weights] = STORE,
) -> Path:
    """Path of a model file, downloading it the first time. A file with the wrong checksum never stays."""
    w = store[name]
    path = (folder or models_dir()) / w.file
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(path.suffix + ".part")
    say(f"downloading {w.file} ({w.megabytes} MB, {w.licence}), once")
    try:
        download(w.url, part)
    except OSError as e:
        part.unlink(missing_ok=True)
        raise WeightsError(f"could not download {w.url}: {e}") from e
    digest = hashlib.sha256()
    with part.open("rb") as f:
        while chunk := f.read(CHUNK):
            digest.update(chunk)
    if digest.hexdigest() != w.sha256:
        part.unlink()
        raise WeightsError(f"{w.file}: wrong checksum {digest.hexdigest()}, expected {w.sha256}. Try again.")
    part.rename(path)
    return path
