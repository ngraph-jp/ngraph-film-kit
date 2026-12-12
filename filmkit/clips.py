"""Video clips: each AI clip's key frame turned into a short video take, with a handle at each end.

A take runs HANDLE_SEC longer than the clip at the start and at the end, so a cut can later be
lengthened or its in and out points moved without making the clip again. The animatic skips the
start handle (head_trim).
"""

from __future__ import annotations

import dataclasses
import math
import re
import shutil
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from filmkit.costs import log_cost, video_cost
from filmkit.model import (
    AiClip,
    Clip,
    ClipId,
    Film,
    Generated,
    Imported,
    Shown,
    Take,
    TakeId,
    TakeOrigin,
    TakeUse,
)
from filmkit.prompts import compose_motion_prompt

HANDLE_SEC = 1
MIN_RATE, MAX_RATE = 0.1, 10.0  # what Hyperframes plays (data-playback-rate)
MIN_SEC, MAX_SEC = 3, 15  # Gemini Omni image-to-video, whole seconds

VideoGen = Callable[[str, str, Path, int, str], bytes]
"""(prompt, model, key frame, seconds, resolution) -> MP4 bytes."""


class NoKeyframe(ValueError):
    pass


def take_seconds(clip_seconds: float) -> int:
    """Whole seconds to ask the model for: the clip plus its handles, rounded up."""
    return max(MIN_SEC, min(MAX_SEC, math.ceil(round(clip_seconds + 2 * HANDLE_SEC, 1))))


def head_trim(take_seconds: float, slot_seconds: float) -> float:
    return min(HANDLE_SEC, max(0.0, (take_seconds - slot_seconds) / 2))


def media_start(take: Take, slot_seconds: float) -> float:
    """Where in the take's file the slot starts playing."""
    match take.origin:
        case Generated():
            start = take.origin.start_sec
            return head_trim(take.duration_s, slot_seconds) if start is None else start
        case Imported():
            return take.origin.start_sec


def playback_rate(take: Take) -> float:
    return take.origin.rate if isinstance(take.origin, Imported) else 1.0


def seconds_left(take: Take, slot_seconds: float) -> float:
    """How long the take can play from its start, at its playback rate."""
    return round((take.duration_s - media_start(take, slot_seconds)) / playback_rate(take), 3)


def _check_timing(start_sec: float, rate: float, duration_s: float) -> None:
    if not 0 <= start_sec < duration_s:
        raise ValueError(f"start {start_sec:g}s is outside the {duration_s:g}s video")
    if not MIN_RATE <= rate <= MAX_RATE:
        raise ValueError(f"rate {rate:g} is outside {MIN_RATE:g}–{MAX_RATE:g}")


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


def import_take(
    workspace: Path,
    film: Film,
    clip_id: ClipId,
    file: Path,
    *,
    source: str,
    use: TakeUse,
    start_sec: float,
    duration_s: float,
    resolution: str,
    rate: float = 1.0,
    model: str = "",
    prompt: str = "",
    cost_usd: float = 0.0,
    choose: bool = False,
) -> tuple[Film, Take]:
    """Adds a video made elsewhere as a new take, keeping how it was made.

    Copies the file to clips/<id>/take-NNN.mp4 and logs its cost (step clip-import) so the running
    total stays true. It becomes the take used only if the clip has none yet, or if choose is set.
    """
    clip = next((k for k in film.ai_clips() if k.id == clip_id), None)
    if clip is None:
        raise ValueError(f"not an AI clip: {clip_id}")
    if not file.is_file():
        raise ValueError(f"no such file: {file}")
    _check_timing(start_sec, rate, duration_s)
    rel = _next_take_path(workspace, clip_id)
    (workspace / rel).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(file, workspace / rel)
    if cost_usd > 0:
        log_cost(workspace, "clip-import", model, clip_id, duration_s, "seconds", cost_usd)
    created = datetime.now().astimezone().isoformat(timespec="seconds")
    take = Take(
        TakeId(Path(rel).stem),
        rel,
        prompt,
        model,
        resolution,
        duration_s,
        cost_usd,
        created,
        origin=Imported(source, use, start_sec, rate),
    )
    film = add_take(film, clip_id, take)
    return (choose_take(film, clip_id, take.id) if choose else film), take


def set_take_start(
    film: Film, clip_id: ClipId, take_id: TakeId, start_sec: float, rate: float | None = None
) -> Film:
    """Moves where a take starts, and for an imported take optionally its playback rate."""
    clip = next((k for k in film.ai_clips() if k.id == clip_id), None)
    take = None if clip is None else next((t for t in clip.takes if t.id == take_id), None)
    if take is None:
        raise ValueError(f"{clip_id} has no {take_id}")
    origin: TakeOrigin
    if isinstance(take.origin, Imported):
        new_rate = take.origin.rate if rate is None else rate
        _check_timing(start_sec, new_rate, take.duration_s)
        origin = dataclasses.replace(take.origin, start_sec=start_sec, rate=new_rate)
    else:
        if rate not in (None, 1.0):
            raise ValueError(f"{clip_id} {take_id} was made by filmkit; it plays at its own speed")
        _check_timing(start_sec, 1.0, take.duration_s)
        origin = Generated(start_sec)
    moved = dataclasses.replace(take, origin=origin)

    def update(k: AiClip) -> AiClip:
        if k.id != clip_id:
            return k
        return dataclasses.replace(k, takes=tuple(moved if t.id == take_id else t for t in k.takes))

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


# Softens an AI shot so it sits with filmed footage: a little blur, less saturation and contrast,
# lifted blacks, a soft bloom on the highlights, fine grain and a light vignette. Generated
# footage is cleaner and crisper than any camera, and that is what gives it away.
GRADE_FILTER = (
    "[0:v]gblur=sigma=0.7,eq=saturation=0.82:contrast=0.93:brightness=-0.01:gamma=0.97,"
    "curves=all='0/0.035 0.5/0.47 1/0.94',colorbalance=bs=0.04:bm=0.02:rh=0.03:gh=0.01,"
    "split[a][b];[b]curves=all='0/0 0.7/0 1/1',gblur=sigma=14[g];"
    "[a][g]blend=all_mode=screen:all_opacity=0.35,noise=alls=7:allf=t,vignette=angle=PI/4.5,"
    "format=yuv420p"
)


def grade_take(workspace: Path, film: Film, clip_id: ClipId) -> tuple[Film, Take]:
    """Writes a softened copy of the clip's chosen take as a new take and uses it.

    The original take stays, so going back is `choose <clip> <old take>`.
    """
    clip = next((k for k in film.ai_clips() if k.id == clip_id), None)
    if clip is None:
        raise ValueError(f"not an AI clip: {clip_id}")
    take = next((t for t in clip.takes if t.id == clip.chosen), None)
    if take is None:
        raise ValueError(f"{clip_id} has no take chosen")
    rel = _next_take_path(workspace, clip_id)
    _run_grade(workspace / take.path, workspace / rel)
    graded = dataclasses.replace(
        take,
        id=TakeId(Path(rel).stem),
        path=rel,
        prompt=f"{take.prompt}\n[graded from {take.id}: softened to sit with filmed footage]",
        cost_usd=0.0,
        created_at=datetime.now().astimezone().isoformat(timespec="seconds"),
    )

    def update(k: AiClip) -> AiClip:
        if k.id != clip_id:
            return k
        return dataclasses.replace(k, takes=(*k.takes, graded), chosen=graded.id)

    return _map_ai(film, update), graded


def _run_grade(src: Path, out: Path) -> None:  # pragma: no cover - runs ffmpeg
    import subprocess

    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-an", "-filter_complex", GRADE_FILTER,
         "-c:v", "libx264", "-crf", "14", str(out)],
        check=True,
    )  # fmt: skip


def take_in_use(clip: AiClip) -> Take | None:
    """The take the film shows for this clip; None when it shows the key frame (a still)."""
    if clip.shown is Shown.STILL:
        return None
    return next((t for t in clip.takes if t.id == clip.chosen), None)
