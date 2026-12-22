"""Skip work whose inputs did not change, so a second run only redoes the scenes that were edited."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType


def stamp(path: Path) -> list[str | int]:
    """What a file is right now, without reading it."""
    s = path.stat()
    return [str(path), s.st_size, s.st_mtime_ns]


def code(*modules: ModuleType) -> str:
    """Changes when the source of the modules changes: old results never survive a fix."""
    digest = hashlib.sha256()
    for m in modules:
        digest.update(Path(str(m.__file__)).read_bytes())
    return digest.hexdigest()[:16]


def key(*parts: object) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()


def fresh(mark: Path, wanted: str, outputs: Sequence[Path]) -> bool:
    """True when `mark` was written for exactly these inputs and nothing it stands for is missing."""
    return mark.exists() and mark.read_text(encoding="ascii") == wanted and all(o.exists() for o in outputs)


def remember(mark: Path, made: str) -> None:
    mark.write_text(made, encoding="ascii")
