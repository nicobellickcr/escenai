"""Captions of a recorded voice break where a person would. Without --phrases nothing changes (golden)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools import captions
from tools.captions import Word, phrase_groups, render_html


def said(text: str, step: float = 0.3) -> list[Word]:
    return [Word(text=t, start=i * step, end=i * step + step - 0.02) for i, t in enumerate(text.split())]


def lines(text: str, *names: str) -> list[str]:
    return [" ".join(w.text for w in g.words) for g in phrase_groups(said(text), 4, 22, list(names))]


def test_a_name_is_never_split() -> None:
    assert any(
        "Claude Code" in x for x in lines("tengo seis agentes de Claude Code programando", "Claude Code")
    )


def test_lines_do_not_end_on_a_word_that_leans_forward() -> None:
    got = lines("la singularidad es que la inteligencia artificial supera en tareas a los humanos")
    assert all(captions._bare(x.split()[-1]) not in captions.LEANS_FORWARD for x in got[:-1])


def test_no_line_is_too_long_and_no_word_is_lost() -> None:
    text = "para personas normales como tú o como yo, significa que podemos escribir código sin saber nada"
    got = lines(text)
    assert " ".join(got) == text
    assert all(len(x) <= 22 and len(x.split()) <= 4 for x in got)


def test_punctuation_and_pauses_still_close_a_line() -> None:
    words = said("hola, soy yo")
    words[2] = Word(text="yo", start=2.0, end=2.2)
    assert [len(g.words) for g in phrase_groups(words)] == [1, 1, 1]


def test_the_line_can_move_off_the_mouth() -> None:
    page = render_html(phrase_groups(said("hola a todos")), 2.0, 410)
    assert "bottom: 410px;" in page and "--cap-bottom" not in page
    assert "bottom: var(--cap-bottom, 700px);" in render_html(phrase_groups(said("hola a todos")), 2.0)


def test_names_come_from_the_config(tmp_path: Path) -> None:
    config = tmp_path / "config.yaml"
    config.write_text("footage:\n  glossary: [Claude Code]\n", encoding="utf-8")
    assert captions.glossary(config) == ["Claude Code"] and captions.glossary(tmp_path / "none.yaml") == []


def test_the_command_groups_by_phrase_only_when_asked(tmp_path: Path) -> None:
    words = [
        w.model_dump() for w in said("la singularidad es que la inteligencia artificial supera a los humanos")
    ]
    (tmp_path / "audio_meta.json").write_text(
        json.dumps({"voices": [{"id": "s01", "words": words}]}), encoding="utf-8"
    )
    (tmp_path / "schedule.json").write_text('{"s01": 0}', encoding="utf-8")
    base = ["--project", str(tmp_path), "--schedule", str(tmp_path / "schedule.json"), "--total", "3"]

    def ends(*extra: str) -> list[str]:
        assert captions.main([*base, *extra]) == 0
        groups = json.loads((tmp_path / "captions.json").read_text(encoding="utf-8"))
        return [g["words"][-1]["text"] for g in groups[:-1]]

    assert set(ends()) & captions.LEANS_FORWARD and not set(ends("--phrases")) & captions.LEANS_FORWARD


def test_a_scene_can_have_its_own_caption_height() -> None:
    film, own = captions.bottoms(["410", "s02=700"])
    assert (film, own) == (410, {"s02": 700}) and captions.bottoms([]) == (None, {})
    groups = phrase_groups(said("hola a todos. esto es otra cosa"))
    got = captions.placed(groups, {"s01": 0.0, "s02": groups[1].start}, own)
    assert got[0].bottom is None and {g.bottom for g in got[1:]} == {700}
    page = render_html(got, 3.0, 410)
    assert page.count('style="bottom: 700px"') == len(got) - 1 and "bottom: 410px;" in page
    with pytest.raises(KeyError, match="s09"):
        captions.placed(groups, {"s01": 0.0}, {"s09": 1})
