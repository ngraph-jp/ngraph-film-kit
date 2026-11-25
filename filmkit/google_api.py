"""Thin wrappers around Google's APIs. The only module that makes network calls.

Auth: the GEMINI_API_KEY environment variable. Cloud Text-to-Speech uses the same key when the
key allows it, and falls back to Application Default Credentials otherwise.
"""

from __future__ import annotations

import os

API_KEY_ENV = "GEMINI_API_KEY"


class MissingApiKey(RuntimeError):
    pass


def api_key() -> str:
    key = os.environ.get(API_KEY_ENV, "").strip()
    if not key:
        raise MissingApiKey(f"set {API_KEY_ENV} (see dev-guides/google-cloud-setup.md)")
    return key


def synthesize(text: str, voice: str) -> bytes:
    """Japanese speech as 24 kHz mono WAV (LINEAR16 includes the WAV header)."""
    from google.cloud import texttospeech

    key = os.environ.get(API_KEY_ENV, "").strip()
    client = (
        texttospeech.TextToSpeechClient(client_options={"api_key": key})
        if key
        else texttospeech.TextToSpeechClient()
    )
    response = client.synthesize_speech(  # pyright: ignore[reportUnknownMemberType]
        input=texttospeech.SynthesisInput(text=text),
        voice=texttospeech.VoiceSelectionParams(language_code=voice[:5], name=voice),
        audio_config=texttospeech.AudioConfig(
            audio_encoding=texttospeech.AudioEncoding.LINEAR16, sample_rate_hertz=24000
        ),
    )
    return response.audio_content
