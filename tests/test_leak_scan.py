"""tools.leak_scan on throwaway git repos.

Secret-, path- and e-mail-shaped fixtures are assembled at runtime so this file never trips the scanner.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from tools import leak_scan

ID = ["-c", "user.name=t", "-c", "user.email=t@t"]
FAKE_KEY = "sk-" + "A1b2" * 8
TERM = "Zorblax"


def sh(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *ID, *args], capture_output=True, check=True)


def write(root: Path, rel: str, text: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


@pytest.fixture()
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A repo with one commit tagged `base`, cwd inside it, and no ambient terms file."""
    root = tmp_path / "repo"
    root.mkdir()
    sh(root, "init", "-q", "-b", "master")
    write(root, "README.md", "hola\n")
    sh(root, "add", "-A")
    sh(root, "commit", "-q", "-m", "init")
    sh(root, "tag", "base")
    monkeypatch.chdir(root)
    monkeypatch.delenv(leak_scan.TERMS_ENV, raising=False)
    monkeypatch.setattr(leak_scan, "DEFAULT_TERMS", tmp_path / "no-terms.txt")
    monkeypatch.setattr(
        leak_scan, "DEFAULT_ALLOW", tmp_path / "no-allow.txt"
    )  # hermetic: ignore the local list
    return root


@pytest.fixture()
def terms(tmp_path: Path) -> Path:
    path = tmp_path / "terms.txt"
    path.write_text(f"# privados\n{TERM}\nre:proyecto-[0-9]+\n", encoding="utf-8")
    return path


def scan(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict[str, Any]]:
    code = leak_scan.main(list(argv))
    out = capsys.readouterr().out
    return code, (json.loads(out) if out else {})


def rules(report: dict[str, Any]) -> list[tuple[str, int, str]]:
    return [(h["file"], h["line"], h["rule"]) for h in report["hits"]]


def test_private_term_is_a_hit(repo: Path, terms: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(repo, "doc.md", f"intro\nsoy {TERM.lower()} y ya\nzorblaxian no cuenta\n")
    code, report = scan(capsys, "--tree", "--terms", str(terms))
    assert code == 1 and report["ok"] is False and report["mode"] == "tree"
    assert rules(report) == [("doc.md", 2, "termino-privado")]


def test_regex_term(repo: Path, terms: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(repo, "a.md", "ver proyecto-42\nproyecto-x\n")
    _, report = scan(capsys, "--tree", "--terms", str(terms))
    assert rules(report) == [("a.md", 1, "termino-privado")]


def test_builtin_secret_is_hit_and_redacted(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(repo, "cfg.py", f'KEY = "{FAKE_KEY}"\n')
    code, report = scan(capsys, "--tree")
    assert code == 1 and rules(report) == [("cfg.py", 1, "secreto:sk")]
    assert report["hits"][0]["excerpt"] == "sk-A…"
    assert FAKE_KEY not in json.dumps(report)


def test_secret_next_to_term_is_redacted_in_term_excerpt(
    repo: Path, terms: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(repo, "x.md", f"{TERM} {FAKE_KEY}\n")
    _, report = scan(capsys, "--tree", "--terms", str(terms))
    assert {h["rule"] for h in report["hits"]} == {"secreto:sk", "termino-privado"}
    assert FAKE_KEY not in json.dumps(report)


def test_builtin_paths_emails_and_env_keys(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    home = "/" + "Users/alguien/proyecto"
    mail = "ana" + "@" + "ejemplo.com"
    env = "PIXABAY_API_KEY" + "=" + "abcd1234efgh"
    write(repo, "n.md", f"{home}\n{mail}\n{env}\nPIXABAY_API_KEY=\nPIXABAY_API_KEY=tu_clave_aqui\n")
    _, report = scan(capsys, "--tree")
    assert rules(report) == [("n.md", 1, "ruta:home"), ("n.md", 2, "email"), ("n.md", 3, "secreto:variable")]


def test_allowlist_suppresses(repo: Path, terms: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(repo, "LICENSE", f"Copyright {TERM}\n")
    write(repo, "otro.md", f"Copyright {TERM}\n")
    write(repo, ".leakscan-allow", f"# público\nLICENSE\t^Copyright {TERM}$\n")
    _, report = scan(capsys, "--tree", "--terms", str(terms))
    assert rules(report) == [("otro.md", 1, "termino-privado")]


def test_malformed_allowlist_is_usage_error(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(repo, ".leakscan-allow", "sin tabulador\n")
    assert scan(capsys, "--tree")[0] == 2


def test_diff_flags_only_added_lines(repo: Path, terms: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(repo, "viejo.md", f"{TERM} ya estaba\nlinea\n")
    sh(repo, "add", "-A")
    sh(repo, "commit", "-q", "-m", "old")
    sh(repo, "tag", "-f", "base")
    write(repo, "viejo.md", f"{TERM} ya estaba\nlinea\nnueva {TERM}\n")
    code, report = scan(capsys, "--diff", "base", "--terms", str(terms))
    assert code == 1 and report["mode"] == "diff"
    assert rules(report) == [("viejo.md", 3, "termino-privado")]


def test_diff_scans_untracked_new_file(repo: Path, terms: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(repo, "nuevo/notas.md", f"a\n{TERM}\n")
    write(repo, ".gitignore", "ignorado.md\n")
    write(repo, "ignorado.md", f"{TERM}\n")
    _, report = scan(capsys, "--diff", "base", "--terms", str(terms))
    assert rules(report) == [("nuevo/notas.md", 2, "termino-privado")]


def test_binary_files_are_skipped(repo: Path, terms: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "img.bin").write_bytes(b"\x00\x01" + TERM.encode() + b"\n")
    (repo / "latin.txt").write_bytes(TERM.encode() + b" \xff\xfe\n")
    code, report = scan(capsys, "--tree", "--terms", str(terms))
    assert code == 0 and report == {"ok": True, "mode": "tree", "hits": []}


def test_path_name_hit(repo: Path, terms: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(repo, f"docs/{TERM.lower()}.md", "nada\n")
    _, report = scan(capsys, "--tree", "--terms", str(terms))
    assert rules(report) == [(f"docs/{TERM.lower()}.md", 0, "termino-privado")]


def test_terms_and_allow_files_inside_repo_are_not_scanned(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(repo, "terms.txt", f"{TERM}\n")
    write(repo, ".leakscan-allow", f"x.md\t{TERM}\n")
    code, _ = scan(capsys, "--tree", "--terms", str(repo / "terms.txt"))
    assert code == 0


def test_default_mode_runs_both_with_env_terms(
    repo: Path, terms: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(leak_scan, "DEFAULT_REF", "base")
    monkeypatch.setenv(leak_scan.TERMS_ENV, str(terms))
    write(repo, "README.md", f"hola\n{TERM}\n")
    code, report = scan(capsys)
    assert code == 1 and report["mode"] == "diff+tree"
    assert rules(report) == [("README.md", 2, "termino-privado")]  # same hit from both modes, once


def test_exit_codes(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert scan(capsys, "--diff", "base")[0] == 0
    assert leak_scan.main(["--diff", "no-existe"]) == 2
    assert "No existe la referencia git `no-existe`" in capsys.readouterr().err
    assert scan(capsys, "--tree", "--terms", str(tmp_path / "falta.txt"))[0] == 2
    outside = tmp_path / "fuera"
    outside.mkdir()
    monkeypatch.chdir(outside)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    assert scan(capsys, "--tree")[0] == 2


def test_missing_terms_file_warns_but_runs(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(repo, "k.txt", f"{FAKE_KEY}\n")
    code = leak_scan.main(["--tree"])
    captured = capsys.readouterr()
    assert code == 1 and "no hay archivo de términos privados" in captured.err
    assert json.loads(captured.out)["hits"][0]["rule"] == "secreto:sk"


def test_local_allow_list_wins_over_repo_file(
    repo: Path,
    terms: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    local = tmp_path / "leakscan-allow"
    local.write_text(f"LICENSE\t^Copyright {TERM}$\n", encoding="utf-8")
    monkeypatch.setattr(leak_scan, "DEFAULT_ALLOW", local)
    write(repo, "LICENSE", f"Copyright {TERM}\n")
    scan = leak_scan.load_scan(repo, [str(terms)], None)
    assert len(scan.allow) == 1
