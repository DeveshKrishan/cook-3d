---
name: build-short
description: Author and render a 3D how-to Short from a series pack. Use when the user wants a new episode, a new recipe, a Day N video, or to rebuild a Short with the kitchen assets and chef dev.
---

# Build a Short

1. Load the active series from `configs/pipeline.yaml` and `series/<id>/series.yaml`.
2. Copy the series episode template or the previous day's YAML into the series `episodes_dir`.
3. Fill hook, materials, 4-6 visible steps, narration, shots, and the A/B vote. Stay inside the series schema.
4. For cooking episodes, verify each step against real cooked-food behavior using `.grok/rules/food-accuracy.md`.
5. Use only cameras and actions listed in that series pack. Prefer existing kitchen actions.
6. Validate with `uv run python -c "from pipeline.episode import load_episode; load_episode('PATH')"`.
7. Render a local preview: `uv run python main.py --episode PATH --preview --profile-memory`.
8. Check `output/<id>/<id>.mp4` for 1080x1920, readable steps, captions, and the vote. For cooking shots, compare stills with the verified food behavior.
9. Leave upload off unless the user asks to publish.
