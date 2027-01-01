# When rendering fails

d2's errors are precise and carry `file:line:column`; the column usually points at the
offending token. Read it before changing anything — resist rewriting the diagram when one
value needs quoting.

| Message | Meaning | Fix |
|---|---|---|
| `unknown shape "x"` | invented or misspelled shape | check the catalog in `references/syntax.md` |
| `invalid style keyword: "x"` | not a real style key | check `references/styling.md`; `3d` is lowercase, `3D` fails |
| `image shape must include an "icon" field` | `shape: image` without an icon | add `icon:`, or use a different shape |
| `connection missing destination` | dangling `->` | complete or delete it |
| `invalid text beginning unquoted key` | reserved character in bare text | quote the value |
| `maps must be terminated with }` | unbalanced brace | run `d2 fmt <file>` to locate it |
| `multiple must be style.multiple` | a shape is named after a style keyword | rename the node — `3d`, `shadow`, `fill` do this too |
| `unexpected text after md block string` | a `\|` inside the block ended it early — usually a Markdown table | use another delimiter: `` \|`md … `\| `` |
| `shape sql-table cannot have newlines in label` | `\n` in a table's own label | keep it on one line, or put the qualifier in a `shape: text` node beside it |
| `reserved field Link does not accept composite` | the key is a reserved keyword, and keys are case-insensitive, so `Link` is `link` (list in `references/syntax.md`) | rename the key (`link_rec: Link { … }`) or quote it (`"Link": { … }`) |
| `shape "sequence_diagram" uses the legacy sequence rules` (a warning) | the old sequence form, which d2 v1.0 removes | `layout: sequence`, plus the groups, notes and numbers: `references/diagram-types.md` § *Moving an old file to this form* |
| `"grid-rows" is deprecated` (a warning, from v0.12.2), also for `grid-columns` and the gaps | the old grid form, which d2 v1.0 removes | `layout: grid { rows: 3; columns: 3 }`; mind the fill order: `references/diagram-types.md` § *Grid diagrams* |
| `place messages inside a named branch` | a message sits directly in a `branched: true` group | move it into one of the branches, or out of the group |
| `failed to install Playwright` | PNG/PDF/PPTX/GIF was requested | export SVG — see below |

These failures produce no error at all, so recognise them by symptom:

- **A shape appeared twice.** You connected a label instead of a key.
- **d2 exited 0 and wrote nothing.** A reserved key with a label (`Link: Link { … }`)
  sets the field instead of making a shape. `render.py` reports `RENDER REPORTED SUCCESS
  BUT NO OUTPUT`. Rename or quote the key, as in the table row above *(verified on d2
  0.7.1)*.
- **A stray word sits over a sequence diagram or a table.** A `layout: sequence`
  or grid container prints its own key as a title (`seq`, `matrix`). Give it a real label,
  or `""` when a `shape: text` title already names the diagram. Criterion 11 of
  `scripts/quality.py` flags the bare key.
- **A sequence group became an actor**, with its messages looping on it. The group has no
  `shape: edge-group`.
- **A sequence note is an empty bar and its text is gone.** `bob."text"` is the old form.
  Write `bob.memo: "text" {shape: page}`.
- **A label vanished in a CJK diagram.** Full-width punctuation is not ASCII punctuation:
  `：` is a different codepoint from `:` and will not separate a label. Use ASCII `:` `;`
  `.` for syntax and reserve full-width forms for the label text.
- **A Markdown heading is cut in half, or the end of the block is missing.** The block opens
  with a list whose first item is a heading (`- # Render`): make that item bold, or put the
  heading above the list. On d2 v0.12.0 or older, a long dash, an ellipsis or a code span in
  the block does it too: update d2. Use `shape: text` for titles. The table of cases is in
  `references/styling.md`.
- **A node has fill but no border, and its text overflows.** You used a Markdown block as
  a node label. Markdown blocks ignore `stroke` and collapse single newlines — use a
  quoted plain label with `\n` instead (`references/syntax.md`).
- **An icon sits on top of its own label.** The node was sized to the label, leaving no
  room. Set explicit `width`/`height`; `icon.near` makes it worse
  (`references/styling.md`).
- **An icon is simply absent.** That URL 403s. Much of the hosted icon set does, and a
  dead URL is not an error — verify with `curl` before using it.
- **A legend shows rectangles instead of lines.** Legend entries must be *connections*,
  not shapes (`references/styling.md`).
- **A table-style grid is scrambled.** It uses the old `grid-columns` alone, which fills
  column-wise. Write `layout: grid { columns: 3 }`, which fills row by row
  (`references/diagram-types.md`).
- **The flow appears to run backwards.** A grid container mid-flow is ranked as its own
  component, so `lb -> zones.aza.appa` never orders `zones` after `lb` — both engines park
  it beside the chain and the arrows read upward. Edge to the **container**
  (`lb -> zones`), not into its children (`references/diagram-types.md`).
- **The legend describes colours the diagram does not use.** A legend copied between
  diagrams that share a palette file: the classes travel, the usage does not. Criterion 9
  of `scripts/quality.py` catches it in both directions — rows claiming unused classes, and
  lines, colours or dashes that no row shows.
- **Arrowheads are a different colour from their lines.** An edge glob sets `stroke`;
  arrowheads take their fill from the theme's palette classes. Use `theme-overrides`
  (`references/styling.md`).

Fix, re-render, re-read. Do not hand over a diagram whose last render failed.
