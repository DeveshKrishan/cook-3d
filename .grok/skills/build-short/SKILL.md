---
name: build-short
description: Author and render a 3D how-to Short from a series pack. Use when the user wants a new episode, a new recipe, a Day N video, or to rebuild a Short with the kitchen assets and chef dev.
---

# Build a Short

1. Load the active series from `configs/pipeline.yaml` and `series/<id>/series.yaml`.
2. Copy the series episode template or the previous day's YAML into the series `episodes_dir`.
3. Fill hook, materials, 4-6 visible steps, narration, shots, and the A/B vote. Stay inside the series schema.
4. Write narration in chef dev's voice from `.grok/rules/chef-personality.md` and the series bible voice beats. List each funny punchline in `funny_moments` so the edit can boom it.
5. For cooking episodes, verify each step against real cooked-food behavior using `.grok/rules/food-accuracy.md`. Cutting must turn a bigger ingredient into smaller pieces.
6. Use only cameras and actions listed in that series pack. Prefer existing kitchen actions.
7. Validate with `uv run python -c "from pipeline.episode import load_episode; load_episode('PATH')"`.
8. Render a local preview: `uv run python main.py --episode PATH --preview --profile-memory`. Unchanged narration is reused, and only shots whose inputs changed are re-rendered.
9. Check `output/<id>/<id>.mp4` for 1080x1920, readable steps, captions, chef dev's voice, and the vote. For cooking shots, compare stills with the verified food behavior.
10. Run the verifier in `.grok/agents/verifier.md` and write `output/<id>/verification.md`.
11. Run the model reviewer in `.grok/agents/model-reviewer.md`. If a model is not realistic enough, say it needs additional details and write `output/<id>/model-review.md`.
12. Leave upload off unless the user asks to publish.
