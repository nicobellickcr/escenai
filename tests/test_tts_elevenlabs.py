from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools.tts_elevenlabs import (
    Line,
    Narrator,
    Synthesis,
    TtsConfig,
    TtsError,
    VoiceSettings,
    apply_pronunciation,
    billed_chars,
    words_from_alignment,
)

REPL = {"Claude": "Clod", "Claude Code": "Clod Coud", "LLM": "ele ele eme", "API": "a pe i"}
VS = VoiceSettings(stability=0.5, similarity_boost=0.75, style=0.0, use_speaker_boost=True, speed=1.0)


def cfg(cap: int = 1000) -> TtsConfig:
    return TtsConfig(
        provider="elevenlabs", voice_id_env="V", model_id="m1", voice_settings=VS, max_chars_per_episode=cap
    )


class FakeClient:
    """One char = 0.1 s. Records every billed call."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def synthesize(
        self,
        text: str,
        voice_id: str,
        model_id: str,
        settings: VoiceSettings,
        output_format: str,
        seed: int | None,
    ) -> Synthesis:
        self.calls.append(text)
        n = len(text)
        return Synthesis(
            b"mp3:" + text.encode(),
            list(text),
            [i * 0.1 for i in range(n)],
            [(i + 1) * 0.1 for i in range(n)],
        )


def narrator(tmp: Path, client: FakeClient, cap: int = 1000) -> Narrator:
    return Narrator(client, cfg(cap), "voice-x", REPL, tmp / "cache")


# pronunciation ---------------------------------------------------------------
def test_longest_key_wins_and_whole_words_only() -> None:
    p = apply_pronunciation("Claude Code y Claude. Un LLMs no; un LLM sí.", REPL)
    assert p.tts_text == "Clod Coud y Clod. Un LLMs no; un ele ele eme sí."


def test_case_sensitive() -> None:
    assert apply_pronunciation("una api", REPL).tts_text == "una api"


def test_no_replacements_is_identity() -> None:
    p = apply_pronunciation("Hola mundo", {})
    assert p.tts_text == "Hola mundo"


# alignment -------------------------------------------------------------------
def test_words_keep_script_spelling_with_spoken_timing() -> None:
    p = apply_pronunciation("Un LLM piensa.", REPL)
    n = len(p.tts_text)
    syn = Synthesis(b"", list(p.tts_text), [i * 0.1 for i in range(n)], [(i + 1) * 0.1 for i in range(n)])
    words = words_from_alignment(p, syn)
    assert [w.text for w in words] == ["Un", "LLM", "piensa."]
    llm = words[1]
    # "ele ele eme" occupies tts chars 3..13 → 0.3 s .. 1.4 s
    assert llm.start == pytest.approx(0.3) and llm.end == pytest.approx(1.4)
    assert words[2].start == pytest.approx(1.5)


def test_alignment_tolerates_api_text_drift() -> None:
    p = apply_pronunciation("Hola, mundo", {})
    chars = list("Hola mundo")  # API dropped the comma
    syn = Synthesis(b"", chars, [i * 0.1 for i in range(10)], [(i + 1) * 0.1 for i in range(10)])
    words = words_from_alignment(p, syn)
    assert [w.text for w in words] == ["Hola,", "mundo"]
    assert words[1].start == pytest.approx(0.5)


# cache / log / budget ----------------------------------------------------------
def test_cache_never_rebills_unchanged_scene(tmp_path: Path) -> None:
    c = FakeClient()
    n = narrator(tmp_path, c)
    lines = [Line(id="s1", text="Hola Claude"), Line(id="s2", text="Adiós")]
    n.run(lines, tmp_path / "out", tmp_path / "log.jsonl")
    n.run(
        [Line(id="s1", text="Hola Claude"), Line(id="s2", text="Adiós, amigo")],
        tmp_path / "out",
        tmp_path / "log.jsonl",
    )
    assert c.calls == ["Hola Clod", "Adiós", "Adiós, amigo"]
    rows = [json.loads(x) for x in (tmp_path / "log.jsonl").read_text().splitlines()]
    assert [(r["scene"], r["cached"]) for r in rows] == [
        ("s1", False),
        ("s2", False),
        ("s1", True),
        ("s2", False),
    ]
    assert {"scene", "chars", "model", "cached"} <= rows[0].keys()
    assert billed_chars(tmp_path / "log.jsonl") == len("Hola Clod") + len("Adiós") + len("Adiós, amigo")


def test_settings_change_invalidates_cache(tmp_path: Path) -> None:
    c = FakeClient()
    n = narrator(tmp_path, c)
    lines = [Line(id="s1", text="Hola")]
    n.run(lines, tmp_path / "o", tmp_path / "l.jsonl")
    n.run(lines, tmp_path / "o", tmp_path / "l.jsonl", settings=VS.model_copy(update={"stability": 0.3}))
    assert len(c.calls) == 2


def test_refuses_over_cap_before_any_billing(tmp_path: Path) -> None:
    c = FakeClient()
    n = narrator(tmp_path, c, cap=10)
    with pytest.raises(TtsError) as e:
        n.run([Line(id="s1", text="Esto es demasiado largo")], tmp_path / "o", tmp_path / "l.jsonl")
    assert e.value.code == "over_cap" and c.calls == []


def test_over_cap_allowed_explicitly(tmp_path: Path) -> None:
    c = FakeClient()
    n = narrator(tmp_path, c, cap=10)
    n.run(
        [Line(id="s1", text="Esto es demasiado largo")],
        tmp_path / "o",
        tmp_path / "l.jsonl",
        allow_over_cap=True,
    )
    assert len(c.calls) == 1


def test_writes_engine_recording_line(tmp_path: Path) -> None:
    out = narrator(tmp_path, FakeClient()).run(
        [Line(id="s1", text="Un LLM")], tmp_path / "o", tmp_path / "l.jsonl"
    )
    assert out[0].id == "s1" and Path(out[0].audio).read_bytes() == b"mp3:Un ele ele eme"
    assert [w.text for w in out[0].words] == ["Un", "LLM"]


def test_line_id_must_be_a_plain_filename() -> None:
    with pytest.raises(ValueError):
        Line(id="../x", text="hola")
