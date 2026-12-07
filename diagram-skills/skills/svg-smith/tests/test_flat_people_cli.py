import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import flat_people
from _fp_person import POSES

SVG = "{http://www.w3.org/2000/svg}"
SCRIPT = Path(flat_people.__file__)


def test_public_names():
    for name in ("Palette", "Scene", "Person", "POSES", "blob_path", "PROPS"):
        assert hasattr(flat_people, name), name


def test_pose_sheet_cli(tmp_out):
    out = tmp_out / "sheet.svg"
    r = subprocess.run([sys.executable, str(SCRIPT), "--pose-sheet", str(out), "--accent", "#177b49"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    root = ET.fromstring(out.read_text(encoding="utf-8"))
    people = [g for g in root.iter(SVG + "g") if (g.get("id") or "").startswith("fp-person")]
    assert len(people) == 2 * len(POSES)
    assert "#177b49" in out.read_text(encoding="utf-8")


def test_cli_without_args_shows_usage():
    r = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True)
    assert r.returncode == 2
