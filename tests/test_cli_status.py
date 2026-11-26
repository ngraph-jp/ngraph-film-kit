from pathlib import Path

import pytest

from filmkit.cli import main


def test_status_on_empty_workspace_points_to_storyboard_step(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    exit_code = main(["--workspace", str(tmp_path), "status"])

    out = capsys.readouterr().out
    assert exit_code == 0
    assert "no film.json" in out.lower()
    assert "next step: storyboard" in out.lower()
