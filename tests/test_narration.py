import dataclasses
import json
from pathlib import Path
from typing import Any

import pytest

from filmkit.costs import read_ledger
from filmkit.import_storyboard import import_storyboard
from filmkit.model import Film, Settings
from filmkit.narration import NoVoiceChosen, narrate, sample_voices, wav_seconds
from filmkit.timeline import cut_length
from tests.fakes import FakeSpeech, make_wav


def _film(raw: dict[str, Any]) -> Film:
    film = import_storyboard(raw)
    return dataclasses.replace(film, settings=Settings(voice="ja-JP-Chirp3-HD-Aoede"))


def test_wav_seconds() -> None:
    assert wav_seconds(make_wav(2.5)) == pytest.approx(2.5)


def test_narrate_voices_each_spoken_cut_and_logs_cost(
    tmp_path: Path, storyboard_raw: dict[str, Any]
) -> None:
    speech = FakeSpeech()

    film = narrate(tmp_path, _film(storyboard_raw), speech)

    assert [t for t, _ in speech.calls] == ["人は手を動かした。", "東京から2時間51分。"]
    assert film.cuts[0].voiced is None  # stage note only, nothing to say
    voiced = film.cuts[1].voiced
    assert voiced is not None
    assert (tmp_path / voiced.audio).exists()
    assert voiced.audio == "audio/1-2.wav"
    ledger = read_ledger(tmp_path)
    assert [e.subject for e in ledger] == ["1-2", "2-1"]
    assert ledger[0].units == 9
    assert ledger[0].usd > 0


def test_long_narration_extends_the_cut(tmp_path: Path, storyboard_raw: dict[str, Any]) -> None:
    storyboard_raw["cuts"][1]["narration"] = "あ" * 70  # 14 s at 5 chars/s
    film = narrate(tmp_path, _film(storyboard_raw), FakeSpeech())

    assert cut_length(film.cuts[1], film.settings) == pytest.approx(14.6)


def test_only_changed_lines_are_redone(tmp_path: Path, storyboard_raw: dict[str, Any]) -> None:
    film = narrate(tmp_path, _film(storyboard_raw), FakeSpeech())
    film = dataclasses.replace(
        film,
        cuts=(
            film.cuts[0],
            dataclasses.replace(film.cuts[1], narration="新しい文。"),
            film.cuts[2],
        ),
    )
    speech = FakeSpeech()

    narrate(tmp_path, film, speech)

    assert [t for t, _ in speech.calls] == ["新しい文。"]


def test_narrate_needs_a_voice(tmp_path: Path, storyboard_raw: dict[str, Any]) -> None:
    with pytest.raises(NoVoiceChosen):
        narrate(tmp_path, import_storyboard(storyboard_raw), FakeSpeech())


def test_sample_voices_writes_one_file_per_voice(
    tmp_path: Path, storyboard_raw: dict[str, Any]
) -> None:
    paths = sample_voices(tmp_path, import_storyboard(storyboard_raw), ["v-a", "v-b"], FakeSpeech())

    assert [p.name for p in paths] == ["v-a.wav", "v-b.wav"]
    assert len(read_ledger(tmp_path)) == 2
    assert json.loads((tmp_path / "costs.jsonl").read_text().splitlines()[0])["step"] == "narration"


def test_sample_voices_can_read_given_text(tmp_path: Path, storyboard_raw: dict[str, Any]) -> None:
    speech = FakeSpeech()

    sample_voices(tmp_path, import_storyboard(storyboard_raw), ["v-a"], speech, text="長い文。")

    assert speech.calls == [("長い文。", "v-a")]


def test_changing_the_voice_redoes_every_line(
    tmp_path: Path, storyboard_raw: dict[str, Any]
) -> None:
    film = narrate(tmp_path, _film(storyboard_raw), FakeSpeech())
    film = dataclasses.replace(
        film, settings=dataclasses.replace(film.settings, voice="elevenlabs:eleven_v4:abc")
    )
    speech = FakeSpeech()

    film = narrate(tmp_path, film, speech)

    assert [v for _, v in speech.calls] == ["elevenlabs:eleven_v4:abc"] * 2
    assert film.cuts[1].voiced is not None
    assert film.cuts[1].voiced.voice == "elevenlabs:eleven_v4:abc"


def test_sample_file_names_have_no_colons(tmp_path: Path, storyboard_raw: dict[str, Any]) -> None:
    paths = sample_voices(
        tmp_path, _film(storyboard_raw), ["elevenlabs:eleven_v4:abc"], FakeSpeech()
    )

    assert paths[0].name == "elevenlabs_eleven_v4_abc.wav"
