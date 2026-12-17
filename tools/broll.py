"""B-roll for modo cine: find, fetch, grade and log real footage (docs/cine.md, templates/cine/README.md).

Unrelated to longform/broll.py, which plans insert slots over a talking-head A-roll. This module fetches
footage clips for the cine shell.

Sources are adapters behind one Protocol, so a new provider is one class:
  pixabay  free stock (PIXABAY_API_KEY, free at pixabay.com/api/docs). The recommended default.
  pexels   free stock (PEXELS_API_KEY). Optional: new Pexels keys may be paused, so Pixabay comes first.
  local    your own clips in a folder (matched by file name).
  runway   paid image-to-video (RUNWAY_API_KEY). OFF until config.yaml `broll:` has caps above 0; every
           shot also needs --approved (the member's yes); spend goes to .cache/broll_spend.jsonl.

  python -m tools.broll search --project videos/EP --query "data center corridor" \
    [--source pixabay|pexels|local]
    → videos/EP/broll/_candidates/<slug>.json + <slug>_sheet.jpg (look at it, pick by number)
  python -m tools.broll get --project videos/EP --candidates <slug>.json --pick 3 --name s01_corridor \
    [--start 0 --dur 3]
  python -m tools.broll gen --project videos/EP --image still.png --prompt "slow push in" --name s05_rack \
    --dur 5 --approved
Output: videos/EP/assets/broll/<name>.mp4 (1080x1920, 30 fps, no audio, cine grade) and
videos/EP/broll_log.jsonl (source, licence, author, page, ai_generated;
/make-video reads ai_generated for the platform AI-label reminder).
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Literal, Protocol

import httpx
import yaml
from dotenv import load_dotenv
from PIL import Image, ImageDraw
from pydantic import BaseModel, ValidationError

SourceName = Literal["pixabay", "pexels", "local", "runway"]
STOCK_KEYS: tuple[tuple[SourceName, str], ...] = (
    ("pixabay", "PIXABAY_API_KEY"),  # first: free, and Pexels keys may be paused
    ("pexels", "PEXELS_API_KEY"),
)
AI_SOURCES: frozenset[SourceName] = frozenset({"runway"})  # footage that needs the platform AI label
VIDEO_EXT = (".mp4", ".mov", ".m4v", ".webm")
OUT_W, OUT_H, OUT_FPS = 1080, 1920, 30
MIN_RENDITION_W = 720
SHEET_THUMB = (180, 320)
SHEET_BG = (11, 19, 36)  # the noche preset fondo, so tiles read like the scene they will land in
SHEET_NUM = (255, 181, 71)  # noche amber: the pick number must pop on any thumbnail
SPEND_LEDGER = Path(".cache/broll_spend.jsonl")
SEARCH_CACHE = Path(".cache/broll_search")

PEXELS_SEARCH = "https://api.pexels.com/v1/videos/search"

# Pixabay API, checked 2026-12-17 on https://pixabay.com/api/docs/ : GET /api/videos/ with key, q (<= 100
# chars), video_type all|film|animation, per_page 3..200, safesearch true|false. hits[] carry id, pageURL,
# duration, user and videos.{large,medium,small,tiny}.{url,width,height,size,thumbnail}. 100 requests / 60 s
# per key (HTTP 429 above), and "requests must be cached for 24 hours". Show users where results come from
# (the contact sheet JSON keeps source + pageURL); we always download the file, never hotlink it.
PIXABAY_SEARCH = "https://pixabay.com/api/videos/"
PIXABAY_PER_PAGE = (3, 200)
PIXABAY_QUERY_MAX = 100
PIXABAY_CACHE_S = 24 * 3600

# Runway API, checked 2026-12-17 on https://docs.dev.runwayml.com : base https://api.dev.runwayml.com,
# header X-Runway-Version 2024-11-06, POST /v1/image_to_video (gen4_turbo: ratio 720:1280, duration 2..10),
# poll GET /v1/tasks/{id} no more than every 5 s. Pricing (guides/pricing): gen4_turbo 5 credits/s x $0.01.
RUNWAY_API = "https://api.dev.runwayml.com"
RUNWAY_VERSION = "2024-11-06"
RUNWAY_POLL_S = 6.0
RUNWAY_TIMEOUT_S = 600.0

# Cool, crushed blacks, teal shadows, saturation -15 %: the cine look (docs/cine.md).
CINE_GRADE = (
    "eq=contrast=1.08:brightness=-0.035:saturation=0.85,"
    "colorbalance=rs=-0.04:gs=0.01:bs=0.07:rh=-0.02:bh=0.03,vignette=PI/5"
)
PAID_OFF_MSG = (
    "La generación paga está apagada. Si quieres usar Runway, pon broll.monthly_cap_usd y "
    "broll.episode_cap_usd en config.yaml (ej. 10 y 3)."
)


class BrollError(RuntimeError):
    """A structured, fixable error: the message (Spanish, for the member) says what to do."""


class BrollConfig(BaseModel, frozen=True):
    """Every field has a default because config.yaml is member-owned: old copies have no `broll:` section."""

    monthly_cap_usd: float = 0.0  # 0 = paid generation OFF
    episode_cap_usd: float = 0.0
    runway_model: str = "gen4_turbo"
    runway_usd_per_s: float = 0.05  # 5 credits/s x $0.01 (docs.dev.runwayml.com/guides/pricing, 2026-12-17)
    max_clip_s: float = 6.0
    grade: str = CINE_GRADE  # ffmpeg filter chain appended after scale/crop

    @property
    def paid_enabled(self) -> bool:
        return self.monthly_cap_usd > 0 and self.episode_cap_usd > 0


class Candidate(BaseModel, frozen=True):
    source: SourceName
    id: str
    page_url: str
    download: str  # URL or local path of the file to fetch
    preview: str  # image URL or local path for the contact sheet
    duration: float
    width: int
    height: int
    author: str = ""
    license: str
    cost_usd: float = 0.0


class LogEntry(BaseModel):
    name: str
    path: str
    source: SourceName
    id: str
    page_url: str
    author: str
    license: str
    ai_generated: bool
    start: float
    dur: float
    cost_usd: float
    query: str
    at: str


class BrollSource(Protocol):
    name: SourceName

    def search(self, query: str, n: int) -> list[Candidate]: ...


# --- source choice -------------------------------------------------------------------------------
def pick_stock_source(env: Mapping[str, str]) -> SourceName:
    """Default stock source: whichever free key exists, Pixabay first."""
    for name, key in STOCK_KEYS:
        if env.get(key, "").strip():
            return name
    raise BrollError(
        "No hay llave de video de stock. Consigue una gratis en https://pixabay.com/api/docs/ "
        "(inicia sesión y aparece en esa página), pégala tú en .env como PIXABAY_API_KEY= "
        "(nunca en el chat), o usa --source local con tus propios clips."
    )


# --- renditions ----------------------------------------------------------------------------------
def _num(value: object) -> int:
    return int(str(value or 0))


def _rendition_score(w: int, h: int) -> tuple[bool, bool, int]:
    """Portrait first, then >= 720 px wide, then closest short side to 1080 px."""
    return (h < w, w < MIN_RENDITION_W, abs(min(w, h) - OUT_W))


def best_pexels_file(files: list[dict[str, object]]) -> dict[str, object]:
    """The mp4 rendition closest to 1080 px wide that is at least 720 px (portrait first)."""
    mp4 = [f for f in files if f.get("file_type") == "video/mp4" and f.get("link")]
    if not mp4:
        raise BrollError("Este resultado de Pexels no tiene archivo mp4; elige otro candidato")
    return min(mp4, key=lambda f: _rendition_score(_num(f.get("width")), _num(f.get("height"))))


def best_pixabay_file(videos: Mapping[str, Mapping[str, object]]) -> dict[str, object]:
    """Same choice as Pexels over Pixabay's large/medium/small/tiny renditions (empty urls skipped)."""
    usable = [dict(v) for v in videos.values() if isinstance(v, Mapping) and v.get("url")]
    if not usable:
        raise BrollError("Este resultado de Pixabay no trae archivo de video; elige otro candidato")
    return min(usable, key=lambda f: _rendition_score(_num(f.get("width")), _num(f.get("height"))))


# --- sources -------------------------------------------------------------------------------------
PEXELS_LICENSE = "Pexels License (free use, modification OK, no attribution required)"
PIXABAY_LICENSE = (
    "Pixabay Content License (free use, modification OK, no attribution required; "
    "no standalone resale; avoid recognisable logos/trademarks in commercial use)"
)
LOCAL_LICENSE = "material propio"
RUNWAY_LICENSE = "generado con Runway (revisa sus términos de uso)"


def parse_pexels(payload: Mapping[str, Any]) -> list[Candidate]:
    out: list[Candidate] = []
    for v in payload.get("videos") or []:
        try:
            f = best_pexels_file(list(v.get("video_files") or []))
        except BrollError:  # one hit without a usable file must not sink the whole search
            continue
        pics = v.get("video_pictures") or []
        preview = str(pics[len(pics) // 2]["picture"]) if pics else str(v.get("image") or "")
        out.append(
            Candidate(
                source="pexels",
                id=str(v["id"]),
                page_url=str(v.get("url") or ""),
                download=str(f["link"]),
                preview=preview,
                duration=float(v.get("duration") or 0),
                width=_num(f.get("width")),
                height=_num(f.get("height")),
                author=str((v.get("user") or {}).get("name") or ""),
                license=PEXELS_LICENSE,
            )
        )
    return out


def parse_pixabay(payload: Mapping[str, Any]) -> list[Candidate]:
    out: list[Candidate] = []
    for hit in payload.get("hits") or []:
        videos: Mapping[str, Mapping[str, object]] = hit.get("videos") or {}
        try:
            f = best_pixabay_file(videos)
        except BrollError:  # one hit without a usable file must not sink the whole search
            continue
        thumbs = [str(v.get("thumbnail")) for v in videos.values() if v.get("thumbnail")]
        out.append(
            Candidate(
                source="pixabay",
                id=str(hit["id"]),
                page_url=str(hit.get("pageURL") or ""),
                download=str(f["url"]),
                preview=str(f.get("thumbnail") or (thumbs[0] if thumbs else "")),
                duration=float(hit.get("duration") or 0),
                width=_num(f.get("width")),
                height=_num(f.get("height")),
                author=str(hit.get("user") or ""),
                license=PIXABAY_LICENSE,
            )
        )
    return out


class PixabaySource:
    name: SourceName = "pixabay"

    def __init__(self, key: str, client: httpx.Client, cache_dir: Path | None = SEARCH_CACHE) -> None:
        self.key, self.client, self.cache_dir = key, client, cache_dir

    def _cache_path(self, params: Mapping[str, str | int]) -> Path | None:
        if self.cache_dir is None:
            return None
        digest = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()[:24]
        return self.cache_dir / f"pixabay_{digest}.json"  # the key is not part of the name or the file

    def _get(self, params: dict[str, str | int]) -> dict[str, Any]:
        """Pixabay requires caching each request for 24 h; a fresh cached payload skips the call."""
        cached = self._cache_path(params)
        if cached and cached.exists() and time.time() - cached.stat().st_mtime < PIXABAY_CACHE_S:
            data: dict[str, Any] = json.loads(cached.read_text(encoding="utf-8"))
            return data
        r = self.client.get(PIXABAY_SEARCH, params={"key": self.key, **params})
        if r.status_code in (400, 401, 403) and "key" in r.text.lower():
            raise BrollError("Pixabay rechazó la llave: revisa PIXABAY_API_KEY en .env")
        if r.status_code == 429:
            raise BrollError("Pixabay: límite de 100 búsquedas por minuto; espera un minuto y repite")
        r.raise_for_status()
        data = r.json()
        if cached:
            cached.parent.mkdir(parents=True, exist_ok=True)
            cached.write_text(json.dumps(data), encoding="utf-8")
        return data

    def search(self, query: str, n: int) -> list[Candidate]:
        lo, hi = PIXABAY_PER_PAGE
        params: dict[str, str | int] = {
            "q": query[:PIXABAY_QUERY_MAX],
            "video_type": "film",  # real footage; cine overlays its own animation
            "safesearch": "true",
            "per_page": max(lo, min(hi, n)),
        }
        # no orientation filter on Pixabay: landscape is cropped to 9:16 by the grade step
        return parse_pixabay(self._get(params))[:n]


class PexelsSource:
    """New Pexels API keys may be paused; Pixabay is the default. Behaviour kept as-is for existing keys."""

    name: SourceName = "pexels"

    def __init__(self, key: str, client: httpx.Client) -> None:
        self.key, self.client = key, client

    def search(self, query: str, n: int) -> list[Candidate]:
        params: dict[str, str | int] = {"query": query, "orientation": "portrait", "per_page": n}
        r = self.client.get(PEXELS_SEARCH, params=params, headers={"Authorization": self.key})
        if r.status_code == 401:
            raise BrollError("Pexels rechazó la llave: revisa PEXELS_API_KEY en .env")
        r.raise_for_status()
        found = parse_pexels(r.json())
        if not found:
            # vertical stock is scarce; landscape is cropped to 9:16 by the grade step
            params["orientation"] = "landscape"
            r = self.client.get(PEXELS_SEARCH, params=params, headers={"Authorization": self.key})
            r.raise_for_status()
            found = parse_pexels(r.json())
        return found


class LocalSource:
    name: SourceName = "local"

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def search(self, query: str, n: int) -> list[Candidate]:
        if not self.folder.is_dir():  # otherwise a typo looks like "no matching clips"
            raise BrollError(
                f"No existe la carpeta {self.folder}; guarda tus clips en assets/footage/ o usa --folder"
            )
        terms = [t for t in re.split(r"\W+", query.lower()) if t]
        files = sorted(p for p in self.folder.rglob("*") if p.suffix.lower() in VIDEO_EXT)
        hits = [p for p in files if all(t in p.stem.lower() for t in terms)][:n]
        return [
            Candidate(
                source="local",
                id=p.name,
                page_url="",
                download=str(p),
                preview=str(p),
                duration=probe_duration(p),
                width=0,
                height=0,
                author="",
                license=LOCAL_LICENSE,
            )
            for p in hits
        ]


class RunwaySource:
    """Paid image-to-video. Never called without approval and a cap check (see `generate`)."""

    name: SourceName = "runway"

    def __init__(self, key: str, client: httpx.Client, cfg: BrollConfig) -> None:
        self.key, self.client, self.cfg = key, client, cfg

    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.key}", "X-Runway-Version": RUNWAY_VERSION}

    def cost(self, dur: int) -> float:
        return round(dur * self.cfg.runway_usd_per_s, 2)

    def body(self, image: Path, prompt: str, dur: int) -> dict[str, object]:
        mime = "image/png" if image.suffix.lower() == ".png" else "image/jpeg"
        uri = f"data:{mime};base64,{base64.b64encode(image.read_bytes()).decode()}"
        return {
            "model": self.cfg.runway_model,
            "promptImage": uri,
            "promptText": prompt[:1000],
            "ratio": "720:1280",
            "duration": dur,
        }

    def create(self, image: Path, prompt: str, dur: int) -> Candidate:
        r = self.client.post(
            f"{RUNWAY_API}/v1/image_to_video", json=self.body(image, prompt, dur), headers=self.headers()
        )
        if r.status_code == 401:
            raise BrollError("Runway rechazó la llave: revisa RUNWAY_API_KEY en .env")
        r.raise_for_status()
        task = str(r.json()["id"])
        url = self.wait(task)
        return Candidate(
            source="runway",
            id=task,
            page_url="",
            download=url,
            preview="",
            duration=float(dur),
            width=720,
            height=1280,
            author="generado (Runway)",
            license=RUNWAY_LICENSE,
            cost_usd=self.cost(dur),
        )

    def wait(self, task: str, sleep: float = RUNWAY_POLL_S) -> str:
        deadline = time.monotonic() + RUNWAY_TIMEOUT_S
        while time.monotonic() < deadline:
            r = self.client.get(f"{RUNWAY_API}/v1/tasks/{task}", headers=self.headers())
            r.raise_for_status()
            data = r.json()
            status = data.get("status")
            if status == "SUCCEEDED":
                return str(data["output"][0])
            if status in ("FAILED", "CANCELLED"):
                reason = data.get("failure") or data.get("failureCode")
                raise BrollError(f"La tarea de Runway {task} terminó en {status}: {reason}")
            time.sleep(sleep)
        raise BrollError(
            f"La tarea de Runway {task} sigue corriendo tras {RUNWAY_TIMEOUT_S:.0f} s; consúltala más tarde"
        )


# --- spend gate ----------------------------------------------------------------------------------
class SpendLedger:
    def __init__(self, path: Path) -> None:
        self.path = path

    def spent(self, month: str, episode: str | None = None) -> float:
        if not self.path.exists():
            return 0.0
        rows = [json.loads(x) for x in self.path.read_text(encoding="utf-8").splitlines() if x.strip()]
        return round(
            sum(
                float(r["usd"])
                for r in rows
                if r["month"] == month and (episode is None or r["episode"] == episode)
            ),
            2,
        )

    def check(self, cfg: BrollConfig, cost: float, month: str, episode: str) -> None:
        spent = self.spent(month)
        if spent + cost > cfg.monthly_cap_usd:
            raise BrollError(
                f"Supera el tope mensual de B-roll: {spent} + {cost} > {cfg.monthly_cap_usd} USD. "
                "Si de verdad quieres gastar más, sube broll.monthly_cap_usd en config.yaml."
            )
        if self.spent(month, episode) + cost > cfg.episode_cap_usd:
            raise BrollError(
                f"Supera el tope por episodio ({cfg.episode_cap_usd} USD) en {episode}. "
                "Si de verdad quieres gastar más, sube broll.episode_cap_usd en config.yaml."
            )

    def add(self, cost: float, month: str, episode: str, what: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        row = {"month": month, "episode": episode, "usd": cost, "what": what}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")


def generate(
    src: RunwaySource, ledger: SpendLedger, image: Path, prompt: str, dur: int, episode: str, approved: bool
) -> Candidate:
    """Caps-on, approval and budget are enforced here, in code, before any paid call."""
    if not src.cfg.paid_enabled:
        raise BrollError(PAID_OFF_MSG)
    cost = src.cost(dur)
    if not approved:
        raise BrollError(f"Toma paga (~{cost} USD): necesita tu sí; luego vuelve a correr con --approved")
    month = dt.date.today().strftime("%Y-%m")
    ledger.check(src.cfg, cost, month, episode)
    clip = src.create(image, prompt, dur)
    ledger.add(clip.cost_usd, month, episode, f"{src.cfg.runway_model} {dur}s {clip.id}")
    return clip


# --- fetch, grade, log ---------------------------------------------------------------------------
def grade_cmd(src: Path, dst: Path, start: float, dur: float, grade: str) -> list[str]:
    """ffmpeg: trim, fill 9:16 (scale up + centre crop), 30 fps, the cine grade, no audio."""
    vf = f"scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=increase,crop={OUT_W}:{OUT_H},fps={OUT_FPS}"
    if grade:
        vf += f",{grade}"
    return [
        "ffmpeg", "-v", "error", "-y", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(src),
        "-vf", vf, "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(dst),
    ]  # fmt: skip


def probe_duration(p: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
        capture_output=True,
        text=True,
    ).stdout.strip()
    try:
        return float(out or 0)
    except ValueError:  # "N/A" for streams without a container duration
        return 0.0


def local_preview(p: Path, at: float) -> bytes:
    """One JPEG frame of a local clip for the contact sheet; empty bytes if ffmpeg cannot read it."""
    r = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", f"{at:.3f}", "-i", str(p), "-frames:v", "1",
         "-f", "image2pipe", "-vcodec", "mjpeg", "-"],
        capture_output=True,
    )  # fmt: skip
    return r.stdout if r.returncode == 0 else b""


def download(client: httpx.Client, url: str, dst: Path) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with client.stream("GET", url, follow_redirects=True) as r:
        r.raise_for_status()
        with dst.open("wb") as f:
            for chunk in r.iter_bytes():
                f.write(chunk)
    return dst


def contact_sheet(images: list[bytes], dst: Path) -> Path:
    """Numbered thumbnails in one row-major grid, so the pick is a number."""
    tw, th = SHEET_THUMB
    cols = 4
    rows = max(1, (len(images) + cols - 1) // cols)
    sheet = Image.new("RGB", (cols * tw, rows * th), SHEET_BG)
    for i, raw in enumerate(images):
        try:
            im = Image.open(io.BytesIO(raw)).convert("RGB")
            im.thumbnail((tw, th))
            x, y = (i % cols) * tw + (tw - im.width) // 2, (i // cols) * th + (th - im.height) // 2
            sheet.paste(im, (x, y))
        except OSError:
            pass  # no preview: the tile stays blank but keeps its number, so --pick still lines up
        ImageDraw.Draw(sheet).text(((i % cols) * tw + 8, (i // cols) * th + 6), str(i + 1), fill=SHEET_NUM)
    dst.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(dst, quality=85)
    return dst


def log_entry(clip: Candidate, name: str, path: str, start: float, dur: float, query: str) -> LogEntry:
    return LogEntry(
        name=name, path=path, source=clip.source, id=clip.id, page_url=clip.page_url, author=clip.author,
        license=clip.license, ai_generated=clip.source in AI_SOURCES, start=start, dur=round(dur, 3),
        cost_usd=clip.cost_usd, query=query, at=dt.datetime.now().isoformat(timespec="seconds"),
    )  # fmt: skip


def place(clip: Candidate, project: Path, name: str, start: float, dur: float, cfg: BrollConfig, query: str,
          client: httpx.Client) -> LogEntry:  # fmt: skip
    if clip.duration and start >= clip.duration:  # ffmpeg would seek past the end and write nothing
        raise BrollError(
            f"--start {start} s está fuera del clip ({clip.duration:.1f} s); usa un inicio menor"
        )
    dur = min(dur, cfg.max_clip_s, max(0.5, clip.duration - start) if clip.duration else dur)
    raw_dir = project / "broll" / "_raw"
    raw = (
        Path(clip.download)
        if clip.source == "local"
        else download(client, clip.download, raw_dir / f"{clip.source}_{clip.id}.mp4")
    )
    out = project / "assets" / "broll" / f"{name}.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)
    run = subprocess.run(grade_cmd(raw, out, start, dur, cfg.grade), capture_output=True, text=True)
    if run.returncode != 0:
        tail = (run.stderr or "").strip().splitlines()[-1:] or ["sin detalle"]
        raise BrollError(
            f"ffmpeg no pudo recortar {raw.name}: {tail[0]}. Revisa el clip o prueba otro --start"
        )
    entry = log_entry(clip, name, out.relative_to(project).as_posix(), start, dur, query)
    with (project / "broll_log.jsonl").open("a", encoding="utf-8") as f:
        f.write(entry.model_dump_json() + "\n")
    return entry


# --- CLI -----------------------------------------------------------------------------------------
def load_config(root: Path = Path(".")) -> BrollConfig:
    """config.yaml is member-owned: a missing file, a missing `broll` key or a partial one fall back to
    the code defaults key by key."""
    path = root / "config.yaml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else None
    section = (raw or {}).get("broll") if isinstance(raw, dict) else None
    if section is None:
        return BrollConfig()
    if not isinstance(section, dict):
        raise BrollError(
            "config.yaml: `broll:` debe ser una sección con claves (o bórrala para usar defaults)"
        )
    try:
        return BrollConfig.model_validate(section)
    except ValidationError as e:
        bad = ", ".join(".".join(str(p) for p in err["loc"]) for err in e.errors())
        raise BrollError(f"config.yaml: valor inválido en broll ({bad}); corrígelo o bórralo") from e


def env_key(name: str, hint: str) -> str:
    """Read a key from the environment or .env. Messages never echo a value."""
    load_dotenv(Path(".env"))
    key = os.environ.get(name, "").strip()
    if not key:
        raise BrollError(f"Falta {name} en .env ({hint}). Pégala tú en el archivo .env, nunca en el chat.")
    return key


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "query"


def stock_source(choice: str | None, folder: Path, client: httpx.Client) -> BrollSource:
    if choice == "local":
        return LocalSource(folder)
    if choice is None:
        load_dotenv(Path(".env"))
        choice = pick_stock_source(os.environ)
    if choice == "pixabay":
        return PixabaySource(env_key("PIXABAY_API_KEY", "gratis en pixabay.com/api/docs"), client)
    return PexelsSource(env_key("PEXELS_API_KEY", "pexels.com/api"), client)


def cmd_search(a: argparse.Namespace, client: httpx.Client) -> int:
    src = stock_source(a.source, Path(a.folder), client)
    found = src.search(a.query, a.n)
    out = a.project / "broll" / "_candidates"
    out.mkdir(parents=True, exist_ok=True)
    base = out / slug(a.query)
    payload = {"query": a.query, "source": src.name, "candidates": [c.model_dump() for c in found]}
    base.with_suffix(".json").write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")
    previews = [
        client.get(c.preview).content
        if c.preview.startswith("http")
        else local_preview(Path(c.preview), c.duration / 2)
        for c in found
    ]
    sheet = contact_sheet(previews, Path(f"{base}_sheet.jpg"))
    print(json.dumps({"ok": True, "source": src.name, "found": len(found),
                      "candidates": str(base.with_suffix(".json")), "sheet": str(sheet)}))  # fmt: skip
    return 0


def cmd_get(a: argparse.Namespace, client: httpx.Client, cfg: BrollConfig) -> int:
    data = json.loads(Path(a.candidates).read_text(encoding="utf-8"))
    clips = [Candidate.model_validate(c) for c in data["candidates"]]
    if not 1 <= a.pick <= len(clips):
        raise BrollError(f"--pick debe ser 1..{len(clips)} (los números de la hoja de contacto)")
    entry = place(clips[a.pick - 1], a.project, a.name, a.start, a.dur, cfg, data["query"], client)
    print(entry.model_dump_json())
    return 0


def cmd_gen(a: argparse.Namespace, client: httpx.Client, cfg: BrollConfig) -> int:
    if not cfg.paid_enabled:  # before asking for a key the member may not need
        raise BrollError(PAID_OFF_MSG)
    if a.dur > cfg.max_clip_s:  # place() trims to max_clip_s, so the extra seconds would be paid for nothing
        raise BrollError(
            f"--dur {a.dur} supera broll.max_clip_s ({cfg.max_clip_s:g} s); "
            f"pide {int(cfg.max_clip_s)} o menos para no pagar segundos que se cortan"
        )
    src = RunwaySource(env_key("RUNWAY_API_KEY", "de pago, en dev.runwayml.com"), client, cfg)
    clip = generate(src, SpendLedger(SPEND_LEDGER), Path(a.image), a.prompt, a.dur, a.project.name,
                    a.approved)  # fmt: skip
    entry = place(clip, a.project, a.name, 0.0, float(a.dur), cfg, a.prompt, client)
    print(entry.model_dump_json())
    return 0


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="broll", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("--project", type=Path, required=True)
    s.add_argument("--query", required=True)
    s.add_argument(
        "--source", choices=["pixabay", "pexels", "local"], default=None, help="default: whichever key exists"
    )
    s.add_argument("--folder", default="assets/footage", help="local source folder")
    s.add_argument("--n", type=int, default=8)
    g = sub.add_parser("get")
    g.add_argument("--project", type=Path, required=True)
    g.add_argument("--candidates", required=True)
    g.add_argument("--pick", type=int, required=True)
    g.add_argument("--name", required=True)
    g.add_argument("--start", type=float, default=0.0)
    g.add_argument("--dur", type=float, default=3.0)
    n = sub.add_parser("gen")
    n.add_argument("--project", type=Path, required=True)
    n.add_argument("--image", required=True)
    n.add_argument("--prompt", required=True)
    n.add_argument("--name", required=True)
    n.add_argument("--dur", type=int, default=5, choices=range(2, 11))
    n.add_argument("--approved", action="store_true", help="the member said yes to this paid shot")
    return ap


def main(argv: list[str] | None = None) -> int:
    a = parser().parse_args(argv)
    try:
        with httpx.Client(timeout=60) as client:
            if a.cmd == "search":
                return cmd_search(a, client)
            cfg = load_config()
            return cmd_get(a, client, cfg) if a.cmd == "get" else cmd_gen(a, client, cfg)
    except BrollError as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
