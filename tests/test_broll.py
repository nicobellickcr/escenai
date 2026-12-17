"""tools.broll: stock parsing (Pixabay, Pexels), source choice, local matching, config defaults,
the paid-shot gate and caps, the log and the grade command. No network, no real ffmpeg."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

import httpx
import pytest

import tools.broll as broll
from tools.broll import (
    CINE_GRADE,
    PAID_OFF_MSG,
    BrollConfig,
    BrollError,
    Candidate,
    LocalSource,
    PexelsSource,
    PixabaySource,
    RunwaySource,
    SpendLedger,
    best_pexels_file,
    best_pixabay_file,
    generate,
    grade_cmd,
    load_config,
    parse_pexels,
    parse_pixabay,
    pick_stock_source,
    place,
)

CFG = BrollConfig(
    monthly_cap_usd=1.0,
    episode_cap_usd=0.6,
    runway_model="gen4_turbo",
    runway_usd_per_s=0.05,
    grade="eq=saturation=0.85",
    max_clip_s=6,
)

PEXELS_PAYLOAD: dict[str, Any] = {
    "videos": [
        {
            "id": 42,
            "url": "https://www.pexels.com/video/42/",
            "image": "https://img/42.jpg",
            "duration": 12,
            "user": {"name": "Ana"},
            "video_files": [
                {"file_type": "video/mp4", "width": 3840, "height": 2160, "link": "https://v/4k.mp4"},
                {"file_type": "video/mp4", "width": 1080, "height": 1920, "link": "https://v/portrait.mp4"},
                {"file_type": "video/mp4", "width": 1920, "height": 1080, "link": "https://v/hd.mp4"},
                {"file_type": "video/mp4", "width": 640, "height": 360, "link": "https://v/sd.mp4"},
            ],
            "video_pictures": [{"picture": "https://p/0.jpg"}, {"picture": "https://p/1.jpg"}],
        }
    ]
}

# Shape from https://pixabay.com/api/docs/ (checked 2026-12-17); tiny's url empty on purpose.
PIXABAY_PAYLOAD: dict[str, Any] = {
    "total": 1,
    "totalHits": 1,
    "hits": [
        {
            "id": 125,
            "pageURL": "https://pixabay.com/videos/id-125/",
            "type": "film",
            "duration": 9,
            "user": "Luis",
            "videos": {
                "large": {
                    "url": "https://cdn/l.mp4",
                    "width": 3840,
                    "height": 2160,
                    "thumbnail": "https://t/l.jpg",
                },
                "medium": {
                    "url": "https://cdn/m.mp4",
                    "width": 1920,
                    "height": 1080,
                    "thumbnail": "https://t/m.jpg",
                },
                "small": {
                    "url": "https://cdn/s.mp4",
                    "width": 1280,
                    "height": 720,
                    "thumbnail": "https://t/s.jpg",
                },
                "tiny": {"url": "", "width": 0, "height": 0, "thumbnail": ""},
            },
        }
    ],
}


def mock_client(handler: Any) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


# --- stock parsing -------------------------------------------------------------------------------
def test_prefers_the_portrait_1080_rendition() -> None:
    files = PEXELS_PAYLOAD["videos"][0]["video_files"]
    assert best_pexels_file(files)["link"] == "https://v/portrait.mp4"


def test_falls_back_to_closest_landscape_over_720() -> None:
    files: list[dict[str, object]] = [
        {"file_type": "video/mp4", "width": 640, "height": 360, "link": "sd"},
        {"file_type": "video/mp4", "width": 1920, "height": 1080, "link": "hd"},
        {"file_type": "video/mp4", "width": 3840, "height": 2160, "link": "4k"},
    ]
    assert best_pexels_file(files)["link"] == "hd"


def test_parse_pexels_keeps_licence_author_and_page() -> None:
    [c] = parse_pexels(PEXELS_PAYLOAD)
    assert (c.id, c.author, c.page_url, c.duration) == ("42", "Ana", "https://www.pexels.com/video/42/", 12.0)
    assert "Pexels License" in c.license and c.preview == "https://p/1.jpg"


def test_pixabay_best_file_is_the_1080_short_side_and_skips_empty_urls() -> None:
    assert best_pixabay_file(PIXABAY_PAYLOAD["hits"][0]["videos"])["url"] == "https://cdn/m.mp4"
    portrait = {
        "large": {"url": "L", "width": 2160, "height": 3840},
        "medium": {"url": "M", "width": 1080, "height": 1920},
        "small": {"url": "S", "width": 1920, "height": 1080},
    }
    assert best_pixabay_file(portrait)["url"] == "M"
    with pytest.raises(BrollError, match="Pixabay"):
        best_pixabay_file({"tiny": {"url": "", "width": 0, "height": 0}})


def test_one_hit_without_a_file_is_skipped_not_fatal() -> None:
    bad_pexels = {"id": 1, "video_files": [{"file_type": "video/webm", "link": "x"}]}
    assert [c.id for c in parse_pexels({"videos": [bad_pexels, *PEXELS_PAYLOAD["videos"]]})] == ["42"]
    bad_pixabay = {"id": 2, "videos": {"tiny": {"url": "", "width": 0, "height": 0}}}
    assert [c.id for c in parse_pixabay({"hits": [bad_pixabay, *PIXABAY_PAYLOAD["hits"]]})] == ["125"]


def test_parse_pixabay_keeps_licence_author_page_and_thumbnail() -> None:
    [c] = parse_pixabay(PIXABAY_PAYLOAD)
    assert (c.source, c.id, c.author, c.page_url) == (
        "pixabay",
        "125",
        "Luis",
        "https://pixabay.com/videos/id-125/",
    )
    assert (c.download, c.width, c.height, c.duration) == ("https://cdn/m.mp4", 1920, 1080, 9.0)
    assert c.preview == "https://t/m.jpg" and "Pixabay Content License" in c.license


def test_pixabay_search_sends_documented_params_and_caches_24h(tmp_path: Path) -> None:
    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, json=PIXABAY_PAYLOAD)

    src = PixabaySource("k123", mock_client(handler), cache_dir=tmp_path)
    assert len(src.search("data center", 2)) == 1
    p = seen[0].url.params
    assert (p["key"], p["q"], p["video_type"], p["safesearch"], p["per_page"]) == (
        "k123", "data center", "film", "true", "3",
    )  # fmt: skip
    src.search("data center", 2)
    assert len(seen) == 1  # served from the cache
    [cached] = list(tmp_path.iterdir())
    assert "k123" not in cached.read_text(encoding="utf-8") and "k123" not in cached.name
    old = cached.stat().st_mtime - 25 * 3600
    os.utime(cached, (old, old))
    src.search("data center", 2)
    assert len(seen) == 2  # stale after 24 h


def test_pixabay_bad_key_and_rate_limit_are_fixable_errors() -> None:
    bad = mock_client(lambda r: httpx.Response(400, text="[ERROR 400] Invalid or missing API key"))
    with pytest.raises(BrollError, match="PIXABAY_API_KEY"):
        PixabaySource("bad", bad, cache_dir=None).search("x", 3)
    busy = mock_client(lambda r: httpx.Response(429, text="API rate limit exceeded"))
    with pytest.raises(BrollError, match="espera un minuto"):
        PixabaySource("k", busy, cache_dir=None).search("x", 3)


def test_pexels_search_sends_the_key_and_portrait() -> None:
    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, json=PEXELS_PAYLOAD)

    src = PexelsSource("k123", mock_client(handler))
    assert len(src.search("data center", 5)) == 1
    assert seen[0].headers["Authorization"] == "k123"
    assert seen[0].url.params["orientation"] == "portrait" and seen[0].url.params["per_page"] == "5"


def test_pexels_bad_key_is_a_fixable_error() -> None:
    src = PexelsSource("bad", mock_client(lambda r: httpx.Response(401)))
    with pytest.raises(BrollError, match="PEXELS_API_KEY"):
        src.search("x", 1)


# --- source choice -------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("env", "expected"),
    [
        ({"PIXABAY_API_KEY": "a", "PEXELS_API_KEY": "b"}, "pixabay"),
        ({"PEXELS_API_KEY": "b"}, "pexels"),
        ({"PIXABAY_API_KEY": "  ", "PEXELS_API_KEY": "b"}, "pexels"),
    ],
)
def test_default_source_follows_the_keys(env: dict[str, str], expected: str) -> None:
    assert pick_stock_source(env) == expected


def test_no_stock_key_explains_how_to_get_one() -> None:
    with pytest.raises(BrollError, match="PIXABAY_API_KEY") as e:
        pick_stock_source({})
    assert "--source local" in str(e.value) and "chat" in str(e.value)


def test_cli_auto_picks_from_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)  # no .env here
    monkeypatch.delenv("PIXABAY_API_KEY", raising=False)
    monkeypatch.setenv("PEXELS_API_KEY", "pk")
    client = mock_client(lambda r: httpx.Response(200))
    assert broll.stock_source(None, tmp_path, client).name == "pexels"
    monkeypatch.setenv("PIXABAY_API_KEY", "xk")
    assert broll.stock_source(None, tmp_path, client).name == "pixabay"
    assert broll.stock_source("local", tmp_path, client).name == "local"


def test_missing_key_message_never_echoes_values(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("RUNWAY_API_KEY", raising=False)
    monkeypatch.setenv("PEXELS_API_KEY", "secret-value")
    with pytest.raises(BrollError, match="Falta RUNWAY_API_KEY") as e:
        broll.env_key("RUNWAY_API_KEY", "x")
    assert "secret-value" not in str(e.value)


# --- local ---------------------------------------------------------------------------------------
def test_local_source_matches_all_terms_in_the_file_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(broll, "probe_duration", lambda p: 4.0)
    sub = tmp_path / "ciudad"
    sub.mkdir()
    for name in ["ciudad_noche_trafico.mp4", "ciudad_dia.mp4", "notes.txt"]:
        (sub / name).write_bytes(b"")
    hits = LocalSource(tmp_path).search("Ciudad noche", 5)
    assert [h.id for h in hits] == ["ciudad_noche_trafico.mp4"]
    assert hits[0].license == "material propio" and hits[0].duration == 4.0
    assert Path(hits[0].download) == sub / "ciudad_noche_trafico.mp4"


def test_missing_local_folder_is_an_error_not_zero_results(tmp_path: Path) -> None:
    with pytest.raises(BrollError, match="No existe la carpeta"):
        LocalSource(tmp_path / "no-existe").search("calle", 5)


def test_contact_sheet_numbers_tiles_even_without_a_preview(tmp_path: Path) -> None:
    from PIL import Image

    sheet = Image.open(broll.contact_sheet([b"", b"not an image"], tmp_path / "s.jpg")).convert("RGB")
    tile = [px for _, px in sheet.crop((0, 0, 40, 30)).getcolors(4096) or [] if isinstance(px, tuple)]
    # JPEG smears the tiny default font, so check for warm ink on the cool background, not an exact hex
    assert any(c[0] - broll.SHEET_BG[0] > 60 for c in tile)  # the "1" is drawn


# --- config --------------------------------------------------------------------------------------
def test_no_config_or_no_broll_section_gives_safe_defaults(tmp_path: Path) -> None:
    assert load_config(tmp_path) == BrollConfig()
    (tmp_path / "config.yaml").write_text("video:\n  fps: 30\n", encoding="utf-8")
    cfg = load_config(tmp_path)
    assert cfg == BrollConfig() and not cfg.paid_enabled
    assert (cfg.runway_model, cfg.runway_usd_per_s, cfg.max_clip_s, cfg.grade) == (
        "gen4_turbo", 0.05, 6.0, CINE_GRADE,
    )  # fmt: skip


def test_partial_broll_section_merges_over_defaults(tmp_path: Path) -> None:
    (tmp_path / "config.yaml").write_text("broll:\n  monthly_cap_usd: 10\n", encoding="utf-8")
    cfg = load_config(tmp_path)
    assert (cfg.monthly_cap_usd, cfg.episode_cap_usd, cfg.grade) == (10.0, 0.0, CINE_GRADE)
    assert not cfg.paid_enabled  # both caps must be on


def test_invalid_broll_value_is_a_fixable_error(tmp_path: Path) -> None:
    (tmp_path / "config.yaml").write_text("broll:\n  max_clip_s: mucho\n", encoding="utf-8")
    with pytest.raises(BrollError, match="max_clip_s"):
        load_config(tmp_path)


def test_repo_config_yaml_broll_starter_is_valid_and_paid_is_off() -> None:
    cfg = load_config(Path(__file__).resolve().parent.parent)
    assert not cfg.paid_enabled and cfg.runway_usd_per_s > 0 and cfg.grade == CINE_GRADE


# --- paid gate -----------------------------------------------------------------------------------
class FakeRunway(RunwaySource):
    calls = 0

    def __init__(self, cfg: BrollConfig = CFG) -> None:
        super().__init__("k", httpx.Client(), cfg)

    def create(self, image: Path, prompt: str, dur: int) -> Candidate:
        FakeRunway.calls += 1
        return Candidate(
            source="runway", id=f"t{FakeRunway.calls}", page_url="", download="u", preview="",
            duration=dur, width=720, height=1280, license="gen", cost_usd=self.cost(dur),
        )  # fmt: skip


def test_cap_zero_refuses_paid_generation_even_when_approved(tmp_path: Path) -> None:
    FakeRunway.calls = 0
    with pytest.raises(BrollError) as e:
        generate(FakeRunway(BrollConfig()), SpendLedger(tmp_path / "l.jsonl"), tmp_path / "i.png", "p", 5,
                 "001-x", True)  # fmt: skip
    assert str(e.value) == PAID_OFF_MSG and FakeRunway.calls == 0


def test_paid_shot_never_runs_without_approval(tmp_path: Path) -> None:
    FakeRunway.calls = 0
    with pytest.raises(BrollError, match="--approved"):
        generate(FakeRunway(), SpendLedger(tmp_path / "l.jsonl"), tmp_path / "i.png", "p", 5, "001-x", False)
    assert FakeRunway.calls == 0


def test_caps_block_before_the_call_and_spend_is_logged(tmp_path: Path) -> None:
    FakeRunway.calls = 0
    ledger = SpendLedger(tmp_path / "l.jsonl")
    generate(FakeRunway(), ledger, tmp_path / "i.png", "p", 5, "001-x", True)  # 0.25
    generate(FakeRunway(), ledger, tmp_path / "i.png", "p", 6, "001-x", True)  # 0.30 → 0.55 for the episode
    with pytest.raises(BrollError, match="tope por episodio"):
        generate(FakeRunway(), ledger, tmp_path / "i.png", "p", 2, "001-x", True)
    generate(FakeRunway(), ledger, tmp_path / "i.png", "p", 8, "002-y", True)  # 0.40 → month 0.95
    with pytest.raises(BrollError, match="tope mensual"):
        generate(FakeRunway(), ledger, tmp_path / "i.png", "p", 2, "003-z", True)
    assert FakeRunway.calls == 3
    rows = [json.loads(x) for x in (tmp_path / "l.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [r["episode"] for r in rows] == ["001-x", "001-x", "002-y"]


def test_cli_gen_with_caps_off_stops_before_asking_for_a_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)  # no config.yaml → defaults → paid off
    args = [
        "gen",
        "--project",
        "videos/001-x",
        "--image",
        "i.png",
        "--prompt",
        "p",
        "--name",
        "n",
        "--approved",
    ]
    assert broll.main(args) == 1
    assert json.loads(capsys.readouterr().out) == {"ok": False, "error": PAID_OFF_MSG}


def test_cli_gen_refuses_paid_seconds_that_would_be_trimmed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.yaml").write_text(
        "broll:\n  monthly_cap_usd: 10\n  episode_cap_usd: 3\n", encoding="utf-8"
    )
    monkeypatch.setenv("RUNWAY_API_KEY", "k")
    monkeypatch.setattr(broll, "generate", lambda *a, **k: pytest.fail("must not reach the paid call"))
    args = ["gen", "--project", "videos/001-x", "--image", "i.png", "--prompt", "p", "--name", "n",
            "--dur", "10", "--approved"]  # fmt: skip
    assert broll.main(args) == 1
    err = json.loads(capsys.readouterr().out)["error"]
    assert "--dur 10 supera broll.max_clip_s (6 s)" in err and "pide 6 o menos" in err


def test_runway_body_is_vertical_and_uses_config_model(tmp_path: Path) -> None:
    img = tmp_path / "still.png"
    img.write_bytes(b"\x89PNG")
    src = RunwaySource("k", httpx.Client(), CFG)
    body = src.body(img, "slow push in", 5)
    assert body["model"] == "gen4_turbo" and body["ratio"] == "720:1280" and body["duration"] == 5
    assert str(body["promptImage"]).startswith("data:image/png;base64,")
    assert src.headers()["X-Runway-Version"] == "2024-11-06"


def test_runway_create_marks_cost_and_polls_the_task(tmp_path: Path) -> None:
    img = tmp_path / "still.jpg"
    img.write_bytes(b"\xff\xd8")

    def handler(req: httpx.Request) -> httpx.Response:
        if req.method == "POST":
            return httpx.Response(200, json={"id": "t9"})
        return httpx.Response(200, json={"status": "SUCCEEDED", "output": ["https://out/t9.mp4"]})

    clip = RunwaySource("k", mock_client(handler), CFG).create(img, "p", 4)
    assert (clip.source, clip.id, clip.download, clip.cost_usd) == ("runway", "t9", "https://out/t9.mp4", 0.2)


def test_runway_wait_reports_failure() -> None:
    client = mock_client(lambda r: httpx.Response(200, json={"status": "FAILED", "failure": "nsfw"}))
    with pytest.raises(BrollError, match="FAILED: nsfw"):
        RunwaySource("k", client, CFG).wait("t1", sleep=0)


# --- place + log ---------------------------------------------------------------------------------
@pytest.mark.parametrize(("source", "ai"), [("runway", True), ("pixabay", False), ("local", False)])
def test_log_marks_ai_generated_and_keeps_licence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, source: str, ai: bool
) -> None:
    runs: list[list[str]] = []

    def fake_run(cmd: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
        runs.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(broll, "download", lambda client, url, dst: dst)
    clip = Candidate.model_validate(
        {"source": source, "id": "c1", "page_url": "https://page/c1", "download": str(tmp_path / "c1.mp4"),
         "preview": "", "duration": 20, "width": 1080, "height": 1920, "author": "Ana", "license": "L"}
    )  # fmt: skip
    project = tmp_path / "videos" / "001-x"
    entry = place(clip, project, "s01_calle", 1.0, 9.0, CFG, "calle", httpx.Client())
    assert entry.ai_generated is ai and entry.dur == 6.0  # clamped to max_clip_s
    assert entry.path == "assets/broll/s01_calle.mp4"  # posix on every OS
    [row] = (project / "broll_log.jsonl").read_text(encoding="utf-8").splitlines()
    logged = json.loads(row)
    assert (logged["license"], logged["author"], logged["page_url"], logged["ai_generated"]) == (
        "L", "Ana", "https://page/c1", ai,
    )  # fmt: skip
    assert runs and runs[0][0] == "ffmpeg"


def test_place_rejects_a_start_past_the_end(tmp_path: Path) -> None:
    clip = Candidate.model_validate(
        {"source": "local", "id": "c", "page_url": "", "download": str(tmp_path / "c.mp4"), "preview": "",
         "duration": 4, "width": 0, "height": 0, "author": "", "license": "L"}
    )  # fmt: skip
    with pytest.raises(BrollError, match="fuera del clip"):
        place(clip, tmp_path, "s01", 4.0, 2.0, CFG, "q", httpx.Client())


def test_ffmpeg_failure_in_place_is_a_spanish_error_and_logs_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, "", "moov atom not found")
    )
    clip = Candidate.model_validate(
        {"source": "local", "id": "c", "page_url": "", "download": str(tmp_path / "c.mp4"), "preview": "",
         "duration": 0, "width": 0, "height": 0, "author": "", "license": "L"}
    )  # fmt: skip
    with pytest.raises(BrollError, match="ffmpeg no pudo recortar c.mp4: moov atom not found"):
        place(clip, tmp_path, "s01", 0.0, 2.0, CFG, "q", httpx.Client())
    assert not (tmp_path / "broll_log.jsonl").exists()


# --- grade ---------------------------------------------------------------------------------------
def test_grade_fills_9x16_at_30fps_without_audio() -> None:
    cmd = grade_cmd(Path("in.mp4"), Path("out.mp4"), 1.5, 3.0, "eq=saturation=0.85")
    vf = cmd[cmd.index("-vf") + 1]
    assert vf.startswith("scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30")
    assert vf.endswith("eq=saturation=0.85") and "-an" in cmd
    assert cmd[cmd.index("-ss") + 1] == "1.500" and cmd[cmd.index("-t") + 1] == "3.000"
    assert cmd[-1] == str(Path("out.mp4")) and cmd[cmd.index("-i") + 1] == str(Path("in.mp4"))


def test_grade_without_a_grade_string_only_fits_the_frame() -> None:
    cmd = grade_cmd(Path("in.mp4"), Path("out.mp4"), 0, 2, "")
    assert cmd[cmd.index("-vf") + 1].endswith("fps=30")
