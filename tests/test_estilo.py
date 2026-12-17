"""series/estilo.yaml → CSS: presets, overrides, contrast, idempotent apply."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from tools import estilo
from tools.modos import MODOS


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


# --- modo cine (goldens captured before cine existed: animado must stay byte-identical) ---------
GOLDEN = Path(__file__).parent / "golden"
OLD_PRESETS = ["minimal", "espacio", "pizarra", "pizarra-blanca", "cuaderno", "papel", "neon", "cuadricula"]


@pytest.mark.parametrize("preset", OLD_PRESETS)
def test_animado_css_and_brief_match_golden(preset: str) -> None:
    golden = json.loads((GOLDEN / "estilo_presets.json").read_text(encoding="utf-8"))[preset]
    e = estilo.Estilo.model_validate({"fondo": preset})
    assert estilo.css(e) == golden["css"]
    assert estilo.brief(e) == golden["brief"]


def test_noche_preset_reads_well_and_ships_with_vendored_fonts() -> None:
    e = estilo.Estilo(fondo="noche")
    _, fnt, desc = estilo.resolved(e)
    assert fnt.titulos == "Space Grotesk" and "cine" in desc
    assert estilo.warnings(e) == []


def test_noche_cine_css_and_brief_match_golden() -> None:
    """Pins the public noche look so a palette change is always a deliberate, reviewed diff."""
    golden = json.loads((GOLDEN / "estilo_noche_cine.json").read_text(encoding="utf-8"))
    e = estilo.Estilo(fondo="noche", modo="cine")
    assert estilo.css(e) == golden["css"]
    assert estilo.brief(e) == golden["brief"]


def test_cine_aliases_only_in_cine() -> None:
    animado = estilo.css(estilo.Estilo(fondo="minimal"))
    cine = estilo.css(estilo.Estilo(fondo="minimal", modo="cine"))
    assert "--cn-" not in animado
    for var in ("--cn-noche", "--cn-fondo", "--cn-superficie", "--cn-texto", "--cn-suave", "--cn-ok"):
        assert f"{var}:" in cine
    pal, _, _ = estilo.resolved(estilo.Estilo(fondo="minimal"))
    assert f"--cn-frio: {pal.acento_2};" in cine and f"--cn-calido: {pal.acento};" in cine
    assert cine.index("--cn-noche") < cine.index(estilo.MARK_END)  # inside the generated block
    assert cine.startswith(animado.removesuffix(estilo.MARK_END))  # cine only appends


def test_cn_noche_is_the_background_pushed_toward_black() -> None:
    assert estilo.darken("#0B1324", 0.4) == "#070b16"  # matches the template fallback
    assert estilo.darken("#ffffff", 0.0) == "#ffffff" and estilo.darken("#ffffff", 1.0) == "#000000"


def test_brief_mentions_cine_guides_only_in_cine() -> None:
    assert "templates/cine/README.md" not in estilo.brief(estilo.Estilo())
    b = estilo.brief(estilo.Estilo(modo="cine"))
    assert "templates/cine/README.md" in b and "docs/cine.md" in b


def _cine_tree(root: Path) -> Path:
    assets = root / "cine" / "assets"
    (assets / "vendor").mkdir(parents=True)
    (assets / "cine.js").write_text("// v1", encoding="utf-8")
    (assets / "cine3d.js").write_text("// 3d v1", encoding="utf-8")
    (assets / "vendor" / "three.min.js").write_text("// three", encoding="utf-8")
    (assets / "shot_hook.js").write_text("// starter", encoding="utf-8")
    return root / "cine"


def _project(tmp: Path, monkeypatch: pytest.MonkeyPatch, e: estilo.Estilo) -> Path:
    fonts = tmp / "fonts"
    fonts.mkdir()
    monkeypatch.setattr(estilo, "FONT_DIR", fonts)
    _, fnt, _ = estilo.resolved(e)
    for fam in {fnt.titulos, fnt.cuerpo, fnt.mono}:
        (fonts / estilo.font_file(estilo.FONTS[fam][0][0])).write_bytes(b"ttf")
    proj = tmp / "ep"
    proj.mkdir()
    (proj / "index.html").write_text("<html><head><style>:root{}</style></head></html>", encoding="utf-8")
    return proj


def test_apply_in_cine_copies_runtime_and_keeps_member_edits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cine_dir = _cine_tree(tmp_path)
    monkeypatch.setattr(estilo, "CINE_DIR", cine_dir)
    e = estilo.Estilo(fondo="noche")
    proj = _project(tmp_path, monkeypatch, e)
    estilo.apply(e, proj, MODOS["cine"])
    assets = proj / "assets"
    assert (assets / "cine.js").read_text(encoding="utf-8") == "// v1"
    assert (assets / "vendor" / "three.min.js").exists() and (assets / "shot_hook.js").exists()
    assert "--cn-noche" in (proj / "index.html").read_text(encoding="utf-8")

    (assets / "shot_hook.js").write_text("// my hook", encoding="utf-8")  # member edited the starter
    (cine_dir / "assets" / "cine.js").write_text("// v2", encoding="utf-8")  # engine update
    estilo.apply(e, proj, MODOS["cine"])
    html = (proj / "index.html").read_text(encoding="utf-8")
    assert html.count(estilo.MARK_START) == 1  # idempotent
    assert (assets / "cine.js").read_text(encoding="utf-8") == "// v2"
    assert (assets / "shot_hook.js").read_text(encoding="utf-8") == "// my hook"


def test_apply_in_animado_never_touches_cine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(estilo, "CINE_DIR", tmp_path / "nope")
    e = estilo.Estilo(fondo="minimal")
    proj = _project(tmp_path, monkeypatch, e)
    estilo.apply(e, proj)
    assert not (proj / "assets" / "cine.js").exists()
    assert "--cn-" not in (proj / "index.html").read_text(encoding="utf-8")


def test_apply_cine_without_template_explains_in_spanish(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(estilo, "CINE_DIR", tmp_path / "nope")
    e = estilo.Estilo(fondo="noche", modo="cine")
    proj = _project(tmp_path, monkeypatch, e)
    with pytest.raises(SystemExit, match="plantilla cine"):
        estilo.apply(e, proj)


def test_apply_modo_prefers_flag_then_script_then_estilo(tmp_path: Path) -> None:
    e = estilo.Estilo(modo="cine")
    assert estilo.apply_modo(e, tmp_path, None).name == "cine"  # no script.json: estilo decides
    (tmp_path / "script.json").write_text("{}", encoding="utf-8")
    assert estilo.apply_modo(e, tmp_path, None).name == "animado"  # parsed episode decides
    assert estilo.apply_modo(e, tmp_path, "cine").name == "cine"


def test_modo_key_is_optional_and_validated(tmp_path: Path) -> None:
    assert estilo.load(write(tmp_path, {"fondo": "neon"})).modo == "animado"
    assert estilo.load(write(tmp_path, {"modo": "cine"})).modo == "cine"
    with pytest.raises(ValueError):
        estilo.load(write(tmp_path, {"modo": "documental"}))
