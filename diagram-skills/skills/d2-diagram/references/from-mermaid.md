# Converting mermaid to D2

Everything here was derived by converting a corpus of 52 mermaid diagrams
and checking each render. The verdicts are measured, not assumed. The corpus used the old
`shape: sequence_diagram`; the sequence rows were checked again with `layout: sequence` on d2
v0.12.0 *(2026-12-23)*, on small samples and the ten sequence diagrams in the owner's notes and skills.

## Which diagrams the script takes

| Mermaid diagram | Do this |
|---|---|
| `sequenceDiagram` | Run `scripts/from_mermaid.py`. Often *better* than the original — see "what improves" below. |
| anything else | Convert by hand with the table below. The script refuses it. |

```bash
python scripts/from_mermaid.py diagram.mmd -o diagram.d2
```

Then read the **WHAT WAS LOST** list at the top of the output, and look at the render. A line
the script does not know is in that list. Most often it is an async arrow (`A-)B`), the
`option` of a `critical` block, or front matter.

One mermaid `alt` frame becomes one group, with the same dashed divider:

```d2
layout: sequence
app -> bank: pay
result: "Card accepted?" {
  shape: edge-group {
    branched: true
  }
  yes: "accepted" {
    bank -> app: receipt
  }
  no: "declined" {
    bank -> app: reason
  }
}
```

Never stack the branches as separate groups instead. That turns "these are alternatives" into
"these happen in sequence" — a meaning change, not a cosmetic one.

Split a diagram when the result is too tall to read: one D2 file per scenario, each reading
straight down, with the shared tail repeated.

## Construct mapping

| mermaid | D2 | Verdict |
|---|---|---|
| `graph`/`flowchart TD` | `direction: down` | exact |
| `classDef` + `class` | `classes` block | **better** — colours live in one place |
| `{...}` rhombus | `shape: diamond` | exact |
| `([...])` stadium | `shape: oval` | exact |
| `[(...)]` cylinder | `shape: cylinder` | exact |
| `-->` `-.->`  | `->` + `style.stroke-dash` | exact |
| `-->|label|` | `a -> b: label` | exact |
| `A & B --> C` | two separate connections | exact (1 mermaid line → 2 D2 lines) |
| `<br/>` in a label | `\n` inside a **quoted** label | exact |
| `subgraph` | container | exact |
| `subgraph ... direction LR` | *dropped* unless you render with TALA | usually survives anyway; see below |
| `participant X as Y` | `X: Y` under `layout: sequence` | exact |
| `->>` `-->>` | `->`, with `style.stroke-dash: 3` for returns | exact |
| `->>+` / `-->>-` activation | span — a nested object on an actor | close |
| `Note over A` | `A.memo: "text" {shape: page}` | exact |
| `Note over A, B` spanning two actors | note on one actor only | **degraded** |
| `rect rgb(...)` phase band | a labelled `shape: edge-group` | **better** — the phase gets a name |
| `opt` | nested `shape: edge-group` | close |
| `par` | nested `shape: edge-group` labelled "Parallel …" | degraded — no par semantics |
| `alt` / `else` | `shape: edge-group {branched: true}`, one named block per branch | exact |
| `autonumber` | on by default; `numbered: false` turns it off | exact |
| `stateDiagram-v2`, `[*]` | shapes + circle pseudo-states | neutral |
| `<b>` `<i>` inside labels | nothing — plain labels are one weight | lost |

## What actually improves

- **`classDef` → `classes`.** Six repeated colour rules become one block. Restyling a
  whole diagram becomes a four-line edit.
- **`rect rgb(...)` → a labelled group.** In mermaid the phase is a background colour you
  decode; in D2 it is a titled frame. Move the `Note over …: Phase 2 …` header into the
  group's title and the diagram reads better than the original.
- **Imports.** If several diagrams share a palette, put it in `_classes.d2` and
  `...@_classes` from each.

## Traps specific to conversion

**Literal newlines instead of `\n`.** Writing a multi-line label across real lines makes
every continuation line a **new shape**. It compiles. Always quote multi-line labels:
`p: "line one\nline two"`. Verify with `render.py --check`.

**`<b>`/`<i>` do not survive.** Strip them. Do not reach for a Markdown block to get bold
back — Markdown labels ignore `stroke` (no border) and collapse single newlines into one
paragraph. Use a plain quoted label with `\n`.

**`&amp;` and other HTML entities** need decoding to `&` first.

**Per-container `direction` is dropped under dagre and ELK**, because only TALA honours it. TALA is built
in (d2 v0.10.1 and v0.12.0), so `--layout tala` keeps it. In practice ELK often
places parallel lanes side by side anyway, because they are independent branches off the
same node — verified on two diagrams. Treat that as luck, not a guarantee.

**Mermaid `%%{init: ...}%%` config blocks** have no equivalent. Their content (actor
margins, widths) is layout tuning you can usually drop.

## Suggested workflow

1. Extract every mermaid block with its source note, so provenance survives.
2. Run the script on the sequence diagrams. Take the others by hand, with the table above.
3. Keep the original mermaid node IDs as D2 keys — ugly, but it makes the two diffable.
4. Convert, render, **look at the PNG**, and run `--check` against your expected counts.
5. Record what was lost in a comment at the top of the `.d2`. The next reader needs to
   know that a note on one actor used to span two.
