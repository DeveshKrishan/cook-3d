from __future__ import annotations

from pathlib import Path

from pipeline.episode import load_episode, validate_episode

# Cooking episodes still use the recipe name in older commands and tests.
load_recipe = load_episode
validate_recipe = validate_episode


def recipe_path(path: str | Path) -> Path:
    return Path(path)
