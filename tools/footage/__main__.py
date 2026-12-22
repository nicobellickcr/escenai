"""Edit camera footage: hear it, pick takes, cut.

python -m tools.footage takes CLIP_OR_FOLDER... --project videos/EP [--script videos/EP/script.json]
    joins the clips (a folder: in the order they were filmed), cleans the voice, finds every phrase and
    matches it to the script → takes.md to read, takes.json to edit
python -m tools.footage cut --project videos/EP [--only s03 s04] [--no-clips]
    cuts the picked takes → scene clips, voice stem, edl/schedule/audio_meta/lines/words
python -m tools.footage picture --project videos/EP [--person] [--places cam noche] [--only s03 s04]
    evens the light and colour and cuts the person out → assets/cam/*, track.js (face, head, camera shake)
python -m tools.footage scenes --project videos/EP [--screens s02=demo]
    a page per scene with the camera layers in place (existing pages are kept) and index.html in the creator's
    look; run it again after captions, music or effects are added
Every step can run again: only the scenes that changed are made again.
python -m tools.footage check output/EP/final_v1.mp4 --project videos/EP
    the finished film: words audible, voice above music, captions off the mouth, glitches, banding, accents
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

from tools import estilo
from tools.footage import check, hear, join, scaffold, steps
from tools.footage.face import MediaPipeFace
from tools.footage.media import MediaError
from tools.footage.weights import WeightsError, fetch
from tools.screen import other_rate

ROOT = Path(__file__).resolve().parents[2]


def settings(path: Path = ROOT / "config.yaml") -> steps.FootageConfig:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
    return steps.FootageConfig.model_validate((data or {}).get("footage") or {})


def ears(cfg: steps.FootageConfig) -> hear.Transcriber:
    return hear.CohereNano(fetch("speech"), cfg.language)


def takes_command(a: argparse.Namespace, cfg: steps.FootageConfig) -> int:
    script = a.script or (a.project / "script.json")
    lines = steps.script_lines(script) if script.exists() else []
    source = join.joined([v.expanduser() for v in a.video], a.project)
    found = steps.find_takes(source, a.project, ears(cfg), cfg, lines, a.room)
    never = [r.id for r in found.lines if r.pick is None]
    picked = [(r.id, r.candidates[r.pick]) for r in found.lines if r.pick is not None]
    notes = [f"{k} {c.start:.1f} s [{c.note}] {c.say}" for k, t in picked for c in t.chunks if c.note]
    notes += [
        f"{k} {t.chunks[0].start:.1f} s, not heard: {' '.join(t.missing)}" for k, t in picked if t.missing
    ]
    print(f"{len(found.lines)} lines, {len(found.dropped)} stretches left out → {a.project / 'takes.md'}")
    if notes:
        print("\n".join(["look at:", *notes]))
    elif lines and not never:
        print("every line matches the script")
    if never:
        print(f"NEVER SAID: {', '.join(never)}. Record them or drop them from the script.")
    return 1 if never else 0


def cut_command(a: argparse.Namespace, cfg: steps.FootageConfig) -> int:
    edl = steps.cut_takes(a.project, ears(cfg), cfg, a.only, clips=not a.no_clips)
    jumps = sum(len(s.cuts) - 1 for s in edl.scenes.values())
    print(f"{len(edl.scenes)} scenes, {edl.total:.1f} s, {jumps} jump cuts → {a.project / 'edl.json'}")
    return 0


def picture_command(a: argparse.Namespace, cfg: steps.FootageConfig) -> int:
    tracks = steps.paint(a.project, cfg, a.places, a.person, a.only)
    lost = [k for k, t in tracks.items() if t.seen < 0.9]
    if lost:
        print(f"look at: no face in more than 10% of {', '.join(lost)}")
    return 0


def scenes_command(a: argparse.Namespace, _: steps.FootageConfig) -> int:
    screens = dict(s.split("=", 1) for s in a.screens)
    made = scaffold.scaffold(a.project, ROOT / "templates", screens)
    if estilo.ESTILO.exists():
        estilo.apply(estilo.load(), a.project)
    print(f"{a.project / 'index.html'} written, new pages: {', '.join(made) or 'none'}")
    for line in other_rate(a.project, screens.values()):
        print(line)
    if gone := scaffold.missing_clips(a.project):
        print(f"the pages play files nobody made: {', '.join(gone)}")
        print("make them with `picture`: --places for each look, --person for fg_")
        return 1
    return 0


def check_command(a: argparse.Namespace, cfg: steps.FootageConfig) -> int:
    finder = MediaPipeFace(fetch("face"))
    failed = False
    for f in check.check(a.film, a.project, ears(cfg), finder, cfg.language, cfg.check):
        print(f"{f.level:4}  {f.check:9} {f.text}", flush=True)
        failed |= f.level == "FAIL"
    return 1 if failed else 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m tools.footage",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = p.add_subparsers(required=True)
    t = sub.add_parser("takes", help="hear the recording and propose the takes")
    t.add_argument(
        "video", type=Path, nargs="+", help="a clip, several in the order they were filmed, or their folder"
    )
    t.add_argument("--project", type=Path, required=True)
    t.add_argument("--script", type=Path, help="default: script.json in the project; none = keep everything")
    t.add_argument("--room", choices=["indoor", "outdoor"], help="default: measured")
    t.set_defaults(go=takes_command)
    c = sub.add_parser("cut", help="cut the picked takes")
    c.add_argument("--project", type=Path, required=True)
    c.add_argument("--only", nargs="*", default=[], help="render the picture of these scenes only")
    c.add_argument("--no-clips", action="store_true", help="timing and voice only (seconds)")
    c.set_defaults(go=cut_command)
    v = sub.add_parser("picture", help="even the light and colour, and cut the person out")
    v.add_argument("--project", type=Path, required=True)
    v.add_argument("--places", nargs="*", default=[], help="looks to render (config footage.picture.places)")
    v.add_argument("--person", action="store_true", help="also cut them out, to draw things behind")
    v.add_argument("--only", nargs="*", default=[], help="these scenes only")
    v.set_defaults(go=picture_command)
    s = sub.add_parser("scenes", help="write the scene pages and the index")
    s.add_argument("--project", type=Path, required=True)
    s.add_argument(
        "--screens",
        nargs="*",
        default=[],
        metavar="SCENE=SHOT",
        help="scenes with a filmed page (tools.screen)",
    )
    s.set_defaults(go=scenes_command)
    k = sub.add_parser("check", help="check the finished film")
    k.add_argument("film", type=Path)
    k.add_argument("--project", type=Path, required=True)
    k.set_defaults(go=check_command)
    return p


def main(argv: list[str] | None = None) -> int:
    a = parser().parse_args(argv)
    try:
        return int(a.go(a, settings()))
    except (MediaError, WeightsError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
