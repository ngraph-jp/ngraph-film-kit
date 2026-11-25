"""The Hyperframes project files that sit beside index.html in a workspace."""

from __future__ import annotations

import json
from pathlib import Path

HYPERFRAMES_VERSION = "0.9.91"


def hyperframes_files(name: str) -> dict[str, str]:
    cli = f"npx --yes hyperframes@{HYPERFRAMES_VERSION}"
    package = {
        "name": "film",
        "private": True,
        "type": "module",
        "scripts": {
            "dev": f"{cli} preview",
            "check": f"{cli} check",
            "render": f"{cli} render",
        },
    }
    config = {
        "$schema": "https://hyperframes.heygen.com/schema/hyperframes.json",
        "paths": {"assets": "assets"},
        "media": {"autoProxy": True},
    }
    meta = {"id": "film", "name": name}
    return {
        "package.json": json.dumps(package, indent=2) + "\n",
        "hyperframes.json": json.dumps(config, indent=2) + "\n",
        "meta.json": json.dumps(meta, ensure_ascii=False, indent=2) + "\n",
    }


def write_missing(workspace: Path, files: dict[str, str]) -> list[str]:
    """Writes only files that don't exist yet, so the user's own edits survive."""
    written: list[str] = []
    for name, text in files.items():
        path = workspace / name
        if not path.exists():
            path.write_text(text, "utf-8")
            written.append(name)
    return written
