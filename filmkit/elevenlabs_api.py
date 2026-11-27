"""ElevenLabs text-to-speech: voices named `elevenlabs:<model id>:<voice id>` in film settings.

Free-plan audio may not be used commercially; a delivered film needs a paid (Starter+) plan.
"""

from __future__ import annotations

import io
import json
import os
import urllib.request
import wave
from dataclasses import dataclass
from typing import Any

API_KEY_ENV = "ELEVENLABS_API_KEY"
PREFIX = "elevenlabs:"
SAMPLE_RATE = 24000  # pcm_24000: 44.1 kHz PCM/WAV needs the Pro plan
BASE_URL = "https://api.elevenlabs.io/v1/text-to-speech"
MODELS_WITHOUT_LANGUAGE_CODE = {"eleven_multilingual_v2"}
TIMEOUT_SEC = 120


@dataclass(frozen=True)
class ElevenLabsVoice:
    model_id: str
    voice_id: str


def parse_voice(voice: str) -> ElevenLabsVoice | None:
    if not voice.startswith(PREFIX):
        return None
    parts = voice[len(PREFIX) :].split(":")
    if len(parts) != 2 or not all(parts):
        raise ValueError(
            f"ElevenLabs voices are written {PREFIX}<model id>:<voice id>, not {voice!r}"
        )
    return ElevenLabsVoice(parts[0], parts[1])


def pcm_to_wav(pcm: bytes, rate: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def request_for(voice: ElevenLabsVoice, text: str) -> tuple[str, dict[str, Any]]:
    body: dict[str, Any] = {"text": text, "model_id": voice.model_id}
    if voice.model_id not in MODELS_WITHOUT_LANGUAGE_CODE:
        body["language_code"] = "ja"
    return f"{BASE_URL}/{voice.voice_id}?output_format=pcm_{SAMPLE_RATE}", body


class MissingApiKey(RuntimeError):
    pass


def api_key() -> str:
    key = os.environ.get(API_KEY_ENV, "").strip()
    if not key:
        raise MissingApiKey(f"set {API_KEY_ENV} in your shell profile")
    return key


def synthesize(text: str, voice: str) -> bytes:
    """Japanese speech as 24 kHz mono WAV."""
    parsed = parse_voice(voice)
    if parsed is None:
        raise ValueError(f"not an ElevenLabs voice: {voice!r}")
    url, body = request_for(parsed, text)
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"xi-api-key": api_key(), "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT_SEC) as resp:
        return pcm_to_wav(resp.read(), SAMPLE_RATE)


DEFAULT_MODEL = "eleven_v4"


def voices_url() -> str:
    return "https://api.elevenlabs.io/v2/voices?page_size=100&voice_type=default"


def voice_lines(voices: list[dict[str, Any]], model_id: str) -> list[str]:
    lines: list[str] = []
    for v in voices:
        labels: dict[str, str] = v.get("labels") or {}
        traits = ", ".join(labels[k] for k in ("gender", "accent", "age") if labels.get(k))
        name = f"{v['name']} ({traits})" if traits else str(v["name"])
        lines.append(f"{name}: {PREFIX}{model_id}:{v['voice_id']}")
    return lines


def list_voices() -> list[dict[str, Any]]:
    """ElevenLabs' default voices (Voice Library voices can't be used through the API on Free)."""
    req = urllib.request.Request(voices_url(), headers={"xi-api-key": api_key()})
    with urllib.request.urlopen(req, timeout=TIMEOUT_SEC) as resp:
        voices: list[dict[str, Any]] = json.loads(resp.read())["voices"]
    return voices
