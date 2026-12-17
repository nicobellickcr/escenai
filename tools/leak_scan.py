"""Deterministic leak scanner for the public repo: secrets, private paths and private terms.

Stdlib only, because it must run before `make setup` (CI, a fresh clone). Run it before opening a PR:

    python -m tools.leak_scan [--diff REF] [--tree] [--terms FILE ...] [--allow FILE]

Private terms (brand, names, characters) are never committed: they live in a local file (`--terms`,
env ESCENAI_LEAK_TERMS, or ~/.config/escenai/leak_terms.txt), so the public repo never contains the
very words it guards. Patterns below are written so this file does not match itself.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

DEFAULT_REF = "origin/master"
ALLOW_FILE = ".leakscan-allow"
TERMS_ENV = "ESCENAI_LEAK_TERMS"
DEFAULT_TERMS = Path.home() / ".config" / "escenai" / "leak_terms.txt"
# The allow list names the maintainer (text already public, e.g. LICENSE), so it lives outside the repo too.
DEFAULT_ALLOW = Path.home() / ".config" / "escenai" / "leakscan-allow"
BINARY_SNIFF_BYTES = 8192  # same heuristic git uses to call a file binary
EXCERPT_MAX = 160
REDACT_KEEP = 4

EXIT_CLEAN, EXIT_HITS, EXIT_USAGE = 0, 1, 2


class UsageError(Exception):
    """Bad input (unknown ref, not a git repo, missing file): exit code 2."""


@dataclass(frozen=True)
class Rule:
    name: str
    pattern: re.Pattern[str]
    secret: bool = False  # secret hits are redacted in the report


@dataclass(frozen=True)
class Hit:
    file: str
    line: int  # 0 = the file path itself
    rule: str
    excerpt: str


@dataclass(frozen=True)
class Allow:
    glob: str
    pattern: re.Pattern[str]


def _rule(name: str, regex: str, *, secret: bool = False, flags: int = 0) -> Rule:
    return Rule(name, re.compile(regex, flags), secret)


_KEY_NAMES = "ELEVENLABS_API_KEY|PIXABAY_API_KEY|PEXELS_API_KEY|RUNWAY_API_KEY|HF_TOKEN"
# a value counts only if it is not empty and not an obvious placeholder ($VAR, <...>, tu_clave, your_key)
_KEY_VALUE = r"""['"]?(?![$<{]|tu_|your|xxx|\.\.\.)[^\s'"#]{8,}"""

BUILTIN_RULES: tuple[Rule, ...] = (
    _rule("secreto:sk", r"\bsk-[A-Za-z0-9_-]{20,}", secret=True),
    _rule("secreto:sk_hex", r"\bsk_[a-f0-9]{40,}", secret=True),
    _rule("secreto:huggingface", r"\bhf_[A-Za-z0-9]{30,}", secret=True),
    _rule("secreto:slack", r"\bxox[abpr]-[A-Za-z0-9-]{10,}", secret=True),
    _rule("secreto:aws", r"\bAKIA[0-9A-Z]{16}\b", secret=True),
    _rule("secreto:clave_privada", r"-----BEGIN [A-Z ]*PRIVATE KEY-----", secret=True),
    _rule(
        "secreto:discord_token",
        r"\b[MNO][A-Za-z0-9_-]{23,27}\.[A-Za-z0-9_-]{6}\.[A-Za-z0-9_-]{27,40}",
        secret=True,
    ),
    _rule("secreto:discord_webhook", r"discord(?:app)?\.com/api/webhooks/[0-9]+/\S+", secret=True),
    _rule("secreto:variable", rf"\b(?:{_KEY_NAMES})\s*[:=]\s*{_KEY_VALUE}", secret=True),
    _rule("ruta:home", r"(?:/Users|/home)/[A-Za-z0-9._-]+/|C:\\\\?Users\\\\?[A-Za-z0-9._ -]+\\"),
    _rule("ruta:drive", r"My\sDrive|Mi\sunidad|Google[D]rive-|Library/Cloud[S]torage", flags=re.IGNORECASE),
    _rule("email", r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"),
)
SECRET_RULES = tuple(r for r in BUILTIN_RULES if r.secret)


# --- terms and allowlist ------------------------------------------------------------------------


def parse_terms(text: str) -> list[Rule]:
    """One term per line; `#` comments; `re:<regex>` is a regex; plain terms: case-insensitive, whole word."""
    rules: list[Rule] = []
    for raw in text.splitlines():
        term = raw.strip()
        if not term or term.startswith("#"):
            continue
        if term.startswith("re:"):
            rules.append(_rule("termino-privado", term[3:], flags=re.IGNORECASE))
        else:  # lookarounds instead of \b so terms that start/end with punctuation still work
            rules.append(_rule("termino-privado", rf"(?<!\w){re.escape(term)}(?!\w)", flags=re.IGNORECASE))
    return rules


def find_terms_files(explicit: Sequence[str] | None) -> list[Path]:
    """--terms, else $ESCENAI_LEAK_TERMS, else the default path if it exists. Named-but-missing = error."""
    if explicit:
        named = [Path(p) for p in explicit]
    elif os.environ.get(TERMS_ENV):
        named = [Path(os.environ[TERMS_ENV])]
    else:
        return [DEFAULT_TERMS] if DEFAULT_TERMS.is_file() else []
    for path in named:
        if not path.is_file():
            raise UsageError(f"No encuentro el archivo de términos privados: {path}")
    return named


def parse_allow(text: str) -> list[Allow]:
    """Lines `<path-glob><TAB><regex>`; `#` comments and blank lines are ignored."""
    entries: list[Allow] = []
    for number, raw in enumerate(text.splitlines(), start=1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        glob, sep, regex = raw.partition("\t")
        if not sep or not glob or not regex:
            raise UsageError(f"{ALLOW_FILE}:{number}: usa `<ruta-glob><TAB><regex>`")
        entries.append(Allow(glob, re.compile(regex)))
    return entries


def is_allowed(path: str, text: str, allow: Sequence[Allow]) -> bool:
    return any(fnmatch.fnmatchcase(path, a.glob) and a.pattern.search(text) for a in allow)


# --- matching ------------------------------------------------------------------------------------


def redact(text: str) -> str:
    """Replace every secret-shaped substring with its first chars + an ellipsis."""
    for rule in SECRET_RULES:
        text = rule.pattern.sub(lambda m: m.group(0)[:REDACT_KEEP] + "…", text)
    return text


def match_line(
    path: str, line_no: int, text: str, rules: Sequence[Rule], allow: Sequence[Allow]
) -> list[Hit]:
    if is_allowed(path, text, allow):
        return []
    hits: list[Hit] = []
    for rule in rules:
        found = rule.pattern.search(text)
        if found is None:
            continue
        excerpt = found.group(0)[:REDACT_KEEP] + "…" if rule.secret else redact(text.strip())[:EXCERPT_MAX]
        hits.append(Hit(path, line_no, rule.name, excerpt))
    return hits


# --- git ------------------------------------------------------------------------------------------


def git(root: Path, *args: str) -> str:
    cmd = ["git", "-c", "core.quotepath=off", "-C", str(root), *args]
    proc = subprocess.run(cmd, capture_output=True, check=False)
    if proc.returncode != 0:
        raise UsageError(f"git {' '.join(args)} falló: {proc.stderr.decode('utf-8', 'replace').strip()}")
    return proc.stdout.decode("utf-8", "replace")


def repo_root(cwd: Path) -> Path:
    try:
        return Path(git(cwd, "rev-parse", "--show-toplevel").strip())
    except (UsageError, OSError) as exc:
        raise UsageError(f"Esto no es un repositorio git: {cwd}") from exc


def check_ref(root: Path, ref: str) -> None:
    try:
        git(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    except UsageError as exc:
        raise UsageError(f"No existe la referencia git `{ref}` (¿hiciste `git fetch`?)") from exc


def _split_z(out: str) -> list[str]:
    return [p for p in out.split("\0") if p]


def untracked_files(root: Path) -> list[str]:
    return _split_z(git(root, "ls-files", "-z", "--others", "--exclude-standard"))


def tree_files(root: Path) -> list[str]:
    return sorted(set(_split_z(git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"))))


def _diff_path(header: str) -> str | None:
    """`+++ b/path` -> path; `+++ /dev/null` (a deletion) -> None."""
    target = header[4:].rstrip("\n")
    if target == "/dev/null":
        return None
    if target.startswith('"') and target.endswith('"'):  # git quotes paths with tabs/quotes/newlines
        target = target[1:-1].encode("latin-1", "backslashreplace").decode("unicode_escape")
    return target[2:] if target.startswith("b/") else target


def added_lines(diff: str) -> Iterator[tuple[str, int, str]]:
    """Yield (path, line number in the new file, text) for every `+` line of a -U0 diff."""
    path: str | None = None
    line_no = 0
    for raw in diff.splitlines():
        if raw.startswith("+++ "):
            path = _diff_path(raw)
        elif raw.startswith("@@"):
            found = re.search(r"\+(\d+)", raw)
            line_no = int(found.group(1)) if found else 0
        elif raw.startswith("+") and path is not None:
            yield path, line_no, raw[1:]
            line_no += 1


# --- files ----------------------------------------------------------------------------------------


def read_text(path: Path) -> str | None:
    """File text, or None for binaries (NUL in the first 8 KB, or not UTF-8) and vanished files."""
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if b"\0" in data[:BINARY_SNIFF_BYTES]:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


@dataclass(frozen=True)
class Scan:
    root: Path
    rules: tuple[Rule, ...]
    allow: tuple[Allow, ...]
    skip: frozenset[str]  # repo-relative paths never scanned (the allowlist and terms files)

    def path_hits(self, rel: str) -> list[Hit]:
        return match_line(rel, 0, rel, self.rules, self.allow)

    def whole_file(self, rel: str) -> list[Hit]:
        if rel in self.skip:
            return []
        text = read_text(self.root / rel)
        hits = self.path_hits(rel)
        if text is not None:
            for number, line in enumerate(text.splitlines(), start=1):
                hits.extend(match_line(rel, number, line, self.rules, self.allow))
        return hits

    def diff(self, ref: str) -> list[Hit]:
        check_ref(self.root, ref)
        out = git(self.root, "diff", "--no-color", "--no-ext-diff", "--no-renames", "-U0", ref, "--", ".")
        hits: list[Hit] = []
        seen: set[str] = set()
        for rel, number, line in added_lines(out):
            if rel in self.skip or read_text(self.root / rel) is None:
                continue
            if rel not in seen:
                seen.add(rel)
                hits.extend(self.path_hits(rel))
            hits.extend(match_line(rel, number, line, self.rules, self.allow))
        for rel in untracked_files(self.root):
            hits.extend(self.whole_file(rel))
        return hits

    def tree(self) -> list[Hit]:
        return [hit for rel in tree_files(self.root) for hit in self.whole_file(rel)]


# --- CLI ------------------------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m tools.leak_scan",
        description=(
            "Busca secretos, rutas privadas y términos privados antes de publicar. "
            "Sin --diff ni --tree corre ambos."
        ),
    )
    p.add_argument(
        "--diff",
        nargs="?",
        const=DEFAULT_REF,
        metavar="REF",
        help=f"solo líneas añadidas vs REF (por defecto {DEFAULT_REF}) + archivos nuevos sin seguimiento",
    )
    p.add_argument(
        "--tree",
        action="store_true",
        help="todos los archivos con seguimiento y sin seguimiento (no ignorados)",
    )
    p.add_argument(
        "--terms",
        action="append",
        metavar="FILE",
        help=f"archivo de términos privados (si no: ${TERMS_ENV} o {DEFAULT_TERMS})",
    )
    p.add_argument(
        "--allow",
        metavar="FILE",
        help=f"lista de excepciones (por defecto {DEFAULT_ALLOW}, o {ALLOW_FILE} en la raíz)",
    )
    return p


def _relative_to_root(root: Path, paths: Iterable[Path]) -> frozenset[str]:
    rels: set[str] = set()
    for path in paths:
        try:
            rels.add(path.resolve().relative_to(root.resolve()).as_posix())
        except ValueError:
            continue  # outside the repo: nothing to skip
    return frozenset(rels)


def load_scan(root: Path, terms_arg: Sequence[str] | None, allow_arg: str | None) -> Scan:
    terms_files = find_terms_files(terms_arg)
    if not terms_files:
        print(
            f"Aviso: no hay archivo de términos privados ({DEFAULT_TERMS} o ${TERMS_ENV}); "
            "solo reviso secretos, rutas y correos.",
            file=sys.stderr,
        )
    if allow_arg:
        allow_path = Path(allow_arg)
    else:
        allow_path = DEFAULT_ALLOW if DEFAULT_ALLOW.is_file() else root / ALLOW_FILE
    if allow_arg and not allow_path.is_file():
        raise UsageError(f"No encuentro la lista de excepciones: {allow_path}")
    allow = parse_allow(allow_path.read_text(encoding="utf-8")) if allow_path.is_file() else []
    rules = list(BUILTIN_RULES)
    for path in terms_files:
        rules.extend(parse_terms(path.read_text(encoding="utf-8")))
    return Scan(root, tuple(rules), tuple(allow), _relative_to_root(root, [allow_path, *terms_files]))


def run(args: argparse.Namespace, cwd: Path) -> dict[str, object]:
    root = repo_root(cwd)
    scan = load_scan(root, args.terms, args.allow)
    both = args.diff is None and not args.tree
    modes: list[str] = []
    hits: set[Hit] = set()
    if args.diff is not None or both:
        modes.append("diff")
        hits.update(scan.diff(args.diff or DEFAULT_REF))
    if args.tree or both:
        modes.append("tree")
        hits.update(scan.tree())
    ordered = sorted(hits, key=lambda h: (h.file, h.line, h.rule, h.excerpt))
    return {"ok": not ordered, "mode": "+".join(modes), "hits": [asdict(h) for h in ordered]}


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        report = run(args, Path.cwd())
    except UsageError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return EXIT_CLEAN if report["ok"] else EXIT_HITS


if __name__ == "__main__":
    sys.exit(main())
