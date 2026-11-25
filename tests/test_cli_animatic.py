import json
from pathlib import Path
from typing import Any

from filmkit.cli import main


def test_animatic_writes_hyperframes_project(
    tmp_path: Path, storyboard_raw: dict[str, Any]
) -> None:
    src = tmp_path / "s.json"
    src.write_text(json.dumps(storyboard_raw, ensure_ascii=False), "utf-8")
    ws = tmp_path / "ws"
    main(["--workspace", str(ws), "import", str(src)])

    assert main(["--workspace", str(ws), "animatic"]) == 0

    assert 'data-composition-id="main"' in (ws / "index.html").read_text("utf-8")
    pkg = json.loads((ws / "package.json").read_text("utf-8"))
    assert "hyperframes@" in pkg["scripts"]["check"]
    assert (ws / "hyperframes.json").exists()
    assert (ws / "meta.json").exists()


def test_final_flag_leaves_out_review_labels(
    tmp_path: Path, storyboard_raw: dict[str, Any]
) -> None:
    src = tmp_path / "s.json"
    src.write_text(json.dumps(storyboard_raw, ensure_ascii=False), "utf-8")
    main(["--workspace", str(tmp_path), "import", str(src)])

    main(["--workspace", str(tmp_path), "animatic", "--final"])

    assert "draftlabel" not in (tmp_path / "index.html").read_text("utf-8").split("</style>")[1]
