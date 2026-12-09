"""Check a rendered film before it goes out: every frame is there, and so is the sound.

A render that loses frames part-way (the browser closes, the disk fills) can still come out at
the right length when the sound or a fixed duration pads it, so length alone proves nothing.
Count the frames.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

from filmkit.model import Film
from filmkit.timeline import film_length

FRAME_SLACK = 1  # frames either way, for rounding at the end


@dataclass(frozen=True)
class RenderFacts:
    frames: int
    fps: float
    video_sec: float
    audio_sec: float | None  # None: no sound in the file


def probe_render(path: Path) -> RenderFacts:  # pragma: no cover - runs ffprobe
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-count_packets", "-show_entries",
         "stream=codec_type,nb_read_packets,r_frame_rate,duration", "-of", "json", str(path)],
        capture_output=True,
        text=True,
        check=True,
    )  # fmt: skip
    streams: list[dict[str, Any]] = json.loads(out.stdout)["streams"]
    video = next(s for s in streams if s["codec_type"] == "video")
    audio = next((s for s in streams if s["codec_type"] == "audio"), None)
    fps = float(Fraction(video["r_frame_rate"]))
    frames = int(video["nb_read_packets"])
    return RenderFacts(
        frames,
        fps,
        round(frames / fps, 3),
        None if audio is None else round(float(audio.get("duration", 0.0)), 3),
    )


def check_render(film: Film, facts: RenderFacts, lead_in_sec: float = 0.0) -> list[str]:
    """Problems with the render, or none. lead_in_sec: black added before the film, if any."""
    problems: list[str] = []
    want = round((film_length(film) + lead_in_sec) * facts.fps)
    if abs(facts.frames - want) > FRAME_SLACK:
        problems.append(
            f"{facts.frames} frames, but the film needs {want} "
            f"({film_length(film) + lead_in_sec:g} s at {facts.fps:g} fps)"
        )
    has_sound = bool(film.music) or any(c.voiced for c in film.cuts)
    if has_sound and facts.audio_sec is None:
        problems.append("no sound in the file, but the film has music or narration")
    return problems
