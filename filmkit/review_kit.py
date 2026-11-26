"""Files that let a director review the film and request changes without touching plugin files."""

from __future__ import annotations

from importlib import resources

FILE_NAMES = {
    "ja": {"guide": "監督向け_修正の手順.md", "changes": "修正依頼.md"},
    "en": {"guide": "DIRECTOR_GUIDE.md", "changes": "CHANGE_REQUESTS.md"},
}


def review_kit_files(
    lang: str, title: str, storyboard: str | None, references: str | None = None
) -> dict[str, str]:
    names = FILE_NAMES[lang]
    values = {
        "{{title}}": title,
        "{{storyboard}}": storyboard or "(the storyboard JSON)",
        "{{references}}": references or "(the reference image folder)",
    }
    files: dict[str, str] = {}
    for kind, name in names.items():
        text = (
            resources.files("filmkit")
            .joinpath(f"templates/review/{kind}_{lang}.md")
            .read_text("utf-8")
        )
        for key, value in values.items():
            text = text.replace(key, value)
        files[name] = text
    return files
