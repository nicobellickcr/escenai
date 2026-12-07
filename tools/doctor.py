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

ROOT = Path(__file__).resolve().parent.parent
MIN_PYTHON = (3, 12)
MIN_NODE = 18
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


def _brew_fix(pkg: str) -> str:
    return f"brew install {pkg}" if platform.system() == "Darwin" else f"sudo apt install -y {pkg}"


def check_brew() -> Item:
    if platform.system() != "Darwin":
        return Item("homebrew", True, "not needed (Linux)")
    path = shutil.which("brew")
    if path:
        return Item("homebrew", True, path)
    return Item(
        "homebrew",
        False,
        fix='/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"',
        manual=True,
        notes=["Pide la contraseña del Mac: córrelo tú en la app Terminal, luego vuelve aquí."],
    )


def find_python() -> tuple[str, tuple[int, ...]]:
    for name in ("python3.14", "python3.13", "python3.12", "python3"):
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
    return Item("python", False, fix=_brew_fix("python@3.13"))


def check_tool(key: str, exe: str, pkg: str, min_major: int = 0) -> Item:
    path = shutil.which(exe)
    if not path:
        return Item(key, False, fix=_brew_fix(pkg))
    v = parse_version(_run([path, "--version"] if exe != "ffmpeg" else [path, "-version"]))
    found = f"{path} {'.'.join(map(str, v))}".strip()
    if min_major and v and v[0] < min_major:
        return Item(key, False, found, fix=_brew_fix(pkg), notes=[f"necesita versión {min_major}+"])
    return Item(key, True, found)


def check_venv() -> Item:
    if (ROOT / ".venv" / "bin" / "python").exists():
        return Item("python_env", True, ".venv")
    return Item("python_env", False, fix="make setup")


def check_sfx() -> Item:
    if (ROOT / ".venv-earshot" / "bin" / "earshot").exists():
        return Item("sfx_bank", True, ".venv-earshot")
    return Item("sfx_bank", False, fix="make sfx-env")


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
        fix="cp -n .env.example .env && open -e .env",
        manual=True,
        notes=["Pega tu API key y tu Voice ID en el archivo .env y guárdalo. Nunca los pegues en el chat."],
    )


def check_git_remote() -> Item:
    if not (ROOT / ".git").exists():
        return Item("updates", False, "sin git", fix="python3 tools/actualizar.py --connect")
    url = _run(["git", "-C", str(ROOT), "remote", "get-url", "origin"])
    return Item(
        "updates", bool(url), url or "sin remoto", fix="" if url else "python3 tools/actualizar.py --connect"
    )


def report() -> list[Item]:
    return [
        check_brew(),
        check_tool("git", "git", "git"),
        check_python(),
        check_tool("node", "node", "node", MIN_NODE),
        check_tool("ffmpeg", "ffmpeg", "ffmpeg"),
        check_venv(),
        check_sfx(),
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
