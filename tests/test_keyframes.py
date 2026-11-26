import dataclasses
from pathlib import Path
from typing import Any

import pytest

from filmkit.costs import read_ledger
from filmkit.import_storyboard import import_storyboard
from filmkit.keyframes import (
    BASE_NOTE,
    NoStyle,
    estimate_keyframes,
    make_keyframes,
    select_clips,
)
from filmkit.model import AiClip, ClipId, Film, Style
from tests.fakes import FakeImages

STYLE = Style(look="Quiet winter light", avoid="no text")


def _film(raw: dict[str, Any]) -> Film:
    return dataclasses.replace(import_storyboard(raw), style=STYLE)


def _clip(film: Film, clip_id: str) -> AiClip:
    clip = next(k for k in film.ai_clips() if k.id == clip_id)
    return clip


def test_select_by_id_part_or_missing(storyboard_raw: dict[str, Any]) -> None:
    film = _film(storyboard_raw)

    assert select_clips(film, ids=["1-2-2"]) == (ClipId("1-2-2"),)
    assert select_clips(film, part=1) == (ClipId("1-1-1"), ClipId("1-2-1"), ClipId("1-2-2"))
    assert select_clips(film, missing=True) == (ClipId("1-1-1"), ClipId("1-2-1"), ClipId("1-2-2"))


def test_select_rejects_figure_and_unknown(storyboard_raw: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="2-1-1"):
        select_clips(_film(storyboard_raw), ids=["2-1-1", "9-9-9"])


def test_make_keyframes_uses_the_look_and_logs_cost(
    tmp_path: Path, storyboard_raw: dict[str, Any]
) -> None:
    images = FakeImages()

    film, failed = make_keyframes(
        tmp_path, _film(storyboard_raw), (ClipId("1-1-1"),), images, workers=2
    )

    assert failed == {}

    assert images.prompts == ["Quiet winter light. Snowy morning. no text."]
    kf = _clip(film, "1-1-1").keyframe
    assert kf is not None and kf.path == "clips/1-1-1/keyframe-001.png"
    assert (tmp_path / kf.path).read_bytes().startswith(b"\x89PNG")
    [entry] = read_ledger(tmp_path)
    assert (entry.step, entry.subject, entry.unit) == ("keyframes", "1-1-1", "images")
    assert entry.usd > 0


def test_a_retake_keeps_the_old_one_and_uses_the_new(
    tmp_path: Path, storyboard_raw: dict[str, Any]
) -> None:
    film, _ = make_keyframes(tmp_path, _film(storyboard_raw), (ClipId("1-1-1"),), FakeImages())
    film, _ = make_keyframes(tmp_path, film, (ClipId("1-1-1"),), FakeImages())

    kf = _clip(film, "1-1-1").keyframe
    assert kf is not None and kf.path == "clips/1-1-1/keyframe-002.png"
    assert (tmp_path / "clips/1-1-1/keyframe-001.png").exists()


def test_needs_a_style(tmp_path: Path, storyboard_raw: dict[str, Any]) -> None:
    with pytest.raises(NoStyle):
        make_keyframes(
            tmp_path, import_storyboard(storyboard_raw), (ClipId("1-1-1"),), FakeImages()
        )


def test_estimate(storyboard_raw: dict[str, Any]) -> None:
    film = _film(storyboard_raw)

    count, usd = estimate_keyframes(film, (ClipId("1-1-1"), ClipId("1-2-1")))

    assert count == 2
    assert usd == pytest.approx(0.1008)


def test_one_failure_keeps_the_others(tmp_path: Path, storyboard_raw: dict[str, Any]) -> None:
    images = FakeImages()

    def flaky(prompt: str, model: str, reference: Path | None = None) -> bytes:
        if "Hands" in prompt:
            raise RuntimeError("blocked by safety filter")
        return images(prompt, model, reference)

    film, failed = make_keyframes(
        tmp_path, _film(storyboard_raw), (ClipId("1-1-1"), ClipId("1-2-1")), flaky
    )

    assert failed == {ClipId("1-2-1"): "blocked by safety filter"}
    assert _clip(film, "1-1-1").keyframe is not None
    assert _clip(film, "1-2-1").keyframe is None
    assert [e.subject for e in read_ledger(tmp_path)] == ["1-1-1"]


def test_main_reference_goes_to_the_model(tmp_path: Path, storyboard_raw: dict[str, Any]) -> None:
    refs = tmp_path / "refs"
    (refs / "1-1-1_雪").mkdir(parents=True)
    (refs / "1-1-1_雪" / "a.jpg").write_bytes(b"x")
    (refs / "1-1-1_雪" / "★b.jpg").write_bytes(b"x")
    images = FakeImages()

    make_keyframes(
        tmp_path / "ws", _film(storyboard_raw), (ClipId("1-1-1"),), images, references=refs
    )

    assert images.references == [refs / "1-1-1_雪" / "★b.jpg"]
    assert BASE_NOTE in images.prompts[0]


def test_clip_without_references_gets_the_plain_prompt(
    tmp_path: Path, storyboard_raw: dict[str, Any]
) -> None:
    images = FakeImages()

    make_keyframes(
        tmp_path, _film(storyboard_raw), (ClipId("1-1-1"),), images, references=tmp_path / "none"
    )

    assert images.references == [None]
    assert BASE_NOTE not in images.prompts[0]


def test_base_note_keeps_the_real_place_and_removes_captions() -> None:
    note = BASE_NOTE.lower()

    assert "base" in note and "keep" in note
    assert "caption" in note
    assert "watermark" not in note  # asking to remove watermarks gets the request blocked


def test_missing_also_filters_named_clips(storyboard_raw: dict[str, Any]) -> None:
    from filmkit.model import Keyframe

    film = _film(storyboard_raw)
    film = dataclasses.replace(
        film,
        cuts=tuple(
            dataclasses.replace(
                c,
                clips=tuple(
                    dataclasses.replace(k, keyframe=Keyframe("k.png"))
                    if isinstance(k, AiClip) and k.id == "1-2-1"
                    else k
                    for k in c.clips
                ),
            )
            for c in film.cuts
        ),
    )

    assert select_clips(film, ids=["1-2-1", "1-2-2"], missing=True) == (ClipId("1-2-2"),)
