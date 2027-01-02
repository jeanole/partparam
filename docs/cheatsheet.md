# PartParam on one page

For agents and for people in a hurry. Details: [reference](reference.md).

PartParam is a text of its own, in a file `NAME.partparam`. It turns inputs and
tables into named values. The shape is a separate, ordinary Partdown file that
takes those values as `param`. Do not mix the two: no PartParam in the `.part`
file, no Partdown in the `.partparam` file.

```partparam
// with dn = 25
rows sizes (DN, Series, Bore, L) =
  [20, "a", 20, 30],
  [25, "a", 25, 35],
  [25, "b", 26, none]
field dn: choice(sizes.DN) = 20 "Nominal size"
field series: choice(sizes[DN: dn].Series) = "a" "Series"
field l: length? in >0..500 "Length (mm)"
field holes: count = 4 in 1.. "Holes"
field mark: text = "x"
table row = sizes[DN: dn, Series: series]
let bore = row.Bore                           // -> 25
let l = first(l, row.L, 40)                   // -> 35
let step = 360 / holes if holes > 1 else 0    // -> 90
check bore < l : "A bore of {bore:g} mm needs more length than {l:g} mm."
warn l <= 30 : "{l:.1f} mm is long."
// warning: 35.0 mm is long.
```

Several of something, a different number each time:

```partparam
// with taps = "0 / 15; 90"
field taps: rows(angle: angle "Angle", depth: length?) "Taps"
each t in taps {
  check t.angle < 360 : "Tap {t.nr}: {t.angle:g} is more than a full turn."
  add bores (angle: t.angle, depth: first(t.depth, 12))
}
when len(bores) > 1 {
  warn min(b.depth for b in bores) > 12 : "A shallow bore."
}
let depths = bores.depth                      // -> [15, 12]
// warning: A shallow bore.
```

These are all the statements: `rows field table let check warn add`, and the
blocks `each … in … {` and `when … {`. Types: `length angle count text choice(…)
rows(…)`. Functions: `sin cos tan atan sqrt abs min max round floor first len sum
any all join number`.

## Rules

1. One statement per line. It goes on while a bracket is open or after a final
   `=` or `,`.
2. Exactly one space after the keyword, after the `:` of a field, around `=` and
   on both sides of the `:` before a message.
3. Declare before use, top to bottom.
4. No units: mm and degrees. No `%`, `**` or functions of your own. Repeating goes
   over rows, a list or `1..n` only. An input, `add` and `1..n` stop at 200.
5. `check` and `warn` state what must **hold**, not what is wrong.
6. An optional field (`?`) is `none` when empty. Complete it with
   `let l = first(l, row.L)`, never with `or`.
7. Text is not number: `1 == "1"` is false. Keep one kind per column.
8. A default with `in` or `if` stands in round brackets.
9. Name the values exactly like the `param` of the Partdown file.
10. A `let` inside `each` is gone after it. Collect with `add`. A `rows(…)` field
    that may stay empty needs the default `= []`; it takes no `?`.
11. A list or table cannot become a `param` of a Partdown file, only a number.
12. Units, fields that appear only sometimes: not possible yet. Say so; do not
    invent syntax.

## Loop

1. Write `my.partparam` and an ordinary `my.part` with matching names.
2. `partparam my.partparam --json`, then with `--fields --json` for the inputs.
   Try the smallest and the largest size with `--set NAME=VALUE`.
3. `partparam my.partparam --for my.part`: no `note:` on stderr means that every
   `param` gets a value.
4. `partup build my.part -o out.step $(partparam my.partparam --set dn=25 --for my.part)`

Exit code 1 means refused inputs or a wrong text. A wrong text names its line.

| Message | Do |
| --- | --- |
| `Line 4: cannot read '…'` | compare spaces and order with the example above |
| `'x' is not known` | declare it above, or correct the name |
| `cannot compute '…'` | often `none` in a formula: use `first`, or test for `none` |
| `cannot look for '25' in the column 'DN'` | text and number mixed: write `25` |
| `… is missing.` | give the input, a default, or make it optional |
| `… is not offered. Choose from …` | take one of the values listed |
| `Unknown inputs: …` | no `field` has this name |
| `… takes 'l', and that is none, not a number.` | complete the value before it goes into the part |
