"""Small Swift programs that reach macOS features Python can't. Compiled once, kept beside the models."""

from __future__ import annotations

import hashlib
import platform
import shutil
from pathlib import Path

from tools.footage.media import MediaError, run
from tools.footage.weights import models_dir

SOURCES = Path(__file__).parent / "native"


def available(macos: int = 12) -> bool:
    """A Mac with the command line tools and at least this version of macOS."""
    if platform.system() != "Darwin" or shutil.which("swiftc") is None:
        return False
    return int(platform.mac_ver()[0].split(".")[0] or 0) >= macos


def program(name: str) -> Path:
    """The compiled tool, rebuilt when its source changes."""
    if not available():
        raise MediaError(f"{name} needs a Mac with the command line tools (xcode-select --install)")
    source = SOURCES / f"{name}.swift"
    stamp = hashlib.sha256(source.read_bytes()).hexdigest()[:12]
    path = models_dir() / "bin" / f"{name}-{stamp}"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        run(["swiftc", "-O", str(source), "-o", str(path)])
    return path
