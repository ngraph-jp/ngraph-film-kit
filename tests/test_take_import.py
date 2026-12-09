import dataclasses
import json
from pathlib import Path
from typing import Any

import pytest

from filmkit import cli
from filmkit.animatic import NotClearedForFinal, build_animatic
from filmkit.checks import Rule, check_film
from filmkit.clips import import_take, media_start, set_take_start
from filmkit.costs import read_ledger
from filmkit.import_storyboard import import_storyboard
from filmkit.model import (
    AiClip,
    ClipId,
    Film,
    Generated,
    Imported,
    Take,
    TakeId,
    TakeUse,
)
from filmkit.store import film_from_dict, film_to_dict, load_film

MP4 = b"\x00\x00\x00\x18ftypmp42"


@pytest.fixture
def film(storyboard_raw: dict[str, Any]) -> Film:
    return import_storyboard(storyboard_raw)


@pytest.fixture
def video(tmp_path: Path) -> Path:
    src = tmp_path / "outside" / "g25.mp4"
    src.parent.mkdir()
    src.write_bytes(MP4)
    return src


def _clip(film: Film, clip_id: str) -> AiClip:
    return next(k for k in film.ai_clips() if k.id == clip_id)


def _import(
    ws: Path, film: Film, video: Path, clip_id: str = "1-1-1", **kw: Any
) -> tuple[Film, Take]:
    args: dict[str, Any] = {
        "source": "Other cut g25 (co-director)",
        "use": TakeUse.REFERENCE,
        "start_sec": 0.5,
        "duration_s": 8.0,
        "resolution": "720p",
        "model": "gemini-omni-1.2-flash",
        "prompt": "Animate this exact photograph",
        "cost_usd": 0.56,
    }
    args.update(kw)
    return import_take(ws, film, ClipId(clip_id), video, **args)


def test_import_copies_the_file_and_records_how_it_was_made(
    film: Film, video: Path, tmp_path: Path
) -> None:
    ws = tmp_path / "ws"

    new, take = _import(ws, film, video)

    assert take.path == "clips/1-1-1/take-001.mp4"
    assert (ws / take.path).read_bytes() == MP4
    assert take.origin == Imported("Other cut g25 (co-director)", TakeUse.REFERENCE, 0.5)
    assert (take.model, take.prompt, take.cost_usd) == (
        "gemini-omni-1.2-flash",
        "Animate this exact photograph",
        0.56,
    )
    assert _clip(new, "1-1-1").chosen == take.id


def test_import_logs_the_cost_once_under_its_own_step(
    film: Film, video: Path, tmp_path: Path
) -> None:
    _import(tmp_path, film, video)

    [entry] = read_ledger(tmp_path)
    assert (entry.step, entry.subject, entry.usd) == ("clip-import", "1-1-1", 0.56)


def test_import_with_no_cost_logs_nothing(film: Film, video: Path, tmp_path: Path) -> None:
    _import(tmp_path, film, video, cost_usd=0.0)

    assert read_ledger(tmp_path) == []


def test_a_second_take_waits_for_choose_unless_asked(
    film: Film, video: Path, tmp_path: Path
) -> None:
    once, first = _import(tmp_path, film, video)
    twice, second = _import(tmp_path, once, video)
    forced, third = _import(tmp_path, twice, video, choose=True)

    assert second.id == "take-002" and _clip(twice, "1-1-1").chosen == first.id
    assert _clip(forced, "1-1-1").chosen == third.id
    assert len(_clip(forced, "1-1-1").takes) == 3


@pytest.mark.parametrize(
    ("clip_id", "kw", "message"),
    [
        ("2-1-1", {}, "not an AI clip"),
        ("1-1-1", {"start_sec": 8.0}, "start"),
        ("1-1-1", {"start_sec": -1.0}, "start"),
    ],
)
def test_import_refuses_bad_input(
    film: Film, video: Path, tmp_path: Path, clip_id: str, kw: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        _import(tmp_path, film, video, clip_id=clip_id, **kw)


def test_import_refuses_a_missing_file(film: Film, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no such file"):
        _import(tmp_path, film, tmp_path / "nope.mp4")


def test_store_round_trip_keeps_the_origin(film: Film, video: Path, tmp_path: Path) -> None:
    new, _ = _import(tmp_path, film, video)

    assert film_from_dict(film_to_dict(new)) == new


def test_takes_saved_before_origins_load_as_generated(film: Film, tmp_path: Path) -> None:
    take = Take(TakeId("take-001"), "clips/1-1-1/take-001.mp4", "p", "m", "720p", 8, 0.56, "t")
    clip = dataclasses.replace(_clip(film, "1-1-1"), takes=(take,), chosen=take.id)
    cuts = tuple(dataclasses.replace(c, clips=(clip,)) if c.id == "1-1" else c for c in film.cuts)
    d = film_to_dict(dataclasses.replace(film, cuts=cuts))
    for k in d["cuts"][0]["clips"][0]["takes"]:
        del k["origin"]

    loaded = film_from_dict(d)

    assert _clip(loaded, "1-1-1").takes[0].origin == Generated()


def test_media_start_skips_the_handle_of_a_generated_take() -> None:
    take = Take(TakeId("take-001"), "p", "", "m", "720p", 8, 0.0, "t")

    assert media_start(take, 6) == 1


def test_media_start_of_an_imported_take_is_its_start() -> None:
    take = Take(
        TakeId("take-001"), "p", "", "m", "720p", 8, 0.0, "t",
        origin=Imported("x", TakeUse.CLEARED, 2.5),
    )  # fmt: skip

    assert media_start(take, 4) == 2.5


def test_animatic_plays_an_imported_take_from_its_start(
    film: Film, video: Path, tmp_path: Path
) -> None:
    new, _ = _import(tmp_path, film, video, start_sec=2.5)

    html = build_animatic(new, draft=True)

    assert 'src="clips/1-1-1/take-001.mp4"' in html
    assert 'data-media-start="2.5"' in html


def test_final_build_refuses_a_reference_take_in_use(
    film: Film, video: Path, tmp_path: Path
) -> None:
    new, _ = _import(tmp_path, film, video)

    build_animatic(new, draft=True)
    with pytest.raises(NotClearedForFinal, match="1-1-1"):
        build_animatic(new, draft=False)


def test_final_build_accepts_cleared_and_unused_reference_takes(
    film: Film, video: Path, tmp_path: Path
) -> None:
    once, cleared = _import(tmp_path, film, video, use=TakeUse.CLEARED)
    twice, _ = _import(tmp_path, once, video)  # reference, not chosen

    assert _clip(twice, "1-1-1").chosen == cleared.id
    build_animatic(twice, draft=False)


def test_check_flags_a_slot_longer_than_what_the_take_has_left(
    film: Film, video: Path, tmp_path: Path
) -> None:
    new, _ = _import(tmp_path, film, video, start_sec=3.0, duration_s=8.0)  # 5 s left, slot 6 s

    issues = [i for i in check_film(new) if i.rule is Rule.TAKE_TOO_SHORT]

    assert [i.subject for i in issues] == ["1-1-1"]


def test_check_passes_when_the_take_covers_the_slot(
    film: Film, video: Path, tmp_path: Path
) -> None:
    new, _ = _import(tmp_path, film, video, start_sec=1.0, duration_s=8.0)

    assert not [i for i in check_film(new) if i.rule is Rule.TAKE_TOO_SHORT]


def test_set_take_start_moves_an_imported_take(film: Film, video: Path, tmp_path: Path) -> None:
    new, take = _import(tmp_path, film, video)

    moved = set_take_start(new, ClipId("1-1-1"), take.id, 1.7)

    assert _clip(moved, "1-1-1").takes[0].origin == Imported(
        "Other cut g25 (co-director)", TakeUse.REFERENCE, 1.7
    )


def test_a_generated_take_can_start_where_it_is_good(film: Film) -> None:
    take = Take(TakeId("take-001"), "p", "", "m", "720p", 8, 0.0, "t")
    clip = dataclasses.replace(_clip(film, "1-1-1"), takes=(take,), chosen=take.id)
    cuts = tuple(dataclasses.replace(c, clips=(clip,)) if c.id == "1-1" else c for c in film.cuts)
    with_take = dataclasses.replace(film, cuts=cuts)
    assert media_start(take, 6) == 1  # the middle: one handle off the front

    moved = set_take_start(with_take, ClipId("1-1-1"), take.id, 0.0)

    first = _clip(moved, "1-1-1").takes[0]
    assert first.origin == Generated(0.0)
    assert media_start(first, 6) == 0
    with pytest.raises(ValueError, match="own speed"):
        set_take_start(with_take, ClipId("1-1-1"), take.id, 0.0, rate=0.5)


def test_cli_take_add_then_choose_with_a_start(
    tmp_path: Path,
    storyboard_raw: dict[str, Any],
    video: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    src = ws / "storyboard.json"
    src.write_text(json.dumps(storyboard_raw, ensure_ascii=False), "utf-8")
    cli.main(["--workspace", str(ws), "import", str(src)])

    def info(_path: Path) -> tuple[float, str]:
        return 8.0, "720p"

    monkeypatch.setattr(cli, "video_info", info)

    code = cli.main(
        ["--workspace", str(ws), "take", "add", "1-1-1", str(video),
         "--source", "Other cut g25", "--use", "reference", "--start", "0.5",
         "--model", "gemini-omni-1.2-flash", "--prompt", "Animate", "--cost-usd", "0.56"]
    )  # fmt: skip
    assert code == 0
    assert cli.main(["--workspace", str(ws), "choose", "1-1-1", "take-001", "--start", "1.2"]) == 0

    film = load_film(ws)
    assert film is not None
    take = _clip(film, "1-1-1").takes[0]
    assert take.origin == Imported("Other cut g25", TakeUse.REFERENCE, 1.2)
    assert (take.duration_s, take.resolution) == (8.0, "720p")
    assert cli.main(["--workspace", str(ws), "animatic", "--final"]) == 1


def test_a_slowed_take_lasts_longer_and_plays_at_its_rate(
    film: Film, video: Path, tmp_path: Path
) -> None:
    new, _ = _import(tmp_path, film, video, start_sec=0.0, duration_s=4.0, rate=0.5)  # 8 s left

    html = build_animatic(new, draft=True)

    assert 'data-playback-rate="0.5"' in html
    assert not [i for i in check_film(new) if i.rule is Rule.TAKE_TOO_SHORT]  # slot 6 s


def test_a_take_at_normal_speed_has_no_rate_attribute(
    film: Film, video: Path, tmp_path: Path
) -> None:
    new, _ = _import(tmp_path, film, video)

    assert "data-playback-rate" not in build_animatic(new, draft=True)


@pytest.mark.parametrize("rate", [0.05, 11.0, 0.0])
def test_import_refuses_a_rate_hyperframes_cant_play(
    film: Film, video: Path, tmp_path: Path, rate: float
) -> None:
    with pytest.raises(ValueError, match="rate"):
        _import(tmp_path, film, video, rate=rate)


def test_set_take_start_can_change_the_rate(film: Film, video: Path, tmp_path: Path) -> None:
    new, take = _import(tmp_path, film, video)

    moved = set_take_start(new, ClipId("1-1-1"), take.id, 1.0, rate=0.8)

    origin = _clip(moved, "1-1-1").takes[0].origin
    assert isinstance(origin, Imported) and (origin.start_sec, origin.rate) == (1.0, 0.8)


def test_a_started_generated_take_survives_saving(film: Film) -> None:
    take = Take(TakeId("take-001"), "p", "", "m", "720p", 8, 0.0, "t", Generated(0.5))
    clip = dataclasses.replace(_clip(film, "1-1-1"), takes=(take,), chosen=take.id)
    cuts = tuple(dataclasses.replace(c, clips=(clip,)) if c.id == "1-1" else c for c in film.cuts)
    with_take = dataclasses.replace(film, cuts=cuts)

    assert film_from_dict(film_to_dict(with_take)) == with_take
