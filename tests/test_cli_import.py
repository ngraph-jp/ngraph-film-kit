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
    assert "next step: animatic" in capsys.readouterr().out.lower()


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
