import dataclasses
import json
from pathlib import Path
from typing import Any

import pytest

from filmkit import cli
from filmkit.animatic import build_animatic
from filmkit.checks import Rule, check_film
from filmkit.import_storyboard import import_storyboard
from filmkit.model import AiClip, Film, Gate, Keyframe, MusicCue, MusicUse, Narration, Style
from filmkit.narration import text_hash
from filmkit.status import Step, next_step
from filmkit.store import load_film, save_film
from filmkit.timeline import film_length
from tests.fakes import FakeSpeech


def _unnarrated(film: Film) -> Film:
    return dataclasses.replace(film, settings=dataclasses.replace(film.settings, narrated=False))


def _voiced(film: Film, sec: float = 30.0) -> Film:
    cuts = tuple(
        dataclasses.replace(c, voiced=Narration(text_hash(c.narration), f"audio/{c.id}.wav", sec))
        for c in film.cuts
    )
    return dataclasses.replace(film, cuts=cuts)


def _ready_for_animatic_approval(film: Film) -> Film:
    cuts = tuple(
        dataclasses.replace(
            c,
            clips=tuple(
                dataclasses.replace(k, image_prompt="p", keyframe=Keyframe("k.png"))
                if isinstance(k, AiClip)
                else k
                for k in c.clips
            ),
        )
        for c in film.cuts
    )
    return dataclasses.replace(
        film,
        cuts=cuts,
        style=Style("look", "no text"),
        approvals=frozenset({Gate.STYLE, Gate.ANIMATIC}),
    )


def test_films_are_narrated_by_default(storyboard_raw: dict[str, Any]) -> None:
    assert import_storyboard(storyboard_raw).settings.narrated is True


def test_unnarrated_film_skips_the_narration_step(storyboard_raw: dict[str, Any]) -> None:
    film = _ready_for_animatic_approval(import_storyboard(storyboard_raw))
    assert next_step(film) is Step.NARRATION

    assert next_step(_unnarrated(film)) is Step.CLIPS


def test_unnarrated_film_keeps_planned_lengths_despite_old_voice(
    storyboard_raw: dict[str, Any],
) -> None:
    film = _voiced(import_storyboard(storyboard_raw))
    planned = float(sum(c.planned_sec for c in film.cuts))
    assert film_length(film) > planned

    assert film_length(_unnarrated(film)) == planned


def test_unnarrated_animatic_has_no_voice_subtitles_or_ducking(
    storyboard_raw: dict[str, Any],
) -> None:
    music = MusicCue("music/m.mp3", MusicUse.REFERENCE, "test", 0.0, 0.0, 600.0)
    film = dataclasses.replace(_voiced(import_storyboard(storyboard_raw), 2.0), music=(music,))

    html = build_animatic(_unnarrated(film), draft=True)

    assert 'id="vo-' not in html
    assert 'class="clip sub"' not in html
    assert '"v": 0.3' not in html


def test_unnarrated_film_skips_the_narration_speed_check(storyboard_raw: dict[str, Any]) -> None:
    raw = json.loads(json.dumps(storyboard_raw))
    raw["cuts"][0]["narration"] = "あ" * 200
    film = import_storyboard(raw)
    assert any(i.rule is Rule.NARRATION_TOO_FAST for i in check_film(film))

    assert not any(i.rule is Rule.NARRATION_TOO_FAST for i in check_film(_unnarrated(film)))


def test_store_round_trips_narrated_setting(tmp_path: Path, storyboard_raw: dict[str, Any]) -> None:
    film = _unnarrated(import_storyboard(storyboard_raw))

    save_film(tmp_path, film)

    assert load_film(tmp_path) == film


@pytest.fixture
def ws(tmp_path: Path, storyboard_raw: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> Path:
    src = tmp_path / "s.json"
    src.write_text(json.dumps(storyboard_raw, ensure_ascii=False), "utf-8")
    cli.main(["--workspace", str(tmp_path), "import", str(src)])
    monkeypatch.setattr(cli, "speech_engine", lambda: FakeSpeech())
    return tmp_path


@pytest.mark.parametrize("value", ["false", "off", "no", "0"])
def test_cli_set_narrated_off(ws: Path, value: str) -> None:
    assert cli.main(["--workspace", str(ws), "set", "narrated", value]) == 0

    film = load_film(ws)
    assert film is not None and film.settings.narrated is False


def test_cli_set_narrated_rejects_other_words(ws: Path) -> None:
    assert cli.main(["--workspace", str(ws), "set", "narrated", "maybe"]) == 1


def test_cli_narrate_refuses_unnarrated_film(ws: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cli.main(["--workspace", str(ws), "set", "voice", "ja-JP-Chirp3-HD-Aoede"])
    cli.main(["--workspace", str(ws), "set", "narrated", "false"])

    assert cli.main(["--workspace", str(ws), "narrate"]) == 1

    film = load_film(ws)
    assert film is not None and all(c.voiced is None for c in film.cuts)
    assert "no narration" in capsys.readouterr().out


def test_turning_off_review_labels_keeps_the_subtitles(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(storyboard_raw)
    film = dataclasses.replace(
        film, settings=dataclasses.replace(film.settings, review_labels=False)
    )

    html = build_animatic(film, draft=True).split("</style>")[1]

    assert "draftlabel" not in html and 'class="clip sub"' in html
