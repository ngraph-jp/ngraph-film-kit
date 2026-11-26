# pyright: basic
# (The Google SDKs are only partly typed; this module is the network boundary.)
"""Thin wrappers around Google's APIs. The only module that makes network calls.

Auth: the GEMINI_API_KEY environment variable. Cloud Text-to-Speech uses the same key when the
key allows it, and falls back to Application Default Credentials otherwise.
"""

from __future__ import annotations

import os
from pathlib import Path

API_KEY_ENV = "GEMINI_API_KEY"

# Each call blocks until its result is ready. A connection the server drops without answering
# would otherwise hang the call forever, so give up after this long and report it as failed.
IMAGE_TIMEOUT_SEC = 300
VIDEO_TIMEOUT_SEC = 900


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


def generate_image(prompt: str, model: str, reference: Path | None = None) -> bytes:
    """One 16:9 still at 2K through the Interactions API, optionally guided by a reference image."""
    import base64
    import mimetypes

    from google import genai
    from google.genai.interactions import Interaction

    content: str | list[dict[str, str]] = prompt
    if reference is not None:
        mime = mimetypes.guess_type(reference.name)[0] or "image/jpeg"
        content = [
            {"type": "text", "text": prompt},
            {
                "type": "image",
                "data": base64.b64encode(reference.read_bytes()).decode("ascii"),
                "mime_type": mime,
            },
        ]
    client = genai.Client(api_key=api_key())
    interaction = client.interactions.create(
        model=model,
        input=content,
        response_format={"type": "image", "aspect_ratio": "16:9", "image_size": "2K"},
        timeout=IMAGE_TIMEOUT_SEC,
    )
    if not isinstance(interaction, Interaction):
        raise RuntimeError("expected a single response, got a stream")
    image = interaction.output_image
    if image is None or not image.data:
        raise RuntimeError(f"no image returned (status: {interaction.status})")
    return base64.b64decode(image.data)


def generate_video(prompt: str, model: str, keyframe: Path, seconds: int, resolution: str) -> bytes:
    """Image-to-video with Gemini Omni: the key frame is the first frame. Blocks until done.

    Omni also makes sound; the film keeps the clip muted.
    """
    import base64
    import mimetypes

    from google import genai
    from google.genai.interactions import Interaction

    mime = mimetypes.guess_type(keyframe.name)[0] or "image/jpeg"
    client = genai.Client(api_key=api_key())
    interaction = client.interactions.create(
        model=model,
        input=[
            {
                "type": "image",
                "data": base64.b64encode(keyframe.read_bytes()).decode("ascii"),
                "mime_type": mime,
            },
            {"type": "text", "text": prompt},
        ],
        response_format={
            "type": "video",
            "aspect_ratio": "16:9",
            "resolution": resolution,
            "duration": f"{seconds}s",
        },
        timeout=VIDEO_TIMEOUT_SEC,
    )
    if not isinstance(interaction, Interaction):
        raise RuntimeError("expected a single response, got a stream")
    video = interaction.output_video
    if video is None or not video.data:
        raise RuntimeError(f"no video returned (status: {interaction.status})")
    return base64.b64decode(video.data)
