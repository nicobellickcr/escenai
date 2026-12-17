"""Video modes: the single source of truth for what changes between `animado` and `cine`.

The mode is chosen in series/estilo.yaml (`modo:`) and can be overridden per script in front matter
(`modo:`); nothing set = `animado`, which is exactly the behaviour every member had before cine existed.
Parser limits, caption grouping, the template shell, the guide and the QA rules all read from here.
Pure data plus one tiny reader (project_modo); no other I/O.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal, get_args

from pydantic import BaseModel

from tools.serie import MAX_WORDS_PER_VOZ

ModoName = Literal["animado", "cine"]
DEFAULT_MODO: ModoName = "animado"

# Hook openings a script can declare in front matter (`hook_pattern:`); explained in docs/ganchos.md.
HOOK_PATTERNS: tuple[str, ...] = (
    "antes_despues",
    "paradoja",
    "que_pasa_cuando",
    "tu_problema",
    "mito",
    "secreto_a_la_vista",
    "reto",
    "escala",
)


class ModoSpec(BaseModel, frozen=True):
    name: ModoName  # the key members write in estilo.yaml / front matter
    label: str  # Spanish name shown by `tools.estilo presets`
    shell: str  # repo-relative template the episode project starts from
    guia: str  # repo-relative guide the scene builders follow
    max_words_per_voz: int  # one VOZ line longer than this warns (cine cuts faster, so shorter lines)
    caption_max_words: int  # caption group size in words
    caption_max_chars: int  # caption group width; cine's heavier display font fits fewer characters
    tomas: tuple[str, ...]  # allowed first word of TOMA: (empty = TOMA is not used in this mode)
    loop_ending: bool  # last scene must say how it joins scene 1 (LOOP:); QA fails a broken loop seam
    blank_seam_check: bool  # flat frames at cuts fail QA; cine cuts through near-black on purpose
    frame_checks: bool  # QA compares frame 0 / 1 s / last frame (hook motion + loop seam); needs ffmpeg
    dead_air_s: float  # a frozen picture longer than this fails QA (cine keeps the eye busier)


MODOS: dict[ModoName, ModoSpec] = {
    "animado": ModoSpec(
        name="animado",
        label="Animado (escenas ilustradas con tu estilo)",
        shell="templates/shell.html",
        guia="series/design.md",
        max_words_per_voz=MAX_WORDS_PER_VOZ,
        caption_max_words=4,
        caption_max_chars=26,
        tomas=(),
        loop_ending=False,
        blank_seam_check=True,
        frame_checks=False,
        dead_air_s=2.5,
    ),
    "cine": ModoSpec(
        name="cine",
        label="Cine (tomas reales, 3D y cortes rápidos que cierran en loop)",
        shell="templates/cine/index.html",
        guia="templates/cine/README.md",
        max_words_per_voz=16,
        # 2-4 words; a heavy display font at ~60 px fits ~22 characters inside the 768 px safe band
        caption_max_words=4,
        caption_max_chars=22,
        tomas=("broll", "3d", "anim", "personaje", "mix"),
        loop_ending=True,
        blank_seam_check=False,
        frame_checks=True,
        dead_air_s=2.0,
    ),
}


def get_modo(name: object) -> ModoSpec:
    """Resolve a config value; None/empty means the default. Unknown names raise with the valid list."""
    key = str(name).strip().lower() if name else DEFAULT_MODO
    spec = next((s for s in MODOS.values() if s.name == key), None)
    if spec is None:
        valid = ", ".join(get_args(ModoName))
        raise ValueError(f"modo desconocido {name!r}; los modos válidos son: {valid}")
    return spec


def resolve(script_value: object, estilo_value: str) -> ModoSpec:
    """The script's front matter wins over series/estilo.yaml (one cine episode in an animado series)."""
    return get_modo(script_value) if script_value else get_modo(estilo_value)


def project_modo(project: Path, override: str | None) -> ModoSpec:
    """Mode of a built episode: `--modo` override, else <project>/script.json `modo`, else animado.

    script_parse writes `modo` only for non-default modes, so episodes built before cine existed
    (no key) keep reading as animado.
    """
    if override:
        return get_modo(override)
    script = project / "script.json"
    value = json.loads(script.read_text(encoding="utf-8")).get("modo") if script.exists() else None
    return get_modo(value)
