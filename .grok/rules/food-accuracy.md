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
- A gas burner flame is a ring of small jets: blue at the base, with a short orange or yellow tip.
- Butter melts, foams, and turns glossy. It does not stay a solid cube in a hot pan.
- Garlic goes from white to pale gold. Brown garlic is overcooked and bitter.
- A sunny-side-up egg starts raw: the white is clear and jiggly, and the yolk is glossy.
- The white then turns solid and opaque. The yolk stays bright and runny. The egg is not flipped.
- Edges may lace or frizzle. Butter foams first and should not brown.
- Food that is cut or chopped becomes smaller pieces on the board before it hits the pan.
- The finished plate matches the cooked dish: soft pasta, glossy sauce, pale-gold garlic, chopped herbs, or a set-white egg with a runny yolk.

Use the same standard for any other food: look up the real cooked behavior, then animate that behavior.

## Cutting

Cutting always turns a bigger ingredient into smaller ingredients, the way a knife does in a real kitchen.

- Start the shot on the whole piece.
- Each knife hit cuts a piece off the remaining ingredient.
- The remaining piece gets shorter or smaller because part of it was cut away.
- Cut pieces appear at their finished size and stay that size.
- Do not fake a cut by scaling the whole ingredient down while the cut pieces scale up.
- End the shot with smaller pieces on the board, and with the whole piece gone or reduced to a small leftover end.
- Use this for every sliced, chopped, diced, or minced ingredient, including garlic, herbs, onion, and any later recipe.

## After the preview

- Pull stills from each cook shot in `output/<id>/`.
- Compare those stills with the verified real-life behavior.
- If a shot skips, reverses, or fakes the change, fix the animation and re-render that shot before calling the Short done.
