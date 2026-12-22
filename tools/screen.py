"""Film a web page for a video: smooth on any computer, sharp when zoomed, and with the cursor as data.

python -m tools.screen videos/EP/screens/demo.yaml --project videos/EP [--only inicio] [--stills]

A screen recorder drops frames, blurs when you zoom and burns the mouse in. Here the page's clock is stopped
and moved one frame at a time, every frame is photographed at `scale` times its size, and where the cursor
goes and what it clicks is saved, so the film draws its own cursor and knows where to zoom.

The YAML file:
    url: https://example.com/demo
    size: [960, 900]                       # CSS pixels: the box it fills in the film
    scale: 2
    fps: 30                                # the same as the film: 24 if the camera recorded at 24
    hide: ["#sales", ".prompts"]           # never drawn, on any page it opens. CSS only: text=… is refused
    never: ["supplier", "api key"]         # filming stops if one of these can be read on screen
    setup:                                 # not filmed, in real time
      - {click: "text=Start"}
      - {wait: 3}
    shots:
      inicio:                              # → assets/screen/inicio.mp4
        - {drag: [-300, 0], seconds: 3}    # from where the cursor is
        - {move: "text=Catálogo", seconds: 0.8}
        - {click: "button:has-text('Comprar')"}
      _next:                               # a name with _ in front: it happens, but it is not filmed
        - {wait: 12}
      report:
        - {wait: 4, speed: 3}              # 12 s of the page in 4 s of film
        - {type: "hello", into: "#prompt"}
        - {scroll: 600, seconds: 1.2}      # pixels down
        - {run: "document.body.classList.add('x')"}   # takes no time

→ assets/screen/<shot>.mp4 + <shot>.json, and all of them in screens.js:
  window.SCREENS.<shot> = {fps, size, dur, cursor, events}
Only film pages you may show: demo data, no keys, no customers. `never` reads text, form fields and iframes,
not pictures, videos or what CSS writes (::before): look at the stills. A GIF keeps its own pace: use a video.
"""

from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
from collections.abc import Iterable, Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Annotated, Any, Protocol

import yaml
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

BT709 = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
Point = tuple[float, float]
Private = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]  # an empty one hides nothing
PAGE_JS = Path(__file__).with_name("screen_page.js")
ACTIONS = ("wait", "move", "click", "drag", "type", "scroll", "run")
OFF_CAMERA_FPS = 10  # enough to keep a page's timers in order
SCREEN_MS = 1000 / 60  # how often a browser asks a page to draw
HIDES = """s => { const sheet = new CSSStyleSheet(); sheet.insertRule(s + '{display:none!important}');
  if (sheet.cssRules[0].style?.display !== 'none') throw s; }"""


class ScreenError(RuntimeError):
    pass


class Step(BaseModel):
    """One thing to do. Exactly one of the actions is set."""

    model_config = ConfigDict(extra="forbid")

    wait: float | None = None
    move: str | None = None
    click: str | None = None
    drag: Point | None = None
    type: str | None = None
    scroll: float | None = None
    run: str | None = None
    into: str | None = None  # with `type`
    seconds: float | None = None
    speed: float = Field(default=1, gt=0, le=20)  # of the page's time while this is filmed

    @model_validator(mode="after")
    def one_action(self) -> Step:
        given = [k for k in ACTIONS if getattr(self, k) is not None]
        if len(given) != 1:
            raise ValueError(f"a step does one thing, this one has {given or 'nothing'}")
        if self.into and self.type is None:
            raise ValueError("`into` goes with `type`")
        return self


class Screenplay(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str
    size: tuple[int, int] = (960, 900)
    scale: int = Field(default=2, ge=1, le=4)
    fps: int = 30
    locale: str = "es-CO"
    mobile: bool = False
    hide: list[Private] = Field(default_factory=list)
    never: list[Private] = Field(default_factory=list)
    setup: list[Step] = Field(default_factory=list)
    shots: dict[str, list[Step]]

    @model_validator(mode="after")
    def something_to_film(self) -> Screenplay:
        if not any(not name.startswith("_") for name in self.shots):
            raise ValueError("no shot is filmed: every name starts with _")
        return self


class Event(BaseModel):
    t: float
    do: str
    x: float
    y: float
    box: tuple[float, float, float, float] | None = None  # what it was aimed at: x, y, width, height


class Track(BaseModel):
    fps: int
    size: tuple[int, int]
    dur: float
    cursor: list[Point]  # per frame, CSS pixels
    events: list[Event]


class Stage(Protocol):
    """A page whose time only moves when it is told to."""

    def tick(self, ms: float) -> None: ...
    def photo(self) -> bytes: ...
    def point(self, x: float, y: float) -> None: ...
    def press(self) -> None: ...
    def down(self) -> None: ...
    def up(self) -> None: ...
    def key(self, letter: str) -> None: ...
    def wheel(self, dy: float) -> None: ...
    def run(self, script: str) -> None: ...
    def box(self, selector: str) -> tuple[float, float, float, float]: ...
    def reads(self, words: list[str]) -> str | None: ...


def ease(u: float) -> float:
    return u * u * (3 - 2 * u)


def aim(selector: str, box: tuple[float, float, float, float], size: tuple[int, int]) -> Point:
    """The middle of the box. Outside the window a click would reach nothing, and nobody would say so."""
    x, y = box[0] + box[2] / 2, box[1] + box[3] / 2
    if not 0 <= y < size[1]:
        down = round(y - size[1] / 2)
        raise ScreenError(f"{selector!r} is outside the window: put `scroll: {down}` before it")
    if not 0 <= x < size[0]:
        raise ScreenError(f"{selector!r} is outside the window, to the side: film with a wider `size`")
    return x, y


class Camera:
    """Turns steps into frames and keeps the cursor's diary. Knows nothing about browsers."""

    def __init__(self, stage: Stage, play: Screenplay, rolling: bool = True, at: Point | None = None) -> None:
        self.stage, self.play, self.rolling = stage, play, rolling
        self.fps = play.fps if rolling else OFF_CAMERA_FPS
        self.speed = 1.0
        # The mouse is where the last shot left it. The first time it comes in from below.
        self.at: Point = at or (play.size[0] * 0.5, play.size[1] * 1.05)
        self.cursor: list[Point] = []
        self.events: list[Event] = []

    def _frames(self, seconds: float) -> int:
        return max(1, round(seconds * self.fps))

    def _frame(self) -> bytes:
        self.stage.tick(1000 / self.fps * self.speed)
        self.cursor.append((round(self.at[0], 1), round(self.at[1], 1)))
        if not self.rolling:
            return b""
        if self.play.never and (text := self.stage.reads(self.play.never)):
            t = len(self.cursor) / self.fps
            raise ScreenError(f"{t:.1f} s in, the page shows {text!r}. Put its selector in `hide`.")
        return self.stage.photo()

    def _note(self, do: str, box: tuple[float, float, float, float] | None = None) -> None:
        t = round(len(self.cursor) / self.fps, 3)
        self.events.append(Event(t=t, do=do, x=round(self.at[0], 1), y=round(self.at[1], 1), box=box))

    def _go(self, selector: str, seconds: float | None) -> Iterator[bytes]:
        box = self.stage.box(selector)
        yield from self._glide(aim(selector, box, self.play.size), seconds)
        self._note("move", box)

    def _glide(self, b: Point, seconds: float | None) -> Iterator[bytes]:
        a = self.at
        far = ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5
        n = self._frames(seconds if seconds is not None else min(1.1, 0.35 + far / 1200))
        for i in range(1, n + 1):
            u = ease(i / n)
            self.at = (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u)
            self.stage.point(*self.at)
            yield self._frame()

    def film(self, steps: list[Step]) -> Iterator[bytes]:
        for s in steps:
            self.speed = s.speed
            if s.wait is not None:
                for _ in range(self._frames(s.wait)):
                    yield self._frame()
            elif s.move is not None:
                yield from self._go(s.move, s.seconds)
            elif s.click is not None:
                yield from self._go(s.click, s.seconds)
                self._note("click", self.events[-1].box)
                self.stage.press()
                yield self._frame()
            elif s.drag is not None:
                self._note("drag")
                self.stage.down()
                yield from self._glide((self.at[0] + s.drag[0], self.at[1] + s.drag[1]), s.seconds)
                self.stage.up()
            elif s.type is not None:
                yield from self._type(s)
            elif s.scroll is not None:
                n, done = self._frames(s.seconds or 1.0), 0.0
                self._note("scroll")
                for i in range(1, n + 1):
                    want = s.scroll * ease(i / n)
                    self.stage.wheel(want - done)
                    done = want
                    yield self._frame()
            elif s.run is not None:
                self.stage.run(s.run)

    def _type(self, s: Step) -> Iterator[bytes]:
        text = s.type or ""
        if s.into:
            yield from self._go(s.into, None)
            self.stage.press()
        self._note("type")
        per_letter = (s.seconds or len(text) / 18) / max(len(text), 1) * self.fps
        due = 0.0
        for letter in text:
            self.stage.key(letter)
            due += per_letter
            while due >= 1:
                yield self._frame()
                due -= 1

    def track(self) -> Track:
        return Track(
            fps=self.play.fps, size=self.play.size, dur=round(len(self.cursor) / self.play.fps, 4),
            cursor=self.cursor, events=self.events,
        )  # fmt: skip


class ChromeStage:
    """Chrome through Playwright. Its fake clock moves scripts and timers, screen_page.js moves the rest.

    The photo comes straight from Chrome's own command: the same pixels as Playwright's `screenshot`, in half
    the time (218 ms against 406 ms for 1920×1800). It learns the size and scale once instead of getting a
    `clip`: a clip is measured from the top of the page, so after a scroll it photographs white.
    """

    def __init__(self, page: Any, play: Screenplay) -> None:
        self._page = page
        self._chrome = page.context.new_cdp_session(page)
        (w, h), scale = play.size, play.scale
        window = {"width": w, "height": h, "deviceScaleFactor": scale, "mobile": play.mobile}
        self._chrome.send("Emulation.setDeviceMetricsOverride", window)
        self._shot = {"format": "jpeg", "quality": 95}
        self._private = bool(play.hide or play.never)
        self.unmet = set(play.hide)  # what `hide` names and no page has had so far
        self._everywhere("() => __film.hold()")

    def _sight(self, frame: Any) -> list[float] | None:
        """The part of an iframe that is in the picture, measured from its own corner."""
        from playwright.sync_api import Error

        w, h = self._ask(self._page.main_frame, "() => [innerWidth, innerHeight]")
        try:
            b = frame.frame_element().bounding_box()
        except Error:
            return None if frame.is_detached() else [0, 0, w, h]
        if b is None or min(b["x"] + b["width"], w) - max(b["x"], 0) <= 1:
            return None
        if min(b["y"] + b["height"], h) - max(b["y"], 0) <= 1:
            return None
        return [-b["x"], -b["y"], w - b["x"], h - b["y"]]

    def _ask(self, frame: Any, script: str, arg: Any = None) -> Any:
        """A page that is being replaced is asked again once it is there."""
        from playwright.sync_api import Error

        why = ""
        for _ in range(3):
            try:
                return frame.evaluate(script, arg)
            except Error as e:
                why = e.message.splitlines()[0]
            if frame != self._page.main_frame and not (self._private and self._sight(frame)):
                return None
            with suppress(Error):
                frame.wait_for_load_state(timeout=10_000)
        raise ScreenError(f"cannot look inside {frame.url} to check `hide` and `never`: {why}")

    def _everywhere(self, script: str, arg: Any = None) -> list[Any]:
        """In the page and in its iframes."""
        return [said for f in self._page.frames if (said := self._ask(f, script, arg)) is not None]

    def tick(self, ms: float) -> None:
        from playwright.sync_api import Error

        parts = max(1, round(ms / SCREEN_MS))
        for _ in range(parts):
            with suppress(Error):  # an error in one of the page's own timers: a browser only logs it
                self._page.clock.run_for(ms / parts)
            self._everywhere("() => __film.paint()")
        for hidden in self._everywhere("ms => __film.tick(ms)", ms):
            self.unmet -= set(hidden["met"])
            if hidden["drawn"]:
                raise ScreenError(f"the page keeps drawing {hidden['drawn']!r} although it is in `hide`")

    def photo(self) -> bytes:
        return base64.b64decode(self._chrome.send("Page.captureScreenshot", self._shot)["data"])

    def point(self, x: float, y: float) -> None:
        self._page.mouse.move(x, y)

    def press(self) -> None:
        self.down()
        self.up()

    def down(self) -> None:
        self._page.mouse.down()

    def up(self) -> None:
        self._page.mouse.up()

    def key(self, letter: str) -> None:
        self._page.keyboard.press("Enter") if letter == "\n" else self._page.keyboard.type(letter)

    def wheel(self, dy: float) -> None:
        self._page.mouse.wheel(0, dy)

    def run(self, script: str) -> None:
        self._page.evaluate(script)

    def box(self, selector: str) -> tuple[float, float, float, float]:
        found = self._page.locator(selector).filter(visible=True).first
        b = found.bounding_box(timeout=4000) if found.count() else None
        if b is None:
            raise ScreenError(f"nothing visible matches {selector!r}")
        return b["x"], b["y"], b["width"], b["height"]

    def reads(self, words: list[str]) -> str | None:
        for frame in self._page.frames:
            sight = None if frame == self._page.main_frame else self._sight(frame)
            if frame != self._page.main_frame and sight is None:
                continue
            if text := self._ask(frame, "([words, sight]) => __film.reads(words, sight)", [words, sight]):
                return str(text)
        return None


def encoder(play: Screenplay, out: Path) -> list[str]:
    fit = "scale=trunc(iw/2)*2:trunc(ih/2)*2:out_color_matrix=bt709:out_range=tv,format=yuv420p"
    photos = ["-f", "image2pipe", "-framerate", str(play.fps), "-c:v", "mjpeg", "-i", "-"]
    x264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-g", str(play.fps // 2)]
    return ["ffmpeg", "-v", "error", "-y", *photos, "-vf", fit, *x264, *BT709, str(out)]


def write_tracks(folder: Path, tracks: dict[str, Track]) -> None:
    """One file per shot, so two runs can film different shots, and all of them in screens.js for the page."""
    for name, track in tracks.items():
        (folder / f"{name}.json").write_text(track.model_dump_json() + "\n", encoding="utf-8")
    every = {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in sorted(folder.glob("*.json"))}
    text = json.dumps(every, ensure_ascii=False, separators=(",", ":"))
    (folder / "screens.js").write_text(f"window.SCREENS={text};\n", encoding="utf-8")


def other_rate(project: Path, shots: Iterable[str]) -> list[str]:
    """What to say about recordings with another frame rate than the film: it would skip or repeat frames."""
    edl = project / "edl.json"
    if not edl.exists():
        return []
    said, fps = [], json.loads(edl.read_text(encoding="utf-8"))["fps"]
    for name in dict.fromkeys(shots):
        track = project / "assets/screen" / f"{name}.json"
        rate = json.loads(track.read_text(encoding="utf-8"))["fps"] if track.exists() else fps
        if rate != fps:
            said.append(
                f"warning: {name} was filmed at {rate} fps and the film is {fps}, so it will look uneven: "
                f"put `fps: {fps}` in its screenplay and film it again"
            )
    return said


def shoot(camera: Camera, steps: list[Step], out: Path) -> bytes:
    """Film one shot into a file. Returns its last frame. A shot that fails leaves no file behind."""
    last = b""
    with subprocess.Popen(encoder(camera.play, out), stdin=subprocess.PIPE) as ff:
        assert ff.stdin is not None
        try:
            for last in camera.film(steps):
                ff.stdin.write(last)
        except BaseException:
            ff.kill()
            out.unlink(missing_ok=True)
            raise
    if ff.returncode:
        raise ScreenError(f"ffmpeg could not write {out}")
    return last


def film(play: Screenplay, folder: Path, only: list[str], stills: bool) -> dict[str, Track]:
    """Open the page once, do the setup, then the shots in order. The page keeps its state between shots."""
    folder.mkdir(parents=True, exist_ok=True)
    tracks = {}
    wanted = [n for n in play.shots if not n.startswith("_") and (not only or n in only)]
    names, at = list(play.shots), None
    with stage(play) as page:
        for name in names[: names.index(wanted[-1]) + 1]:  # nothing after the last one matters
            steps, rolling = play.shots[name], name in wanted
            camera = Camera(page, play, rolling, at)
            if not rolling:
                for _ in camera.film(steps):
                    pass
                at = camera.at
                continue
            last = shoot(camera, steps, folder / f"{name}.mp4")
            at = camera.at
            if stills:
                (folder / f"{name}_end.jpg").write_bytes(last)
            tracks[name] = camera.track()
            write_tracks(folder, {name: tracks[name]})  # now: a later shot may fail
            print(f"{name}: {tracks[name].dur:.1f} s, {len(tracks[name].events)} events", flush=True)
    return tracks


@contextmanager
def stage(play: Screenplay) -> Iterator[ChromeStage]:
    """Chrome with the page open, prepared, and its time stopped."""
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError as e:
        raise ScreenError("install playwright (see requirements.txt)") from e
    w, h = play.size
    with sync_playwright() as p:
        gpu = ["--enable-gpu", *(["--use-angle=metal"] if sys.platform == "darwin" else [])]
        try:
            browser = p.chromium.launch(channel="chrome", args=gpu)
        except Error:
            browser = p.chromium.launch(args=gpu)  # Playwright's own: `playwright install chromium`
        page = browser.new_context(
            viewport={"width": w, "height": h}, device_scale_factor=play.scale, locale=play.locale,
            is_mobile=play.mobile, has_touch=play.mobile,
        ).new_page()  # fmt: skip
        _check_css(page, play.hide)
        # An init script: every page and iframe that opens from now on starts with it.
        page.add_init_script(f"{PAGE_JS.read_text(encoding='utf-8')}\n__film.hide({json.dumps(play.hide)});")
        page.clock.install()  # before the page: later, its performance.now() would jump back to zero
        page.goto(play.url, wait_until="load", timeout=60_000)
        for s in play.setup:
            _live(page, s, play.size)
        _stop_time(page)
        chrome = ChromeStage(page, play)
        yield chrome
        if chrome.unmet:
            names = ", ".join(sorted(chrome.unmet))
            print(f"warning: `hide` never found {names}. Check the spelling and the stills", flush=True)
        browser.close()


def _check_css(page: Any, selectors: list[str]) -> None:
    """`text=…` finds things to click but hides nothing, and the browser would not say so."""
    from playwright.sync_api import Error

    for selector in selectors:
        try:
            page.evaluate(HIDES, selector)
        except Error as e:
            raise ScreenError(f"`hide` takes CSS (#sales, .prompts): {selector!r} hides nothing") from e


def _stop_time(page: Any) -> None:
    """The clock can only stop at a moment that is still to come, and a busy computer may be late for it."""
    from playwright.sync_api import Error

    for margin in (100, 500, 2500):
        try:
            page.clock.pause_at(page.evaluate("ms => Date.now() + ms", margin) / 1000)  # it takes seconds
            return
        except Error as e:
            if "context was destroyed" in e.message:  # the setup opened another page
                page.wait_for_load_state()
            elif "to the past" not in e.message:
                return  # one of the page's own timers failed on the way: the clock is stopped all the same
    raise ScreenError("could not stop the page's clock: the computer is too busy")


def _press(page: Any, selector: str, size: tuple[int, int]) -> None:
    """Wait for it, then click where it is: a button that pulses is never "stable" for Playwright."""
    page.locator(selector).filter(visible=True).first.wait_for(timeout=15_000)
    b = page.locator(selector).filter(visible=True).first.bounding_box()
    page.mouse.click(*aim(selector, (b["x"], b["y"], b["width"], b["height"]), size))


def _live(page: Any, s: Step, size: tuple[int, int]) -> None:
    """A setup step, in real time and without a camera."""
    if s.wait is not None:
        page.wait_for_timeout(s.wait * 1000)
    elif s.click is not None:
        _press(page, s.click, size)
    elif s.type is not None:
        if s.into:
            _press(page, s.into, size)
        page.keyboard.type(s.type)
    elif s.scroll is not None:
        page.mouse.wheel(0, s.scroll)
    elif s.run is not None:
        page.evaluate(s.run)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m tools.screen",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("screenplay", type=Path)
    ap.add_argument("--project", type=Path, required=True)
    ap.add_argument("--only", nargs="*", default=[], help="film these shots (the others happen off camera)")
    ap.add_argument(
        "--stills", action="store_true", help="also save the last frame of every shot, to look at"
    )
    a = ap.parse_args(argv)
    play = Screenplay.model_validate(yaml.safe_load(a.screenplay.read_text(encoding="utf-8")))
    if unknown := {n for n in a.only if n not in play.shots or n.startswith("_")}:
        ap.error(f"not a filmed shot: {', '.join(sorted(unknown))}")
    folder = a.project / "assets/screen"
    try:
        tracks = film(play, folder, a.only, a.stills)
    except ScreenError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    for line in other_rate(a.project, tracks):
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
