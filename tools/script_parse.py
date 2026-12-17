"""Parse an approved script (scripts/NNN-slug.md) into typed scenes + a pre-flight report.

python -m tools.script_parse scripts/000-plantilla.md --out videos/000-plantilla
  → script.json (episode + scenes), lines.json ([{id, text}] for tools.tts_elevenlabs)
  → prints the check report; exit 1 when the script has blocking problems.
The mode (tools/modos.py) comes from the script's `modo:` front matter, else series/estilo.yaml, else animado;
it sets the VOZ word limit, the allowed TOMA: shot types and whether the last scene needs LOOP:.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, ValidationError
from pydantic.main import IncEx

from tools import estilo
from tools.modos import DEFAULT_MODO, HOOK_PATTERNS, MODOS, ModoSpec, get_modo, resolve
from tools.serie import load as load_serie

SCENE_HEADER = re.compile(r"^##\s+Escena\s+(\d+)\s*[—–-]\s*(.+?)\s*$")
HANDLE = re.compile(r"@\w+")  # the @handle is on screen only, never spoken
FIELD = re.compile(r"^(VOZ|VISUAL|PANTALLA|TOMA|LOOP):\s*(.*)$")


class Scene(BaseModel):
    n: int
    id: str
    title: str
    voz: str = Field(min_length=1)
    visual: str = ""
    pantalla: str = ""
    toma: str = ""  # cine: shot type first (broll, 3d, anim, personaje, mix), then free notes
    loop: str = ""  # cine, last scene: how the final frame returns to scene 1

    @property
    def words(self) -> int:
        return len(self.voz.split())


class Episode(BaseModel):
    id: str
    slug: str
    titulo: str
    nivel: int | None = None  # optional: only series organised in levels use it
    episodio_siguiente: str = ""
    modo: str = ""  # front matter override of series/estilo.yaml; "" = not set by the script
    hook_pattern: str = ""  # optional, one of tools.modos.HOOK_PATTERNS (docs/ganchos.md)
    scenes: list[Scene]

    @property
    def ep(self) -> str:
        return f"{self.id}-{self.slug}"


class Report(BaseModel):
    words_total: int
    scenes: int
    blocking: list[str]
    warnings: list[str]


def parse(text: str) -> Episode:
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        raise ValueError("missing YAML front matter (--- ... ---)")
    meta = yaml.safe_load(m.group(1))
    scenes: list[dict[str, object]] = []
    for raw in text[m.end() :].splitlines():
        line = raw.strip()
        if h := SCENE_HEADER.match(line):
            n = int(h.group(1))
            scenes.append({"n": n, "id": f"s{n:02d}", "title": h.group(2)})
        elif (f := FIELD.match(line)) and scenes:
            scenes[-1][f.group(1).lower()] = f.group(2).strip()
    return Episode(
        id=str(meta["id"]),
        slug=str(meta["slug"]),
        titulo=str(meta["titulo"]),
        nivel=int(meta["nivel"]) if meta.get("nivel") not in (None, "") else None,
        episodio_siguiente=str(meta.get("episodio_siguiente") or ""),
        modo=get_modo(meta["modo"]).name if meta.get("modo") else "",
        hook_pattern=str(meta.get("hook_pattern") or "").strip(),
        scenes=[Scene.model_validate(s) for s in scenes],
    )


def check(
    ep: Episode,
    is_smoke_test: bool = False,
    target: tuple[int, int] | None = None,
    modo: ModoSpec = MODOS[DEFAULT_MODO],
) -> Report:
    blocking: list[str] = []
    warnings: list[str] = []
    if not ep.scenes:
        blocking.append("no scenes found (## Escena N — Título)")
    for s in ep.scenes:
        if HANDLE.search(s.voz):
            blocking.append(f"Escena {s.n}: VOZ says the handle; say a plain CTA, e.g. 'Sígueme aquí'")
        if s.words > modo.max_words_per_voz:
            suffix = "" if modo.name == DEFAULT_MODO else f", modo {modo.name}"
            warnings.append(f"Escena {s.n}: VOZ has {s.words} words (> {modo.max_words_per_voz}{suffix})")
        if modo.tomas and s.toma and s.toma.split()[0].lower() not in modo.tomas:
            warnings.append(f"Escena {s.n}: TOMA '{s.toma}' is not one of {', '.join(modo.tomas)}")
        if not s.visual:
            blocking.append(f"Escena {s.n}: missing VISUAL")
    total = sum(s.words for s in ep.scenes)
    lo, hi = target or load_serie().target_words
    if not is_smoke_test and not lo <= total <= hi:
        warnings.append(
            f"{total} words total; target {lo}–{hi} "
            f"(≈ {round(lo / 2.5)}–{round(hi / 2.5)} s, series/serie.yaml)"
        )
    if ep.hook_pattern and ep.hook_pattern not in HOOK_PATTERNS:
        warnings.append(
            f"hook_pattern '{ep.hook_pattern}' is not one of {', '.join(HOOK_PATTERNS)} (docs/ganchos.md)"
        )
    if not is_smoke_test and modo.loop_ending and ep.scenes and not ep.scenes[-1].loop:
        warnings.append(f"modo {modo.name} ends in a loop: add LOOP: to the last scene (docs/ganchos.md)")
    return Report(words_total=total, scenes=len(ep.scenes), blocking=blocking, warnings=warnings)


def estilo_modo(path: Path | None = None) -> str:
    """The series-wide mode from series/estilo.yaml; a missing or unreadable file means animado.

    The parser never depended on estilo.yaml before cine existed, so a broken estilo must not start
    blocking scripts; `python -m tools.estilo check` is where that file gets validated.
    """
    try:
        return estilo.load(path or estilo.ESTILO).modo
    except FileNotFoundError:
        return DEFAULT_MODO
    except (ValidationError, yaml.YAMLError) as err:
        print(
            f"aviso: series/estilo.yaml no es válido ({type(err).__name__}); uso modo animado",
            file=sys.stderr,
        )
        return DEFAULT_MODO


def dump(ep: Episode) -> str:
    """script.json without empty optional fields, so animado episodes are byte-identical to before cine."""
    exclude: dict[str, IncEx | bool] = {k: True for k in ("modo", "hook_pattern") if not getattr(ep, k)}
    empty: dict[int, IncEx | bool] = {}
    for i, s in enumerate(ep.scenes):
        if keys := {k for k in ("toma", "loop") if not getattr(s, k)}:
            empty[i] = keys
    exclude["scenes"] = empty
    return ep.model_dump_json(indent=1, exclude=exclude)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="script_parse")
    ap.add_argument("script", type=Path)
    ap.add_argument("--out", type=Path, required=True, help="episode HyperFrames project dir")
    args = ap.parse_args(argv)
    try:
        ep = parse(args.script.read_text(encoding="utf-8"))
    except ValueError as err:  # e.g. an unknown `modo:`: report it like any blocker, not as a traceback
        print(Report(words_total=0, scenes=0, blocking=[str(err)], warnings=[]).model_dump_json(indent=1))
        return 1
    modo = resolve(ep.modo, estilo_modo())
    # script.json records the resolved mode (captions/qa read it) only when it is not the default
    ep = ep.model_copy(update={"modo": "" if modo.name == DEFAULT_MODO else modo.name})
    report = check(ep, is_smoke_test=ep.id == "000", modo=modo)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "script.json").write_text(dump(ep), encoding="utf-8")
    lines = [{"id": s.id, "text": s.voz} for s in ep.scenes]
    (args.out / "lines.json").write_text(json.dumps(lines, ensure_ascii=False, indent=1), encoding="utf-8")
    print(report.model_dump_json(indent=1))
    return 1 if report.blocking else 0


if __name__ == "__main__":
    sys.exit(main())
