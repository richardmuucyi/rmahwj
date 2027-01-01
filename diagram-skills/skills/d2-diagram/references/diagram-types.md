# D2 diagram types

Special shapes that unlock a whole diagram genre, plus which layout engine each one wants.

- [Sequence diagrams](#sequence-diagrams)
- [UML class diagrams](#uml-class-diagrams)
- [SQL tables / ERDs](#sql-tables--erds)
- [Grid diagrams](#grid-diagrams)
- [C4 diagrams](#c4-diagrams)
- [Choosing a type](#choosing-a-type)

---

## Sequence diagrams

Put `layout: sequence` at the top of the board, or inside a container.

```d2
layout: sequence
alice -> bob: What does it mean to be well-adjusted?
bob -> alice: The ability to play bridge or golf as if they were games.
```

*(This section was checked on d2 v0.12.0, 2026-12-23. The form is not tested on older
versions: there, look at the render and make sure it has lifelines.)*

There is little separate syntax to learn; the ordinary D2 rules apply, with two differences
that matter a lot:

**1. Scope is flat.** An actor has one identity throughout. Inside a group, `alice` is the
same actor as outside it, not a new shape `group.alice`. This is what makes groups work, and
it holds only for groups marked `shape: edge-group`.

**2. Order matters.** Everywhere else in D2 declaration order carries no meaning. Here it
is the whole layout. Actors appear left to right in declaration order, and messages appear
top to bottom in declaration order. Declare actors explicitly when you want a particular
column order:

```d2
layout: sequence
a; b; c; d          # fixes the column order
c -> d
d -> a
b -> d
```

An "actor" is what other tools call a participant.

### Moving an old file to this form

`shape: sequence_diagram` is the old form. d2 v0.12.0 still draws it by the old rules, warns
on every compile, and says v1.0 will remove it. **Changing that one line is not enough**, and
the warning names only the first row below. None of these raises an error:

| In the old file | Write instead | If you leave it |
|---|---|---|
| a group: `title: { … }` | add `shape: edge-group` as its first line | the group becomes an extra actor, and its messages become loops on that actor |
| a note: `bob."text"` | `bob.memo: "text" {shape: page}` | the text is gone; an empty bar stays on the lifeline |
| arrows without numbers | `layout: sequence {numbered: false}` | every arrow gets a number |

`d2 validate <file> --max-warnings 0` fails while the old form is still there. It says nothing
about the groups or the notes, so compare the labels of the old and new renders. A diagram at
the root of the board also gets a 24 px margin where the old form had 100; `--pad 100` brings
it back.

### Numbered arrows

Arrows are numbered in send order by default. Turn that off, or change the style, in the
layout block:

```d2
layout: sequence {
  numbered: false
}
app -> bank: pay
bank -> app: receipt
```

`numbered: inline` writes `1. pay` as plain text. Leave the numbers on when the prose refers to
"step 3", and never type numbers into the labels as well.

### Groups

A group (elsewhere: fragment, frame; `loop` and `opt` in UML) is a container marked
`shape: edge-group`:

```d2
layout: sequence
alice
bob
shower thoughts: {
  shape: edge-group
  alice -> bob: A physicist is an atom's way of knowing about atoms.
  alice -> bob: Today is the first day of the rest of your life.
}
life advice: {
  shape: edge-group
  bob -> alice: If all else fails, lower your standards.
}
```

**Leaving out `shape: edge-group` is the most common sequence-diagram error.** It compiles.
The sign is a group title in the row of actors, or `--check` listing a shape such as
`life advice.alice`. Groups nest; mark each level.

Declare the actors at the top level first, as `alice` and `bob` are above. An actor first seen
inside a group still works, but its column is then wherever it happened to be mentioned.

### Alternatives (`alt` / `else`)

A group with `branched: true` draws one frame with a dashed line between its branches. Each
branch is a named block, and every message must sit in one:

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

Branches need no `shape: edge-group` of their own. A branch can hold another branched group.
By default the numbers run straight on through the branches; add `numbered: true` beside
`branched: true` to get `2a` and `2b` for the same step.

### Notes

A note is a named child of an actor with `shape: page`. It takes its own row on the lifeline:

```d2
layout: sequence
alice -> bob
bob.memo: "In the eyes of my dog, I am a man." {shape: page}
bob -> alice: Chocolate chip.
```

A remark about one message can go on the message instead:
`alice -> bob: Read {annotation: Cache hit}`.

### Spans

A span (elsewhere: lifespan, activation box, activation bar) is a nested object on an
actor, connected to something:

```d2
layout: sequence
alice.t1 -> bob
alice.t2 -> bob.a
alice.t2.a -> bob.a
alice.t2.a <- bob.a
alice.t2 <- bob.a
```

Nesting spans inside spans gives you nested activation bars.

Two span names are special: a message to `worker.create` starts that actor's lifeline there,
and one to `worker.delete` ends it with a cross. Quote the name (`worker."create"`) for an
ordinary span.

### Self-messages and waits

```d2
layout: sequence
father -> father: internal debate ensues
father -- son: 2 seconds
son -> father: well?
```

`--` draws a wait: a dashed row with no arrowhead and no number.

### Styling

Style actors and messages like anything else. Lifeline edges inherit the actor's `stroke`
and `stroke-dash`, which is the lever for showing a dead or inactive participant.
`style.stroke-dash: 3` on a message draws a dashed reply with an open arrowhead.

### Counting what a sequence diagram actually drew

`render.py --check` reports **more connections than you wrote**, and the difference is
not a bug. Each actor's lifeline renders as a dangling connection -- the inventory shows
them as `(client -- )[0]` -- so:

    edges == messages + actors

*(verified: 2 actors and 1 message report 3 connections.)* Assert `--expect-edges` with
that formula or every sequence-diagram assertion you write will be wrong by the actor
count. Waits count as messages. Two things add more:

- a note directly on an actor cuts its lifeline in two: one more edge per note. A note on a
  span adds none.
- the line between two branches is an edge: a group with two branches adds one, with three
  adds two.

Notes, groups and branches count as shapes. Give each a short key and put the words in the
label (`phase1: "Phase 1 - data capture"`): a sentence used as a key is flagged as prose-like.

---

## UML class diagrams

```d2
D2 Parser: {
  shape: class

  +reader: io.RuneReader
  readerPos: d2ast.Position

  -lookahead: "[]rune"
  \#lookaheadPos: d2ast.Position

  +peek(): (r rune, eof bool)
  rewind()
  commit()
  \#peekn(n int): (s string, eof bool)
}

"github.com/terrastruct/d2parser.git" -> D2 Parser
```

Rules:

- Each key is a field or a method. **A key containing `(` is a method**; its value is the
  return type. A method key with no value returns void.
- A field's value is its type. Wrap types containing D2 syntax in quotes — `"[]rune"`.
- Visibility prefixes: none or `+` public, `-` private, `#` protected. **`#` must be
  escaped as `\#`**, otherwise the line is parsed as a comment and vanishes.
- Quote reserved keywords used as member names: `"label": string`.

ELK usually routes class diagrams more cleanly than dagre.

---

## SQL tables / ERDs

```d2
objects: {
  shape: sql-table
  id: int {constraint: primary-key}
  disk: int {constraint: foreign-key}
  json: jsonb {constraint: unique}
  last_updated: timestamp with time zone
}

disks: {
  shape: sql-table
  id: int {constraint: primary-key}
}

objects.disk -> disks.id
```

- Each key is a row; the value after the colon is its type.
- `constraint` is rendered short for the recognised values: `primary-key` → PK,
  `foreign-key` → FK, `unique` → UNQ. Any other constraint is shown verbatim.
- Multiple constraints take an array: `x: int { constraint: [primary-key; unique] }`.
- Foreign keys are just connections between rows: `objects.disk -> disks.id`.
- **Connections point at the exact row only under ELK or TALA.** Under dagre they attach
  to the table as a whole, which usually looks wrong for an ERD — so prefer
  `--layout=elk` here.
- **Rows are not shapes.** The inventory counts the three *tables*, not their columns
  *(verified)*. On an ERD, expected shape count is the table count -- never the column
  count -- so an assertion built from "things I can see" will be far too high.
- Crow's foot arrowheads (`cf-one`, `cf-many`, and the `-required` variants) give
  conventional cardinality notation.
- `fill` styles the header, `stroke` styles the body, `font-color` the header text.
  Because `stroke` is the **row background**, not a border, a bright stroke fills every
  row with it — a cyan stroke on a dark table makes the columns near-invisible. Pick the
  two so header and body both hold the one `font-color`.
- **A `sql-table` label cannot contain a newline.** `users: "user_roles\n(join table)"`
  is a hard error, `shape sql-table cannot have newlines in label` *(verified v0.7.1)* —
  unlike every other shape, where `\n` is the recommended way to break a label. Keep the
  qualifier on one line, or move it to a `shape: text` node beside the table.

---

## Grid diagrams

`layout: grid` imposes a structured grid, bypassing the layout engine.

```d2
layout: grid { rows: 3 }
Executive
Legislative
Judicial
```

- Give it `rows`, `columns` or both. Setting only one of the two lets cells expand to fill.
- It fills **row by row**, whichever you give, so a table can be written the way it is read.
  `flow: column` fills down the columns instead.

**The old form sets `grid-rows`, `grid-columns` and `grid-gap` on the container itself.** It
still draws, but d2 v0.12.2 warns about it and v1.0 removes it. In it, `grid-columns` on its own
fills COLUMN-wise: a table's header row ends up down the first column, and that looks deliberate,
so it is easy to miss. To move an old file without changing its picture *(both forms drawn with
v0.12.0, v0.12.1 and v0.12.2)*:

| Old form | Fill order | The same picture in the new form |
|---|---|---|
| `grid-columns: 3` | column-wise — **scrambles a row-major table** | `layout: grid { columns: 3; flow: column }` |
| `grid-rows: 2` | row-wise | `layout: grid { rows: 2 }` |
| `grid-rows: 2`, then `grid-columns: 3` | row-wise | `layout: grid { rows: 2; columns: 3 }` |
| `grid-columns: 3`, then `grid-rows: 2` | column-wise | `layout: grid { columns: 3; rows: 2; flow: column }` |

A grid inside a grid, or one with only `horizontal-gap` or only `vertical-gap` set, can move by up to
20 px: look at the render.

- Gaps: `gap`, or `vertical-gap` / `horizontal-gap` which override it, all inside the
  `layout: grid` block. `gap: 0` produces solid tables and maps.
- A gap is also added around the grid's own edge: `gap: 120` leaves 120 px above the first row
  and beside the first column, an empty band under a title when the grid has no visible border. To
  set rows far apart without it, put an invisible row between them (`top` and `left` are reserved
  words, so name the rows otherwise):

  ```d2
  classes: { bare: { style: { fill: transparent; stroke: transparent } } }
  rows: "" {
    class: bare
    layout: grid { columns: 1; gap: 0 }
    first: "" { class: bare; layout: grid { rows: 1; horizontal-gap: 40; vertical-gap: 0 }; a: Loans; b: Returns }
    space: "" { width: 10; height: 80; style.opacity: 0 }
    second: "" { class: bare; layout: grid { rows: 1; horizontal-gap: 40; vertical-gap: 0 }; c: Shelf; d: Repairs }
  }
  ```
- Elements in a column share a width and elements in a row share a height, so one long
  label pads a whole row. Fix by setting explicit `width`s.
- Align a ragged grid by padding it with invisible elements (opacity 0).
- Grids nest inside grids.

**Connections between cells inside a grid are straight centre-to-centre segments with no
path-finding**, because the grid has taken positioning away from the layout engine.
Connections to the grid *as a whole* route normally.

**A grid container is ranked as its own component, so edges into its children do not
order it.** Give a grid to a container mid-flow — `internet -> lb -> zones` where `zones`
holds two grid-laid availability zones — and writing `lb -> zones.aza.appa` leaves the
grid unranked relative to `lb`. Both engines then park it *beside* the upstream chain
instead of below it, and the diagram reads with its arrows running backwards: the load
balancer sits at the bottom with traffic apparently flowing up into the servers it feeds.
Nothing errors; the graph is correct and the picture lies.

Edge to the **container**, not into its children:

```d2
lb -> zones: "spreads traffic across both zones"   # ranks the grid after lb
```

*(Verified v0.7.1, dagre and elk alike. Took a 0.48:1 strip with inverted flow to a
0.79:1 diagram reading correctly top-down.)* Watch for it whenever a grid sits in the
middle of a flow rather than at the end of one.

For a table of data, a Markdown table in a single shape is usually less work than a grid,
especially with repeated cell values.

---

## C4 diagrams

D2 has no dedicated C4 mode, but it ships the pieces: `shape: c4-person`, theme `303`
(C4), containers for boundaries, and `layers` for the C4 level hierarchy — Context →
Container → Component, each a layer, linked with `link: layers.<name>` so a reader clicks
down through the levels.

---

## Choosing a type

| The user wants | Use | Layout |
|---|---|---|
| Boxes and arrows, system architecture | plain shapes + containers | dagre, or elk if routes get messy |
| Who calls whom, in what order | `layout: sequence` | n/a — self-laid-out |
| Database schema, entity relationships | `sql-table` | **elk** (row-exact routing) |
| Code structure, types, inheritance | `class` | elk |
| Deployment matrix, org grid, a table | `layout: grid` | n/a — grid controls it |
| The same system at several zoom levels | `layers` | any |
| One system in normal vs failure mode | `scenarios` | any |
| A process unfolding over time | `steps` | any |

When in doubt, plain shapes with containers is the right default. The special shapes are
worth reaching for only when the genre really matches — a sequence diagram drawn as boxes
and arrows is worse than one drawn as a sequence diagram, but an architecture diagram
forced into a grid is worse than one laid out freely.
