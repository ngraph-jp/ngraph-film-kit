"""Music cues on the timeline, and ducking them under the narration."""

from __future__ import annotations

from filmkit.model import Film, MusicCue
from filmkit.timeline import cut_starts

VOICE_OFFSET_SEC = 0.3
DUCK_LEVEL = 0.3
DUCK_RAMP_SEC = 0.4


def cue_length(cue: MusicCue, film_sec: float) -> float:
    available = min(cue.file_sec - cue.from_sec, film_sec - cue.at_sec)
    if cue.length_sec is not None:
        available = min(available, cue.length_sec)
    return round(max(0.0, available), 3)


def voice_intervals(film: Film) -> list[tuple[float, float]]:
    if not film.settings.narrated:
        return []
    return [
        (
            round(start + VOICE_OFFSET_SEC, 3),
            round(start + VOICE_OFFSET_SEC + cut.voiced.audio_sec, 3),
        )
        for cut, start in zip(film.cuts, cut_starts(film), strict=True)
        if cut.voiced is not None
    ]


def duck_points(
    voices: list[tuple[float, float]],
    cue_start: float,
    cue_len: float,
    duck: float = DUCK_LEVEL,
    ramp: float = DUCK_RAMP_SEC,
) -> list[tuple[float, float]]:
    """Volume envelope (time from the cue's start, level 0..1): full, dipping under each voice.

    Voices closer together than two ramps are merged, so the music doesn't pump between lines.
    """
    local = sorted(
        (max(0.0, a - cue_start), min(cue_len, b - cue_start))
        for a, b in voices
        if b > cue_start and a < cue_start + cue_len
    )
    merged: list[tuple[float, float]] = []
    for a, b in local:
        if merged and a - merged[-1][1] < 2 * ramp:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    points: list[tuple[float, float]] = [(0.0, 1.0)]
    for a, b in merged:
        points += [(max(0.0, a - ramp), 1.0), (a, duck), (b, duck), (min(cue_len, b + ramp), 1.0)]
    out: list[tuple[float, float]] = []
    for t, v in points:
        point = (round(t, 3), v)
        if not out or point != out[-1]:
            out.append(point)
    return out
