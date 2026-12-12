"""Find pictures that look alike, by shape and colour.

Two uses:
- the same picture twice: two clips in different cuts whose footage looks the same (a file
  exchanged for another can turn out to be the same shot under another name);
- a key frame too close to its reference: a frame from someone else's video, or their photo,
  passed through the image model almost unchanged. References may guide a new picture; they are
  not shown in the film as-is.

Each picture is shrunk to 48×27; its likeness to another is half the correlation of the grey
images and half the overlap of their colour histograms (1.0: the same picture).
"""

from __future__ import annotations

import math
import operator
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from filmkit.model import AiClip, Film, FootageClip, Shown
from filmkit.references import main_reference

W, H = 48, 27
SAMPLES = (0.15, 0.35, 0.55, 0.75, 0.95)  # points in a video, as a share of its length
SAME_PICTURE = 0.76  # two clips at or above this look like the same picture
# Key frame against its main reference. Measured on 34 frames redrawn from references:
# a new picture from a reference 0.37–0.72, the same composition with people or things changed
# 0.45–0.97, and the reference itself (re-encoded or resized) about 1.0.
COPY = 0.98
SAME_COMPOSITION = 0.85
VIDEO_SUFFIXES = frozenset({".mp4", ".mov", ".webm", ".m4v"})

Grab = Callable[[Path, float | None], bytes]  # file, time (None: an image) -> W*H RGB bytes
Probe = Callable[[Path], float]  # video file -> seconds


@dataclass(frozen=True)
class Signature:
    grey: tuple[float, ...]
    hist: tuple[float, ...]


@dataclass(frozen=True)
class Picture:
    cut: str
    clip: str
    path: str
    frames: tuple[Signature, ...]


@dataclass(frozen=True)
class Pair:
    score: float
    a: Picture
    b: Picture


@dataclass(frozen=True)
class Closeness:
    clip: str
    keyframe: str
    reference: str
    score: float


def signature(rgb: bytes) -> Signature:
    px = [(rgb[i], rgb[i + 1], rgb[i + 2]) for i in range(0, W * H * 3, 3)]
    grey = [0.299 * r + 0.587 * g + 0.114 * b for r, g, b in px]
    mean = sum(grey) / len(grey)
    sd = math.sqrt(sum((v - mean) ** 2 for v in grey) / len(grey))
    hist = [0] * 48
    for r, g, b in px:
        hist[r // 16] += 1
        hist[16 + g // 16] += 1
        hist[32 + b // 16] += 1
    total = sum(hist)
    return Signature(tuple((v - mean) / (sd + 1e-6) for v in grey), tuple(h / total for h in hist))


def likeness(a: Signature, b: Signature) -> float:
    corr = sum(map(operator.mul, a.grey, b.grey)) / len(a.grey)
    overlap = sum(map(min, a.hist, b.hist))
    return 0.5 * corr + 0.5 * overlap


def best_likeness(a: Sequence[Signature], b: Sequence[Signature]) -> float:
    return max(likeness(x, y) for x in a for y in b)


def grab_ffmpeg(path: Path, at: float | None) -> bytes:  # pragma: no cover - runs ffmpeg
    seek = [] if at is None else ["-ss", f"{at:.3f}"]
    out = subprocess.run(
        ["ffmpeg", "-v", "error", *seek, "-i", str(path), "-frames:v", "1",
         "-vf", f"scale={W}:{H},format=rgb24", "-f", "rawvideo", "-"],
        capture_output=True,
        check=True,
    )  # fmt: skip
    return out.stdout[: W * H * 3]


def frames_of(path: Path, grab: Grab, probe: Probe) -> tuple[Signature, ...]:
    if path.suffix.lower() not in VIDEO_SUFFIXES:
        return (signature(grab(path, None)),)
    sec = probe(path)
    return tuple(signature(grab(path, q * sec)) for q in SAMPLES)


def pictures(film: Film, workspace: Path, grab: Grab, probe: Probe) -> list[Picture]:
    """What each clip shows in the film: its take in use, its key frame if it stays a still,
    or its licensed footage. Clips with nothing to show yet are left out."""
    out: list[Picture] = []
    for cut in film.cuts:
        for clip in cut.clips:
            path = _shown_file(clip)
            if path is None or not (workspace / path).is_file():
                continue
            out.append(Picture(cut.id, clip.id, path, frames_of(workspace / path, grab, probe)))
    return out


def _shown_file(clip: object) -> str | None:
    if isinstance(clip, FootageClip):
        return clip.footage.path if clip.footage else None
    if not isinstance(clip, AiClip):
        return None
    if clip.shown is Shown.VIDEO:
        take = next((t for t in clip.takes if t.id == clip.chosen), None)
        if take is not None:
            return take.path
    return clip.keyframe.path if clip.keyframe else None


def same_pictures(items: Sequence[Picture], limit: float = SAME_PICTURE) -> list[Pair]:
    """Pairs in different cuts, from different files, that look like the same picture."""
    pairs: list[Pair] = []
    for i, a in enumerate(items):
        for b in items[i + 1 :]:
            if a.cut == b.cut or a.path == b.path:
                continue
            score = best_likeness(a.frames, b.frames)
            if score >= limit:
                pairs.append(Pair(round(score, 3), a, b))
    return sorted(pairs, key=lambda p: -p.score)


def keyframes_near_references(
    film: Film, workspace: Path, references: Path, grab: Grab
) -> list[Closeness]:
    """Key frames at or above SAME_COMPOSITION against their clip's main reference."""
    out: list[Closeness] = []
    for clip in film.ai_clips():
        ref = main_reference(references, clip.id)
        if clip.keyframe is None or ref is None or not (workspace / clip.keyframe.path).is_file():
            continue
        score = likeness(
            signature(grab(workspace / clip.keyframe.path, None)), signature(grab(ref, None))
        )
        if score >= SAME_COMPOSITION:
            out.append(Closeness(clip.id, clip.keyframe.path, ref.name, round(score, 3)))
    return sorted(out, key=lambda c: -c.score)
