"""Video clips: each AI clip's key frame turned into a short video take, with a handle at each end.

A take runs HANDLE_SEC longer than the clip at the start and at the end, so a cut can later be
lengthened or its in and out points moved without making the clip again. The animatic skips the
start handle (head_trim).
"""

from __future__ import annotations

import dataclasses
import re
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from filmkit.costs import log_cost, video_cost
from filmkit.model import AiClip, Clip, ClipId, Film, Shown, Take, TakeId
from filmkit.prompts import compose_motion_prompt

HANDLE_SEC = 1
MIN_SEC, MAX_SEC = 3, 15  # Gemini Omni image-to-video, whole seconds

VideoGen = Callable[[str, str, Path, int, str], bytes]
"""(prompt, model, key frame, seconds, resolution) -> MP4 bytes."""


class NoKeyframe(ValueError):
    pass


def take_seconds(clip_seconds: int) -> int:
    return max(MIN_SEC, min(MAX_SEC, clip_seconds + 2 * HANDLE_SEC))


def head_trim(take_seconds: float, slot_seconds: float) -> float:
    return min(HANDLE_SEC, max(0.0, (take_seconds - slot_seconds) / 2))


def estimate_clips(
    film: Film, clip_ids: tuple[ClipId, ...], resolution: str
) -> tuple[int, int, float]:
    clips = {k.id: k for k in film.ai_clips()}
    seconds = sum(take_seconds(clips[i].planned_sec) for i in clip_ids)
    return len(clip_ids), seconds, video_cost(film.settings.video_model, resolution, seconds)


def set_shown(film: Film, clip_ids: tuple[ClipId, ...], shown: Shown) -> Film:
    known = {k.id for k in film.ai_clips()}
    bad = [i for i in clip_ids if i not in known]
    if bad:
        raise ValueError(f"not an AI clip: {', '.join(bad)}")

    def update(k: Clip) -> Clip:
        return (
            dataclasses.replace(k, shown=shown) if isinstance(k, AiClip) and k.id in clip_ids else k
        )

    cuts = tuple(dataclasses.replace(c, clips=tuple(update(k) for k in c.clips)) for c in film.cuts)
    return dataclasses.replace(film, cuts=cuts)


def make_clips(
    workspace: Path,
    film: Film,
    clip_ids: tuple[ClipId, ...],
    generate: VideoGen,
    resolution: str,
    workers: int = 3,
    on_take: Callable[[Film], None] | None = None,
) -> tuple[Film, dict[ClipId, str]]:
    """Makes one new take per clip from its key frame; earlier takes stay.

    A clip's first take becomes the one used; later ones wait for `choose`. Each call that returns
    a video is logged in costs.jsonl as it lands, and the film with that take added is handed to
    on_take (the CLI saves it), so a batch cut short keeps every take that finished. A failed clip
    doesn't stop the others.
    """
    clips = {k.id: k for k in film.ai_clips()}
    missing = [i for i in clip_ids if clips[i].keyframe is None]
    if missing:
        raise NoKeyframe(f"no key frame yet: {', '.join(missing)}")
    if film.style is None:
        raise NoKeyframe("set the film's style first (film-style)")
    style = film.style
    model = film.settings.video_model
    lock = threading.Lock()
    current = [film]

    def attempt(clip_id: ClipId) -> Take | str:
        clip = clips[clip_id]
        assert clip.keyframe is not None
        seconds = take_seconds(clip.planned_sec)
        prompt = compose_motion_prompt(style, clip)
        try:
            data = generate(prompt, model, workspace / clip.keyframe.path, seconds, resolution)
        except Exception as e:
            return str(e)
        rel = _next_take_path(workspace, clip_id)
        (workspace / rel).parent.mkdir(parents=True, exist_ok=True)
        (workspace / rel).write_bytes(data)
        usd = video_cost(model, resolution, seconds)
        log_cost(workspace, "clips", model, clip_id, seconds, "seconds", usd)
        created = datetime.now().astimezone().isoformat(timespec="seconds")
        take = Take(TakeId(Path(rel).stem), rel, prompt, model, resolution, seconds, usd, created)
        with lock:
            current[0] = add_take(current[0], clip_id, take)
            if on_take is not None:
                on_take(current[0])
        return take

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        results = dict(zip(clip_ids, pool.map(attempt, clip_ids), strict=True))

    failed = {i: r for i, r in results.items() if isinstance(r, str)}
    return current[0], failed


def add_take(film: Film, clip_id: ClipId, take: Take) -> Film:
    def update(clip: AiClip) -> AiClip:
        if clip.id != clip_id:
            return clip
        return dataclasses.replace(clip, takes=(*clip.takes, take), chosen=clip.chosen or take.id)

    return _map_ai(film, update)


def choose_take(film: Film, clip_id: str, take_id: str) -> Film:
    clip = next((k for k in film.ai_clips() if k.id == clip_id), None)
    if clip is None:
        raise ValueError(f"not an AI clip: {clip_id}")
    if all(t.id != take_id for t in clip.takes):
        raise ValueError(f"{clip_id} has no {take_id}")
    return _map_ai(
        film,
        lambda k: dataclasses.replace(k, chosen=TakeId(take_id)) if k.id == clip_id else k,
    )


def _next_take_path(workspace: Path, clip_id: str) -> str:
    folder = workspace / "clips" / clip_id
    names = [p.name for p in folder.iterdir()] if folder.exists() else []
    taken = [int(m.group(1)) for n in names if (m := re.fullmatch(r"take-(\d+)\.mp4", n))]
    return f"clips/{clip_id}/take-{max(taken, default=0) + 1:03d}.mp4"


def _map_ai(film: Film, update: Callable[[AiClip], AiClip]) -> Film:
    cuts = tuple(
        dataclasses.replace(
            c, clips=tuple(update(k) if isinstance(k, AiClip) else k for k in c.clips)
        )
        for c in film.cuts
    )
    return dataclasses.replace(film, cuts=cuts)
