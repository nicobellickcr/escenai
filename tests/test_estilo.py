"""series/estilo.yaml → CSS: presets, overrides, contrast, idempotent apply."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from tools import estilo


def write(tmp: Path, data: dict[str, object]) -> Path:
    p = tmp / "estilo.yaml"
    p.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return p


@pytest.mark.parametrize("preset", list(estilo.DEFAULTS))
def test_every_preset_is_readable_and_complete(preset: str) -> None:
    e = estilo.Estilo.model_validate({"fondo": preset})
    assert estilo.warnings(e) == [], preset
    css = estilo.css(e)
    assert "--accent:" in css and "#bg {" in css and css.count("@font-face") >= 2
    _, fnt, _ = estilo.resolved(e)
    assert {fnt.titulos, fnt.cuerpo, fnt.mono} <= set(estilo.FONTS)


def test_overrides_beat_preset(tmp_path: Path) -> None:
    pal = {
        "fondo": "#101010",
        "superficie": "#202020",
        "texto": "#fafafa",
        "texto_suave": "#bbbbbb",
        "acento": "#ff00aa",
        "acento_2": "#00ffaa",
    }
    e = estilo.load(
        write(
            tmp_path,
            {"fondo": "pizarra", "paleta": pal, "subtitulos": {"resaltado": "caja", "mayusculas": True}},
        )
    )
    css = estilo.css(e)
    assert "--accent: #ff00aa;" in css and "--cap-mode: caja;" in css and "--cap-transform: uppercase;" in css
    assert '"Caveat"' in css  # fonts still from the pizarra preset


def test_low_contrast_is_flagged() -> None:
    pal = estilo.Paleta(
        fondo="#ffffff",
        superficie="#ffffff",
        texto="#eeeeee",
        texto_suave="#cccccc",
        acento="#ffff00",
        acento_2="#00ffff",
    )
    w = estilo.warnings(estilo.Estilo(paleta=pal))
    assert any("texto" in x for x in w) and any("acento" in x for x in w)


def test_bad_hex_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        estilo.load(
            write(
                tmp_path,
                {
                    "paleta": {
                        "fondo": "red",
                        "superficie": "#000000",
                        "texto": "#ffffff",
                        "texto_suave": "#ffffff",
                        "acento": "#ffffff",
                        "acento_2": "#ffffff",
                    }
                },
            )
        )


def test_apply_is_idempotent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fonts = tmp_path / "fonts"
    fonts.mkdir()
    monkeypatch.setattr(estilo, "FONT_DIR", fonts)
    e = estilo.Estilo(fondo="neon")
    _, fnt, _ = estilo.resolved(e)
    for fam in {fnt.titulos, fnt.cuerpo, fnt.mono}:
        (fonts / estilo.font_file(estilo.FONTS[fam][0][0])).write_bytes(b"ttf")
    proj = tmp_path / "ep"
    proj.mkdir()
    (proj / "index.html").write_text("<html><head><style>:root{}</style></head></html>", encoding="utf-8")
    estilo.apply(e, proj)
    estilo.apply(e, proj)
    html = (proj / "index.html").read_text(encoding="utf-8")
    assert html.count(estilo.MARK_START) == 1 and "#22d3ee" in html
    assert (proj / "assets" / "fonts" / estilo.font_file(estilo.FONTS[fnt.titulos][0][0])).exists()


def test_font_file_names_are_url_safe() -> None:
    assert estilo.font_file("ofl/inter/Inter[opsz,wght].ttf") == "Interopszwght.ttf"


def test_starter_estilo_file_is_valid() -> None:
    e = estilo.load(estilo.ROOT / "series" / "estilo.yaml")
    assert estilo.warnings(e) == []
