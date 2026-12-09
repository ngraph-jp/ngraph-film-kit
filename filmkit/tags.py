"""Name tags against the pictures under them.

A name tag says what the viewer is looking at ("気比神宮　敦賀市"). When shots are swapped
during review, the tag can end up over a different place or thing. This lists each tag with the
shots it sits on and flags a tag whose name appears in none of their descriptions or sources.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from filmkit.model import AiClip, Clip, Film, FootageClip


@dataclass(frozen=True)
class TagRow:
    cut: str
    tag: str
    name: str
    shots: tuple[tuple[str, str], ...]  # (clip id, what it shows / where it came from)
    matches: bool


def tag_name(tag: str) -> str:
    """The thing a tag names: its first part, before any space or bracket (the town, a note)."""
    return re.split(r"[\s　（(／/]", tag.strip(), maxsplit=1)[0]


def _describes(clip: Clip) -> str:
    parts = [clip.visual_ja, clip.visual_en]
    if isinstance(clip, AiClip) and clip.image_prompt:
        parts.append(clip.image_prompt)
    if isinstance(clip, FootageClip) and clip.footage is not None:
        parts += [clip.footage.source_url, clip.footage.credit, clip.footage.path]
    return " ".join(p for p in parts if p)


def tag_rows(film: Film) -> list[TagRow]:
    rows: list[TagRow] = []
    for cut in film.cuts:
        if not cut.name_tag.strip():
            continue
        name = tag_name(cut.name_tag)
        shots = tuple((k.id, _describes(k)) for k in cut.clips)
        matches = any(name.lower() in d.lower() for _, d in shots)
        rows.append(TagRow(cut.id, cut.name_tag, name, shots, matches))
    return rows
