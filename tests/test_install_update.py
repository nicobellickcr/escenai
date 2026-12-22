"""/instalar and /actualizar helpers: tools.doctor and tools.actualizar, on throwaway git repos."""

from __future__ import annotations

import json
import platform
import shutil
import subprocess
from pathlib import Path

import pytest

from tools import actualizar, doctor, envpaths

ID = ["-c", "user.name=t", "-c", "user.email=t@t"]


def sh(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=True).stdout


def write(root: Path, rel: str, text: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def commit(root: Path, msg: str) -> None:
    sh(root, "add", "-A")
    sh(root, *ID, "commit", "-q", "-m", msg)


@pytest.fixture()
def repos(tmp_path: Path) -> tuple[Path, Path]:
    """upstream (the public repo) and student (their clone), both with the starter files."""
    up = tmp_path / "up"
    up.mkdir()
    sh(up, "init", "-q", "-b", actualizar.BRANCH)
    write(up, "tools/engine.py", "v1\n")
    write(up, "series/BIBLE.md", "starter bible\n")
    write(up, "tools/old.py", "old\n")
    commit(up, "init")
    student = tmp_path / "student"
    subprocess.run(["git", "clone", "-q", str(up), str(student)], check=True)
    return up, student


def test_up_to_date(repos: tuple[Path, Path]) -> None:
    _, student = repos
    assert actualizar.update(student) == {"ok": True, "up_to_date": True}


def test_update_keeps_student_work_and_takes_engine(repos: tuple[Path, Path]) -> None:
    up, student = repos
    write(up, "tools/engine.py", "v2\n")
    write(up, "series/BIBLE.md", "new starter bible\n")  # upstream touched a user file too
    commit(up, "engine v2")
    write(student, "series/BIBLE.md", "MY bible\n")  # uncommitted student edit
    write(student, "scripts/001-mio.md", "my script\n")
    write(student, "tools/engine.py", "student hack\n")  # student edited the engine

    result = actualizar.update(student)

    assert result["saved_your_work"] is True
    assert (student / "series/BIBLE.md").read_text() == "MY bible\n"
    assert (student / "scripts/001-mio.md").read_text() == "my script\n"
    assert (student / "tools/engine.py").read_text() == "v2\n"
    kept, took = result["kept_yours"], result["took_update"]
    assert isinstance(kept, list) and "series/BIBLE.md" in kept
    assert isinstance(took, list) and "tools/engine.py" in took
    assert "mi trabajo antes de actualizar" in sh(student, "log", "--format=%s")
    assert sh(student, "status", "--porcelain") == ""


def test_engine_file_deleted_upstream_is_deleted(repos: tuple[Path, Path]) -> None:
    up, student = repos
    sh(up, "rm", "-q", "tools/old.py")
    commit(up, "drop old")
    write(student, "tools/old.py", "student edit\n")
    actualizar.update(student)
    assert not (student / "tools/old.py").exists()


def test_needs_setup_when_requirements_change(repos: tuple[Path, Path]) -> None:
    up, student = repos
    write(up, "requirements.txt", "pydantic==2\n")
    commit(up, "deps")
    assert actualizar.update(student)["needs_setup"] is True


def test_connect_zip_folder_keeps_files_and_can_update(repos: tuple[Path, Path], tmp_path: Path) -> None:
    up, _ = repos
    zipdir = tmp_path / "escenai-master"
    shutil.copytree(up, zipdir, ignore=shutil.ignore_patterns(".git"))
    write(zipdir, "scripts/001-mio.md", "mine\n")

    assert actualizar.connect(zipdir, str(up))["ok"] is True
    assert (zipdir / "scripts/001-mio.md").read_text() == "mine\n"
    write(up, "tools/engine.py", "v3\n")
    commit(up, "engine v3")
    actualizar.update(zipdir)
    assert (zipdir / "tools/engine.py").read_text() == "v3\n"
    assert (zipdir / "scripts/001-mio.md").read_text() == "mine\n"


def test_update_without_git_is_a_clear_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert actualizar.main(["--root", str(tmp_path)]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False and "--connect" in out["error"]


def test_user_paths() -> None:
    assert actualizar.is_user_path("series/BIBLE.md")
    assert actualizar.is_user_path("config.yaml")
    assert not actualizar.is_user_path("tools/sfx.py")
    assert not actualizar.is_user_path("configs/x.yaml")


def test_doctor_env_never_reveals_values(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(doctor, "ROOT", tmp_path)
    assert doctor.check_env().ok is False
    (tmp_path / ".env").write_text("ELEVENLABS_API_KEY=sk_secret123\nELEVENLABS_VOICE_ID=\n")
    item = doctor.check_env()
    assert (
        item.ok is False
        and "ELEVENLABS_VOICE_ID" in item.found
        and "sk_secret" not in json.dumps(item.__dict__)
    )
    (tmp_path / ".env").write_text('ELEVENLABS_API_KEY=sk_secret123\nELEVENLABS_VOICE_ID="abc"\n')
    assert doctor.check_env().ok is True


def test_doctor_version_parse() -> None:
    assert doctor.parse_version("Python 3.13.1") == (3, 13, 1)
    assert doctor.parse_version("v20.11") == (20, 11)
    assert doctor.parse_version("nope") == ()


def test_venv_paths_per_os(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(envpaths, "is_windows", lambda: True)
    assert envpaths.venv_exe(tmp_path / ".venv", "python") == tmp_path / ".venv" / "Scripts" / "python.exe"
    monkeypatch.setattr(envpaths, "is_windows", lambda: False)
    assert envpaths.venv_exe(tmp_path / ".venv", "python") == tmp_path / ".venv" / "bin" / "python"


def test_earshot_bin_falls_back_to_this_os(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(envpaths, "is_windows", lambda: True)
    got = envpaths.earshot_bin(".venv-earshot/bin/earshot", tmp_path)
    assert got == tmp_path / ".venv-earshot" / "Scripts" / "earshot.exe"


def test_doctor_windows_uses_winget(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(doctor, "os_name", lambda: "Windows")
    monkeypatch.setattr("shutil.which", lambda _: None)
    ff = doctor.check_tool("ffmpeg", "ffmpeg")
    assert ff.fix.startswith("winget install") and ff.fix.endswith("Gyan.FFmpeg")
    assert any("reabrir" in n or "vuelve a abrir" in n for n in ff.notes)
    pm = doctor.check_package_manager()
    assert pm.ok is False and pm.manual is True
    assert doctor.install_fix("python").endswith("Python.Python.3.13")


def test_doctor_mac_uses_brew(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(doctor, "os_name", lambda: "Darwin")
    assert doctor.install_fix("node") == "brew install node"


@pytest.mark.parametrize(
    ("system", "chip", "macos", "faces"),
    [
        ("Darwin", "arm64", "26.6.2", True),
        ("Darwin", "arm64", "15.0", True),
        ("Darwin", "arm64", "14.7", False),
        ("Darwin", "x86_64", "26.1", False),
        ("Windows", "AMD64", "", True),
    ],
)
def test_doctor_says_which_macs_cannot_finish_a_camera_video(
    system: str, chip: str, macos: str, faces: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[str] = []

    def run(cmd: list[str]) -> str:
        asked.append(cmd[-1])
        return "True"

    monkeypatch.setattr(doctor, "ROOT", tmp_path)
    monkeypatch.setattr(doctor, "os_name", lambda: system)
    monkeypatch.setattr(doctor, "_run", run)
    monkeypatch.setattr(platform, "machine", lambda: chip)
    monkeypatch.setattr(platform, "mac_ver", lambda: (macos, ("", "", ""), chip))
    write(tmp_path, str(envpaths.venv_exe(Path(".venv"), "python")), "")
    item = doctor.check_camara()
    assert item.found == "instaladas" and (item.notes == []) is faces
    assert ("mediapipe" in asked[-1]) is faces  # Intel Macs have no such package: never ask for it


def test_an_older_mac_never_builds_opencv() -> None:
    text = (Path(doctor.__file__).parents[1] / "requirements-camara.txt").read_text(encoding="utf-8")
    assert any(x.split("#")[0].strip() == "--prefer-binary" for x in text.splitlines())
    assert "opencv-contrib-python<=" in text  # an exact version has no ready file for macOS 14


def test_what_was_said_between_takes_stays_out_of_git(tmp_path: Path) -> None:
    sh(tmp_path, "init", "-q")
    shutil.copy(Path(doctor.__file__).parents[1] / ".gitignore", tmp_path)
    takes = ("takes.json", "takes.old1.json", "takes.md")  # old1: the picks kept from an earlier run
    private = [f"videos/001/{n}" for n in (*takes, "footage.json", "plan.json", "edl.json")]
    for rel in [*private, "videos/001/lines.json"]:
        write(tmp_path, rel, "{}")
    commit(tmp_path, "mi trabajo")
    assert sh(tmp_path, "ls-files").split() == [".gitignore", "videos/001/lines.json"]
