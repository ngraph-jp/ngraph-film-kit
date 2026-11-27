"""Prompts sent to the image and video models: the film's style wrapped around each clip."""

from __future__ import annotations

from filmkit.model import AiClip, Style


def compose_image_prompt(style: Style, clip: AiClip) -> str:
    shot = clip.image_prompt or clip.visual_en
    return f"{_sentence(style.look)} {_sentence(shot)} {_sentence(style.avoid)}"


SINGLE_SHOT = "One continuous shot from the first frame to the last, with no cuts."
"""Video models like to cut between shots; a cut inside a clip leaves no room to trim its ends."""


def compose_motion_prompt(style: Style, clip: AiClip) -> str:
    motion = clip.motion_prompt or "Subtle natural motion, slow camera push in."
    return (
        f"{SINGLE_SHOT} {_sentence(motion)} "
        f"Keep the look: {_sentence(style.look)} {_sentence(style.avoid)}"
    )


def _sentence(text: str) -> str:
    text = text.strip()
    return text if text.endswith((".", "!", "?")) else f"{text}."
