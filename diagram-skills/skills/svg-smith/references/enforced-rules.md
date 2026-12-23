# Enforced rules: every script and test behind each one

Moved word for word from `SKILL.md` on 2026-12-23, so the skill body stays short. `SKILL.md` keeps the short table.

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
