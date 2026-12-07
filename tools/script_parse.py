"""Parse an approved script (scripts/NNN-slug.md) into typed scenes + a pre-flight report.

python -m tools.script_parse scripts/000-plantilla.md --out videos/000-plantilla
  → script.json (episode + scenes), lines.json ([{id, text}] for tools.tts_elevenlabs)
  → prints the check report; exit 1 when the script has blocking problems.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from tools.serie import MAX_WORDS_PER_VOZ
from tools.serie import load as load_serie

SCENE_HEADER = re.compile(r"^##\s+Escena\s+(\d+)\s*[—–-]\s*(.+?)\s*$")
HANDLE = re.compile(r"@\w+")  # the @handle is on screen only, never spoken
FIELD = re.compile(r"^(VOZ|VISUAL|PANTALLA):\s*(.*)$")


class Scene(BaseModel):
    n: int
    id: str
    title: str
    voz: str = Field(min_length=1)
    visual: str = ""
    pantalla: str = ""

    @property
    def words(self) -> int:
        return len(self.voz.split())


class Episode(BaseModel):
    id: str
    slug: str
    titulo: str
    nivel: int | None = None  # optional: only series organised in levels use it
    episodio_siguiente: str = ""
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
        scenes=[Scene.model_validate(s) for s in scenes],
    )


def check(ep: Episode, is_smoke_test: bool = False, target: tuple[int, int] | None = None) -> Report:
    blocking: list[str] = []
    warnings: list[str] = []
    if not ep.scenes:
        blocking.append("no scenes found (## Escena N — Título)")
    for s in ep.scenes:
        if HANDLE.search(s.voz):
            blocking.append(f"Escena {s.n}: VOZ says the handle; say a plain CTA, e.g. 'Sígueme aquí'")
        if s.words > MAX_WORDS_PER_VOZ:
            warnings.append(f"Escena {s.n}: VOZ has {s.words} words (> {MAX_WORDS_PER_VOZ})")
        if not s.visual:
            blocking.append(f"Escena {s.n}: missing VISUAL")
    total = sum(s.words for s in ep.scenes)
    lo, hi = target or load_serie().target_words
    if not is_smoke_test and not lo <= total <= hi:
        warnings.append(
            f"{total} words total; target {lo}–{hi} "
            f"(≈ {round(lo / 2.5)}–{round(hi / 2.5)} s, series/serie.yaml)"
        )
    return Report(words_total=total, scenes=len(ep.scenes), blocking=blocking, warnings=warnings)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="script_parse")
    ap.add_argument("script", type=Path)
    ap.add_argument("--out", type=Path, required=True, help="episode HyperFrames project dir")
    args = ap.parse_args(argv)
    ep = parse(args.script.read_text(encoding="utf-8"))
    report = check(ep, is_smoke_test=ep.id == "000")
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "script.json").write_text(ep.model_dump_json(indent=1), encoding="utf-8")
    lines = [{"id": s.id, "text": s.voz} for s in ep.scenes]
    (args.out / "lines.json").write_text(json.dumps(lines, ensure_ascii=False, indent=1), encoding="utf-8")
    print(report.model_dump_json(indent=1))
    return 1 if report.blocking else 0


if __name__ == "__main__":
    sys.exit(main())
