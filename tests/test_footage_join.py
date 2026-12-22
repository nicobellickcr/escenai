"""Camera files (tools/footage: join, hdr, media): several clips as one recording, HDR, odd clocks."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

import tools.footage.__main__ as command
from tools.footage import hdr, hear, join, steps
from tools.footage.cut import SceneCut, clip_command, run_with_table
from tools.footage.media import (
    SAMPLE_RATE,
    Audio,
    MediaError,
    _camera_rate,
    frames,
    probe,
    run,
    sound,
    write_wav,
)
from tools.footage.models import Word

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")
FPS = 30


def clip(path: Path, seconds: float, at: float, *extra: str, fps: int = FPS, wide: int = 160,
         loud: bool = True, turned: int = 0, late: float = 0.0, delay: float = 0.0) -> Path:  # fmt: skip
    """A tiny camera file: at `at` seconds there is one white frame and, in the same moment, a beep."""
    film = np.zeros((round(seconds * fps), 90, wide), np.uint8)
    film[round(at * fps)] = 255
    t = np.arange(round((seconds + late - delay) * SAMPLE_RATE)) / SAMPLE_RATE + delay
    wav = path.with_suffix(".wav")
    write_wav(wav, np.asarray(0.5 * np.sin(2 * np.pi * 440 * t) * ((t >= at) & (t < at + 0.2)), np.float32))
    beep = ["-itsoffset", str(delay), "-i", str(wav)] if loud else []
    flat = path.with_name("flat.mov")
    run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{wide}x90",
         "-r", str(fps), "-i", "-", *beep, "-c:v", "libx264", "-preset", "ultrafast", "-bf", "2",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "44100", str(flat)], stdin=film.tobytes())  # fmt: skip
    run(["ffmpeg", "-v", "error", "-y", "-display_rotation", str(turned), "-i", str(flat), "-c", "copy",
         *extra, str(path)])  # fmt: skip
    wav.unlink()
    flat.unlink()
    return path


def beeps(x: Audio) -> list[float]:
    on = np.flatnonzero(np.abs(x) > 0.1) / SAMPLE_RATE
    return [float(t) for i, t in enumerate(on) if i == 0 or t - on[i - 1] > 0.1]


def flashes(path: Path, fps: int = FPS) -> list[float]:
    lit = [i for i, f in enumerate(frames(path, 32, 32, rate=fps)) if f.mean() > 100]
    return [i / fps for i in lit if i - 1 not in lit]


def filmed(when: str) -> tuple[str, str]:
    return "-metadata", f"creation_time={when}"


# --- several clips ---


def test_a_folder_is_joined_in_the_order_it_was_filmed_and_stays_in_sync(tmp_path: Path) -> None:
    said: list[str] = []
    folder = tmp_path / "it's my shoot"
    folder.mkdir()
    clip(folder / "IMG_2.MOV", 1.0, 0.5, *filmed("2026-01-01T10:00:00Z"), turned=90, late=0.07)
    clip(folder / "IMG_1.MOV", 1.5, 1.0, *filmed("2026-01-01T12:00:00Z"), turned=90, late=-0.05)
    clip(folder / "IMG_3.MOV", 1.2, 0.3, *filmed("2026-01-01T11:00:00Z"), turned=90, late=0.09)
    (folder / "._IMG_2.MOV").write_bytes(b"what a USB stick adds")
    (folder / "notes.txt").write_text("not a video", encoding="utf-8")
    whole = join.joined([folder], tmp_path / "ep", said.append)
    assert [row.split()[-1] for row in said[1].splitlines()] == ["IMG_2.MOV", "IMG_3.MOV", "IMG_1.MOV"]
    media = probe(whole)
    assert (media.width, media.height, media.film_fps) == (90, 160, FPS)
    seen, heard = flashes(whole), beeps(sound(whole))
    assert len(seen) == len(heard) == 3
    assert heard == pytest.approx(seen, abs=0.005), "a plain -c copy join is further off with every clip"
    assert "converted" not in " ".join(said)


def test_joining_again_does_nothing_until_a_clip_changes(tmp_path: Path) -> None:
    files = [clip(tmp_path / f"{n}.mp4", 0.5, 0.2) for n in "ab"]
    first = join.joined(files, tmp_path, lambda _: None).stat().st_mtime_ns
    assert join.joined(files, tmp_path, lambda _: None).stat().st_mtime_ns == first
    clip(files[1], 0.7, 0.2)
    assert join.joined(files, tmp_path, lambda _: None).stat().st_mtime_ns != first


def test_a_clip_that_differs_is_named_and_converted(tmp_path: Path) -> None:
    said: list[str] = []
    files = [clip(tmp_path / "a.mp4", 1.0, 0.5), clip(tmp_path / "b.mp4", 1.0, 0.5)]
    files.insert(1, clip(tmp_path / "odd.mp4", 1.0, 0.5, fps=25, wide=120))
    whole = join.joined(files, tmp_path, said.append)
    assert "odd.mp4: 120x90, 25 fps" in " ".join(said) and "a.mp4:" not in " ".join(said)
    media = probe(whole)
    assert (media.width, media.height, media.film_fps) == (1080, 1920, FPS)
    assert beeps(sound(whole)) == pytest.approx(flashes(whole), abs=0.04)


def test_the_way_the_phone_was_held_counts_as_different(tmp_path: Path) -> None:
    left, right = (probe(clip(tmp_path / f"{t}.mov", 0.2, 0.1, turned=t)) for t in (90, -90))
    assert (left.width, left.height) == (right.width, right.height) and left.stream != right.stream


def test_the_recording_time_comes_from_the_camera_and_not_from_an_export(tmp_path: Path) -> None:
    apple = (
        "-movflags",
        "use_metadata_tags",
        "-metadata",
        "com.apple.quicktime.creationdate=2026-01-01T08:00:00-0500",
    )
    a = clip(tmp_path / "a.mov", 0.2, 0.1, *filmed("2026-03-03T00:00:00Z"), *apple)
    b = clip(tmp_path / "b.mov", 0.2, 0.1, *filmed("1970-01-01T00:00:00Z"))
    when = probe(a).recorded
    assert when is not None and when.isoformat() == "2026-01-01T08:00:00-05:00" and probe(b).recorded is None


def test_without_a_time_the_name_decides(tmp_path: Path) -> None:
    for n in ("IMG_10.mp4", "IMG_9.mp4"):
        clip(tmp_path / n, 0.2, 0.1)
    assert [m.path.name for m in join.in_folder(tmp_path, tmp_path / "x")] == ["IMG_9.mp4", "IMG_10.mp4"]


def test_a_silent_clip_is_left_out_and_a_broken_one_stops(tmp_path: Path) -> None:
    said: list[str] = []
    talk, view = clip(tmp_path / "talk.mp4", 0.3, 0.1), clip(tmp_path / "view.mp4", 0.3, 0.1, loud=False)
    assert join.joined([talk, view], tmp_path, said.append) == talk and "view.mp4" in said[0]
    (tmp_path / "half.mov").write_bytes(talk.read_bytes()[:900])
    with pytest.raises(MediaError, match=r"half\.mov cannot be read"):
        join.joined([tmp_path], tmp_path / "ep")
    (tmp_path / "empty").mkdir()
    with pytest.raises(MediaError, match="no videos"):
        join.in_folder(tmp_path / "empty", tmp_path)


def test_a_full_disk_is_noticed_before_joining(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    files = [clip(tmp_path / f"{n}.mp4", 0.2, 0.1) for n in "ab"]
    monkeypatch.setattr(join, "SPARE_BYTES", 10**18)
    with pytest.raises(MediaError, match="GB free"):
        join.joined(files, tmp_path, lambda _: None)


def test_converting_needs_more_room_than_copying(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    a, b = (probe(clip(tmp_path / f"{n}.mp4", 0.2, 0.1)) for n in "ab")
    odd = probe(clip(tmp_path / "odd.mp4", 0.2, 0.1, wide=120))
    left = join.SPARE_BYTES + 1_000_000
    monkeypatch.setattr(shutil, "disk_usage", lambda _: SimpleNamespace(free=left))
    join._need_room([a, b], tmp_path)
    with pytest.raises(MediaError, match="GB free"):
        join._need_room([a, b, odd], tmp_path)


# --- the command ---


class Fake:
    """Hears the given sentences, one per phrase."""

    def __init__(self, *texts: str) -> None:
        self.left = list(texts)

    def words(self, x: Audio) -> list[Word]:
        said = self.left.pop(0).split()
        step = (len(x) / hear.RATE - 2 * hear.PAD_S) / len(said)
        return [
            Word(text=t, start=hear.PAD_S + i * step, end=hear.PAD_S + (i + 1) * step)
            for i, t in enumerate(said)
        ]


def takes(monkeypatch: pytest.MonkeyPatch, project: Path, said: list[str], *files: Path) -> int:
    monkeypatch.setattr(command, "ears", lambda _: Fake(*said))
    return command.main(["takes", *map(str, files), "--project", str(project), "--room", "indoor"])


def script(project: Path, *lines: str) -> None:
    scenes = [{"id": f"s{i:02d}", "voz": text} for i, text in enumerate(lines, start=1)]
    (project / "script.json").write_text(json.dumps({"scenes": scenes}), encoding="utf-8")


def test_lines_in_two_files_end_up_in_one_recording(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    a, b = clip(tmp_path / "a.mp4", 1.0, 0.4), clip(tmp_path / "b.mp4", 1.0, 0.4)
    script(tmp_path, "La sopa ya está.", "El pan sale caliente.")
    assert takes(monkeypatch, tmp_path, ["La sopa ya está.", "El pan sale caliente."], a, b) == 0
    assert "every line matches the script" in capsys.readouterr().out
    found = json.loads((tmp_path / "takes.json").read_text(encoding="utf-8"))["lines"]
    assert [round(r["candidates"][0]["chunks"][0]["start"], 1) for r in found] == [0.4, 1.4]


def test_running_takes_again_keeps_every_edited_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    a, picks = clip(tmp_path / "a.mp4", 1.0, 0.4), tmp_path / "takes.json"
    script(tmp_path, "La sopa ya está.")
    for edit in ("first edit", "second edit"):
        takes(monkeypatch, tmp_path, ["La sopa ya está."], a)
        picks.write_text(picks.read_text(encoding="utf-8").replace("La sopa", edit), encoding="utf-8")
    takes(monkeypatch, tmp_path, ["La sopa ya está."], a)
    takes(monkeypatch, tmp_path, ["La sopa ya está."], a)  # nothing was edited: no new copy
    old = sorted(tmp_path.glob("takes.old*.json"))
    assert [
        e in p.read_text(encoding="utf-8") for e, p in zip(("first edit", "second edit"), old, strict=True)
    ] == [True] * 2


def test_half_a_line_is_not_called_a_match(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    script(tmp_path, "La sopa ya está. Falta poner los platos en la mesa.")
    takes(monkeypatch, tmp_path, ["La sopa ya está."], clip(tmp_path / "a.mp4", 1.0, 0.4))
    out = capsys.readouterr().out
    assert "every line matches" not in out and "not heard: Falta poner los platos" in out


# --- clocks ---


def test_sound_that_starts_after_the_picture_keeps_its_place(tmp_path: Path) -> None:
    late = clip(tmp_path / "late.mov", 1.0, 0.6, delay=0.25)
    assert beeps(sound(late)) == pytest.approx([0.6], abs=0.03)


@pytest.mark.parametrize(
    ("base", "average", "rate"),
    [
        ("24/1", "24/1", 24), ("60000/1001", "8446500/1409", 60), ("90000/1", "2998/100", 30),
        ("120/1", "465400/15517", 30), ("600/1", "2397/100", 24), ("240/1", "240/1", 60),
    ],
)  # fmt: skip
def test_uneven_frame_times_do_not_become_the_film_rate(base: str, average: str, rate: int) -> None:
    assert round(_camera_rate({"r_frame_rate": base, "avg_frame_rate": average})) == rate


# --- HDR ---

# the HLG signal, and what Apple's own converter (avconvert) makes of it
PATCHES = {
    "skin": ((0.588, 0.440, 0.352), (130, 79, 66)),
    "dark skin": ((0.296, 0.210, 0.153), (73, 40, 26)),
    "light skin": ((0.686, 0.613, 0.549), (147, 113, 98)),
    "blue shirt": ((0.265, 0.311, 0.551), (35, 60, 111)),
    "grey": ((0.412, 0.412, 0.412), (82, 82, 80)),
    "white wall": ((0.750, 0.750, 0.750), (153, 153, 153)),
    "lamp": ((1.0, 1.0, 1.0), (252, 252, 252)),
}


def hdr_clip(path: Path, colours: list[tuple[float, float, float]]) -> Path:
    """Colour bars as 10-bit BT.2020 HLG, the way an iPhone tags them."""
    bars = np.repeat(np.array(colours)[:, [1, 2, 0]], 32, 0)  # planes in ffmpeg's order: G, B, R
    frame = np.broadcast_to(np.round(bars.T[:, None, :] * 1023), (3, 64, len(bars))).astype("<u2")
    look = "scale=out_color_matrix=bt2020:out_range=tv,format=yuv420p10le,"
    look += "setparams=colorspace=bt2020nc:color_primaries=bt2020:color_trc=arib-std-b67"
    run(["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "gbrp10le", "-s", f"{len(bars)}x64",
         "-r", "30", "-i", "-", "-vf", look, "-c:v", "libx264",
         "-preset", "ultrafast", "-qp", "4", str(path)], stdin=frame.tobytes() * 9)  # fmt: skip
    return path


def test_an_hdr_recording_comes_out_with_its_real_colours(tmp_path: Path) -> None:
    source = probe(hdr_clip(tmp_path / "hdr.mov", [signal for signal, _ in PATCHES.values()]))
    assert source.hdr
    scene = SceneCut(start=0, dur=0.2, frames=6, segments=[(0.0, 0.2)], cuts=[0.0])
    cmd = clip_command(source, scene, 30, tmp_path / "out.mp4")
    # the chart is wide and the film is tall: squeeze it in, or only its middle would be seen
    run_with_table(source, [c.replace("force_original_aspect_ratio=increase:", "") for c in cmd])
    out = probe(tmp_path / "out.mp4")
    assert not out.hdr and out.transfer == "bt709"
    picture = next(frames(out.path, 10 * len(PATCHES), 32, "rgb24")).astype(int)
    for i, (name, (_, want)) in enumerate(PATCHES.items()):
        got = picture[16, 10 * i + 5]
        assert np.abs(np.subtract(want, got)).max() <= 8, f"{name}: {want} came out as {got}"


def test_hdr10_has_its_own_curve() -> None:
    grey = hdr.to_sdr(np.array([[0.5] * 3, [0.75] * 3, [0.0] * 3]), "smpte2084") * 255
    assert grey[:, 0] == pytest.approx([183, 252, 0], abs=1) and np.ptp(grey, axis=1).max() < 1


def test_takes_says_that_a_recording_is_hdr(tmp_path: Path) -> None:
    said: list[str] = []
    silent = hdr_clip(tmp_path / "s.mov", [PATCHES["skin"][0]] * 2)
    write_wav(tmp_path / "v.wav", np.zeros(SAMPLE_RATE // 3, np.float32))
    run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(silent),
            "-i",
            str(tmp_path / "v.wav"),
            "-c:v",
            "copy",
            str(tmp_path / "a.mov"),
        ]
    )
    steps.find_takes(
        tmp_path / "a.mov", tmp_path, Fake(), steps.FootageConfig(), room="indoor", say=said.append
    )
    assert any("HDR" in s for s in said)
