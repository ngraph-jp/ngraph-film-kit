import json
from pathlib import Path
from typing import Any

import pytest

from filmkit import cli
from filmkit.costs import read_ledger
from filmkit.store import load_film
from tests.fakes import FakeImages


@pytest.fixture
def ws(tmp_path: Path, storyboard_raw: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> Path:
    src = tmp_path / "s.json"
    src.write_text(json.dumps(storyboard_raw, ensure_ascii=False), "utf-8")
    cli.main(["--workspace", str(tmp_path), "import", str(src)])
    cli.main(["--workspace", str(tmp_path), "style", "--look", "Quiet light", "--avoid", "no text"])
    monkeypatch.setattr(cli, "image_engine", lambda: FakeImages())
    return tmp_path


def test_estimate_spends_nothing(ws: Path, capsys: pytest.CaptureFixture[str]) -> None:
    capsys.readouterr()

    assert cli.main(["--workspace", str(ws), "keyframe", "--missing", "--estimate"]) == 0

    out = capsys.readouterr().out
    assert "3 key frames" in out and "$0.15" in out
    assert read_ledger(ws) == []


def test_keyframe_test_batch_then_animatic_shows_them(
    ws: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["--workspace", str(ws), "keyframe", "1-1-1", "1-2-2"]) == 0

    film = load_film(ws)
    assert film is not None
    made = [k.id for k in film.ai_clips() if k.keyframe]
    assert made == ["1-1-1", "1-2-2"]
    assert 'src="clips/1-1-1/keyframe-001.png"' in (ws / "index.html").read_text("utf-8")
    assert "Total: $0.10" in capsys.readouterr().out


def test_keyframe_needs_a_selection(ws: Path) -> None:
    assert cli.main(["--workspace", str(ws), "keyframe"]) == 1


def test_keyframe_uses_the_reference_folder_setting(
    ws: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    refs = tmp_path / "refs" / "1-1-1_snow"
    refs.mkdir(parents=True)
    (refs / "★main.jpg").write_bytes(b"x")
    images = FakeImages()
    monkeypatch.setattr(cli, "image_engine", lambda: images)
    cli.main(["--workspace", str(ws), "set", "references_dir", "refs"])

    assert cli.main(["--workspace", str(ws), "keyframe", "1-1-1"]) == 0

    assert images.references == [refs / "★main.jpg"]
