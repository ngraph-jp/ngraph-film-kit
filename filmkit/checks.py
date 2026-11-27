"""Storyboard rules: pacing limits and how numbers appear on screen."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from filmkit.model import AiClip, Cut, FigureClip, Film, Overlay
from filmkit.narration import spoken_text
from filmkit.timeline import cut_length

FIGURE_MIN_SEC = 5
AI_CLIP_MIN_SEC = 2  # the take is longer: handles, and the model makes at least 3 s
AI_CLIP_MAX_SEC = 15
NARRATION_MAX_CPS = 5.0

_NOT_COUNTED = re.compile(r"[\s、。，．,.!！?？「」『』・…ー―〜~：:;；]")
_PER_UNIT = re.compile(r"(1人|一人|人口千人)(当たり|あたり)")
_NUM = r"\d+(?:[.,]\d+)*"
_NUMBER = re.compile(rf"{_NUM}(?:\s*[〜~～\-]\s*{_NUM})?")


class Rule(Enum):
    FIGURE_TOO_SHORT = "figure_too_short"
    AI_CLIP_LENGTH = "ai_clip_length"
    NARRATION_TOO_FAST = "narration_too_fast"
    NUMBER_WITHOUT_COMPARISON = "number_without_comparison"
    MORE_THAN_ONE_NUMBER = "more_than_one_number"
    CLIPS_DONT_FILL_CUT = "clips_dont_fill_cut"


@dataclass(frozen=True)
class Issue:
    subject: str
    rule: Rule
    message: str


def check_film(film: Film) -> list[Issue]:
    return [
        issue
        for cut in film.cuts
        for issue in check_cut(cut, cut_length(cut, film.settings), film.settings.narrated)
    ]


def check_cut(cut: Cut, length: float, narrated: bool = True) -> list[Issue]:
    issues: list[Issue] = []
    for clip in cut.clips:
        if isinstance(clip, FigureClip) and clip.planned_sec < FIGURE_MIN_SEC:
            issues.append(
                Issue(
                    clip.id,
                    Rule.FIGURE_TOO_SHORT,
                    f"figure {clip.planned_sec}s < {FIGURE_MIN_SEC}s",
                )
            )
        if isinstance(clip, AiClip) and not AI_CLIP_MIN_SEC <= clip.planned_sec <= AI_CLIP_MAX_SEC:
            issues.append(
                Issue(
                    clip.id,
                    Rule.AI_CLIP_LENGTH,
                    f"AI clip {clip.planned_sec}s outside {AI_CLIP_MIN_SEC}–{AI_CLIP_MAX_SEC}s",
                )
            )
    if sum(k.planned_sec for k in cut.clips) != cut.planned_sec:
        issues.append(
            Issue(cut.id, Rule.CLIPS_DONT_FILL_CUT, "clip lengths don't add up to the cut length")
        )
    chars = count_spoken_chars(cut.narration)
    if narrated and chars / length > NARRATION_MAX_CPS:
        issues.append(
            Issue(
                cut.id,
                Rule.NARRATION_TOO_FAST,
                f"{chars} characters in {length:g}s (max {NARRATION_MAX_CPS:g}/s)",
            )
        )
    if isinstance(cut.figure, Overlay):
        if not cut.figure.note.strip():
            issues.append(
                Issue(
                    cut.id, Rule.NUMBER_WITHOUT_COMPARISON, "number has no national value or rank"
                )
            )
        if count_numbers(cut.figure.text) > 1:
            issues.append(Issue(cut.id, Rule.MORE_THAN_ONE_NUMBER, f"{cut.figure.text!r}"))
    return issues


def count_spoken_chars(narration: str) -> int:
    return len(_NOT_COUNTED.sub("", spoken_text(narration)))


def count_numbers(text: str) -> int:
    return len(_NUMBER.findall(_PER_UNIT.sub("", text)))
