import json
from pathlib import Path
from typing import Any

import pytest

from filmkit.cli import main
from filmkit.model import Gate
from filmkit.store import load_film


def test_approve_records_gate_and_moves_on(
    tmp_path: Path, storyboard_raw: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    src = tmp_path / "s.json"
    src.write_text(json.dumps(storyboard_raw, ensure_ascii=False), "utf-8")
    main(["--workspace", str(tmp_path), "import", str(src)])
    capsys.readouterr()

    main(["--workspace", str(tmp_path), "style", "--look", "quiet light", "--avoid", "no text"])

    assert main(["--workspace", str(tmp_path), "approve", "style"]) == 0

    film = load_film(tmp_path)
    assert film is not None and Gate.STYLE in film.approvals
    assert "next step: keyframes" in capsys.readouterr().out.lower()


def test_approve_refuses_while_checks_fail(
    tmp_path: Path, storyboard_raw: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    storyboard_raw["cuts"][0]["sec"] = 9
    src = tmp_path / "s.json"
    src.write_text(json.dumps(storyboard_raw, ensure_ascii=False), "utf-8")
    main(["--workspace", str(tmp_path), "import", str(src)])

    assert main(["--workspace", str(tmp_path), "approve", "animatic"]) == 1

    film = load_film(tmp_path)
    assert film is not None and Gate.ANIMATIC not in film.approvals
