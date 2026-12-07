"""Where things live on Mac/Linux vs Windows. Standard library only (used before setup)."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def is_windows() -> bool:
    return os.name == "nt"


def venv_exe(venv: Path, name: str) -> Path:
    """Executable inside a virtualenv: bin/<name> on Mac/Linux, Scripts\\<name>.exe on Windows."""
    if is_windows():
        return venv / "Scripts" / f"{name}.exe"
    return venv / "bin" / name


def venv_python(root: Path = ROOT) -> Path:
    return venv_exe(root / ".venv", "python")


def earshot_bin(configured: str | Path, root: Path = ROOT) -> Path:
    """config.yaml stores the Mac/Linux path; map it to this OS when it isn't there."""
    path = (root / configured).resolve() if not Path(configured).is_absolute() else Path(configured)
    if path.exists():
        return path
    return venv_exe(root / ".venv-earshot", "earshot")
