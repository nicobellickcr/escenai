"""One-time voice test: config.yaml voice_test sentences × candidate models × presets.

python -m tools.voice_test  → output/_voice_test/<model>__<preset>.mp3
Goes through the same adapter as episodes (pronunciation, cache, char log).
"""

from __future__ import annotations

import json
import sys

import yaml

from tools.tts_elevenlabs import ROOT, Line, TtsConfig, TtsError, VoiceSettings, build_narrator

CANDIDATES = ("eleven_v4", "eleven_v3", "eleven_multilingual_v2")
VOICE_TEST_CAP_CHARS = 3000

PRESETS: dict[str, VoiceSettings] = {
    "estable": VoiceSettings(
        stability=0.6, similarity_boost=0.85, style=0.0, use_speaker_boost=True, speed=1.0
    ),
    "expresivo": VoiceSettings(
        stability=0.35, similarity_boost=0.85, style=0.35, use_speaker_boost=True, speed=1.05
    ),
}
# Eleven v3 only accepts discrete stability: 0.0 creative / 0.5 natural / 1.0 robust.
V3_STABILITY = {"estable": 0.5, "expresivo": 0.0}


def settings_for(model: str, preset: str) -> VoiceSettings:
    vs = PRESETS[preset]
    if model == "eleven_v3":
        return vs.model_copy(update={"stability": V3_STABILITY[preset]})
    return vs


def main() -> int:
    raw = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    text = " ".join(raw["voice_test"])
    out = ROOT / "output/_voice_test"
    results: list[dict[str, object]] = []
    for model in CANDIDATES:
        cfg = TtsConfig.model_validate(
            {
                **raw["tts"],
                "model_id": model,
                "voice_settings": PRESETS["estable"].model_dump(),
                "max_chars_per_episode": VOICE_TEST_CAP_CHARS,
            }
        )
        narrator = build_narrator(cfg)
        for preset in PRESETS:
            name = f"{model}__{preset}"
            try:
                narrator.run(
                    [Line(id=name, text=text)],
                    out,
                    out / "tts_log.jsonl",
                    settings=settings_for(model, preset),
                    label=name,
                )
                results.append({"file": f"{name}.mp3", "ok": True})
            except TtsError as e:
                results.append({"file": f"{name}.mp3", "ok": False, "error": e.message[:200]})
    print(json.dumps(results, indent=1))
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
