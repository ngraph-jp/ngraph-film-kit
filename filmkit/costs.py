"""Cost of every Google API call: a price table and an append-only ledger (costs.jsonl).

Prices are list prices in USD, checked 2026-11-25 from secondary sources; free tiers are ignored,
so the ledger errs high. Update PRICES when Google's pricing pages say otherwise.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

LEDGER_FILE = "costs.jsonl"

TTS_USD_PER_CHAR = {
    "elevenlabs:": 80 / 1_000_000,  # API list price, v4/v3/Multilingual v2; the Free plan bills $0
    "Chirp3-HD": 30 / 1_000_000,
    "Neural2": 16 / 1_000_000,
    "Wavenet": 4 / 1_000_000,
    "Standard": 4 / 1_000_000,
}
IMAGE_USD_PER_IMAGE = {"gemini-nano-banana-2.1": {"1K": 0.0336, "2K": 0.0504, "4K": 0.113}}
_OMNI_FLASH = {"360p": 0.023, "720p": 0.070, "1080p": 0.104, "4k": 0.209}
VIDEO_USD_PER_SEC = {
    "gemini-omni-1.2-flash": _OMNI_FLASH,
    "gemini-omni-flash-preview": _OMNI_FLASH,  # the name the Gemini API serves it under (2026-11)
}


@dataclass(frozen=True)
class CostEntry:
    time: str
    step: str
    model: str
    subject: str
    units: float
    unit: str
    usd: float


def tts_cost(voice: str, chars: int) -> float:
    rate = next((r for family, r in TTS_USD_PER_CHAR.items() if family in voice), 30 / 1_000_000)
    return round(chars * rate, 6)


def image_cost(model: str, size: str) -> float:
    return IMAGE_USD_PER_IMAGE.get(model, {}).get(size, 0.113)


def video_cost(model: str, resolution: str, seconds: int) -> float:
    return round(VIDEO_USD_PER_SEC.get(model, {}).get(resolution, 0.209) * seconds, 4)


def log_cost(
    workspace: Path, step: str, model: str, subject: str, units: float, unit: str, usd: float
) -> CostEntry:
    entry = CostEntry(
        time=datetime.now().astimezone().isoformat(timespec="seconds"),
        step=step,
        model=model,
        subject=subject,
        units=units,
        unit=unit,
        usd=usd,
    )
    with (workspace / LEDGER_FILE).open("a", encoding="utf-8") as f:
        f.write(json.dumps(asdict(entry), ensure_ascii=False) + "\n")
    return entry


def read_ledger(workspace: Path) -> list[CostEntry]:
    path = workspace / LEDGER_FILE
    if not path.exists():
        return []
    return [CostEntry(**json.loads(line)) for line in path.read_text("utf-8").splitlines() if line]


def total_usd(entries: list[CostEntry]) -> float:
    return round(sum(e.usd for e in entries), 4)
