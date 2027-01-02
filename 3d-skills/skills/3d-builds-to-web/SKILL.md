---
name: 3d-builds-to-web
description: "Turn a Claude 3D Builds model into a Three.js web page, such as a scroll page where the parts come apart, without Blender. Use when a 3D Builds design should go on a web page, when making a new object in 3D Builds for one, or when such a page must catch up with a changed model. Not for a Blender model (use blender-to-web), or for a 3D Builds design with no web page."
---

# 3D Builds to web

The model is the source: its parts are exported, shrunk and drawn by the page, so page and model match. Do the steps in order, since a later one is redone when an earlier one changes the shape.

## 1. Load the skills

Load `threejs-performance` and `threejs-materials` (from [CloudAI-X/threejs-skills](https://github.com/CloudAI-X/threejs-skills)) and `playwright-cli` before writing any code. If the object or the page is still undecided, settle it with the user first.

Done when each installed one has been loaded in this session, and the user knows which are missing.

## 2. Make the model

For a new model, go straight to `create_from_type` with the 3D Builds type: its result carries the full instructions, about 48,000 characters, which `describe_type` would print a second time. For an existing one, start with `list_files`.

Follow those instructions. If the user wants it cheap, use one background job, or none for a small change.

A two-sided cut (`both: true`) takes the total depth, so a cut through 180 mm of tank needs more than 180, not 90. The build says "It removes nothing" or "closed cavity" when it falls short.

Done when the build lists no overlap and the design is saved.

## 3. Run the safety check

Run it now if the design calls for one under the type's "Safety" section: it is for a child, holds a person's weight, or could cause serious injury or fire, even as a concept. `--help safety` on the design's command says how. A wish to keep it cheap is a reason to tell the user what the check costs; only their word skips it.

Done when every fault found is designed out, or the user has chosen to leave it. Faults that stay are named on the page and in the reply.

## 4. Export and shrink the parts

Export each part with the design's own command, in parallel: `<cad script> <root>/project --body NAME --stl parts/NAME.stl`. A part comes out in its own axes. Compare its bounding box with the build's list: if they differ, the part needs its placement applied.

Then, from a scratch folder:

    npm i --ignore-scripts meshoptimizer@0.22.0
    node <this skill>/scripts/parts_to_json.mjs parts site/parts.json [--skip carafe] [--error 0.12]

If `npm i` stops on a certificate error, rerun only that command with the Bash sandbox off. The conversion itself runs inside it.

The script prints each part's triangles before and after, its error in mm and its box.

Skip round glass and redraw it in Three.js as a `LatheGeometry` from the radii in its part file: one glass jug exported as 6.7 MB.

Done when every part is in `parts.json` or redrawn, and the file is under about 300 KB.

## 5. Write the page

Read the `pages` and `design` topics of the artifacts `guide`. If the user already has a page made this way, read it with `read_artifact` and reuse its code.

`parts.json` holds, for each part, `p` (base64 Int16 positions, in 1/50 mm, Z up) and `i` (base64 Uint16 triangle indices). For Three.js, which has Y up, a vertex is `(x, z, -y) / 50`. Get the normals from `toCreasedNormals`.

What an earlier page, an exploded coffee machine, settled:

- **Glass:** plain opacity. `transmission` shows only opaque objects, so a clear tank behind a glass jug would vanish.
- **Canvas textures used as colour**, such as the floor shadow: `colorSpace = THREE.SRGBColorSpace`.
- **First frame:** `await renderer.compileAsync(scene, camera)` while a `#state` line still says it is loading. Remove `#state` once the model can draw; the screenshot script waits for that.
- **Drawing:** only on scroll, drag or resize, with the pixel ratio capped at 2.
- **Framing:** fit the camera to the parts' boxes on every draw. On a phone, spread the parts less sideways and more upwards.
- **Labels:** point at solid material. A bent pipe or a ring has an empty centre, so give it its own point.
- **Captions:** fade each as it leaves its place, or it slides over the model on a phone.

## 6. Test it

With the Bash sandbox off:

    bash <this skill>/scripts/page_shots.sh SITE_DIR OUT_DIR [STOPS]

It opens the page at computer and phone size side by side, scrolls to STOPS even positions (default 8), drags the model, and writes `desk.png` and `phone.png`. It exits 1 on a script error, a failed request or sideways overflow.

For a page with N equal caption sections, use 2N − 1 stops: one on each caption and one halfway to the next, where text can slide over the model.

Look at both pictures. Done when the script exits 0 and both look right after the last change to the page, however small.

## 7. Save it

Publish `index.html` and `parts.json` with `publish_files`. In the reply, give the link, the faults that remain, and what was not tested.

## When the model changes

Export the changed parts, run steps 4 and 6 again, and update the part count, names and captions on the page.
