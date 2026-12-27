---
name: visual-critique
description: Blind visual grading loop for anything judged by eye - three.js and WebGL scenes, Blender or other renders, web pages, UI, posters, diagrams. Captures fixed shots, has a fresh critic agent score the new round against the last accepted one without knowing which is which, and finishes only when no category has dropped. Use when the user asks to grade, critique, score or compare how something looks, says it should look realistic, polished or better, or asks to push visual quality further, and use it before calling your own visual rebuild finished, even if nobody said "critique".
---

# Visual critique

You are a poor judge of your own picture: you know what each part is meant to be, so you see the intention. This loop hands the judging to a **blind** critic: a fresh agent that sees two sets of stills, A and B, and never learns which is newer.

`scripts/round.py` does the blinding and the pass/fail check. Run it with `python3 <this skill's folder>/scripts/round.py`. It needs ffmpeg to compare pictures. `scripts/motion.py`, for moving work, also needs Blender 5 and the `blender-core` skill from [EL4CTEO/blender-skills](https://github.com/EL4CTEO/blender-skills).

## 1. Fix the shots

Create a `critique/` folder in the session's scratchpad, or in the project if the user wants the rounds kept. Write `critique/shots.json`:

```json
{
  "goal": "photorealistic pavilion on a misty lake, night and day",
  "viewport": [1512, 806],
  "categories": ["architecture", "materials", "lighting", "water", "composition", "overall"],
  "shots": [
    {"name": "night-hero", "state": "t=52", "camera": [40, 7.5, 88], "target": [0, 10, 2]},
    {"name": "shore", "state": "t=20", "camera": [34, 3, 34], "target": [22, 2, 12]}
  ]
}
```

- Choose 4-8 shots: the main view, each distinct state or lighting condition, and close-ups of the parts most likely to be weak.
- For a long piece, such as a film, cover every clip instead: split them into groups of about 12-16, each with its own rounds folder, `shots.json`, critic and `gate`. The categories are the same in all of them, and every group must pass by itself.
- `state` and `camera` are whatever reproduces the shot: a timeline position, a URL and scroll offset, a Blender camera name. If the work has no way to jump to a shot, add a small debug hook that does.
- For anything that moves, add one shot per clip named `<clip>-motion`, made in step 3 by `scripts/motion.py`, and a `motion` category. A few stills spread over a clip cannot show whether it is smooth: critics given only those reported freezes that were not there.
- Choose 5-9 categories that suit the subject, and always include `overall`.

Shots and categories stay frozen from round 1, because a moved camera changes the score without the work changing. The script refuses rounds whose `shots.json` differ. If a shot must change, re-capture the accepted round with the new list too, so keep every accepted round runnable (a commit, or a copy where there is no git).

Done when each shot can be reproduced from the file alone.

## 2. Work at half size

While changing things, look at half-size screenshots (`scale: 0.5` in claude-in-chrome) and only the shots the change affects. Images are the most expensive thing in this loop. Zoom into a region when a detail matters.

## 3. Capture the round

Save every shot at full size to `critique/round-NN/<shot name>.png` (or `.jpg`), with a copy of `shots.json` beside them. Browser tools save screenshots to their own folder: copy them out, since the sandbox refuses a move. Hide interface overlays that are not part of the work, wait for loading and animation to settle, and check for console errors first.

For each `-motion` shot, run this with the Bash sandbox off, on the clip's numbered frames:

```
python3 <this skill's folder>/scripts/motion.py critique/round-NN FRAMES_FOLDER [MORE ...] --fps 24
```

Give it the film's own frames and real `--fps`. Pulling 24 a second out of a 60-a-second film makes smooth movement look like stutter.

It names each picture after its frames folder: back-to-back frames above a graph of how much of the picture changes. It also prints the figures and any still stretch. Check a critic's claim about movement against those figures before acting on it.

Look at each still once before grading: a blank or half-loaded frame wastes a critic.

## 4. Blind and grade

```
round.py prepare critique/round-NN --base critique/round-MM --blind <empty folder outside critique/>
```

`round-MM` is the last **accepted** round. Leave out `--base` in round 1. The script shuffles the two rounds into `A-<shot>` and `B-<shot>`, checks that names, image sizes and shot lists match, and writes the answer to `round-NN/key.json`.

When only some shots changed, save just those in `round-NN` and add `--changed --fill critique/round-PP`, where `round-PP` is the round you last worked from, accepted or not. It copies the other shots in from there and shows the critic only what differs from the base, so nothing is graded twice.

Spawn a new agent for every grading, using the prompt in [references/critic-prompt.md](references/critic-prompt.md). A critic that has graded before remembers its scores, and one that has heard your view repeats it, so give it only that prompt with the blanks filled in.

A new agent can still start with the project's own notes, such as `CLAUDE.md` or saved memory, and those may describe the work. Read point 4 of its reply first. When it knew the work, its score is not blind: leave it out of the gate and spawn another. If the next one knew it too, tell the user that the grade is not blind.

Save the JSON block from its reply, unedited, as `round-NN/scores-1.json`. Its `worse` part must hold every shot the reply calls worse, in either set.

**When the user gave a reference to match, or the goal is realism**, have every round scored beside it as well. For realism the reference is real photos of the same kind of place, light and framing: find them yourself, and ask the user for some if you cannot. The A/B grade compares your own rounds only, so its 7 says nothing about how near the reference you are.

- In round 1, save one reference still for each shot (the same kind of moment and framing) to `critique/reference/`, with a `shots.json` naming them and the same categories. Keep them until the user has accepted the finished work.
- Run `prepare critique/round-NN --base critique/reference --name reference --blind <another empty folder>`, and spawn a second fresh critic for it with the same prompt.
- Save its scores as `round-NN/scores-reference-1.json` and run `gate critique/round-NN --name reference`. It never blocks: the gap in each category is the work list, widest first.

## 5. Check for drops and worse shots

```
round.py gate critique/round-NN
```

It names the sets and prints each category as before, after and change, then each shot the critic found worse than before. Scores can all rise while one shot breaks.

`worse` lists only what the change broke. Before you redraw, read the ranked faults too, and fix anything floating, cut off, hidden or passing through something in the same redraw. Save the critic's whole reply beside its scores.

- **PASS**: nothing dropped, and every worse shot has a reason. This round becomes the accepted one.
- **WORSE**: look at the shot in both rounds. Fix it, or put the old version back. If the change is right anyway, write why in `round-NN/accepted.json` as `{"<shot>": "<reason>"}` and tell the user in the report.
- **DROPPED**: repair the named categories, then go back to step 2. The accepted round stays the same, so a loss cannot become the new normal.
- **BASELINE**: round 1 has nothing to compare with. It becomes the accepted round; go back to step 2.

Compare scores only within one critic's table. Critics differ by half a point or more on the same picture, so a rise from one critic's 5 to another's 5.5 means nothing.

If you believe a drop is only critic noise, get a second opinion instead of overruling it: run `prepare` again with `--again`, spawn another fresh critic, save its scores as `scores-2.json`, and run `gate` again. It averages the critics. Stop at two; a drop that survives both is real.

## 6. Continue or finish

After a PASS, take the critic's ranked defects as the next work list, worst first. Continue while the user's goal is unmet and rounds still raise scores. When a round barely raises the scores, or the same defect tops the list twice, ask whether the method is the limit: real-time light against traced light, shapes made in code against scans. If it is, tell the user what the current method can reach and what another would change, and let them choose before you polish further. Finish only on a PASS. If you have to stop on a drop, say so and hand over the accepted round instead.

Then make the final build, capture every shot of it into a new folder, and run this before you open it for the user:

```
round.py final <fresh captures> critique/round-NN [more passing rounds]
```

It follows each round's bases back and names every picture no critic has seen as it is now, and any not scored beside the reference. Grade those with `--changed`. It compares pixels, so a scene that never draws the same way twice always fails: compare those by eye, and say so in the report.

Done when `final` prints `FINAL`.

## 7. Report

- The first round against the final one, graded blind by one fresh critic: capture nothing new, use `prepare` with `--base critique/round-01 --name final`, then `gate --name final`. With only two rounds, the last gate already shows this.
- The table with before and after for each category, and the overall score in plain words using the scale's own anchors.
- With several groups: the average of each group's before and after, saying that different critics scored different clips. Give `final` the rounds of every group.
- With a reference: its score beside yours for each category, from one critic's table.
- What the critic still finds weak, and each shot accepted as worse, with its reason.
- What was not checked, such as performance or other browsers: the critic sees only stills, and judges movement from the `-motion` pictures.

Quote low scores as they are. The user asked for a grade, not reassurance.

Then delete the blind folders, and the rounds too unless the user wants them. Reference stills stay until the user has accepted the work.
