"""Bring Escenai engine updates into your copy without touching your own work.

Standard library only (runs before setup). Usage:
  python3 tools/actualizar.py --check      # what's new upstream, changes nothing
  python3 tools/actualizar.py              # save your work, merge updates, report
  python3 tools/actualizar.py --connect    # a ZIP download → a git copy that can update

Conflict rule, fixed in code: files under USER_PATHS are yours (your version wins);
everything else is the engine (the upstream version wins). Your work is committed
first, so nothing is ever lost: `git log` shows it.
Prints one JSON object; exit 0 = done, 1 = needs attention (message in "error").
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

REPO_URL = "https://github.com/nicobellickcr/escenai.git"
BRANCH = "master"
USER_PATHS = ("series/", "scripts/", "videos/", "output/", "config.yaml", ".env")
DEPS_FILES = ("requirements.txt", "requirements-earshot.txt", "Makefile", "skills-lock.json")
IDENTITY = ["-c", "user.name=Escenai", "-c", "user.email=escenai@localhost"]


class GitError(RuntimeError):
    pass


def git(root: Path, *args: str, check: bool = True) -> str:
    out = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    if check and out.returncode != 0:
        raise GitError((out.stderr or out.stdout).strip())
    return out.stdout.strip()


def is_user_path(path: str) -> bool:
    return any(path == p.rstrip("/") or path.startswith(p) for p in USER_PATHS)


def connect(root: Path, url: str) -> dict[str, object]:
    """Turn a plain folder (ZIP download) into a git copy tracking upstream; keeps every local file."""
    if (root / ".git").exists():
        return {"ok": True, "connected": "already"}
    git(root, "init", "-q")
    git(root, "remote", "add", "origin", url)
    git(root, "fetch", "-q", "origin", BRANCH)
    git(root, "reset", "-q", f"origin/{BRANCH}")  # HEAD = upstream; working files untouched
    git(root, "branch", "-M", BRANCH)
    git(root, "branch", "-q", f"--set-upstream-to=origin/{BRANCH}")
    return {"ok": True, "connected": url}


def incoming(root: Path) -> list[str]:
    git(root, "fetch", "-q", "origin", BRANCH)
    log = git(root, "log", "--format=%h %s", f"HEAD..origin/{BRANCH}")
    return [line for line in log.splitlines() if line]


def save_work(root: Path) -> bool:
    if not git(root, "status", "--porcelain"):
        return False
    git(root, "add", "-A")
    stamp = dt.date.today().isoformat()
    git(root, *IDENTITY, "commit", "-q", "-m", f"mi trabajo antes de actualizar ({stamp})")
    return True


def resolve_conflicts(root: Path) -> dict[str, list[str]]:
    conflicted = git(root, "diff", "--name-only", "--diff-filter=U").splitlines()
    kept: list[str] = []
    taken: list[str] = []
    for path in filter(None, conflicted):
        side = "--ours" if is_user_path(path) else "--theirs"
        picked = subprocess.run(["git", "-C", str(root), "checkout", side, "--", path], capture_output=True)
        if picked.returncode != 0:  # the winning side deleted this file
            git(root, "rm", "-q", "--", path)
        else:
            git(root, "add", "--", path)
        (kept if side == "--ours" else taken).append(path)
    return {"kept_yours": kept, "took_update": taken}


def update(root: Path) -> dict[str, object]:
    if not (root / ".git").exists():
        raise GitError("Esta carpeta no está conectada a git. Corre: python3 tools/actualizar.py --connect")
    new = incoming(root)
    if not new:
        return {"ok": True, "up_to_date": True}
    saved = save_work(root)
    before = git(root, "rev-parse", "HEAD")
    merge = subprocess.run(
        ["git", "-C", str(root), *IDENTITY, "merge", "--no-edit", "--no-ff", f"origin/{BRANCH}"],
        capture_output=True,
        text=True,
    )
    resolved: dict[str, list[str]] = {"kept_yours": [], "took_update": []}
    if merge.returncode != 0:
        resolved = resolve_conflicts(root)
        git(root, *IDENTITY, "commit", "-q", "--no-edit")
    changed = git(root, "diff", "--name-only", before, "HEAD").splitlines()
    return {
        "ok": True,
        "up_to_date": False,
        "saved_your_work": saved,
        "updates": new,
        "changed_files": changed,
        "needs_setup": any(f in DEPS_FILES for f in changed),
        **resolved,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--connect", action="store_true")
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    ap.add_argument("--url", default=REPO_URL)
    a = ap.parse_args(argv)
    try:
        if a.connect:
            result = connect(a.root, a.url)
        elif a.check:
            result = {"ok": True, "updates": incoming(a.root)}
        else:
            result = update(a.root)
    except (GitError, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
