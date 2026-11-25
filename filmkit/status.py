"""Where a film is in the pipeline."""

from __future__ import annotations

from enum import Enum

from filmkit.model import Film, Gate
from filmkit.narration import is_voiced_current


class Step(Enum):
    STORYBOARD = "storyboard"
    ANIMATIC = "animatic"
    NARRATION = "narration"
    STYLE = "style"
    KEYFRAMES = "keyframes"
    CLIPS = "clips"
    FINISH = "finish"


def next_step(film: Film | None) -> Step:
    if film is None:
        return Step.STORYBOARD
    if Gate.ANIMATIC not in film.approvals:
        return Step.ANIMATIC
    if Gate.NARRATION not in film.approvals or not all(is_voiced_current(c) for c in film.cuts):
        return Step.NARRATION
    clips = film.ai_clips()
    if Gate.STYLE not in film.approvals or any(k.prompt is None for k in clips):
        return Step.STYLE
    if any(k.keyframe is None or not k.keyframe.approved for k in clips):
        return Step.KEYFRAMES
    if any(k.chosen is None for k in clips):
        return Step.CLIPS
    return Step.FINISH
