import dataclasses
from typing import Any

import pytest

from filmkit.import_storyboard import StoryboardError, import_storyboard, merge_reimport
from filmkit.model import AiClip, BarChart, ClipId, FigureClip, Film, Keyframe, Mode, Overlay


def test_import_builds_parts_cuts_and_clips(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(storyboard_raw)

    assert film.title == "Sample film"
    assert [p.no for p in film.parts] == [1, 2]
    assert film.parts[1].question == "Can you earn here?"
    assert [c.id for c in film.cuts] == ["1-1", "1-2", "2-1"]
    assert film.cuts[1].mode is Mode.MOTION
    assert film.cuts[1].name_tag == "職人"


def test_import_maps_clip_kinds(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(storyboard_raw)

    first, figure = film.cuts[0].clips[0], film.cuts[2].clips[0]
    assert isinstance(first, AiClip)
    assert first.planned_sec == 6
    assert first.image_prompt is None and first.motion_prompt is None
    assert isinstance(figure, FigureClip)


def test_import_maps_overlay_and_graph(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(storyboard_raw)

    assert film.cuts[1].figure == Overlay(text="全国の51%", note="1895年")
    chart = film.cuts[2].figure
    assert isinstance(chart, BarChart)
    assert chart.unit == "分"
    assert [(b.label, b.value, b.display) for b in chart.bars] == [
        ("東京", 171.0, "2時間51分"),
        ("大阪", 104.0, "約1時間44分"),
    ]
    assert film.cuts[2].group == "Strategy 1"


def test_import_rejects_unknown_clip_kind(storyboard_raw: dict[str, Any]) -> None:
    storyboard_raw["cuts"][0]["clips"][0]["kind"] = "something"

    with pytest.raises(StoryboardError, match="1-1-1"):
        import_storyboard(storyboard_raw)


def test_import_rejects_duplicate_clip_ids(storyboard_raw: dict[str, Any]) -> None:
    storyboard_raw["cuts"][1]["clips"][1]["id"] = "1-2-1"

    with pytest.raises(StoryboardError, match="duplicate"):
        import_storyboard(storyboard_raw)


def test_reimport_keeps_work_and_reports_changes(storyboard_raw: dict[str, Any]) -> None:
    old = import_storyboard(storyboard_raw)
    clip = old.cuts[0].clips[0]
    assert isinstance(clip, AiClip)
    worked = dataclasses.replace(
        clip, image_prompt="a prompt", motion_prompt="moves", keyframe=Keyframe("k.png")
    )
    old = dataclasses.replace(
        old,
        cuts=(dataclasses.replace(old.cuts[0], clips=(worked,)), *old.cuts[1:]),
    )
    storyboard_raw["cuts"][1]["clips"].pop()
    storyboard_raw["cuts"][2]["clips"].append(
        {"id": "2-1-2", "sec": 5, "kind": "AIで作る", "visual_ja": "", "visual_en": "x"}
    )

    merged, report = merge_reimport(old, import_storyboard(storyboard_raw))

    kept = merged.cuts[0].clips[0]
    assert isinstance(kept, AiClip)
    assert kept.image_prompt == "a prompt"
    assert kept.motion_prompt == "moves"
    assert kept.keyframe == Keyframe("k.png")
    assert report.added == (ClipId("2-1-2"),)
    assert report.removed == (ClipId("1-2-2"),)


def _worked(raw: dict[str, Any]) -> Film:
    from filmkit.model import Gate, MusicCue, MusicUse, Style

    film = import_storyboard(raw)
    return dataclasses.replace(
        film,
        style=Style(look="quiet light", avoid="no text"),
        music=(MusicCue("music/a.m4a", MusicUse.REFERENCE, "Suno", 0.0, 0.0, 100.0),),
        approvals=frozenset(Gate),
    )


def test_reimport_keeps_style_music_and_unaffected_approvals(
    storyboard_raw: dict[str, Any],
) -> None:
    from filmkit.model import Gate

    old = _worked(storyboard_raw)

    merged, report = merge_reimport(old, import_storyboard(storyboard_raw))

    assert merged.style == old.style
    assert merged.music == old.music
    assert merged.approvals == frozenset(Gate)
    assert not report.any_change()


def test_reimport_reports_what_changed_and_what_to_redo(storyboard_raw: dict[str, Any]) -> None:
    from filmkit.model import CutId, Gate

    old = _worked(storyboard_raw)
    storyboard_raw["cuts"][0]["clips"][0]["visual_en"] = "Snow at night"
    storyboard_raw["cuts"][1]["clips"][1]["sec"] = 5
    storyboard_raw["cuts"][1]["sec"] = 12
    storyboard_raw["cuts"][1]["narration"] = "新しい文。"
    storyboard_raw["cuts"][2]["on_screen_text"] = "新しい文字"

    merged, report = merge_reimport(old, import_storyboard(storyboard_raw))

    assert report.visual_changed == (ClipId("1-1-1"),)
    assert report.length_changed == (ClipId("1-2-2"),)
    assert report.narration_changed == (CutId("1-2"),)
    assert report.text_changed == (CutId("2-1"),)
    assert report.any_change()
    assert merged.approvals == frozenset({Gate.STYLE})


def test_reimport_drops_the_voice_of_a_cut_whose_narration_is_now_empty(
    storyboard_raw: dict[str, Any],
) -> None:
    from filmkit.model import Narration

    old = import_storyboard(storyboard_raw)
    voiced = dataclasses.replace(old.cuts[1], voiced=Narration("abc", "audio/1-2.wav", 3.0))
    old = dataclasses.replace(old, cuts=(old.cuts[0], voiced, *old.cuts[2:]))
    storyboard_raw["cuts"][1]["narration"] = ""

    merged, _ = merge_reimport(old, import_storyboard(storyboard_raw))

    assert merged.cuts[1].voiced is None


def test_reimport_keeps_the_voice_of_a_cut_that_still_has_narration(
    storyboard_raw: dict[str, Any],
) -> None:
    from filmkit.model import Narration

    old = import_storyboard(storyboard_raw)
    assert old.cuts[1].narration
    voice = Narration("abc", "audio/1-2.wav", 3.0)
    old = dataclasses.replace(
        old, cuts=(old.cuts[0], dataclasses.replace(old.cuts[1], voiced=voice), *old.cuts[2:])
    )

    merged, _ = merge_reimport(old, import_storyboard(storyboard_raw))

    assert merged.cuts[1].voiced == voice
