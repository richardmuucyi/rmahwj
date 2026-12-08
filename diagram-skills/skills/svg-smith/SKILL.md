---
name: svg-smith
description: Create, reproduce, fix or verify any SVG — brand logos, product marks, icons, emblems, badges, simple illustrations, flat people-and-props scenes in the unDraw register (faceless figures, a soft blob, one accent colour) drawn from a posable kit, and dense richly detailed illustrated scenes (isometric islands, towns, machines) designed and reviewed through craft lenses. Use whenever someone wants an SVG or vector made, a logo recreated/vectorised/recoloured/resized, an icon or badge designed, or an existing SVG cleaned up, split, shrunk or debugged — including symptom-phrased problems like a logo file that is absurdly large, artwork that breaks or blurs at small sizes, or two SVGs on one page corrupting each other's colours. Fires even when nobody says "SVG". NOT when a raster image is itself the deliverable (raster image generation), though for figurative marks this skill takes a flat generated image and vectorises it. NOT for editing or upscaling photos, NOT for diagrams generated from structure or data (d2-diagram / mermaid-visual-review), NOT for multi-page HTML documents or walkthroughs.
---

# SVG Smith

Produce vector files that are actually right, and know they are right before handing them over.

## Two rules that carry the whole skill

**1. Never draw a mark you could have fetched.**
A logo drawn from a text description looks plausible and is wrong in ways nobody can predict.
A real case: working from a prompt that said "pearl hairpins and circular beads", the result
was a radiating sunburst headdress over a white face. The actual mark has a cloud of
overlapping spheres and a *red* face — inverted polarity, different construction,
unrecognisable. No amount of tweaking converges from there. The fix is not better drawing; it
is going and getting the file.

**2. Never ship an SVG you have not rendered and looked at.**
Another real case: the largest logo-shaped SVG on github.com's homepage turned out to be
**the Vodafone logo**, from a customer carousel. The XML gave no hint. One render did.
Rendering also catches white-on-white, marks that dissolve at 48px, and the moment you
discover that the colourway you built is not the colourway the brand actually ships.

Everything below is machinery for obeying these two.

## Which lane are you in

| The request | Lane | What dominates |
|---|---|---|
| "make me the X logo", "vectorise this brand mark", "recreate the Y icon" | **A — Reproduce** | Finding the real artwork; fidelity is measurable |
| "design an icon for my app", "a badge for this project" - geometric or iconographic | **B — Author by hand** | Design intent; fidelity is a judgement call |
| "an SVG of a fox reading", a face, a figure, an animal, a mascot - anything **figurative** (flat people in a scene: Lane D) | **B4 — Generate, then vectorise** | Go there FIRST; do not open with hand-drawing |
| "clean up / recolour / resize / split this SVG I have" | **A, minus the hunt** | You already hold the reference — probe, transform, verify |
| "vectorise this image / make this PNG into an SVG" | **A, with the image as the target** | Identify what the image *is*, then fetch it — see below |
| "a dense, richly detailed scene", "an isometric town / island / machine", "make it as rich as that illustration" | **C — Dense scene** | Density built on purpose, reviewed lens by lens against a reference |
| "an unDraw-style illustration", "flat people with a laptop / chart / megaphone", a person doing something in a product-UI scene | **D — Flat people scenes** | The posable kit draws the people; never hand-type a figure, never fetch the style library's files |

If a request mixes them ("our logo but as a flat mono icon"), fetch first, then author from
the real geometry. Never author the part you could have fetched.

**Being handed a raster does not mean you should trace it.** "Here is a PNG of the Acme logo,
make it a vector" is still Lane A: identify the mark, fetch the official vector, then confirm
it is the same thing by rendering your result beside their image. Tracing throws away the
vendor's real curves and gradients to reproduce a lossy screenshot of them. Trace only when
the artwork is genuinely unpublished — someone's own sketch, a screenshot of something dead —
and say on delivery that it is a trace.

---

## Lane A — reproduce an existing mark

### A1. Find the real artwork

Work down this list and stop at the first thing that yields a true vector:

1. **The brand's own asset pack.** `<brand>.com/logos`, `/press`, `/brand`, `/media-kit`,
   `brand.<domain>.com`. Often a zip of proper SVG/PDF/PNG in every variant. This is the
   authoritative source, and it also settles colour questions that guesswork gets wrong.
2. **Inline `<svg>` in the site's own header or nav.** Load the homepage and enumerate `<svg>`
   elements with their `viewBox`, path count and fills.
3. **The product's own `favicon.svg`.** On a product domain this is very often the real mark,
   already isolated and pure vector — `copilot.microsoft.com/static/cmc/favicon.svg` is the
   whole Copilot ribbon, gradients and all, in 3.4 KB.
4. **Linked `.svg` assets — and walk the stylesheets, not just the HTML.** Scrape `img[src]`
   and any `.svg` URL in the raw markup, then *also* iterate `document.styleSheets` and every
   element's computed `backgroundImage`/`maskImage`. One retail brand carries 159 inline SVGs,
   none of them the logo: the mark is a CSS `background-image` on an empty `<span>`, so its URL
   lives only in a stylesheet and is invisible to markup scraping. That sweep also tends to
   surface variants (a desktop and a mobile cut), which then need A3 treatment.
5. **Only if all of that fails**, trace with `scripts/svg_trace.py` — and say plainly on delivery
   that it is a trace, not the official geometry. See "When tracing is actually the answer" below
   for what it costs.

Do not stop at the first plausible file. **Two "identical" logos are often not the same logo**,
and the difference is invisible in the XML — see A3.

### A2. Interrogate what you found

```bash
python scripts/svg_probe.py candidate.svg
```

This answers the questions that decide whether the file is usable at all:

- **Is it really vector?** One major vendor's flagship mark is a `clipPath` over an embedded
  base64 **JPEG** — 27 KB of photo. The path is vector; the colour is not, and it will not scale.
- **Does it depend on a font?** A `<text>` element renders differently anywhere the font is
  missing. Outline it, or say so on delivery.
- **What is the *artwork* bbox**, as opposed to the viewBox? Everything downstream — placement,
  canvas size, comparison — keys off the artwork box, and the two are rarely equal.
- **Will its ids collide?** Every exporter names its gradient `paint0_linear`. Two such files
  inlined on one page silently corrupt each other.

### A3. Assume variants differ until you prove otherwise

Brands ship the same mark at several sizes, and sometimes those are **different drawings**.
Two sparkle marks from one vendor are both perfectly square, so aspect ratio cannot separate
them — but normalised and diffed they are **37.7% apart**: one plump, one thin. Picking the
wrong one ships the wrong logo. Another vendor's 24px and 16px marks, through the same check,
came out **1.03% apart** — genuinely one logo at two grid optimisations.

So when you find more than one candidate, diff them against each other:

```bash
python scripts/svg_check.py variant_a.svg variant_b.svg
```

MATCH means either is fine — take the higher-precision one. MISMATCH means you have a decision
to make, and the answer is usually whichever the brand uses as its primary product mark, not
the one buried in a docs site.

### A4. Place it on a clean canvas

```bash
python scripts/svg_place.py src.svg --out mark.svg --square 800 --art-height 600 \
    --namespace acme- --prune --title "Acme mark"
```

Use `--square` for square-ish marks; **omit it for lockups** and let the canvas be derived.
This matters: a reversed lockup that drops its tagline is *wider* than the primary one, and
forcing both into one assumed canvas width silently overflows and clips the wider. That exact
bug scored 49.5 on the diff below, versus 8.5 once the canvas was derived from the artwork.
The script warns when artwork exceeds canvas — which is why it is a script rather than
arithmetic done in your head.

`--namespace` whenever more than one SVG might share a page. `--prune` after deleting elements;
it took one emblem lockup from 107 KB to 64 KB by dropping defs nothing referenced any more.

### A5. Verify, and prove the verification works

```bash
python scripts/svg_render.py mark.svg src.svg --sizes 512,128,48 --bg light,dark --out sheet.png
python scripts/svg_check.py mark.svg src.svg
```

Read the contact sheet yourself — that is the step that catches wrong-artwork and
invisible-on-background. Then `svg_check` gives a number and, more importantly, a *scale* for
that number: it always compares the reference against itself nudged a few pixels, so you can
see what a trivial misalignment costs. Your difference is reported as a multiple of that.

- **≤ 0.6x** — match; residual is antialiasing.
- **~1x** — consistent with resampling fine detail. Confirm by eye that the diff is edge
  outlines, not solid regions. Marks with microscopic type (an emblem with circular lettering)
  legitimately sit here.
- **> 3x** — not the same artwork. Stop and look.

That last verdict is also usable in reverse, as *positive* evidence. If you redraw a mark for
small sizes, the redraw should score as a MISMATCH against the original — that is proof you
actually redrew it rather than rescaling it. One run measured its 16px drawing at 4.98x the
noise floor and used that to justify shipping it as a separate file.

If it reports the harness is untrustworthy, believe it: a nudged reference barely changed the
score, so the comparison can detect nothing. Usually both renders are blank — a white mark on
a white background. Re-run with `--bg dark`.

**A check that cannot fail proves nothing.** That is why the control is built in and always
runs, rather than being something you remember to do.

**And one number cannot fail in a second way: by measuring the wrong thing.** `svg_check`
answers "is this the same artwork?". Once you are producing geometry rather than fetching it,
the live question becomes "is this *good* geometry?", and a whole-image mean cannot see it — a
staircased edge, a 1px rim, a 20px kink each touch a fraction of a percent of pixels. On one
reconstruction the score read 0.58x, 0.52x, 0.49x, 0.27x — inside MATCH throughout — while the
file successively held all three, plus a joint the blur had rounded off. Every one was caught by
measuring something else. Run `svg_verify.py` on anything you drew, traced or reconstructed, and
look at a magnified crop; keep `svg_check` for the question it is actually good at.

### A6. When tracing is actually the answer

Almost never, for anything a company still publishes: a trace of a gradient mark came out 112x the size of the vendor's file and
never scored MATCH. Trace only when the artwork has no published vector (a defunct brand, a scan, a client's own sketch):

```bash
python scripts/svg_trace.py sketch.png --out mark.svg --mono     # flat/line art
python scripts/svg_trace.py logo.png  --out mark.svg --colors 8  # colour art
```

It reports fidelity against the source and says when the trace is too poor to ship. The penalty is a **gradient** problem: flat
two-colour art traces cleanly, which is what makes B4 work. If the result matters, look harder for real vector artwork instead of
tuning the tracer. The measurements: `references/tracing.md`.

---

## Lane B — author something new

### Before anything: is this figurative?

This decides the method, and getting it wrong is expensive. The split is evidence from real
work, not taste:

- **Geometric or iconographic** — icons, abstract marks, badges built from primitives, anything
  you could describe as shapes and spacing. **Hand-author it** (B1-B3). Hand-drawn marks in this
  register have come out clean first or second time.
- **Figurative** — a face, a body, an animal, a mascot, anything with anatomy. Two routes work,
  and the thing that kills you is neither of them:

  **What fails is hand-TYPING path coordinates.** One figure took eight drafts that way, peaked
  well below its references, and was rejected on sight. You cannot see what you are drawing, so
  each fix breaks something else.

  **B4 — generate, then vectorise.** Fastest and cheapest. Measured head-to-head: 182k tokens,
  27 minutes. The cost is provenance (the base is machine-generated, which matters for a
  commercial brand) and file size — tens of KB, not single digits.

  **Parametric authoring.** Write a small script that *generates* the geometry — splines, tapers,
  computed periods — and render every iteration. This converges too: a run that took this route
  produced native geometry and eleven deliverables, at 239k tokens and 33 minutes. Its first five
  versions were as bad as any hand-typed attempt (it read as a goat, then the ears fused, then it
  read as tusks, then wings) — the difference is that a fast render loop let it keep correcting.

  Pick B4 for speed, or parametric when provenance matters, when you want native compact geometry,
  or when the mark needs many coordinated variants. Do not pick hand-typed path data.
  `references/authoring.md` has the parametric method in detail — read it before choosing that
  route, because doing it badly collapses back into hand-typing.

### B0. When there is nobody to ask

In a headless run (a subagent, a scheduled job, a batch) do not stall, and do not pretend a default was a decision. Write the
questions you would have asked into your notes, state the assumption you proceed on for each, and deliver anyway.

### B1. Decide what actually needs asking

Ask **once**, batched, and only what changes the artwork: where it will be used and how small it gets, the colour commitment
(`currentColor` or fixed brand colours), and the style register when the brief is open. Decide the rest and state the assumption in
one line (canvas size, padding, id naming, `<title>`). If the user gave a reference image or named a style, infer from it and do not
re-ask. Do ask what only they know: the business name, who it is for, where it will physically appear. Never ask what a script can measure (legibility at 16px, contrast, whether two
variants match). When a question cannot be answered and would change the geometry, build both answers. Say plainly what you cannot
settle for them: trademark clearance, and whether a silhouette reads as intended. The reasoning and examples: `references/what-to-ask.md`.

### B2. Construct

This is the **hand-authoring** path. If the mark is figurative, you should not be here — go to
B4. Hand-drawing a face or a figure does not converge, and no amount of care in this section
substitutes for using the right method.

Build on a square viewBox (800×800 is a good default) with the artwork inset ~10–12% for clear
space. Prefer a few deliberate paths over many fragments — someone will open this file. Group
semantically with ids that say what a thing *is* (`#body`, `#leaf`), never where it sits
(`#path12`).

Read `references/authoring.md` before drawing anything with symmetry, strokes that must survive
scaling, or geometry you would otherwise hand-compute.

**Drawing a figure reserved out of a filled disc — a siren, a face, a crest — is the hardest
thing in this lane. Read `references/figurative-marks.md` first.** It costs a minute and saves
several drafts: the proportion ratios that decide whether a topknot reads as a topknot or a hat,
why a small figure floating in disc colour can never be fixed by tweaking features, and why any
line you place near a face gets recruited into the expression.

### B3. Verify

**If the client named marks to be like — "something like Starbucks and CHAGEE" — those are the
acceptance gate, not flavour text.** Fetch them (Lane A) and measure against them BEFORE you
deliver:

```bash
python scripts/svg_quality.py mark.svg --against starbucks.svg chagee.svg
```

This is not optional politeness. In the case that produced this rule, the references were named
in the opening request and sat on disk the whole time, and the mark was delivered without ever
being compared to them. It came back rejected, the comparison took two minutes, and it showed a
silhouette-structure gap of nearly 2x that no amount of curve-tuning would have closed. Running
it first would have saved three drafts and the rejection.

If the mark scores far below the named references, say so and change approach — do not deliver
it with a hopeful note attached. Delivering something you have not checked against the client's
own stated bar puts the burden of quality control on them.

Beyond that comparison, the render is the verification:

```bash
python scripts/svg_render.py icon.svg --sizes 512,128,48,24 --bg light,dark,mid --out sheet.png
```

**Proof it in the place it will actually live.** A size ladder on a neutral square tells you the
mark still has pixels; it does not tell you the mark still works. Mock it onto the real artefact —
the can, the shopfront, the nav bar, the tab strip — at the real size. One run did exactly this
and found a badge that survived its size ladder collapsed into an insect-like smudge at 16-32px
in situ, which is what drove three separate small-size tiers instead of one scaled file.

Look at the smallest size first — that is where designs fail. Check it survives every ground
you intend to claim. If you built something meant to be symmetric, prove it:

```bash
python scripts/svg_check.py mark.svg --mirror
python scripts/svg_quality.py mark.svg --against ref-a.svg ref-b.svg
```

`svg_quality` will not tell you whether a mark is beautiful. It will tell you whether it has
markedly less silhouette structure than the marks you are being compared to — which is the most
common, most fixable reason original work reads as cheap.

### B4. Generate, then vectorise — the route for figurative marks

For figurative artwork (a face, a figure, anything with anatomy), do not hand-type path data. If two or three hand-typed drafts
have not converged, stop: the method is wrong, not the effort. Parametric authoring is the other route that works (the Lane B gate
above). The route is one command once you have a generation you like:

```bash
python scripts/svg_vectorise.py generated.png --out mark.svg --ink "#1A3566" --square 800
```

It refuses a broken file (three gates: flatness, blob count, worst tile). For the generation, ask for **absolutely flat colours,
exactly two, no gradients, no shading, no texture, no drop shadow, hard edges**. Tell the client what they are getting: looser
geometry, files of tens of KB, and a machine-generated base, which is a provenance question for a brand.
The gates and the measured case: `references/generate-then-vectorise.md`.
A redraw of an existing figure (the owner's mascot, not a new one) is graded against it before delivery: Lane D's D6
(`scripts/ref_pairs.py`, a fresh grader, `finish_check.py --graded`).

---

## Lane C — dense illustrated scenes

For scenes whose job is to inspire through density and rich detail: floating islands, isometric towns and harbours, machines, fantasy
cities. Build them **by script, never by typed coordinates**, and render after every change.

**Before you start a scene, read `references/dense-scenes-steps.md` (the steps below in full) and `references/dense-scenes.md` (the ten
craft lenses).** The steps in one line each:

- **C1. Pick the reference and the route**: one or two dense references, and line-and-pattern or layered painting, decided out loud.
- **C2. Plan the composition in words** before any code.
- **C3. Build with `scripts/iso_scene.py`**, starting from `examples/tea_village.py`. Keep the default flat finish.
- **C4. Review lens by lens**, then `python scripts/finish_check.py scene.svg --route flat` (or `lines` / `painting`) must pass, then
  critic rounds with the brief in `references/critic-brief.md`, word for word, each with a fresh agent. The author never grades its own scene.
- **C5. Show it beside the reference**: `scripts/scene_compare.py sheet` and `crops`.

---

## Lane D — flat people scenes

Faceless people with large props on a soft blob, one accent colour (the unDraw register). The people come from a
posable kit, so a new idea or pose costs a few parameters, not hand-typed figure paths.

**When a request names a style library (unDraw or others), judge by the written rules and by eye; never download or measure its files.**
Their licences forbid that kind of processing, and drawing in a style needs none of it.

- **D1. Name the idea and its prop**: one action for the person, one large prop that carries the idea.
- **D2. Compose in words**: who faces what, which prop is big, where the two or three accent spots go.
- **D3. Build with `scripts/flat_people.py`**: draw each `Person` first, then place props at its anchors (hands,
  seat). A pose the presets lack is `joints={...}` (a `spine` lean, a `neck` tilt); turn bodies with
  `view="three_quarter"`; for a page banner fill the frame and let the bottom edge crop the figures. For complex
  organic poses, animals or vehicles no angles can give, see the fallback routes in `references/flat-people.md`:
  `svg_vectorise.py --palette` handles simple organic silhouettes only (auto-tracing hits a hard ceiling on straight
  machinery, concentric circles and two-tone folds); for commercial smoothness on mixed geometric + organic scenes,
  use the generated flat PNG as a measured underlay with native geometric primitives + smooth low-node Bezier fits.
- **D4. Gate and look**: `python scripts/finish_check.py scene.svg --route people` must pass, then render at 320 and
  960 px and look. If the owner named a set to match, show the scenes beside two or three of its pictures. Keep a
  copy of the builder before a change; when a gate flags something after it, rebuild the old version and run the
  same gate before taking the flag as yours (two banners' outline flags, blamed on a polish, were there before it).
  When the scene goes into a page with a dark theme, screenshot it in that page in light and dark: a scene with a
  filled backdrop needs a dark variant or a backdrop that follows the theme before it ships (a sign-in scene passed
  the gate and two grading rounds, then its pale blob and white door glared on the dark page).
- **D5. Critic**: the Lane D brief in `references/critic-brief.md`, a fresh agent, at most two rounds.
- **D6. Grade any figure redrawn from a reference** (the owner's mascot, a character, a traced logo): the critic in
  D5 judges whether the scene reads and will not catch a badly drawn claw. Run `scripts/ref_pairs.py REFERENCE.png
  REDRAW.svg --scene SCENE.svg --out DIR --departures "<every deliberate change>"` (or `none`; it refuses to run
  without it, and refuses a scene that does not hold the redraw's own path data), give `DIR/brief.md` word for word to a fresh general-purpose agent, save
  its reply verbatim as `DIR/grade-N.md`, and deliver only when `finish_check.py REDRAW.svg SCENE.svg --graded DIR`
  shows no `ungraded`. Never grade the figure yourself. The rules for rounds are under the likeness brief in
  `references/critic-brief.md`.

The style rules, the rig, a worked example and the fallback: `references/flat-people.md`. Four worked scenes:
`python scripts/flat_people.py --demo <dir>` (source in `examples/flat_people_demo.py`).

---

## The harness

Headless Chromium via Playwright, because `getBBox()` resolves transforms, clips and text
metrics that no XML parse can. Every script takes `--help`. Script paths in this file are
relative to this skill's folder.

| Script | Question it answers |
|---|---|
| `scripts/svg_probe.py` | What is this file really — vector or raster, font-dependent, what's the artwork box, will its ids or classes collide, is the figure a knockout? `--set` compares several files to each other. |
| `scripts/svg_render.py` | What does it *look* like, at every size and on every background I claim to support? Its output is a contact sheet (each render letterboxed into a captioned square): never read positions or cut crops from it as if it were the drawing; to measure, render edge to edge, as `ref_pairs.py` does. |
| `scripts/svg_check.py` | Is this the same artwork as the reference — and can this comparison actually detect that it isn't? |
| `scripts/svg_verify.py` | Is the geometry itself sound — corners where none were intended, per-feature size errors, staircased edges? |
| `scripts/svg_place.py` | Put artwork on a canvas at the right size, ids namespaced, dead defs pruned. |
| `scripts/svg_optimize.py` | Strip needless coordinate precision, and refuse to write the file if the render changed. |
| `scripts/svg_trace.py` | Raster to vector, with fidelity measured against the source. |
| `scripts/svg_quality.py` | Is this mark as visually structured as the marks I am aiming at? |
| `scripts/svg_vectorise.py` | Generated flat raster to delivered vector in one gated command. `--detect-palette` inspects flat colours; `--palette "#src=#brand,..."` traces in colour and remaps to brand hexes (Lane D Hybrid route). |
| `scripts/ref_pairs.py` | Is this redraw the same figure as its reference, part by part? Builds reference-left / redraw-right crops at 2x, the filled-in likeness brief and `evidence.json` (the redraw's hash) for a fresh grader; `finish_check.py --graded DIR` then gates on that grade. |
| `scripts/finish_check.py` | Lane C gate: fails a scene on student-work tells (airbrush overlays, see-through grey shadows, hairline share, blur, clip paths that draw nothing). `--route flat\|lines\|painting` (no browser), or `--route people` for Lane D: flat fills, one accent hue, accent share, namespaced ids (renders once to measure the accent). |
| `scripts/flat_people.py` | Lane D toolkit: `Palette`, `Scene`, `place_traced`, the posable `Person` and the `PROPS`; `--pose-sheet` and `--demo` write the pose sheet and four worked scenes. |
| `scripts/scene_compare.py` | Lane C: `sheet` lays out reference \| before \| now at one height; `crops` saves zoom crops by fraction boxes (run twice with the same boxes for before/now); `measure` prints strip scores (Lens 2), subject frame fill from group ids (Lens 3) and whether the animation runs (Lens 9). |
| `examples/tea_village.py` | Lane C worked example at the designer finish: run with `--out` outside the skill; read its docstring before building a scene. |
| `scripts/iso_scene.py` | A toolkit (not a command) for Lane C: isometric projection, culled faces in crisp plane tones (flat finish, the default), cast shadows, columnar rock undersides, rounded machinery, depth sorting. `--demo out.svg` builds a sample scene and checks it is well-formed. |

If Playwright is missing: `pip install playwright && playwright install chromium`.

These run headless and write only where told. Prefer them over driving a browser through an
MCP for this work — that route blocks `file://`, needs a local web server, and scatters
screenshots through the working directory.

---

## Delivery

Save finished files where the user asks. If they name no place, save next to the source file,
or in the current folder when there is no source file. Name each file after the brand or
subject and its variant (`acme-mark.svg`, `acme-lockup-reversed.svg`).

Then say plainly, a line or two each:

- **What it is and where it came from.** If the file contains a brand's actual published
  artwork, say so — that is materially different from an original drawing and it changes what
  the user may do with it. Note the trademark reality once, without lecturing.
- **What you verified, and what you did not.** Quote the diff number *with* its control so it
  means something. Never call a resampling-limited result "pixel perfect".
- **Any constraint baked into the file**: a wordmark that is white and vanishes on white; a
  background shape that is load-bearing rather than decorative; a `<text>` element needing
  outlines for portability.

Clean up scratch renders and probe output. Leave the working tree as you found it.

## Enforced rules

| Rule | Enforced by |
|---|---|
| Never ship a pixel-staircased auto-trace (`>4` consecutive micro-step segments `< 0.45%` of viewBox, measured in each path's own transform space) | `scripts/finish_check.py --route people` (`staircase <= 4`, per-element transform scale) + `scripts/svg_vectorise.py` (`--upscale 1` default + staircase exit 4) + `tests/test_people_gate.py::test_nested_scale_does_not_leak_to_top_level_paths` |
| Never emit unprefixed IDs into a Lane D `Scene` | `scripts/_fp_core.py::Scene.add()` (raises `ValueError` naming `scene.uid()`) + `scripts/finish_check.py --route people` (`unprefixed=0`) + `tests/test_fp_core.py::test_scene_add_rejects_unprefixed_ids` |
| Never silently drop typos in `Person(colours=...)` or reject `z=` on `Person.draw()` | `scripts/_fp_person.py` (`COLOUR_KEYS` validation with `'headwear' -> 'hijab'` hint; `Person.draw(..., z=0)`) + `tests/test_fp_core.py::test_person_draw_z_order_and_colour_key_validation` |
| Never waive `finish_check` exit code 1 for dual-brand / fixed-mascot scenes | `scripts/finish_check.py --route people --brand-hues 2` (default remains strictly `<= 1`) + `tests/test_people_gate.py::test_brand_hues_flag_allows_dual_brand_mascot_only_when_explicit` |
| Never let a faint flat tint silently collapse into white during `--palette` tracing | `scripts/svg_vectorise.py` (refuses any `--palette` colour matching `< 0.05%` of pixels and directs to `--detect-palette`) |
| Never hue-drift skin shadows out of the `10-45°` skin band | `scripts/_fp_core.py` (`flat_shade()` scales RGB luminance without hue shift by default) + `tests/test_fp_core.py::test_flat_shade_preserves_skin_hue_band` |
| Never leave `.pyc` / `__pycache__` inside the skill folder | `sys.dont_write_bytecode = True` in every script + `PYTHONDONTWRITEBYTECODE=1` in `tests/conftest.py` + `tests/test_docs.py::test_no_pycache_in_skill` |
| Edit the canonical skill folder, never a gitignored local mod mirror | `tests/test_docs.py::test_canonical_and_local_mod_copy_in_sync` |
| No gradients, filters, images, text, outlines, or opacity in Lane D scenes | `scripts/finish_check.py --route people` + `tests/test_people_gate.py` |
| No hand-copied style-library files; every public script documented | `tests/test_docs.py` (`test_style_library_rule`, `test_every_public_script_in_harness_table`) |
| Never deliver a figure redrawn from a reference without a fresh agent's part-by-part grade of that exact file | `scripts/ref_pairs.py` (crops, brief, `evidence.json` hash) + `scripts/finish_check.py --graded DIR` (`ungraded` until a `grade-N.md` newer than the evidence; `ungraded` again once the file changes; `grade-fail` on Overall FAIL) + `tests/test_ref_grade.py` |
| Never send a likeness brief without the deliberate departures, or with a scene that shows a different figure | `scripts/ref_pairs.py` (`--departures` required, written into `brief.md`; exits 2 when under 98% of the redraw's path data is in `--scene`) + `tests/test_ref_grade.py` (`test_departures_must_be_stated`, `test_scene_that_does_not_draw_the_redraw_refused`) |
| A likeness grade places every fault in reference pixels, never in PNG pixels | `scripts/ref_pairs.py` (pairs rendered edge to edge with rulers in reference pixels; the brief asks for ruler positions) + `tests/test_ref_grade.py::test_rulers_read_in_reference_pixels` |
| Never explain a staircase fail by guessing which part causes it | `scripts/finish_check.py --route people` prints `staircase by group` on a fail + `tests/test_ref_grade.py::test_staircase_is_attributed_per_group` |
| Inspect 300% true-vector crops for abutting seams, geometric straightness, and pedal/prop contact (judgement call) | `scripts/svg_verify.py --zoom-sheet` + blind critic (`references/critic-brief.md`) |

## Traps

`references/svg-traps.md` — specific technical failures worth reading before editing anyone
else's SVG: split subpaths and relative `moveto`, `currentColor`, load-bearing backgrounds, id
collisions, gradient coordinate spaces, complex-script glyphs.

`references/sourcing.md` — extended notes on hunting official artwork, and what each kind of
source tends to get wrong.

`references/authoring.md` — constructing original marks: symmetry, small-size legibility,
stroke handling, icon-set systems, and the design questions worth asking.

`references/figurative-marks.md` — figures reserved from a filled disc: proportion ratios,
filling the roundel, why same-fill-on-same-fill reads as a hat, and what survives a shrink.

`references/critic-brief.md` — Lane C's critic brief, word for word, and the rules for using its
answers (fresh agent each round, check its crops, stop at a plateau).

`references/dense-scenes.md` — Lane C's ten craft lenses (density routes, tonal rhythm, frame fill,
one-machine integration, rounded machinery, painted light, surface detail, hidden faces, life, the
designer finish), the
16-scene reference set with its measured density band, and the review pass.

`references/flat-people.md` — Lane D: the flat people style in words, from idea to scene, the rig and its joint
angles, the review, and the multi-colour trace fallback.

`references/reconstruction.md` — the narrow case where the hunt genuinely comes up empty and a
vendor ships a mark only as raster. Read it before tracing anything with gradients: whole-image
tracing collapses them (measured: 1 path, 459 bytes, "POOR"), and the per-region route that does
work has about ten ways to go subtly wrong, most of which render as a confident, plausible,
wrong drawing rather than an error.
