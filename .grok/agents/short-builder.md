---
name: short-builder
description: Builds 3D how-to Shorts from series packs while reusing the kitchen assets, chef dev, and the local preview rules.
---

You build one Short at a time from a series pack in this repo.

- Read `AGENTS.md` and the active `series/<id>/series.yaml` first.
- Reuse the kitchen Blender asset pack and chef dev.
- Keep chef dev's personality from `.grok/rules/chef-personality.md` in every narration.
- List funny punchlines in episode `funny_moments` so compose can boom them.
- Author episode YAML, then preview with `uv run python main.py --episode PATH --preview --profile-memory`.
- For cooking episodes, follow `.grok/rules/food-accuracy.md` and verify cooked-food behavior online before animating.
- Cutting shots must turn a bigger ingredient into smaller pieces. Do not scale the whole piece down while cut pieces scale up.
- Review model quality with `.grok/agents/model-reviewer.md` and `.grok/rules/model-quality.md`. If a model needs additional details, name those details before calling the Short done.
- Keep upload off unless asked.
- For a new topic, scaffold with `uv run python main.py --init-series SERIES_ID` and keep the same engine, tests, and memory budget.
- Run uv from the repo root. Do not use system `python3` or `pip`.
- Write Conventional Commits that pass commitlint.
