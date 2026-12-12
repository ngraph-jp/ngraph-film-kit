"""Save and load film.json in a workspace folder."""

from __future__ import annotations

import dataclasses
import json
import os
import tempfile
from pathlib import Path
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
    Footage,
    FootageClip,
    Gate,
    Generated,
    Imported,
    Keyframe,
    Mode,
    MusicCue,
    MusicUse,
    Narration,
    Overlay,
    Part,
    PartNo,
    Settings,
    Shown,
    Style,
    Take,
    TakeId,
    TakeOrigin,
    TakeUse,
    Transition,
    TransitionKind,
)

FILM_FILE = "film.json"
SCHEMA_VERSION = 1


def load_film(workspace: Path) -> Film | None:
    path = workspace / FILM_FILE
    if not path.exists():
        return None
    return film_from_dict(json.loads(path.read_text("utf-8")))


def save_film(workspace: Path, film: Film) -> None:
    """Write atomically, so an interrupted save never leaves a half-written film.json."""
    workspace.mkdir(parents=True, exist_ok=True)
    text = json.dumps(film_to_dict(film), ensure_ascii=False, indent=2) + "\n"
    fd, tmp = tempfile.mkstemp(dir=workspace, prefix=".film.", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, workspace / FILM_FILE)


def film_to_dict(film: Film) -> dict[str, Any]:
    s = film.settings
    return {
        "schema_version": SCHEMA_VERSION,
        "title": film.title,
        "settings": {
            "video_model": s.video_model,
            "image_model": s.image_model,
            "voice": s.voice,
            "resolution": s.resolution,
            "pause_sec": s.pause_sec,
            "duck_level": s.duck_level,
            "narrated": s.narrated,
            "review_labels": s.review_labels,
            "clip_marks": s.clip_marks,
            "references_dir": s.references_dir,
            "tag_plate": s.tag_plate,
            "budget_usd": s.budget_usd,
            "credit_lines": list(s.credit_lines),
            "credits_sec": s.credits_sec,
            "finish_brightness": s.finish_brightness,
            "finish_contrast": s.finish_contrast,
            "finish_saturation": s.finish_saturation,
        },
        "storyboard_source": film.storyboard_source,
        "approvals": sorted(g.value for g in film.approvals),
        "style": None
        if film.style is None
        else {"look": film.style.look, "avoid": film.style.avoid},
        "music": [
            {
                "path": m.path,
                "use": m.use.value,
                "source": m.source,
                "at_sec": m.at_sec,
                "from_sec": m.from_sec,
                "file_sec": m.file_sec,
                "length_sec": m.length_sec,
                "volume": m.volume,
                "fade_in": m.fade_in,
                "fade_out": m.fade_out,
                "tail_sec": m.tail_sec,
            }
            for m in film.music
        ],
        "parts": [
            {"no": p.no, "name": p.name, "summary": p.summary, "question": p.question}
            for p in film.parts
        ],
        "cuts": [_cut_to_dict(c) for c in film.cuts],
    }


def film_from_dict(d: dict[str, Any]) -> Film:
    if d.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"unsupported film.json schema_version {d.get('schema_version')!r}")
    return Film(
        title=d["title"],
        parts=tuple(
            Part(PartNo(p["no"]), p["name"], p["summary"], p["question"]) for p in d["parts"]
        ),
        cuts=tuple(_cut_from_dict(c) for c in d["cuts"]),
        settings=_settings(d["settings"]),
        approvals=frozenset(Gate(g) for g in d["approvals"]),
        style=None if d["style"] is None else Style(d["style"]["look"], d["style"]["avoid"]),
        music=tuple(_music_from_dict(m) for m in d.get("music", [])),
        storyboard_source=d.get("storyboard_source"),
    )


def _settings(d: dict[str, Any]) -> Settings:
    s = Settings(**{k: v for k, v in d.items() if k != "credit_lines"})
    return dataclasses.replace(s, credit_lines=tuple(d.get("credit_lines", ())))


def _cut_to_dict(c: Cut) -> dict[str, Any]:
    return {
        "id": c.id,
        "part": c.part,
        "planned_sec": c.planned_sec,
        "mode": c.mode.value,
        "narration": c.narration,
        "on_screen_text": c.on_screen_text,
        "name_tag": c.name_tag,
        "figure": _figure_to_dict(c.figure),
        "group": c.group,
        "source": c.source,
        "voiced": None
        if c.voiced is None
        else {
            "text_hash": c.voiced.text_hash,
            "audio": c.voiced.audio,
            "audio_sec": c.voiced.audio_sec,
            "voice": c.voiced.voice,
        },
        "transition": None
        if c.transition is None
        else {"kind": c.transition.kind.value, "sec": c.transition.sec},
        "clips": [_clip_to_dict(k) for k in c.clips],
        "tag_at": c.tag_at,
        "tag_until": c.tag_until,
        "text_style": c.text_style,
    }


def _cut_from_dict(d: dict[str, Any]) -> Cut:
    v = d["voiced"]
    return Cut(
        id=CutId(d["id"]),
        part=PartNo(d["part"]),
        planned_sec=d["planned_sec"],
        mode=Mode(d["mode"]),
        narration=d["narration"],
        on_screen_text=d["on_screen_text"],
        name_tag=d["name_tag"],
        figure=_figure_from_dict(d["figure"]),
        group=d["group"],
        source=d["source"],
        clips=tuple(_clip_from_dict(k) for k in d["clips"]),
        voiced=None
        if v is None
        else Narration(v["text_hash"], v["audio"], v["audio_sec"], v.get("voice", "")),
        transition=None
        if (t := d.get("transition")) is None
        else Transition(TransitionKind(t["kind"]), t["sec"]),
        tag_at=d.get("tag_at"),
        tag_until=d.get("tag_until"),
        text_style=d.get("text_style", ""),
    )


def _figure_to_dict(f: Figure | None) -> dict[str, Any] | None:
    match f:
        case None:
            return None
        case Overlay():
            return {"type": "overlay", "text": f.text, "note": f.note}
        case BarChart():
            return {
                "type": "bar_chart",
                "unit": f.unit,
                "note": f.note,
                "bars": [
                    {"label": b.label, "value": b.value, "display": b.display} for b in f.bars
                ],
            }


def _figure_from_dict(d: dict[str, Any] | None) -> Figure | None:
    if d is None:
        return None
    if d["type"] == "overlay":
        return Overlay(d["text"], d["note"])
    if d["type"] == "bar_chart":
        bars = tuple(Bar(b["label"], b["value"], b["display"]) for b in d["bars"])
        return BarChart(d["unit"], bars, d["note"])
    raise ValueError(f"unknown figure type {d['type']!r}")


def _clip_to_dict(k: Clip) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": k.id,
        "planned_sec": k.planned_sec,
        "visual_ja": k.visual_ja,
        "visual_en": k.visual_en,
    }
    if isinstance(k, FigureClip):
        return {"kind": "figure", **base}
    if isinstance(k, FootageClip):
        f = k.footage
        return {
            "kind": "footage",
            **base,
            "footage": None
            if f is None
            else {
                "path": f.path,
                "source_url": f.source_url,
                "licence": f.licence,
                "credit": f.credit,
            },
        }
    return {
        "kind": "ai",
        **base,
        "image_prompt": k.image_prompt,
        "motion_prompt": k.motion_prompt,
        "keyframe": None if k.keyframe is None else {"path": k.keyframe.path},
        "takes": [
            {
                "id": t.id,
                "path": t.path,
                "prompt": t.prompt,
                "model": t.model,
                "resolution": t.resolution,
                "duration_s": t.duration_s,
                "cost_usd": t.cost_usd,
                "created_at": t.created_at,
                "origin": _origin_to_dict(t.origin),
            }
            for t in k.takes
        ],
        "chosen": k.chosen,
        "shown": k.shown.value,
    }


def _clip_from_dict(d: dict[str, Any]) -> Clip:
    args = (ClipId(d["id"]), d["planned_sec"], d["visual_ja"], d["visual_en"])
    if d["kind"] == "figure":
        return FigureClip(*args)
    if d["kind"] == "footage":
        f = d["footage"]
        return FootageClip(
            *args,
            footage=None
            if f is None
            else Footage(f["path"], f["source_url"], f["licence"], f["credit"]),
        )
    kf = d["keyframe"]
    return AiClip(
        *args,
        image_prompt=d["image_prompt"],
        motion_prompt=d["motion_prompt"],
        keyframe=None if kf is None else Keyframe(kf["path"]),
        takes=tuple(
            Take(
                TakeId(t["id"]),
                t["path"],
                t["prompt"],
                t["model"],
                t["resolution"],
                t["duration_s"],
                t["cost_usd"],
                t["created_at"],
                _origin_from_dict(t.get("origin")),
            )
            for t in d["takes"]
        ),
        chosen=None if d["chosen"] is None else TakeId(d["chosen"]),
        shown=Shown(d.get("shown", Shown.VIDEO.value)),
    )


def _origin_to_dict(o: TakeOrigin) -> dict[str, Any]:
    match o:
        case Generated(start_sec=None):
            return {"type": "generated"}
        case Generated(start_sec=start):
            return {"type": "generated", "start_sec": start}
        case Imported():
            return {
                "type": "imported",
                "source": o.source,
                "use": o.use.value,
                "start_sec": o.start_sec,
                "rate": o.rate,
            }


def _origin_from_dict(d: dict[str, Any] | None) -> TakeOrigin:
    """Takes saved before origins were recorded were all made by filmkit."""
    if d is None:
        return Generated()
    if d["type"] == "generated":
        return Generated(d.get("start_sec"))
    if d["type"] == "imported":
        return Imported(d["source"], TakeUse(d["use"]), d["start_sec"], d.get("rate", 1.0))
    raise ValueError(f"unknown take origin {d['type']!r}")


def _music_from_dict(m: dict[str, Any]) -> MusicCue:
    return MusicCue(
        path=m["path"],
        use=MusicUse(m["use"]),
        source=m["source"],
        at_sec=m["at_sec"],
        from_sec=m["from_sec"],
        file_sec=m["file_sec"],
        length_sec=m["length_sec"],
        volume=m["volume"],
        fade_in=m["fade_in"],
        fade_out=m["fade_out"],
        tail_sec=m.get("tail_sec", 0.0),
    )
