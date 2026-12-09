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


class Shown(Enum):
    """How an AI clip appears in the film."""

    VIDEO = "video"  # an AI video take made from the key frame
    STILL = "still"  # the key frame itself, held with a slow push-in


class Gate(Enum):
    STYLE = "style"
    ANIMATIC = "animatic"
    NARRATION = "narration"


@dataclass(frozen=True)
class Style:
    """The film's shared look, put in front of every image and video prompt.

    look: camera, light, palette, texture and realism, as one sentence.
    avoid: what must never appear (text, logos, real faces...), put at the end.
    """

    look: str
    avoid: str


class MusicUse(Enum):
    """Whether a track may go in the delivered film."""

    REFERENCE = "reference"  # for internal review only; final renders refuse it
    CLEARED = "cleared"  # we own it or hold a licence for this use


@dataclass(frozen=True)
class MusicCue:
    """One music track placed on the film's timeline.

    at_sec: film time it starts. from_sec: where in the file it starts.
    file_sec: the file's length. length_sec: how long it plays (None: to the end of file or film).
    """

    path: str
    use: MusicUse
    source: str
    at_sec: float
    from_sec: float
    file_sec: float
    length_sec: float | None = None
    volume: float = 0.5
    fade_in: float = 2.0
    fade_out: float = 3.0
    tail_sec: float = 0.0  # seconds of ring-out added past the song's end (`music-tail`)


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


class TakeUse(Enum):
    """Whether an imported take may go in the delivered film."""

    REFERENCE = "reference"  # for internal review only; final renders refuse it
    CLEARED = "cleared"  # its rights are clear for this use


@dataclass(frozen=True)
class Generated:
    """Made by filmkit from the clip's key frame, with a handle at each end.

    start_sec: where in the file it plays from; None plays the middle (one handle cut off each
    end). Set it to use only the good part of a take, e.g. 0 when the end of it goes wrong.
    """

    start_sec: float | None = None


@dataclass(frozen=True)
class Imported:
    """A video made elsewhere and added as a take.

    start_sec: where in the file it plays from. rate: playback speed (0.5 plays it at half speed,
    so it lasts twice as long).
    """

    source: str
    use: TakeUse
    start_sec: float
    rate: float = 1.0


TakeOrigin = Generated | Imported


@dataclass(frozen=True)
class Take:
    id: TakeId
    path: str
    prompt: str
    model: str
    resolution: str
    duration_s: float
    cost_usd: float
    created_at: str
    origin: TakeOrigin = Generated()


@dataclass(frozen=True)
class AiClip:
    id: ClipId
    planned_sec: float  # seconds, in steps of 0.1
    visual_ja: str
    visual_en: str
    image_prompt: str | None = None
    motion_prompt: str | None = None
    keyframe: Keyframe | None = None
    takes: tuple[Take, ...] = ()
    chosen: TakeId | None = None
    shown: Shown = Shown.VIDEO


@dataclass(frozen=True)
class FigureClip:
    id: ClipId
    planned_sec: float  # seconds, in steps of 0.1
    visual_ja: str
    visual_en: str


@dataclass(frozen=True)
class Footage:
    """A licensed photo or video used as-is, with what its licence asks of us.

    credit: the name to show in the end credits; empty when the licence needs none.
    """

    path: str
    source_url: str
    licence: str
    credit: str


@dataclass(frozen=True)
class FootageClip:
    """A real place or thing, shown with licensed footage instead of AI video."""

    id: ClipId
    planned_sec: float  # seconds, in steps of 0.1
    visual_ja: str
    visual_en: str
    footage: Footage | None = None


Clip = AiClip | FigureClip | FootageClip


@dataclass(frozen=True)
class Narration:
    text_hash: str
    audio: str
    audio_sec: float
    voice: str = ""  # the voice that read it; empty for lines voiced before voices were recorded


class TransitionKind(Enum):
    DIP = "dip"  # a short dip to black
    FLASH = "flash"  # a white flash
    GLITCH = "glitch"  # colour bands and a shake
    DISSOLVE = "dissolve"  # the last shot and the next one overlap, the next fading in


TRANSITION_DEFAULT_SEC = {
    TransitionKind.DIP: 0.6,
    TransitionKind.FLASH: 0.5,
    TransitionKind.GLITCH: 0.6,
    TransitionKind.DISSOLVE: 0.8,
}


@dataclass(frozen=True)
class Transition:
    """How a cut begins, laid across the boundary with the cut before it (half on each side)."""

    kind: TransitionKind
    sec: float


@dataclass(frozen=True)
class Cut:
    id: CutId
    part: PartNo
    planned_sec: float  # seconds, in steps of 0.1
    mode: Mode
    narration: str
    on_screen_text: str
    name_tag: str
    figure: Figure | None
    group: str
    source: str
    clips: tuple[Clip, ...]
    voiced: Narration | None = None
    transition: Transition | None = None  # None: a hard cut
    tag_at: float | None = None  # name tag appears this many seconds into the cut (None: 0.6)
    tag_until: float | None = None  # and goes this many seconds in (None: to the end)
    text_style: str = ""  # "": as usual; "heading": large, with a gold rule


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
    pause_sec: float = 0.6
    duck_level: float = 0.3  # music level under narration, 0..1 (1: no dip)
    narrated: bool = True  # False: music and on-screen text only, no voice
    review_labels: bool = True  # draft only: part, cut id, length and mode in the top right
    clip_marks: bool = True  # draft only: each AI clip marked as AI video or still
    references_dir: str | None = None  # reference images folder, relative to the workspace
    tag_plate: bool = False  # name tags on a translucent indigo plate (readable on any footage)
    budget_usd: float | None = None  # paid steps refuse to go past this total; None: no cap
    credit_lines: tuple[str, ...] = ()  # end credit lines of our own (who made it, music, voice)
    credits_sec: float = 5.0  # the end credits sit over the film's last seconds
    finish_brightness: float = 1.0  # one finishing grade over every shot (not the text)
    finish_contrast: float = 1.0
    finish_saturation: float = 1.0


@dataclass(frozen=True)
class Film:
    title: str
    parts: tuple[Part, ...]
    cuts: tuple[Cut, ...]
    settings: Settings = field(default_factory=Settings)
    approvals: frozenset[Gate] = frozenset()
    style: Style | None = None
    music: tuple[MusicCue, ...] = ()
    storyboard_source: str | None = None  # path to the storyboard JSON, relative to the workspace

    def ai_clips(self) -> tuple[AiClip, ...]:
        return tuple(k for c in self.cuts for k in c.clips if isinstance(k, AiClip))

    def video_clips(self) -> tuple[AiClip, ...]:
        return tuple(k for k in self.ai_clips() if k.shown is Shown.VIDEO)
