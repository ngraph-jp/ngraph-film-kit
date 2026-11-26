from filmkit.model import AiClip, ClipId, Style
from filmkit.prompts import compose_image_prompt, compose_motion_prompt

STYLE = Style(look="Cinematic documentary still, winter", avoid="no text, no logos")


def _clip(**kw: str) -> AiClip:
    return AiClip(
        ClipId("1-1-1"),
        6,
        "雪",
        "Snow",
        image_prompt=kw.get("image"),
        motion_prompt=kw.get("motion"),
    )


def test_image_prompt_puts_style_first_and_avoid_last() -> None:
    assert (
        compose_image_prompt(STYLE, _clip(image="A drop of snowmelt falls."))
        == "Cinematic documentary still, winter. A drop of snowmelt falls. no text, no logos."
    )


def test_image_prompt_falls_back_to_the_storyboard_visual() -> None:
    assert compose_image_prompt(STYLE, _clip()) == (
        "Cinematic documentary still, winter. Snow. no text, no logos."
    )


def test_motion_prompt_keeps_the_look_and_the_avoid_list() -> None:
    assert compose_motion_prompt(STYLE, _clip(motion="Slow push in.")) == (
        "One continuous shot from the first frame to the last, with no cuts. Slow push in. "
        "Keep the look: Cinematic documentary still, winter. no text, no logos."
    )


def test_motion_prompt_asks_for_a_single_shot_even_without_a_motion() -> None:
    assert compose_motion_prompt(STYLE, _clip()).startswith(
        "One continuous shot from the first frame to the last, with no cuts."
    )
