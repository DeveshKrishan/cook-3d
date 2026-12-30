---
name: new-series
description: Start a new Shorts topic that reuses the kitchen Blender assets, chef dev, and the existing pipeline rules. Use when the user wants videos on a different subject without rebuilding the engine.
---

# Start a new series

1. Create the pack: `uv run python main.py --init-series SERIES_ID --topic "TOPIC"`.
2. Edit `series/SERIES_ID/series.yaml`: name, topic, host, copy, cameras, actions, and episode schema.
3. Keep `asset_pack: kitchen`, `host_name: chef dev`, and chef dev's personality unless the user asks to change the world or host. Follow `.grok/rules/chef-personality.md`.
4. Update `sfx.yaml` keywords and `youtube.yaml` tags for the new topic.
5. Rewrite `episodes/day01.yaml` from the template. Use generic actions `idle_look`, `show_materials`, `work_close`, `hold_result`, and `vote_hold` until a topic-specific Blender action is required.
6. If a step cannot be shown with current actions, add one action in `blender/build_and_render.py` and list it in `series.yaml`.
7. Set `series.active` in `configs/pipeline.yaml` only when the user wants that pack to be the default.
8. Preview Day 1 locally with `uv run python main.py --series SERIES_ID --preview --profile-memory`. Do not upload.
9. Review model quality with `.grok/agents/model-reviewer.md`. If a model needs additional details, name those details.
