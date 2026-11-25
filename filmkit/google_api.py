# pyright: basic
# (The Google SDKs are only partly typed; this module is the network boundary.)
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
    response = client.synthesize_speech(
        input=texttospeech.SynthesisInput(text=text),
        voice=texttospeech.VoiceSelectionParams(language_code=voice[:5], name=voice),
        audio_config=texttospeech.AudioConfig(
            audio_encoding=texttospeech.AudioEncoding.LINEAR16, sample_rate_hertz=24000
        ),
    )
    return response.audio_content


def generate_image(prompt: str, model: str) -> bytes:
    """One 16:9 still at 2K through the Interactions API."""
    import base64

    from google import genai
    from google.genai.interactions import Interaction

    client = genai.Client(api_key=api_key())
    interaction = client.interactions.create(
        model=model,
        input=prompt,
        response_format={"type": "image", "aspect_ratio": "16:9", "image_size": "2K"},
    )
    if not isinstance(interaction, Interaction):
        raise RuntimeError("expected a single response, got a stream")
    image = interaction.output_image
    if image is None or not image.data:
        raise RuntimeError(f"no image returned (status: {interaction.status})")
    return base64.b64decode(image.data)
