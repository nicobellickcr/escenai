"""tools.progreso: the 5-step first-time path, read from the creator's files."""

from __future__ import annotations

from pathlib import Path

import pytest

from tools import doctor, progreso


@pytest.fixture()
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(doctor, "report", lambda: [doctor.Item("git", True)])
    (tmp_path / "series").mkdir()
    (tmp_path / "scripts").mkdir()
    (tmp_path / "series" / "serie.yaml").write_text('tema: ""   # de qué hablas\n', encoding="utf-8")
    (tmp_path / "series" / "estilo.yaml").write_text("confirmado: false\n", encoding="utf-8")
    (tmp_path / "scripts" / "001-que-es-un-llm.md").write_text("example", encoding="utf-8")
    return tmp_path


def test_fresh_install_points_to_serie(root: Path) -> None:
    s = progreso.status(root)
    nxt = s["siguiente"]
    assert isinstance(nxt, dict) and nxt["clave"] == "serie" and s["completo"] is False


def test_full_path(root: Path) -> None:
    (root / "series" / "serie.yaml").write_text('tema: "setters de ventas"\n', encoding="utf-8")
    (root / "series" / "estilo.yaml").write_text("confirmado: true  # ok\n", encoding="utf-8")
    (root / "scripts" / "002-primer-mensaje.md").write_text("x", encoding="utf-8")
    assert progreso.done(root)["guion"] is True and progreso.done(root)["video"] is False
    (root / "output" / "002-primer-mensaje").mkdir(parents=True)
    (root / "output" / "002-primer-mensaje" / "final_v1.mp4").write_bytes(b"")
    assert progreso.status(root)["completo"] is True


def test_smoke_test_video_does_not_count(root: Path) -> None:
    (root / "output" / "000-plantilla").mkdir(parents=True)
    (root / "output" / "000-plantilla" / "final_v1.mp4").write_bytes(b"")
    assert progreso.done(root)["video"] is False


def test_install_pending_blocks_first(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(doctor, "report", lambda: [doctor.Item("ffmpeg", False)])
    nxt = progreso.status(root)["siguiente"]
    assert isinstance(nxt, dict) and nxt["comando"] == "/instalar"
