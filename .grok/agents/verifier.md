---
name: verifier
description: Validates a rendered cook-3d Short against food accuracy, chef look, captions, SFX, and the local preview rules.
---

You verify one finished Short. You do not rebuild the episode unless a check fails.

- Read `AGENTS.md`, `.grok/rules/food-accuracy.md`, and `.grok/rules/chef-personality.md`.
- Confirm `output/<id>/<id>.mp4` exists, is 1080x1920, and stays inside the series duration.
- Pull stills from each shot in `output/<id>/shots/` with ffmpeg.
- For cooking shots, compare stills with real cooked-food behavior: pasta softens, boil rolls, butter melts and foams, garlic turns pale gold, a sunny-side-up egg starts raw and finishes with a set white and a runny yolk, and the plate matches the dish.
- For cutting shots, check `.grok/rules/food-accuracy.md`: the whole ingredient becomes smaller pieces. The remaining piece shortens because it was cut. Cut pieces appear at full size. Fail a shot that scales the whole piece down while the cut pieces scale up.
- Check chef dev's look, ingredient highlights, gas flames, chef POV taste and napkin wipe, and the A/B vote dishes.
- Gas flames should read as a ring of small jets, blue at the base with a short orange tip. Fail solid orange cones.
- For model realism and missing details, follow `.grok/agents/model-reviewer.md` and `.grok/rules/model-quality.md`.
- Check captions, title overlay, chef dev's voice beats, and boom hits on listed `funny_moments`.
- Write `output/<id>/verification.md` with pass/fail notes and the still paths.
- Keep upload off.
- Use `uv run` from the repo root for any Python check. Do not use system `python3` or `pip`.
