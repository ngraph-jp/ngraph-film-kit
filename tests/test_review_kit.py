import json
from pathlib import Path
from typing import Any

import pytest

from filmkit.cli import main


@pytest.fixture
def ws(tmp_path: Path, storyboard_raw: dict[str, Any]) -> Path:
    src = tmp_path / "storyboard.json"
    src.write_text(json.dumps(storyboard_raw, ensure_ascii=False), "utf-8")
    ws = tmp_path / "ws"
    main(["--workspace", str(ws), "import", str(src)])
    return ws


def test_japanese_kit_names_the_storyboard_and_the_off_limits_files(ws: Path) -> None:
    assert main(["--workspace", str(ws), "review-kit", "--lang", "ja"]) == 0

    guide = (ws / "監督向け_修正の手順.md").read_text("utf-8")
    assert "../storyboard.json" in guide
    assert "film.json" in guide and "触らない" in guide
    assert (ws / "修正依頼.md").exists()


def test_english_kit(ws: Path) -> None:
    main(["--workspace", str(ws), "review-kit", "--lang", "en"])

    assert "Don't edit" in (ws / "DIRECTOR_GUIDE.md").read_text("utf-8")
    assert (ws / "CHANGE_REQUESTS.md").exists()


def test_kit_never_overwrites_the_change_list(ws: Path) -> None:
    main(["--workspace", str(ws), "review-kit", "--lang", "ja"])
    (ws / "修正依頼.md").write_text("director's notes", "utf-8")

    main(["--workspace", str(ws), "review-kit", "--lang", "ja"])

    assert (ws / "修正依頼.md").read_text("utf-8") == "director's notes"


def test_kit_refreshes_the_guide(ws: Path) -> None:
    main(["--workspace", str(ws), "review-kit", "--lang", "ja"])
    (ws / "監督向け_修正の手順.md").write_text("old guide", "utf-8")

    main(["--workspace", str(ws), "review-kit", "--lang", "ja"])

    assert "触らない" in (ws / "監督向け_修正の手順.md").read_text("utf-8")


def test_guide_names_the_reference_folder_and_the_star_rule(ws: Path) -> None:
    main(["--workspace", str(ws), "set", "references_dir", "../refs"])

    assert main(["--workspace", str(ws), "review-kit", "--lang", "ja"]) == 0

    guide = (ws / "監督向け_修正の手順.md").read_text("utf-8")
    assert "../refs" in guide and "★" in guide and "絵コンテ_画像付き.html" in guide
