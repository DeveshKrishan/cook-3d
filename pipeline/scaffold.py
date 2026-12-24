from __future__ import annotations

import re
import shutil
from pathlib import Path

from pipeline.series import TEMPLATE_ID, series_root

SERIES_ID = re.compile(r"^[a-z][a-z0-9-]{1,31}$")


def scaffold_series(series_id: str, topic: str | None = None, host_name: str = "chef dev") -> Path:
    if not SERIES_ID.match(series_id):
        raise ValueError("Series id must be lowercase letters, digits, or hyphens.")
    if series_id in {TEMPLATE_ID, "cook"}:
        raise ValueError(f"Series id '{series_id}' is reserved.")

    source = series_root() / TEMPLATE_ID
    target = series_root() / series_id
    if target.exists():
        raise FileExistsError(f"Series already exists: {target}")

    shutil.copytree(source, target)
    (target / "episodes").mkdir(exist_ok=True)

    replacements = {
        "CHANGE_ME": series_id,
        "SUBJECT": topic or series_id.replace("-", " "),
        'host_name: "chef dev"': f'host_name: "{host_name}"',
    }
    for path in target.rglob("*"):
        if not path.is_file() or path.suffix not in {".yaml", ".yml", ".md"}:
            continue
        text = path.read_text(encoding="utf-8")
        for old, new in replacements.items():
            text = text.replace(old, new)
        path.write_text(text, encoding="utf-8")

    template_episode = target / "episode.template.yaml"
    if template_episode.exists():
        shutil.copy(template_episode, target / "episodes" / "day01.yaml")
    return target
