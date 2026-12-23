---
name: blender-scene
description: Make a realistic Blender still of a place, building or landscape, from research to a checked final render. Use for a new scene, for pushing or critiquing an existing one, for re-rendering a saved scene.json, and for animating a finished scene.
---

# Blender scene

Needs Blender 5 and the `blender-core` skill from [EL4CTEO/blender-skills](https://github.com/EL4CTEO/blender-skills). `showreel` and `visual-critique`, named below, are optional and not part of this plugin: without them, do that step by hand.

One script, `scripts/scene.py`, builds, checks and renders. It refuses the final render until this exact version has been checked. Run it, and every Blender call, with the Bash sandbox off.

Read [references/lessons.md](references/lessons.md) before step 2. For a single specialist job (rigging, export), start from `blender-core` instead; for an intro or a video that does not start from a finished scene, use `showreel`. After changing the script, run `python3 scripts/scene.py --self-test`.

## 1. Research the real thing

- Find photos of the real place from the chosen viewpoint and time of day, and look at them. If none can be opened, ask the user for one and carry on.
- List the open data that exists: map, heights, aerial photos, scanned plants, skies. Note each licence and its credit wording.
- Write down each landmark's real dimensions with a source.

Done when every landmark has a reference photo or is marked "from memory", and a dimension with a source or is marked "estimate".

## 2. Write the scene script

- Use `blender-core`'s table to pick the specialist skills for this scene, and invoke them.
- One Python script builds everything from data files beside it, saves to the path after `--`, and sets the scene camera. Name the main objects: the checks need their names.
- `python3 scripts/scene.py init DIR --script build.py --name NAME` writes `DIR/scene.json`. Fill in `frame.objects` (what must stay in shot), `mesh.objects` (what you modelled) and `crops` (one per landmark, plus the foreground).

Done when `scene.py check` builds without an error.

## 3. Check, look, fix

    python3 scripts/scene.py check DIR/scene.json

It applies the finish, checks framing, meshes and blown-out lights, and writes a preview, full-size crops and one sheet to `DIR/check/`. View the sheet, then each crop file: the sheet shrinks them. List the faults, fix them by cause, and run it again.

The check covers the recipe and the scripts the build loads; other scripts in the folder can be edited while it runs. When it says mesh tests were skipped, set `"max_tris"` under `mesh` in the recipe above the number in the warning, so they run instead of being accepted unseen.

An expected failure takes a reason in the recipe: `"accept": {"frame": "the mountain's skirts run past the frame"}`. The reason says where the fault is and how you confirmed it. If the check gives no location, find it first.

Done when you have opened every crop file from the latest check, including crops the last fix was not aimed at, and found no fault you would point out to the user.

## 4. Get a fresh critic

Give a new subagent the picture, the reference photos, the script and the viewpoint, without your own list of faults. Use the model the user names. Ask for: what gives it away as computer-made in the first second, at most 12 ranked problems with where, evidence and a fix in numbers, factual errors kept apart from taste, and what to leave alone. It reads only.

Check its factual claims against the photos and the map before acting on them. Then return to step 3.

Once the fixes are in, have them graded: a new critic compares the picture from before the fixes with the one after, blind (through `visual-critique` if it is installed), with the reference photos as its reference. Give the user that score at handover.

Done when each problem is fixed, or is on the list of remaining flaws with a reason, and the fixed picture has its own score.

## 5. Render and hand over

    python3 scripts/scene.py final DIR/scene.json --looked museum="..." --looked bridge="..."

Run `final` as its own command, after opening each crop file of the latest check with Read. Then write one `--looked` note per crop, from what is in that file, faults included: the script cannot tell whether you looked. The check of the saved copy in `src/` counts as a new check. The picture and `.blend` go to the recipe's `out` folder. Give each new version a new `name`, so the user can compare.

`final` compares its render with the checked preview, renders once more if they differ, and delivers nothing if they differ again. The faulty renders stay in `check/final-bad-*.png`: open them beside the preview to find the cause.

- Put the script, recipe, data and real copies of the assets (not links) in the project's `src/`, with a `CREDITS.txt`.
- For a `.blend` that `scene.py final` did not save, run `scene.py links FILE.blend`: it fails on a linked file that is missing or in a temporary folder.
- View the final picture, then open it for the user.
- Tell the user what is real, what is estimated or from memory, which failed checks you accepted and why, and which flaws remain.

Done when the picture is open, and `scene.py check` passes on the saved copy in `src/`.

## 6. Animate the finished scene

Only when the user wants movement. If the `showreel` skill is installed, invoke it before writing any film code: its scripts already render, repair, join and judge a film. Without it, render numbered frames with Blender, look through them for jumps, and join them with ffmpeg.

1. Write one `film.py` that opens the checked `check/scene.blend`, adds the movement and saves `film.blend`.
2. Render every 8th frame small with `showreel`'s `scripts/frames.py` (`--step 8 --percent 50 --samples 32`) into a folder of its own, and look at the framing over the whole film.
3. Render about 10 frames in a row at full quality. Give the user the time for the whole film, and wait for their go-ahead.
4. Render the rest with `frames.py`, then follow `showreel`'s step 5: jumps, join, and a fresh critic on the movement.

Done when the joined film has been watched for jumps and a fresh critic has judged the movement.
