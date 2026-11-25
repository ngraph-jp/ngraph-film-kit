"""Narration: which cuts need audio, and how long each cut runs once voiced."""

from __future__ import annotations

import hashlib
import re

from filmkit.model import Cut

_STAGE_NOTE = re.compile(r"（[^）]*）|\([^)]*\)")


def spoken_text(narration: str) -> str:
    return _STAGE_NOTE.sub("", narration).strip()


def text_hash(narration: str) -> str:
    return hashlib.sha256(spoken_text(narration).encode("utf-8")).hexdigest()[:16]


def needs_voice(cut: Cut) -> bool:
    return bool(spoken_text(cut.narration))


def is_voiced_current(cut: Cut) -> bool:
    if not needs_voice(cut):
        return True
    return cut.voiced is not None and cut.voiced.text_hash == text_hash(cut.narration)
