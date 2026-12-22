"""The page filmer: steps become frames and a cursor diary, without a browser."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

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
        if selector == "#below":
            return (100, 1300, 40, 20)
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


def test_a_click_below_the_window_says_how_far_to_scroll() -> None:
    with pytest.raises(screen.ScreenError, match=r"'#below' is outside the window: put `scroll: 860` before"):
        film({"click": "#below"})
    box = {"x": 0, "y": 900, "width": 40, "height": 20}  # the setup clicks without a camera
    button = SimpleNamespace(wait_for=lambda **_: None, bounding_box=lambda: box)
    button.filter = lambda **_: SimpleNamespace(first=button)
    page = SimpleNamespace(locator=lambda _: button, mouse=SimpleNamespace(click=lambda *_: None))
    with pytest.raises(screen.ScreenError, match="put `scroll: 610` before"):
        screen._live(page, Step(click="#buy"), (640, 600))


def test_an_empty_line_in_hide_or_never_is_refused() -> None:
    for private in ({"hide": [" "]}, {"never": [""]}):
        with pytest.raises(ValidationError):
            Screenplay.model_validate({"url": "u", "shots": {"x": [{"wait": 1}]}, **private})


def test_a_recording_with_another_frame_rate_than_the_film_is_named(tmp_path: Path) -> None:
    assert screen.other_rate(tmp_path, ["a"]) == []  # nothing cut yet
    (tmp_path / "edl.json").write_text('{"fps": 24}', encoding="utf-8")
    (tmp_path / "assets/screen").mkdir(parents=True)
    for name, fps in (("a", 30), ("b", 24)):
        (tmp_path / f"assets/screen/{name}.json").write_text(json.dumps({"fps": fps}), encoding="utf-8")
    said = screen.other_rate(tmp_path, ["a", "b", "a", "not_filmed"])
    assert len(said) == 1 and "a was filmed at 30 fps and the film is 24" in said[0]


class FakePage:
    """A page for ChromeStage. `trouble` is what goes wrong, in order: at the clock, then at each question."""

    url = "https://example.com"

    def __init__(self, clock: list[str], answers: list[str]) -> None:
        self.stopped: list[float] = []
        self.waited = 0
        self._clock, self._answers = clock, answers
        self.main_frame, self.frames = self, [self]
        self.clock = SimpleNamespace(pause_at=self._pause, run_for=lambda _: self._fail(self._clock))
        self.context = SimpleNamespace(new_cdp_session=lambda _: SimpleNamespace(send=lambda *_: None))

    def _fail(self, trouble: list[str]) -> None:
        from playwright.sync_api import Error

        if trouble and (text := trouble.pop(0)):
            raise Error(text)

    def _pause(self, at: float) -> None:
        self.stopped.append(at)
        self._fail(self._clock)

    def evaluate(self, script: str, arg: Any = None) -> Any:
        self._fail(self._answers)
        return {"met": [], "drawn": None} if "tick" in script else 1_700_000_000_000 + (arg or 0)

    def wait_for_load_state(self, timeout: float = 0) -> None:
        self.waited += 1


def test_the_clock_stops_today_and_not_in_the_year_58945() -> None:
    pytest.importorskip("playwright")
    page = FakePage(["Cannot fast-forward to the past", "context was destroyed", ""], [])
    screen._stop_time(page)
    assert page.stopped == [1_700_000_000.1, 1_700_000_000.5, 1_700_000_002.5] and page.waited == 1
    broken = FakePage(["ReferenceError: x is not defined"], [])  # a timer of the page: the clock did stop
    screen._stop_time(broken)
    assert len(broken.stopped) == 1


def test_a_page_with_errors_or_on_its_way_to_another_is_still_filmed() -> None:
    pytest.importorskip("playwright")
    page = FakePage(["ReferenceError: x is not defined"], ["", "Execution context was destroyed"])
    stage = screen.ChromeStage(page, Screenplay(url="u", shots={"x": [Step(wait=1)]}))
    stage.tick(1000 / 30)
    assert page.waited == 1
    page._answers[:] = ["it is gone"] * 3
    with pytest.raises(screen.ScreenError, match="cannot look inside https://example.com .*it is gone"):
        stage.tick(1000 / 30)


SLAB = Path(__file__).resolve().parents[1] / "templates/camara/assets/screen.js"
SLAB_JS = """
let box; const el = { style: {}, closest: () => null, querySelector: () => el };
globalThis.window = globalThis; globalThis.gsap = { set: (_, b) => { box = b; } };
globalThis.document = { querySelector: () => el, querySelectorAll: () => [] };
const cursor = [[0, 0], [0, 0]], shot = size => ({ size, fps: 30, dur: 1, cursor, events: [] });
window.SCREENS = { same: shot([640, 600]), wide: shot([1280, 800]), phone: shot([390, 844]) };
const edges = (name, o) => {
  const scr = SCREEN.play("#x", name, { still: true, ...o }), [W, H] = SCREENS[name].size;
  const corners = [...scr.xy(0, [0, 0]), ...scr.xy(0, [W, H])];
  return [box.left, box.top, box.width, box.height, ...corners].map(Math.round);
};
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_slab_takes_the_shape_of_the_recording() -> None:
    """The corners of the page are the corners of the slab, so the cursor is drawn on what it clicks."""
    ask = """let no = ""; try { edges("wide", { box: { w: 960, h: 900 } }); } catch (e) { no = e.message; }
    console.log(JSON.stringify([edges("same"), edges("wide"), edges("phone"), no]));"""
    code = SLAB_JS + SLAB.read_text(encoding="utf-8") + ask
    run = subprocess.run(["node", "-"], input=code, capture_output=True, encoding="utf-8", check=True)
    same, wide, phone, no = json.loads(run.stdout)
    assert same == [60, 140, 960, 900, 60, 140, 1020, 1040]  # as it always was
    assert wide == [60, 140, 960, 600, 60, 140, 1020, 740]
    assert phone == [332, 140, 416, 900, 332, 140, 748, 1040]
    assert "wide is 1280x800, its box 960x900" in no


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
        Step(move="video", seconds=0.1),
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
    assert got["s"].cursor[0] == (30, 120)  # the mouse is where the shot before left it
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


def look(photo: bytes) -> Any:
    """A photo of the page as rows of (blue, green, red)."""
    cv2, numpy = pytest.importorskip("cv2"), pytest.importorskip("numpy")
    return cv2.imdecode(numpy.frombuffer(photo, numpy.uint8), cv2.IMREAD_COLOR).astype(int)


def reds(photo: bytes) -> int:
    """How much of the page is the red of what must not be seen."""
    p = look(photo)
    return int(((p[..., 2] > 180) & (p[..., 1] < 90)).sum())


RED = "display:block;width:40px;height:40px;background:#f00"
HIDDEN = f"""<style>body{{margin:0}}.x,.y{{{RED}}}#top .y{{display:block!important}}</style>
<div class=x></div><div id=top><div class=y></div></div><div class=y style="display:block!important"></div>
<my-card></my-card><div><template shadowrootmode=open><b class=x style="{RED}"></b></template></div>
<iframe srcdoc="<b class=x style='{RED}'></b>" width=90 height=60></iframe>
<script>customElements.define('my-card', class extends HTMLElement {{ constructor() {{ super();
const r = this.attachShadow({{mode:'closed'}}); r.innerHTML = '<b class=x style="{RED}"></b>';
r.adoptedStyleSheets = [new CSSStyleSheet()]; }} }})</script>"""
NEXT = f"""<style>body{{margin:0}}p{{margin:0;height:300px}}.x{{{RED}}}</style>
<div class=x></div><p></p><p style="background:#00f"></p>"""


@needs_chrome
def test_what_is_hidden_stays_hidden_everywhere(tmp_path: Path) -> None:
    """In iframes, in web components, against the page's own !important, and on the next page. That one is
    longer than the window: what the scroll brings in is what is photographed."""
    pytest.importorskip("playwright")
    (tmp_path / "a.html").write_text(HIDDEN, encoding="utf-8")
    (tmp_path / "b.html").write_text(NEXT, encoding="utf-8")
    play = Screenplay(
        url=(tmp_path / "a.html").as_uri(), size=(240, 300), scale=1, hide=[".x", ".y"],
        shots={"s": [Step(wait=1)]},
    )  # fmt: skip
    with screen.stage(play) as page:
        for wrong in ("text=Cliente", "div:has-text('Ana')", "#a /*"):
            with pytest.raises(screen.ScreenError, match="takes CSS"):
                screen._check_css(page._page, [".x", wrong])
        page.tick(33)
        assert reds(page.photo()) == 0
        page._page.goto((tmp_path / "b.html").as_uri())
        page.tick(33)
        assert reds(page.photo()) == 0 and not page.unmet
        page.run("scrollTo(0, 300)")
        page.tick(33)
        assert look(page.photo())[250, 120].tolist() == pytest.approx([255, 0, 0], abs=6)


READABLE = """<style>body{margin:0;height:100%;overflow:hidden;font:12px/14px sans-serif}html{height:100%}
#app{position:fixed;inset:0;overflow:auto}.box{height:14px;width:200px;overflow:hidden}
.pop{position:fixed;top:300px;left:200px}</style><div id=app>
<div>plain alfa</div><input value="field bravo"><input type=password placeholder="empty charlie">
<select><option>other<option selected>choice delta</select><div>two <b>tags</b> echo</div>
<div>two
   lines foxtrot</div><div>line<br>golf</div><my-card></my-card>
<iframe srcdoc="<p>inside hotel</p><p style='margin-top:900px'>under quebec</p>" width=200 height=60></iframe>
<div class=box>first<div class=pop>popup india</div><br>cut romeo</div>
<input type=password value="dots sierra"><input type=checkbox value="tick tango">
<select><option selected>shown<option>closed uniform</select><div style="opacity:0">clear victor</div>
<p style="height:900px"></p><div>below whiskey</div>
<div style="position:absolute;top:0;left:210px"><div>Yan</div><div>kee<br>zu</div>lu
<b style="margin-right:20px">x</b><b>ray</b>
<h6 style="display:flex;margin:0"><b>k</b><b>i</b><b>lo</b></h6></div>
</div>
<script>customElements.define('my-card', class extends HTMLElement { constructor() { super();
this.attachShadow({mode:'open'}).innerHTML = '<div>card juliet</div>' } })</script>"""


@needs_chrome
def test_never_reads_what_a_person_can_read(tmp_path: Path) -> None:
    pytest.importorskip("playwright")
    (tmp_path / "p.html").write_text(READABLE, encoding="utf-8")
    play = Screenplay(
        url=(tmp_path / "p.html").as_uri(), size=(400, 400), scale=1, never=["x"], shots={"s": [Step(wait=1)]}
    )
    seen = [
        "plain alfa",
        "FIELD bravo",
        "empty charlie",
        "choice delta",
        "two tags echo",
        "two lines foxtrot",
    ]
    seen += ["line golf", "inside hotel", "popup india", "card juliet", "kilo"]
    unseen = ["under quebec", "cut romeo", "dots sierra", "tick tango", "closed uniform", "clear victor"]
    unseen += ["below whiskey", "yankee", "zulu", "xray"]  # the last three are the ends of two texts
    with screen.stage(play) as page:
        page.tick(33)
        assert [w for w in seen if not page.reads([w])] == []
        assert [w for w in unseen if page.reads([w])] == []


MOVES = """<style>body{margin:0;height:900px}@keyframes go{to{margin-left:1000px}}
.m{animation:go 10s linear}#still{animation-play-state:paused}#follows{animation:go linear;
animation-timeline:scroll()}</style>
<div id=css class=m></div><div id=rests class=m></div><div id=halts class=m></div><div id=still class=m></div>
<div id=follows></div>
<svg width=9 height=9><circle id=dot r=1><animate attributeName=cx from=0 to=1000 dur=10s /></circle></svg>
<my-card></my-card><iframe id=fr srcdoc="<style>@keyframes go{to{margin-left:1000px}}
#in{animation:go 10s linear}</style><div id=in></div>"></iframe>
<video id=lazy preload=none muted src=v.mp4></video>
<script>window.requestAnimationFrame = window.requestAnimationFrame || window.webkitRequestAnimationFrame;
const raf = window.requestAnimationFrame, at = []; let off;
(function f(t) { if (t) at.push(t); cancelAnimationFrame(off);
raf(f); off = raf(() => at.push('cancelled')); })();
setInterval(() => { nothing.here }, 50);
const inside = `<style>@keyframes go{to{margin-left:1000px}}
i{display:block;animation:go 10s linear}</style><i></i>`;
customElements.define('my-card', class extends HTMLElement { constructor() { super();
this.attachShadow({mode:'open'}).innerHTML = inside } })
const x = e => parseFloat(getComputedStyle(e).marginLeft);
const card = document.querySelector('my-card').shadowRoot;
const places = () => ({ css: x(css), still: x(still), rests: x(rests), halts: x(halts),
  svg: dot.cx.animVal.value, card: x(card.querySelector('i')),
  frame: x(fr.contentDocument.getElementById('in')), video: lazy.currentTime * 100 });</script>"""


@needs_chrome
def test_everything_on_the_page_keeps_the_time_of_the_film(tmp_path: Path) -> None:
    """The page's timers fail all the time, its polyfill keeps its own requestAnimationFrame, and every
    step of the film is as long as the one before."""
    pytest.importorskip("playwright")
    source = ["-f", "lavfi", "-i", "color=black:s=32x32:r=10:d=3", "-pix_fmt", "yuv420p"]
    subprocess.run(["ffmpeg", "-v", "error", *source, str(tmp_path / "v.mp4")], check=True)
    (tmp_path / "p.html").write_text(MOVES, encoding="utf-8")
    play = Screenplay(
        url=(tmp_path / "p.html").as_uri(), size=(240, 180), scale=1, fps=24, shots={"s": [Step(wait=1)]}
    )
    with screen.stage(play) as page:
        ask = page._page.evaluate
        assert abs(ask("Date.now()") / 1000 - time.time()) < 60
        page.tick(1000 / 24)
        page.run("lazy.play(); at.length = 0")
        page.run("rests.style.animationPlayState = 'paused'; halts.getAnimations()[0].pause()")
        ask("() => new Promise(ok => { lazy.readyState ? ok() : lazy.onloadedmetadata = ok; })")
        before = ask("places()")
        for _ in range(12):
            page.tick(1000 / 24)
        moved = {k: v - before[k] for k, v in ask("places()").items()}
        drawn = ask("at")
    assert [moved.pop(k) for k in ("still", "rests", "halts")] == [0, 0, 0]
    assert all(v == pytest.approx(50, abs=2) for v in moved.values()), moved
    assert len(drawn) == 24 and len({round(b - a) for a, b in zip(drawn, drawn[1:], strict=False)}) == 1
