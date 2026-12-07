"""Where is this creator in the first-time path? Read from their files, nothing stored.

  python3 tools/progreso.py     → JSON: the 5 steps, which are done, and the next command

Standard library only (works before setup). /empezar and CLAUDE.md use it to guide the person.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools import doctor  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE_SCRIPTS = {"000-plantilla.md", "001-que-es-un-llm.md", "_TEMPLATE.md"}

STEPS = [
    ("instalar", "Instalar Escenai en tu computador", "/instalar"),
    ("serie", "Tu serie: tema, audiencia, lo que ofreces y tu CTA", "/mi-serie"),
    ("estilo", "Tu estilo: fondo, colores, fuentes y subtítulos", "/mi-estilo"),
    ("guion", "Tu primer guion", "/guion"),
    ("video", "Tu primer video", "/make-video scripts/<tu-guion>.md"),
]


def _yaml_value(path: Path, key: str) -> str:
    """Top-level `key: value` without needing PyYAML (may not be installed yet)."""
    if not path.exists():
        return ""
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(rf"^{re.escape(key)}:\s*(.*?)\s*(#.*)?$", line)
        if m:
            return m.group(1).strip().strip('"').strip("'")
    return ""


def done(root: Path = ROOT) -> dict[str, bool]:
    installed = all(i.ok for i in doctor.report() if i.key != "updates")
    own_scripts = [
        p for p in (root / "scripts").glob("[0-9][0-9][0-9]-*.md") if p.name not in EXAMPLE_SCRIPTS
    ]
    videos = [p for p in (root / "output").glob("*/final_v*.mp4") if p.parent.name != "000-plantilla"]
    return {
        "instalar": installed,
        "serie": bool(_yaml_value(root / "series" / "serie.yaml", "tema")),
        "estilo": _yaml_value(root / "series" / "estilo.yaml", "confirmado").lower() == "true",
        "guion": bool(own_scripts),
        "video": bool(videos),
    }


def status(root: Path = ROOT) -> dict[str, object]:
    d = done(root)
    steps = [
        {"paso": i + 1, "clave": k, "que": que, "comando": cmd, "hecho": d[k]}
        for i, (k, que, cmd) in enumerate(STEPS)
    ]
    nxt = next((s for s in steps if not s["hecho"]), None)
    return {"completo": nxt is None, "siguiente": nxt, "pasos": steps}


def main() -> int:
    print(json.dumps(status(), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
