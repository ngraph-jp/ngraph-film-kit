"""Narration: which cuts need audio, and how long each cut runs once voiced."""

from __future__ import annotations

import dataclasses
import hashlib
import io
import re
import wave
from collections.abc import Callable
from pathlib import Path

from filmkit.costs import log_cost, tts_cost
from filmkit.model import Cut, Film, Narration

_STAGE_NOTE = re.compile(r"（[^）]*）|\([^)]*\)")


def spoken_text(narration: str) -> str:
    return _STAGE_NOTE.sub("", narration).strip()


def text_hash(narration: str) -> str:
    return hashlib.sha256(spoken_text(narration).encode("utf-8")).hexdigest()[:16]


def needs_voice(cut: Cut) -> bool:
    return bool(spoken_text(cut.narration))


def is_voiced_current(cut: Cut) -> bool:
    if not needs_voice(cut):
        return True
    return cut.voiced is not None and cut.voiced.text_hash == text_hash(cut.narration)


class NoVoiceChosen(RuntimeError):
    pass


Speech = Callable[[str, str], bytes]
"""(text, voice name) -> WAV bytes."""


def wav_seconds(data: bytes) -> float:
    with wave.open(io.BytesIO(data), "rb") as w:
        return w.getnframes() / w.getframerate()


def narrate(workspace: Path, film: Film, speech: Speech) -> Film:
    """Voices every cut whose spoken text is new or changed; writes audio/<cut>.wav."""
    voice = film.settings.voice
    if voice is None:
        raise NoVoiceChosen("choose a voice first (filmkit set voice <name>)")
    (workspace / "audio").mkdir(parents=True, exist_ok=True)
    cuts: list[Cut] = []
    for cut in film.cuts:
        if is_voiced_current(cut) or not needs_voice(cut):
            cuts.append(cut)
            continue
        text = spoken_text(cut.narration)
        data = speech(text, voice)
        rel = f"audio/{cut.id}.wav"
        (workspace / rel).write_bytes(data)
        log_cost(
            workspace, "narration", voice, cut.id, len(text), "chars", tts_cost(voice, len(text))
        )
        cuts.append(
            dataclasses.replace(
                cut, voiced=Narration(text_hash(cut.narration), rel, round(wav_seconds(data), 3))
            )
        )
    return dataclasses.replace(film, cuts=tuple(cuts))


def sample_voices(
    workspace: Path, film: Film, voices: list[str], speech: Speech, text: str | None = None
) -> list[Path]:
    """Reads the given text (default: the first spoken line) in each voice, to compare them."""
    if text is None:
        text = next((spoken_text(c.narration) for c in film.cuts if needs_voice(c)), "こんにちは。")
    folder = workspace / "audio" / "samples"
    folder.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    for voice in voices:
        path = folder / f"{voice}.wav"
        path.write_bytes(speech(text, voice))
        log_cost(
            workspace, "narration", voice, "sample", len(text), "chars", tts_cost(voice, len(text))
        )
        paths.append(path)
    return paths
