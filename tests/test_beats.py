import dataclasses
import json
from typing import Any

from filmkit.beats import Beats, fit, in_film, rises, snap, write_lengths
from filmkit.import_storyboard import import_storyboard
from filmkit.model import AiClip, CutId, Film, MusicCue, MusicUse, Take, TakeId
from filmkit.timeline import film_length

# A beat every 0.5 s from 0.2 s; a bar every 4 beats.
BEATS = tuple(round(0.2 + k * 0.5, 3) for k in range(60))
BARS = BEATS[::4]


def _film(storyboard_raw: dict[str, Any]) -> Film:
    return import_storyboard(storyboard_raw)


def _sums_hold(film: Film) -> None:
    for cut in film.cuts:
        assert round(sum(k.planned_sec for k in cut.clips) * 10) == round(cut.planned_sec * 10)


def test_snap_puts_every_picture_change_on_a_beat(storyboard_raw: dict[str, Any]) -> None:
    film = _film(storyboard_raw)
    beats = Beats(BEATS, BARS, ())

    new, moves = snap(film, beats)

    assert moves
    assert film_length(new) == film_length(film)
    _sums_hold(new)
    assert fit(new, beats).max_sec <= 0.05
    assert fit(film, beats).max_sec > 0.1


def test_a_cut_starts_on_a_bar_when_one_is_near(storyboard_raw: dict[str, Any]) -> None:
    new, _ = snap(_film(storyboard_raw), Beats(BEATS, BARS, ()))

    assert new.cuts[0].planned_sec == 6.2  # 1-2 started at 6.0; the bar is at 6.2


def test_kept_cuts_keep_their_timing(storyboard_raw: dict[str, Any]) -> None:
    film = _film(storyboard_raw)

    new, _ = snap(film, Beats(BEATS, BARS, ()), frozenset({CutId("1-2")}))

    assert new.cuts[1] == film.cuts[1]


def test_snap_keeps_clips_within_their_rules(storyboard_raw: dict[str, Any]) -> None:
    # Bars far from every cut start, beats only every 3 s: moves that would make a figure
    # shorter than 5 s or an AI clip shorter than 2 s are not made.
    sparse = tuple(float(t) for t in range(0, 30, 3))
    new, _ = snap(_film(storyboard_raw), Beats(sparse, (), ()))

    figure = new.cuts[2].clips[0]
    assert figure.planned_sec >= 5
    assert all(k.planned_sec >= 2 for k in new.cuts[1].clips)


def test_a_rise_gets_a_change_of_picture(storyboard_raw: dict[str, Any]) -> None:
    film = _film(storyboard_raw)
    beats = Beats(BEATS, (), (11.7,))  # 1-2 changes clips at 13.0; the rise is at 11.7

    new, _ = snap(film, beats)

    starts = 0.0
    changes: list[float] = []
    for cut in new.cuts:
        t = starts
        for k in cut.clips[:-1]:
            t += k.planned_sec
            changes.append(round(t, 3))
        starts += cut.planned_sec
    assert 11.7 in changes


def test_beats_move_onto_the_film_timeline() -> None:
    cue = MusicCue("music/a.wav", MusicUse.CLEARED, "", at_sec=4.5, from_sec=1.0, file_sec=60)

    placed = in_film(Beats((0.5, 1.5, 2.0), (1.5,), (2.0,)), cue, film_sec=30)

    assert placed == Beats((5.0, 5.5), (5.0,), (5.5,))


def test_rises_are_where_the_music_jumps_louder() -> None:
    db = [-30.0, -30.0, -30.0, -30.0, -20.0, -20.0, -20.0, -20.0]

    assert rises(db) == [4]


def test_write_lengths_puts_the_new_lengths_in_the_storyboard(
    storyboard_raw: dict[str, Any],
) -> None:
    new, _ = snap(_film(storyboard_raw), Beats(BEATS, BARS, ()))

    out = write_lengths(storyboard_raw, new)

    assert out["cuts"][0]["sec"] == 6.2
    assert out["cuts"][1]["start"] == 6.2
    assert storyboard_raw["cuts"][0]["sec"] == 6  # the original is left alone
    assert import_storyboard(json.loads(json.dumps(out))).cuts == new.cuts


def test_snap_never_makes_a_clip_longer_than_its_take(storyboard_raw: dict[str, Any]) -> None:
    film = _film(storyboard_raw)
    take = Take(TakeId("take-001"), "clips/1-1-1/take-001.mp4", "", "m", "720p", 6.0, 0, "")
    clip = film.cuts[0].clips[0]
    assert isinstance(clip, AiClip)
    held = dataclasses.replace(
        clip, takes=(take,), chosen=take.id
    )  # a 6 s take: the clip may not grow
    film = dataclasses.replace(
        film, cuts=(dataclasses.replace(film.cuts[0], clips=(held,)), *film.cuts[1:])
    )

    new, _ = snap(film, Beats(BEATS, BARS, ()))

    assert new.cuts[0].planned_sec <= 6
