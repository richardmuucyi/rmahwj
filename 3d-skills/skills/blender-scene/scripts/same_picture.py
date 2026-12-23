"""Do two pictures show the same thing? Tells a broken render from a good one. Runs inside Blender, whose Python has numpy.

  blender -b --factory-startup -P same_picture.py -- A.png B.png     prints @@OFF <share of areas that differ>

Each picture is averaged into 48 x 27 areas, so size, noise and fine detail do not count. An area is off when a colour
in it differs by more than OFF. Measured on the night bridge: neighbouring film frames differ by 0.075 at most,
and a redesign of the roof ends put 0.0008 of the areas over 0.08. A glow or a black patch puts far more over it.
Used by scene.py (final against preview) and by showreel's frames.py (each film frame against the one before).
"""
import sys

import bpy
import numpy as np

GRID = (48, 27)
OFF = 0.10
SHARE = 0.005       # more areas off than this: not the same picture


def areas(file):
    im = bpy.data.images.load(str(file))
    im.colorspace_settings.name = "Non-Color"
    w, h = im.size
    v = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(v)
    bpy.data.images.remove(im)
    v = v.reshape(h, w, 4)[..., :3]
    nx, ny = min(GRID[0], w), min(GRID[1], h)
    x, y = np.linspace(0, w, nx + 1).astype(int), np.linspace(0, h, ny + 1).astype(int)
    total = np.add.reduceat(np.add.reduceat(v, y[:-1], 0), x[:-1], 1)
    return total / (np.diff(y)[:, None, None] * np.diff(x)[None, :, None])


def off(a, b):
    """Share of areas that differ, 0 to 1, from two results of areas()."""
    return float((np.abs(a - b).max(2) > OFF).mean()) if a.shape == b.shape else 1.0


if __name__ == "__main__" and "--" in sys.argv:
    one, two = sys.argv[sys.argv.index("--") + 1:]
    print("@@OFF", off(areas(one), areas(two)))
