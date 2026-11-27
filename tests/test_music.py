import dataclasses
import json
import re
from typing import Any

import pytest

from filmkit.animatic import ReferenceMusicInFinal, build_animatic
from filmkit.import_storyboard import import_storyboard
from filmkit.model import Film, MusicCue, MusicUse, Narration
from filmkit.music import cue_length, duck_points, voice_intervals
from filmkit.narration import text_hash


def _cue(**kw: Any) -> MusicCue:
    base = MusicCue(
        path="music/song.m4a",
        use=MusicUse.REFERENCE,
        source="made by the director in Suno",
        at_sec=0.0,
        from_sec=0.0,
        file_sec=20.0,
    )
    return dataclasses.replace(base, **kw)


def _voiced(raw: dict[str, Any]) -> Film:
    film = import_storyboard(raw)
    cut = film.cuts[1]
    voiced = dataclasses.replace(
        cut, voiced=Narration(text_hash(cut.narration), "audio/1-2.wav", 3.0)
    )
    return dataclasses.replace(film, cuts=(film.cuts[0], voiced, film.cuts[2]))


def test_cue_runs_to_the_end_of_its_file_or_the_film() -> None:
    assert cue_length(_cue(at_sec=0, from_sec=5, file_sec=20), film_sec=27) == 15
    assert cue_length(_cue(at_sec=20, file_sec=20), film_sec=27) == 7
    assert cue_length(_cue(file_sec=20, length_sec=8), film_sec=27) == 8


def test_voice_intervals_follow_the_voiced_cuts(storyboard_raw: dict[str, Any]) -> None:
    assert voice_intervals(_voiced(storyboard_raw)) == [(6.3, 9.3)]


def test_duck_points_dip_under_each_voice_relative_to_the_cue() -> None:
    points = duck_points([(6.3, 9.3)], cue_start=2.0, cue_len=20.0, duck=0.3, ramp=0.4)

    assert points == [(0.0, 1.0), (3.9, 1.0), (4.3, 0.3), (7.3, 0.3), (7.7, 1.0)]


def test_duck_points_merge_close_voices_and_skip_outside_ones() -> None:
    points = duck_points(
        [(1.0, 2.0), (2.5, 3.0), (50, 51)], cue_start=0, cue_len=10, duck=0.3, ramp=0.4
    )

    assert points == [(0.0, 1.0), (0.6, 1.0), (1.0, 0.3), (3.0, 0.3), (3.4, 1.0)]


def test_animatic_places_music_with_ducking(storyboard_raw: dict[str, Any]) -> None:
    film = dataclasses.replace(_voiced(storyboard_raw), music=(_cue(at_sec=2.0, from_sec=1.5),))

    html = build_animatic(film, draft=True)

    tag = re.search(r'<audio id="music-1"[^>]*>', html)
    assert tag is not None
    t = tag.group(0)
    assert 'src="music/song.m4a"' in t
    assert 'data-start="2"' in t and 'data-media-start="1.5"' in t
    assert 'data-duration="18.5"' in t
    lanes = json.loads(re.search(r"data-automation='([^']*)'", t).group(1))  # type: ignore[union-attr]
    assert lanes["lanes"][0]["target"] == "volume"
    assert {"t": 4.3, "v": 0.3} in lanes["lanes"][0]["points"]


def test_final_refuses_reference_music(storyboard_raw: dict[str, Any]) -> None:
    film = dataclasses.replace(import_storyboard(storyboard_raw), music=(_cue(),))

    with pytest.raises(ReferenceMusicInFinal):
        build_animatic(film, draft=False)


def test_final_accepts_cleared_music(storyboard_raw: dict[str, Any]) -> None:
    film = dataclasses.replace(
        import_storyboard(storyboard_raw),
        music=(_cue(use=MusicUse.CLEARED, source="our recording"),),
    )

    assert '<audio id="music-1"' in build_animatic(film, draft=False)


def test_animatic_ducks_music_to_the_films_duck_level(storyboard_raw: dict[str, Any]) -> None:
    film = dataclasses.replace(_voiced(storyboard_raw), music=(_cue(at_sec=2.0, from_sec=1.5),))
    film = dataclasses.replace(film, settings=dataclasses.replace(film.settings, duck_level=0.6))

    html = build_animatic(film, draft=True)

    t = re.search(r'<audio id="music-1"[^>]*>', html).group(0)  # type: ignore[union-attr]
    lanes = json.loads(re.search(r"data-automation='([^']*)'", t).group(1))  # type: ignore[union-attr]
    assert {"t": 4.3, "v": 0.6} in lanes["lanes"][0]["points"]
    assert {"t": 4.3, "v": 0.3} not in lanes["lanes"][0]["points"]
