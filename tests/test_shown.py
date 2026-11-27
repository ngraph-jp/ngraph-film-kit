"""Each AI clip is shown either as an AI video or as its key frame held still."""

import dataclasses
import json
from pathlib import Path
from typing import Any

import pytest

from filmkit import cli
from filmkit.animatic import build_animatic
from filmkit.clips import make_clips
from filmkit.import_storyboard import import_storyboard, merge_reimport
from filmkit.model import AiClip, ClipId, Film, Gate, Keyframe, Shown, Style
from filmkit.status import Step, next_step
from filmkit.store import load_film
from filmkit.storyboard_page import build_storyboard_page
from tests.fakes import FakeVideos


def _clip(film: Film, clip_id: str) -> AiClip:
    return next(k for k in film.ai_clips() if k.id == clip_id)


def _update(film: Film, clip_id: str, **changes: Any) -> Film:
    def one(k: Any) -> Any:
        return dataclasses.replace(k, **changes) if k.id == clip_id else k

    return dataclasses.replace(
        film,
        cuts=tuple(dataclasses.replace(c, clips=tuple(one(k) for k in c.clips)) for c in film.cuts),
    )


def _with_keyframe(film: Film, clip_id: str) -> Film:
    return _update(film, clip_id, keyframe=Keyframe(f"clips/{clip_id}/keyframe-001.png"))


def test_ai_clips_are_videos_until_marked_still(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(storyboard_raw)

    assert {k.shown for k in film.ai_clips()} == {Shown.VIDEO}


def test_the_choice_survives_a_reimport(storyboard_raw: dict[str, Any]) -> None:
    old = _update(import_storyboard(storyboard_raw), "1-1-1", shown=Shown.STILL)

    merged, _ = merge_reimport(old, import_storyboard(storyboard_raw))

    assert _clip(merged, "1-1-1").shown is Shown.STILL


def test_a_still_with_a_take_shows_its_key_frame(
    storyboard_raw: dict[str, Any], tmp_path: Path
) -> None:
    film = _with_keyframe(import_storyboard(storyboard_raw), "1-1-1")
    film = dataclasses.replace(film, style=Style("Quiet light", "no text"))
    film, _ = make_clips(tmp_path, film, (ClipId("1-1-1"),), FakeVideos(), "720p")
    film = _update(film, "1-1-1", shown=Shown.STILL)

    html = build_animatic(film, draft=True)

    assert '<img id="slot-1-1-1"' in html and '<video id="slot-1-1-1"' not in html


def test_a_still_needs_no_take_to_finish(storyboard_raw: dict[str, Any]) -> None:
    film = dataclasses.replace(
        import_storyboard(storyboard_raw),
        style=Style("Quiet light", "no text"),
        approvals=frozenset({Gate.STYLE, Gate.ANIMATIC}),
    )
    film = dataclasses.replace(film, settings=dataclasses.replace(film.settings, narrated=False))
    for k in film.ai_clips():
        film = _with_keyframe(film, k.id)

    assert next_step(film) is Step.CLIPS
    for k in film.ai_clips():
        film = _update(film, k.id, shown=Shown.STILL)
    assert next_step(film) is Step.FINISH


def test_draft_marks_each_ai_clip_as_video_or_still(storyboard_raw: dict[str, Any]) -> None:
    film = _update(import_storyboard(storyboard_raw), "1-1-1", shown=Shown.STILL)

    html = build_animatic(film, draft=True).split("</style>")[1]

    assert 'id="mark-1-1-1"' in html and "静止画" in html
    assert 'id="mark-1-2-1"' in html and "AI動画" in html


def test_clip_marks_can_be_turned_off(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(storyboard_raw)
    film = dataclasses.replace(film, settings=dataclasses.replace(film.settings, clip_marks=False))

    assert "clipmark" not in build_animatic(film, draft=True).split("</style>")[1]


def test_final_has_no_clip_marks(storyboard_raw: dict[str, Any]) -> None:
    html = build_animatic(import_storyboard(storyboard_raw), draft=False)

    assert "clipmark" not in html.split("</style>")[1]


def test_storyboard_page_says_how_each_clip_is_shown(
    storyboard_raw: dict[str, Any], tmp_path: Path
) -> None:
    film = _update(import_storyboard(storyboard_raw), "1-1-1", shown=Shown.STILL)

    html = build_storyboard_page(film, tmp_path, None, "ja")

    assert 'class="shown still"' in html and 'class="shown video"' in html
    assert "AI動画 2本" in html and "静止画 1枚" in html


@pytest.fixture
def ws(tmp_path: Path, storyboard_raw: dict[str, Any]) -> Path:
    src = tmp_path / "s.json"
    src.write_text(json.dumps(storyboard_raw, ensure_ascii=False), "utf-8")
    cli.main(["--workspace", str(tmp_path), "import", str(src)])
    return tmp_path


def test_cli_shown_marks_clips_still_and_back(ws: Path) -> None:
    assert cli.main(["--workspace", str(ws), "shown", "still", "1-1-1", "1-2-2"]) == 0
    film = load_film(ws)
    assert film is not None
    assert [k.shown for k in film.ai_clips()] == [Shown.STILL, Shown.VIDEO, Shown.STILL]

    assert cli.main(["--workspace", str(ws), "shown", "video", "1-2-2"]) == 0
    film = load_film(ws)
    assert film is not None and _clip(film, "1-2-2").shown is Shown.VIDEO


def test_cli_shown_refuses_a_clip_that_isnt_ai(ws: Path) -> None:
    assert cli.main(["--workspace", str(ws), "shown", "still", "2-1-1"]) == 1


def test_cli_shown_lists_the_choice(ws: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cli.main(["--workspace", str(ws), "shown", "still", "1-1-1"])
    capsys.readouterr()

    assert cli.main(["--workspace", str(ws), "shown"]) == 0

    out = capsys.readouterr().out
    assert "video (2): 1-2-1 1-2-2" in out and "still (1): 1-1-1" in out


def test_cli_clip_skips_stills_in_a_part(
    ws: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    cli.main(["--workspace", str(ws), "shown", "still", "1-1-1"])
    capsys.readouterr()

    assert cli.main(["--workspace", str(ws), "clip", "--part", "1", "--estimate"]) == 0

    out = capsys.readouterr().out
    assert "2 clips" in out and "1-1-1" not in out.split(":")[-1]


def test_cli_clip_refuses_a_still_by_id(ws: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    videos = FakeVideos()
    monkeypatch.setattr(cli, "video_engine", lambda: videos)
    cli.main(["--workspace", str(ws), "shown", "still", "1-1-1"])

    assert cli.main(["--workspace", str(ws), "clip", "1-1-1"]) == 1
    assert videos.calls == []
