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
