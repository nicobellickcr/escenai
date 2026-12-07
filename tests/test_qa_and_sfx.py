import numpy as np
import pytest

from tools.qa_render import blank_seams, build_timeline, dead_air, series_checks
from tools.sfx import SR, Cue, CueSheet, Placed, lint, place, resolve

# --- qa_render ---------------------------------------------------------------


def test_timeline_from_schedule_marks_every_scene_start_as_beat() -> None:
    tl = build_timeline({"s02": 2.6, "s01": 0.0, "s03": 8.9}, 161.08, (1080, 1920), 30.0)
    assert "cuts" not in tl  # soft transitions; seams are checked by blank_seams
    assert [s["id"] for s in tl["scenes"]] == ["s01", "s02", "s03"]
    assert tl["meta"] == {"w": 1080, "h": 1920, "fps": 30.0, "dur": 161.08, "clock": "voice"}


def test_blank_seam_regression_episode_001() -> None:
    # ep 001 final_v1: qa_video flat frames vs schedule. The 8.9 s seam (s02→s03) blinked empty.
    flat = [{"from": 8.9, "to": 8.93}, {"from": 47.73, "to": 47.77}, {"from": 106.0, "to": 106.07}]
    seams = [2.6, 8.9, 47.74, 53.32, 106.02]
    assert blank_seams(flat, seams) == [8.9, 47.74, 106.02]


def test_flat_frame_away_from_a_seam_is_not_a_blank_seam() -> None:
    assert blank_seams([{"from": 30.0, "to": 30.1}], [2.6, 8.9]) == []


def test_dead_air_ignores_the_final_hold() -> None:
    frozen = [
        {"from": 14.43, "to": 16.37, "secs": 1.93, "to_end": False},
        {"from": 50.0, "to": 53.0, "secs": 3.0, "to_end": False},
        {"from": 157.0, "to": 161.1, "secs": 4.1, "to_end": True},
    ]
    assert [d["from"] for d in dead_air(frozen)] == [50.0]


def test_series_checks_fail_on_blank_seam() -> None:
    report = {"picture": {"flat": [{"from": 8.9, "to": 8.93}], "frozen": []}}
    checks = series_checks(report, {"s01": 0.0, "s03": 8.9})
    assert [(c.check, c.level) for c in checks] == [("blank seam", "FAIL"), ("dead air", "PASS")]


# --- sfx ---------------------------------------------------------------------


def _p(t: float, sound: str = "pop/1", gain: float = 0.1, role: str = "support") -> Placed:
    return Placed(t=t, sound=sound, gain=gain, pitch=None, role=role, note="")


def test_resolve_turns_scene_local_cues_into_episode_time() -> None:
    sheet = CueSheet(
        cues=[
            Cue(scene="s03", at=0.5, sound="pop/1", gain=0.1),
            Cue(scene="s02", at=0.05, sound="pro_impact/short", role="hero", gain=0.3),
        ]
    )
    placed = resolve(sheet, {"s02": 2.6, "s03": 8.9})
    assert [(p.t, p.sound) for p in placed] == [(2.65, "pro_impact/short"), (9.4, "pop/1")]


def test_resolve_rejects_unknown_scene() -> None:
    with pytest.raises(ValueError, match="s99"):
        resolve(CueSheet(cues=[Cue(scene="s99", at=0, sound="pop/1", gain=0.1)]), {"s01": 0.0})


def test_lint_catches_repeat_gain_and_crowding() -> None:
    errs = lint([_p(1.0), _p(1.1, "pop/2"), _p(2.0, "pop/2"), _p(3.0, "pop/3", gain=0.5)])
    assert any("0.10 s apart" in e for e in errs)
    assert any("same sound twice" in e for e in errs)
    assert any("outside 0.08-0.2" in e for e in errs)


def test_lint_budget_for_impacts_and_risers() -> None:
    impacts = [_p(float(i), f"pro_impact/{k}", 0.3, "hero") for i, k in enumerate("abcdef")]
    risers = [_p(10.0, "riser/air"), _p(12.0, "pro_riser/roll")]
    errs = lint(impacts + risers)
    assert any("6 impacts" in e for e in errs)
    assert any("2 risers" in e for e in errs)


def test_lint_clean_sheet() -> None:
    assert lint([_p(1.0, "pop/1"), _p(2.0, "pop/2"), _p(3.0, "pro_impact/short", 0.3, "hero")]) == []


def test_place_lands_the_peak_on_the_cue() -> None:
    bed = np.zeros(SR, dtype=np.float32)
    clip = np.zeros(1000, dtype=np.float32)
    clip[200] = 1.0  # peak 200 samples into the file
    place(bed, clip, t=0.5, peak_s=200 / SR, gain=0.3)
    assert int(np.argmax(bed)) == SR // 2
    assert bed.max() == pytest.approx(0.3)


def test_place_trims_and_fades_a_clip_that_starts_before_zero() -> None:
    bed = np.zeros(SR, dtype=np.float32)
    clip = np.ones(4800, dtype=np.float32)
    place(bed, clip, t=0.0, peak_s=0.05, gain=1.0)  # half the clip is before t=0
    assert bed[0] == 0.0  # fade-in, no click
    assert bed[2399] == pytest.approx(1.0)
    assert bed[2400:].max() == 0.0


def test_place_clips_at_the_end_of_the_bed() -> None:
    bed = np.zeros(100, dtype=np.float32)
    place(bed, np.ones(1000, dtype=np.float32), t=90 / SR, peak_s=0.0, gain=0.5)
    assert bed[90:].tolist() == [0.5] * 10


def test_finalize_trims_audio_to_video_length() -> None:
    # ep 002 regression: loudnorm pass 2 ran the audio 67 ms past the video
    from tools.finalize import second_pass_filter

    m = {"input_i": "-18", "input_tp": "-2", "input_lra": "5", "input_thresh": "-28", "target_offset": "0.1"}
    f = second_pass_filter("loudnorm=I=-14:TP=-1.5:LRA=11", m, 157.833333)
    assert f.endswith(",apad,atrim=0:157.833")  # pads short audio too
    assert "linear=true" in f
