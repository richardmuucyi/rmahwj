# d2-diagram test corpus

Thirteen cases: an eleven-rung complexity ladder plus two negative controls. Every case
is a small but realistic scenario (a bakery, a library, a weather-station network, a
ticket booking site) rather than a toy, so a failure reads as "the skill can no longer
draw the lending schema", not "case 6 broke".

```bash
python tests/run_harness.py                 # everything
python tests/run_harness.py --max-level 4   # the cheap rungs only
python tests/run_harness.py --only 05 09    # by id prefix
python tests/run_harness.py --rasterize     # also write PNGs to look at
python tests/run_harness.py --json          # machine-readable
```

Exit 0 only when every gate on every case passed.

## What "complexity" means here

The ladder is **not** "more boxes". Each rung adds one new *kind* of thing, and with it
one new way to be silently wrong. That is what makes it a useful regression ladder: a
break at rung N tells you which capability regressed.

| Rung | Scenario | Adds | The failure it guards |
|---|---|---|---|
| 0 | Notes sync laptop↔desktop | a linear chain, `direction` | nothing yet — this is the floor |
| 1 | Bakery order routing | shape semantics, branches | shape carrying meaning no label repeats |
| 2 | Shared-drive structure | containers | grouping by styling instead of containers |
| 3 | App signup | `classes`, class on a connection | per-shape style maps that rot in a week |
| 4 | Weather-station topology | globs + an explicit exception | the glob silently beating the specific rule |
| 5 | Booking app token handshake | `layout: sequence` | flat scope; declaration order *is* the layout; an unmarked group becoming an actor |
| 6 | Library lending schema | `sql-table`, crow's foot | dagre attaching FKs to the table, not the row |
| 7 | Shop integrations + legend | legend, tooltips, links | a legend of coloured rectangles that explain nothing |
| 8 | Ticketing test matrix | `layout: grid` | column-wise fill scrambling a row-major table |
| 9 | Station degraded mode | `scenarios` | multi-board writing a directory, not a file |
| 10 | Library lending C4 | `layers`, cross-board links, `d2-config` | layers inheriting nothing; config not travelling |

## The gates

Seven per case. The compile is only the first, because D2's worst failures all exit 0.

| Gate | Catches |
|---|---|
| `compiles` | syntax and semantic errors — the only real gate d2 gives you |
| `board-shape` | a multi-board diagram writing a directory when you expected a file |
| `board-count` | a board silently missing |
| `shape-count` | **the workhorse** — a label parsed as a key invents shapes |
| `edge-count` | a connection dropped or duplicated |
| `required-shapes` | a specific node vanishing under a rename |
| `no-phantom-shapes` | ids that read like prose — a mis-parsed label |
| `aspect-ratio` | a runaway layout, usually the wrong `direction` |
| `required-text` | a label that never made it into the render |

**`shape-count` does the real work.** When the classic label-instead-of-key bug was
injected into case 3 (`Auth API -> db` instead of `api -> db`), `compiles` passed,
`no-phantom-shapes` passed — "Auth API" is too short to look like prose — and only the
declared inventory caught it. A heuristic is a hint; a declared count is a test.

## The negative controls

A harness where nothing can fail is not testing anything. Two cases exist to fail:

- **`_neg-01-unknown-shape`** must *not compile*. `d2 validate` returns exit 0 and prints
  `Success!` on this exact file, which is why the compile is the gate and validate never is.
- **`_neg-02-phantom-label`** *compiles cleanly and draws the wrong graph* — it connects
  labels instead of keys and writes a multi-line label across real lines. It declares
  `expect_gate_failures`, so it passes only when exactly `shape-count` and
  `no-phantom-shapes` catch it. If either gate stops firing, this case turns red. That is
  the only way to notice a check has quietly stopped checking.

## Counting rules discovered by building this corpus

Found against d2 v0.7.1 and still holding on v0.9.0 (the harness passes on both). Each one
would otherwise make an assertion wrong:

- **Sequence diagrams: `edges == messages + actors`**, plus one for each note and one for each
  branch after the first. Every lifeline renders as a dangling connection (`(client -- )[0]`),
  a note cuts its actor's lifeline in two, and the line between two branches is a connection
  too. Two actors and one message report 3 edges. The old `shape: sequence_diagram` does not
  count its notes.
- **A note's id is its key** (`auth.rotation`). In the old form the id is the whole text, which
  the phantom heuristic takes for a mis-parsed label; such a case names it in
  `allow_prose_shapes` rather than switching the gate off.
- **ERD rows are not shapes.** The inventory counts tables, never columns.
- **Grid cells *are* shapes.** A 4×4 grid is 17 shapes — 16 cells plus the container.
- **Legend connections count; opacity-0 legend endpoints do not.**
- **Multi-board output drops the extension**: ask for `out.svg`, get `out/`.
- **Boards sit flat when the file uses one board keyword**, and nest under
  `layers/` `scenarios/` `steps/` only when it uses two or more. The skill's docs
  previously claimed always-nested, marked *(verified)*; that was wrong for the common
  case and has been corrected.

## Adding a case

One directory per case holding three files:

- `request.md` — the request in the user's words. This is the input for the eval layer,
  where the *agent* has to pick the diagram type; the harness itself never reads it.
- `reference.d2` — a known-good answer, commented with what the rung teaches.
- `expect.json` — the assertions. Keys: `complexity`, `scenario`, `teaches`,
  `expected_type`, `type_alternatives`, `vectors_offered`, `compile`, `shapes`, `edges`,
  `must_contain_shapes`, `must_contain_text`, `allow_prose_shapes`, `multiboard`,
  `boards`, `layout`, `theme`, `max_aspect`, `expect_gate_failures`, `fails_with`.

Derive the counts from the source by hand first, then run. If the render disagrees, find
out why before editing the number — every counting rule above was found exactly that way.

## The genre gallery (`all-types/`)

A second, smaller corpus with a different job. The ladder above tests that the skill draws
the *right graph*; `all-types/` holds one small diagram per genre the skill proposes
(plain, sequence, ERD, class, grid, C4-style containers, scenarios) so that a change to a
theme, the class block or the shared palette can be seen across **every** genre at once.
Each sample sets `theme: 0` and `dark-theme: 200`, so it carries both colour sets.

```bash
python scripts/gallery.py --out <dir>   # render light + dark, check corners, write contact sheets
python tests/eval_gallery.py            # the eighth layer: shipped corpus green, control corpus red
```

`eval_gallery.py` expects **8 boards** from the 7 sources, because `07-scenarios` draws
two. It judges corners from the PNGs itself, then builds a control corpus that must fail:
a copy of `01-plain` with its dark theme removed (its "dark" PNG is light) and a source
with `shape: bogus_shape`. Both must be named in the gallery's `FAIL` lines.

## Test layers

Each suite has its own controls. Run them all after changing any script or reference, with
`run_all.py`: it finds every `eval_*.py`, runs four at a time in a copy of the skill, and exits 1
when one fails. It takes Pillow from `uv` when Python lacks it. To run one suite, name it:
`python tests/run_all.py --only raster`.

```bash
python tests/run_all.py         # all of the suites below, and scripts/gallery.py

python tests/run_harness.py     # 13 cases: the 0-10 ladder + 2 negative controls
python tests/eval_advisor.py    # does the classifier still propose the right genre?
python tests/eval_visual.py     # does the eye still see, and still stay quiet?
python tests/eval_quality.py    # does criterion 9 still catch a lying legend, and criterion 11 a container label louder than its nodes?
python tests/eval_reviewer.py   # do the reviewer's fixtures still render, and the template still carry every placeholder?
python tests/eval_raster.py     # is the PNG light by default, dark on request, never faked dark, and complete?
python tests/eval_aesthetics.py # does the starting class block in aesthetics.md keep its own rules (no person shape, strokes 3:1, labels 4.5:1), and does every actor icon pass 3:1 on white and on the dark canvas?
python tests/eval_gallery.py    # does every genre in tests/all-types/ render light and dark with the right ground?
python tests/eval_layouts.py    # does --compare-layouts say "no effect" only when the engines drew the same picture, and name the boards of a multi-board file?
python tests/eval_drawio.py     # does to_drawio.py carry every object across where d2 drew it, and does draw.io open the result?
python tests/eval_from_mermaid.py # does every mermaid sequence construct convert, compile and draw, and is what is lost reported?
python tests/eval_from_drawio.py # do draw.io edits come back into the .d2 in their place, and is what cannot be carried reported?
python tests/eval_examples.py   # does every D2 example an agent can copy compile, with no form that d2 is about to remove?
```

After a change to themes, classes or the shared palette, **open every contact sheet that
`run_all.py` lists**. `eval_gallery.py` proves each genre
renders on the right ground; only looking proves its labels can be read.

Most of the suites carry a case designed to **fail**, because a suite where nothing
can fail is not testing anything: `run_harness.py`'s `_neg-01`/`_neg-02` (a diagram that
must not compile, and one that compiles while drawing the wrong graph), `eval_visual.py`'s
clipped-heading, clipped-bare, planted-clip (whose fault the suite plants itself), icon-over-label, edge-over-label, edge-through-card,
edge-over-edge and edge-crossing fixtures (with `bare-clean`, `sequence-clean`,
`invisible-edge-clean` and `edge-crossing-fixed`, which must stay quiet, `crossing-clean`, which must raise edge-crossing but not
edge-over-edge, and `crossing-labelled`, which must not take a line's own label for a card), and its page of
another run, which must give no report, `eval_quality.py`'s lying-legend
fixtures, `eval_raster.py`'s light-only SVG, which `--color-scheme dark` must leave
light, its bottom-bar SVG, whose last 10 px must survive in the PNG, and its incomplete pictures (a PNG with a hole wiped into it, and a run where Chrome gets too little memory), which must be reported, `eval_aesthetics.py`'s old-block fixture, the class block in its older form
(a `shape: person` actor and greys below the contrast floor), and `eval_gallery.py`'s control corpus (a light-only copy of a sample and a
source that must not compile, both of which the gallery must name), and `eval_layouts.py`'s
plain diagram, which ELK does move, so it must never be told "no effect", and `eval_drawio.py`'s
negative control (a shape moved 30 px, an ID dropped and an attach point nudged in a converted
file, all three of which the checks must report), and `eval_from_drawio.py`'s three (a `.d2`
changed after conversion must be refused, an untrusted source must report its message order,
and faults planted in a good result must each be reported), and `eval_from_mermaid.py`'s two (a stray
brace must not compile, and a group without `shape: edge-group` must be seen as an actor), and `eval_examples.py`'s two (an
example that does not compile and one in a retired form). `eval_advisor.py` scores real corpus requests rather than a fixture built to
fail, and `eval_reviewer.py` checks that both fixtures still render and the template still
carries every placeholder, plus a structural assertion that `seeded.d2` keeps its clerk
nested and `clean.d2` keeps it out. If one of these turns green when it should be red,
the check has quietly stopped checking.

Before adding a control, break the check it guards in a copy of the skill (comment out the
test, or set its threshold to an extreme) and watch the control go red. A control that
passes both ways tests nothing: a fan-out control and a steep-angle crossing control both
passed with their check switched off, and were replaced.

To build a control from a real diagram that showed a defect, make a pair: the diagram as it
was (must raise the check) and as it was fixed (must not). Turn every card into a plain box
of the same size, with no icons, classes or imports, so the fixture stands alone. Then remove
one card or line at a time, keeping a removal only while the bad copy still shows the defect
and the fixed copy stays clean; a guessed minimal version often loses the defect, because
lines elsewhere decide where things sit (`visual/edge-crossing.d2` crossed only once a
line far from the crossing was kept). Look at both renders, and say in the bad copy's header
that its layout is fragile, so a control that turns green after a d2 upgrade is looked at
before the check is changed.
