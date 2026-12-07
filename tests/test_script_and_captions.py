from __future__ import annotations

from pathlib import Path

import pytest

from tools.captions import Word, drop_quiet, episode_words, group_words, render_html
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
