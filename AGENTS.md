# Shorts builder

This repo builds 9:16 3D how-to Shorts from a series pack. Cooking is the default series. New topics reuse the kitchen Blender assets, chef dev, cameras, and the same render/edit/publish rules.

## Always

- Read `series/<id>/series.yaml` before authoring or rendering. That file owns topic, host, cameras, actions, and episode schema.
- Keep the kitchen asset pack unless the user asks for a new world.
- Keep the host name `chef dev` unless the user names someone else.
- Keep chef dev's personality in every episode. Follow `.grok/rules/chef-personality.md` and the active series bible.
- Mark funny moments in episode `funny_moments`. The compose step plays a boom hit on each listed punchline.
- Write original characters, kitchens, recipes, and narration. Do not copy other animated series.
- Use real, followable steps. Each step needs a visible camera check.
- Cooking shots must match real cooked-food behavior. Follow `.grok/rules/food-accuracy.md` and verify that behavior online before animating.
- Cutting must turn a bigger ingredient into smaller pieces. Follow the Cutting section in `.grok/rules/food-accuracy.md`. Do not scale the whole piece down while cut pieces scale up.
- Keep upload off unless the user asks to publish and `upload.enabled` is true.
- Keep secrets, `.env`, `output/`, and generated audio out of git.
- Preview locally before any public upload.
- A normal preview reuses unchanged narration and re-renders only shots whose inputs changed.
- After a preview, verify the Short with `.grok/agents/verifier.md` and write `output/<id>/verification.md`.
- Review model quality and realism with `.grok/agents/model-reviewer.md` and `.grok/rules/model-quality.md`. If a model is not realistic enough, say it needs additional details and name those details. Write `output/<id>/model-review.md`.
- Run uv from the repo root. Use `uv sync` and `uv run` for every Python command. Do not use system `python3` or `pip`.
- Run `uv run pytest` after pipeline or schema changes. Use `--profile-memory` on 8 GB machines.
- Write Conventional Commits that pass commitlint. Install hooks with `bash scripts/setup-pre-commit.sh`. Follow `.grok/rules/commitlint.md`.

## Layout

- `pipeline/` and `blender/build_and_render.py` are the reusable engine.
- `series/cook/` is the cooking pack. `series/_template/` is the starter pack for a new topic.
- Episode YAML lives in the series `episodes_dir`. Cooking still uses `recipes/`.
- `configs/pipeline.yaml` owns resolution, TTS, render samples, memory budget, and `series.active`.

## Commands

```bash
uv sync
bash scripts/setup-pre-commit.sh
uv run python main.py --preview --profile-memory
uv run python main.py --episode recipes/day01.yaml --preview
uv run python main.py --init-series woodshop --topic woodworking
uv run pytest
bash scripts/validate-commits.sh
```

For a new episode or series, follow `.grok/skills/build-short/SKILL.md` or `.grok/skills/new-series/SKILL.md`.
