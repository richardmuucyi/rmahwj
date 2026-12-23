import re
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "svg_vectorise.py"
PALETTE = ["#d5f5e3", "#2f2e41", "#ffb6b6", "#177b49"]


def _run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True)


def _flat_png(path: Path) -> Path:
    """Four flat palette shapes on white, drawn here; no outside picture."""
    im = Image.new("RGB", (600, 600), "white")
    d = ImageDraw.Draw(im)
    d.ellipse((60, 120, 540, 520), fill=PALETTE[0])
    d.rectangle((250, 260, 330, 500), fill=PALETTE[1])
    d.ellipse((255, 170, 325, 240), fill=PALETTE[2])
    d.rectangle((150, 300, 240, 330), fill=PALETTE[3])
    im.save(path)
    return path


def test_flat_four_colour_traces(tmp_path):
    out = tmp_path / "fig.svg"
    r = _run(_flat_png(tmp_path / "fig.png"), "--out", out, "--palette", ",".join(PALETTE))
    assert r.returncode == 0, r.stdout + r.stderr
    fills = {f.lower() for f in re.findall(r'fill="(#[0-9a-fA-F]{6})"', out.read_text(encoding="utf-8"))}
    assert fills and fills <= set(PALETTE) | {"#ffffff"}, fills
    assert "machine-generated" in r.stdout


def test_gradient_refused(tmp_path):
    im = Image.new("RGB", (400, 200))
    for x in range(400):
        ImageDraw.Draw(im).line([(x, 0), (x, 199)], fill=(x * 255 // 399, 90, 255 - x * 255 // 399))
    src = tmp_path / "grad.png"
    im.save(src)
    r = _run(src, "--out", tmp_path / "g.svg", "--palette", ",".join(PALETTE))
    assert r.returncode != 0
    assert "REFUSED" in r.stdout + r.stderr


def test_mono_mode_unchanged(tmp_path):
    im = Image.new("RGB", (400, 400), "white")
    ImageDraw.Draw(im).ellipse((80, 80, 320, 320), fill="black")
    src = tmp_path / "disc.png"
    im.save(src)
    r = _run(src, "--out", tmp_path / "disc.svg", "--ink", "#1A3566", "--square", "800")
    assert r.returncode == 0, r.stdout + r.stderr


def test_detect_palette_finds_flat_colours_excluding_white(tmp_path):
    src = _flat_png(tmp_path / "fig.png")
    r = _run(src, "--detect-palette")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "flatness" in r.stdout
    assert '--palette "' in r.stdout
    # All four source colours should be detected (and white background excluded)
    m = re.search(r'--palette "([^"]+)"', r.stdout)
    assert m, r.stdout
    detected = m.group(1).split(",")
    assert len(detected) == 4, detected
    assert "#ffffff" not in detected


def test_palette_inline_remap_preserves_faint_tint(tmp_path):
    """Snap against the render's faint tint (#e8f3ea) and muted green (#567c54), then remap to brand hexes."""
    src_cols = ["#e8f3ea", "#14161a", "#f4b8a6", "#567c54"]
    dst_cols = ["#e6f2ea", "#090814", "#f2b8a2", "#177b49"]
    im = Image.new("RGB", (600, 600), "white")
    d = ImageDraw.Draw(im)
    d.ellipse((60, 120, 540, 520), fill=src_cols[0])
    d.rectangle((250, 260, 330, 500), fill=src_cols[1])
    d.ellipse((255, 170, 325, 240), fill=src_cols[2])
    d.rectangle((150, 300, 240, 330), fill=src_cols[3])
    src = tmp_path / "hybrid.png"
    im.save(src)

    spec = ",".join(f"{s}={t}" for s, t in zip(src_cols, dst_cols))
    out = tmp_path / "hybrid.svg"
    r = _run(src, "--out", out, "--palette", spec)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "remapped" in r.stdout
    fills = {f.lower() for f in re.findall(r'fill="(#[0-9a-fA-F]{6})"', out.read_text(encoding="utf-8"))}
    assert set(dst_cols) <= fills, f"expected all brand targets {dst_cols}, got {fills}"
    assert not (set(src_cols) & fills), f"source hexes leaked into output: {fills}"


def test_remap_flag_swap_and_validation(tmp_path):
    src = _flat_png(tmp_path / "fig.png")
    out = tmp_path / "swapped.svg"
    # Swap two colours simultaneously via --remap; neither should clobber the other
    r = _run(src, "--out", out, "--palette", ",".join(PALETTE),
             "--remap", f"{PALETTE[1]}={PALETTE[3]},{PALETTE[3]}={PALETTE[1]}")
    assert r.returncode == 0, r.stdout + r.stderr
    fills = {f.lower() for f in re.findall(r'fill="(#[0-9a-fA-F]{6})"', out.read_text(encoding="utf-8"))}
    assert {PALETTE[1], PALETTE[3]} <= fills

    # A --remap source not present in --palette must be rejected cleanly
    bad = _run(src, "--out", tmp_path / "bad.svg", "--palette", ",".join(PALETTE), "--remap", "#123456=#000000")
    assert bad.returncode != 0
    assert "not in --palette" in bad.stdout + bad.stderr


def test_swallowed_faint_colour_refused(tmp_path):
    """Real past mistake: passing target brand tint #d2e3d7 for a faint pale-mint backdrop (#ebf4ed)
    caused the backdrop to snap to #ffffff (RGB dist 29 vs 37 to #d2e3d7), swallowing the entire blob."""
    im = Image.new("RGB", (500, 500), "white")
    d = ImageDraw.Draw(im)
    d.ellipse((40, 80, 460, 440), fill="#ebf4ed")
    d.rectangle((200, 180, 300, 400), fill="#14161a")
    src = tmp_path / "faint.png"
    im.save(src)
    r = _run(src, "--out", tmp_path / "out.svg", "--palette", "#14161a,#d2e3d7")
    assert r.returncode != 0
    out = r.stdout + r.stderr
    assert "REFUSED" in out and "#d2e3d7" in out and "--detect-palette" in out
