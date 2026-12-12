"""Keep cuts on the music's beat.

`measure_beats` finds a track's beats, bar starts and rises (where it suddenly gets louder) and
`snap` moves cut and clip boundaries onto them, in steps of 0.1 s, without changing the film's
length: a cut starts on a bar (or a beat when no bar is near), a clip change inside a cut lands on
a beat, and every rise gets a change of picture.
"""

from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from filmkit.clips import seconds_left
from filmkit.model import AiClip, Clip, Cut, CutId, FigureClip, Film, MusicCue, Shown
from filmkit.timeline import cut_length, cut_starts

BAR_REACH_SEC = 0.9  # a cut moves to the nearest bar start this close, else to the nearest beat
RISE_REACH_SEC = 1.6  # a clip change this close to a rise may move onto it
RISE_HIT_SEC = 0.25  # a change this close to a rise already marks it
CUT_MIN_SEC = 2.0
RISE_DB = 4.0  # louder by this much (2 s against the 2 s before) counts as a rise
BEATS_PER_BAR = 4


@dataclass(frozen=True)
class Beats:
    """Times in seconds: in the music file, or in the film after `in_film`."""

    beats: tuple[float, ...]
    bars: tuple[float, ...]
    rises: tuple[float, ...]


@dataclass(frozen=True)
class Move:
    subject: str
    old: float
    new: float


@dataclass(frozen=True)
class Fit:
    """How far the film's picture changes sit from the nearest beat."""

    changes: int
    mean_sec: float
    max_sec: float
    over_tenth: int


def beats_path(workspace: Path, cue: MusicCue) -> Path:
    return workspace / Path(cue.path).with_suffix(".beats.json")


def save_beats(path: Path, beats: Beats) -> None:
    data = {"beats": beats.beats, "bars": beats.bars, "rises": beats.rises}
    path.write_text(json.dumps(data, indent=1) + "\n", "utf-8")


def load_beats(path: Path) -> Beats:
    d: dict[str, Any] = json.loads(path.read_text("utf-8"))
    return Beats(tuple(d["beats"]), tuple(d["bars"]), tuple(d["rises"]))


def measure_beats(path: Path) -> Beats:  # pragma: no cover - needs librosa and a real track
    """Needs librosa (the `beats` extra). Bars start on the strongest of the four beat phases."""
    import librosa  # type: ignore[import-not-found]
    import numpy as np  # type: ignore[import-not-found]

    y, sr = librosa.load(str(path), sr=22050, mono=True)  # type: ignore[reportUnknownMemberType]
    env = librosa.onset.onset_strength(y=y, sr=sr)  # type: ignore[reportUnknownMemberType]
    _, beat_times = librosa.beat.beat_track(  # type: ignore[reportUnknownMemberType]
        onset_envelope=env, sr=sr, units="time", tightness=200
    )
    strength = [
        float(env[min(len(env) - 1, librosa.time_to_frames(b, sr=sr))])  # type: ignore[reportUnknownMemberType]
        for b in beat_times  # type: ignore[reportUnknownVariableType]
    ]
    beats = [round(float(b), 3) for b in beat_times]  # type: ignore[reportUnknownVariableType]
    phase = max(range(BEATS_PER_BAR), key=lambda k: sum(strength[k::BEATS_PER_BAR]))
    rms = librosa.feature.rms(y=y)[0]  # type: ignore[reportUnknownMemberType]
    times = librosa.times_like(rms, sr=sr)  # type: ignore[reportUnknownMemberType]
    per_sec = [float(rms[(times >= i) & (times < i + 1)].mean()) for i in range(int(times[-1]))]  # type: ignore[reportUnknownMemberType]
    db = [20 * float(np.log10(v + 1e-6)) for v in per_sec]  # type: ignore[reportUnknownMemberType]
    return Beats(
        tuple(beats), tuple(beats[phase::BEATS_PER_BAR]), tuple(float(t) for t in rises(db))
    )


def rises(db_per_sec: list[float]) -> list[int]:
    """Seconds where the next 2 s are RISE_DB louder than the 2 s before: one per jump, at the
    second where the jump is biggest."""
    jump = {
        i: sum(db_per_sec[i : i + 2]) / 2 - sum(db_per_sec[i - 2 : i]) / 2
        for i in range(2, len(db_per_sec) - 1)
    }
    runs: list[list[int]] = []
    for i in sorted(s for s, j in jump.items() if j > RISE_DB):
        if runs and runs[-1][-1] == i - 1:
            runs[-1].append(i)
        else:
            runs.append([i])
    return [max(run, key=lambda s: jump[s]) for run in runs]


def in_film(beats: Beats, cue: MusicCue, film_sec: float) -> Beats:
    """Move file times onto the film's timeline, keeping those the cue actually plays."""
    shift = cue.at_sec - cue.from_sec
    end = film_sec if cue.length_sec is None else min(film_sec, cue.at_sec + cue.length_sec)

    def place(ts: tuple[float, ...]) -> tuple[float, ...]:
        return tuple(round(t + shift, 3) for t in ts if cue.at_sec <= t + shift <= end)

    return Beats(place(beats.beats), place(beats.bars), place(beats.rises))


def _tenths(sec: float) -> int:
    return round(sec * 10)


def _sec(tenths: int) -> float:
    return tenths // 10 if tenths % 10 == 0 else tenths / 10


def _clip_ok(clip: Clip, tenths: int) -> bool:
    """Within the storyboard rules, and never longer than the take in use can play."""
    if isinstance(clip, AiClip):
        take = next((k for k in clip.takes if k.id == clip.chosen), None)
        longer = take is not None and clip.shown is Shown.VIDEO and tenths > clip.planned_sec * 10
        if longer and take and tenths / 10 > seconds_left(take, tenths / 10) + 1e-9:
            return False
        return 20 <= tenths <= 150
    if isinstance(clip, FigureClip):
        return tenths >= 50
    return tenths >= 10


def _nearest(times: tuple[float, ...], t: float) -> float | None:
    return min(times, key=lambda b: abs(b - t)) if times else None


class _Lengths:
    """Cut and clip lengths in tenths, edited in place while snapping."""

    def __init__(self, film: Film, fixed: frozenset[CutId]) -> None:
        self.film = film
        self.cuts = [_tenths(c.planned_sec) for c in film.cuts]
        self.clips = [[_tenths(k.planned_sec) for k in c.clips] for c in film.cuts]
        # A cut stretched by its narration doesn't follow planned_sec, so it stays as it is.
        self.free = [
            c.id not in fixed and cut_length(c, film.settings) == float(c.planned_sec)
            for c in film.cuts
        ]

    def starts(self) -> list[int]:
        out: list[int] = []
        t = 0
        for n in self.cuts:
            out.append(t)
            t += n
        return out

    def inner(self) -> list[tuple[int, int, int]]:
        """(cut index, clip index, film time in tenths) of each clip change inside a cut."""
        out: list[tuple[int, int, int]] = []
        for i, start in enumerate(self.starts()):
            t = start
            for j in range(len(self.clips[i]) - 1):
                t += self.clips[i][j]
                out.append((i, j, t))
        return out

    def move_cut_start(self, i: int, d: int) -> bool:
        p, c = self.film.cuts[i - 1], self.film.cuts[i]
        if not (p.clips and c.clips):
            return False
        if self.cuts[i - 1] + d < CUT_MIN_SEC * 10 or self.cuts[i] - d < CUT_MIN_SEC * 10:
            return False
        if not _clip_ok(p.clips[-1], self.clips[i - 1][-1] + d):
            return False
        if not _clip_ok(c.clips[0], self.clips[i][0] - d):
            return False
        self.cuts[i - 1] += d
        self.cuts[i] -= d
        self.clips[i - 1][-1] += d
        self.clips[i][0] -= d
        return True

    def move_inner(self, i: int, j: int, d: int) -> bool:
        clips, n = self.film.cuts[i].clips, self.clips[i]
        if not (_clip_ok(clips[j], n[j] + d) and _clip_ok(clips[j + 1], n[j + 1] - d)):
            return False
        n[j] += d
        n[j + 1] -= d
        return True


def snap(
    film: Film, beats: Beats, fixed: frozenset[CutId] = frozenset()
) -> tuple[Film, list[Move]]:
    """Move picture changes onto the beat. `beats` are in film time (see `in_film`).

    Cuts in `fixed` (and cuts lengthened by their narration) keep their start, end and clips.
    """
    if not beats.beats:
        return film, []
    lengths = _Lengths(film, fixed)
    for i in range(1, len(film.cuts)):
        if not (lengths.free[i - 1] and lengths.free[i]):
            continue
        t = lengths.starts()[i] / 10
        bar = _nearest(beats.bars, t)
        beat = _nearest(beats.beats, t)
        targets = [b for b in (bar, beat) if b is not None]
        if bar is not None and abs(bar - t) > BAR_REACH_SEC:
            targets.remove(bar)
        for target in targets:
            d = _tenths(target - t)
            if d == 0 or lengths.move_cut_start(i, d):
                break
    for i, j, t in lengths.inner():
        if not lengths.free[i]:
            continue
        beat = _nearest(beats.beats, t / 10)
        if beat is not None:
            lengths.move_inner(i, j, _tenths(beat) - t)
    for rise in beats.rises:
        at = _nearest(beats.beats, rise)
        if at is None:
            continue
        changes = [s for s in lengths.starts()[1:]] + [t for _, _, t in lengths.inner()]
        if any(abs(t / 10 - at) <= RISE_HIT_SEC for t in changes):
            continue
        near = sorted(
            (abs(t / 10 - at), i, j, t)
            for i, j, t in lengths.inner()
            if lengths.free[i] and abs(t / 10 - at) <= RISE_REACH_SEC
        )
        for _, i, j, t in near:
            if lengths.move_inner(i, j, _tenths(at) - t):
                break
    return _apply(film, lengths)


def _apply(film: Film, lengths: _Lengths) -> tuple[Film, list[Move]]:
    moves: list[Move] = []
    cuts: list[Cut] = []
    for i, cut in enumerate(film.cuts):
        clips: list[Clip] = []
        for j, clip in enumerate(cut.clips):
            new = _sec(lengths.clips[i][j])
            if new != clip.planned_sec:
                moves.append(Move(clip.id, clip.planned_sec, new))
                clip = dataclasses.replace(clip, planned_sec=new)
            clips.append(clip)
        new = _sec(lengths.cuts[i])
        if new != cut.planned_sec:
            moves.append(Move(cut.id, cut.planned_sec, new))
        cuts.append(dataclasses.replace(cut, planned_sec=new, clips=tuple(clips)))
    return dataclasses.replace(film, cuts=tuple(cuts)), moves


def fit(film: Film, beats: Beats) -> Fit:
    """How far each picture change (cut starts and clip changes) is from its nearest beat."""
    if not beats.beats:
        return Fit(0, 0.0, 0.0, 0)
    times: list[float] = list(cut_starts(film)[1:])
    for cut, start in zip(film.cuts, cut_starts(film), strict=True):
        t = start
        for clip in cut.clips[:-1]:
            t += clip.planned_sec
            times.append(t)
    gaps = [abs(min(beats.beats, key=lambda b: abs(b - t)) - t) for t in times]
    if not gaps:
        return Fit(0, 0.0, 0.0, 0)
    return Fit(
        len(gaps),
        round(sum(gaps) / len(gaps), 3),
        round(max(gaps), 3),
        sum(g > 0.1 + 1e-9 for g in gaps),
    )


def write_lengths(storyboard: dict[str, Any], film: Film) -> dict[str, Any]:
    """The storyboard JSON with the film's cut and clip lengths (and cut starts) written in."""
    by_id = {c.id: c for c in film.cuts}
    clips = {k.id: k for c in film.cuts for k in c.clips}
    out = json.loads(json.dumps(storyboard))
    t = 0
    for raw in out["cuts"]:
        cut = by_id.get(raw["id"])
        if cut is not None:
            raw["sec"] = cut.planned_sec
        if "start" in raw:
            raw["start"] = _sec(t)
        t += _tenths(float(raw["sec"]))
        for k in raw["clips"]:
            clip = clips.get(k["id"])
            if clip is not None:
                k["sec"] = clip.planned_sec
    return out


def stretch_to(film: Film, target_sec: float) -> tuple[Film, list[Move]]:
    """Lengthen or shorten cuts a tenth at a time, round the film, until it lasts `target_sec`
    (the music's length, so the track plays whole instead of being cut). Each step changes a
    cut's last clip, within the storyboard rules and the takes' lengths; cuts stretched by their
    narration stay as they are.
    """
    lengths = _Lengths(film, frozenset())
    left = _tenths(target_sec) - sum(_tenths(cut_length(c, film.settings)) for c in film.cuts)
    step = 1 if left > 0 else -1
    moved = True
    while left and moved:
        moved = False
        for i, cut in enumerate(film.cuts):
            if not left:
                break
            if not (lengths.free[i] and cut.clips):
                continue
            if lengths.cuts[i] + step < CUT_MIN_SEC * 10:
                continue
            if not _clip_ok(cut.clips[-1], lengths.clips[i][-1] + step):
                continue
            lengths.cuts[i] += step
            lengths.clips[i][-1] += step
            left -= step
            moved = True
    return _apply(film, lengths)
