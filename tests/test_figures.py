import json
import re
from pathlib import Path
from typing import Any

import pytest

from filmkit import cli
from filmkit.animatic import build_animatic
from filmkit.figures import built_figures
from filmkit.import_storyboard import import_storyboard


def _mount(html: str, clip_id: str) -> str | None:
    m = re.search(rf'<div[^>]*data-composition-id="fig-{clip_id}"[^>]*>', html)
    return m.group(0) if m else None


def test_built_figures_lists_clip_ids_with_a_file(tmp_path: Path) -> None:
    (tmp_path / "figures").mkdir()
    (tmp_path / "figures" / "2-1-1.html").write_text("x")
    (tmp_path / "figures" / "notes.md").write_text("x")

    assert built_figures(tmp_path) == frozenset({"2-1-1"})
    assert built_figures(tmp_path / "missing") == frozenset()


def test_figure_clip_with_a_file_mounts_it_instead_of_the_card(
    storyboard_raw: dict[str, Any],
) -> None:
    film = import_storyboard(storyboard_raw)

    html = build_animatic(film, draft=True, figures=frozenset({"2-1-1"}))

    mount = _mount(html, "2-1-1")
    assert mount is not None
    assert 'data-composition-src="figures/2-1-1.html"' in mount
    assert 'data-start="19"' in mount and 'data-duration="8"' in mount
    assert 'id="slot-2-1-1"' not in html


def test_figure_over_an_ai_clip_keeps_the_image_below(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(storyboard_raw)

    html = build_animatic(film, draft=True, figures=frozenset({"1-2-1"}))

    mount = _mount(html, "1-2-1")
    assert mount is not None and 'class="clip figure over"' in mount
    assert 'id="slot-1-2-1"' in html


def test_a_built_figure_replaces_the_cuts_own_number(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(storyboard_raw)
    assert 'id="ov-1-2"' in build_animatic(film, draft=True)

    html = build_animatic(film, draft=True, figures=frozenset({"1-2-1"}))

    assert 'id="ov-1-2"' not in html
    assert 'id="tag-1-2"' in html  # the name tag stays


def test_without_a_file_the_card_stays(storyboard_raw: dict[str, Any]) -> None:
    html = build_animatic(import_storyboard(storyboard_raw), draft=True)

    assert _mount(html, "2-1-1") is None and 'id="slot-2-1-1"' in html


@pytest.fixture
def ws(tmp_path: Path, storyboard_raw: dict[str, Any]) -> Path:
    src = tmp_path / "s.json"
    src.write_text(json.dumps(storyboard_raw, ensure_ascii=False), "utf-8")
    ws = tmp_path / "ws"
    cli.main(["--workspace", str(ws), "import", str(src)])
    return ws


def test_cli_animatic_mounts_figures_found_in_the_folder(ws: Path) -> None:
    (ws / "figures").mkdir()
    (ws / "figures" / "2-1-1.html").write_text("<div></div>")

    assert cli.main(["--workspace", str(ws), "animatic"]) == 0

    assert _mount((ws / "index.html").read_text("utf-8"), "2-1-1") is not None
