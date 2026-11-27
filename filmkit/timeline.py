"""Lengths and start times of cuts."""

from __future__ import annotations

import math
from dataclasses import dataclass

from filmkit.model import Clip, Cut, Film, Settings


def cut_length(cut: Cut, settings: Settings) -> float:
    """The planned length, or longer if the voiced narration plus a pause needs more time."""
    if cut.voiced is None or not settings.narrated:
        return float(cut.planned_sec)
    return max(
        float(cut.planned_sec), math.ceil((cut.voiced.audio_sec + settings.pause_sec) * 10) / 10
    )


def cut_starts(film: Film) -> tuple[float, ...]:
    starts: list[float] = []
    t = 0.0
    for cut in film.cuts:
        starts.append(round(t, 3))
        t = round(t + cut_length(cut, film.settings), 3)
    return tuple(starts)


def film_length(film: Film) -> float:
    return round(sum(cut_length(c, film.settings) for c in film.cuts), 3)


@dataclass(frozen=True)
class Slot:
    clip: Clip
    start: float
    duration: float


def clip_slots(cut: Cut, start: float, length: float) -> tuple[Slot, ...]:
    """Clips play back to back; the last one absorbs any extra time from a long narration."""
    slots: list[Slot] = []
    t = start
    for i, clip in enumerate(cut.clips):
        last = i == len(cut.clips) - 1
        duration = round(start + length - t, 3) if last else float(clip.planned_sec)
        slots.append(Slot(clip, round(t, 3), duration))
        t = round(t + clip.planned_sec, 3)
    return tuple(slots)
