# PartParam

**The inputs, tables, formulas and rules of a parametric part, as text.** You
give a few inputs, such as a nominal size. PartParam looks up the rest in a
table, computes what follows and checks that it fits together. The result is a
list of named values, or a refusal that says why.

| `dn = 20` | `dn = 25` | `dn = 32` |
| --- | --- | --- |
| ![Sleeve DN 20](docs/img/sleeve-20.png) | ![Sleeve DN 25](docs/img/sleeve-25.png) | ![Sleeve DN 32, with a wider collar](docs/img/sleeve-32.png) |

One input changes, all numbers follow. They come from this one file
([`examples/sleeve.partparam`](examples/sleeve.partparam)):

```partparam
// A sleeve with a collar. The sizes are invented for this example.
rows sizes (DN, Series, Bore, Outer, L) =
  [20, "light", 20, 28, 25],
  [20, "heavy", 20, 34, 30],
  [25, "light", 25, 32, 30],
  [25, "heavy", 25, 40, 35],
  [32, "heavy", 32, 50, 40]

field dn: choice(sizes.DN) = 20 "Nominal size"
field series: choice(sizes[DN: dn].Series) = "heavy" "Series"
field l: length? in 10..200 "Length (mm)"
field b: length = 6 in 2..20 "Collar thickness (mm)"

table row = sizes[DN: dn, Series: series]
let bore = row.Bore
let outer = row.Outer
let collar = outer + (8 if dn < 32 else 12)
let l = first(l, row.L)

check b < l / 2 : "A collar of {b:g} mm is too thick for a length of {l:g} mm."
warn (outer - bore) / 2 >= 4 : "The wall of DN {dn} {series} is thinner than 4 mm."
```

The part itself is an ordinary Partdown file beside it,
[`examples/sleeve.part`](examples/sleeve.part). It takes the values as its
parameters and knows nothing of PartParam.

[Tour](docs/tour.md) · [Reference](docs/reference.md) ·
[Card for agents](docs/cheatsheet.md) · [Specification](SPEC.md) ·
[Open questions](docs/open-questions.md)

## Why

- **Real parts come in sizes, and sizes come from tables.** Somebody picks
  "DN 25, light" and five dimensions follow. That usually lives in a spreadsheet
  or in code written for one part.
- **Text CAD does not cover it.** Partdown has typed parameters with a default,
  a range and a label, computed values (`let`, `formula`) and checks of the
  finished body (`check min_wall >= 2 mm`). As far as we found, it has no table
  lookup, no choice that depends on another input, no text or optional inputs and
  no conditions ([what we looked at](docs/reference.md#what-partdown-has-itself)).
- **A wrong size is refused, not built.** A value that is not offered, or a rule
  that fails, ends with a sentence the author of the part wrote.
- **A text cannot run code.** Expressions are walked over a short list of allowed
  operations, never passed to `eval`, and every text ends within fixed limits.

## Try it

```sh
git clone https://github.com/jeanole/partparam
cd partparam
python3 -m venv .venv && . .venv/bin/activate
pip install . partup
partparam examples/sleeve.partparam --set dn=25
```

```text
sizes   5 rows
dn      25
series  "heavy"
l       35
b       6
row     DN 25, Series "heavy", Bore 25, Outer 40, L 35
bore    25
outer   40
collar  48
```

It needs Python 3.11 or newer and nothing else; `partup` is only there to build
the part. For that, `--for` picks the values the Partdown file declares as
`param` and prints them as options:

```sh
partparam examples/sleeve.partparam --set dn=25 --for examples/sleeve.part
```

```text
--set=bore=25
--set=outer=40
--set=collar=48
--set=l=35
--set=b=6
```

So this builds the size as a STEP file:

```sh
partup build examples/sleeve.part -o sleeve-25.step \
  $(partparam examples/sleeve.partparam --set dn=25 --for examples/sleeve.part)
```

```text
Wrote sleeve-25.step
```

Inputs that do not fit are refused, with exit code 1:

```sh
partparam examples/sleeve.partparam --set dn=32 --set series=light
```

```text
Series: 'light' is not offered. Choose from heavy.
```

`--fields` lists the inputs with their choices and ranges, `--json` gives any of
this as data. In Python:

```python
from partparam import fields, resolve

with open("examples/sleeve.partparam", encoding="utf-8") as f:
    text = f.read()

values, warnings = resolve(text, {"dn": 25, "series": "light"})
assert values["outer"] == 32
assert warnings == ["The wall of DN 25 light is thinner than 4 mm."]

series = fields(text, {"dn": 32})[1]        # what a form has to ask for
assert series["options"] == ["heavy"]
```

## What it can say

| You want | You write | |
| --- | --- | --- |
| an input with a default and a range | `field b: length = 6 in 2..20 "Collar (mm)"` | [Fields](docs/reference.md#field) |
| an input that may stay empty | `field l: length? "Length (mm)"` | [Optional](docs/reference.md#optional-fields) |
| a choice from a table | `field dn: choice(sizes.DN) = 20` | [Choices](docs/reference.md#choices) |
| a table as an input, any number of rows | `field taps: rows(angle: angle, depth: length?)` | [Tables as an input](docs/reference.md#tables-as-an-input) |
| a choice that depends on another | `field series: choice(sizes[DN: dn].Series)` | [Dependent](docs/reference.md#choices-that-depend-on-another-field) |
| a table | `rows sizes (DN, Bore) = [20, 20], [25, 25]` | [Tables](docs/reference.md#rows) |
| one row of it | `table row = sizes[DN: dn]` | [Lookup](docs/reference.md#table) |
| a formula, a condition | `let c = outer + (8 if dn < 32 else 12)` | [Formulas](docs/reference.md#let) |
| something once per row, or only sometimes | `each t in taps { … }`, `when n > 2 { … }` | [Blocks](docs/reference.md#each-when-and-add) |
| a new table, row by row | `add bores (x: r * cos(t.angle))` | [Blocks](docs/reference.md#each-when-and-add) |
| a value over all rows | `max(b.depth for b in bores)` | [Expressions](docs/reference.md#expressions) |
| a rule that refuses | `check b < l / 2 : "Collar of {b:g} mm is too thick."` | [Rules](docs/reference.md#check-and-warn) |
| a rule that only warns | `warn wall >= 4 : "Thin wall."` | [Rules](docs/reference.md#check-and-warn) |

New to it? The [tour](docs/tour.md) goes from one field to the sleeve above in
six steps.

## How it fits together

| File | Says | Written in |
| --- | --- | --- |
| `sleeve.partparam` | which sizes there are and which numbers follow | **PartParam** |
| `sleeve.part` | what the part is | Partdown |

The two meet only in names: `let bore = …` here, `param bore: length = …` there
([in detail](docs/reference.md#into-partdown)). PartParam never asks what the
values are for, so any program that takes numbers by name can use them.

## Where it stands

Early draft, version 0.4. The language may still change.

- **Works:** everything in the table above. `conformance/` holds 51 cases an
  interpreter has to meet.
- **Specified, not built:** fields that appear only under a condition, labels for
  options, free text made from values, a stricter reader. [`SPEC.md`](SPEC.md) lists
  them in section 9.
- **New in 0.4:** `root`, the smallest value at which a formula is zero; `split`, a
  list typed as text taken apart; `asin acos atan2 ceil` and `pi`. Texts for 0.3
  give the same values.
- **New in 0.3:** the interpreter itself is English and the module `partparam_en`
  is gone: import `resolve`, `fields` and the errors from `partparam`. Its other
  functions have new names ([list](SPEC.md#functions-for-a-host-with-statements-of-its-own)).
  An error carries a `code` and the values in its message
  ([more](docs/reference.md#python)). The language, its values and its messages are
  those of 0.2.
- **New in 0.2:** tables as an input, `each`, `when` and `add`, values over rows,
  and one limit on the work of a whole text. Texts for 0.1 give the same values.
- **What it does not do:** draw or build anything, read units (`6 mm`), loop
  without end, or define functions. A table does not get into a Partdown part yet
  ([why](docs/open-questions.md#8-how-do-rows-get-into-the-part)).

## Take part

The most useful thing right now is a family of parts whose sizes or rules
PartParam cannot describe: the table, the rule in words, and what is missing.
Then the [open questions](docs/open-questions.md), where the language could still
go either way.

```sh
pip install pytest
python -m pytest              # every example in these pages is run, too
python conformance/run.py
```

If `partup` is on the path, the tests also check and build the Partdown files.

## Related

- [Partdown](https://pzfreo.github.io/partup/partdown-2/) is the text language for
  solids by Anthropic, in which the example part is written (the link is
  PartUp's guide to it).
- [PartUp](https://github.com/pzfreo/partup) is an independent open-source program
  that builds Partdown parts as STEP files.
- [PartDim](https://github.com/jeanole/partdim) is a separate language for what
  the drawing of a part shows; PartParam does not need it.

PartParam is not affiliated with Partdown, PartUp or Anthropic.

## Licence

Apache-2.0, see [`LICENSE`](LICENSE).
