# Lessons from Mount Fuji and Marina Bay (December 2026)

## Realism

- **Glass towers at dusk mirror the sky.** Make the reflection the base and light a minority of rooms (about a quarter), with half-drawn curtains, mullions, fins and each pane tilted a hair. A random grid of lit rectangles is the first thing that reads as computer-made.
- **Lights wash to white.** AgX turns strong emission white: keep emission low and its colour saturated, then add glow in the finish (bloom 0.05 for a daylight mountain, 0.22 for a city at dusk).
- **Uplights fall off.** Aim them low so the wash dies by mid-height, and set `visible_glossy = False` so the lamp makes no round glint in nearby glass or water.
- **Glazed tile, lacquer and wet stone need something to reflect.** With every lamp hidden from reflections they look like matte clay. Give them one lamp that shows only in reflections (`visible_diffuse = False`), light-linked to those objects, in the colour of the scene's light. Start weak: too strong gives harsh white stripes.
- **The sun and the moon are both about 0.5° wide.** Work out their size in the picture from the lens; by eye they come out too big.
- **Large plain surfaces need panel joints**, a slight tone change per panel and faint streaks.
- **Film grain gives a picture away.** Three graders of three said 1 to 1.5 % looked added. Stay at 0.3 % or less.
- **Repetition shows.** Vary spacing, height and brightness of lamps, trees, people and boats.
- **Fill the distance.** Bridges, far towers and tree lines sit behind the subject in real photos; take their positions from the map.
- **Haze on leaf cards** must be multiplied by the leaf's alpha, or distant trees turn ghostly.
- **Plants must belong to the place.** Check each scanned tree's look against the region.
- **A cut-out figure keeps its floor.** For a figure on a transparent background, hide the floor from the camera only (`visible_camera = False`, with `is_shadow_catcher` off for that render). `hide_render` also takes away the light the floor bounces up, and whites turn grey.
- **Buildings: level the camera** and use `shift_y`, so verticals stay vertical.

## Checking

- **Match the camera to the photo before you change a building.** Solve the photo's viewpoint, lens and any sideways stretch from several buildings whose map positions you know. A wrong lens made a whole row of correct towers look too tall, and a viewpoint about 50 m off spoiled a shape test.
- Small previews hide faults that show at full size: ghostly trees, tiled windows, floating palms.
- `camera_frame` measures whole objects, so a mountain or shoreline that runs past the frame fails by design. Accept it with a reason.
- `qa_check` warns about duplicate vertices on faces built one by one; these do not show in a still. It counts overlapping triangles without saying where they are, so locate them and look at that spot at full size before accepting them.
- It calls a part "floating" when what it rests on is not in `mesh.objects`: list the support too (the roof deck under the tiles). With `max_tris` raised above a million triangles, the overlap test runs on one processor core and can add several minutes, so run that check in the background.
- A map can be wrong: OpenStreetMap gave the ArtScience Museum 26 m, against the roughly 60 m that sources report. Compare each landmark with a published figure.
- **When the map and a photo disagree, compare dates**: when the photo was taken, and when the entry was mapped (`api.openstreetmap.org/api/0.6/<way or relation>/<id>/history.json`). Take the type from the data, since a way and a relation can share a number. The mapping date is not the building date, so tell the user what is still unsure.
- A critic can be wrong too: one called a tower too narrow that matched the map, and placed a bridge 1.1 to 1.3 km away that the map puts at about 750 m.

## Data

| Need | Source | Note |
|---|---|---|
| Reference photos | Wikimedia Commons, first | Look for the same viewpoint and time of day. If a search says "too busy", retry it. Note the author, licence and link in `CREDITS.txt` |
| A height nobody publishes | A photo from a known viewpoint | Scale from a building of known size in the same photo, allowing for distance. Mark it "measured from photo" |
| Buildings, shore, roads | OpenStreetMap: `api.openstreetmap.org` map calls for small areas; Overpass mirror `maps.mail.ru/osm/tools/overpass` | `overpass-api.de` timed out twice. ODbL: credit "© OpenStreetMap contributors" |
| Japan's heights and aerial photos | GSI tiles | Check the credit wording on the GSI site |
| Skies, trees | Poly Haven | CC0. Use a sky photographed at the right time of day |
| Singapore in 3D | OneMap 3D | View only; data.gov.sg showed planning maps but no 3D buildings |

## Speed

- Run one GPU render of a realistic scene at a time. Light cartoon scenes spend their time in Python, not on the GPU, so three can run together. Give each a time limit, and if they hang, run them one after another: three small figures started together were still not done after five minutes, though the same three had taken 27 s in turn (cause not found). Measured: a 1920 px preview took about 7 s, a full-size crop 2 to 5 s, a 4K final at 200 samples about 30 s.
- Save the `.blend` with heavy scattered layers hidden on screen but on in render, or it is slow to open.
