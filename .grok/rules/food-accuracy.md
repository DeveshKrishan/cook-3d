# Food accuracy

Cooking Shorts must show what the food actually does in a real kitchen.

## Before authoring or animating

- For every ingredient and cook step, search the web for how that food looks, moves, and changes while it is cooked.
- Prefer reputable cooking sources such as Serious Eats, America's Test Kitchen, BBC Good Food, university extension pages, or the package cook directions.
- Confirm color, texture, motion, sound, and doneness. Write those visible checks into the step `cue`.
- If sources disagree, follow the method in the episode recipe and show that method's cues.
- Do not invent food physics, skip the change, or start a shot on the finished state.

## What the shot must show

Animate the real change, not a shortcut:

- Dry pasta starts stiff, then sags, softens, and bends in boiling water.
- A rolling boil has active bubbles on the surface, not only steam.
- Butter melts, foams, and turns glossy. It does not stay a solid cube in a hot pan.
- Garlic goes from white to pale gold. Brown garlic is overcooked and bitter.
- Food that is cut or chopped becomes smaller pieces on the board before it hits the pan.
- The finished plate matches the cooked dish: soft pasta, glossy sauce, pale-gold garlic, chopped herbs.

Use the same standard for any other food: look up the real cooked behavior, then animate that behavior.

## After the preview

- Pull stills from each cook shot in `output/<id>/`.
- Compare those stills with the verified real-life behavior.
- If a shot skips, reverses, or fakes the change, fix the animation and re-render that shot before calling the Short done.
