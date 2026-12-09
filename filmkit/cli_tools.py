"""Commands that check and tune a film before it goes out: beats, lookalike, verify-render."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from pathlib import Path

from filmkit.beats import (
    beats_path,
    fit,
    in_film,
    load_beats,
    measure_beats,
    save_beats,
    snap,
    write_lengths,
)
from filmkit.lookalike import (
    COPY,
    grab_ffmpeg,
    keyframes_near_references,
    pictures,
    same_pictures,
)
from filmkit.model import CutId, Film
from filmkit.render_check import check_render, probe_render
from filmkit.store import FILM_FILE, load_film, save_film
from filmkit.timeline import film_length

Import = Callable[[Path, Path | None], int]


def _film(workspace: Path) -> Film | None:
    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
    return film


def _seconds(path: Path) -> float:  # pragma: no cover - runs ffprobe
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(out.stdout.strip())


def beats_measure(workspace: Path) -> int:  # pragma: no cover - needs librosa
    film = _film(workspace)
    if film is None:
        return 1
    if not film.music:
        print("No music yet. Add a track with `music add` first.")
        return 1
    cue = film.music[0]
    try:
        beats = measure_beats(workspace / cue.path)
    except ImportError:
        print("Measuring beats needs librosa. Run filmkit with FILMKIT_EXTRA=beats.")
        return 1
    save_beats(beats_path(workspace, cue), beats)
    print(
        f"{cue.path}: {len(beats.beats)} beats, {len(beats.bars)} bars, rises at "
        + (", ".join(f"{r:g} s" for r in beats.rises) or "none")
    )
    return 0


def beats_snap(workspace: Path, keep: list[str], apply: bool, reimport: Import) -> int:
    film = _film(workspace)
    if film is None:
        return 1
    if not film.music:
        print("No music yet. Add a track with `music add` first.")
        return 1
    path = beats_path(workspace, film.music[0])
    if not path.is_file():
        print("No beats measured yet. Run `beats` first.")
        return 1
    beats = in_film(load_beats(path), film.music[0], film_length(film))
    new, moves = snap(film, beats, frozenset(CutId(k) for k in keep))
    before, after = fit(film, beats), fit(new, beats)
    for m in moves:
        print(f"  {m.subject}: {m.old:g} s -> {m.new:g} s")
    for label, f in (("before", before), ("after", after)):
        print(
            f"{label}: {f.changes} picture changes, off the beat by {f.mean_sec:g} s on average, "
            f"{f.max_sec:g} s at most, {f.over_tenth} more than 0.1 s"
        )
    if not apply or not moves:
        print("Nothing written." if apply else "Run again with --apply to write these lengths.")
        return 0
    if film.storyboard_source is None:
        save_film(workspace, new)
        print(f"Wrote the lengths to {FILM_FILE}.")
        return 0
    source = workspace / film.storyboard_source
    raw = json.loads(source.read_text("utf-8"))
    source.write_text(
        json.dumps(write_lengths(raw, new), ensure_ascii=False, indent=2) + "\n", "utf-8"
    )
    print(f"Wrote the lengths to the storyboard ({film.storyboard_source}); re-importing.")
    return reimport(workspace, None)


def lookalike(workspace: Path, references: Path | None, limit: float) -> int:  # pragma: no cover
    film = _film(workspace)
    if film is None:
        return 1
    pairs = same_pictures(pictures(film, workspace, grab_ffmpeg, _seconds), limit)
    for p in pairs:
        print(f"  same picture {p.score:.2f}: {p.a.cut} {p.a.clip} and {p.b.cut} {p.b.clip}")
    print(f"same-picture pairs {len(pairs)} (at or above {limit:g})")
    near = keyframes_near_references(film, workspace, references, grab_ffmpeg) if references else []
    copies = [c for c in near if c.score >= COPY]
    for c in near:
        kind = "COPY of its reference" if c.score >= COPY else "same composition as its reference"
        print(f"  {c.clip} {c.score:.2f}: key frame {kind} ({c.reference})")
    print(
        f"key frames that copy their reference {len(copies)}, close to it {len(near) - len(copies)}"
    )
    return 1 if pairs or copies else 0


def verify_render(workspace: Path, video: Path, lead_in_sec: float) -> int:  # pragma: no cover
    film = _film(workspace)
    if film is None:
        return 1
    facts = probe_render(video)
    print(
        f"{video.name}: {facts.frames} frames at {facts.fps:g} fps ({facts.video_sec:g} s), "
        + ("no sound" if facts.audio_sec is None else f"sound {facts.audio_sec:g} s")
    )
    problems = check_render(film, facts, lead_in_sec)
    for p in problems:
        print(f"  NG {p}")
    print("render OK" if not problems else f"render NG {len(problems)}")
    return 1 if problems else 0
