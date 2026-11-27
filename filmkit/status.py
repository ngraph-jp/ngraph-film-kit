"""Where a film is in the pipeline."""

from __future__ import annotations

from enum import Enum

from filmkit.footage import footage_clips
from filmkit.model import Film, Gate
from filmkit.narration import is_voiced_current


class Step(Enum):
    STORYBOARD = "storyboard"
    STYLE = "style"
    KEYFRAMES = "keyframes"
    ANIMATIC = "animatic"
    NARRATION = "narration"
    CLIPS = "clips"
    FINISH = "finish"


def next_step(film: Film | None) -> Step:
    if film is None:
        return Step.STORYBOARD
    if film.style is None or Gate.STYLE not in film.approvals:
        return Step.STYLE
    clips = film.ai_clips()
    if any(k.keyframe is None for k in clips):
        return Step.KEYFRAMES
    if Gate.ANIMATIC not in film.approvals:
        return Step.ANIMATIC
    if film.settings.narrated and (
        Gate.NARRATION not in film.approvals
        or not all(is_voiced_current(c, film.settings.voice) for c in film.cuts)
    ):
        return Step.NARRATION
    if any(k.chosen is None for k in film.video_clips()) or any(
        k.footage is None for k in footage_clips(film)
    ):
        return Step.CLIPS
    return Step.FINISH
