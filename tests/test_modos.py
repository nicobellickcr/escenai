"""tools/modos.py: resolution order, defaults and the animado == pre-cine guarantee."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools import captions, qa_render, serie
from tools.modos import DEFAULT_MODO, HOOK_PATTERNS, MODOS, get_modo, project_modo, resolve


def test_empty_values_mean_animado() -> None:
    assert DEFAULT_MODO == "animado"
    for value in (None, "", 0):
        assert get_modo(value).name == "animado"


def test_names_are_case_and_space_tolerant() -> None:
    assert get_modo(" Cine ").name == "cine"


def test_unknown_modo_raises_in_spanish_with_the_valid_list() -> None:
    with pytest.raises(ValueError, match="modos válidos son: animado, cine"):
        get_modo("documental")


def test_script_wins_over_estilo_then_estilo_then_default() -> None:
    assert resolve("cine", "animado").name == "cine"
    assert resolve("animado", "cine").name == "animado"
    assert resolve("", "cine").name == "cine"
    assert resolve(None, "animado").name == "animado"


def test_animado_is_exactly_the_pre_cine_behaviour() -> None:
    a = MODOS["animado"]
    assert a.max_words_per_voz == serie.MAX_WORDS_PER_VOZ
    assert (a.caption_max_words, a.caption_max_chars) == (captions.MAX_WORDS, captions.MAX_CHARS)
    assert a.dead_air_s == qa_render.DEAD_AIR_S
    assert a.tomas == () and not a.loop_ending and a.blank_seam_check and not a.frame_checks


def test_cine_is_tighter_and_loops() -> None:
    c = MODOS["cine"]
    assert c.max_words_per_voz == 16 and c.caption_max_chars == 22 and c.dead_air_s == 2.0
    assert c.loop_ending and c.frame_checks and not c.blank_seam_check
    assert "personaje" in c.tomas and c.shell.startswith("templates/cine/")


def test_project_modo_reads_script_json(tmp_path: Path) -> None:
    assert project_modo(tmp_path, None).name == "animado"  # no script.json yet
    (tmp_path / "script.json").write_text(json.dumps({"id": "001"}), encoding="utf-8")
    assert project_modo(tmp_path, None).name == "animado"  # built before cine existed
    (tmp_path / "script.json").write_text(json.dumps({"modo": "cine"}), encoding="utf-8")
    assert project_modo(tmp_path, None).name == "cine"
    assert project_modo(tmp_path, "animado").name == "animado"  # --modo override


def test_hook_patterns_are_snake_case_and_unique() -> None:
    assert len(set(HOOK_PATTERNS)) == len(HOOK_PATTERNS) == 8
    assert all(p == p.lower() and " " not in p for p in HOOK_PATTERNS)
