"""Build a Film from storyboard JSON (one entry per cut, each with its clips)."""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from filmkit.model import (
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
    Mode,
    Overlay,
    Part,
    PartNo,
)

AI_KINDS = {"AIで作る", "ai"}
FIGURE_KINDS = {"編集で作る図", "figure"}
MODES = {"静": Mode.STILL, "動": Mode.MOTION, "図": Mode.FIGURE}


class StoryboardError(ValueError):
    pass


@dataclass(frozen=True)
class ReimportReport:
    added: tuple[ClipId, ...]
    removed: tuple[ClipId, ...]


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
    new_ids = [k.id for c in new.cuts for k in c.clips]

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
            )
        return clip

    cuts = tuple(
        dataclasses.replace(
            c,
            clips=tuple(keep_work(k) for k in c.clips),
            voiced=old_cuts[c.id].voiced if c.id in old_cuts else None,
        )
        for c in new.cuts
    )
    merged = dataclasses.replace(new, cuts=cuts, settings=old.settings, approvals=old.approvals)
    report = ReimportReport(
        added=tuple(i for i in new_ids if i not in old_clips),
        removed=tuple(i for i in old_clips if i not in set(new_ids)),
    )
    return merged, report


def _cut(raw: Mapping[str, Any]) -> Cut:
    return Cut(
        id=CutId(raw["id"]),
        part=PartNo(int(raw["scene"])),
        planned_sec=int(raw["sec"]),
        mode=MODES.get(raw.get("mode", ""), Mode.STILL),
        narration=raw.get("narration", ""),
        on_screen_text=raw.get("on_screen_text", ""),
        name_tag=raw.get("name_tag", ""),
        figure=_figure(raw.get("chart"), raw["id"]),
        group=raw.get("group", ""),
        source=raw.get("source", ""),
        clips=tuple(_clip(k) for k in raw["clips"]),
    )


def _clip(raw: Mapping[str, Any]) -> Clip:
    kind = raw.get("kind", "")
    args = (ClipId(raw["id"]), int(raw["sec"]), raw.get("visual_ja", ""), raw.get("visual_en", ""))
    if kind in AI_KINDS:
        return AiClip(*args, image_prompt=raw.get("prompt") or None)
    if kind in FIGURE_KINDS:
        return FigureClip(*args)
    raise StoryboardError(f"clip {raw['id']}: unknown kind {kind!r}")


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
