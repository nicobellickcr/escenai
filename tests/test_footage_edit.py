"""Speech edges, take picking and the cut plan (tools/footage): pure logic on made-up recordings."""

from __future__ import annotations

import numpy as np
import pytest

from tools.footage.cut import cut_voice, edl
from tools.footage.models import CutPlan, Phrase, Region, Scene, Word
from tools.footage.plan import build, frame_segments, pause_for, regions, scene_words
from tools.footage.speech import levels, phrases, snap_words, speech_runs
from tools.footage.takes import choose, norm, report

SR = 16000


def tone(spans: list[tuple[float, float]], total: float, noise: float = 0.0005) -> np.ndarray:
    rng = np.random.default_rng(7)
    x = rng.normal(0, noise, int(total * SR)).astype(np.float32)
    for a, b in spans:
        t = np.arange(int(a * SR), int(b * SR)) / SR
        x[int(a * SR) : int(b * SR)] += (0.2 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
    return x


def said(text: str, start: float, end: float) -> Phrase:
    ws = text.split()
    step = (end - start) / max(len(ws), 1)
    words = [Word(text=w, start=start + i * step, end=start + (i + 1) * step) for i, w in enumerate(ws)]
    return Phrase(start=start, end=end, words=words)


# ---- speech ------------------------------------------------------------------------------------


def test_speech_runs_find_the_edges_and_close_consonant_holes() -> None:
    x = tone([(1.0, 1.5), (1.55, 2.0), (3.0, 4.0)], 6.0)
    runs = speech_runs(levels(x, SR))
    assert [(round(a, 1), round(b, 1)) for a, b in runs] == [(1.0, 2.0), (3.0, 4.0)]


def test_speech_runs_of_nothing() -> None:
    assert speech_runs(levels(np.zeros(0, np.float32), SR)) == []


def test_phrases_join_short_pauses_only() -> None:
    assert [(p.start, p.end) for p in phrases([(0.0, 1.0), (1.2, 2.0), (2.6, 3.0)])] == [
        (0.0, 2.0),
        (2.6, 3.0),
    ]


def test_snap_moves_edges_out_of_the_pause() -> None:
    # the aligner started "hola" inside the pause before it and ended "mundo" inside the one after it
    words = [Word(text="hola", start=0.6, end=1.4), Word(text="mundo", start=1.4, end=2.3)]
    got = snap_words(words, [(1.0, 2.0)])
    assert (got[0].start, got[-1].end) == (1.0, 2.0)


def test_snap_gives_a_late_first_word_the_whole_start_of_its_run() -> None:
    got = snap_words([Word(text="en", start=1.28, end=1.4)], [(1.0, 1.4)])
    assert got[0].start == 1.0


def test_snap_attaches_loose_speech_beside_a_word() -> None:
    got = snap_words([Word(text="hoy", start=1.41, end=1.9)], [(1.1, 1.27), (1.41, 1.9)])
    assert got[0].start == 1.1


def test_snap_leaves_far_sounds_alone() -> None:
    got = snap_words([Word(text="hoy", start=2.0, end=2.5)], [(1.0, 1.2), (2.0, 2.5)])
    assert got[0].start == 2.0


# ---- takes -------------------------------------------------------------------------------------

LINE = "Los buscadores viejos comparaban palabras, letra por letra."


def test_norm_reads_digits_as_words() -> None:
    assert (norm("¿Qué?"), norm("1."), norm("²"), norm("768")) == ("que", "uno", "dos", "768")


def test_false_start_and_cut_mark_are_left_out_with_a_reason() -> None:
    r = report(
        [("s01", LINE)],
        [said("Los buscadores viejos compraban", 1, 3), said("Scratch that.", 4, 4.6), said(LINE, 6, 9)],
    )
    row = r.lines[0]
    assert row.pick is not None
    assert [(c.start, c.end) for c in row.candidates[row.pick].chunks] == [(6, 9)]
    assert {d.heard: d.why for d in r.dropped}["Scratch that."] == "cut mark"


def test_the_last_complete_take_wins_over_a_later_half() -> None:
    r = report(
        [("s01", LINE)],
        [said(LINE, 1, 4), said(LINE, 6, 9), said("Los buscadores viejos comparaban", 11, 13)],
    )
    row = r.lines[0]
    assert row.pick is not None and row.candidates[row.pick].chunks[0].start == 6
    assert len(row.candidates) == 3


def test_choose_ignores_a_slightly_better_early_take() -> None:
    assert choose([1.0, 0.95]) == 1 and choose([1.0, 0.8]) == 0 and choose([]) is None


def test_words_said_off_script_stay_and_are_flagged() -> None:
    r = report(
        [("s01", "La IA no busca tus palabras.")],
        [said("Por ejemplo,", 1.0, 1.6), said("la inteligencia artificial no busca tus palabras.", 2.0, 4.5)],
    )
    row = r.lines[0]
    assert row.pick is not None
    chunk = row.candidates[row.pick].chunks[0]
    assert chunk.start == 1.0 and "inteligencia artificial" in chunk.say and chunk.note == "off script"
    assert not r.dropped


def test_the_script_fixes_the_transcribers_spelling() -> None:
    r = report(
        [("s01", "Tengo una clase de Claude Code desde cero.")],
        [said("Tengo una clase de Cloud Code desde cero.", 0, 3)],
    )
    row = r.lines[0]
    assert (
        row.pick is not None
        and row.candidates[row.pick].chunks[0].say == "Tengo una clase de Claude Code desde cero."
    )


def test_a_phrase_the_transcriber_could_not_read_is_guessed_from_the_script() -> None:
    r = report(
        [("s01", "Ni una sola palabra coincide. ¿Cómo supo?")],
        [said("Ni una sola palabra coincide.", 0, 2), said("Комошупу.", 2.4, 3)],
    )
    row = r.lines[0]
    assert row.pick is not None
    last = row.candidates[row.pick].chunks[-1]
    assert (last.say, last.note) == ("¿Cómo supo?", "guessed")


def test_a_line_nobody_said_has_no_pick() -> None:
    r = report([("s01", LINE), ("s02", "Esto nunca lo grabé, se me olvidó.")], [said(LINE, 0, 3)])
    assert r.lines[1].pick is None and r.lines[1].candidates == []


def test_lines_recorded_out_of_order_are_still_found() -> None:
    a, b = "El mapa tiene una sola regla.", "Lo que significa parecido queda cerca."
    r = report([("s01", a), ("s02", b)], [said(b, 0, 2), said(a, 4, 6)])
    assert [row.candidates[row.pick or 0].chunks[0].start for row in r.lines] == [4, 0]


# ---- plan --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("word", "pause"), [("fin.", 0.20), ("sí,", 0.13), ("y", 0.10), ('hoy".', 0.20), ("¿qué?", 0.20)]
)
def test_pause_follows_punctuation(word: str, pause: float) -> None:
    from tools.footage.plan import PauseConfig

    assert pause_for(word, PauseConfig()) == pause


def test_regions_cut_long_pauses_and_keep_natural_ones() -> None:
    ws = [
        Word(text="uno", start=1.0, end=1.4),
        Word(text="dos,", start=1.6, end=2.0),
        Word(text="tres.", start=3.0, end=3.5),
    ]
    got = regions(ws, [(1.0, 1.4), (1.6, 2.0), (3.0, 3.5)])
    assert [(r.start, r.end, r.pause_after) for r in got] == [(1.0, 2.0, 0.13), (3.0, 3.5, 0.25)]


def test_segments_never_reach_the_next_word() -> None:
    rs = [Region(start=1.0, end=2.0, pause_after=0.25), Region(start=2.3, end=3.0, pause_after=0.0)]
    segs = frame_segments(rs, 30)
    assert segs[0][1] <= round((2.3 - 0.05) * 30) and segs[1][0] >= segs[0][1]


def test_a_line_recorded_earlier_can_follow_a_later_one() -> None:
    ws = [Word(text="b", start=5.0, end=5.5), Word(text="a", start=1.0, end=1.5)]
    segs = frame_segments(regions(ws, [(5.0, 5.5), (1.0, 1.5)]), 24)
    assert len(segs) == 2 and segs[1][0] < segs[0][0]


def test_words_land_on_the_cut_timeline() -> None:
    ws = [Word(text="uno.", start=1.0, end=1.4), Word(text="dos", start=9.0, end=9.5)]
    plan = build("a.mov", 30, [("s01", ws)], [(1.0, 1.4), (9.0, 9.5)])
    segs = frame_segments(plan.scenes[0].regions, 30)
    got = scene_words(plan.scenes[0], segs, 30)
    assert got[0].start == pytest.approx(0.05, abs=0.02)
    assert got[1].start == pytest.approx((segs[0][1] - segs[0][0]) / 30 + 0.05, abs=0.02)


def test_picture_and_voice_have_the_same_length() -> None:
    scene = Scene(id="s01", regions=[Region(start=0.5, end=1.0, pause_after=0.0)], words=[])
    cut = edl(CutPlan(source="a.mov", fps=24, tail_s=1.5, scenes=[scene]))
    x = cut_voice(np.ones(48000 * 3, np.float32), cut.scenes["s01"], 24)
    assert len(x) == cut.scenes["s01"].frames * 2000 and cut.total == cut.scenes["s01"].dur
    assert x[0] == 0 and x[-1] == 0
