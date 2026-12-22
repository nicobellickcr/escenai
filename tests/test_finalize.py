"""The last check of a film: its size, frame rate, sync and loudness."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from tools import finalize


@pytest.fixture
def camera_film(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A render at 24 frames a second, like the camera that shot it."""
    monkeypatch.setattr(finalize, "loudnorm", lambda src, dst, spec: None)
    monkeypatch.setattr(finalize, "probe", lambda path: (1080, 1920, 24.0, 10.0, 10.0))
    monkeypatch.setattr(finalize, "integrated_lufs", lambda path: -14.0)
    monkeypatch.setattr(finalize, "sound_holes", lambda path: [])
    return tmp_path


def test_a_24_fps_film_passes_when_it_says_so(camera_film: Path) -> None:
    assert finalize.main([str(camera_film / "render.mp4"), str(camera_film), "--fps", "24"]) == 0


def test_a_wrong_frame_rate_is_still_a_failure(camera_film: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert finalize.main([str(camera_film / "render.mp4"), str(camera_film)]) == 1
    assert "fps 24.0 != 30" in capsys.readouterr().out


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_the_sound_has_no_hole_near_the_end(tmp_path: Path) -> None:
    """It was 33 ms of nothing in the middle of a word. It takes sharp peaks over a quiet voice (then loudnorm
    works in its dynamic mode) and a length that is not a round tenth of a second."""
    film, done, length = tmp_path / "render.mp4", tmp_path / "final.mp4", 8 + 2 / 30
    talk = f"aevalsrc='0.05*sin(440*2*PI*t)+0.8*lt(mod(t,1),0.004)*sin(900*2*PI*t)':s=48000:d={length}"
    video = ["-f", "lavfi", "-i", f"color=c=gray:s=108x192:r=30:d={length}", "-f", "lavfi", "-i", talk]
    subprocess.run(["ffmpeg", "-v", "error", *video, "-c:a", "aac", "-shortest", str(film)], check=True)
    finalize.loudnorm(film, done, finalize.Spec(width=108, height=192, fps=30, lufs=-14, true_peak=-1.5))
    assert finalize.sound_holes(done) == []
