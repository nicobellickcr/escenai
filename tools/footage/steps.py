"""The two steps a person (or the model) sits between: hear the takes, then cut the ones that were picked."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from itertools import count
from pathlib import Path

from pydantic import BaseModel, Field

from tools.footage import align, cut, hear, picture, plan, speech, takes, voice
from tools.footage.check import CheckConfig
from tools.footage.media import SAMPLE_RATE, Audio, MediaError, probe, read_wav, write_wav
from tools.footage.models import CutPlan, Span, TakeReport, Word
from tools.footage.picture import PictureConfig
from tools.footage.plan import PauseConfig
from tools.footage.speech import SpeechConfig
from tools.footage.voice import Room, VoiceConfig

Say = Callable[[str], None]


class FootageConfig(BaseModel, frozen=True):
    """`footage:` in config.yaml. Everything has a default, so the section can stay short."""

    language: str = "es"
    glossary: list[str] = Field(default_factory=list)  # names the transcriber misspells
    tail_s: float = 1.9
    jobs: int = 3
    voice: VoiceConfig = VoiceConfig()
    speech: SpeechConfig = SpeechConfig()
    pauses: PauseConfig = PauseConfig()
    picture: PictureConfig = PictureConfig()
    check: CheckConfig = CheckConfig()


class Job(BaseModel):
    """footage.json: what was measured about the recording, so later steps never measure it twice."""

    source: Path
    room: Room
    fps: int
    runs: list[Span]


def to_16k(x: Audio) -> Audio:
    """48 kHz to 16 kHz for the transcriber."""
    return voice.resample(x, SAMPLE_RATE, hear.RATE)


def script_lines(path: Path) -> list[tuple[str, str]]:
    """(scene id, words to say) from the parsed script."""
    return [(s["id"], s["voz"]) for s in json.loads(path.read_text(encoding="utf-8"))["scenes"]]


def _keep_picks(path: Path, new: str, say: Say) -> None:
    """Picks may have been edited by hand: they are moved aside, never written over."""
    if not path.exists() or path.read_text(encoding="utf-8") == new:
        return
    old = next(p for n in count(1) if not (p := path.with_name(f"{path.stem}.old{n}.json")).exists())
    path.replace(old)
    say(f"the takes.json that was here is now {old.name}")


def find_takes(
    source: Path,
    project: Path,
    ears: hear.Transcriber,
    cfg: FootageConfig,
    lines: Sequence[tuple[str, str]] = (),
    room: Room | None = None,
    say: Say = print,
) -> TakeReport:
    """Clean the voice, find every phrase, and propose the take to use for each line."""
    media = probe(source)
    if not media.has_audio:
        raise MediaError(f"{source.name} has no sound")
    raw = voice.recording(source)
    room = room or voice.room_of(raw, cfg.voice)
    done, clean = voice.master(raw, room, cfg=cfg.voice)
    say(f"{source.name}: {media.width}x{media.height}, {media.film_fps} fps, {media.duration:.0f} s, {room}")
    if media.hdr:
        say("HDR recording: `cut` turns its colours into normal video. Next time turn HDR off in the camera")
    runs = speech.speech_runs(speech.levels(clean, SAMPLE_RATE), cfg.speech)
    spans = [(p.start, p.end) for p in speech.phrases(runs, cfg.speech)]
    phrases = align.spell(hear.listen(ears, to_16k(clean), spans, runs), cfg.glossary)
    found = takes.report(lines, phrases) if lines else takes.free(phrases)
    write_wav(project / "src/voice48.wav", done)
    write_wav(project / "src/clean48.wav", clean)
    job = Job(source=source, room=room, fps=media.film_fps, runs=runs)
    (project / "footage.json").write_text(job.model_dump_json(indent=1) + "\n", encoding="utf-8")
    proposed = found.model_dump_json(indent=1) + "\n"
    _keep_picks(project / "takes.json", proposed, say)
    (project / "takes.json").write_text(proposed, encoding="utf-8")
    (project / "takes.md").write_text(takes.markdown(found), encoding="utf-8")
    return found


def picked_words(
    found: TakeReport, ears: hear.Transcriber, clean16: Audio, runs: list[Span], cfg: FootageConfig
) -> list[tuple[str, list[Word]]]:
    """Exact times for the words of every picked chunk. The chunk is heard again: it may have been edited."""
    out = []
    for row in found.lines:
        words: list[Word] = []
        for chunk in row.candidates[row.pick].chunks if row.pick is not None else []:
            span = (chunk.start, chunk.end)
            heard = hear.listen(ears, clean16, [span], runs)[0].words
            words += align.exact(chunk.say, heard, span, runs, cfg.speech)
        out.append((row.id, words))
    return out


def cut_takes(
    project: Path,
    ears: hear.Transcriber,
    cfg: FootageConfig,
    only: Sequence[str] = (),
    clips: bool = True,
    say: Say = print,
) -> cut.Edl:
    """Cut what takes.json picks: scene clips, scene voices and every timing file."""
    job = Job.model_validate_json((project / "footage.json").read_text(encoding="utf-8"))
    found = TakeReport.model_validate_json((project / "takes.json").read_text(encoding="utf-8"))
    clean16 = to_16k(read_wav(project / "src/clean48.wav"))
    scenes = picked_words(found, ears, clean16, job.runs, cfg)
    made: CutPlan = plan.build(str(job.source), job.fps, scenes, job.runs, cfg.tail_s, cfg.pauses)
    (project / "plan.json").write_text(made.model_dump_json(indent=1) + "\n", encoding="utf-8")
    stem = read_wav(project / "src/voice48.wav")
    return cut.render(project, made, probe(job.source), stem, only, cfg.jobs, picture=clips, say=say)


def paint(
    project: Path,
    cfg: FootageConfig,
    places: Sequence[str] = (),
    person: bool = False,
    only: Sequence[str] = (),
    say: Say = print,
) -> dict[str, picture.SceneTrack]:
    """Grade the cut clips and cut the person out. Outdoors the light is solved per scene, indoors once."""
    job = Job.model_validate_json((project / "footage.json").read_text(encoding="utf-8"))
    edl = cut.Edl.model_validate_json((project / "edl.json").read_text(encoding="utf-8"))
    return picture.pictures(
        project, edl, cfg.picture, places, person, job.room == "outdoor", only, cfg.jobs - 1 or 1, say
    )
