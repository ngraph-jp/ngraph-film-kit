"""Key frames: one still per AI clip, made from the film's style plus the clip's image prompt."""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from filmkit.costs import image_cost, log_cost
from filmkit.model import AiClip, ClipId, Film, Keyframe, Style
from filmkit.prompts import compose_image_prompt
from filmkit.references import main_reference

IMAGE_SIZE = "2K"

ImageGen = Callable[[str, str, Path | None], bytes]
"""(prompt, model, reference image or None) -> image bytes (PNG or JPEG)."""

BASE_NOTE = (
    "Use the attached photo as the base image: keep its real place, layout, subjects and "
    "details. Change only the light and colour toward the look above, and what this prompt adds. "
    "Leave out any on-screen text and captions."
)


class NoStyle(RuntimeError):
    pass


def select_clips(
    film: Film, ids: Iterable[str] = (), part: int | None = None, missing: bool = False
) -> tuple[ClipId, ...]:
    ai = film.ai_clips()
    wanted = list(ids)
    if wanted:
        known = {k.id for k in ai}
        bad = [i for i in wanted if ClipId(i) not in known]
        if bad:
            raise ValueError(f"not an AI clip: {', '.join(bad)}")
        has_keyframe = {k.id for k in ai if k.keyframe is not None}
        return tuple(ClipId(i) for i in wanted if not (missing and ClipId(i) in has_keyframe))
    part_of = {k.id: c.part for c in film.cuts for k in c.clips}
    return tuple(
        k.id
        for k in ai
        if (part is None or part_of[k.id] == part) and (not missing or k.keyframe is None)
    )


def estimate_keyframes(film: Film, clip_ids: tuple[ClipId, ...]) -> tuple[int, float]:
    per_image = image_cost(film.settings.image_model, IMAGE_SIZE)
    return len(clip_ids), round(per_image * len(clip_ids), 4)


def make_keyframes(
    workspace: Path,
    film: Film,
    clip_ids: tuple[ClipId, ...],
    generate: ImageGen,
    workers: int = 3,
    references: Path | None = None,
) -> tuple[Film, dict[ClipId, str]]:
    """Makes a new key frame for each clip and uses it; earlier key frames stay on disk.

    A clip's main reference image, if its folder under `references` has one, is sent as the base.
    A failed clip doesn't stop the others: it is returned with its error message.
    """
    style = _require_style(film)
    model = film.settings.image_model
    clips = {k.id: k for k in film.ai_clips()}
    refs = {i: main_reference(references, i) if references else None for i in clip_ids}
    prompts = {
        i: compose_image_prompt(style, clips[i]) + (f" {BASE_NOTE}" if refs[i] else "")
        for i in clip_ids
    }

    def attempt(clip_id: ClipId) -> bytes | Exception:
        try:
            return generate(prompts[clip_id], model, refs[clip_id])
        except Exception as e:
            return e

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        results = dict(zip(clip_ids, pool.map(attempt, clip_ids), strict=True))

    new: dict[ClipId, Keyframe] = {}
    failed: dict[ClipId, str] = {}
    for clip_id, data in results.items():
        if isinstance(data, Exception):
            failed[clip_id] = str(data)
            continue
        rel = next_keyframe_path(workspace, clip_id, _extension(data))
        (workspace / rel).parent.mkdir(parents=True, exist_ok=True)
        (workspace / rel).write_bytes(data)
        log_cost(workspace, "keyframes", model, clip_id, 1, "images", image_cost(model, IMAGE_SIZE))
        new[clip_id] = Keyframe(rel)
    return _with_keyframes(film, new), failed


def next_keyframe_path(workspace: Path, clip_id: str, ext: str) -> str:
    folder = workspace / "clips" / clip_id
    names: list[str] = [p.name for p in folder.iterdir()] if folder.exists() else []
    taken = [int(m.group(1)) for n in names if (m := re.fullmatch(r"keyframe-(\d+)\.\w+", n))]
    return f"clips/{clip_id}/keyframe-{max(taken, default=0) + 1:03d}.{ext}"


def _require_style(film: Film) -> Style:
    if film.style is None:
        raise NoStyle("set the film's style first (film-style)")
    return film.style


def _extension(data: bytes) -> str:
    return "jpg" if data[:3] == b"\xff\xd8\xff" else "png"


def _with_keyframes(film: Film, new: dict[ClipId, Keyframe]) -> Film:
    def update(clip: AiClip) -> AiClip:
        return dataclasses.replace(clip, keyframe=new[clip.id]) if clip.id in new else clip

    cuts = tuple(
        dataclasses.replace(
            c, clips=tuple(update(k) if isinstance(k, AiClip) else k for k in c.clips)
        )
        for c in film.cuts
    )
    return dataclasses.replace(film, cuts=cuts)
