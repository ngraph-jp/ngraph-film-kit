import dataclasses
import json
from pathlib import Path
from typing import Any

import pytest

from filmkit import cli
from filmkit.import_storyboard import import_storyboard
from filmkit.model import AiClip, Film, Keyframe
from filmkit.store import load_film
from filmkit.storyboard_page import build_storyboard_page


def _with_keyframe(film: Film, clip_id: str, path: str) -> Film:
    cuts = tuple(
        dataclasses.replace(
            c,
            clips=tuple(
                dataclasses.replace(k, keyframe=Keyframe(path))
                if isinstance(k, AiClip) and k.id == clip_id
                else k
                for k in c.clips
            ),
        )
        for c in film.cuts
    )
    return dataclasses.replace(film, cuts=cuts)


def _refs(root: Path) -> Path:
    for rel in ["1-2-1_手/a.jpg", "1-2-1_手/★main.jpg"]:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(b"x")
    return root


def test_page_shows_storyboard_text(tmp_path: Path, storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(storyboard_raw)

    html = build_storyboard_page(film, tmp_path, None, "ja")

    assert "人は手を動かした。" in html
    assert "職人" in html  # name tag
    assert "全国の51%" in html  # number overlay
    assert 'id="clip-1-2-1"' in html


def test_page_shows_key_frame_used_now(tmp_path: Path, storyboard_raw: dict[str, Any]) -> None:
    film = _with_keyframe(
        import_storyboard(storyboard_raw), "1-2-1", "clips/1-2-1/keyframe-001.png"
    )

    html = build_storyboard_page(film, tmp_path, None, "ja")

    assert 'src="clips/1-2-1/keyframe-001.png"' in html


def test_page_shows_references_main_first_relative_to_workspace(
    tmp_path: Path, storyboard_raw: dict[str, Any]
) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    refs = _refs(tmp_path / "refs")

    html = build_storyboard_page(import_storyboard(storyboard_raw), ws, refs, "ja")

    main = html.index('src="../refs/1-2-1_%E6%89%8B/%E2%98%85main.jpg"')
    other = html.index('src="../refs/1-2-1_%E6%89%8B/a.jpg"')
    assert main < other
    assert 'class="ref main"' in html


def test_page_escapes_text(tmp_path: Path, storyboard_raw: dict[str, Any]) -> None:
    raw = json.loads(json.dumps(storyboard_raw))
    raw["cuts"][1]["on_screen_text"] = "<b>x</b>"

    html = build_storyboard_page(import_storyboard(raw), tmp_path, None, "en")

    assert "<b>x</b>" not in html and "&lt;b&gt;x&lt;/b&gt;" in html


@pytest.fixture
def ws(tmp_path: Path, storyboard_raw: dict[str, Any]) -> Path:
    src = tmp_path / "s.json"
    src.write_text(json.dumps(storyboard_raw, ensure_ascii=False), "utf-8")
    ws = tmp_path / "ws"
    cli.main(["--workspace", str(ws), "import", str(src)])
    return ws


def test_cli_set_references_dir_and_write_page(ws: Path, tmp_path: Path) -> None:
    _refs(tmp_path / "refs")

    assert cli.main(["--workspace", str(ws), "set", "references_dir", "../refs"]) == 0
    assert cli.main(["--workspace", str(ws), "storyboard-page", "--lang", "ja"]) == 0

    film = load_film(ws)
    assert film is not None and film.settings.references_dir == "../refs"
    page = (ws / "絵コンテ_画像付き.html").read_text("utf-8")
    assert "%E2%98%85main.jpg" in page


def test_cli_page_in_english_has_english_name(ws: Path) -> None:
    assert cli.main(["--workspace", str(ws), "storyboard-page"]) == 0

    assert (ws / "storyboard.html").exists()


def test_page_notes_a_built_figure(tmp_path: Path, storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(storyboard_raw)

    html = build_storyboard_page(film, tmp_path, None, "ja", figures=frozenset({"2-1-1"}))

    assert "figures/2-1-1.html" in html
    assert "figures/1-2-1.html" not in html
