import io
import wave
from pathlib import Path


def make_wav(seconds: float, rate: int = 24000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(seconds * rate))
    return buf.getvalue()


class FakeSpeech:
    """Speaks at 5 characters per second."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def __call__(self, text: str, voice: str) -> bytes:
        self.calls.append((text, voice))
        return make_wav(len(text) / 5)


PNG_1PX = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)


class FakeImages:
    def __init__(self) -> None:
        self.prompts: list[str] = []
        self.references: list[Path | None] = []

    def __call__(self, prompt: str, model: str, reference: Path | None = None) -> bytes:
        self.prompts.append(prompt)
        self.references.append(reference)
        return PNG_1PX


class FakeVideos:
    """Records each call as (prompt, model, key frame, seconds, resolution)."""

    def __init__(self, fail: set[str] | None = None) -> None:
        self.calls: list[tuple[str, str, Path, int, str]] = []
        self.fail = fail or set()

    def __call__(
        self, prompt: str, model: str, keyframe: Path, seconds: int, resolution: str
    ) -> bytes:
        if keyframe.parent.name in self.fail:
            raise RuntimeError("blocked")
        self.calls.append((prompt, model, keyframe, seconds, resolution))
        return b"\x00\x00\x00\x18ftypmp42"
