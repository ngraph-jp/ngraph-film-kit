import dataclasses
from typing import Any

from filmkit.import_storyboard import import_storyboard
from filmkit.model import AiClip, Film, Gate, Keyframe, Take, TakeId
from filmkit.narration import text_hash
from filmkit.status import Step, next_step


def _voiced(film: Film) -> Film:
    from filmkit.model import Narration

    cuts = tuple(
        dataclasses.replace(c, voiced=Narration(text_hash(c.narration), f"audio/{c.id}.wav", 2.0))
        for c in film.cuts
    )
    return dataclasses.replace(film, cuts=cuts)


def _map_ai(film: Film, **changes: Any) -> Film:
    cuts = tuple(
        dataclasses.replace(
            c,
            clips=tuple(
                dataclasses.replace(k, **changes) if isinstance(k, AiClip) else k for k in c.clips
            ),
        )
        for c in film.cuts
    )
    return dataclasses.replace(film, cuts=cuts)


def test_no_film_means_storyboard() -> None:
    assert next_step(None) is Step.STORYBOARD


def test_steps_follow_the_pipeline(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(storyboard_raw)
    assert next_step(film) is Step.ANIMATIC

    film = dataclasses.replace(film, approvals=frozenset({Gate.ANIMATIC}))
    assert next_step(film) is Step.NARRATION

    film = _voiced(film)
    assert next_step(film) is Step.NARRATION  # still needs the listen-through approval

    film = dataclasses.replace(film, approvals=film.approvals | {Gate.NARRATION})
    assert next_step(film) is Step.STYLE

    film = _map_ai(film, prompt="p")
    film = dataclasses.replace(film, approvals=film.approvals | {Gate.STYLE})
    assert next_step(film) is Step.KEYFRAMES

    film = _map_ai(film, keyframe=Keyframe("k.png", approved=True))
    assert next_step(film) is Step.CLIPS

    take = Take(TakeId("take-001"), "t.mp4", "p", "m", "1080p", 7, 0.7, "now")
    film = _map_ai(film, takes=(take,), chosen=take.id)
    assert next_step(film) is Step.FINISH


def test_changed_narration_text_sends_back_to_narration(storyboard_raw: dict[str, Any]) -> None:
    film = _voiced(import_storyboard(storyboard_raw))
    film = dataclasses.replace(
        film,
        approvals=frozenset({Gate.ANIMATIC, Gate.NARRATION}),
        cuts=(
            dataclasses.replace(film.cuts[1], narration="changed."),
            *film.cuts[0:1],
            *film.cuts[2:],
        ),
    )

    assert next_step(film) is Step.NARRATION
