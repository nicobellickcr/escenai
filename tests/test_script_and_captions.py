from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools.captions import Word, drop_quiet, episode_words, group_words, render_html
from tools.modos import MODOS
from tools.script_parse import check, parse

ROOT = Path(__file__).resolve().parent.parent


# script parsing ----------------------------------------------------------------
def test_parses_template_script() -> None:
    ep = parse((ROOT / "scripts/_TEMPLATE.md").read_text(encoding="utf-8"))
    assert ep.ep == "000-plantilla" and len(ep.scenes) == 4
    assert ep.scenes[0].id == "s01" and ep.scenes[0].voz.startswith("La IA no lee palabras.")
    assert ep.scenes[2].pantalla == ""
    assert check(ep, is_smoke_test=True).blocking == []


def test_missing_visual_blocks() -> None:
    ep = parse("---\nid: '001'\nslug: x\ntitulo: T\nnivel: 1\n---\n## Escena 1 — A\nVOZ: Hola.\n")
    assert check(ep).blocking == ["Escena 1: missing VISUAL"]


def test_long_voz_and_short_episode_warn() -> None:
    long = " ".join(["palabra"] * 21)
    ep = parse(
        f"---\nid: '001'\nslug: x\ntitulo: T\nnivel: 1\n---\n## Escena 1 — A\nVOZ: {long}\nVISUAL: v\n"
    )
    w = check(ep).warnings
    assert any("21 words" in x for x in w) and any("target 300" in x for x in w)


# captions ------------------------------------------------------------------------
def words(spec: list[tuple[str, float, float]]) -> list[Word]:
    return [Word(text=t, start=s, end=e) for t, s, e in spec]


def test_offsets_each_scene_by_its_start() -> None:
    voices = [
        {"id": "s02", "words": [{"text": "b", "start": 0.0, "end": 0.2}]},
        {"id": "s01", "words": [{"text": "a", "start": 0.1, "end": 0.3}]},
    ]
    ws = episode_words(voices, {"s01": 0.0, "s02": 5.0})
    assert [(w.text, w.start) for w in ws] == [("a", 0.1), ("b", 5.0)]


def test_missing_schedule_entry_fails_loudly() -> None:
    with pytest.raises(KeyError):
        episode_words([{"id": "s09", "words": []}], {})


def test_groups_break_on_punctuation_pause_and_size() -> None:
    ws = words(
        [
            ("La", 0.0, 0.1),
            ("IA", 0.1, 0.3),
            ("no", 0.3, 0.4),
            ("lee.", 0.4, 0.6),
            ("Lee", 0.7, 0.8),
            ("pedacitos", 1.2, 1.6),  # pause before
            ("uno", 1.6, 1.7),
            ("dos", 1.7, 1.8),
            ("tres", 1.8, 1.9),
            ("cuatro", 1.9, 2.0),
            ("cinco", 2.0, 2.1),
        ]
    )
    gs = group_words(ws)
    assert [[w.text for w in g.words] for g in gs] == [
        ["La", "IA", "no", "lee."],
        ["Lee", "pedacitos", "uno", "dos"],  # the pause after a lone "Lee" does not split it off
        ["tres", "cuatro", "cinco"],
    ]
    assert gs[0].start == 0.1  # never at exactly 0 s
    assert all(a.end <= b.start for a, b in zip(gs, gs[1:], strict=False))  # one group at a time


def test_long_words_split_by_chars() -> None:
    gs = group_words(words([("inteligencia", 0, 1), ("artificial", 1, 2), ("generativa", 2, 3)]))
    assert all(sum(len(w.text) + 1 for w in g.words) <= 27 for g in gs)


def test_html_escapes_and_keeps_spelling() -> None:
    out = render_html(group_words(words([("LLM", 0.2, 0.5), ("<b>", 0.5, 0.7)])), 1.0)
    assert ">LLM<" in out and "&lt;b&gt;" in out and 'data-composition-id="captions"' in out


def test_small_tts_gaps_do_not_fragment_groups() -> None:
    """Regression: ElevenLabs leaves ~0.2 s gaps between words; captions must not flash 1 word."""
    ws = words(
        [("La", 0.0, 0.1), ("IA", 0.32, 0.6), ("no", 1.04, 1.15), ("lee", 1.2, 1.4), ("palabras.", 1.52, 2.0)]
    )
    gs = group_words(ws)
    assert all(len(g.words) >= 2 for g in gs)


def test_finalize_picks_next_free_version(tmp_path: Path) -> None:
    from tools.finalize import next_version

    assert next_version(tmp_path).name == "final_v1.mp4"
    (tmp_path / "final_v1.mp4").write_bytes(b"")
    assert next_version(tmp_path).name == "final_v2.mp4"


def test_finalize_spec_reads_vertical_config() -> None:
    from tools.finalize import load_spec

    s = load_spec()
    assert (s.width, s.height, s.fps, s.lufs) == (1080, 1920, 30, -14)


def test_quiet_range_drops_captions_that_duplicate_a_title() -> None:
    gs = group_words(words([("Por", 0.0, 0.2), ("eso.", 0.2, 0.5), ("la", 2.0, 2.2), ("ventana.", 2.2, 2.6)]))
    kept = drop_quiet(gs, [(1.9, 3.0)])
    assert [w.text for g in kept for w in g.words] == ["Por", "eso."]


def test_spoken_handle_blocks_the_script() -> None:
    from tools.script_parse import Episode, Scene, check

    ep = Episode(
        id="002",
        slug="x",
        titulo="t",
        nivel=1,
        scenes=[Scene(n=1, id="s01", title="t", voz="Sígueme en @mi_canal.", visual="v")],
    )
    assert any("handle" in b for b in check(ep, is_smoke_test=True).blocking)


def test_targets_follow_serie_format(tmp_path: Path) -> None:
    from tools import serie

    p = tmp_path / "serie.yaml"
    p.write_text("formato: corto\n", encoding="utf-8")
    assert serie.load(p).target_words == (70, 120)
    p.write_text("formato: medio\n", encoding="utf-8")
    assert serie.load(p).target_words == (150, 230)
    assert serie.load(tmp_path / "missing.yaml").target_words == (300, 380)


def test_nivel_is_optional_and_target_is_respected() -> None:
    text = (
        "---\nid: '005'\nslug: setter\ntitulo: Setter\n---\n\n"
        "## Escena 1 — Gancho\nVOZ: " + " ".join(["palabra"] * 18) + "\nVISUAL: Un chat.\n"
    )
    ep = parse(text)
    assert ep.nivel is None
    rep = check(ep, target=(10, 20))
    assert rep.warnings == [] and rep.blocking == []
    assert check(ep, target=(70, 120)).warnings  # too short for a corto


# --- modo cine (goldens captured before cine existed) -------------------------------------
GOLDEN = Path(__file__).parent / "golden"
CINE_HEAD = "---\nid: '010'\nslug: x\ntitulo: T\nmodo: cine\nhook_pattern: {hook}\n---\n"


def cine_script(last_loop: bool = True, toma: str = "broll pasillo", hook: str = "paradoja") -> str:
    body = (
        "## Escena 1 — Gancho\nVOZ: Una frase corta.\nVISUAL: v\nTOMA: 3d servidor\n"
        f"## Escena 2 — Cierre\nVOZ: Otra frase.\nVISUAL: v\nTOMA: {toma}\n"
    )
    return (
        CINE_HEAD.format(hook=hook)
        + body
        + ("LOOP: vuelve al servidor de la escena 1\n" if last_loop else "")
    )


def test_animado_script_json_matches_golden(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tools import estilo, script_parse

    monkeypatch.setattr(estilo, "ESTILO", tmp_path / "missing.yaml")  # no estilo.yaml → animado
    script_parse.main([str(ROOT / "scripts/000-plantilla.md"), "--out", str(tmp_path / "ep")])
    out = (tmp_path / "ep" / "script.json").read_text(encoding="utf-8")
    assert out == (GOLDEN / "plantilla_script.json").read_text(encoding="utf-8")
    assert '"modo"' not in out and '"toma"' not in out


def test_estilo_modo_cine_reaches_script_json(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tools import estilo, script_parse

    (tmp_path / "estilo.yaml").write_text("modo: cine\n", encoding="utf-8")
    monkeypatch.setattr(estilo, "ESTILO", tmp_path / "estilo.yaml")
    script_parse.main([str(ROOT / "scripts/000-plantilla.md"), "--out", str(tmp_path / "ep")])
    assert json.loads((tmp_path / "ep" / "script.json").read_text(encoding="utf-8"))["modo"] == "cine"


@pytest.mark.parametrize("bad", ["modo: [\n", "modo: Cine2\n"], ids=["invalid-yaml", "unknown-modo"])
def test_broken_estilo_does_not_block_the_parser(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], bad: str
) -> None:
    from tools.script_parse import estilo_modo

    (tmp_path / "estilo.yaml").write_text(bad, encoding="utf-8")
    assert estilo_modo(tmp_path / "estilo.yaml") == "animado"
    assert "uso modo animado" in capsys.readouterr().err


def test_cine_parse_reads_toma_loop_and_hook() -> None:
    ep = parse(cine_script())
    assert ep.modo == "cine" and ep.hook_pattern == "paradoja"
    assert ep.scenes[0].toma == "3d servidor" and ep.scenes[1].loop.startswith("vuelve")
    rep = check(ep, is_smoke_test=True, target=(1, 99), modo=MODOS["cine"])
    assert rep.warnings == [] and rep.blocking == []


def test_cine_warns_on_long_voz_bad_toma_missing_loop_and_unknown_hook() -> None:
    ep = parse(cine_script(last_loop=False, toma="drone", hook="inventado"))
    ep.scenes[0].voz = " ".join(["palabra"] * 17)
    w = check(ep, target=(1, 99), modo=MODOS["cine"]).warnings
    assert any("17 words (> 16, modo cine)" in x for x in w)
    assert any("TOMA 'drone'" in x for x in w)
    assert any("LOOP:" in x and "docs/ganchos.md" in x for x in w)
    assert any("hook_pattern 'inventado'" in x for x in w)


def test_animado_ignores_toma_and_loop_rules() -> None:
    ep = parse(cine_script(last_loop=False, toma="drone"))
    ep.scenes[0].voz = " ".join(["palabra"] * 17)  # fine under animado's 20
    assert check(ep, target=(1, 99)).warnings == []


def test_unknown_modo_in_front_matter_fails() -> None:
    with pytest.raises(ValueError, match="modo desconocido"):
        parse("---\nid: '001'\nslug: x\ntitulo: T\nmodo: documental\n---\n")


def test_cli_reports_unknown_modo_as_blocking_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from tools import script_parse

    script = tmp_path / "001-x.md"
    script.write_text("---\nid: '001'\nslug: x\ntitulo: T\nmodo: cinema\n---\n", encoding="utf-8")
    assert script_parse.main([str(script), "--out", str(tmp_path / "ep")]) == 1
    report = json.loads(capsys.readouterr().out)
    assert len(report["blocking"]) == 1 and "modo desconocido" in report["blocking"][0]
    assert not (tmp_path / "ep" / "script.json").exists()


GOLDEN_WORDS = [
    ("La", 0.0, 0.12),
    ("inteligencia", 0.12, 0.6),
    ("artificial", 0.6, 1.0),
    ("no", 1.0, 1.1),
    ("piensa,", 1.1, 1.5),
    ("predice", 1.6, 2.0),
    ("la", 2.0, 2.1),
    ("siguiente", 2.1, 2.5),
    ("palabra", 2.5, 2.9),
    ("con", 3.4, 3.5),  # pause before
    ("mucha", 3.5, 3.7),
    ("práctica.", 3.7, 4.2),
]


def test_animado_captions_match_golden() -> None:
    out = render_html(group_words(words(GOLDEN_WORDS)), 10.0)
    assert out == (GOLDEN / "captions_animado.html").read_text(encoding="utf-8")


def test_cine_caption_limits_are_narrower() -> None:
    c = MODOS["cine"]
    gs = group_words(words(GOLDEN_WORDS), c.caption_max_words, c.caption_max_chars)
    assert all(sum(len(w.text) + 1 for w in g.words) <= c.caption_max_chars + 1 for g in gs)
    first = [w.text for w in gs[0].words]
    assert first == ["La", "inteligencia"]  # animado fits "La inteligencia artificial" (26 chars)
    assert [w.text for w in group_words(words(GOLDEN_WORDS))[0].words][:3] == [
        "La",
        "inteligencia",
        "artificial",
    ]


def test_captions_cli_reads_modo_from_script_json(tmp_path: Path) -> None:
    from tools import captions

    meta = {
        "voices": [{"id": "s01", "words": [{"text": t, "start": s, "end": e} for t, s, e in GOLDEN_WORDS]}]
    }
    (tmp_path / "audio_meta.json").write_text(json.dumps(meta), encoding="utf-8")
    (tmp_path / "schedule.json").write_text('{"s01": 0.0}', encoding="utf-8")
    args = ["--project", str(tmp_path), "--schedule", str(tmp_path / "schedule.json"), "--total", "10"]
    captions.main(args)
    animado = json.loads((tmp_path / "captions.json").read_text(encoding="utf-8"))
    (tmp_path / "script.json").write_text('{"modo": "cine"}', encoding="utf-8")
    captions.main(args)
    cine = json.loads((tmp_path / "captions.json").read_text(encoding="utf-8"))
    assert animado == [g.model_dump(exclude_none=True) for g in group_words(words(GOLDEN_WORDS))]
    assert max(sum(len(w["text"]) + 1 for w in g["words"]) for g in cine) <= 23
