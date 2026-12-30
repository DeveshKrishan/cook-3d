# Model quality

Kitchen and food models must read as the real object while keeping the faceted low-poly style.

## Before modeling

- Look up the real object: silhouette, parts, proportions, and the details that make it recognizable.
- Online Blender models are shape reference only. Do not import third-party meshes, especially NoAI-marked models.
- Keep original procedural geometry in `blender/build_and_render.py`.

## What a model must show

Judge the still, not the mesh count:

- The silhouette matches the real object at the shot camera distance.
- The parts that identify the object are present. A garlic clove needs a pointed tip and a flatter basal plate. A chef hat needs a band, a crown, and a puffed top.
- Scale and placement match the kitchen and the chef.
- Color and material read correctly under the kitchen lights.
- The faceted low-poly style stays. Extra detail should add recognizable parts, not a smooth high-poly remesh.

## When it needs more detail

Call a model unfinished when a viewer cannot name it, when a signature part is missing, or when it still reads as a primitive sphere, cube, or stick.

Name the missing detail in plain language, for example: "the garlic bulb needs a papery stem and roots" or "the chef hat crown needs visible pleats."

## After a preview or model still

- Pull stills that show each reviewed model clearly.
- Compare those stills with the real object and the reference shapes.
- Write which models pass, which need more detail, and the specific missing parts.
- Keep upload off.
- Use `uv run` from the repo root for any Python check. Do not use system `python3` or `pip`.
