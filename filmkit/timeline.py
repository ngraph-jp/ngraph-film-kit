"""Lengths and start times of cuts."""

from __future__ import annotations

import math

from filmkit.model import Cut, Film, Settings


def cut_length(cut: Cut, settings: Settings) -> float:
    """The planned length, or longer if the voiced narration plus a pause needs more time."""
    if cut.voiced is None:
        return float(cut.planned_sec)
    return max(
        float(cut.planned_sec), math.ceil((cut.voiced.audio_sec + settings.pause_sec) * 10) / 10
    )


def cut_starts(film: Film) -> tuple[float, ...]:
    starts: list[float] = []
    t = 0.0
    for cut in film.cuts:
        starts.append(round(t, 3))
        t += cut_length(cut, film.settings)
    return tuple(starts)


def film_length(film: Film) -> float:
    return round(sum(cut_length(c, film.settings) for c in film.cuts), 3)
