import json
from pathlib import Path
from typing import Any

import pytest

from filmkit import cli
from filmkit.store import load_film
from tests.fakes import FakeSpeech


@pytest.fixture
def ws(tmp_path: Path, storyboard_raw: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> Path:
    src = tmp_path / "s.json"
    src.write_text(json.dumps(storyboard_raw, ensure_ascii=False), "utf-8")
    cli.main(["--workspace", str(tmp_path), "import", str(src)])
    monkeypatch.setattr(cli, "speech_engine", lambda: FakeSpeech())
    return tmp_path


def test_set_voice_then_narrate(ws: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["--workspace", str(ws), "set", "voice", "ja-JP-Chirp3-HD-Aoede"]) == 0
    assert cli.main(["--workspace", str(ws), "narrate"]) == 0

    film = load_film(ws)
    assert film is not None
    assert film.settings.voice == "ja-JP-Chirp3-HD-Aoede"
    assert film.cuts[1].voiced is not None
    assert "voiced 2 cuts" in capsys.readouterr().out


def test_narrate_without_voice_explains(ws: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["--workspace", str(ws), "narrate"]) == 1
    assert "choose a voice" in capsys.readouterr().out


def test_samples_and_cost_total(ws: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cli.main(["--workspace", str(ws), "narrate", "--samples", "ja-JP-Neural2-B", "ja-JP-Wavenet-C"])
    capsys.readouterr()

    assert cli.main(["--workspace", str(ws), "cost"]) == 0

    out = capsys.readouterr().out
    assert "2 calls" in out
    assert "$" in out


def test_set_rejects_unknown_setting(ws: Path) -> None:
    assert cli.main(["--workspace", str(ws), "set", "colour", "red"]) == 1


def test_set_duck_level_is_saved(ws: Path) -> None:
    from filmkit.store import load_film

    assert cli.main(["--workspace", str(ws), "set", "duck_level", "0.6"]) == 0

    film = load_film(ws)
    assert film is not None
    assert film.settings.duck_level == 0.6
