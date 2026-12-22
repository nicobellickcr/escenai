"""Which take is picked when a line is tripped over, refused ("corte") or said differently. Pure."""

from __future__ import annotations

import pytest

from tools.footage.models import Phrase, TakeReport, Word
from tools.footage.takes import free, report

LINE = "Mis abuelas amasan. Mi tía corta el queso. Mi primo sirve las arepas calientes."
FIRST, SECOND, THIRD = "Mis abuelas amasan.", "Mi tía corta el queso.", "Mi primo sirve las arepas calientes."
SHORT = "Lavo, seco, y guardo todos mis platos."


def recording(*pieces: tuple[float, str]) -> list[Phrase]:
    """(silence before, words) → phrases. Under 0.35 s of silence the phrase goes on, as in speech.phrases."""
    out: list[Phrase] = []
    t = 1.0
    for silence, text in pieces:
        t += silence
        words = []
        for w in text.split():
            words.append(Word(text=w, start=t, end=t + 0.3))
            t += 0.3
        if out and silence < 0.35:
            out[-1] = Phrase(start=out[-1].start, end=t, words=[*out[-1].words, *words])
        else:
            out.append(Phrase(start=words[0].start, end=t, words=words))
    return out


def picked(r: TakeReport, line: int = 0) -> str:
    row = r.lines[line]
    assert row.pick is not None
    return " ".join(c.say for c in row.candidates[row.pick].chunks)


def notes(r: TakeReport) -> str:
    row = r.lines[0]
    assert row.pick is not None
    return "; ".join(c.note for c in row.candidates[row.pick].chunks if c.note)


@pytest.mark.parametrize("silence", [0.2, 0.8, 1.2])
def test_a_tripped_attempt_right_before_the_good_take_is_left_out(silence: float) -> None:
    good = [(silence, FIRST), (0.5, SECOND), (0.5, THIRD)]
    r = report([("s01", LINE)], recording((0, FIRST), (0.5, "Mi tía corta el que"), *good))
    assert picked(r) == LINE and not notes(r)


def test_two_whole_takes_close_together_do_not_play_twice() -> None:
    take = [(0.5, SECOND), (0.5, THIRD)]
    r = report([("s01", LINE)], recording((0, FIRST), *take, (1.0, FIRST), *take))
    assert picked(r) == LINE and len(r.lines[0].candidates) == 2


def test_extra_words_stay_when_another_line_only_happens_to_share_some() -> None:
    lines = [("s01", LINE), ("s02", SHORT)]
    r = report(lines, recording((0, FIRST), (0.5, SECOND), (0.5, THIRD), (3, "Mi tía y las"), (0.5, SHORT)))
    assert picked(r, 1) == f"Mi tía y las {SHORT}"


def test_the_take_before_a_cut_mark_is_refused() -> None:
    r = report([("s01", SHORT)], recording((0, SHORT), (3, SHORT), (0.8, "Corte.")))
    assert r.lines[0].pick == 0


def test_a_retry_with_a_changed_word_beats_the_refused_take() -> None:
    r = report(
        [("s01", SHORT)], recording((0, SHORT), (0.8, "No, corte."), (3, SHORT.replace("seco", "plancho")))
    )
    assert r.lines[0].pick == 1


def test_a_refused_take_that_was_never_redone_is_still_offered() -> None:
    r = report([("s01", SHORT)], recording((0, "Lavo, seco, y"), (3, SHORT), (0.8, "Corte.")))
    assert picked(r) == SHORT


@pytest.mark.parametrize("mark", ["Corte, otra vez.", "No, corte.", "Corte, corte."])
def test_a_cut_mark_never_reaches_the_film(mark: str) -> None:
    before = report([("s01", SHORT)], recording((0, "Lavo, se"), (1, mark), (0.6, SHORT)))
    glued = report([("s01", SHORT)], recording((0, SHORT), (0.1, mark), (0.8, "Ay, perdón.")))
    assert picked(before) == picked(glued) == SHORT


def test_a_retry_from_the_middle_after_a_cut_mark_is_one_clean_line() -> None:
    said = [(0.0, FIRST), (0.5, "Mi tía corta el"), (0.5, "Corte."), (0.6, SECOND), (0.5, THIRD)]
    r = report([("s01", LINE)], recording(*said))
    pick = r.lines[0].candidates[0].chunks
    assert picked(r) == LINE and [c.say for c in pick] == [FIRST, f"{SECOND} {THIRD}"]


def test_a_start_refused_in_the_same_breath_stays_out_of_both_lines() -> None:
    whole = [(0.0, FIRST), (0.5, SECOND), (0.5, THIRD)]
    r = report([("s01", LINE), ("s02", SHORT)], recording(*whole, (0.6, "Lavo, corte."), (0.6, SHORT)))
    assert [picked(r, i) for i in (0, 1)] == [LINE, SHORT]


@pytest.mark.parametrize("silence", [0.1, 0.6])
def test_an_abandoned_start_of_the_next_line_is_left_out(silence: float) -> None:
    whole = [(0.0, FIRST), (0.5, SECOND), (0.5, THIRD)]
    r = report([("s01", LINE), ("s02", SHORT)], recording(*whole, (silence, "Lavo, se"), (0.8, SHORT)))
    assert [picked(r, i) for i in (0, 1)] == [LINE, SHORT]


def test_a_start_refused_a_moment_later_is_left_out() -> None:
    said = [(0.0, f"{LINE} Lavo, se"), (0.6, "Corte."), (0.6, SHORT)]
    assert picked(report([("s01", LINE), ("s02", SHORT)], recording(*said))) == LINE


def test_lines_said_in_one_breath_do_not_play_twice() -> None:
    r = report([("s01", LINE), ("s02", SHORT)], recording((0, f"{LINE} {SHORT} Y esto es verdad.")))
    assert [picked(r, i) for i in (0, 1)] == [LINE, f"{SHORT} Y esto es verdad."]


def test_a_line_said_in_one_breath_with_a_trip_of_the_next_plays_once() -> None:
    trip = (0.6, f"{SHORT} Mis abuelas amasan. Mi tía corta {LINE}")
    r = report([("s01", SHORT), ("s02", LINE)], recording((0, "Lavo, seco,"), trip))
    assert [picked(r, i) for i in (0, 1)] == [SHORT, LINE]


def test_a_trip_on_the_first_short_word_is_left_out() -> None:
    line = "El pan sale caliente del horno."
    assert picked(report([("s01", line)], recording((0, "El"), (0.6, line)))) == line


def test_a_sigh_before_the_cut_mark_does_not_save_the_take() -> None:
    r = report([("s01", SHORT)], recording((0, SHORT), (3, SHORT), (0.6, "No."), (0.6, "Corte.")))
    assert r.lines[0].pick == 0


def test_a_last_word_nobody_understood_is_not_cut_off() -> None:
    line = "Por la tarde regamos el jardín y las matas."
    unclear = line.replace("matas", "bachas")
    r = report([("s01", line)], recording((0, unclear), (3, unclear), (0.6, "Corte.")))
    assert r.lines[0].pick == 0 and picked(r) == line and notes(r) == 'heard "bachas." for "matas."'


def test_two_words_shared_with_a_short_line_are_not_an_attempt_at_it() -> None:
    lines = [("s01", LINE), ("s02", "Esto es gratis.")]
    said = recording((0, FIRST), (0.5, SECOND), (0.5, f"{THIRD} Y esto es verdad."), (3, "Esto es gratis."))
    assert picked(report(lines, said)) == f"{LINE} Y esto es verdad."


def test_a_line_never_said_is_not_filled_with_words_of_another_line() -> None:
    lines = [("s01", LINE), ("s02", "Mi tía corta tomates.")]
    r = report(lines, recording((0, FIRST), (0.5, SECOND), (0.5, THIRD)))
    assert picked(r) == LINE and r.lines[1].pick is None


def test_real_words_that_begin_like_a_cut_mark_stay() -> None:
    said = ["De nuevo empecé la receta.", "Cortesía de la casa.", "No."]
    r = free(recording(*((2.0, s) for s in said)))
    assert [picked(r, i) for i in range(3)] == said and not r.dropped


def test_a_word_said_differently_is_noted() -> None:
    r = report([("s01", SHORT)], recording((0, SHORT.replace("guardo", "guarda"))))
    assert picked(r) == SHORT and notes(r) == 'heard "guarda" for "guardo"'
    assert not notes(report([("s01", SHORT)], recording((0, SHORT.lower().replace(",", "")))))
