import dataclasses
import json
from pathlib import Path
from typing import Any

import pytest

from filmkit import cli
from filmkit.animatic import build_animatic
from filmkit.clips import (
    HANDLE_SEC,
    NoKeyframe,
    choose_take,
    estimate_clips,
    head_trim,
    make_clips,
    take_seconds,
)
from filmkit.costs import read_ledger
from filmkit.import_storyboard import import_storyboard
from filmkit.model import AiClip, ClipId, Film, Keyframe, Style, TakeId
from filmkit.store import load_film
from tests.fakes import FakeVideos


def test_take_has_a_handle_at_each_end() -> None:
    assert HANDLE_SEC == 1
    assert take_seconds(6) == 8


def test_take_length_stays_within_the_models_limits() -> None:
    assert take_seconds(1) == 3
    assert take_seconds(14) == 15
    assert take_seconds(20) == 15


def test_head_trim_skips_the_start_handle() -> None:
    assert head_trim(8, 6) == 1
    assert head_trim(15, 14) == 0.5  # clamped take: the spare time is split
    assert head_trim(8, 9) == 0  # cut grew past the take: start at the top


def _with_keyframes(film: Film, ids: set[str]) -> Film:
    def update(k: Any) -> Any:
        if isinstance(k, AiClip) and k.id in ids:
            return dataclasses.replace(k, keyframe=Keyframe(f"clips/{k.id}/keyframe-001.png"))
        return k

    cuts = tuple(dataclasses.replace(c, clips=tuple(update(k) for k in c.clips)) for c in film.cuts)
    return dataclasses.replace(film, cuts=cuts, style=Style("Quiet light", "no text"))


@pytest.fixture
def film(storyboard_raw: dict[str, Any]) -> Film:
    return _with_keyframes(import_storyboard(storyboard_raw), {"1-1-1", "1-2-2"})


def _clip(film: Film, clip_id: str) -> AiClip:
    return next(k for k in film.ai_clips() if k.id == clip_id)


def test_estimate_counts_the_handles(film: Film) -> None:
    secs = take_seconds(_clip(film, "1-1-1").planned_sec)

    count, seconds, usd = estimate_clips(film, (ClipId("1-1-1"),), "720p")

    assert (count, seconds) == (1, secs)
    assert usd == pytest.approx(0.070 * secs)


def test_make_clips_saves_a_take_logs_its_cost_and_uses_the_first(
    film: Film, tmp_path: Path
) -> None:
    videos = FakeVideos()

    new, failed = make_clips(tmp_path, film, (ClipId("1-1-1"),), videos, "720p")

    clip = _clip(new, "1-1-1")
    assert failed == {}
    assert [t.id for t in clip.takes] == ["take-001"] and clip.chosen == "take-001"
    take = clip.takes[0]
    assert take.path == "clips/1-1-1/take-001.mp4" and (tmp_path / take.path).exists()
    assert take.duration_s == take_seconds(clip.planned_sec) and take.resolution == "720p"
    assert videos.calls[0][2] == tmp_path / "clips/1-1-1/keyframe-001.png"
    assert videos.calls[0][3] == take.duration_s
    [entry] = read_ledger(tmp_path)
    assert entry.step == "clips" and entry.subject == "1-1-1" and entry.usd == take.cost_usd


def test_a_second_take_is_kept_but_not_chosen(film: Film, tmp_path: Path) -> None:
    once, _ = make_clips(tmp_path, film, (ClipId("1-1-1"),), FakeVideos(), "720p")
    twice, _ = make_clips(tmp_path, once, (ClipId("1-1-1"),), FakeVideos(), "720p")

    clip = _clip(twice, "1-1-1")
    assert [t.id for t in clip.takes] == ["take-001", "take-002"]
    assert clip.chosen == "take-001"


def test_a_failed_call_is_reported_and_costs_nothing(film: Film, tmp_path: Path) -> None:
    new, failed = make_clips(
        tmp_path, film, (ClipId("1-1-1"), ClipId("1-2-2")), FakeVideos(fail={"1-2-2"}), "720p"
    )

    assert set(failed) == {"1-2-2"}
    assert _clip(new, "1-2-2").takes == ()
    assert [e.subject for e in read_ledger(tmp_path)] == ["1-1-1"]


def test_a_clip_needs_its_key_frame_first(film: Film, tmp_path: Path) -> None:
    with pytest.raises(NoKeyframe):
        make_clips(tmp_path, film, (ClipId("1-2-1"),), FakeVideos(), "720p")


def test_choose_take(film: Film, tmp_path: Path) -> None:
    once, _ = make_clips(tmp_path, film, (ClipId("1-1-1"),), FakeVideos(), "720p")
    twice, _ = make_clips(tmp_path, once, (ClipId("1-1-1"),), FakeVideos(), "720p")

    assert _clip(choose_take(twice, "1-1-1", "take-002"), "1-1-1").chosen == "take-002"
    with pytest.raises(ValueError):
        choose_take(twice, "1-1-1", "take-009")


def test_animatic_starts_the_take_after_its_handle(film: Film, tmp_path: Path) -> None:
    new, _ = make_clips(tmp_path, film, (ClipId("1-1-1"),), FakeVideos(), "720p")

    html = build_animatic(new, draft=True)

    assert '<video id="slot-1-1-1"' in html
    assert f'data-media-start="{HANDLE_SEC}"' in html


@pytest.fixture
def ws(tmp_path: Path, storyboard_raw: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> Path:
    src = tmp_path / "s.json"
    src.write_text(json.dumps(storyboard_raw, ensure_ascii=False), "utf-8")
    cli.main(["--workspace", str(tmp_path), "import", str(src)])
    cli.main(["--workspace", str(tmp_path), "style", "--look", "Quiet light", "--avoid", "no text"])
    monkeypatch.setattr(cli, "image_engine", lambda: _fake_images())
    cli.main(["--workspace", str(tmp_path), "keyframe", "1-1-1"])
    return tmp_path


def _fake_images() -> Any:
    from tests.fakes import FakeImages

    return FakeImages()


def test_cli_clip_estimate_spends_nothing(
    ws: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    videos = FakeVideos()
    monkeypatch.setattr(cli, "video_engine", lambda: videos)
    capsys.readouterr()

    assert cli.main(["--workspace", str(ws), "clip", "1-1-1", "--estimate"]) == 0

    assert "1 clips" in capsys.readouterr().out
    assert videos.calls == []


def test_cli_clip_then_choose(ws: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "video_engine", lambda: FakeVideos())

    assert cli.main(["--workspace", str(ws), "clip", "1-1-1"]) == 0
    assert cli.main(["--workspace", str(ws), "clip", "1-1-1"]) == 0
    assert cli.main(["--workspace", str(ws), "choose", "1-1-1", "take-002"]) == 0

    film = load_film(ws)
    assert film is not None and _clip(film, "1-1-1").chosen == TakeId("take-002")
    assert 'src="clips/1-1-1/take-002.mp4"' in (ws / "index.html").read_text("utf-8")


def test_cli_clip_refuses_a_clip_without_a_key_frame(
    ws: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "video_engine", lambda: FakeVideos())

    assert cli.main(["--workspace", str(ws), "clip", "1-2-1"]) == 1


def test_the_preview_model_is_priced_like_omni_flash() -> None:
    from filmkit.costs import video_cost

    assert video_cost("gemini-omni-flash-preview", "720p", 10) == 0.7


def test_each_take_is_handed_on_as_it_lands(film: Film, tmp_path: Path) -> None:
    saved: list[Film] = []

    make_clips(
        tmp_path,
        film,
        (ClipId("1-1-1"), ClipId("1-2-2")),
        FakeVideos(fail={"1-2-2"}),
        "720p",
        on_take=saved.append,
    )

    assert len(saved) == 1
    assert [t.id for t in _clip(saved[0], "1-1-1").takes] == ["take-001"]


def test_cli_keeps_finished_takes_when_a_batch_is_cut_short(
    ws: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cli.main(["--workspace", str(ws), "keyframe", "1-2-2"])
    videos = FakeVideos()

    def generate(prompt: str, model: str, keyframe: Path, seconds: int, res: str) -> bytes:
        if "1-2-2" in str(keyframe):
            raise KeyboardInterrupt  # the batch is stopped while this clip is still running
        return videos(prompt, model, keyframe, seconds, res)

    monkeypatch.setattr(cli, "video_engine", lambda: generate)

    with pytest.raises(KeyboardInterrupt):
        cli.main(["--workspace", str(ws), "clip", "1-1-1", "1-2-2", "--workers", "1"])

    film = load_film(ws)
    assert film is not None and [t.id for t in _clip(film, "1-1-1").takes] == ["take-001"]
