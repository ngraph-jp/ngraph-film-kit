import dataclasses
import json
from pathlib import Path
from typing import Any

import pytest

from filmkit import cli
from filmkit.checks import Rule, check_figure_media
from filmkit.import_storyboard import import_storyboard
from filmkit.model import AiClip, Film, Keyframe, Take, TakeId


@pytest.fixture
def film(storyboard_raw: dict[str, Any]) -> Film:
    base = import_storyboard(storyboard_raw)
    takes = (
        Take(TakeId("take-001"), "clips/1-1-1/take-001.mp4", "", "m", "720p", 8, 0, "t"),
        Take(TakeId("take-002"), "clips/1-1-1/take-002.mp4", "", "m", "720p", 8, 0, "t"),
    )

    def update(k: Any) -> Any:
        if isinstance(k, AiClip) and k.id == "1-1-1":
            return dataclasses.replace(k, takes=takes, chosen=TakeId("take-002"))
        if isinstance(k, AiClip) and k.id == "1-2-1":
            return dataclasses.replace(k, keyframe=Keyframe("clips/1-2-1/keyframe-001.png"))
        return k

    cuts = tuple(dataclasses.replace(c, clips=tuple(update(k) for k in c.clips)) for c in base.cuts)
    return dataclasses.replace(base, cuts=cuts)


def _issues(film: Film, html: str) -> list[str]:
    return [
        i.message
        for i in check_figure_media(film, {"6-21-1": html})
        if i.rule is Rule.FIGURE_MEDIA_NOT_IN_USE
    ]


def test_a_tile_of_the_chosen_take_passes(film: Film) -> None:
    assert _issues(film, '<video src="clips/1-1-1/take-002.mp4"></video>') == []


def test_a_tile_of_a_key_frame_passes(film: Film) -> None:
    assert _issues(film, '<img src="../clips/1-2-1/keyframe-001.png">') == []


def test_a_tile_of_a_take_not_in_use_is_flagged(film: Film) -> None:
    [message] = _issues(film, '<video src="clips/1-1-1/take-001.mp4"></video>')

    assert "take-001" in message and "take-002" in message


def test_a_tile_of_an_unknown_clip_is_flagged(film: Film) -> None:
    [message] = _issues(film, '<video src="clips/9-9-9/take-001.mp4"></video>')

    assert "9-9-9" in message


def test_media_outside_clips_is_not_checked(film: Film) -> None:
    assert _issues(film, '<img src="assets/washi.jpg"><video src="footage/5-18-1.mp4">') == []


def test_cli_check_reads_the_figure_files(
    tmp_path: Path, storyboard_raw: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    src = tmp_path / "storyboard.json"
    src.write_text(json.dumps(storyboard_raw, ensure_ascii=False), "utf-8")
    cli.main(["--workspace", str(tmp_path), "import", str(src)])
    (tmp_path / "figures").mkdir()
    (tmp_path / "figures" / "2-1-1.html").write_text('<video src="clips/1-1-1/take-009.mp4">')

    code = cli.main(["--workspace", str(tmp_path), "check"])

    assert code == 1
    assert "figure_media_not_in_use" in capsys.readouterr().out
