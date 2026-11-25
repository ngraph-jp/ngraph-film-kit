"""The film project: everything filmkit knows about one film, saved as film.json."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import NewType

PartNo = NewType("PartNo", int)
CutId = NewType("CutId", str)
ClipId = NewType("ClipId", str)
TakeId = NewType("TakeId", str)


class Mode(Enum):
    STILL = "still"
    MOTION = "motion"
    FIGURE = "figure"


class Gate(Enum):
    ANIMATIC = "animatic"
    NARRATION = "narration"
    STYLE = "style"


@dataclass(frozen=True)
class Overlay:
    text: str
    note: str


@dataclass(frozen=True)
class Bar:
    label: str
    value: float
    display: str


@dataclass(frozen=True)
class BarChart:
    unit: str
    bars: tuple[Bar, ...]
    note: str


Figure = Overlay | BarChart


@dataclass(frozen=True)
class Keyframe:
    path: str
    approved: bool


@dataclass(frozen=True)
class Take:
    id: TakeId
    path: str
    prompt: str
    model: str
    resolution: str
    duration_s: int
    cost_usd: float
    created_at: str


@dataclass(frozen=True)
class AiClip:
    id: ClipId
    planned_sec: int
    visual_ja: str
    visual_en: str
    prompt: str | None = None
    keyframe: Keyframe | None = None
    takes: tuple[Take, ...] = ()
    chosen: TakeId | None = None


@dataclass(frozen=True)
class FigureClip:
    id: ClipId
    planned_sec: int
    visual_ja: str
    visual_en: str


Clip = AiClip | FigureClip


@dataclass(frozen=True)
class Narration:
    text_hash: str
    audio: str
    audio_sec: float


@dataclass(frozen=True)
class Cut:
    id: CutId
    part: PartNo
    planned_sec: int
    mode: Mode
    narration: str
    on_screen_text: str
    name_tag: str
    figure: Figure | None
    group: str
    source: str
    clips: tuple[Clip, ...]
    voiced: Narration | None = None


@dataclass(frozen=True)
class Part:
    no: PartNo
    name: str
    summary: str
    question: str


@dataclass(frozen=True)
class Settings:
    video_model: str = "gemini-omni-1.2-flash"
    image_model: str = "gemini-nano-banana-2.1"
    voice: str | None = None
    resolution: str = "1080p"
    style_guide: str = "style.md"
    pause_sec: float = 0.6


@dataclass(frozen=True)
class Film:
    title: str
    parts: tuple[Part, ...]
    cuts: tuple[Cut, ...]
    settings: Settings = field(default_factory=Settings)
    approvals: frozenset[Gate] = frozenset()

    def ai_clips(self) -> tuple[AiClip, ...]:
        return tuple(k for c in self.cuts for k in c.clips if isinstance(k, AiClip))
