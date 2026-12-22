"""Create Escenai's Python environments on Mac, Linux or Windows (replaces `make setup` / `make sfx-env`).

  python tools/setup.py          # .venv + requirements.txt
  python tools/setup.py --sfx    # also .venv-earshot (sound-effects bank, pinned, no ML models)
  python tools/setup.py --camara # also what edits your own recordings and films web pages (docs/camara.md)

Idempotent: re-running only installs what's missing or changed. Standard library only.
Prints one JSON line; exit 0 = ok.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import venv
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.envpaths import ROOT, venv_exe  # noqa: E402

EARSHOT = "git+https://github.com/Leonxlnx/earshot@4ac3d2ac2b151e1c23376f9ce7f3047a17050013"


def ensure_venv(path: Path) -> Path:
    py = venv_exe(path, "python")
    if not py.exists():
        venv.EnvBuilder(with_pip=True, clear=False).create(path)
    return py


def pip(py: Path, *args: str) -> None:
    subprocess.run([str(py), "-m", "pip", "install", "-q", "--disable-pip-version-check", *args], check=True)


def setup_main() -> str:
    py = ensure_venv(ROOT / ".venv")
    pip(py, "-r", str(ROOT / "requirements.txt"))
    return str(py)


def setup_camara() -> str:
    py = ensure_venv(ROOT / ".venv")
    pip(py, "-r", str(ROOT / "requirements-camara.txt"))
    return str(py)


def setup_sfx() -> str:
    py = ensure_venv(ROOT / ".venv-earshot")
    pip(py, "-r", str(ROOT / "requirements-earshot.txt"))
    pip(py, "--no-deps", EARSHOT)
    exe = venv_exe(ROOT / ".venv-earshot", "earshot")
    subprocess.run([str(exe), "sfx", "list"], check=True, capture_output=True)
    return str(exe)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sfx", action="store_true", help="also build the sound-effects environment")
    ap.add_argument("--only-sfx", action="store_true")
    ap.add_argument("--camara", action="store_true", help="also the tools for your own recordings")
    a = ap.parse_args(argv)
    if sys.version_info < (3, 12):  # noqa: UP036 -- may be launched by an old system python
        print(json.dumps({"ok": False, "error": "Python 3.12+ needed: run this with the newer python"}))
        return 1
    done: dict[str, str] = {}
    try:
        if not a.only_sfx:
            done["python_env"] = setup_main()
        if a.camara:
            done["camera_tools"] = setup_camara()
        if a.sfx or a.only_sfx:
            done["sfx_bank"] = setup_sfx()
    except subprocess.CalledProcessError as exc:
        print(json.dumps({"ok": False, "error": f"falló: {' '.join(map(str, exc.cmd))}", **done}))
        return 1
    print(json.dumps({"ok": True, **done}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
