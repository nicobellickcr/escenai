"""The picture side of the footage tools: cut-out, grade, tracking and layers, on drawn frames and fakes."""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import numpy as np
import pytest

pytest.importorskip("cv2", reason="python tools/setup.py --camara")

from tools.footage import face, look, motion, native_mac, picture  # noqa: E402
from tools.footage.cut import Edl, SceneCut  # noqa: E402
from tools.footage.cutout import F32, U8, cut_out  # noqa: E402
from tools.footage.face import FaceFrame  # noqa: E402
from tools.footage.media import MediaError, frames, probe, run  # noqa: E402

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")
SKY = np.array([225, 185, 130], np.float32)  # BGR
SKIN = look.SkinTarget(rgb="#b98069")
HAIR = np.array([32, 26, 24], np.float32)


def disc(h: int, w: int, x: float, y: float, r: float) -> F32:
    """A soft-edged circle, 0-1."""
    yy, xx = np.mgrid[0:h, 0:w]
    return np.asarray(np.clip(r - np.hypot(xx - x, yy - y) + 0.5, 0, 1), np.float32)


def head_on(background: U8 | None = None) -> tuple[U8, F32, F32]:
    """Dark hair with holes that show the background, the mask a segmenter gives (no holes), and the holes."""
    h, w = 640, 480
    mask = disc(h, w, 240, 300, 150)
    holes = np.maximum.reduce([disc(h, w, 240 + 136 * np.cos(a), 300 + 136 * np.sin(a), 6) for a in range(6)])
    solid = (mask * (1 - holes))[..., None]
    back = np.broadcast_to(SKY, (h, w, 3)) if background is None else background
    return np.asarray(back * (1 - solid) + HAIR * solid, np.uint8), mask, np.asarray(holes, np.float32)


# --- the cut-out ---


def test_sky_between_curls_becomes_transparent() -> None:
    frame, mask, holes = head_on()
    cut = cut_out(frame, mask)
    assert float(cut.alpha[holes > 0.99].max()) < 0.15
    assert float(cut.alpha[disc(640, 480, 240, 300, 120) > 0].min()) > 0.95
    assert float(cut.alpha[mask == 0].max()) < 0.02


def test_the_edge_loses_the_colour_of_the_background() -> None:
    frame, mask, _ = head_on()
    edge = (mask > 0.3) & (mask < 0.9)
    assert frame[edge].mean() > 2.5 * HAIR.mean()  # the sky shines through the edge of the hair
    assert cut_out(frame, mask).colour[edge].mean() < 1.1 * HAIR.mean()


def test_a_busy_background_is_left_to_the_mask() -> None:
    leaves = np.random.default_rng(2).integers(0, 255, (160, 120, 1)).repeat(4, 0).repeat(4, 1)
    frame, mask, _ = head_on(np.asarray(leaves.repeat(3, 2), np.uint8))
    assert float(np.abs(cut_out(frame, mask).alpha - mask).max()) < 0.05


def test_the_inside_of_a_person_is_never_touched() -> None:
    frame, mask, _ = head_on()
    deep = disc(640, 480, 240, 300, 60) > 0
    assert (cut_out(frame, mask).colour[deep] == frame[deep]).all()


# --- the grade ---


@pytest.mark.parametrize("skin", [(160, 121, 112), (205, 150, 105), (96, 66, 60), (190, 160, 150)])
def test_any_light_lands_on_the_same_skin(skin: tuple[int, int, int]) -> None:
    target = SKIN.model_copy(update={"pull": 1.0})
    fixed = look.grade(np.array(skin) / 255, look.solve(skin, target), look.Look(contrast=0, shadow_mix=0))
    want = look.skin_angle([float(c) for c in look.wanted(target) * 255])
    assert look.skin_angle([float(c) for c in fixed * 255]) == pytest.approx(want, abs=4)


@pytest.mark.parametrize("skin", [(225, 185, 165), (185, 128, 105), (120, 78, 58), (72, 46, 34)])
@pytest.mark.parametrize("lamp", [(1.0, 1.0, 1.0), (1.0, 0.9, 0.65), (0.78, 0.9, 1.0)])
def test_nobody_is_made_lighter_or_darker(
    skin: tuple[int, int, int], lamp: tuple[float, float, float]
) -> None:
    """The colour of the lamp goes away; how light or dark the skin is stays, for every skin."""
    filmed = np.array(skin) * np.array(lamp)
    aim = look.SkinTarget(rgb=look.own_tone(filmed.tolist()), pull=1.0)
    shown = look.grade(filmed / 255, look.solve(filmed.tolist(), aim), look.Look(contrast=0, shadow_mix=0))
    before, after = float(filmed @ look.LUMA) / 255, float(shown @ look.LUMA)
    assert after == pytest.approx(before, abs=0.04)
    assert look.skin_angle([float(c) for c in shown * 255]) == pytest.approx(look.SKIN_LINE, abs=6)
    assert look.exposure(before, aim) == pytest.approx(1, abs=0.06)


@pytest.mark.parametrize("skin", [(185, 128, 105), (96, 65, 52), (80, 52, 40), (58, 49, 42), (60, 40, 32)])
def test_no_skin_turns_grey(skin: tuple[int, int, int]) -> None:
    """Dark tones lose their colour to calm noise and cloth. Dark skin is not one of them."""
    tone = look.own_tone([float(c) for c in skin])
    aim = look.SkinTarget(rgb=tone)
    shown = (
        look.grade(np.array(skin) / 255, look.solve(skin, aim), picture.PictureConfig().person, tone) * 255
    )
    assert float(np.ptp(shown)) > 0.9 * float(np.ptp(skin))


def test_a_colour_has_to_be_measured_or_written() -> None:
    with pytest.raises(ValueError, match="measure the skin first"):
        look.solve((185, 128, 105), look.SkinTarget())


def test_the_exposure_brings_a_dark_face_up_but_not_without_limit() -> None:
    target = SKIN
    assert look.exposure(0.3, target) > 1.5 and look.exposure(0.75, target) < 1
    assert look.exposure(0.01, target) == target.exposure[1]


@needs_ffmpeg
def test_ffmpeg_applies_the_grade_we_computed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)  # a drive letter's colon would end the filter's file name
    fix, style = (
        look.Correction(gain=(1.1, 1.0, 0.8)),
        look.Look(cool=0.5, ramp=["#0b0806", "#dec4a6"], ramp_mix=0.4),
    )
    (tmp_path / "g.cube").write_text(look.cube(fix, style), encoding="utf-8")
    colours = np.array([[[185, 128, 105], [40, 60, 200], [128, 128, 128], [250, 240, 230]]], np.uint8)
    raw = ["-f", "rawvideo", "-pix_fmt", "rgb24"]
    lut = "format=gbrp,lut3d=g.cube:interp=tetrahedral"
    out = run(
        ["ffmpeg", "-v", "error", *raw, "-s", "4x1", "-i", "-", "-vf", lut, *raw, "-"], colours.tobytes()
    )
    got = np.frombuffer(out, np.uint8).reshape(1, 4, 3)
    assert np.abs(got - look.grade(colours / 255, fix, style) * 255).max() < 3


# --- where they are ---


def test_landmarks_become_plate_pixels_and_a_skin_colour() -> None:
    points = np.full((478, 2), 0.5)
    points[0], points[1] = (0.4, 0.3), (0.6, 0.5)
    points[list(face.EYES)] = (0.5, 0.35)
    frame = np.full((960, 540, 3), (185, 128, 105), np.uint8)
    got = face.read_landmarks(points, frame)
    assert got.face == pytest.approx((540, 768, 216, 384)) and got.eyes == pytest.approx((540, 672))
    assert got.skin == (185, 128, 105)


def test_a_lost_face_moves_between_its_neighbours() -> None:
    assert face.fill([(0.0,), None, None, (3.0,), None], (9.0,))[:, 0].tolist() == [0, 1, 2, 3, 3]
    assert face.fill([None, None], (9.0,))[:, 0].tolist() == [9, 9]


def test_smoothing_stops_at_a_jump_cut() -> None:
    x = np.array([[0.0]] * 20 + [[100.0]] * 20)
    kept = face.smooth(x, 3, [20])
    assert kept[19, 0] == pytest.approx(0) and kept[20, 0] == pytest.approx(100)
    assert 20 < face.smooth(x, 3)[19, 0] < 80


def test_the_shake_of_the_background_is_measured() -> None:
    texture = np.random.default_rng(3).normal(120, 40, (motion.SMALL_H + 40, motion.SMALL_W + 40))
    jitter = [0, 3, 0, -3] * 6
    grey = [texture[20 : 20 + motion.SMALL_H, 20 - j : 20 - j + motion.SMALL_W] for j in jitter]
    got = motion.shake(grey, [np.zeros_like(g) for g in grey])
    assert np.corrcoef(got[4:-4, 0], jitter[4:-4])[0, 1] > 0.95
    assert np.abs(got[:, 1]).max() < 2 < np.ptp(got[4:-4, 0])


def test_the_head_outline_comes_from_the_mask() -> None:
    mask = np.asarray(disc(motion.SMALL_H, motion.SMALL_W, 90, 120, 40), np.float64)
    x, top, left, right = motion.head([mask] * 3)[1]
    assert x == pytest.approx(90 * motion.SCALE, abs=6) and top == pytest.approx(80 * motion.SCALE, abs=18)
    assert left < 60 * motion.SCALE and right > 120 * motion.SCALE


# --- the layers ---


def seen(skin: tuple[float, float, float] = (185, 128, 105)) -> FaceFrame:
    return FaceFrame(face=(540, 800, 400, 520), eyes=(540, 740), mouth=(540, 960, 150, 70), skin=skin)


def test_white_balance_is_shared_indoors_and_per_scene_outdoors() -> None:
    faces: dict[str, list[FaceFrame | None]] = {
        "a": [seen((185, 128, 105))] * 3,
        "b": [seen((150, 130, 130)), None],
    }
    shared = picture.corrections(faces, SKIN, per_scene=False)
    own = picture.corrections(faces, SKIN, per_scene=True)
    assert shared["a"] == shared["b"] and own["b"].gain[0] > own["a"].gain[0]
    assert picture.corrections({"a": [None]}, SKIN, True)["a"] == look.Correction()


def test_a_face_in_the_shade_is_lifted_and_never_flickers() -> None:
    dark, fine = seen((90, 58, 48)), seen()
    gain = picture.light([fine] * 30 + [dark] * 30, 30, picture.PictureConfig(skin=SKIN))
    assert gain[0] == pytest.approx(1, abs=0.1) and gain[-1] > 1.8
    assert np.abs(np.diff(gain)).max() < 0.12


class FakeFace:
    def __init__(self, _: Path) -> None: ...

    def find(self, frame: U8, at_ms: int) -> FaceFrame | None:
        return seen() if at_ms else None


class FakeMasks:
    def masks(self, clip: Path, width: int, height: int) -> Iterator[F32]:
        for _ in frames(clip, 90, 160):
            yield disc(height, width, width / 2, height / 2, 400)


@pytest.fixture
def scene(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Edl]:
    (tmp_path / "src/plain").mkdir(parents=True)
    size = "color=c=#806050:s=1080x1920:r=10:d=0.6"
    clip = tmp_path / "src/plain/s01.mp4"
    run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            size,
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            str(clip),
        ]
    )
    monkeypatch.setattr(picture, "MediaPipeFace", FakeFace)
    monkeypatch.setattr(picture, "fetch", lambda name: tmp_path / name)
    monkeypatch.setattr(picture, "masker", FakeMasks)
    cut = SceneCut(start=0, dur=0.6, frames=6, segments=[(0, 0.6)], cuts=[0, 0.3])
    return tmp_path, Edl(total=0.6, fps=10, source="x.mov", scenes={"s01": cut})


@needs_ffmpeg
def test_every_layer_has_the_frames_of_the_shot(
    scene: tuple[Path, Edl], monkeypatch: pytest.MonkeyPatch
) -> None:
    project, edl = scene
    looks = picture.PictureConfig(places={"cam": look.Look(), "noche": look.Look(level=0.4)})
    said: list[str] = []
    done = picture.pictures(project, edl, looks, person=True, jobs=1, say=said.append)
    cam = project / "assets/cam"
    for name in ("cam_s01.mp4", "noche_s01.mp4", "fg_s01.webm"):
        assert probe(cam / name).duration == pytest.approx(0.6, abs=0.05), name
    plain, dark = (next(frames(cam / f"{k}_s01.mp4", 108, 192)) for k in ("cam", "noche"))
    assert plain[5, 5].mean() > 1.5 * dark[5, 5].mean()  # the place is darker
    assert np.abs(plain[96, 54].astype(int) - dark[96, 54]).max() < 8  # the person is not
    raw = [
        "ffmpeg",
        "-v",
        "error",
        "-c:v",
        "libvpx-vp9",
        "-i",
        str(cam / "fg_s01.webm"),
        "-vf",
        "scale=108:192",
    ]
    alpha = np.frombuffer(run([*raw, "-f", "rawvideo", "-pix_fmt", "rgba", "-"]), np.uint8).reshape(
        -1, 192, 108, 4
    )
    assert len(alpha) == 6 and alpha[0, 96, 54, 3] > 250 and alpha[0, 5, 5, 3] < 5
    track = json.loads((cam / "track.json").read_text(encoding="utf-8"))["s01"]
    assert {len(track[k]) for k in ("face", "eyes", "mouth", "head", "shake")} == {6}
    assert done["s01"].seen == pytest.approx(5 / 6, abs=0.01)
    assert (
        (cam / "track.js")
        .read_text(encoding="utf-8")
        .splitlines()[1]
        .startswith("window.CAM_FPS=10;window.CAM_TRACK={")
    )

    def again(*_: object) -> None:
        raise AssertionError("nothing changed, nothing to render")

    with monkeypatch.context() as m:
        m.setattr(picture, "_paint", again)
        assert picture.pictures(project, edl, looks, person=True, jobs=1, say=said.append) == done
        fewer = picture.pictures(project, edl, looks, places=["cam"], jobs=1, say=said.append)
        assert fewer == done  # a scene keeps every layer it has
        slower = looks.model_copy(update={"light_s": 2.0})
        with pytest.raises(AssertionError):
            picture.pictures(project, edl, slower, person=True, jobs=1, say=said.append)


@needs_ffmpeg
def test_a_scene_without_a_clip_says_what_to_do(scene: tuple[Path, Edl]) -> None:
    project, edl = scene
    with pytest.raises(MediaError, match="Run `cut` first"):
        picture.pictures(project, edl, picture.PictureConfig(), only=["s02"], jobs=1)
    with pytest.raises(MediaError, match="no look called dusk"):
        picture.pictures(project, edl, picture.PictureConfig(), places=["dusk"], jobs=1)


# --- running it again ---

LOOKS = picture.PictureConfig(places={"cam": look.Look(), "noche": look.Look(level=0.4)})


class Film:
    """A project whose clips are empty files and whose encoder only writes down what it was asked for."""

    def __init__(self, project: Path, skins: dict[str, tuple[float, float, float]]) -> None:
        self.project, self.skins = project, skins
        self.painted: list[picture.Task] = []
        for k in skins:
            self.take(k, "first")

    def take(self, scene_id: str, name: str) -> None:
        clip = picture.plain(self.project, scene_id)
        clip.parent.mkdir(parents=True, exist_ok=True)
        clip.write_text(name * (len(name) + 1), encoding="utf-8")

    def watch(self, task: picture.Task) -> list[FaceFrame | None]:
        picture.workshop(task)
        return [seen(self.skins[task.scene_id])] * 6

    def paint(self, task: picture.Task, faces: list[FaceFrame | None]) -> picture.SceneTrack:
        self.painted.append(task)
        for layer in picture.layer_files(task):
            layer.parent.mkdir(parents=True, exist_ok=True)
            layer.touch()
        return picture.track(task.scene, faces, [])

    def run(self, *places: str, start: float = 0, **how: Any) -> dict[str, picture.Task]:
        """Run `picture` and return what it painted. `start` moves every scene."""
        self.painted.clear()
        row = SceneCut(start=start, dur=0.6, frames=6, segments=[(start, start + 0.6)], cuts=[0])
        edl = Edl(total=9, fps=10, scenes=dict.fromkeys(self.skins, row))
        picture.pictures(self.project, edl, LOOKS, places, jobs=1, say=lambda _: None, **how)
        return {t.scene_id: t for t in self.painted}


@pytest.fixture
def film(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Film:
    made = Film(tmp_path, {"s01": (185, 128, 105), "s02": (187, 128, 105), "s03": (184, 127, 105)})
    monkeypatch.setattr(picture, "watch", made.watch)
    monkeypatch.setattr(picture, "_paint", made.paint)
    monkeypatch.setattr(picture, "fetch", lambda name: tmp_path / name)
    return made


def test_a_new_take_is_put_in_every_layer_the_scene_has(film: Film) -> None:
    """The page plays them all: one left behind would show the old take."""
    film.run("cam", only=["s01"])
    film.run("noche", person=True, only=["s02"])
    film.take("s01", "second")
    film.take("s02", "second")
    again = film.run("cam")
    assert (again["s01"].places, again["s01"].cut) == (("cam",), False)
    assert (again["s02"].places, again["s02"].cut) == (("cam", "noche"), True)
    assert not film.run("noche", "cam", only=["s02"])  # the same layers in another order


def test_a_new_take_paints_only_its_scene(film: Film) -> None:
    """It moves the start of the others and the average skin by a hair: nothing anybody can see."""
    assert len(film.run("cam")) == 3
    film.take("s01", "second")
    film.skins["s01"] = (188, 129, 105)
    assert list(film.run("cam", start=1.5)) == ["s01"]
    assert not film.run("cam", start=1.5)
    film.skins |= {"s01": (150, 130, 130), "s02": (150, 130, 130)}
    assert len(film.run("cam", start=1.5)) == 3  # other light: everybody follows


def test_the_kept_balance_is_forgotten_when_the_config_changes(film: Film) -> None:
    aim = look.SkinTarget(rgb="#b98069")
    saved = film.project / "light.json"
    kept = picture.LastLight(aim=aim, gain={"s01": (1.1, 1.0, 0.9)})
    saved.write_text(kept.model_dump_json(), encoding="utf-8")
    assert picture.last_light(saved, aim) == kept
    assert not picture.last_light(saved, aim.model_copy(update={"pull": 0.9})).gain


def test_the_models_are_there_before_the_workers_start(film: Film, monkeypatch: pytest.MonkeyPatch) -> None:
    """Two workers would download the same file over each other."""
    order: list[str] = []

    @contextmanager
    def workers(_: int) -> Iterator[Callable[..., Iterable[Any]]]:
        order.append("workers")
        yield map

    monkeypatch.setattr(picture, "workers", workers)
    monkeypatch.setattr(picture, "fetch", order.append)
    monkeypatch.setattr(native_mac, "available", lambda: False)
    film.run("cam")
    film.run("cam", person=True)
    assert order == ["face", "workers", "face", "person", "workers"]


def test_one_scene_alone_aims_at_the_same_skin_as_the_film(film: Film) -> None:
    film.skins["s03"] = (90, 64, 54)  # in the shade
    whole = film.run("cam", per_scene_light=True)["s03"]
    (film.project / "src/looks/light.json").unlink()
    film.take("s03", "second")
    alone = film.run("cam", per_scene_light=True, only=["s03"])
    assert list(alone) == ["s03"] and alone["s03"].looks.skin == whole.looks.skin
