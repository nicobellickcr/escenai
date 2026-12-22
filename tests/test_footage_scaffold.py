"""The film's first pages, in the creator's look."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tools import estilo
from tools.footage import scaffold
from tools.footage.__main__ import main
from tools.footage.cut import Edl, SceneCut
from tools.footage.media import MediaError

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
SHELL = (TEMPLATES / "shell.html").read_text(encoding="utf-8")


def film(tmp_path: Path) -> Edl:
    rows, at = {}, 0
    for k, frames in (("s01", 125), ("s02", 141)):
        rows[k] = SceneCut(
            start=round(at / 24, 4), dur=round(frames / 24, 4), frames=frames, segments=[], cuts=[0]
        )
        at += frames
    edl = Edl(total=round(at / 24, 4), fps=24, scenes=rows)
    (tmp_path / "edl.json").write_text(edl.model_dump_json(), encoding="utf-8")
    return edl


def test_scenes_start_on_their_frame_and_leave_no_gap(tmp_path: Path) -> None:
    page = scaffold.index_page(SHELL, film(tmp_path), [], captions=False)
    hosts = re.findall(r'<div id="s0\d".*?data-start="([\d.]+)" data-duration="([\d.]+)"', page)
    rows = [(float(a), float(b)) for a, b in hosts]
    assert 'data-duration="11.0833" data-fps="24"' in page and len(rows) == 2
    assert rows[1][0] == pytest.approx(rows[0][0] + rows[0][1], abs=2e-6)
    assert all(a <= frame / 24 for (a, _), frame in zip(rows, (0, 125), strict=True))


def test_a_scene_with_a_cut_out_gets_its_layers(tmp_path: Path) -> None:
    film(tmp_path)
    (tmp_path / "assets/cam").mkdir(parents=True)
    (tmp_path / "assets/cam/fg_s02.webm").touch()
    (tmp_path / "assets/voice").mkdir()
    (tmp_path / "assets/voice/stem.wav").touch()
    assert scaffold.scaffold(tmp_path, TEMPLATES) == ["s01", "s02"]
    one, two = ((tmp_path / f"compositions/s0{i}.html").read_text(encoding="utf-8") for i in (1, 2))
    index = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "fg_s02.webm" in two and "cam_s01.mp4" in one and "fg_" not in one
    assert "{{" not in one + two + index
    linked = re.findall(r'(?:src|href|url\()=?"(assets/(?!voice|cam/)[^"]+)"', index)
    assert len(linked) == 8 and all((tmp_path / f).exists() for f in linked)  # 5 helpers, 3 fonts
    assert 'id="vo"' in index and 'id="bgm"' not in index and 'id="captions"' not in index


def test_pages_that_were_built_are_never_overwritten(tmp_path: Path) -> None:
    film(tmp_path)
    (tmp_path / "compositions").mkdir()
    (tmp_path / "compositions/s01.html").write_text("mine", encoding="utf-8")
    (tmp_path / "compositions/captions.html").write_text("captions", encoding="utf-8")
    assert scaffold.scaffold(tmp_path, TEMPLATES) == ["s02"]
    assert (tmp_path / "compositions/s01.html").read_text(encoding="utf-8") == "mine"
    assert 'id="captions"' in (tmp_path / "index.html").read_text(encoding="utf-8")


def test_a_scene_with_a_filmed_page_gets_the_slab_and_its_shot(tmp_path: Path) -> None:
    film(tmp_path)
    scaffold.scaffold(tmp_path, TEMPLATES, {"s02": "demo"})
    one, two = ((tmp_path / f"compositions/s0{i}.html").read_text(encoding="utf-8") for i in (1, 2))
    assert 'src="assets/screen/demo.mp4"' in two and 'SCREEN.play("#s02-scr", "demo"' in two
    assert "SCREEN" not in one and "{{" not in two
    assert (tmp_path / "assets/screen/screens.js").read_text(encoding="utf-8") == "window.SCREENS={};\n"
    with pytest.raises(MediaError, match="no such scene: s09"):
        scaffold.scaffold(tmp_path, TEMPLATES, {"s09": "demo"})


def test_the_creators_look_goes_on_top(tmp_path: Path) -> None:
    """`tools.estilo apply` finds its place in the page we write."""
    film(tmp_path)
    scaffold.scaffold(tmp_path, TEMPLATES)
    page = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert page.count("</style>") == 1 and estilo.MARK_START not in page


def test_a_changed_shell_says_so(tmp_path: Path) -> None:
    with pytest.raises(MediaError, match="shell.html changed"):
        scaffold.index_page("<html></html>", film(tmp_path), [], captions=False)


def test_a_page_that_exists_is_not_silently_left_without_its_screen(tmp_path: Path) -> None:
    film(tmp_path)
    scaffold.scaffold(tmp_path, TEMPLATES)
    page = tmp_path / "compositions/s02.html"
    before = page.read_text(encoding="utf-8")
    with pytest.raises(MediaError, match="s02.html already exists and doesn't play demo"):
        scaffold.scaffold(tmp_path, TEMPLATES, {"s02": "demo"})
    assert page.read_text(encoding="utf-8") == before
    page.unlink()
    assert scaffold.scaffold(tmp_path, TEMPLATES, {"s02": "demo"}) == ["s02"]
    assert scaffold.scaffold(tmp_path, TEMPLATES, {"s02": "demo"}) == []  # again, after captions or music


def test_layers_the_pages_play_and_nobody_made_are_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    fonts = tmp_path / "fonts"  # a new computer has not downloaded them yet
    fonts.mkdir()
    for family in estilo.FONTS.values():
        (fonts / estilo.font_file(family[0][0])).touch()
    monkeypatch.setattr(estilo, "FONT_DIR", fonts)
    film(tmp_path)
    (tmp_path / "assets/cam").mkdir(parents=True)
    (tmp_path / "assets/cam/cam_s01.mp4").touch()
    assert main(["scenes", "--project", str(tmp_path)]) == 1
    said = capsys.readouterr().out
    assert "nobody made: assets/cam/cam_s02.mp4\n" in said and "`picture`" in said
    (tmp_path / "assets/cam/cam_s02.mp4").touch()
    assert main(["scenes", "--project", str(tmp_path)]) == 0
    (tmp_path / "compositions/s02-old.html").write_text('<video src="assets/cam/fg_s02.webm">')
    assert main(["scenes", "--project", str(tmp_path)]) == 0  # a page set aside is not in the film
