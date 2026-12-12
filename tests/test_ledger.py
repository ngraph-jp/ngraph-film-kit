from pathlib import Path
from typing import Any

import pytest

from filmkit import ledger as lg
from filmkit.cli import main
from filmkit.import_storyboard import import_storyboard
from filmkit.store import save_film


def test_a_time_finds_the_cut_and_clip_playing(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(storyboard_raw)

    assert lg.locate(film, 0) == ("1-1", "1-1-1")
    assert lg.locate(film, lg.parse_time("0:08")) == ("1-2", "1-2-1")
    assert lg.locate(film, lg.parse_time("0:14")) == ("1-2", "1-2-2")
    assert lg.locate(film, 20) == ("2-1", "2-1-1")
    with pytest.raises(lg.LedgerError):
        lg.locate(film, 27)


def test_times_read_as_the_director_writes_them() -> None:
    assert lg.parse_time("3:40") == 220
    assert lg.parse_time("3:40.5") == 220.5
    assert lg.parse_time("1:02:03") == 3723
    assert lg.parse_time("75") == 75
    with pytest.raises(lg.LedgerError):
        lg.parse_time("3分40秒")


def test_a_change_goes_from_words_to_seen_on_screen(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(storyboard_raw)
    led = lg.add(lg.Ledger(), "0:14 の映像、暗い", film, "0:14", "v7")
    c = led.get(1)
    assert (c.state, c.cut, c.clip, c.watched) == (lg.State.OPEN, "1-2", "1-2-2", "v7")

    with pytest.raises(lg.LedgerError, match="no decision"):
        lg.made(led, (1,), "v8")
    led = lg.decide(led, 1, "明るくする")
    with pytest.raises(lg.LedgerError, match="not in a version"):
        lg.seen(led, (1,), "v8")
    led = lg.made(led, (1,), "v8")
    assert led.get(1).state is lg.State.MADE
    assert lg.to_check(led, "v8") == (led.get(1),)

    led = lg.seen(led, (1,), "v8")
    assert led.get(1).state is lg.State.SEEN
    assert lg.to_check(led, "v8") == ()


def test_made_is_not_seen_until_the_render_shows_it() -> None:
    led = lg.add(lg.Ledger(), "札の字が小さい", None, None, None)
    led = lg.made(lg.decide(led, 1, "札の字を大きく"), (1,), "v9")

    led = lg.reopen(led, 1, "まだ小さい")

    c = led.get(1)
    assert c.state is lg.State.DECIDED
    assert c.notes == ("v9: まだ小さい",)


def test_options_wait_for_the_directors_choice() -> None:
    led = lg.add(lg.Ledger(), "五つの戦略の見せ方が退屈", None, None, None)
    led = lg.decide(led, 1, "見せ方を作り直す", ("options",))
    assert led.get(1).state is lg.State.CHOOSING
    with pytest.raises(lg.LedgerError, match="at least two"):
        lg.show_options(led, 1, ("a.png",))

    led = lg.show_options(led, 1, ("a.png", "b.png", "c.png"))
    with pytest.raises(lg.LedgerError, match="choose"):
        lg.made(led, (1,), "v10")
    led = lg.choose(led, 1, "Bがいい")

    assert led.get(1).state is lg.State.DECIDED
    assert lg.made(led, (1,), "v10").get(1).state is lg.State.MADE


def test_needs_are_from_a_fixed_list() -> None:
    led = lg.add(lg.Ledger(), "x", None, None, None)
    with pytest.raises(lg.LedgerError):
        lg.decide(led, 1, "y", ("budget",))


def test_the_ledger_keeps_words_and_rules(tmp_path: Path) -> None:
    led = lg.add(lg.Ledger(lang="ja"), "和紙から地図への場面転換がださい", None, "1:05", "v8")
    led = lg.decide(led, 1, "水にそのまま入る", ("money",))
    led = lg.add_rule(led, "どんどん進む方向にしないといけない", "前の映像の向きを次も続ける", 1)

    path = lg.save(tmp_path, led)

    assert path.name == "修正台帳.md"
    text = path.read_text("utf-8")
    assert "和紙から地図への場面転換がださい" in text
    assert "費用が要る" in text
    assert "前の映像の向きを次も続ける" in text
    assert "| v8 1:05 |" in text
    assert lg.load(tmp_path) == led


def test_a_note_that_sets_a_rule_is_decided_by_it() -> None:
    led = lg.add(lg.Ledger(), "場面が変わるとき、前の向きを続けて", None, None, "v1")

    led = lg.add_rule(led, "場面が変わるとき、前の向きを続けて", "前の映像の向きを次も続ける", 1)

    assert led.get(1).decision == "rule 1: 前の映像の向きを次も続ける"
    assert led.get(1).state is lg.State.DECIDED


def test_change_commands_and_status(
    tmp_path: Path, storyboard_raw: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    save_film(tmp_path, import_storyboard(storyboard_raw))
    ws = ["--workspace", str(tmp_path)]

    assert (
        main([*ws, "change", "add", "0:20 の図、数字が小さい", "--at", "0:20", "--watched", "v1"])
        == 0
    )
    assert "cut 2-1" in capsys.readouterr().out
    assert main([*ws, "change", "made", "1", "--in", "v2"]) == 1
    assert main([*ws, "change", "decide", "1", "数字を大きく"]) == 0
    assert main([*ws, "change", "made", "1", "--in", "v2"]) == 0
    capsys.readouterr()

    assert main([*ws, "change", "check", "--in", "v2"]) == 0
    out = capsys.readouterr().out
    assert "#1 数字を大きく" in out and "now 0:19–0:27, sheet page 1" in out

    main([*ws, "status"])
    assert "1 to check on screen" in capsys.readouterr().out
    assert (tmp_path / "CHANGE_LOG.md").exists()
