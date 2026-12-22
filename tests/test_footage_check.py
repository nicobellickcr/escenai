"""The checks on a finished film, each one against a film with that fault and one without it."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from tools.footage import check, hear
from tools.footage.cut import Edl, SceneCut
from tools.footage.cutout import U8
from tools.footage.face import FaceFrame
from tools.footage.media import SAMPLE_RATE, Audio, run, write_wav
from tools.footage.models import Word

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")
CFG = check.CheckConfig()


def edl(*lengths: float) -> Edl:
    scenes, at = {}, 0.0
    for i, dur in enumerate(lengths, 1):
        row = SceneCut(start=at, dur=dur, frames=round(dur * 10), segments=[(at, at + dur)], cuts=[0])
        scenes[f"s{i:02}"] = row
        at += dur
    return Edl(total=at, fps=10, scenes=scenes)


def voice(seconds: float, seed: int = 1) -> Audio:
    """Noise that comes and goes like syllables."""
    t = np.arange(round(seconds * SAMPLE_RATE)) / SAMPLE_RATE
    x = np.random.default_rng(seed).normal(0, 0.1, len(t)) * (np.sin(2 * np.pi * 3 * t) > 0)
    return np.asarray(x, np.float32)


# --- words ---


def test_a_buried_word_is_named_and_small_words_are_forgiven() -> None:
    said = ["Una", "siembra", "tomates", "y", "otra", "riega", "el", "jardín"]
    assert check.unheard(said, ["una", "siembra", "y", "otra", "riega", "jardin"]) == ["tomates"]
    assert check.unheard(["Claude", "Code"], ["ClaudeCode"]) == []


class Ears:
    def __init__(self, *said: str) -> None:
        self.said = list(said)

    def words(self, x: Audio) -> list[Word]:
        text = self.said.pop(0).split()
        return [Word(text=w, start=i * 0.1, end=i * 0.1 + 0.1) for i, w in enumerate(text)]


def test_a_scene_that_cannot_be_heard_fails(tmp_path: Path) -> None:
    lines = {"s01": "hola a todos", "s02": "esto cambia todo"}
    rows = [{"id": k, "words": [{"text": w} for w in v.split()]} for k, v in lines.items()]
    (tmp_path / "audio_meta.json").write_text(json.dumps({"voices": rows}), encoding="utf-8")
    ears: hear.Transcriber = Ears("hola a todos", "esto")
    got = check.check_heard(np.zeros(4 * SAMPLE_RATE, np.float32), tmp_path, edl(2, 2), ears, CFG)
    assert [(f.level, f.text) for f in got] == [("FAIL", "s02 at 2.0 s: cambia, todo")]


# --- the mix ---


def test_the_voice_is_found_at_any_gain_and_delay() -> None:
    v = np.asarray(voice(2.0)[::3], np.float64)
    music = np.random.default_rng(9).normal(0, 0.01, len(v))
    want = 20 * np.log10(np.sqrt((v**2).mean()) * 0.5 / 0.01)
    assert check.above(np.roll(v, 40) * 0.5 + music, v) == pytest.approx(want, abs=0.5)


def test_loud_music_in_one_scene_is_reported(tmp_path: Path) -> None:
    v = voice(4.0)
    write_wav(tmp_path / "assets/voice/stem.wav", v)
    music = voice(4.0, seed=5) * np.where(np.arange(len(v)) < 2 * SAMPLE_RATE, 0.05, 0.9)
    got = check.check_balance(np.asarray(v + music, np.float32), tmp_path, edl(2, 2), CFG)
    assert [f.level for f in got] == ["FAIL"] and got[0].text.startswith("s02")
    assert check.check_balance(v, tmp_path, edl(2, 2), CFG)[0].level == "ok"


# --- the picture ---


def test_one_wrong_frame_is_a_blink_and_a_cut_is_not() -> None:
    calm = np.full((20, 8, 8), 50.0)
    flash, cut, glide = calm.copy(), calm.copy(), calm.copy()
    flash[10] = 120
    cut[10:] = 120
    glide[9:12] = np.array([80, 110, 80.0])[:, None, None]
    assert check.blinks(flash, CFG) == [10]
    assert check.blinks(cut, CFG) == [] and check.blinks(glide, CFG) == []


def test_a_caption_on_the_mouth_is_measured() -> None:
    line = 1920 - 700 - CFG.caption_px / 2
    assert check.on_mouth((540, line, 150, 60), 700, CFG) == 1
    assert check.on_mouth((540, line - 200, 150, 60), 700, CFG) == 0


class Mouth:
    """A mouth where captions usually sit."""

    def find(self, frame: U8, at_ms: int) -> FaceFrame | None:
        return FaceFrame(
            face=(540, 1000, 400, 520), eyes=(540, 900), mouth=(540, 1185, 150, 60), skin=(0, 0, 0)
        )


@needs_ffmpeg
def test_moving_the_captions_frees_the_mouth(tmp_path: Path) -> None:
    film = tmp_path / "film.mp4"
    run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=gray:s=270x480:r=10:d=2", str(film)])
    (tmp_path / "compositions").mkdir()
    page = tmp_path / "compositions/captions.html"
    (tmp_path / "captions.json").write_text('[{"start": 0.0, "end": 1.0}]', encoding="utf-8")
    page.write_text("<style>.cap { bottom: 700px; }</style>", encoding="utf-8")
    got = check.check_mouth(film, tmp_path, Mouth(), CFG)
    assert len(got) == 1 and "0.2, 0.8" in got[0].text  # only while a caption is on
    page.write_text("<style>.cap { bottom: 410px; }</style>", encoding="utf-8")
    assert check.check_mouth(film, tmp_path, Mouth(), CFG) == []
    own = '[{"start": 0.0, "end": 1.0, "bottom": 700}]'  # this scene has its captions higher up
    (tmp_path / "captions.json").write_text(own, encoding="utf-8")
    assert len(check.check_mouth(film, tmp_path, Mouth(), CFG)) == 1


def test_the_look_decides_where_captions_sit_unless_their_page_does(tmp_path: Path) -> None:
    (tmp_path / "compositions").mkdir()
    page, index = tmp_path / "compositions/captions.html", tmp_path / "index.html"
    page.write_text("<style>.cap { bottom: var(--cap-bottom, 700px); }</style>", encoding="utf-8")
    assert check.caption_bottom(tmp_path) == 700
    index.write_text("<style>:root { --cap-bottom: 880px; }</style>", encoding="utf-8")
    assert check.caption_bottom(tmp_path) == 880
    page.write_text("<style>.cap { bottom: 410px; }</style>", encoding="utf-8")
    assert check.caption_bottom(tmp_path) == 410


@needs_ffmpeg
def test_the_phone_copy_is_left_to_look_at(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    film = tmp_path / "film.mp4"
    run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=270x480:r=10:d=2", str(film)])
    for ours, copy, level in ((9.0, 9.0, "FAIL"), (1.0, 9.0, "LOOK"), (1.0, 2.0, "ok")):
        worst = {film: ours, tmp_path / "qa/phone_copy.mp4": copy}
        monkeypatch.setattr(check, "cambi", lambda f, *_, w=worst: np.array([0.0, w[f], w[f], w[f]]))
        assert [f.level for f in check.check_phone(film, tmp_path / "qa", 2.0, CFG)] == ["LOOK", level]
    assert (tmp_path / "qa/phone_copy.jpg").exists()

    def missing(*_: object) -> None:
        raise FileNotFoundError("vmaf")

    monkeypatch.setattr(check, "cambi", missing)
    assert "install vmaf" in check.check_phone(film, tmp_path / "qa", 2.0, CFG)[1].text


# --- text and files ---


def test_words_that_lost_their_accent_are_found_only_where_people_see_them() -> None:
    page = "<style>.facil{}</style><h1>Es facil, también</h1><script>const codigo = 1</script>"
    known = {"facil": "fácil", "codigo": "código", "tambien": "también"}
    assert check.lost_accents(check.visible(page), known, lambda w: w == "también") == {"facil": "fácil"}


def test_the_spanish_dictionary_is_used(tmp_path: Path) -> None:
    pytest.importorskip("spellchecker")
    (tmp_path / "compositions").mkdir()
    (tmp_path / "compositions/s01.html").write_text(
        "<p>Tambien uso Claude y tokens</p><p>Así de fácil</p>",
        encoding="utf-8",
    )
    assert [f.text for f in check.check_spelling(tmp_path, "es", CFG)] == ["s01.html: tambien → también"]


def test_a_file_the_renderer_skipped_is_a_fault(tmp_path: Path) -> None:
    assert check.check_sources(tmp_path)[0].level == "LOOK"
    (tmp_path / "renders").mkdir()
    (tmp_path / "renders/render.log").write_text(
        "frame 1\n[warn] video source is missing: assets/a.mp4\ndone\n"
    )
    assert [f.level for f in check.check_sources(tmp_path)] == ["FAIL"]


@pytest.mark.parametrize(
    "line",
    [
        "Capturing frame 404/900",
        "Encoding frame 4043/4937",
        '@hf-progress {"frame":1404,"total":4040}',
        "[job 7f404a] done in 404 ms",
    ],
)
def test_a_frame_number_is_not_a_missing_file(tmp_path: Path, line: str) -> None:
    (tmp_path / "renders").mkdir()
    (tmp_path / "renders/render.log").write_text(line + "\n")
    assert check.check_sources(tmp_path) == []


@pytest.mark.parametrize(
    "line",
    [
        "[FileServer] 404 Not Found: /assets/a.mp4",
        "Failed to load resource: the server responded with a status of 404 (Not Found)",
        '[render] WARNING: video src="assets/a.mp4" could not be resolved on disk (looked for /x/a.mp4)',
        "Error: ENOENT: no such file or directory, open 'a.png'",
    ],
)
def test_every_way_the_renderer_says_missing_is_a_fault(tmp_path: Path, line: str) -> None:
    (tmp_path / "renders").mkdir()
    (tmp_path / "renders/render.log").write_text(line + "\n")
    assert [f.level for f in check.check_sources(tmp_path)] == ["FAIL"]
