import copy
import dataclasses
import json
import re
from pathlib import Path
from typing import Any

import pytest

from filmkit import cli
from filmkit.animatic import build_animatic
from filmkit.footage import credits
from filmkit.import_storyboard import import_storyboard, merge_reimport
from filmkit.model import AiClip, Film, Footage, FootageClip
from filmkit.store import load_film, save_film

PHOTO = Footage(
    path="footage/1-2-2.jpg",
    source_url="https://commons.wikimedia.org/wiki/File:Port.jpg",
    licence="CC BY-SA 4.0",
    credit="NevinThompson",
)


def _with_real_footage(raw: dict[str, Any]) -> dict[str, Any]:
    raw = copy.deepcopy(raw)
    raw["cuts"][1]["clips"][1]["visual_ja"] = "【実写】敦賀港"
    return raw


def _attach(film: Film, footage: Footage) -> Film:
    cuts = tuple(
        dataclasses.replace(
            c,
            clips=tuple(
                dataclasses.replace(k, footage=footage) if isinstance(k, FootageClip) else k
                for k in c.clips
            ),
        )
        for c in film.cuts
    )
    return dataclasses.replace(film, cuts=cuts)


def test_import_marks_real_footage_clips(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(_with_real_footage(storyboard_raw))

    clip = film.cuts[1].clips[1]
    assert isinstance(clip, FootageClip) and clip.footage is None
    assert all(not isinstance(k, FootageClip) for k in film.ai_clips())


def test_reimport_keeps_attached_footage(storyboard_raw: dict[str, Any]) -> None:
    raw = _with_real_footage(storyboard_raw)
    old = _attach(import_storyboard(raw), PHOTO)

    merged, _ = merge_reimport(old, import_storyboard(raw))

    clip = merged.cuts[1].clips[1]
    assert isinstance(clip, FootageClip) and clip.footage == PHOTO


def test_ai_clip_turned_real_footage_is_a_visual_change(storyboard_raw: dict[str, Any]) -> None:
    old = import_storyboard(storyboard_raw)

    _, report = merge_reimport(old, import_storyboard(_with_real_footage(storyboard_raw)))

    assert "1-2-2" in report.visual_changed


def test_store_round_trips_footage(tmp_path: Path, storyboard_raw: dict[str, Any]) -> None:
    film = _attach(import_storyboard(_with_real_footage(storyboard_raw)), PHOTO)

    save_film(tmp_path, film)

    assert load_film(tmp_path) == film


def test_animatic_shows_waiting_card_without_footage(storyboard_raw: dict[str, Any]) -> None:
    html = build_animatic(import_storyboard(_with_real_footage(storyboard_raw)), draft=True)

    slot = re.search(r'<div id="slot-1-2-2"[^>]*>.*?</div></div>', html)
    assert slot and "実写" in slot.group(0)


def test_animatic_shows_photo_with_slow_zoom(storyboard_raw: dict[str, Any]) -> None:
    film = _attach(import_storyboard(_with_real_footage(storyboard_raw)), PHOTO)

    html = build_animatic(film, draft=True)

    assert re.search(r'<img id="slot-1-2-2"[^>]*src="footage/1-2-2.jpg"', html)
    assert 'tl.fromTo("#slot-1-2-2"' in html


def test_animatic_plays_video_footage(storyboard_raw: dict[str, Any]) -> None:
    video = dataclasses.replace(PHOTO, path="footage/1-2-2.mp4")
    film = _attach(import_storyboard(_with_real_footage(storyboard_raw)), video)

    html = build_animatic(film, draft=True)

    assert re.search(r'<video id="slot-1-2-2"[^>]*src="footage/1-2-2.mp4"[^>]*muted', html)


def test_credits_list_attached_footage_once(storyboard_raw: dict[str, Any]) -> None:
    film = _attach(import_storyboard(_with_real_footage(storyboard_raw)), PHOTO)

    assert credits(film) == ("NevinThompson / CC BY-SA 4.0",)


def test_credits_skip_footage_without_required_credit(storyboard_raw: dict[str, Any]) -> None:
    no_credit = dataclasses.replace(PHOTO, credit="", licence="写真AC")
    film = _attach(import_storyboard(_with_real_footage(storyboard_raw)), no_credit)

    assert credits(film) == ()


@pytest.fixture
def ws(tmp_path: Path, storyboard_raw: dict[str, Any]) -> Path:
    src = tmp_path / "s.json"
    src.write_text(json.dumps(_with_real_footage(storyboard_raw), ensure_ascii=False), "utf-8")
    ws = tmp_path / "ws"
    cli.main(["--workspace", str(ws), "import", str(src)])
    return ws


def _photo_file(tmp_path: Path) -> Path:
    f = tmp_path / "Cargo ship.JPG"
    f.write_bytes(b"fake jpeg")
    return f


def test_cli_footage_set_copies_file_and_records_licence(ws: Path, tmp_path: Path) -> None:
    code = cli.main(
        [
            "--workspace",
            str(ws),
            "footage",
            "set",
            "1-2-2",
            str(_photo_file(tmp_path)),
            "--source",
            PHOTO.source_url,
            "--licence",
            PHOTO.licence,
            "--credit",
            PHOTO.credit,
        ]
    )

    assert code == 0
    film = load_film(ws)
    assert film is not None
    clip = film.cuts[1].clips[1]
    assert isinstance(clip, FootageClip) and clip.footage is not None
    assert clip.footage.path == "footage/1-2-2.jpg" and (ws / clip.footage.path).exists()
    assert (clip.footage.licence, clip.footage.credit) == (PHOTO.licence, PHOTO.credit)


def test_cli_footage_set_refuses_ai_clip(ws: Path, tmp_path: Path) -> None:
    code = cli.main(
        [
            "--workspace",
            str(ws),
            "footage",
            "set",
            "1-2-1",
            str(_photo_file(tmp_path)),
            "--source",
            "x",
            "--licence",
            "y",
        ]
    )

    assert code == 1
    film = load_film(ws)
    assert film is not None and isinstance(film.cuts[1].clips[0], AiClip)


def test_cli_footage_list_shows_waiting_and_credits(
    ws: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cli.main(["--workspace", str(ws), "footage", "list"])
    assert "1-2-2  waiting" in capsys.readouterr().out
    cli.main(
        [
            "--workspace",
            str(ws),
            "footage",
            "set",
            "1-2-2",
            str(_photo_file(tmp_path)),
            "--source",
            PHOTO.source_url,
            "--licence",
            PHOTO.licence,
            "--credit",
            PHOTO.credit,
        ]
    )
    capsys.readouterr()

    cli.main(["--workspace", str(ws), "footage", "list"])

    out = capsys.readouterr().out
    assert "1-2-2  footage/1-2-2.jpg" in out and "NevinThompson / CC BY-SA 4.0" in out
