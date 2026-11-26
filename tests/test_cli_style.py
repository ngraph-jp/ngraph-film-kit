import json
from pathlib import Path
from typing import Any

import pytest

from filmkit.cli import main
from filmkit.model import AiClip, Style
from filmkit.store import load_film


@pytest.fixture
def ws(tmp_path: Path, storyboard_raw: dict[str, Any]) -> Path:
    src = tmp_path / "s.json"
    src.write_text(json.dumps(storyboard_raw, ensure_ascii=False), "utf-8")
    main(["--workspace", str(tmp_path), "import", str(src)])
    return tmp_path


def test_style_sets_look_and_avoid(ws: Path) -> None:
    assert (
        main(["--workspace", str(ws), "style", "--look", "quiet light", "--avoid", "no text"]) == 0
    )

    film = load_film(ws)
    assert film is not None and film.style == Style(look="quiet light", avoid="no text")


def test_approve_style_needs_a_style(ws: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--workspace", str(ws), "approve", "style"]) == 1
    assert "no style" in capsys.readouterr().out.lower()


def test_prompt_sets_image_and_motion(ws: Path) -> None:
    assert (
        main(["--workspace", str(ws), "prompt", "1-1-1", "--image", "Snow.", "--motion", "Drift."])
        == 0
    )

    film = load_film(ws)
    assert film is not None
    clip = film.cuts[0].clips[0]
    assert isinstance(clip, AiClip)
    assert (clip.image_prompt, clip.motion_prompt) == ("Snow.", "Drift.")


def test_prompts_from_file(ws: Path, tmp_path: Path) -> None:
    f = tmp_path / "prompts.json"
    f.write_text(json.dumps({"1-2-1": {"image": "Hands."}, "1-2-2": {"motion": "Pan."}}), "utf-8")

    assert main(["--workspace", str(ws), "prompt", "--file", str(f)]) == 0

    film = load_film(ws)
    assert film is not None
    a, b = film.cuts[1].clips
    assert isinstance(a, AiClip) and isinstance(b, AiClip)
    assert a.image_prompt == "Hands." and b.motion_prompt == "Pan."


def test_prompt_rejects_figure_or_unknown_clip(ws: Path) -> None:
    assert main(["--workspace", str(ws), "prompt", "2-1-1", "--image", "x"]) == 1
    assert main(["--workspace", str(ws), "prompt", "9-9-9", "--image", "x"]) == 1
