"""ElevenLabs narration adapter for the explainer pipeline.

Turns scene lines into audio + word timestamps that HyperFrames' audio engine
accepts as "recording" lines ({id, audio, words}), so the engine never picks a
TTS provider (no HeyGen/Kokoro/Rachel fallback).

Guarantees:
- Voice = $ELEVENLABS_VOICE_ID, model/settings from config.yaml (no defaults).
- Pronunciation layer (series/pronunciation.yaml) applies to TTS text only;
  returned words keep the script's spelling, timed against the spoken audio.
- Cache by hash(tts text, voice, model, settings, format, seed): unchanged
  scenes are never re-billed.
- Every scene logs {scene, chars, model, cached} to videos/<ep>/tts_log.jsonl;
  billing past tts.max_chars_per_episode is refused unless allowed.

CLI:
  python -m tools.tts_elevenlabs synth --episode 000-plantilla --lines lines.json
  (lines.json = [{"id": "s01", "text": "..."}]; writes voice_lines.json)
"""

from __future__ import annotations

import argparse
import base64
import difflib
import hashlib
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import httpx
import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field

ROOT = Path(__file__).resolve().parent.parent
API_BASE = "https://api.elevenlabs.io"
HTTP_TIMEOUT_S = 120.0
MAX_RETRIES = 4


# ── errors ────────────────────────────────────────────────────────────────────
class TtsError(Exception):
    """Structured error: what broke and how to fix the call."""

    def __init__(self, code: str, message: str, fix: str) -> None:
        super().__init__(message)
        self.code, self.message, self.fix = code, message, fix

    def to_json(self) -> str:
        return json.dumps({"error": self.code, "message": self.message, "fix": self.fix})


# ── typed config / contracts ──────────────────────────────────────────────────
class VoiceSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    stability: float = Field(ge=0, le=1)
    similarity_boost: float = Field(ge=0, le=1)
    style: float = Field(ge=0, le=1)
    use_speaker_boost: bool
    speed: float = Field(ge=0.7, le=1.2)


class TtsConfig(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)
    provider: str
    voice_id_env: str
    model_id: str
    voice_settings: VoiceSettings
    output_format: str = "mp3_44100_128"
    seed: int | None = None
    max_chars_per_episode: int = Field(gt=0)
    cache: bool = True


class Line(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str = Field(pattern=r"^[A-Za-z0-9_-]+$")
    text: str = Field(min_length=1)


class Word(BaseModel):
    text: str
    start: float
    end: float


class VoiceLine(BaseModel):
    """One HyperFrames audio-engine "recording" line."""

    id: str
    audio: str
    words: list[Word]


@dataclass(frozen=True)
class Synthesis:
    audio: bytes
    characters: list[str]
    starts: list[float]
    ends: list[float]


class SpeechClient(Protocol):
    def synthesize(
        self,
        text: str,
        voice_id: str,
        model_id: str,
        settings: VoiceSettings,
        output_format: str,
        seed: int | None,
    ) -> Synthesis: ...


# ── pronunciation layer ───────────────────────────────────────────────────────
@dataclass(frozen=True)
class Prepared:
    original: str
    tts_text: str
    segments: tuple[tuple[int, int, int, int], ...]  # (o_start, o_end, t_start, t_end)
    replaced: tuple[bool, ...]


def load_replacements(path: Path) -> dict[str, str]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    raw = data.get("replacements") or {}
    return {str(k): str(v) for k, v in raw.items()}


def apply_pronunciation(text: str, replacements: dict[str, str]) -> Prepared:
    """Case-sensitive whole-word replacement, longest key first, no overlaps."""
    taken: list[tuple[int, int, str]] = []
    for key in sorted(replacements, key=len, reverse=True):
        pattern = re.compile(rf"(?<!\w){re.escape(key)}(?!\w)")
        for m in pattern.finditer(text):
            if all(m.end() <= a or m.start() >= b for a, b, _ in taken):
                taken.append((m.start(), m.end(), replacements[key]))
    taken.sort()
    segs: list[tuple[int, int, int, int]] = []
    flags: list[bool] = []
    out: list[str] = []
    o = t = 0
    for a, b, rep in taken:
        if a > o:
            segs.append((o, a, t, t + a - o))
            flags.append(False)
            out.append(text[o:a])
            t += a - o
        segs.append((a, b, t, t + len(rep)))
        flags.append(True)
        out.append(rep)
        t += len(rep)
        o = b
    if o < len(text):
        segs.append((o, len(text), t, t + len(text) - o))
        flags.append(False)
        out.append(text[o:])
    return Prepared(text, "".join(out), tuple(segs), tuple(flags))


def _to_tts_span(p: Prepared, start: int, end: int) -> tuple[int, int]:
    """Map an original [start, end) span to the TTS text span covering it."""
    t_start = t_end = 0
    for (os_, oe, ts, te), rep in zip(p.segments, p.replaced, strict=True):
        if os_ <= start < oe:
            t_start = ts if rep else ts + (start - os_)
        if os_ < end <= oe:
            t_end = te if rep else ts + (end - os_)
    return t_start, t_end


# ── alignment → words ─────────────────────────────────────────────────────────
def _char_index_map(tts_text: str, characters: list[str]) -> list[int | None]:
    """tts_text index → alignment index (identity when the API echoes the text)."""
    aligned = "".join(characters)
    if aligned == tts_text:
        return list(range(len(tts_text)))
    mapping: list[int | None] = [None] * len(tts_text)
    sm = difflib.SequenceMatcher(a=tts_text, b=aligned, autojunk=False)
    for a, b, size in sm.get_matching_blocks():
        for k in range(size):
            mapping[a + k] = b + k
    return mapping


def words_from_alignment(p: Prepared, syn: Synthesis) -> list[Word]:
    """Script-spelled words timed against the spoken (pronunciation-layer) audio."""
    idx = _char_index_map(p.tts_text, syn.characters)
    words: list[Word] = []
    for m in re.finditer(r"\S+", p.original):
        ts, te = _to_tts_span(p, m.start(), m.end())
        hits = [i for i in idx[ts:te] if i is not None]
        if not hits:
            raise TtsError(
                "alignment_gap",
                f"no audio timing for word {m.group()!r}",
                "check the pronunciation entry for this word; re-run synth",
            )
        words.append(Word(text=m.group(), start=syn.starts[min(hits)], end=syn.ends[max(hits)]))
    return words


# ── ElevenLabs client (real) ──────────────────────────────────────────────────
class ElevenLabsClient:
    def __init__(self, api_key: str, http: httpx.Client | None = None) -> None:
        self._http = http or httpx.Client(
            base_url=API_BASE, headers={"xi-api-key": api_key}, timeout=HTTP_TIMEOUT_S
        )

    def synthesize(
        self,
        text: str,
        voice_id: str,
        model_id: str,
        settings: VoiceSettings,
        output_format: str,
        seed: int | None,
    ) -> Synthesis:
        body: dict[str, object] = {
            "text": text,
            "model_id": model_id,
            "voice_settings": settings.model_dump(),
        }
        if seed is not None:
            body["seed"] = seed
        url = f"/v1/text-to-speech/{voice_id}/with-timestamps"
        resp = self._post_with_retry(url, body, output_format)
        data = resp.json()
        al = data.get("alignment") or data.get("normalized_alignment")
        if not al:
            raise TtsError(
                "no_alignment",
                f"{model_id} returned no timestamps",
                "pick a model that supports /with-timestamps",
            )
        return Synthesis(
            audio=base64.b64decode(data["audio_base64"]),
            characters=list(al["characters"]),
            starts=[float(x) for x in al["character_start_times_seconds"]],
            ends=[float(x) for x in al["character_end_times_seconds"]],
        )

    def _post_with_retry(self, url: str, body: dict[str, object], fmt: str) -> httpx.Response:
        for attempt in range(MAX_RETRIES):
            try:
                resp = self._http.post(url, params={"output_format": fmt}, json=body)
            except httpx.TransportError as e:
                if attempt == MAX_RETRIES - 1:
                    raise TtsError(
                        "network", str(e), "check connection; re-run (cache keeps done scenes)"
                    ) from e
            else:
                if resp.status_code < 400:
                    return resp
                if resp.status_code not in (429, 500, 502, 503, 504) or attempt == MAX_RETRIES - 1:
                    raise TtsError(
                        f"http_{resp.status_code}",
                        resp.text[:400],
                        "fix model_id/voice_settings in config.yaml or the key/quota",
                    )
            time.sleep(2**attempt)
        raise AssertionError("unreachable")


# ── cache, log, budget ────────────────────────────────────────────────────────
def cache_key(tts_text: str, voice_id: str, cfg: TtsConfig, settings: VoiceSettings) -> str:
    blob = json.dumps(
        {
            "t": tts_text,
            "v": voice_id,
            "m": cfg.model_id,
            "s": settings.model_dump(),
            "f": cfg.output_format,
            "seed": cfg.seed,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(blob.encode()).hexdigest()[:24]


def billed_chars(log_path: Path) -> int:
    if not log_path.exists():
        return 0
    rows = [json.loads(x) for x in log_path.read_text(encoding="utf-8").splitlines() if x.strip()]
    return sum(int(r["chars"]) for r in rows if not r["cached"])


@dataclass(frozen=True)
class Narrator:
    client: SpeechClient
    cfg: TtsConfig
    voice_id: str
    replacements: dict[str, str]
    cache_dir: Path

    def run(
        self,
        lines: list[Line],
        out_dir: Path,
        log_path: Path,
        *,
        allow_over_cap: bool = False,
        settings: VoiceSettings | None = None,
        label: str | None = None,
    ) -> list[VoiceLine]:
        vs = settings or self.cfg.voice_settings
        prepared = [(ln, apply_pronunciation(ln.text, self.replacements)) for ln in lines]
        keys = [cache_key(p.tts_text, self.voice_id, self.cfg, vs) for _, p in prepared]
        self._check_budget(prepared, keys, log_path, allow_over_cap)
        out_dir.mkdir(parents=True, exist_ok=True)
        return [
            self._one(ln, p, k, vs, out_dir, log_path, label)
            for (ln, p), k in zip(prepared, keys, strict=True)
        ]

    def _check_budget(
        self, prepared: list[tuple[Line, Prepared]], keys: list[str], log_path: Path, allow: bool
    ) -> None:
        new = sum(len(p.tts_text) for (_, p), k in zip(prepared, keys, strict=True) if not self._cached(k))
        total = billed_chars(log_path) + new
        if total > self.cfg.max_chars_per_episode and not allow:
            raise TtsError(
                "over_cap",
                f"would bill {new} new chars; episode total {total} > cap {self.cfg.max_chars_per_episode}",
                "ask the creator; re-run with --allow-over-cap only after their yes",
            )

    def _cached(self, key: str) -> bool:
        return self.cfg.cache and (self.cache_dir / f"{key}.json").exists()

    def _one(
        self,
        ln: Line,
        p: Prepared,
        key: str,
        vs: VoiceSettings,
        out_dir: Path,
        log_path: Path,
        label: str | None,
    ) -> VoiceLine:
        cached = self._cached(key)
        if cached:
            meta = json.loads((self.cache_dir / f"{key}.json").read_text(encoding="utf-8"))
            syn = Synthesis(
                (self.cache_dir / f"{key}.mp3").read_bytes(), meta["characters"], meta["starts"], meta["ends"]
            )
        else:
            syn = self.client.synthesize(
                p.tts_text, self.voice_id, self.cfg.model_id, vs, self.cfg.output_format, self.cfg.seed
            )
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            (self.cache_dir / f"{key}.mp3").write_bytes(syn.audio)
            (self.cache_dir / f"{key}.json").write_text(
                json.dumps({"characters": syn.characters, "starts": syn.starts, "ends": syn.ends})
            )
        audio_path = out_dir / f"{ln.id}.mp3"
        audio_path.write_bytes(syn.audio)
        words = words_from_alignment(p, syn)
        _append_log(
            log_path,
            {
                "scene": ln.id,
                "chars": len(p.tts_text),
                "model": self.cfg.model_id,
                "cached": cached,
                "key": key,
                "label": label,
                "ts": int(time.time()),
            },
        )
        return VoiceLine(id=ln.id, audio=str(audio_path), words=words)


def _append_log(path: Path, row: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


# ── composition root ──────────────────────────────────────────────────────────
def load_config(root: Path = ROOT) -> TtsConfig:
    raw = yaml.safe_load((root / "config.yaml").read_text(encoding="utf-8"))["tts"]
    if raw.get("provider") != "elevenlabs":
        raise TtsError(
            "provider",
            "config.yaml tts.provider is not elevenlabs",
            "never switch provider without the creator's yes",
        )
    if "VERIFY" in str(raw.get("model_id")) or not isinstance(raw.get("voice_settings"), dict):
        raise TtsError(
            "unconfigured",
            "tts.model_id / voice_settings not chosen yet",
            "run the voice test (python -m tools.voice_test) and write your pick into config.yaml",
        )
    return TtsConfig.model_validate(raw)


def build_narrator(cfg: TtsConfig, root: Path = ROOT) -> Narrator:
    load_dotenv(root / ".env")
    key = os.environ.get("ELEVENLABS_API_KEY")
    voice = os.environ.get(cfg.voice_id_env)
    if not key or not voice:
        raise TtsError(
            "env", f"ELEVENLABS_API_KEY or {cfg.voice_id_env} missing", "fill .env (never paste keys in chat)"
        )
    return Narrator(
        ElevenLabsClient(key),
        cfg,
        voice,
        load_replacements(root / "series/pronunciation.yaml"),
        root / ".cache/tts",
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="tts_elevenlabs")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("synth", help="narrate scene lines for an episode")
    s.add_argument("--episode", required=True, help="e.g. 000-plantilla")
    s.add_argument("--lines", required=True, type=Path, help='[{"id","text"}] JSON')
    s.add_argument("--allow-over-cap", action="store_true", help="only after the creator's yes")
    args = ap.parse_args(argv)
    try:
        lines = [Line.model_validate(x) for x in json.loads(args.lines.read_text(encoding="utf-8"))]
        ep = ROOT / "videos" / args.episode
        narrator = build_narrator(load_config())
        out = narrator.run(lines, ep / "voice_src", ep / "tts_log.jsonl", allow_over_cap=args.allow_over_cap)
    except TtsError as e:
        print(e.to_json(), file=sys.stderr)
        return 2
    payload = [v.model_dump() for v in out]
    for v in payload:  # audio paths relative to the HyperFrames project dir
        v["audio"] = str(Path(str(v["audio"])).relative_to(ep))
    (ep / "voice_lines.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1))
    print(json.dumps({"ok": True, "lines": len(out), "billed_total": billed_chars(ep / "tts_log.jsonl")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
