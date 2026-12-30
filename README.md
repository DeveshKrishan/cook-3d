# 30 Days Shorts

Reusable 3D how-to YouTube Shorts. The default series is **30 Days to Cook**: chef dev learns one real dish per day in a persistent low-poly kitchen. He keeps the same excited beginner voice in every episode. Each episode ends with an A/B vote.

The same engine can build other topics. Keep the kitchen Blender assets, chef dev, cameras, captions, TTS, memory budget, and agent rules. Swap the series pack.

This repo borrows the Shorts edit and publish path from `reddit-tts-video`: Edge TTS, TikTok-style highlighted captions, MoviePy 9:16 compose, and YouTube upload.

## Series packs

- `series/cook/` — cooking series, host chef dev, kitchen asset pack
- `series/_template/` — starter pack for a new topic
- `recipes/day01.yaml` — Day 1 garlic butter pasta
- `configs/pipeline.yaml` — resolution, TTS, render, memory, `series.active`

Agent rules live in `AGENTS.md`, `.grok/rules/`, `.grok/skills/`, `.grok/agents/short-builder.md`, `.grok/agents/verifier.md`, and `.grok/agents/model-reviewer.md`. Cooking shots must match real food behavior; see `.grok/rules/food-accuracy.md`. Model quality and realism live in `.grok/rules/model-quality.md`. chef dev's recurring voice lives in `.grok/rules/chef-personality.md`. Funny punchlines listed in episode `funny_moments` get a boom hit in the edit.

## Pipeline

1. Load the active series pack and episode YAML
2. Generate Edge TTS narration and word timestamps
3. Render one Blender Eevee clip per shot from the kitchen asset pack
4. Composite shots, captions, SFX, and a quiet music bed
5. Write `output/<id>/<id>.mp4`
6. Upload only when `--upload` is passed and `upload.enabled` is true

## Setup

```bash
brew install --cask blender
brew install uv
uv sync
bash scripts/setup-pre-commit.sh
```

Run every Python command from the repo root with `uv run`. Do not use system `python3` or `pip`.

Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/). The commit-msg hook runs commitlint (`commitlint.config.cjs`). Check a branch before pushing:

```bash
bash scripts/validate-commits.sh
```

## Run

```bash
uv run python main.py --preview
uv run python main.py --episode recipes/day01.yaml --preview
```

Useful flags:

- `--preview` uses fewer Eevee samples
- `--skip-render` reuses existing shot mp4s
- A normal render reuses narration when the spoken text and voice settings are unchanged
- A normal render re-renders only shots whose inputs changed
- `--profile-memory` writes `output/<id>/memory.json` with per-stage RSS
- `--series` selects a series pack
- `--init-series` creates a new pack from `series/_template`
- `--upload` publishes only if upload is enabled in `configs/pipeline.yaml`

## New topic

```bash
uv run python main.py --init-series paper-planes --topic "paper planes"
```

Then edit `series/paper-planes/series.yaml`, `sfx.yaml`, `youtube.yaml`, and `episodes/day01.yaml`. Leave `asset_pack: kitchen` and `host_name: chef dev` unless you want a new world or host. Generic actions `idle_look`, `show_materials`, `work_close`, `hold_result`, and `vote_hold` reuse the kitchen set.

YouTube credentials, when you are ready to publish:

```bash
YT_CLIENT_ID=
YT_CLIENT_SECRET=
YT_REFRESH_TOKEN=
```

Keep upload off until a local Short looks right.

## Tests

```bash
uv run pytest
uv run pytest -m integration
COOK3D_LIVE_TTS=1 uv run pytest -m network
```

Unit tests cover episode schema, series packs, captions, SFX caching, shot-skip hashing, and the memory profiler. Integration tests compose a Short from fixture shots, run the skip-render CLI, and smoke-test Blender when it is installed and idle.

## Memory

This pipeline is sized for an 8 GB Mac. TTS audio is streamed to disk, SFX are generated once, MoviePy clips are closed after compose, and preview renders use two Blender threads with ambient occlusion off.

```bash
uv run python main.py --preview --profile-memory
```

`configs/pipeline.yaml` sets `memory.budget_mb`. The profile logs a warning if peak RSS goes over that budget.
