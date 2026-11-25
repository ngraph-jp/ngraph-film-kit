import json
from pathlib import Path
from typing import Any

import pytest

from filmkit.cli import main
from filmkit.store import load_film


def _write(tmp_path: Path, raw: dict[str, Any]) -> Path:
    src = tmp_path / "storyboard.json"
    src.write_text(json.dumps(raw, ensure_ascii=False), "utf-8")
    return src


def test_import_creates_film_json(
    tmp_path: Path, storyboard_raw: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    ws = tmp_path / "ws"
    src = _write(tmp_path, storyboard_raw)

    assert main(["--workspace", str(ws), "import", str(src)]) == 0

    film = load_film(ws)
    assert film is not None
    assert len(film.cuts) == 3
    assert "next step: style" in capsys.readouterr().out.lower()


def test_reimport_reports_added_and_removed(
    tmp_path: Path, storyboard_raw: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    ws = tmp_path / "ws"
    main(["--workspace", str(ws), "import", str(_write(tmp_path, storyboard_raw))])
    storyboard_raw["cuts"][1]["clips"].pop()
    capsys.readouterr()

    main(["--workspace", str(ws), "import", str(_write(tmp_path, storyboard_raw))])

    out = capsys.readouterr().out
    assert "removed: 1-2-2" in out


def test_import_remembers_the_storyboard_and_reimports_without_a_path(
    tmp_path: Path, storyboard_raw: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    ws = tmp_path / "ws"
    src = _write(tmp_path, storyboard_raw)
    main(["--workspace", str(ws), "import", str(src)])
    film = load_film(ws)
    assert film is not None and film.storyboard_source == "../storyboard.json"

    storyboard_raw["cuts"][0]["clips"][0]["visual_en"] = "Snow at night"
    storyboard_raw["cuts"][1]["narration"] = "新しい文。"
    _write(tmp_path, storyboard_raw)
    capsys.readouterr()

    assert main(["--workspace", str(ws), "import"]) == 0

    out = capsys.readouterr().out
    assert "visual changed: 1-1-1" in out
    assert "check its image prompt and key frame" in out
    assert "narration changed: 1-2" in out


def test_import_without_path_or_memory_explains(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--workspace", str(tmp_path), "import"]) == 1
    assert "storyboard" in capsys.readouterr().out.lower()
