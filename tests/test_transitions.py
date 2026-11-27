import copy
import re
from typing import Any

import pytest

from filmkit.animatic import build_animatic
from filmkit.import_storyboard import StoryboardError, import_storyboard, merge_reimport
from filmkit.model import Transition, TransitionKind
from filmkit.store import film_from_dict, film_to_dict


def _with(storyboard_raw: dict[str, Any], **by_cut: Any) -> dict[str, Any]:
    raw = copy.deepcopy(storyboard_raw)
    for cut in raw["cuts"]:
        if cut["id"] in by_cut:
            cut["transition"] = by_cut[cut["id"]]
    return raw


def test_a_cut_without_a_transition_is_a_hard_cut(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(storyboard_raw)

    assert all(c.transition is None for c in film.cuts)
    assert 'class="clip transition' not in build_animatic(film, draft=True)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("flash", Transition(TransitionKind.FLASH, 0.5)),
        ("dip", Transition(TransitionKind.DIP, 0.6)),
        ({"type": "glitch", "sec": 0.8}, Transition(TransitionKind.GLITCH, 0.8)),
        ("cut", None),
    ],
)
def test_import_reads_the_transition_into_a_cut(
    storyboard_raw: dict[str, Any], raw: Any, expected: Transition | None
) -> None:
    film = import_storyboard(_with(storyboard_raw, **{"1-2": raw}))

    assert film.cuts[1].transition == expected


def test_import_refuses_an_unknown_transition(storyboard_raw: dict[str, Any]) -> None:
    with pytest.raises(StoryboardError, match=r"1-2.*wipe"):
        import_storyboard(_with(storyboard_raw, **{"1-2": "wipe"}))


def test_a_transition_sits_across_the_boundary_into_its_cut(
    storyboard_raw: dict[str, Any],
) -> None:
    film = import_storyboard(_with(storyboard_raw, **{"1-2": "flash"}))  # 1-2 starts at 6 s

    html = build_animatic(film, draft=False)

    assert re.search(
        r'<div id="tr-1-2" class="clip transition flash" data-start="5.75" '
        r'data-duration="0.5" data-track-index="13">',
        html,
    )
    assert 'tl.fromTo("#tr-1-2"' in html


def test_a_transition_into_the_first_cut_starts_at_zero(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(_with(storyboard_raw, **{"1-1": "dip"}))

    html = build_animatic(film, draft=False)

    assert '<div id="tr-1-1" class="clip transition dip" data-start="0" data-duration="0.3"' in html


def test_glitch_shakes_the_incoming_clip_and_lays_colour_bands(
    storyboard_raw: dict[str, Any],
) -> None:
    film = import_storyboard(_with(storyboard_raw, **{"2-1": {"type": "glitch", "sec": 0.6}}))

    html = build_animatic(film, draft=False)

    assert 'class="clip transition glitch"' in html
    assert html.count('class="band"') >= 3
    assert 'tl.to("#slot-2-1-1"' in html or 'tl.to("#fig-2-1-1"' in html


def test_the_same_film_builds_the_same_glitch(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(_with(storyboard_raw, **{"2-1": "glitch"}))

    assert build_animatic(film, draft=False) == build_animatic(film, draft=False)


def test_store_round_trip_keeps_transitions(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(_with(storyboard_raw, **{"1-2": "flash", "2-1": "glitch"}))

    assert film_from_dict(film_to_dict(film)) == film


def test_film_json_saved_before_transitions_loads(storyboard_raw: dict[str, Any]) -> None:
    d = film_to_dict(import_storyboard(storyboard_raw))
    for c in d["cuts"]:
        del c["transition"]

    assert all(c.transition is None for c in film_from_dict(d).cuts)


def test_a_changed_transition_shows_in_the_reimport_report(
    storyboard_raw: dict[str, Any],
) -> None:
    old = import_storyboard(storyboard_raw)
    new = import_storyboard(_with(storyboard_raw, **{"1-2": "flash"}))

    _, report = merge_reimport(old, new)

    assert report.text_changed == ("1-2",)
