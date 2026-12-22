"""Hearing, spelling, the voice chain and the whole takes → cut path, on synthetic media and fake models."""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from tools.footage import align, hear, steps, takes, voice
from tools.footage.face import mediapipe
from tools.footage.media import SAMPLE_RATE, Audio, MediaError, probe, read_wav, run, write_wav
from tools.footage.models import Phrase, Word
from tools.footage.weights import Weights, WeightsError, fetch

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")


def w(text: str, start: float, end: float) -> Word:
    return Word(text=text, start=start, end=end)


def tone(
    spans: list[tuple[float, float]], total: float, rate: int = SAMPLE_RATE, noise: float = 1e-4
) -> Audio:
    """Speech-like bursts over a noise floor."""
    t = np.arange(round(total * rate)) / rate
    x = np.random.default_rng(1).normal(0, noise, len(t))
    for a, b in spans:
        on = (t >= a) & (t < b)
        x[on] += 0.2 * np.sin(2 * np.pi * 220 * t[on]) * (0.6 + 0.4 * np.sin(2 * np.pi * 7 * t[on]))
    return np.asarray(x, np.float32)


# --- times for the words we write ---


def test_a_misheard_name_keeps_our_spelling_and_the_heard_time() -> None:
    heard = [w("comenta", 0.0, 0.5), w("Cloud", 0.6, 0.9), w("Coud", 0.9, 1.2), w("hoy", 1.4, 1.6)]
    got = align.fit("comenta Claude Code hoy", heard, (0.0, 1.6))
    assert [x.text for x in got] == ["comenta", "Claude", "Code", "hoy"]
    assert (got[1].start, got[2].end) == (0.6, 1.2)


def test_words_nobody_heard_share_the_gap() -> None:
    got = align.fit("uno dos tres", [w("uno", 0.0, 0.3), w("tres", 1.0, 1.3)], (0.0, 1.3))
    assert got[1].text == "dos" and got[1].start == 0.3 and got[1].end == pytest.approx(1.0)
    alone = align.fit("nada que ver", [], (2.0, 3.0))
    assert alone[0].start == 2.0 and alone[-1].end == pytest.approx(3.0)


def test_exact_moves_edges_to_the_sound() -> None:
    got = align.exact("hola mundo", [w("hola", 0.06, 0.4), w("mundo", 0.52, 1.0)], (0.0, 0.95), [(0.0, 0.95)])
    assert (got[0].start, got[-1].end) == (0.0, 0.95)


def test_the_glossary_fixes_names_and_nothing_else() -> None:
    said = [w("usando", 0, 1), w("Cloud", 1, 2), w("Code.", 2, 3), w("código", 3, 4)]
    fixed = align.spell([Phrase(start=0, end=4, words=said)], ["Claude Code"])
    assert fixed[0].text == "usando Claude Code. código"


# --- hearing ---


class Echo:
    """Says one word per clip and remembers how long each clip was."""

    def __init__(self) -> None:
        self.seconds: list[float] = []

    def words(self, x: Audio) -> list[Word]:
        self.seconds.append(len(x) / hear.RATE)
        return [w("ya", hear.PAD_S, hear.PAD_S + 0.1)]


def test_long_speech_is_split_at_its_widest_pause() -> None:
    ears = Echo()
    x = np.zeros(hear.RATE * 60, np.float32)
    runs = [(5.0, 18.0), (18.5, 30.0), (32.0, 45.0)]
    got = hear.listen(ears, x, [(5.0, 45.0)], runs)[0]
    assert all(s <= hear.MAX_S + 2 * hear.PAD_S for s in ears.seconds) and len(ears.seconds) == 2
    assert [round(k.start, 2) for k in got.words] == [5.0, 32.0]


def test_words_come_back_in_recording_time() -> None:
    got = hear.listen(Echo(), np.zeros(hear.RATE * 9, np.float32), [(0.1, 1.0), (6.0, 7.0)], [])
    assert got[0].words[0].start == pytest.approx(hear.PAD_S) and got[1].words[0].start == pytest.approx(6.0)


def test_a_knock_is_not_a_word() -> None:
    got = hear.listen(Echo(), np.zeros(hear.RATE * 5, np.float32), [(1.0, 1.1), (2.0, 2.4)], [])
    assert got[0].words == [] and len(got[1].words) == 1


# --- model files ---


def test_a_model_is_downloaded_once_and_checked(tmp_path: Path) -> None:
    calls: list[str] = []

    def give(body: bytes) -> Callable[[str, Path], None]:
        def save(url: str, to: Path) -> None:
            calls.append(url)
            to.write_bytes(body)

        return save

    store = {
        "m": Weights(
            file="m.bin", url="u", sha256=hashlib.sha256(b"ok").hexdigest(), megabytes=1, licence="MIT"
        )
    }
    with pytest.raises(WeightsError, match="checksum"):
        fetch("m", tmp_path, give(b"broken"), lambda _: None, store)
    assert list(tmp_path.iterdir()) == []
    path = fetch("m", tmp_path, give(b"ok"), lambda _: None, store)
    assert fetch("m", tmp_path, give(b"never"), lambda _: None, store) == path and len(calls) == 2


# --- footage without a script ---


def test_free_footage_keeps_everything_but_marks_and_false_starts() -> None:
    def p(text: str, a: float, b: float) -> Phrase:
        return Phrase(start=a, end=b, words=[w(t, a, b) for t in text.split()])

    r = takes.free(
        [
            p("Voy caminando por", 0, 1), p("Voy caminando por la calle y pienso.", 1.4, 5.2),
            p("Esto es otra cosa.", 5.6, 7), p("Corte.", 7.4, 8), p("Fin.", 12, 13),
        ]
    )  # fmt: skip
    assert [d.why for d in r.dropped] == ["false start", "cut mark"]
    assert [[c.say for c in x.candidates[0].chunks] for x in r.lines] == [
        ["Voy caminando por la calle y pienso."], ["Esto es otra cosa."], ["Fin."],
    ]  # fmt: skip
    assert r.lines[1].candidates[0].chunks[-1].note == "before a cut mark"


def test_added_words_do_not_start_with_a_capital_mid_sentence() -> None:
    script = ["El", "truco", "fue", "simple:", "guardar", "cada", "nota", "con", "Claude."]
    assert takes._sentence_case(["La", "verdad,", "Claude"], ["fue"], script) == ["la", "verdad,", "Claude"]
    assert takes._sentence_case(["La", "verdad"], ["simple."], script) == ["La", "verdad"]


# --- the voice ---


def test_the_room_is_measured() -> None:
    spans = [(0.5, 2.0), (2.6, 4.0), (4.7, 6.0)]
    assert voice.room_of(tone(spans, 7, noise=1e-5)) == "indoor"
    assert voice.room_of(tone(spans, 7, noise=2e-2)) == "outdoor"


@pytest.mark.parametrize(
    ("system", "version", "kind"),
    [
        ("Darwin", "26.6.2", voice.AppleIsolation),
        ("Darwin", "14.7", voice.FfmpegDenoise),
        ("Windows", "", voice.FfmpegDenoise),
    ],
)
def test_older_computers_get_the_simple_cleaning(
    system: str, version: str, kind: type, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("platform.system", lambda: system)
    monkeypatch.setattr("platform.mac_ver", lambda: (version, ("", "", ""), ""))
    monkeypatch.setattr("shutil.which", lambda _: "/usr/bin/swiftc")
    assert isinstance(voice.isolator(), kind)


def test_a_computer_without_mediapipe_says_what_to_install(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "mediapipe", None)
    with pytest.raises(MediaError, match="faces need MediaPipe"):
        mediapipe()


def test_an_older_mac_says_why_there_are_no_faces(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("platform.system", lambda: "Darwin")
    monkeypatch.setattr("platform.mac_ver", lambda: ("14.7", ("", "", ""), ""))
    with pytest.raises(MediaError, match="macOS 15 or newer"):
        mediapipe()


@needs_ffmpeg
@pytest.mark.parametrize("room", ["indoor", "outdoor"])
def test_the_voice_is_never_moved_or_shortened(room: voice.Room) -> None:
    class Same:
        def isolate(self, x: Audio) -> Audio:
            return x

    x = tone([(1.0, 2.0)], 3.0, noise=1e-5)
    y, _ = voice.master(x, room, Same())
    assert len(y) == len(x) and float(np.abs(y).max()) <= 0.82
    loud = np.flatnonzero(np.abs(y) > 0.05) / SAMPLE_RATE
    assert loud[0] == pytest.approx(1.0, abs=0.01) and loud[-1] == pytest.approx(2.0, abs=0.03)


# --- the whole path ---


class Script:
    """Hears the words of the script in order, one phrase per call; the cut hears them again."""

    def __init__(self, phrases: list[str]) -> None:
        self.left = list(phrases) * 2

    def words(self, x: Audio) -> list[Word]:
        said = self.left.pop(0).split()
        step = (len(x) / hear.RATE - 2 * hear.PAD_S) / len(said)
        return [w(t, hear.PAD_S + i * step, hear.PAD_S + (i + 1) * step) for i, t in enumerate(said)]


@needs_ffmpeg
def test_a_recording_becomes_a_frame_exact_cut(tmp_path: Path) -> None:
    spans = [(1.0, 2.0), (3.0, 4.0), (6.0, 7.5)]
    write_wav(tmp_path / "v.wav", tone(spans, 8.0, noise=1e-5))
    source = tmp_path / "take.mp4"
    picture = ["-f", "lavfi", "-i", "testsrc2=s=270x480:r=30:d=8", "-i", str(tmp_path / "v.wav")]
    codecs = ["-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac"]
    run(["ffmpeg", "-v", "error", *picture, *codecs, str(source)])
    (tmp_path / "script.json").write_text(
        json.dumps({"scenes": [{"id": "s01", "voz": "hola a todos"}, {"id": "s02", "voz": "esto se acaba"}]})
    )
    cfg = steps.FootageConfig(tail_s=0.5, jobs=1)
    ears = Script(["hola a", "hola a todos", "esto se acaba"])
    lines = steps.script_lines(tmp_path / "script.json")
    found = steps.find_takes(source, tmp_path, ears, cfg, lines, say=lambda _: None)
    assert [r.candidates[r.pick or 0].chunks[0].start for r in found.lines] == [
        pytest.approx(3.0, abs=0.03), pytest.approx(6.0, abs=0.03),
    ]  # fmt: skip
    ears.left = ["hola a todos", "esto se acaba"]
    edl = steps.cut_takes(tmp_path, ears, cfg, say=lambda _: None)
    assert list(edl.scenes) == ["s01", "s02"] and edl.total == pytest.approx(1.0 + 1.5 + 0.5, abs=0.6)
    for k, scene in edl.scenes.items():
        clip = probe(tmp_path / f"src/plain/{k}.mp4")
        assert (clip.width, clip.height) == (1080, 1920)
        assert round(clip.duration * 30) == scene.frames
        assert len(read_wav(tmp_path / f"assets/voice/{k}.wav")) == scene.frames * SAMPLE_RATE // 30
    said = json.loads((tmp_path / "audio_meta.json").read_text(encoding="utf-8"))["voices"][0]["words"]
    assert [x["text"] for x in said] == ["hola", "a", "todos"]
