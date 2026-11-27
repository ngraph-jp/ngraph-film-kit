import copy
from typing import Any

from filmkit.checks import Rule, check_film
from filmkit.clips import estimate_clips, take_seconds
from filmkit.import_storyboard import import_storyboard
from filmkit.model import ClipId
from filmkit.store import film_from_dict, film_to_dict
from filmkit.timeline import clip_slots, cut_starts, film_length


def _decimal(storyboard_raw: dict[str, Any]) -> dict[str, Any]:
    raw = copy.deepcopy(storyboard_raw)
    cut = raw["cuts"][1]  # 1-2: two AI clips, 7 + 6 s
    cut["sec"] = 14.2
    cut["clips"][0]["sec"] = 4.17  # rounded to tenths on import
    cut["clips"][1]["sec"] = 10.0
    return raw


def test_whole_second_lengths_stay_whole(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(storyboard_raw)

    lengths = [c.planned_sec for c in film.cuts]

    assert lengths == [6, 13, 8]
    assert all(isinstance(s, int) for s in lengths)


def test_decimal_lengths_import_to_tenths(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(_decimal(storyboard_raw))
    cut = film.cuts[1]

    assert cut.planned_sec == 14.2
    assert [k.planned_sec for k in cut.clips] == [4.2, 10]


def test_decimal_lengths_set_start_times_exactly(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(_decimal(storyboard_raw))

    assert cut_starts(film) == (0.0, 6.0, 20.2)
    assert film_length(film) == 28.2
    assert [s.start for s in clip_slots(film.cuts[1], 6.0, 14.2)] == [6.0, 10.2]


def test_clips_that_add_up_in_tenths_fill_the_cut(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(_decimal(storyboard_raw))

    assert not [i for i in check_film(film) if i.rule is Rule.CLIPS_DONT_FILL_CUT]


def test_a_tenth_short_is_still_flagged(storyboard_raw: dict[str, Any]) -> None:
    raw = _decimal(storyboard_raw)
    raw["cuts"][1]["clips"][1]["sec"] = 9.9

    issues = [i for i in check_film(import_storyboard(raw)) if i.rule is Rule.CLIPS_DONT_FILL_CUT]

    assert [i.subject for i in issues] == ["1-2"]


def test_a_decimal_clip_asks_the_model_for_whole_seconds() -> None:
    assert take_seconds(4.2) == 7  # 4.2 + 2 handles, rounded up
    assert take_seconds(6) == 8


def test_estimate_of_a_decimal_clip_counts_whole_seconds(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(_decimal(storyboard_raw))

    _, seconds, _ = estimate_clips(film, (ClipId("1-2-1"),), "720p")

    assert seconds == 7


def test_store_round_trip_keeps_decimal_lengths(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(_decimal(storyboard_raw))

    assert film_from_dict(film_to_dict(film)) == film
