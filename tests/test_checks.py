import dataclasses
from typing import Any

from filmkit.checks import Rule, check_film
from filmkit.import_storyboard import import_storyboard
from filmkit.model import AiClip, ClipId, Cut, CutId, FigureClip, Film, Mode, Overlay, PartNo


def _cut(**changes: Any) -> Cut:
    base = Cut(
        id=CutId("1-1"),
        part=PartNo(1),
        planned_sec=6,
        mode=Mode.STILL,
        narration="",
        on_screen_text="",
        name_tag="",
        figure=None,
        group="",
        source="",
        clips=(AiClip(ClipId("1-1-1"), 6, "", ""),),
    )
    return dataclasses.replace(base, **changes)


def _rules(*cuts: Cut) -> list[Rule]:
    return [i.rule for i in check_film(Film(title="t", parts=(), cuts=cuts))]


def test_sample_storyboard_passes(storyboard_raw: dict[str, Any]) -> None:
    assert check_film(import_storyboard(storyboard_raw)) == []


def test_figure_shorter_than_five_seconds() -> None:
    cut = _cut(planned_sec=4, clips=(FigureClip(ClipId("1-1-1"), 4, "", ""),))

    assert _rules(cut) == [Rule.FIGURE_TOO_SHORT]


def test_ai_clip_outside_model_range() -> None:
    cut = _cut(planned_sec=18, clips=(AiClip(ClipId("1-1-1"), 18, "", ""),))

    assert _rules(cut) == [Rule.AI_CLIP_LENGTH]


def test_a_two_second_ai_clip_is_allowed() -> None:
    # the take is longer (handles, the model's 3 s minimum); only the slot is 2 s
    cut = _cut(planned_sec=2, clips=(AiClip(ClipId("1-1-1"), 2, "", ""),))

    assert _rules(cut) == []


def test_a_one_second_ai_clip_is_too_short() -> None:
    cut = _cut(planned_sec=1, clips=(AiClip(ClipId("1-1-1"), 1, "", ""),))

    assert _rules(cut) == [Rule.AI_CLIP_LENGTH]


def test_narration_faster_than_five_characters_per_second() -> None:
    # 31 spoken characters in 6 seconds; punctuation and stage notes don't count
    cut = _cut(narration="あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほま。（間）")

    assert _rules(cut) == [Rule.NARRATION_TOO_FAST]


def test_narration_at_the_limit_is_fine() -> None:
    cut = _cut(narration="あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほ、")

    assert _rules(cut) == []


def test_overlay_needs_a_comparison_and_one_number() -> None:
    no_note = _cut(figure=Overlay(text="人口 73万人", note=""))
    two_numbers = _cut(figure=Overlay(text="73万人・43位", note="全国 260万人"))

    assert _rules(no_note) == [Rule.NUMBER_WITHOUT_COMPARISON]
    assert _rules(two_numbers) == [Rule.MORE_THAN_ONE_NUMBER]


def test_clip_lengths_must_add_up_to_the_cut() -> None:
    cut = _cut(planned_sec=10, clips=(AiClip(ClipId("1-1-1"), 6, "", ""),))

    assert _rules(cut) == [Rule.CLIPS_DONT_FILL_CUT]


def test_a_range_and_per_person_phrases_count_as_one_number() -> None:
    assert _rules(_cut(figure=Overlay(text="立地の補助 20〜25%", note="2027年度〜"))) == []
    assert _rules(_cut(figure=Overlay(text="1人当たり県民所得 全国4位", note="2023年度"))) == []
