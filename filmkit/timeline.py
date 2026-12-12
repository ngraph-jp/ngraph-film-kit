"""Lengths and start times of cuts."""

from __future__ import annotations

import math
from dataclasses import dataclass

from filmkit.model import Clip, Cut, Film, Settings, TransitionKind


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


def tag_window(cut: Cut, length: float) -> tuple[float, float]:
    """When the name tag shows, in seconds into the cut, kept inside the cut and at least 1 s
    long (`check` reports times that had to be moved)."""
    at = max(0.0, min(cut.tag_at or 0.0, length - 1))
    until = length if cut.tag_until is None else min(cut.tag_until, length)
    return at, max(until, at + 1)


def dissolve_overlaps(film: Film) -> tuple[dict[str, float], dict[str, float]]:
    """For each dissolve: the next cut's first clip starts half the dissolve early, fading in,
    and the last cut's last clip plays on for the other half underneath it.
    Returns (seconds early, by clip id), (seconds longer, by clip id)."""
    fade_in: dict[str, float] = {}
    hold_on: dict[str, float] = {}
    for before, cut in zip(film.cuts, film.cuts[1:], strict=False):
        tr = cut.transition
        if tr is None or tr.kind is not TransitionKind.DISSOLVE or not (before.clips and cut.clips):
            continue
        fade_in[cut.clips[0].id] = tr.sec / 2
        hold_on[before.clips[-1].id] = tr.sec / 2
    return fade_in, hold_on
