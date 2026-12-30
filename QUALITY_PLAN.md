# Quality plan

Reference: Kevin the Chud Instagram series `@30days2_fix_kevin`, plus the episode frames on
https://animate-studio.episodeengine.workers.dev/

This plan raises cook-3d polish. It does not copy Kevin, Mia, their jokes, shirts, rooms, or HUD art.
chef dev, the kitchen, the low-poly faceted style, food accuracy, Eevee, and the 8 GB budget stay.

Instagram itself refused the page fetch. The look below comes from the studio episode stills and clips,
and from the YouTube Day 1 and Day 2 thumbnails of the same series family.

## What the reference does well

Kevin's episodes feel finished because every frame is doing a job:

- The character acts. The mouth opens on the spoken line. Brows and eyes change. The body sits, lies down,
  holds a laptop, points, and reacts.
- The camera cuts. Close-ups, overheads, low angles, and insert shots replace one locked wide shot.
- The set is dressed. Wood walls, clutter, props, and colored practical light make the room specific.
- The series state stays on screen. A day counter and a meter sit in the top corners for the whole episode.
- Captions are large, timed to the voice, and easy to read. Some words change color.
- Comment cards show the vote that decided the day.
- Hands hold the prop. The object and the character share the shot.

## Where cook-3d is now

Checked against current stills, not the older finished Short at `output/day01/day01.mp4`.

- chef dev stands stiff. Arms hang. The face uses circle eyes and one simple mouth. The apron keeps one black skull.
- The hook kitchen is a blank wall, a pale window, and a nearly empty counter.
- Cook shots hide the chef. The boil, chop, and taste frames show food or block hands, with no reaction.
- Taste POV hands read as stacked cubes and black sticks. The fork is a white comb.
- Vote plates are tilted toward the camera like signs. The hands barely hold them.
- Garlic slices read as pale hex blobs.
- Captions sit across the chef's chest and face. The title is a short top line, then gone.
- There is no day counter during the episode, and no A/B card on the vote.
- Later still fixes are not in the finished Short yet.

## Keep

- Original chef dev and the kitchen pack.
- Faceted low-poly models built in `blender/build_and_render.py`. No imported meshes.
- Real cook behavior from `.grok/rules/food-accuracy.md`.
- Eevee, 1080x1920, 30 fps, and the memory budget.
- Still checks at 540x960. Do not render whole shots until a pass is approved.
- Upload stays off.

## Plan

Do these in order. Each step ends with stills before the next step starts.

### 1. Make chef dev act

This is the largest gap.

- Keep circle eyes and one simple mouth. Do not add a talking mouth rig.
- Keep one skull on the apron. Do not add a necklace skull.
- Add brows, a blink, and a small look toward the camera or the food.
- Give the body idle weight: a slight sway, a head turn, and arms that rest in a pose instead of hanging dead.
- Keep chef hands as rigid blocks. Do not add fingers and do not animate fingers.
- Hold both vote plates flat, one in each hand, food on top, block hands under the plates.

Still check: hook face, hook body, taste hands, vote hold.

### 2. Cut the camera like a Short

- Open on a closer chef shot, then cut to the kitchen.
- On cook steps, keep a chef reaction or over-shoulder when the step allows it. Use the food close-up as the insert, not the only shot.
- Frame the vote so both flat plates and both dishes read, with `You vote!` still in frame.
- Keep each shot on one readable action.

Still check: hook, chop, boil, taste, vote.

### 3. Dress the kitchen and light it

- Add a few fixed kitchen props: shelf, towel, utensil crock, backsplash, and a couple of counter items that stay in the same place every episode.
- Strengthen contact shadows and the key light so the chef separates from the wall.
- Give kitchen, food, and cloth surfaces visible low-poly texture instead of flat solid color.
- Keep the warm kitchen palette. Do not switch to Kevin's dirty-room set or neon practicals.

Still check: hook wide, ingredients table, stove.

### 4. Keep the series frame on screen

- Add a small original day badge, `Day 1/30`, that stays up for the episode.
- Move captions to the lower third so they stop covering the face.
- Keep the current colored caption words.
- On the vote, show two original cards: `A grilled cheese` and `B fried egg rice`.
- Do not copy Kevin's comment-card layout, usernames, or meter art.

Still check: composed hook, boil, and vote frames with captions.

### 5. Finish the models that still fail the still check

From `output/day01/model-review.md`:

- Taste and vote hands stay block hands. They do not need fingers.
- Fork tines need to face up with the bite on them.
- Grilled cheese needs toasted edges and melted cheese.
- Fried egg rice needs visible rice grains.
- Garlic slices need a thin oval and a cut face.
- Hat pleats need a softer crown, not rectangular tabs.
- Table garlic needs a papery bulb, stem, and roots.
- Flame jets can stay faceted if the blue base and orange tip still read.

Still check: the same model stills already used for review.

### 6. Put the approved stills into one Short

Only after the stills pass, and only when asked:

- Re-render the Day 1 shots that changed.
- Recompose `output/day01/day01.mp4`.
- Verify the Short and update `output/day01/verification.md` and `output/day01/model-review.md`.
- Leave upload off.

## Done when

A Day 1 still set shows chef dev talking and holding props, a dressed kitchen, readable food, captions off the face, a day badge, and a flat two-plate vote. The finished Short is updated only after that.
