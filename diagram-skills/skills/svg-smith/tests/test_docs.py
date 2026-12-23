import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = (ROOT / "SKILL.md").read_text(encoding="utf-8")


def test_every_public_script_in_harness_table():
    for p in sorted((ROOT / "scripts").glob("*.py")):
        if not p.name.startswith("_"):
            assert p.name in SKILL, p.name


def test_lane_d_present():
    rows = [l for l in SKILL.splitlines() if l.startswith("|") and "D — Flat people" in l]
    assert rows, "lane table row"
    assert re.search(r"^## Lane D", SKILL, re.M)


def test_style_library_rule():
    assert ("When a request names a style library (unDraw or others), judge by the written rules and by eye; "
            "never download or measure its files.") in SKILL


def test_reference_sections():
    ref = (ROOT / "references" / "flat-people.md").read_text(encoding="utf-8")
    for h in ("## The style", "## From idea to scene", "## The rig", "## Review", "## Fallback"):
        assert re.search(rf"^{re.escape(h)}", ref, re.M), h


def test_skill_points_at_reference():
    assert "references/flat-people.md" in SKILL


def test_reference_example_runs(tmp_path, monkeypatch):
    ref = (ROOT / "references" / "flat-people.md").read_text(encoding="utf-8")
    code = re.search(r"```python\n(.*?)```", ref, re.S).group(1)
    monkeypatch.chdir(tmp_path)
    exec(compile(code, "flat-people.md", "exec"), {})
    import finish_check
    assert finish_check.check(tmp_path / "at-laptop.svg", route="people")["fails"] == []


def test_evals_lane_d():
    import json
    data = json.loads((ROOT / "evals" / "evals.json").read_text(encoding="utf-8"))
    names = {e["name"] for e in data["evals"]}
    assert {"flat-people-portal-scene", "flat-people-unusual-pose"} <= names
    ids = [e["id"] for e in data["evals"]]
    assert len(ids) == len(set(ids))


def test_no_pycache_in_skill():
    bad = [p.relative_to(ROOT).as_posix() for p in (ROOT / "scripts").rglob("*")
           if p.name == "__pycache__" or p.suffix == ".pyc"]
    assert not bad, f"Remove bytecode artifacts from scripts/ (set sys.dont_write_bytecode=True): {bad}"


def test_canonical_and_local_mod_copy_in_sync():
    """Guard against editing the gitignored local mod mirror instead of the canonical skill folder."""
    # Only applies when running inside a workspace that holds both .claude/skills/svg-smith and .claude/mods/...
    claude_dir = ROOT.parent.parent
    mod_copy = claude_dir / "mods" / "diagram-skills" / "skills" / "svg-smith"
    if ROOT.parent.name != "skills" or not mod_copy.is_dir():
        return
    skip = {"__pycache__", ".pytest_cache", "learnings"}
    def _files(base: Path) -> dict[str, bytes]:
        out = {}
        for p in base.rglob("*"):
            if not p.is_file() or any(part in skip for part in p.parts):
                continue
            if p.name == "_self-improve-log.md" or p.suffix == ".pyc":
                continue
            out[p.relative_to(base).as_posix()] = p.read_bytes().replace(b"\r\n", b"\n")
        return out
    canon = _files(ROOT)
    mirror = _files(mod_copy)
    only_canon = sorted(set(canon) - set(mirror))
    only_mirror = sorted(set(mirror) - set(canon))
    diff = sorted(k for k in set(canon) & set(mirror) if canon[k] != mirror[k])
    assert not (only_canon or only_mirror or diff), (
        "Canonical skill folder and local mod mirror drifted. Edit ONLY the canonical skill folder "
        "(never the gitignored mods/*/skills/ copy), then run the vault's `mod_skills_local.py --write --only diagram-skills` (in the vault's scripts folder) from the vault root. "
        f"only_canon={only_canon} only_mirror={only_mirror} diff={diff}"
    )


def test_rule_table_present_in_skill():
    assert re.search(r"^## Enforced rules", SKILL, re.M), "SKILL.md must keep the rule-to-enforcer table"
