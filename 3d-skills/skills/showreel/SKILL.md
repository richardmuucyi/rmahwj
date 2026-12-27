---
name: showreel
description: Make a title intro that turns flat shapes into a finished picture, a showreel joining several pieces, a short animated film (including one in the style of a reference video), or a video from numbered frames, or redraw, fix or improve a film already made, and add music or sound to a video. Use for "make an intro", "showreel", "join these clips", "make a video like this one", "add music", or before writing any script that encodes or checks an MP4.
---

# Showreel

Needs Blender 5 and the `blender-core` skill from [EL4CTEO/blender-skills](https://github.com/EL4CTEO/blender-skills), which also has `blender-video-editing`. `blender-scene` and `visual-critique` come with this plugin.

`scripts/video.py` joins frames and sound into an MP4 and checks every frame of the result. Use it for every MP4, and extend it (with a self-test case) when it lacks something. Run it, Blender and Chrome with the Bash sandbox off.

    python3 scripts/video.py jumps FRAMES --fps 60
    python3 scripts/video.py join FRAMES OUT.mp4 --fps 60 --sound MIX.wav --jump-ok 2.35 5.1-5.5 --hit 20.25
    python3 scripts/video.py check VIDEO.mp4 --frames FRAMES --sound MIX.wav

For clips that only need cuts, crossfades, a title card or a music bed, invoke `blender-video-editing` and use its `vse_edit`, then run `video.py check` on the result.

Write scene code one statement per line. Change it with the Edit tool, or with a script that finds every old text exactly once before it writes anything: a script that stops halfway leaves some fixes in and some out.

## 1. Plan the beats

**For a film with a message**, first write one line for the whole film: who can't do what, what the viewer sees go wrong, who fixes it, and who is better off. Give a fresh critic only these lines, and rewrite any that don't say why a viewer would care. Do this before redrawing an old film too: films redrawn without it still scored lower on story than on look, and most were given a new story and made again.

Write one line per scene: what builds up, when the title is readable, the cut to the real picture, what moves after it, and the sound. Keep the user's own look: use the colours and font of their earlier pieces, and no other company's branding.

Done when every scene has a start, a cut and an end in seconds, and the order has a reason (time of day, a story).

**When the user supplies a finished character or product**, first draw it beside one of every other kind of thing the piece will show: a person, an animal, a vehicle, a prop, a sign, a building and anything in the sky. Have a fresh critic name each one that looks less well designed, and redraw those before building more.

**When the user gives a reference to match**, pass this gate before you build the rest:

1. Pick three test shots that are hard in different ways: a face close up, fast action, a wide view. Finish them to final quality, in your own characters, designs and staging: the reference sets the level of craft only.
2. Give a fresh critic, one that has seen none of your work, your three shots and three matching stills from the reference. Ask for a score out of 10 for each set on drawing, light, composition and acting, what makes yours look weaker, and which of your shots copy the reference's staging or characters. Restage those. `visual-critique` has the critic's prompt and scale; the critic will know which set is the reference, so skip its blinding script.
3. Show the user the shots beside the reference, with both scores, and wait for their answer. If one way of drawing stays well behind after a round of fixes, change the method (flat drawing to 3D, for example) instead of polishing it.

Done when the user has seen the three shots beside the reference and said to go on.

## 2. Make the flat shapes from the real scene

Render each shape through the finished scene's own camera, so it lands exactly on the real picture:

- One part per file, everything else hidden, on a transparent background.
- Swap each material for a single-colour Emission, keeping leaf and grass alpha.
- Standard view transform; depth of field, motion blur, compositing and sequencer off.
- Where water or ground hides part of an object, give the hiding object a Holdout material.

For a web 3D scene, project its points with the page's own camera and draw them.

Done when the shapes laid over the finished picture line up at every edge you check at full size.

## 3. Draw every frame from `t`

Use one canvas page with `render(scene, t)`, where a frame depends only on `t`, so any frame can be drawn alone and several pages can share the work. Save JPEG frames at quality .98 for a full run and PNG for stills.

- Look at stills first: the first half second, the title, just before and after each cut, each join and the last second.
- Take the title out before a growing shape reaches it.
- Grow shapes from where they meet the ground, or slide them in. A plain crop edge across trees shows.
- Reveal the real picture in a direction that means something: light from the horizon, a journey left to right, a lightning strike.
- Footage at another frame rate: pick its frame with `floor((t - cut) * rate)`.
- When the camera will push in, capture the footage at double size.
- While the camera moves, give every picture its own pose. Poses held for two pictures under a camera that moves on each one make characters judder.
- For a film of many shots, finish one shot and have its movement judged (step 5) before building the rest. Fix a fault that runs through the whole film before the faults of single shots.
- **Before the full render of any film**, give a fresh critic, one that has seen none of your work, stills of every shot with their captions on. Ask what is cut off, floating, hidden or too small to read, which hands don't grip what they hold, where people stand in an even row or share one face, and what story the stills tell. Restaging a shot is cheap now and costs a render later. With a reference, ask step 1's questions too.
- Film rendered in Blender from a finished `.blend`: render it with `scripts/frames.py`, whose header has the command. It carries on after a stop, and renders a frame again when a glow or black patch makes it differ from its neighbour. An `AGAIN` line where the film has no cut names a frame to look at.
- Film rendered in Blender, shot by shot: run `scripts/shots.py PLAN.json OUT -- COMMAND`. It gives each shot a fresh Blender, because a second shot in the same process can fail, carries on where it stopped, and names every unfinished shot. After changing a shot's code, pass `--redo SHOT`, or its old frames stay.

Done when a fresh critic saw stills of every shot before the full render, no still has a fault you would point out to the user, and `shots.py`, if you used it, prints `all N shots complete`.

## 4. Sound

- Mix to one 48 kHz stereo WAV as long as the picture. Line up sound with events by the same `t` values as the scenes.
- Give each scene its own sounds, made from code (noise and sine waves), so they need no licence. Build them in three layers: a **bed** (filtered noise that slowly swells: water, wind, a far city), **details** (short pitched sounds: drops, birds, steps) and **events** (a landing, a switch, a chime) placed at the scene's own `t`. Pan each event to where it happens on screen.
- **Sounds hide each other.** A whoosh or wave covers a short click at the same moment, even when the click is in the file at the right time. Leave a gap in the bed around each key event: end the whoosh earlier or move the wave, and only then turn the event up. To prove it is heard, measure the level of the scene's mix every 20 ms: it should rise by half or more at the event.
- `--hit` finds only the steepest rise within half a second, so it can miss a very short sound or pick a neighbour. When it fails, take that 20 ms measurement, whole and by frequency band, before you change the sound or the cue.
- After changing a shot's movement, list each bark, step, hit and landing in it, and compare the time of its picture with the time of its sound. `video.py` checks the sound against the mix, not against what the picture shows.
- Crossfade the scenes' sounds over each picture join. An intro on its own gets its scene sounds without music.
- Keep music near -24 dB on average (RMS) on its own, or near -28 dB with scene sounds at a similar level. Under louder sound, fade it to about 26 dB below that sound and cut its lows below about 280 Hz.
- **With a voice:** while someone speaks, start with effects about 12 dB and music about 15 dB below the voice (RMS), and let both rise in the gaps. Effects 20 dB below the voice can barely be heard. Have the sound script print the three levels.
- With a reference, measure its sound and yours the same way: overall loudness, deep bass and bright top end.
- Tell the user you can measure sound but not hear it.

## 5. Join, check, hand over

1. Run `video.py jumps` on the frames. It takes a fraction of a join, and draws the pictures around each jump. Look at every one, fix the faults, and list the planned ones for `--jump-ok`, each at its own time. At every cut, compare the last picture with the next: the side the light comes from, pose, clothes and props. A soft cut may not be drawn, so look at those yourself.
2. Run `video.py join` with that list. It saves the video only when every check passes; otherwise it keeps `OUT.failed.mp4` for you to inspect. A `WARN` means an allowed time matches no jump: remove it. Build the list again for each new version, since an old one hides new faults.
3. For anything animated, have the movement judged: put each shot's frames in a folder of its own, draw them with `visual-critique`'s `scripts/motion.py`, and grade them by that skill's rounds. Fix what the critic finds and join again. Open the film for the user only after `round.py final` prints `FINAL` for the joined film's sheets.
4. Look at each changed shot in the joined frames, captions included, beside its previous version. Check the picture's edges, the caption area and whatever the fix moved: raw renders have no captions, so they hide a hand that runs into one. View each moment a character turns, sits, stops or picks something up as a strip of at least 8 pictures a second. The jump check misses small figures, and critics see only the chosen moments.
5. Put rendering, drawing the frames, joining and the movement sheets in one `join.sh` that takes the changed shots and stops at the first failure.
6. Fix every flaw you know of before you hand over. Leave one only when the fix needs the user's decision or costs far more than it gains, and tell the user which and why.

Then hand over:

- Save beside the project with real copies of the sources and a `CREDITS.txt`, and keep earlier versions.
- Put one `go.sh` in `src/` that rebuilds everything, including the join commands with their `--jump-ok` times and the steps that made any generated file. Run it once from a copy of `src/` in an empty folder, without the generated files.
- For each `.blend` you hand over, run the `blender-scene` skill's `scripts/scene.py links FILE.blend`. It fails on a linked file that is missing or in a temporary folder.
- Open the video for the user. Warn about flashing, and say which parts are silent, sped up or at a lower frame rate.

Done when `video.py` prints `saved` with no `WARN`, a fresh critic has judged the movement of every animated shot, every known flaw is fixed or has its reason, the rebuild from the copy passes, you have viewed a sheet of stills from across the video, and it is open.
