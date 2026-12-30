# Shorts pipeline rules

- One episode YAML drives TTS, Blender shots, captions, SFX, and the final Short.
- Shot `camera` and `action` values must exist on the active series pack.
- Reuse kitchen cameras and the chef dev rig. Add a new Blender action only when an existing action cannot show the step.
- Keep chef dev's personality from `.grok/rules/chef-personality.md` in every episode narration.
- Mark funny moments in episode `funny_moments`. Compose plays a boom hit on each listed punchline.
- Cooking animation must follow `.grok/rules/food-accuracy.md`.
- Cutting must turn a bigger ingredient into smaller pieces. Do not scale the whole piece down while cut pieces scale up.
- Model quality and realism must follow `.grok/rules/model-quality.md`. Review models with `.grok/agents/model-reviewer.md`.
- Keep Eevee, 1080x1920, 30 fps, and the 8 GB memory budget in `configs/pipeline.yaml`.
- A normal preview reuses narration when the spoken text and voice settings are unchanged, and re-renders only shots whose inputs changed.
- Do not add Whisper, Torch, or a second 3D engine.
- Run uv from the repo root. Use `uv sync` and `uv run` for Python installs, renders, and tests. Do not use system `python3` or `pip`.
- Commit messages must pass commitlint. Use Conventional Commits and keep the header at most 100 characters.
- Integration tests must stay runnable without a full Day render. Blender smoke tests skip when Blender is missing or already busy.
