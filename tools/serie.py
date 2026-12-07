"""Your series as data: series/serie.yaml (topic, audience, offer, CTA, format). The prose lives in BIBLE.md.

  python -m tools.serie check      # validate + show the targets the script checker will use

Tools read only what they need (episode length, CTA); /guion and /make-video read BIBLE.md for the rest.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
SERIE = ROOT / "series" / "serie.yaml"

# words of narration per format (≈ 150 spoken words / minute) and scenes
FORMATS: dict[str, dict[str, tuple[int, int]]] = {
    "corto": {"palabras": (70, 120), "escenas": (6, 10)},  # ≈ 30–45 s
    "medio": {"palabras": (150, 230), "escenas": (10, 16)},  # ≈ 60–90 s
    "largo": {"palabras": (300, 380), "escenas": (18, 26)},  # ≈ 2–2.5 min
}
MAX_WORDS_PER_VOZ = 20


class Oferta(BaseModel):
    que_vendes: str = ""  # "comunidad para formar setters de citas de ventas"
    para_quien: str = ""
    cta_hablado: str = "Sígueme aquí para más."  # the voice says this (never the @handle)
    cta_pantalla: str = "@tu_usuario"  # on screen only
    palabra_clave: str = ""  # "comenta SETTER y te envío…" (optional lead keyword)


class Serie(BaseModel):
    nombre: str = "Mi serie"
    tema: str = ""
    audiencia: str = ""
    idioma: str = "es"
    formato: Literal["corto", "medio", "largo"] = "largo"
    estructura: Literal["niveles", "pilares", "libre"] = "libre"
    oferta: Oferta = Oferta()

    @property
    def target_words(self) -> tuple[int, int]:
        return FORMATS[self.formato]["palabras"]

    @property
    def target_scenes(self) -> tuple[int, int]:
        return FORMATS[self.formato]["escenas"]


def load(path: Path = SERIE) -> Serie:
    if not path.exists():
        return Serie()
    return Serie.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")) or {})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["check"])
    ap.add_argument("--file", type=Path, default=SERIE)
    a = ap.parse_args(argv)
    s = load(a.file)
    lo, hi = s.target_words
    print(
        json.dumps(
            {
                "ok": True,
                "nombre": s.nombre,
                "formato": s.formato,
                "palabras": [lo, hi],
                "escenas": list(s.target_scenes),
                "segundos": [round(lo / 2.5), round(hi / 2.5)],
                "cta_hablado": s.oferta.cta_hablado,
            },
            ensure_ascii=False,
            indent=1,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
