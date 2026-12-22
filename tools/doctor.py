"""Check what Escenai needs on this machine and say how to get each missing piece.

Runs with any system Python >= 3.9 and the standard library only, so it works before setup.
`python3 tools/doctor.py` prints a JSON report: one item per requirement with ok/missing,
the found version, and the exact fix (a command, or a step the person does by hand).
The /instalar skill reads this report and works through the missing items in order.
"""

from __future__ import annotations

import json
import platform
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.envpaths import venv_exe  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MIN_PYTHON = (3, 12)
MIN_NODE = 18
CAMERA = ("transcribe_cpp", "mediapipe", "playwright", "spellchecker")
FACES_MACOS = (15, 0)
NO_FACES_NOTE = (
    "En este Mac no se termina un video con tu cámara: el programa que encuentra tu cara "
    "necesita un Mac con chip Apple y macOS 15 o más nuevo (docs/camara.md)."
)
ENV_KEYS = ("ELEVENLABS_API_KEY", "ELEVENLABS_VOICE_ID")


@dataclass
class Item:
    key: str
    ok: bool
    found: str = ""
    fix: str = ""
    manual: bool = False  # True = the person must do it (password, website, secret)
    notes: list[str] = field(default_factory=list)


def _run(cmd: list[str]) -> str:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return (out.stdout or out.stderr).strip()


def parse_version(text: str) -> tuple[int, ...]:
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text)
    if not m:
        return ()
    return tuple(int(g) for g in m.groups() if g is not None)


WINGET = "winget install -e --accept-source-agreements --accept-package-agreements --id "
PKGS: dict[str, dict[str, str]] = {
    "git": {"Darwin": "git", "Linux": "git", "Windows": "Git.Git"},
    "python": {"Darwin": "python@3.13", "Linux": "python3.12", "Windows": "Python.Python.3.13"},
    "node": {"Darwin": "node", "Linux": "nodejs", "Windows": "OpenJS.NodeJS.LTS"},
    "ffmpeg": {"Darwin": "ffmpeg", "Linux": "ffmpeg", "Windows": "Gyan.FFmpeg"},
}
WIN_PATH_NOTE = "En Windows: cuando termine, cierra y vuelve a abrir la app de Claude para que lo encuentre."


def os_name() -> str:
    return platform.system()


def install_fix(key: str) -> str:
    system = os_name()
    pkg = PKGS[key].get(system, PKGS[key]["Linux"])
    if system == "Darwin":
        return f"brew install {pkg}"
    if system == "Windows":
        return WINGET + pkg
    return f"sudo apt install -y {pkg}"


def _missing(key: str, found: str = "", note: str = "") -> Item:
    notes = [note] if note else []
    if os_name() == "Windows":
        notes.append(WIN_PATH_NOTE)
    return Item(key, False, found, fix=install_fix(key), notes=notes)


def check_package_manager() -> Item:
    system = os_name()
    if system == "Darwin":
        path = shutil.which("brew")
        if path:
            return Item("package_manager", True, path)
        return Item(
            "package_manager",
            False,
            fix='/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"',
            manual=True,
            notes=["Homebrew pide la contraseña del Mac: córrelo tú en la terminal de la app y vuelve aquí."],
        )
    if system == "Windows":
        path = shutil.which("winget")
        if path:
            return Item("package_manager", True, path)
        return Item(
            "package_manager",
            False,
            fix="ms-windows-store://pdp/?productid=9NBLGGH4NNS1",
            manual=True,
            notes=["Instala 'App Installer' de la Microsoft Store (trae winget) y reabre Claude."],
        )
    return Item("package_manager", True, "apt (Linux)")


def find_python() -> tuple[str, tuple[int, ...]]:
    for name in ("python3.14", "python3.13", "python3.12", "python3", "python", "py"):
        path = shutil.which(name)
        if path:
            v = parse_version(_run([path, "--version"]))
            if v >= MIN_PYTHON:
                return path, v
    return "", ()


def check_python() -> Item:
    path, v = find_python()
    if path:
        return Item("python", True, f"{path} {'.'.join(map(str, v))}")
    return _missing("python")


def check_tool(key: str, exe: str, min_major: int = 0) -> Item:
    path = shutil.which(exe)
    if not path:
        return _missing(key)
    v = parse_version(_run([path, "--version"] if exe != "ffmpeg" else [path, "-version"]))
    found = f"{path} {'.'.join(map(str, v))}".strip()
    if min_major and v and v[0] < min_major:
        return _missing(key, found, f"necesita versión {min_major}+")
    return Item(key, True, found)


def py_cmd(script: str) -> str:
    py, _ = find_python()
    return f'"{py or "python3"}" {script}'


def _setup_cmd(flag: str = "") -> str:
    return py_cmd(f"tools/setup.py{flag}")


def check_venv() -> Item:
    if venv_exe(ROOT / ".venv", "python").exists():
        return Item("python_env", True, ".venv")
    return Item("python_env", False, fix=_setup_cmd(), notes=["Tarda 1–3 minutos."])


def check_sfx() -> Item:
    if venv_exe(ROOT / ".venv-earshot", "earshot").exists():
        return Item("sfx_bank", True, ".venv-earshot")
    return Item("sfx_bank", False, fix=_setup_cmd(" --only-sfx"), notes=["Tarda 1–2 minutos."])


def finds_faces() -> bool:
    """MediaPipe, which finds the face, does not load on Intel Macs or on macOS 14 and older."""
    if os_name() != "Darwin":
        return True
    return platform.machine() == "arm64" and parse_version(platform.mac_ver()[0]) >= FACES_MACOS


def check_camara() -> Item:
    """Only for creators who film themselves, so it never counts as missing."""
    py = venv_exe(ROOT / ".venv", "python")
    faces = finds_faces()
    needed = tuple(m for m in CAMERA if faces or m != "mediapipe")
    notes = [] if faces else [NO_FACES_NOTE]
    look = f"from importlib.util import find_spec as f; print(all(map(f, {needed!r})))"
    if py.exists() and _run([str(py), "-c", look]) == "True":
        return Item("camera_tools", True, "instaladas", notes=notes)
    how = f"Opcional, solo si te grabas tú (docs/camara.md): {_setup_cmd(' --camara')}"
    return Item("camera_tools", True, "no instaladas", notes=[how, *notes])


def check_skills() -> Item:
    skills = ROOT / ".claude" / "skills"
    needed = ("hyperframes", "hyperframes-cli", "media-use")
    missing = [s for s in needed if not (skills / s / "SKILL.md").exists()]
    if not missing:
        return Item("hyperframes_skills", True, ", ".join(needed))
    return Item(
        "hyperframes_skills",
        False,
        found="faltan: " + ", ".join(missing),
        fix="npx -y hyperframes skills update",
        notes=["Después abre una sesión nueva de Claude Code para que cargue las skills."],
    )


def read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, _, v = line.partition("=")
            values[k.strip()] = v.strip().strip('"').strip("'")
    return values


def check_env() -> Item:
    env = read_env(ROOT / ".env")
    missing = [k for k in ENV_KEYS if not env.get(k)]
    if not missing:
        return Item("elevenlabs_keys", True, ".env (valores presentes, no se muestran)")
    return Item(
        "elevenlabs_keys",
        False,
        found="sin .env" if not (ROOT / ".env").exists() else "faltan: " + ", ".join(missing),
        fix="cp -n .env.example .env && " + ("notepad .env" if os_name() == "Windows" else "open -e .env"),
        manual=True,
        notes=["Pega tu API key y tu Voice ID en el archivo .env y guárdalo. Nunca los pegues en el chat."],
    )


def check_git_remote() -> Item:
    if not (ROOT / ".git").exists():
        return Item("updates", False, "sin git", fix=py_cmd("tools/actualizar.py --connect"))
    url = _run(["git", "-C", str(ROOT), "remote", "get-url", "origin"])
    return Item(
        "updates", bool(url), url or "sin remoto", fix="" if url else py_cmd("tools/actualizar.py --connect")
    )


def report() -> list[Item]:
    return [
        check_package_manager(),
        check_tool("git", "git"),
        check_python(),
        check_tool("node", "node", MIN_NODE),
        check_tool("ffmpeg", "ffmpeg"),
        check_venv(),
        check_sfx(),
        check_camara(),
        check_skills(),
        check_env(),
        check_git_remote(),
    ]


def main() -> int:
    items = report()
    missing = [i.key for i in items if not i.ok]
    print(
        json.dumps(
            {
                "ok": not missing,
                "missing": missing,
                "os": platform.system(),
                "items": [asdict(i) for i in items],
            },
            ensure_ascii=False,
            indent=1,
        )
    )
    return 0 if not missing else 1


if __name__ == "__main__":
    sys.exit(main())
