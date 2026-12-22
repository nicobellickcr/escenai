"""Every picture layer of a scene in one pass: graded plates, the person cut out, and where they are.

cam/noche_<scene>.mp4       the shot, one file per look in `places`; the person always keeps the `person` look
fg_<scene>.webm             the person alone, with transparency (only with a cut-out)
track.js, track.json        per frame: face, eyes, mouth, head outline, background shake
"""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Callable, Iterable, Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import numpy.typing as npt
from pydantic import BaseModel, Field, TypeAdapter

from tools.footage import cache, cutout, face, look, motion, native_mac, person
from tools.footage.cut import BT709, Edl, SceneCut
from tools.footage.cutout import F32, CutoutConfig, cut_out
from tools.footage.face import (
    F64,
    HEIGHT,
    LOOK_H,
    LOOK_W,
    WIDTH,
    FaceFrame,
    MediaPipeFace,
    fill,
    follow,
    smooth,
)
from tools.footage.look import (
    GAMMA,
    LUMA,
    Correction,
    Look,
    SkinTarget,
    cube,
    exposure,
    hex_rgb,
    own_tone,
    ramp,
    solve,
)
from tools.footage.media import MediaError, frames
from tools.footage.person import masker
from tools.footage.weights import fetch

U8 = npt.NDArray[np.uint8]
FACES: TypeAdapter[list[FaceFrame | None]] = TypeAdapter(list[FaceFrame | None])
SAME_GAIN = 0.03  # white balances closer than this look the same: about 3 levels of 255
SAME_SKIN = 4 / 255  # and so do two measured skins


class PictureConfig(BaseModel, frozen=True):
    skin: SkinTarget = SkinTarget()
    person: Look = Look(contrast=0.10, unify=0.5)
    places: dict[str, Look] = Field(
        default_factory=lambda: {"cam": Look(), "noche": Look(level=0.5, saturation=0.35)}
    )
    place_max_gain: float = 1.3  # a backlit face is lifted more than the sky behind it
    light_s: float = 1.2  # brightness follows the face this slowly, so it never pumps
    cutout: CutoutConfig = CutoutConfig()


class Task(BaseModel, frozen=True):
    """One scene for a worker process."""

    project: Path
    scene_id: str
    scene: SceneCut
    fps: int
    looks: PictureConfig
    fix: Correction = Correction()
    places: tuple[str, ...] = ()
    cut: bool = False


class LastLight(BaseModel):
    """light.json: the colour of the last run, so a new take in one scene doesn't repaint the others."""

    aim: SkinTarget  # as the config had it
    skin: str | None = None  # as it was measured, when the config has none
    gain: dict[str, tuple[float, float, float]] = Field(default_factory=dict)


class SceneTrack(BaseModel):
    """Per frame, scene-local, in pixels of the 1080x1920 plate."""

    cuts: list[float]
    face: list[tuple[float, float, float, float]]  # centre x, centre y, width, height
    eyes: list[tuple[float, float]]
    mouth: list[tuple[float, float, float, float]]
    head: list[tuple[float, float, float, float]]  # centre x, top of the hair, left, right
    shake: list[tuple[float, float]]
    seen: float  # share of frames with a face


def plain(project: Path, scene_id: str) -> Path:
    return project / "src/plain" / f"{scene_id}.mp4"


def workshop(task: Task) -> Path:
    """Where a scene keeps its look files and what was already done."""
    folder = task.project / "src/looks" / task.scene_id
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def cut_frames(scene: SceneCut, fps: int) -> list[int]:
    return [round(c * fps) for c in scene.cuts[1:]]


# --- pass 1: where the person is and what light they are in ---


def watch(task: Task) -> list[FaceFrame | None]:
    """The face in every frame. A new finder per scene: it follows a face, it doesn't look for one again."""
    clip, saved = plain(task.project, task.scene_id), workshop(task) / "faces.json"
    mark, made = saved.with_suffix(".key"), cache.key(cache.stamp(clip), task.fps, cache.code(face))
    if cache.fresh(mark, made, [saved]):
        return FACES.validate_json(saved.read_bytes())
    finder = MediaPipeFace(fetch("face"))
    found = list(follow(finder, frames(clip, LOOK_W, LOOK_H, "rgb24"), task.fps))
    saved.write_bytes(FACES.dump_json(found))
    cache.remember(mark, made)
    return found


def with_own_skin(
    looks: PictureConfig, faces: dict[str, list[FaceFrame | None]], last: str | None = None
) -> PictureConfig:
    """No skin colour in the config: aim at this person's own, as the whole recording shows it."""
    seen = [f.skin for found in faces.values() for f in found if f is not None]
    if looks.skin.rgb is not None or not seen:
        return looks
    tone = own_tone(np.median(np.array(seen), 0).tolist())
    if last and np.abs(hex_rgb(last) - hex_rgb(tone)).max() < SAME_SKIN:
        tone = last
    return looks.model_copy(update={"skin": looks.skin.model_copy(update={"rgb": tone})})


def corrections(
    faces: dict[str, list[FaceFrame | None]], target: SkinTarget, per_scene: bool
) -> dict[str, Correction]:
    """One white balance per recording, or per scene when the light changes on the way."""
    skins = {k: [f.skin for f in v if f is not None] for k, v in faces.items()}
    everything = [s for v in skins.values() for s in v]
    if not everything:
        return {k: Correction() for k in faces}
    overall = np.median(np.array(everything), 0)
    out = {}
    for k, v in skins.items():
        own = np.median(np.array(v), 0) if per_scene and v else overall
        out[k] = solve(own.tolist(), target)
    return out


def last_light(saved: Path, aim: SkinTarget) -> LastLight:
    """What the last run used. Forgotten when the config asks for another skin."""
    last = LastLight.model_validate_json(saved.read_bytes()) if saved.exists() else LastLight(aim=aim)
    return last if last.aim == aim else LastLight(aim=aim)


def steady(fixes: dict[str, Correction], last: LastLight) -> dict[str, Correction]:
    """The last run's balance wherever the new one looks the same: any new take moves the average a hair."""
    out = {}
    for k, fix in fixes.items():
        before = last.gain.get(k, fix.gain)
        same = max(abs(a - b) for a, b in zip(before, fix.gain, strict=True)) < SAME_GAIN
        out[k] = Correction(gain=before) if same else fix
    return out


def settle(
    project: Path, looks: PictureConfig, faces: dict[str, list[FaceFrame | None]], per_scene: bool
) -> tuple[PictureConfig, dict[str, Correction]]:
    """The skin to aim at and the white balance of every scene, remembered for the next run."""
    saved = project / "src/looks/light.json"
    last = last_light(saved, looks.skin)
    looks = with_own_skin(looks, faces, last.skin)
    fixes = steady(corrections(faces, looks.skin, per_scene), last)
    now = LastLight(aim=last.aim, skin=looks.skin.rgb, gain=last.gain | {k: c.gain for k, c in fixes.items()})
    saved.write_text(now.model_dump_json(), encoding="utf-8")
    return looks, fixes


def light(faces: Sequence[FaceFrame | None], fps: int, looks: PictureConfig, cuts: Sequence[int] = ()) -> F64:
    """Linear gain per frame that keeps the face equally bright."""
    if not any(faces):
        return np.ones(max(len(faces), 1))
    luma = fill([(float(np.dot(f.skin, LUMA)) / 255,) if f else None for f in faces], (0.5,))
    calm = smooth(luma, looks.light_s * fps / 2, cuts)
    return np.array([exposure(float(y), looks.skin) for y in calm[:, 0]])


# --- pass 2: the layers ---


def brighten(frame: U8, gain: float) -> U8:
    """Exposure in linear light with a soft top, as a table look-up. Black hair and cloth stay black."""
    x = np.linspace(0, 1, 256)
    x = x * (1 + (gain ** (1 / GAMMA) - 1) * (0.2 + 0.8 * ramp(x, 0.05, 0.3)))
    x = np.where(x > 0.8, 0.8 + 0.2 * (1 - np.exp(-(x - 0.8) / 0.2)), x) if gain > 1 else x
    return np.asarray(cv2.LUT(frame, np.asarray(np.round(np.clip(x, 0, 1) * 255), np.uint8)), np.uint8)


def encoder(task: Task, out: Path) -> list[str]:
    """One ffmpeg for every layer. With a cut-out each frame is twice as tall: the shot, then the person."""
    n, names = len(task.places), task.places
    x264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-g", str(task.fps // 2), *BT709]
    tv = "scale=out_color_matrix=bt709:out_range=tv,setsar=1"
    height, pixels = (2 * HEIGHT, "bgra") if task.cut else (HEIGHT, "bgr24")
    head = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", pixels, "-s", f"{WIDTH}x{height}",
            "-r", str(task.fps), "-i", "-", "-filter_complex"]  # fmt: skip
    if not task.cut:
        graph = f"[0:v]format=gbrp,split={n}" + "".join(f"[p{i}]" for i in range(n))
        for i, name in enumerate(names):
            graph += f";[p{i}]lut3d={name}.cube:interp=tetrahedral,{tv},format=yuv420p[o{i}]"
        outs: list[str] = []
    else:
        graph = "[0:v]split=2[a][b];"
        graph += f"[a]crop={WIDTH}:{HEIGHT}:0:0,format=gbrp,split={n}" + "".join(f"[p{i}]" for i in range(n))
        graph += f";[b]crop={WIDTH}:{HEIGHT}:0:{HEIGHT},format=gbrap,lut3d=person.cube:interp=tetrahedral"
        graph += f",split={n + 1}" + "".join(f"[h{i}]" for i in range(n + 1))
        for i, name in enumerate(names):
            graph += f";[p{i}]lut3d={name}.cube:interp=tetrahedral[q{i}]"
            graph += f";[q{i}][h{i}]overlay=format=gbrp,{tv},format=yuv420p[o{i}]"
        graph += f";[h{n}]{tv},format=yuva420p[fg]"
        outs = ["-map", "[fg]", "-c:v", "libvpx-vp9", "-b:v", "0", "-crf", "15", "-deadline", "realtime",
                "-cpu-used", "6", "-row-mt", "1", "-g", str(task.fps), *BT709,
                str(out / f"fg_{task.scene_id}.webm")]  # fmt: skip
    for i, name in enumerate(names):
        outs = ["-map", f"[o{i}]", *x264, str(out / f"{name}_{task.scene_id}.mp4"), *outs]
    return [*head, graph, *outs]


def _layers(task: Task, gains: F64, small: list[tuple[F64, F64]]) -> Iterator[U8]:
    clip = plain(task.project, task.scene_id)
    shot = frames(clip, WIDTH, HEIGHT)
    if not task.cut:
        for i, frame in enumerate(shot):
            yield brighten(frame, float(gains[min(i, len(gains) - 1)]))
        return
    for i, (frame, mask) in enumerate(zip(shot, masker().masks(clip, WIDTH, HEIGHT), strict=False)):
        gain = float(gains[min(i, len(gains) - 1)])
        them = cut_out(frame, mask, task.looks.cutout)
        small.append((_small(frame) @ np.array([0.114, 0.587, 0.299]), _small(mask)))
        yield np.asarray(
            cv2.cvtColor(brighten(frame, min(gain, task.looks.place_max_gain)), cv2.COLOR_BGR2BGRA)
        )
        yield np.asarray(cv2.merge([brighten(them.colour, gain), np.asarray(them.alpha * 255, np.uint8)]))


def _small(x: F32 | U8) -> F64:
    size = (motion.SMALL_W, motion.SMALL_H)
    return np.asarray(cv2.resize(x, size, interpolation=cv2.INTER_AREA), np.float64)


def layer_files(task: Task) -> list[Path]:
    out = task.project / "assets/cam"
    plates = [out / f"{name}_{task.scene_id}.mp4" for name in task.places]
    return [*plates, out / f"fg_{task.scene_id}.webm"] if task.cut else plates


def paint(task: Task, faces: Sequence[FaceFrame | None]) -> SceneTrack:
    """Write the layers of one scene and return where the person is in it. Skips what is up to date."""
    saved = workshop(task) / "track.json"
    recipe = task.model_dump(mode="json", exclude={"project", "scene"})  # when it plays changes nothing
    clip = cache.stamp(plain(task.project, task.scene_id))
    code = cache.code(cutout, face, look, motion, person, sys.modules[__name__])
    made = cache.key(clip, recipe, task.scene.cuts, code)
    if cache.fresh(saved.with_suffix(".key"), made, [saved, *layer_files(task)]):
        return SceneTrack.model_validate_json(saved.read_bytes())
    found = _paint(task, faces)
    saved.write_text(found.model_dump_json(), encoding="utf-8")
    cache.remember(saved.with_suffix(".key"), made)
    return found


def _paint(task: Task, faces: Sequence[FaceFrame | None]) -> SceneTrack:
    work = workshop(task)
    out = (task.project / "assets/cam").resolve()
    out.mkdir(parents=True, exist_ok=True)
    (work / "person.cube").write_text(
        cube(task.fix, task.looks.person, skin=task.looks.skin.rgb), encoding="ascii"
    )
    for name in task.places:
        (work / f"{name}.cube").write_text(
            cube(task.fix, task.looks.places[name], skin=task.looks.skin.rgb), encoding="ascii"
        )
    cuts = cut_frames(task.scene, task.fps)
    small: list[tuple[F64, F64]] = []
    with subprocess.Popen(encoder(task, out), stdin=subprocess.PIPE, stderr=subprocess.PIPE, cwd=work) as p:
        assert p.stdin is not None and p.stderr is not None
        try:
            for raw in _layers(task, light(faces, task.fps, task.looks, cuts), small):
                p.stdin.write(raw.data)
            p.stdin.close()
        except BrokenPipeError:
            pass
        if p.wait():
            raise MediaError(f"{task.scene_id}: {p.stderr.read().decode(errors='replace')[-600:]}")
    return track(task.scene, faces, cuts, small)


def track(
    scene: SceneCut,
    faces: Sequence[FaceFrame | None],
    cuts: Sequence[int],
    small: Sequence[tuple[F64, F64]] = (),
) -> SceneTrack:
    middle = (WIDTH / 2, HEIGHT * 0.42)
    face = smooth(fill([f.face if f else None for f in faces], (*middle, 420, 560)), 2, cuts)
    eyes = smooth(fill([f.eyes if f else None for f in faces], middle), 2, cuts)
    mouth = smooth(fill([f.mouth if f else None for f in faces], (middle[0], 960, 160, 80)), 1, cuts)
    if small:
        head = motion.head([m for _, m in small], cuts)
        move = motion.shake([g for g, _ in small], [m for _, m in small], cuts)
    else:  # no mask: hair and ears are a fixed share of the face
        cx, cy, w, h = face.T
        head = np.stack([cx, cy - h * 0.88, cx - w * 0.62, cx + w * 0.62], 1)
        move = np.zeros((len(faces), 2))
    return SceneTrack.model_validate(
        {
            "cuts": scene.cuts, "face": face.round(1).tolist(), "eyes": eyes.round(1).tolist(),
            "mouth": mouth.round(1).tolist(), "head": head.round().tolist(), "shake": move.round(1).tolist(),
            "seen": round(sum(f is not None for f in faces) / max(len(faces), 1), 3),
        }
    )  # fmt: skip


def write_tracks(project: Path, tracks: dict[str, SceneTrack], fps: int) -> None:
    """track.json for the checks, track.js for the page. Scenes that were not rendered again are kept."""
    path = project / "assets/cam/track.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data |= {k: t.model_dump() for k, t in tracks.items()}
    data = dict(sorted(data.items()))
    text = json.dumps(data, separators=(",", ":"))
    path.write_text(text + "\n", encoding="utf-8")
    note = "/* per frame, scene-local, px of the 1080x1920 plate: see tools/footage/picture.py */"
    (project / "assets/cam/track.js").write_text(
        f"{note}\nwindow.CAM_FPS={fps};window.CAM_TRACK={text};\n", encoding="utf-8"
    )


def _tasks(
    project: Path, cut: Edl, looks: PictureConfig, places: Sequence[str], person: bool
) -> dict[str, Task]:
    """Every scene with a clip. Its page may play layers from an earlier run, so a scene keeps all it has."""
    chosen, cam = tuple(places) or tuple(looks.places), project / "assets/cam"
    out = {}
    for k, s in cut.scenes.items():
        if not plain(project, k).exists():
            continue
        has = tuple(p for p in looks.places if p in chosen or (cam / f"{p}_{k}.mp4").exists())
        cut_out_too = person or (cam / f"fg_{k}.webm").exists()
        out[k] = Task(
            project=project, scene_id=k, scene=s, fps=cut.fps, looks=looks, places=has, cut=cut_out_too
        )
    return out


def _download_models(cut_out_too: bool) -> None:
    """Before the workers start: two of them would download the same file over each other."""
    fetch("face")
    if cut_out_too and not native_mac.available():
        fetch("person")


@contextmanager
def workers(jobs: int) -> Iterator[Callable[..., Iterable[Any]]]:
    """map() spread over processes, or right here when one job is enough."""
    if jobs < 2:
        yield map
        return
    with ProcessPoolExecutor(jobs) as pool:
        yield pool.map


def pictures(
    project: Path,
    cut: Edl,
    looks: PictureConfig,
    places: Sequence[str] = (),
    person: bool = False,
    per_scene_light: bool = False,
    only: Sequence[str] = (),
    jobs: int = 2,
    say: Callable[[str], None] = print,
) -> dict[str, SceneTrack]:
    """Grade (and cut out) every scene, or `only` some. Scenes that are up to date are not made again.

    Indoors the white balance always looks at the whole recording, so one scene never drifts from the rest.
    A scene keeps the layers it already has; to drop a cut-out delete its fg_<scene>.webm.
    """
    unknown = [p for p in places if p not in looks.places]
    if unknown:
        raise MediaError(f"no look called {', '.join(unknown)}. In config: {', '.join(looks.places)}")
    missing = [k for k in only or cut.scenes if k not in cut.scenes or not plain(project, k).exists()]
    if missing:
        raise MediaError(f"no clip for {', '.join(missing)}. Run `cut` first, or name others with --only")
    tasks = _tasks(project, cut, looks, places, person)
    _download_models(any(t.cut for t in tasks.values()))
    with workers(jobs) as each:
        faces = dict(zip(tasks, each(watch, tasks.values()), strict=True))
        looks, fixes = settle(project, looks, faces, per_scene_light)
        todo = {
            k: t.model_copy(update={"fix": fixes[k], "looks": looks})
            for k, t in tasks.items()
            if not only or k in only
        }
        done: dict[str, SceneTrack] = {}
        for k, t in zip(todo, each(paint, todo.values(), [faces[k] for k in todo]), strict=True):
            done[k] = t
            balance = " ".join(f"{g:.2f}" for g in fixes[k].gain)
            say(f"picture {k}: face in {t.seen:.0%} of the frames, balance {balance}")
    write_tracks(project, done, cut.fps)
    return done
