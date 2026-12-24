"""Map narration word times onto shot-local ingredient highlights."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

INGREDIENT_ACTIONS = {"show_ingredients", "show_materials"}
_WORD_RE = re.compile(r"[^a-z0-9]+")


def probe_audio_duration(path: Path) -> float:
    output = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        text=True,
    )
    return float(output.strip())


def fitted_shot_windows(shots: list[dict], target_duration: float) -> list[dict]:
    raw_total = sum(float(shot["duration"]) for shot in shots)
    scale = float(target_duration) / raw_total if raw_total > 0 else 1.0
    windows = []
    start = 0.0
    for shot in shots:
        duration = float(shot["duration"]) * scale
        windows.append({**shot, "start": start, "fitted_duration": duration})
        start += duration
    return windows


def _normalize(text: str) -> str:
    return _WORD_RE.sub("", str(text).lower())


def ingredient_highlight_cues(
    recipe: dict,
    words: list[dict],
    target_duration: float,
) -> list[dict]:
    windows = fitted_shot_windows(recipe["shots"], target_duration)
    listing = next((shot for shot in windows if shot.get("action") in INGREDIENT_ACTIONS), None)
    if listing is None:
        return []

    names = [_normalize(item.get("name", "")) for item in recipe.get("ingredients") or []]
    names = [name for name in names if name]
    shot_start = float(listing["start"])
    shot_end = shot_start + float(listing["fitted_duration"])
    found: dict[str, dict] = {}
    for word in words:
        token = _normalize(word.get("word", ""))
        if token not in names or token in found:
            continue
        start = float(word["start"])
        if start < shot_start or start >= shot_end:
            continue
        found[token] = word

    cues = []
    ordered = [name for name in names if name in found]
    for index, name in enumerate(ordered):
        word = found[name]
        start = max(0.0, float(word["start"]) - shot_start)
        if index + 1 < len(ordered):
            end = max(start + 0.12, float(found[ordered[index + 1]]["start"]) - shot_start)
        else:
            end = min(float(listing["fitted_duration"]), float(word["end"]) - shot_start + 0.18)
        cues.append({"name": name, "start": round(start, 3), "end": round(end, 3)})
    return cues
