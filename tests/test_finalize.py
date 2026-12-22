"""The last check of a film: its size, frame rate, sync and loudness."""

from __future__ import annotations

from pathlib import Path

import pytest

from tools import finalize


@pytest.fixture
def camera_film(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A render at 24 frames a second, like the camera that shot it."""
    monkeypatch.setattr(finalize, "loudnorm", lambda src, dst, spec: None)
    monkeypatch.setattr(finalize, "probe", lambda path: (1080, 1920, 24.0, 10.0, 10.0))
    monkeypatch.setattr(finalize, "integrated_lufs", lambda path: -14.0)
    return tmp_path


def test_a_24_fps_film_passes_when_it_says_so(camera_film: Path) -> None:
    assert finalize.main([str(camera_film / "render.mp4"), str(camera_film), "--fps", "24"]) == 0


def test_a_wrong_frame_rate_is_still_a_failure(camera_film: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert finalize.main([str(camera_film / "render.mp4"), str(camera_film)]) == 1
    assert "fps 24.0 != 30" in capsys.readouterr().out
