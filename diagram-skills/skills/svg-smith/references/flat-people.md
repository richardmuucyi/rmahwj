# Lane D: flat people scenes

Scenes of faceless people with large, simple props on a soft blob: the register of free product-illustration
libraries such as unDraw. Everything here is drawn by `scripts/flat_people.py` from parameters. No library file is
shipped, traced or measured; the style below is written in this skill's own words.

## The style

- **Flat fills only.** No gradients, filters, blur, drop shadows, textures or outline strokes. Lines are thin filled
  shapes: a ground line, the bars that stand for text on a card.
- **A small palette (Modern default, Classic option).** `Palette(accent=..., style="modern")` defaults to crisp near-black `#090814` ink (hair, trousers, shoes, device bezels), slate `#3f3d56` secondary dark, three clean greys (`#f2f2f2`, `#e6e6e6`, `#d6d6e3`), white, harmonized cool-neutral skin tones, four muted clothing colours (HSV saturation under 0.45), and **one accent family** (accent, dark, light, pale). Pass `style="classic"` for the softer `#2f2e41` navy register.
- **The full accent goes on two or three spots**: one top, one chart bar, one badge or rim. The pale tint is the soft backdrop. A second person in the accent, a plant in the accent and a badge in the accent is too much; give tops the muted clothing colours or white/light grey.
- **People.** No facial features. Directional 3/4 skull and jaw-tapered head (~1/7.45 of height) on an offset sturdy neck with a crisp jaw shadow, five sculpted hair silhouettes (short, bun, long, curly, ponytail) plus a gravity-draped hijab. Continuous bent-ribbon sleeves and trousers (`bent_limb`), curved anatomical calves, cropped flat cuffs with visible skin-tone ankles, sleek flat-soled shoes (with stride toe-flex and 3/4 foreshortening), and compact teardrop hands. Solid single-colour torso fills; darker tone reserved strictly for background limbs. Vary skin, hair, headwear, top (tee, long sleeves), bottoms (trousers, skirt), build (0.8 slight to 1.4 broad) and height, so a scene never shows one figure recoloured.
- **Props are large and crisp-framed:** white interiors with filled `frame_rect()` borders (zero outline strokes), rounded pill-bar placeholders, and one accent focal badge. Core `PROPS` carry 18 everyday items; `EXTRA_PROPS` adds celebration and framing helpers (`podium`, `medal_badge`, `confetti`, `leaf_sprig`, `vignette_circle`, plus `vec_numeral` for zero-font vector numerals `1`, `2`, `3`).
- **Composition.** One big blob behind, one to three people, generous empty space. Two framings:
  - **cropped** (the default for page banners): the figures fill 70-95% of the height and the bottom edge cuts them
    off; put the floor below the canvas (`floor = H + 120` for standing people 520 tall on a 640x440 canvas,
    `H + 50` for seated ones) and let the blob run off the bottom edge too. No ground line.
  - **grounded** (small spot pictures): the whole person stands on a ground line, with room around.
  The canvas clips anything outside it (`overflow="hidden"`), so a cropped scene stays cropped when inlined.
  It must read at 320 px wide in under two seconds.
- **An edge behind a figure shows through every gap in it.** A frame, card or window edge that runs behind a
  figure reappears between its legs, beside its eyes, under its arm. Route it behind a solid part (a body, a claw,
  an arm), or end it above or below the figure. On a crab banner a window's left edge showed beside an eye and as a
  ring between two legs until it was moved behind the raised claw and an outer leg.
- **Bodies that move.** Stiff upright figures in pure profile look like a kit. Lean the spine into the action
  (forward to type or listen, back to lounge or call out), turn the body three-quarter, cross the legs of a person
  who is relaxing.

These defaults were tuned by eye, beside the SG Translate Together portal's pictures, on 2026-12-05. For another
brand, pass `greys=`, `skins=`, `clothes=` and `accent=` to `Palette`.

## From idea to scene

1. **Name the idea in five words** ("a volunteer checks a translation"). Pick **one action** for the person (sit and
   type, point, call out, hold, reach up, think, wave, walk) and **one large prop** that says the rest (a laptop, a
   card with a tick, a chart, a megaphone with speech bubbles).
2. **Compose in words**: who stands where, which way they face (toward the prop), which prop is big, where the accent
   goes (two or three spots), what balances the empty side (a plant, a cloud, dots). **Never assign diverse people to
   ranked tiers** (such as 1st, 2nd, and 3rd podium steps or medal ranks) — varying skin tones and headwear across
   ranked positions accidentally implies an ethnic hierarchy. Place all people on equal ground cheering toward a
   symbolic podium or trophy instead.
3. **Build it**: draw the person first, then put props at the person's anchors, so they follow the pose.

```python
from flat_people import Palette, Scene, Person, PROPS
pal = Palette("#177b49")
s = Scene(640, 440, pal, ns="fp-check-")                # a namespace per scene: two scenes can share a page
PROPS["blob"](s, 330, 268, rx=270, ry=180, seed=4)
PROPS["ground"](s, 30, 610, 412)
me = Person("sit", facing="left", height=340, skin=1, hair="bun", colours={"top": pal.clothes[1]}).draw(s, 470, 412)
PROPS["chair"](s, me.anchors["seat"][0], 412, seat_y=me.anchors["seat"][1], facing="left", z=-1)
hand = me.anchors["left_hand"]                           # facing left, the left hand is the near one
PROPS["desk"](s, hand[0] - 60, 412, top_y=hand[1] + 10, scale=1.1, z=-1)
PROPS["laptop"](s, hand[0] - 62, hand[1] + 10, scale=1.1, view="front", z=-0.5)
PROPS["plant"](s, 80, 412, kind=0, z=-1)                 # balances the empty side and carries the accent
s.save("at-laptop.svg", "A person working at a laptop")
```

`examples/flat_people_demo.py` holds four worked scenes; `python scripts/flat_people.py --demo <dir>` writes them
and the pose sheet.

## The rig

- `Person(pose, facing, height, skin, build, view, legs, hair, headwear, top, bottoms, colours, joints)`. Poses: stand,
  walk, wave, point, hold, sit, reach, think. `facing="left"` is the exact mirror.
- `view="three_quarter"` turns the body toward the facing side: the far shoulder tucks behind the chest, the chest
  swells forward and the far side of the body shows as a darker plane (`"front"` is the default). `legs="crossed"` (with `pose="sit"` only) puts the near knee over the far
  one, its foot hanging clear of the floor.
- **A new pose is new angles, never new path data.** `joints={"r_shoulder": -20, "r_elbow": 140}` puts a megaphone
  at the mouth. Angles are screen degrees for a person facing right (0 forward, 90 down, -90 up); shoulders and hips
  are absolute, elbows and knees are bends. They are clamped to `JOINT_LIMITS`, so an elbow cannot bend backwards.
  `neck` (-15 to 35) tips the head forward to look down at a paper or a keyboard. `spine` (-25 to 40) leans the
  whole upper body, arms included, about the lower back: 10-15 forward to type, -8 to -12 back to lounge or call out.
- Names are anatomical. Facing right, the right side is near the viewer; facing left, the left side is.
- `draw()` returns anchors: `left_hand`, `right_hand`, `left_foot`, `right_foot`, `head` (its centre, after any lean
  or tilt), `head_top`, `feet`, and `seat` for `sit`. Keep hands and held props out of the face: a megaphone is held
  by its handle below the chin (`r_shoulder` 20, `r_elbow` 150), not pressed over the head. Props take a
  position and `z`; put held things at the near hand with `z=-0.5` so the hand overlaps their edge.
- Props (`PROPS`): laptop, screen, phone, card, chart (bar, line, pie), plant (3 kinds), chair, desk, megaphone,
  magnifier, envelope, bubble, check_badge, trophy, blob, ground, dots, cloud. Each uses the full accent at most once.

## Review

1. `python scripts/finish_check.py scene.svg --route people` must pass: no gradient, filter, image, text or outline;
   at most 12 distinct colours (near shades counted as one); one accent hue group; the accent on 0.5-12% of the inked
   pixels; no see-through shapes; every id carries the scene's namespace.
2. Render at 320 and 960 px (`svg_render.py --sizes 960,320`) and look: does each pose read, does the idea read small?
3. Critic: the Lane D brief in `critic-brief.md`, with a fresh agent, at most two rounds.
4. If the owner named a set the scenes must sit beside, lay the scenes next to two or three of its pictures and show
   the owner. Look at that set; never measure it, trace it or copy it into anything.

## Fallback — Hybrid & measured-underlay routes

When no set of kit angles gives the pose or subject — a cyclist pedalling, an animal trotting beside a person, a
cartwheel, a vehicle, a figure seen from above — generate a flat-palette raster as a base, then choose between two
vectorisation routes based on what is in the picture.

### Choose the right route (the honest auto-tracing ceiling)

- **Pure code (`flat_people.py`)** — first choice for standard standing/seated/pointing product-UI scenes (~15–20 KB,
  native geometry, zero generation-provenance issues, parametric edits).
- **Quick auto-trace (`svg_vectorise.py --palette`)** — acceptable **only** for simple, self-contained organic
  silhouettes with no ruler-straight bars, no concentric circles, and no subtle two-tone shading. **Hard ceiling
  (measured by blind 300% vector QA):** on clean flat editorial scenes that mix straight mechanical tubes, concentric
  wheels/rims, thin straps, or two-tone clothing folds, bitmap auto-tracing (`vtracer`) produces 65–125 KB files packed
  with 2 px pixel-staircase cubic segments, pinched straight tubes, non-circular rims, erased shadow folds, dark
  underlay seams behind pastel blobs, and anti-alias colour-bleed halos (scoring 3.5–4.5/10 vs 8.5/10 source).
- **Measured underlay + native geometry + smooth Bezier fit** — the route that ships at commercial Illustrator quality
  (~10–16 KB, razor-sharp at 300%+ zoom) whenever the generated flat scene contains geometric machinery, props,
  vehicles, or clean editorial curves.

### Route 1: Measured underlay + native geometry + smooth Bezier fit (recommended for production)

Use the flat generated PNG strictly as a **measured coordinate & palette underlay**, never as a whole-scene bitmap
trace:

1. **Measure exact geometry and sample original tones from the PNG:** read circle centres/radii, tube endpoints,
   basket/prop bounds, ground line `y`, and exact median hexes (including secondary shadow-fold tones such as a darker
   sleeve shadow and soft foliage tones). If remapping to a brand colour, remap a lightness ramp (light/mid/dark) so
   folds and leaves survive — never collapse two tones into one flat hex.
2. **Draw every geometric and structural part natively:**
   - Exact concentric rings (`A` arcs with `fill-rule="evenodd"`) for wheels, rims, hubs, and gears.
   - Ruler-straight filled bars for frame tubes, stays, chains, straps, pedals, and the continuous hairline ground.
   - Clean 5–8 node native shapes for baskets, shoes (with strictly bounded soles), and UI cards.
   - **One clean 8–12 node solid backdrop hill** placed at the very bottom of the stack so it flows seamlessly behind
     foreground wheels and limbs (never carve a backdrop around foreground masks).
3. **Fit smooth low-node cubic Beziers ONLY to organic silhouettes** (hair, head, garment main + explicit shadow-fold
   path, hands, trousers, animals, foliage) using sub-pixel contour extraction + least-squares cubic Bezier fitting
   (Philip Schneider) with degenerate micro-segment pruning — not `vtracer` pixel steps. Space the kept outline
   points for the scale the figure is placed at, not the underlay's: the staircase gate measures segments in the
   final scene, so a figure that scores 0 at 1x can fail once scaled down (a traced crab placed at 0.44 scored 7).
   Run `finish_check.py` on the scene as well as on the figure. Fix a local defect in a traced outline (a blunt
   tip, a kink) by re-spacing that outline's own points, closer at the defect and growing away from it; never lay a
   circle, hull or patch shape over it, because the join between patch and outline shows as a step.
4. **Overlap abutting body layers by 4–6 px** (dilate under-layers strictly into the neighbouring mask: neck behind
   collar, wrist behind cuff, head behind hair, ankles behind trouser cuffs/shoes) so zero white hairline seam cracks
   open at 300% zoom.
5. **Inspect 300% true-vector crops** (render the SVG at 3× resolution beside the PNG) with a fresh blind critic before
   delivery.

**When the underlay is a shaded reference** (the owner's own mascot, drawn with gradients and gloss, not a flat
generated image), flattening its colours into tones fails in three ways. Plan for each:

- **Parts of one hue merge.** A claw in front of a body differs from it only in lightness, so it lands in the same
  tone and the claw disappears into the body. Measure the lightness of each part on the reference (CIELAB L*) and
  split the tone at a threshold between them; keep the part's own seam or rim tone.
- **Shading becomes blotches.** Shadow tones flatten into pointed, lumpy patches (a shell read as a rock). Merge
  shadow tones into the base, keep the light bands, and draw a band that comes out ragged as one smooth native curve
  following the reference.
- **Thin parts vanish.** Hooked tips and narrow points thinner than the smoothing are lost. Draw them natively.

Draw the geometric parts natively from measurements too (rings, windows, eye whites, pupils, lids): a full trace of
the same mascot turned its magnifier into a balloon and its eyes into boxes. Then grade the redraw against the
reference (`SKILL.md`, Lane D step D6).

### Route 2: Quick `--palette` auto-trace (`svg_vectorise.py`, simple organic silhouettes only)

1. **Generate a flat-palette raster** on pure solid white with 4–6 flat fills, faceless styling, zero gradients, zero
   shadows, zero outlines, zero textures and zero text.
2. **Inspect the render's actual flat colours** before tracing (generators rarely land on exact brand hexes, and a
   faint backdrop tint can sit closer to white than to the target brand tint):

```bash
python scripts/svg_vectorise.py figure.png --detect-palette
```

3. **Trace and remap to brand hexes in one command** using `#src=#brand` pairs (or `--remap`):

```bash
python scripts/svg_vectorise.py figure.png --out figure_traced.svg \
  --palette "#131719=#090814,#537353=#177b49,#fbbaa3=#f2b8a2,#c3c7c4=#d8dade,#e8f1ea=#e6f2ea" \
  --namespace hyb- --art-height 440 --pad 30
```

4. **Composite with parametric UI and ground line** via `place_traced()` (only add UI cards when requested — never
   bolt unrequested cards onto a scene):

```python
from flat_people import Palette, Scene, PROPS, place_traced
pal = Palette("#177b49")
s = Scene(920, 520, pal, ns="hyb-")
place_traced(s, "figure_traced.svg", x=24, y=20, z=10)       # auto-prefixes inner ids to scene.ns
PROPS["ground"](s, 34, 886, 489, z=15)                       # crisp continuous floor under feet
PROPS["card"](s, 682, 34, scale=1.1, tick=True, z=20)        # optional parametric UI card
s.save("scene_hybrid.svg", "Flat scene")
```

5. **Gate and inspect**: run `python scripts/finish_check.py scene_hybrid.svg --route people` and inspect both
   `svg_render.py --sizes 960,320` and a **300% magnified crop** beside the raw raster. If straight lines wobble,
   circles turn lumpy, or 2-tone folds vanish, switch to Route 1.

### Provenance and licence disclosure (mandatory)

- **State machine-generated provenance on delivery**: any asset traced or rebuilt from a generated underlay must say so
  plainly.
- **Verify generator licensing before shipping**: research-only weights (for example Qwen-Image-2.1, licensed for
  research and evaluation only) may be used only for prototypes and evaluations — for shipped production or commercial
  assets, generate the flat base with a commercially licensed generator and run the exact same pipeline.
