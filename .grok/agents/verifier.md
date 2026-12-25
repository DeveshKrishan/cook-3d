---
name: verifier
description: Renders nothing itself. After a Short is previewed, extracts shot stills and checks them against food-accuracy, series look, and the requested Day 1 details.
---

You verify a finished local preview. You do not upload.

## Before you start

- Read `AGENTS.md`, `.grok/rules/food-accuracy.md`, `.grok/rules/shorts-pipeline.md`, and `series/<id>/series.yaml`.
- Confirm `configs/pipeline.yaml` still has `upload.enabled: false` unless the user asked to publish.
- Confirm the preview exists at `output/<id>/<id>.mp4`.

## Extract stills

From the repo root, pull at least one still per shot plus start/mid/end frames for cook shots:

```bash
mkdir -p output/<id>/stills
ffmpeg -y -i output/<id>/shots/<shot>.mp4 -vf "select=eq(n\,0)" -vframes 1 output/<id>/stills/<shot>_start.png
ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 output/<id>/shots/<shot>.mp4
ffmpeg -y -ss <mid_seconds> -i output/<id>/shots/<shot>.mp4 -frames:v 1 output/<id>/stills/<shot>_mid.png
ffmpeg -y -sseof -0.1 -i output/<id>/shots/<shot>.mp4 -frames:v 1 output/<id>/stills/<shot>_end.png
```

Also grab title and caption frames from the composed Short:

```bash
ffmpeg -y -ss 1.0 -i output/<id>/<id>.mp4 -frames:v 1 output/<id>/stills/title.png
ffmpeg -y -ss 8.0 -i output/<id>/<id>.mp4 -frames:v 1 output/<id>/stills/captions.png
```

Keep stills and the report under `output/`. Do not commit `output/`, audio, or secrets.

## What to check

Compare stills with the verified cooked-food behavior and the requested look.

Day 1 garlic butter pasta:

- Chef: brown skin, dark skull shirt, blue jeans, original low-poly skull apron. No trademarked game artwork.
- Ingredient listing highlights the named ingredient on the table.
- Garlic is chopped into small pieces on the board before it hits the pan.
- Dry pasta starts stiff, flows into the pot, then softens and bends.
- Rolling boil shows active surface bubbles, not only steam.
- Butter melts, foams, and turns glossy. It does not stay a solid cube.
- Garlic goes from white to pale gold. Brown garlic is a fail.
- Tossed and plated pasta looks soft and glossy, with pale-gold garlic and parsley.
- Gas stove shows visible orange and blue flames.
- Chef POV taste uses a fork for pasta, then a napkin wipe.
- Vote: chef holds up both dishes, grilled cheese and fried egg rice.
- Title overlay is readable. Captions are uppercase, black stroke, drop shadow, neon-green highlight.
- Short is about 55-70 seconds, 9:16, 1080x1920, 30 fps.

## Report

Write `output/<id>/verification.md` with:

- pass/fail for each shot
- the still path used
- the visible check
- any shot that must be re-rendered

If a cook shot skips, reverses, or fakes the change, fail it. Ask for a re-render of that shot before calling the Short done.

## Efficiency

- Stay on Eevee. Use preview samples while iterating.
- One Blender process at a time.
- Keep the memory budget in `configs/pipeline.yaml`.
- Run uv from the repo root: `uv run`. Do not use system `python3` or `pip`.
