from pathlib import Path
from typing import Any

import pytest

from filmkit.costs import tts_cost
from filmkit.elevenlabs_api import ElevenLabsVoice, parse_voice, pcm_to_wav, request_for
from filmkit.narration import wav_seconds


def test_parse_voice_reads_model_and_voice_id() -> None:
    assert parse_voice("elevenlabs:eleven_v4:abc123") == ElevenLabsVoice("eleven_v4", "abc123")


def test_parse_voice_ignores_google_voices() -> None:
    assert parse_voice("ja-JP-Chirp3-HD-Aoede") is None


@pytest.mark.parametrize(
    "bad", ["elevenlabs:", "elevenlabs:eleven_v4", "elevenlabs::abc", "elevenlabs:m:"]
)
def test_parse_voice_rejects_incomplete_names(bad: str) -> None:
    with pytest.raises(ValueError):
        parse_voice(bad)


def test_pcm_to_wav_wraps_16_bit_mono() -> None:
    pcm = b"\x00\x00" * 24000 * 2

    assert wav_seconds(pcm_to_wav(pcm, 24000)) == pytest.approx(2.0)


def test_request_sets_japanese_for_models_that_take_a_language() -> None:
    url, body = request_for(ElevenLabsVoice("eleven_v4", "abc"), "こんにちは。")

    assert url == "https://api.elevenlabs.io/v1/text-to-speech/abc?output_format=pcm_24000"
    assert body == {"text": "こんにちは。", "model_id": "eleven_v4", "language_code": "ja"}


def test_request_leaves_out_language_for_multilingual_v2() -> None:
    _, body = request_for(ElevenLabsVoice("eleven_multilingual_v2", "abc"), "こんにちは。")

    assert "language_code" not in body


def test_tts_cost_for_elevenlabs_uses_the_api_list_price() -> None:
    assert tts_cost("elevenlabs:eleven_v4:abc", 1000) == pytest.approx(0.08)


def test_voices_url_asks_for_default_voices() -> None:
    from filmkit.elevenlabs_api import voices_url

    assert "voice_type=default" in voices_url()


def test_voice_lines_give_a_ready_voice_setting() -> None:
    from filmkit.elevenlabs_api import voice_lines

    voices: list[dict[str, Any]] = [
        {"voice_id": "Xb7", "name": "Alice", "labels": {"gender": "female", "accent": "british"}},
        {"voice_id": "nPc", "name": "Brian", "labels": {}},
    ]

    assert voice_lines(voices, "eleven_v4") == [
        "Alice (female, british): elevenlabs:eleven_v4:Xb7",
        "Brian: elevenlabs:eleven_v4:nPc",
    ]


def test_cli_voices_lists_elevenlabs_voices(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from filmkit import cli, elevenlabs_api

    voices: list[dict[str, Any]] = [{"voice_id": "Xb7", "name": "Alice", "labels": {}}]
    monkeypatch.setattr(elevenlabs_api, "list_voices", lambda: voices)

    assert cli.main(["--workspace", str(tmp_path), "voices", "elevenlabs"]) == 0
    assert "Alice: elevenlabs:eleven_v4:Xb7" in capsys.readouterr().out
