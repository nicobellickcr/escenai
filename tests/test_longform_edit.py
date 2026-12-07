import pytest

from longform.edit import Cut, Edit, Sentence, Word, find_phrase, norm, resolve


def _words(text: str, src: int = 0) -> list[Word]:
    return [Word(t=w, s=i * 0.5, e=i * 0.5 + 0.4, src=src) for i, w in enumerate(text.split())]


def test_norm_ignores_case_accents_punctuation() -> None:
    assert norm("Dónde,") == norm("donde") == "donde"


def test_find_phrase_first_and_last() -> None:
    w = _words("piloto automático qué significa piloto automático")
    assert find_phrase(w, 0, 5, "piloto automático") == 0
    assert find_phrase(w, 0, 5, "piloto automático", last=True) == 4
    with pytest.raises(ValueError):
        find_phrase(w, 0, 5, "no existe")


def test_resolve_cuts_inside_a_run_on_sentence() -> None:
    w = _words("bueno entonces lo que estás viendo es Escenai Studio y ya")
    sents = [Sentence(id=7, src=0, w0=0, w1=len(w) - 1, text="")]
    edit = Edit.model_validate(
        {
            "message": "m",
            "sections": [
                {
                    "title": "t",
                    "keeps": [{"s": [7, 7], "start_at": "lo que estás viendo", "end_at": "Escenai Studio"}],
                }
            ],
        }
    )
    (c,) = resolve(edit, w, sents, [10.0])
    assert c.text == "lo que estás viendo es Escenai Studio"
    assert c.t_in >= w[1].e  # never includes the previous word
    assert c.t_out <= w[9].s  # never runs into the next word


def _cut(w0: int, w1: int, t_in: float, t_out: float, move: str = "none") -> Cut:

    return Cut(
        section=0,
        keep=0,
        src=0,
        w_first=w0,
        w_last=w1,
        t_in=t_in,
        t_out=t_out,
        text="",
        move=move,
        broll=None,
        why="",
    )


def test_split_at_pauses_tightens_long_gaps_only() -> None:
    from longform.assemble import split_at_pauses

    w = [Word(t="a", s=0.0, e=0.4, src=0), Word(t="b", s=0.6, e=1.0, src=0), Word(t="c", s=3.0, e=3.4, src=0)]
    spans = split_at_pauses(_cut(0, 2, 0.0, 3.6), w)
    assert spans == [(0.0, 1.15), (2.85, 3.6)]  # 0.2 s gap kept, 2.0 s gap cut with 0.15 s breath each side


def test_framing_alternates_to_hide_jump_cuts() -> None:
    from longform.assemble import ALT, PUNCH, framing

    assert framing("none", 0, 0, 0.5) == (1.0, 1.0)
    assert framing("none", 1, 0.5, 1) == (ALT, ALT)
    assert framing("punch", 0, 0, 1) == (PUNCH, PUNCH)
    z0, z1 = framing("push", 0, 0.0, 0.5)
    assert z0 == 1.0 and 1.0 < z1 <= 1.05


def test_zoom_expr_static_and_eased() -> None:
    from longform.assemble import zoom_expr

    assert zoom_expr(1.09, 1.09, 4.0) == "1.0900"
    assert "3-2*" in zoom_expr(1.0, 1.05, 4.0)


def test_phase_from_diffs_finds_repeated_frames() -> None:
    from longform.assemble import destutter, phase_from_diffs

    assert phase_from_diffs([0.1, 2.0, 0.2, 1.8, 0.1, 2.2]) == 0  # f1≈f0: keep even frames
    assert phase_from_diffs([2.0, 0.1, 1.9, 0.2, 2.1, 0.1]) == 1
    assert phase_from_diffs([2.0, 2.1, 1.9, 2.2]) is None  # real 30 fps: leave alone
    assert destutter(None) == "fps=30000/1001"
    assert "not(mod(n+1,2))" in destutter(1)


def test_srt_groups_and_formats() -> None:
    from longform.srt import group, to_srt, ts

    w = [
        Word(t=t, s=i * 0.3, e=i * 0.3 + 0.25, src=0)
        for i, t in enumerate(["Si", "llegaste", "hasta", "acá", "es", "porque", "sabes."])
    ]
    w.append(Word(t="Nuevo", s=5.0, e=5.3, src=0))  # long pause → new cue
    cues = group(w)
    assert [len(c) for c in cues] == [7, 1]
    assert ts(3661.5) == "01:01:01,500"
    out = to_srt(cues)
    assert out.startswith("1\n00:00:00,000 --> ")


def test_srt_never_spans_a_cut() -> None:
    from longform.srt import group

    a = [Word(t="empezar", s=0.0, e=0.3, src=1)]
    b = [Word(t="Y", s=0.35, e=0.4, src=-1), Word(t="es", s=0.45, e=0.5, src=3)]
    assert [len(c) for c in group(a + b)] == [1, 2]


def test_center_to_anchor() -> None:
    from longform.assemble import center_to_anchor

    assert center_to_anchor(0.5, 1.6) == 0.5
    assert center_to_anchor(0.0, 1.6) == 0.0  # clamped: can't centre the very edge
    assert abs(center_to_anchor(0.4, 2.0) - 0.3) < 1e-9


def test_keep_frames_drops_repeats_only() -> None:
    from longform.assemble import keep_frames

    changed = [0, 900, 0, 0, 1200, 3, 0, 4000]  # frames 2 and 5 differ from the previous one
    assert keep_frames(changed, 0.0, 8 / 60) == [0, 2, 5]


def test_snap_to_cut_removes_slivers() -> None:
    from longform.broll import snap_to_cut

    assert snap_to_cut(46.81, 4.93, [40.0, 52.09, 60.0]) == 5.28  # 0.35 s flash of the speaker → extended
    assert snap_to_cut(10.0, 3.0, [20.0]) == 3.0  # far from a cut: unchanged


def test_srt_tidy_and_orphans() -> None:
    from longform.srt import merge_orphans, tidy

    assert tidy(["Nos", "trajo", "este", "Buzo", "de", "Claude."]) == "Nos trajo este buzo de Claude."
    assert tidy(["Hola", "Ana."], frozenset({"Ana"})) == "Hola Ana."
    a = [Word(t="hola", s=0.0, e=0.3, src=0), Word(t="mundo", s=0.35, e=0.6, src=0)]
    b = [Word(t="ya", s=0.9, e=1.0, src=0)]
    assert [len(c) for c in merge_orphans([a, b])] == [3]


def test_pull_back_aims_with_tightest_zoom() -> None:
    # regression: a 2.6x→1.0x pull-back on the stats bar was aimed at mid-screen (anchor computed at 1.0x)
    from longform.assemble import center_to_anchor

    assert center_to_anchor(0.03, max(2.6, 1.0)) == 0.0  # top of the app, where the stats are


def test_ass_caption_events_highlight_one_word_at_a_time() -> None:
    from longform.ass import Fixes, apply_fixes, events, group, ts

    w = [
        Word(t="otros", s=0.0, e=0.3, src=0),
        Word(t="decían", s=0.3, e=0.6, src=0),
        Word(t="cómo.", s=0.6, e=0.9, src=0),
    ]
    w = apply_fixes(w, Fixes(replace={"decían": "decidan"}))
    rows = events(group(w), 5.0)
    assert len(rows) == 3 and "decidan" in rows[0]
    assert rows[1].count("\\c&H47B5FF&") == 1 and "{\\c&H47B5FF&}decidan" in rows[1]
    assert ts(61.5) == "0:01:01.50"
