"""Claude reads our output through a pipe, and on Windows a pipe cannot print an arrow by default."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize("package", ["tools", "longform"])
def test_an_arrow_never_ends_a_run(package: str) -> None:
    done = subprocess.run(
        [sys.executable, "-c", f"import {package}; print('listo → takes.md')"],
        capture_output=True,
        check=False,
        cwd=Path(__file__).parents[1],
        env={**os.environ, "PYTHONIOENCODING": "cp1252"},
    )
    assert done.returncode == 0 and "→" in done.stdout.decode("utf-8")
