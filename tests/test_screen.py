"""The page filmer: steps become frames and a cursor diary, without a browser."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest
from pydantic import ValidationError

from tools import screen
from tools.screen import Camera, Event, Screenplay, Step, Track


class FakeStage:
    """A page with two buttons. It remembers what was done to it, in order."""

    def __init__(self) -> None:
        self.did: list[str] = []
        self.ms = 0.0
        self.wheeled = 0.0
        self.photos = 0
        self.text = ""

    def tick(self, ms: float) -> None:
        self.ms += ms

    def photo(self) -> bytes:
        self.photos += 1
        return b"jpg"

    def point(self, x: float, y: float) -> None:
        self.did.append(f"at {x:.0f},{y:.0f}")

    def press(self) -> None:
        self.did.append("press")

    def down(self) -> None:
        self.did.append("down")

    def up(self) -> None:
        self.did.append("up")

    def reads(self, words: list[str]) -> str | None:
        return self.text if any(w in self.text for w in words) else None

    def key(self, letter: str) -> None:
        self.did.append(letter)

    def wheel(self, dy: float) -> None:
        self.wheeled += dy

    def run(self, script: str) -> None:
        self.did.append(script)

    def box(self, selector: str) -> tuple[float, float, float, float]:
        if selector == "#none":
            raise screen.ScreenError("nothing visible")
        return (100, 200, 40, 20) if selector == "#a" else (500, 700, 100, 50)


def film(*steps: dict[str, object]) -> tuple[FakeStage, Camera, int]:
    stage = FakeStage()
    play = Screenplay(url="u", fps=30, shots={"x": [Step.model_validate(s) for s in steps]})
    camera = Camera(stage, play)
    return stage, camera, len(list(camera.film(play.shots["x"])))


def test_time_moves_one_frame_per_photo() -> None:
    stage, camera, n = film({"wait": 1}, {"move": "#a", "seconds": 0.5})
    assert n == 45 and stage.ms == pytest.approx(1500)
    assert camera.track().dur == 1.5 and len(camera.cursor) == 45


def test_a_click_happens_where_the_cursor_arrived() -> None:
    stage, camera, _ = film({"click": "#a", "seconds": 0.4})
    assert stage.did[-2:] == ["at 120,210", "press"]
    assert [(e.do, e.x, e.y) for e in camera.events] == [("move", 120, 210), ("click", 120, 210)]
    assert camera.events[1].t == pytest.approx(0.4, abs=0.01) and camera.events[1].box == (100, 200, 40, 20)


def test_the_cursor_never_jumps() -> None:
    _, camera, _ = film({"move": "#a"}, {"wait": 0.2}, {"move": "#b"})
    steps = [
        abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in zip(camera.cursor, camera.cursor[1:], strict=False)
    ]
    assert max(steps) < 70


def test_typing_and_scrolling_take_their_time() -> None:
    stage, _, n = film({"type": "hola", "into": "#a", "seconds": 1}, {"scroll": 300, "seconds": 1})
    assert [d for d in stage.did if len(d) == 1] == list("hola") and stage.wheeled == pytest.approx(300)
    assert n > 60


def test_dragging_holds_the_button_from_start_to_end() -> None:
    stage, camera, n = film({"move": "#a"}, {"drag": (300, 0), "seconds": 1})
    down = stage.did.index("down")
    assert stage.did[-2:] == ["at 420,210", "up"] and stage.did[down - 1] == "at 120,210" and n > 30
    assert camera.events[-1].do == "drag" and camera.events[-1].x == 120


def test_a_time_lapse_moves_the_page_faster_than_the_film() -> None:
    stage, _, n = film({"wait": 2, "speed": 3}, {"wait": 1})
    assert n == 90 and stage.ms == pytest.approx(7000)


def test_off_camera_the_page_lives_but_nothing_is_photographed() -> None:
    stage, play = FakeStage(), Screenplay(url="u", never=["secret"], shots={"x": []})
    stage.text = "secret"
    frames = list(Camera(stage, play, rolling=False).film([Step(wait=12), Step(click="#a")]))
    assert stage.ms > 12_000 and stage.photos == 0 and "press" in stage.did and len(frames) < 140


def test_filming_stops_when_a_forbidden_word_is_on_screen() -> None:
    stage, play = FakeStage(), Screenplay(url="u", never=["Proveedor"], shots={"x": []})
    camera = Camera(stage, play).film([Step(wait=1)])
    assert next(camera) == b"jpg"
    stage.text = "Proveedor: Acme"
    with pytest.raises(screen.ScreenError, match=r"0\.1 s in, the page shows 'Proveedor: Acme'"):
        next(camera)


def test_a_step_does_one_thing() -> None:
    for wrong in ({}, {"wait": 1, "click": "#a"}, {"into": "#a", "wait": 1}, {"clik": "#a"}):
        with pytest.raises(ValidationError):
            Step.model_validate(wrong)


def test_a_screenplay_films_something() -> None:
    with pytest.raises(ValidationError, match="no shot is filmed"):
        Screenplay(url="u", shots={"_only_off_camera": [Step(wait=1)]})


def test_shots_that_were_not_filmed_again_are_kept(tmp_path: Path) -> None:
    def track(x: float) -> Track:
        return Track(fps=30, size=(9, 9), dur=1, cursor=[(x, 0)], events=[Event(t=0, do="move", x=x, y=0)])

    screen.write_tracks(tmp_path, {"a": track(1), "b": track(1)})
    screen.write_tracks(tmp_path, {"b": track(2)})
    data = json.loads(
        (tmp_path / "screens.js").read_text(encoding="utf-8").removeprefix("window.SCREENS=").rstrip(";\n")
    )
    assert data["a"]["cursor"] == [[1, 0]] and data["b"]["cursor"] == [[2, 0]]


needs_chrome = pytest.mark.skipif(
    shutil.which("ffmpeg") is None
    or not Path("/Applications/Google Chrome.app").exists()
    or "CI" in os.environ,
    reason="needs ffmpeg and Chrome on a Mac with a screen",
)

PAGE = """<style>body{margin:0;background:#fff}
div,video{position:absolute;width:40px;height:40px;background:#000}
#c{top:50px;animation:go 1s linear forwards}@keyframes go{to{transform:translateX(200px)}}
video{top:100px;width:60px;background:#fff}#secret{top:0;left:200px;background:#f00}
p{position:absolute;top:150px;height:20px;overflow:hidden;margin:0;font:16px/20px sans-serif}</style>
<div id=j></div><div id=c></div><video src="v.mp4" muted autoplay loop></video><div id=secret></div>
<p id=log>line one<br>hidden Proveedor</p>
<script>let t0,last=0;function f(){const t=performance.now();t0??=t;
if(t<last)document.body.style.background='#f00';last=t;
j.style.left=Math.min(160,(t-t0)/5)+'px';requestAnimationFrame(f)}requestAnimationFrame(f)</script>"""


@needs_chrome
def test_a_real_page_is_filmed_at_its_own_pace(tmp_path: Path) -> None:
    """Script, CSS and <video> all end where one second of page time leaves them; `hide` is not drawn."""
    pytest.importorskip("playwright")
    import subprocess

    from tools.footage.media import frames

    # a video that is black in its first half second and white after
    source = "color=black:s=60x40:r=10:d=0.5[a];color=white:s=60x40:r=10:d=9.5[b];[a][b]concat"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            source,
            "-pix_fmt",
            "yuv420p",
            str(tmp_path / "v.mp4"),
        ],
        check=True,
    )
    page = tmp_path / "p.html"
    page.write_text(PAGE, encoding="utf-8")
    # a video still running when filming starts gets ahead of the page: the red background gives it away
    rewind = "if (!v.paused) document.body.style.background = '#f00'; v.currentTime = 0"
    before = [
        Step(run=f"{{const v = document.querySelector('video'); {rewind}}}"),
        Step(move="#j", seconds=0.1),
    ]
    play = Screenplay(
        url=page.as_uri(), size=(240, 180), scale=1, fps=10, hide=["#secret"], never=["proveedor"],
        shots={"_before": before, "s": [Step(wait=1)]},
    )  # fmt: skip
    got = screen.film(play, tmp_path / "out", [], stills=False)
    shots = [f.astype(int) for f in frames(tmp_path / "out/s.mp4", 240, 180)]
    dark = [f.mean(2) < 90 for f in shots]
    assert list(got) == ["s"] and got["s"].dur == 1 and len(shots) == 10
    assert '"s":{"fps":10' in (tmp_path / "out/screens.js").read_text(encoding="utf-8")
    assert not (tmp_path / "out/_before.mp4").exists()
    assert abs(int(dark[-1][20].argmax()) - 160) < 6 and abs(int(dark[-1][70].argmax()) - 200) < 6
    video = [bool(d[120, 30]) for d in dark]  # black for half a second (0.1 s of it off camera), then white
    assert video[:3] == [True] * 3 and video[4:] == [False] * 6
    assert got["s"].cursor[0] == (180, 20)  # the mouse is where the shot before left it
    assert (
        shots[0][20, 220].min() > 200
    )  # no red: the square is hidden, time never went back, the video was stopped


@needs_chrome
def test_a_real_page_with_a_forbidden_word_leaves_no_file(tmp_path: Path) -> None:
    pytest.importorskip("playwright")
    page = tmp_path / "p.html"
    page.write_text("<p>Precio de proveedor</p>", encoding="utf-8")
    play = Screenplay(
        url=page.as_uri(), size=(240, 180), scale=1, never=["PROVEEDOR"], shots={"s": [Step(wait=1)]}
    )
    with pytest.raises(screen.ScreenError, match="Precio de proveedor"):
        screen.film(play, tmp_path / "out", [], stills=False)
    assert not (tmp_path / "out/s.mp4").exists()
