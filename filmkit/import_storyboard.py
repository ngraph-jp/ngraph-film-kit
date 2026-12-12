"""Build a Film from storyboard JSON (one entry per cut, each with its clips)."""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from filmkit.model import (
    TRANSITION_DEFAULT_SEC,
    AiClip,
    Bar,
    BarChart,
    Clip,
    ClipId,
    Cut,
    CutId,
    Figure,
    FigureClip,
    Film,
    FootageClip,
    Gate,
    Mode,
    Overlay,
    Part,
    PartNo,
    Transition,
    TransitionKind,
)
from filmkit.narration import needs_voice

AI_KINDS = {"AIで作る", "ai"}
FIGURE_KINDS = {"編集で作る図", "figure"}
REAL_FOOTAGE_MARK = "【実写】"
MODES = {"静": Mode.STILL, "動": Mode.MOTION, "図": Mode.FIGURE}


class StoryboardError(ValueError):
    pass


@dataclass(frozen=True)
class ReimportReport:
    """What changed in the storyboard, by clip or cut id."""

    added: tuple[ClipId, ...] = ()
    removed: tuple[ClipId, ...] = ()
    visual_changed: tuple[ClipId, ...] = ()
    length_changed: tuple[ClipId, ...] = ()
    narration_changed: tuple[CutId, ...] = ()
    text_changed: tuple[CutId, ...] = ()

    def any_change(self) -> bool:
        return any(
            (
                self.added,
                self.removed,
                self.visual_changed,
                self.length_changed,
                self.narration_changed,
                self.text_changed,
            )
        )


def seconds(raw: float | str) -> float:
    """A length in tenths of a second. Whole numbers stay ints, so film.json keeps 8, not 8.0."""
    tenths = round(float(raw) * 10)
    return tenths // 10 if tenths % 10 == 0 else tenths / 10


def import_storyboard(raw: Mapping[str, Any]) -> Film:
    parts = tuple(
        Part(PartNo(int(p["scene"])), p["name"], p.get("summary", ""), p.get("question", ""))
        for p in raw["parts"]
    )
    cuts = tuple(_cut(c) for c in raw["cuts"])
    ids = [k.id for c in cuts for k in c.clips]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        raise StoryboardError(f"duplicate clip ids: {', '.join(dupes)}")
    return Film(title=raw.get("title", ""), parts=parts, cuts=cuts)


def merge_reimport(old: Film, new: Film) -> tuple[Film, ReimportReport]:
    old_clips = {k.id: k for c in old.cuts for k in c.clips}
    old_cuts = {c.id: c for c in old.cuts}

    def keep_work(clip: Clip) -> Clip:
        prev = old_clips.get(clip.id)
        if isinstance(clip, AiClip) and isinstance(prev, AiClip):
            return dataclasses.replace(
                clip,
                image_prompt=prev.image_prompt,
                motion_prompt=prev.motion_prompt,
                keyframe=prev.keyframe,
                takes=prev.takes,
                chosen=prev.chosen,
                shown=prev.shown,
            )
        if isinstance(clip, FootageClip) and isinstance(prev, FootageClip):
            return dataclasses.replace(clip, footage=prev.footage)
        return clip

    cuts = tuple(
        dataclasses.replace(
            c,
            clips=tuple(keep_work(k) for k in c.clips),
            voiced=old_cuts[c.id].voiced if c.id in old_cuts and needs_voice(c) else None,
        )
        for c in new.cuts
    )
    report = _diff(old, new)
    approvals = old.approvals
    if report.any_change():
        approvals -= {Gate.ANIMATIC}
    if report.narration_changed or report.length_changed or report.added or report.removed:
        approvals -= {Gate.NARRATION}
    merged = dataclasses.replace(
        new,
        cuts=cuts,
        settings=old.settings,
        approvals=approvals,
        style=old.style,
        music=old.music,
    )
    return merged, report


def _diff(old: Film, new: Film) -> ReimportReport:
    old_clips = {k.id: k for c in old.cuts for k in c.clips}
    new_clips = {k.id: k for c in new.cuts for k in c.clips}
    old_cuts = {c.id: c for c in old.cuts}
    both = [i for i in new_clips if i in old_clips]
    shared_cuts = [c for c in new.cuts if c.id in old_cuts]
    return ReimportReport(
        added=tuple(i for i in new_clips if i not in old_clips),
        removed=tuple(i for i in old_clips if i not in new_clips),
        visual_changed=tuple(
            i
            for i in both
            if (old_clips[i].visual_ja, old_clips[i].visual_en)
            != (new_clips[i].visual_ja, new_clips[i].visual_en)
            or type(old_clips[i]) is not type(new_clips[i])
        ),
        length_changed=tuple(
            i for i in both if old_clips[i].planned_sec != new_clips[i].planned_sec
        ),
        narration_changed=tuple(
            c.id for c in shared_cuts if c.narration != old_cuts[c.id].narration
        ),
        text_changed=tuple(
            c.id
            for c in shared_cuts
            if (
                c.on_screen_text,
                c.name_tag,
                c.figure,
                c.group,
                c.transition,
                c.tag_at,
                c.tag_until,
                c.text_style,
            )
            != (
                old_cuts[c.id].on_screen_text,
                old_cuts[c.id].name_tag,
                old_cuts[c.id].figure,
                old_cuts[c.id].group,
                old_cuts[c.id].transition,
                old_cuts[c.id].tag_at,
                old_cuts[c.id].tag_until,
                old_cuts[c.id].text_style,
            )
        ),
    )


def _cut(raw: Mapping[str, Any]) -> Cut:
    return Cut(
        id=CutId(raw["id"]),
        part=PartNo(int(raw["scene"])),
        planned_sec=seconds(raw["sec"]),
        mode=MODES.get(raw.get("mode", ""), Mode.STILL),
        narration=raw.get("narration", ""),
        on_screen_text=raw.get("on_screen_text", ""),
        name_tag=raw.get("name_tag", ""),
        figure=_figure(raw.get("chart"), raw["id"]),
        group=raw.get("group", ""),
        source=raw.get("source", ""),
        clips=tuple(_clip(k) for k in raw["clips"]),
        transition=_transition(raw.get("transition"), raw["id"]),
        tag_at=_opt_sec(raw.get("tag_at")),
        tag_until=_tag_until(raw),
        text_style=_text_style(raw.get("text_style", ""), raw["id"]),
    )


TEXT_STYLES = ("", "heading", "message")


def _opt_sec(value: Any) -> float | None:
    return None if value is None else round(float(value), 1)


def _tag_until(raw: Mapping[str, Any]) -> float | None:
    until = _opt_sec(raw.get("tag_until"))
    if until is not None and until <= (_opt_sec(raw.get("tag_at")) or 0.0):
        raise StoryboardError(f"cut {raw['id']}: tag_until must come after tag_at")
    return until


def _text_style(value: str, cut_id: str) -> str:
    if value not in TEXT_STYLES:
        raise StoryboardError(
            f'cut {cut_id}: text_style is "heading", "message" or left out, not {value!r}'
        )
    return value


def _clip(raw: Mapping[str, Any]) -> Clip:
    kind = raw.get("kind", "")
    args = (
        ClipId(raw["id"]),
        seconds(raw["sec"]),
        raw.get("visual_ja", ""),
        raw.get("visual_en", ""),
    )
    if kind in AI_KINDS and args[2].startswith(REAL_FOOTAGE_MARK):
        return FootageClip(*args)
    if kind in AI_KINDS:
        return AiClip(*args, image_prompt=raw.get("prompt") or None)
    if kind in FIGURE_KINDS:
        return FigureClip(*args)
    raise StoryboardError(f"clip {raw['id']}: unknown kind {kind!r}")


def _transition(raw: str | Mapping[str, Any] | None, cut_id: str) -> Transition | None:
    """ "flash", or {"type": "glitch", "sec": 0.8}; none or "cut" is a hard cut."""
    name = raw if isinstance(raw, str) or raw is None else raw.get("type")
    if name in (None, "", "cut"):
        return None
    try:
        kind = TransitionKind(name)
    except ValueError:
        known = ", ".join(["cut", *(k.value for k in TransitionKind)])
        raise StoryboardError(f"cut {cut_id}: unknown transition {name!r} ({known})") from None
    sec = raw.get("sec") if isinstance(raw, Mapping) else None
    return Transition(kind, float(sec) if sec is not None else TRANSITION_DEFAULT_SEC[kind])


def _figure(raw: Mapping[str, Any] | None, cut_id: str) -> Figure | None:
    if raw is None:
        return None
    if raw["type"] == "overlay":
        return Overlay(text=raw["text"], note=raw.get("note", ""))
    if raw["type"] == "graph":
        bars = tuple(
            Bar(str(label), float(value), str(shown)) for label, value, shown in raw["items"]
        )
        return BarChart(unit=raw.get("unit", ""), bars=bars, note=raw.get("note", ""))
    raise StoryboardError(f"cut {cut_id}: unknown chart type {raw['type']!r}")
