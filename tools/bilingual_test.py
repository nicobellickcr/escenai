"""Bilingual A/B: how your cloned voice says English terms inside Spanish sentences.

Each variant is sent RAW (the pronunciation table is bypassed) with the episode voice settings, then
the variants of one term are joined with short pauses → output/_bilingual_test/<term>.mp3.
You listen and pick a letter per term; the winners go into series/pronunciation.yaml.

python -m tools.bilingual_test
"""

from __future__ import annotations

import dataclasses
import json
import subprocess
import sys

import yaml

from tools.tts_elevenlabs import ROOT, Line, TtsConfig, TtsError, build_narrator

TEST_CAP_CHARS = 2000
GAP_S = 0.9
OUT = ROOT / "output/_bilingual_test"

# term → (sentence with {x}, variants A, B, C…). A is always the plain English spelling.
TERMS: dict[str, tuple[str, list[str]]] = {
    "chatgpt": ("Esto mismo hace {x} cuando le escribes.", ["ChatGPT", "Chat GPT", "Chat G.P.T."]),
    "claude": ("Yo construyo todos los días con {x}, de Anthropic.", ["Claude", "Clod"]),
    "openai": ("{x} lanzó un modelo nuevo esta semana.", ["OpenAI", "Open AI", "Open ei ai"]),
    "llm": ("Un {x} predice la siguiente palabra.", ["LLM", "L.L.M.", "ele ele eme"]),
    "api": ("Te conectas a través de una {x}.", ["API", "A.P.I.", "a pe i"]),
    "frase": (
        "{x}",
        [
            "Le das un prompt, lo parte en tokens, y eso es machine learning.",
            'Según el paper de Google, "Attention Is All You Need", todo empezó en 2017.',
        ],
    ),
}


def concat(files: list[str], dest: str) -> None:
    inputs: list[str] = []
    for f in files:
        inputs += ["-i", f]
    n = len(files)
    pads = "".join(f"[{i}:a]aresample=44100,apad=pad_dur={GAP_S}[a{i}];" for i in range(n))
    chain = "".join(f"[a{i}]" for i in range(n))
    graph = f"{pads}{chain}concat=n={n}:v=0:a=1[out]"
    cmd = ["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", graph, "-map", "[out]"]
    subprocess.run([*cmd, "-b:a", "160k", dest], check=True)


def main() -> int:
    raw = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    cfg = TtsConfig.model_validate({**raw["tts"], "max_chars_per_episode": TEST_CAP_CHARS})
    narrator = dataclasses.replace(build_narrator(cfg), replacements={})  # raw text on purpose
    report: dict[str, list[str]] = {}
    for term, (sentence, variants) in TERMS.items():
        lines = [Line(id=f"{term}_{chr(65 + i)}", text=sentence.format(x=v)) for i, v in enumerate(variants)]
        try:
            narrator.run(lines, OUT / "clips", OUT / "tts_log.jsonl", label=f"bilingual:{term}")
        except TtsError as e:
            print(json.dumps({"term": term, "error": e.message[:200]}))
            return 1
        concat([str(OUT / "clips" / f"{ln.id}.mp3") for ln in lines], str(OUT / f"{term}.mp3"))
        report[term] = [f"{chr(65 + i)}: {ln.text}" for i, ln in enumerate(lines)]
    (OUT / "variants.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
