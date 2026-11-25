"""Licensed real footage: where each file goes and what the end credits must say."""

from __future__ import annotations

import dataclasses
from pathlib import Path

from filmkit.model import ClipId, Film, Footage, FootageClip

VIDEO_SUFFIXES = {".mp4", ".mov", ".webm", ".m4v"}
FOOTAGE_DIR = "footage"


def is_video(path: str) -> bool:
    return Path(path).suffix.lower() in VIDEO_SUFFIXES


def footage_path(clip_id: ClipId, source: Path) -> str:
    return f"{FOOTAGE_DIR}/{clip_id}{source.suffix.lower()}"


def footage_clips(film: Film) -> tuple[FootageClip, ...]:
    return tuple(k for c in film.cuts for k in c.clips if isinstance(k, FootageClip))


def credits(film: Film) -> tuple[str, ...]:
    lines = [
        f"{k.footage.credit} / {k.footage.licence}"
        for k in footage_clips(film)
        if k.footage is not None and k.footage.credit
    ]
    return tuple(dict.fromkeys(lines))


def attach_footage(film: Film, clip_id: ClipId, footage: Footage) -> Film:
    if clip_id not in {k.id for k in footage_clips(film)}:
        raise ValueError(
            f"{clip_id} is not a real-footage clip (its visual must start with 【実写】)"
        )
    cuts = tuple(
        dataclasses.replace(
            c,
            clips=tuple(
                dataclasses.replace(k, footage=footage)
                if isinstance(k, FootageClip) and k.id == clip_id
                else k
                for k in c.clips
            ),
        )
        for c in film.cuts
    )
    return dataclasses.replace(film, cuts=cuts)
