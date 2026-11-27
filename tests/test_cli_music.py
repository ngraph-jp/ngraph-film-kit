import json
from pathlib import Path
from typing import Any

import pytest

from filmkit import cli
from filmkit.model import MusicUse
from filmkit.store import load_film


@pytest.fixture
def ws(tmp_path: Path, storyboard_raw: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> Path:
    src = tmp_path / "s.json"
    src.write_text(json.dumps(storyboard_raw, ensure_ascii=False), "utf-8")
    ws = tmp_path / "ws"
    cli.main(["--workspace", str(ws), "import", str(src)])

    def fake_seconds(path: Path) -> float:
        return 102.1

    monkeypatch.setattr(cli, "audio_seconds", fake_seconds)
    return ws


def _song(tmp_path: Path) -> Path:
    song = tmp_path / "唄1.m4a"
    song.write_bytes(b"fake audio")
    return song


def test_music_add_copies_file_and_records_cue(ws: Path, tmp_path: Path) -> None:
    code = cli.main(
        [
            "--workspace",
            str(ws),
            "music",
            "add",
            str(_song(tmp_path)),
            "--use",
            "reference",
            "--source",
            "Suno, made by the director",
            "--at",
            "4",
            "--from",
            "1.5",
        ]
    )

    assert code == 0
    film = load_film(ws)
    assert film is not None
    [cue] = film.music
    assert cue.path == "music/唄1.m4a" and (ws / cue.path).exists()
    assert (cue.use, cue.at_sec, cue.from_sec, cue.file_sec) == (
        MusicUse.REFERENCE,
        4.0,
        1.5,
        102.1,
    )


def test_music_needs_use_and_source(ws: Path, tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        cli.main(["--workspace", str(ws), "music", "add", str(_song(tmp_path))])


def test_music_list_and_clear(ws: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cli.main(
        [
            "--workspace",
            str(ws),
            "music",
            "add",
            str(_song(tmp_path)),
            "--use",
            "reference",
            "--source",
            "Suno",
        ]
    )
    capsys.readouterr()

    cli.main(["--workspace", str(ws), "music", "list"])
    assert "reference" in capsys.readouterr().out

    cli.main(["--workspace", str(ws), "music", "clear"])
    film = load_film(ws)
    assert film is not None and film.music == ()


def test_final_animatic_with_reference_music_is_refused(
    ws: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cli.main(
        [
            "--workspace",
            str(ws),
            "music",
            "add",
            str(_song(tmp_path)),
            "--use",
            "reference",
            "--source",
            "Suno",
        ]
    )

    assert cli.main(["--workspace", str(ws), "animatic", "--final"]) == 1
    assert "can't go in the final film" in capsys.readouterr().out


def test_music_add_takes_its_fades_for_a_splice(ws: Path, tmp_path: Path) -> None:
    base = ["--workspace", str(ws), "music", "add", str(_song(tmp_path))]
    cli.main(
        [*base, "--use", "reference", "--source", "Suno", "--fade-in", "0", "--fade-out", "0.08"]
    )

    film = load_film(ws)
    assert film is not None
    [cue] = film.music
    assert (cue.fade_in, cue.fade_out) == (0.0, 0.08)


def test_music_add_keeps_the_usual_fades_by_default(ws: Path, tmp_path: Path) -> None:
    cli.main(
        [
            "--workspace",
            str(ws),
            "music",
            "add",
            str(_song(tmp_path)),
            "--use",
            "reference",
            "--source",
            "Suno",
        ]
    )

    film = load_film(ws)
    assert film is not None
    [cue] = film.music
    assert (cue.fade_in, cue.fade_out) == (2.0, 3.0)
