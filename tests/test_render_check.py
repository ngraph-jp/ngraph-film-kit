import dataclasses
from typing import Any

from filmkit.animatic import build_animatic
from filmkit.import_storyboard import import_storyboard
from filmkit.model import MusicCue, MusicUse
from filmkit.render_check import RenderFacts, check_render
from filmkit.store import film_from_dict, film_to_dict


def test_a_render_with_every_frame_passes(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(storyboard_raw)  # 27 s

    assert check_render(film, RenderFacts(810, 30.0, 27.0, None)) == []
    assert check_render(film, RenderFacts(855, 30.0, 28.5, None), lead_in_sec=1.5) == []


def test_a_render_missing_frames_fails_even_at_the_right_length(
    storyboard_raw: dict[str, Any],
) -> None:
    film = import_storyboard(storyboard_raw)

    problems = check_render(film, RenderFacts(600, 30.0, 20.0, 27.0))

    assert problems == ["600 frames, but the film needs 810 (27 s at 30 fps)"]


def test_a_render_without_sound_fails_when_the_film_has_music(
    storyboard_raw: dict[str, Any],
) -> None:
    film = import_storyboard(storyboard_raw)
    cue = MusicCue("music/a.wav", MusicUse.CLEARED, "", at_sec=0, from_sec=0, file_sec=30)
    film = dataclasses.replace(film, music=(cue,))

    assert check_render(film, RenderFacts(810, 30.0, 27.0, None)) == [
        "no sound in the file, but the film has music or narration"
    ]


def test_the_tag_plate_setting_puts_name_tags_on_a_plate(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(storyboard_raw)
    plated = dataclasses.replace(film, settings=dataclasses.replace(film.settings, tag_plate=True))

    assert 'class="clip tag"' in build_animatic(film, draft=False)
    assert 'class="clip tag plate"' in build_animatic(plated, draft=False)
    assert film_from_dict(film_to_dict(plated)).settings.tag_plate is True
