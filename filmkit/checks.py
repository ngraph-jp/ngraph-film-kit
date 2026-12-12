"""Storyboard rules: pacing limits and how numbers appear on screen."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum

from filmkit.clips import media_start, seconds_left, take_in_use
from filmkit.model import AiClip, Cut, FigureClip, Film, Overlay, Shown
from filmkit.narration import spoken_text
from filmkit.timeline import clip_slots, cut_length, dissolve_overlaps, tag_window

FIGURE_MIN_SEC = 5
AI_CLIP_MIN_SEC = 2  # the take is longer: handles, and the model makes at least 3 s
AI_CLIP_MAX_SEC = 15
NARRATION_MAX_CPS = 5.0

_NOT_COUNTED = re.compile(r"[\s、。，．,.!！?？「」『』・…ー―〜~：:;；]")
_PER_UNIT = re.compile(r"(1人|一人|人口千人)(当たり|あたり)")
_NUM = r"\d+(?:[.,]\d+)*"
_NUMBER = re.compile(rf"{_NUM}(?:\s*[〜~～\-]\s*{_NUM})?")
_CLIP_MEDIA = re.compile(r'src="(?:\.\./)?(clips/([^/"]+)/[^"]+)"')


class Rule(Enum):
    FIGURE_TOO_SHORT = "figure_too_short"
    AI_CLIP_LENGTH = "ai_clip_length"
    NARRATION_TOO_FAST = "narration_too_fast"
    NUMBER_WITHOUT_COMPARISON = "number_without_comparison"
    MORE_THAN_ONE_NUMBER = "more_than_one_number"
    CLIPS_DONT_FILL_CUT = "clips_dont_fill_cut"
    TAKE_TOO_SHORT = "take_too_short"
    FIGURE_MEDIA_NOT_IN_USE = "figure_media_not_in_use"
    MESSAGE_PUNCTUATION = "message_punctuation"
    TAG_TIMES = "tag_times"
    FIGURE_PLACEHOLDER = "figure_placeholder"
    DISSOLVE_TAKE = "dissolve_take"
    CREDITS_OVER_TAG = "credits_over_tag"


@dataclass(frozen=True)
class Issue:
    subject: str
    rule: Rule
    message: str


def check_film(film: Film) -> list[Issue]:
    return [
        *(
            issue
            for cut in film.cuts
            for issue in check_cut(cut, cut_length(cut, film.settings), film.settings.narrated)
        ),
        *_dissolve_takes(film),
        *_credits_over_tags(film),
    ]


def _dissolve_takes(film: Film) -> list[Issue]:
    """A dissolve plays the shot before half the dissolve longer, and the shot after half the
    dissolve earlier: the takes must have those seconds."""
    early, late = dissolve_overlaps(film)
    issues: list[Issue] = []
    for cut in film.cuts:
        for slot in clip_slots(cut, 0.0, cut_length(cut, film.settings)):
            clip = slot.clip
            take = take_in_use(clip) if isinstance(clip, AiClip) else None
            if take is None:
                continue
            post = late.get(clip.id, 0.0)
            if post and seconds_left(take, slot.duration) < slot.duration + post - 0.05:
                issues.append(
                    Issue(
                        clip.id,
                        Rule.DISSOLVE_TAKE,
                        f"the dissolve after it needs {post:g} s more than {take.id} has",
                    )
                )
            pre = early.get(clip.id, 0.0)
            if pre and media_start(take, slot.duration) < pre - 0.05:
                issues.append(
                    Issue(
                        clip.id,
                        Rule.DISSOLVE_TAKE,
                        f"the dissolve into it needs {pre:g} s before its start in {take.id}; "
                        f"choose a later --start",
                    )
                )
    return issues


def _credits_over_tags(film: Film) -> list[Issue]:
    """The end credits sit where name tags do (bottom right)."""
    lines = film.settings.credit_lines
    if not lines:
        return []
    total = sum(cut_length(c, film.settings) for c in film.cuts)
    begin = total - film.settings.credits_sec
    issues: list[Issue] = []
    t = 0.0
    for cut in film.cuts:
        length = cut_length(cut, film.settings)
        if cut.name_tag:
            _, until = tag_window(cut, length)
            if t + until > begin + 0.05:
                issues.append(
                    Issue(
                        cut.id,
                        Rule.CREDITS_OVER_TAG,
                        "its name tag is still up when the end credits come in; end it earlier "
                        "(tag_until) or shorten credits_sec",
                    )
                )
        t += length
    return issues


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
    if round(sum(k.planned_sec for k in cut.clips) * 10) != round(cut.planned_sec * 10):
        issues.append(
            Issue(cut.id, Rule.CLIPS_DONT_FILL_CUT, "clip lengths don't add up to the cut length")
        )
    issues += _short_takes(cut, length)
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
    if cut.text_style == "message" and re.search(r"[、。，．]", cut.on_screen_text):
        issues.append(
            Issue(cut.id, Rule.MESSAGE_PUNCTUATION, "a message is shown without 、 or 。")
        )
    at = cut.tag_at or 0.0
    until = length if cut.tag_until is None else cut.tag_until
    if cut.name_tag and not (0 <= at < until <= length and until - at >= 1):
        issues.append(
            Issue(cut.id, Rule.TAG_TIMES, f"tag from {at:g} s to {until:g} s in a {length:g} s cut")
        )
    return issues


def _short_takes(cut: Cut, length: float) -> list[Issue]:
    """A video take must last the whole slot, or the picture freezes at its end."""
    issues: list[Issue] = []
    for slot in clip_slots(cut, 0.0, length):
        clip = slot.clip
        if not isinstance(clip, AiClip) or clip.shown is not Shown.VIDEO:
            continue
        take = next((t for t in clip.takes if t.id == clip.chosen), None)
        if take is None:
            continue
        left = seconds_left(take, slot.duration)
        if slot.duration > left + 0.05:
            issues.append(
                Issue(
                    clip.id,
                    Rule.TAKE_TOO_SHORT,
                    f"slot {slot.duration:g}s, but {take.id} has {left:g}s from its start",
                )
            )
    return issues


def check_figure_media(film: Film, figures: Mapping[str, str]) -> list[Issue]:
    """A figure may show a clip only through the take in use or its key frame, so a new take
    chosen for a clip (a redraw, or one cleared for the film) can't be missed in a figure.

    figures: figure clip id -> its HTML.
    """
    clips = {k.id: k for k in film.ai_clips()}
    issues: list[Issue] = []
    for fig_id, html in sorted(figures.items()):
        for path, clip_id in _CLIP_MEDIA.findall(html):
            clip = clips.get(clip_id)
            if clip is None:
                issues.append(
                    Issue(fig_id, Rule.FIGURE_MEDIA_NOT_IN_USE, f"{path}: no AI clip {clip_id}")
                )
                continue
            chosen = next((t for t in clip.takes if t.id == clip.chosen), None)
            allowed = {
                p for p in (chosen and chosen.path, clip.keyframe and clip.keyframe.path) if p
            }
            if path not in allowed:
                in_use = chosen.id if chosen else "no take"
                issues.append(
                    Issue(
                        fig_id,
                        Rule.FIGURE_MEDIA_NOT_IN_USE,
                        f"{path}: {clip_id} uses {in_use}",
                    )
                )
    return issues


def count_spoken_chars(narration: str) -> int:
    return len(_NOT_COUNTED.sub("", spoken_text(narration)))


def count_numbers(text: str) -> int:
    return len(_NUMBER.findall(_PER_UNIT.sub("", text)))
