# Reference

Every statement with a small example. The exact rules are in the
[specification](../SPEC.md); a slower start is the [tour](tour.md).

The examples say in comments what comes out, and the tests hold them to it:

| Comment | Means |
| --- | --- |
| `// with dn = 25` | the inputs of this example |
| `// -> 25` | the final value of the name on this line |
| `// refused: …` | these inputs do not fit |
| `// warning: …` | the run goes on, with this message |
| `// error: …` | the text itself is wrong |

Contents: [A text](#a-text) · [field](#field) · [rows](#rows) · [table](#table) ·
[let](#let) · [each, when and add](#each-when-and-add) · [Expressions](#expressions) · [check and warn](#check-and-warn) ·
[Into Partdown](#into-partdown) · [Command line](#command-line) ·
[Python](#python)

## A text

One statement per line, read from top to bottom. A name can be used below the
line that makes it, not above. `//` starts a comment. Put one space after the
keyword, one after the `:` of a field and one on each side of `=`.

Bare numbers are millimetres and degrees; there are no units in the text.
Names are letters, digits and `_`; `d` and `D` are two names.

```partparam
field od: length = 30 "Outer diameter (mm)"   // -> 30
let id = od - 2 * 4                           // -> 22
```

A statement goes on while a bracket is open or where a line ends in `=` or `,`.
Put a long formula in brackets:

```partparam
let od = 30
let id = 22
let area = (3.14159 / 4 *
  (od * od - id * id))                        // -> 326.72536
```

## field

An input: `field`, a name, `:`, a type; then, each optional and in this order,
`= default`, `in range` and a label in quotes. Without a label the messages use
the name.

| Type | Takes |
| --- | --- |
| `length` | a number, in mm |
| `angle` | a number, in degrees |
| `count` | a whole number |
| `text` | a text |
| `choice(…)` | one of the values in the brackets |
| `rows(…)` | a table, one row per hole, bend or whatever the part has several of |

A field without a default must be given:

```partparam
field l: length "Length (mm)"
// refused: Length (mm) is missing.
```

```partparam
// with holes = 2.5
field holes: count = 4 "Holes"
// refused: Holes: '2.5' does not fit.
```

### Ranges

`in 2..20` includes both ends; `>` and `<` exclude them. One end may be left
out. The ends may be computed. A default outside its range is refused, too.

```partparam
// with b = 25
field b: length = 6 in 2..20 "Collar (mm)"
// refused: Collar (mm): 25 is not possible, allowed is at least 2 and at most 20.
```

```partparam
// with depth = 30
field l: length = 30 in >0.. "Length (mm)"
field depth: length = 10 in >0..<l "Depth (mm)"
// refused: Depth (mm): 30 is not possible, allowed is more than 0 and less than 30.
```

### Optional fields

With a `?` after the type the field may stay empty and is then `none`. `first`
takes the first value that is not `none`.

```partparam
field l: length? "Length (mm)"                // -> none
let used = first(l, 30)                       // -> 30
```

### Choices

Values, whole columns of a table, or both. Each is offered once. The text of a
number finds the number, so a form may send `"25"`; the value is then the one of
the table.

```partparam
// with dn = "25"
rows sizes (DN, Bore) = [20, 20], [25, 25]
field dn: choice(sizes.DN) = 20 "Nominal size"        // -> 25
field seal: choice("none", "ring") = "ring" "Seal"    // -> "ring"
```

```partparam
// with dn = 30
field dn: choice(20, 25, 32) = 20 "Nominal size"
// refused: Nominal size: '30' is not offered. Choose from 20, 25, 32.
```

### Choices that depend on another field

Select the rows first, then take the column. A value that the other input does
not allow is refused; it is never replaced by another one.

```partparam
// with dn = 32, series = "light"
rows sizes (DN, Series) = [25, "light"], [25, "heavy"], [32, "heavy"]
field dn: choice(sizes.DN) = 25 "Nominal size"
field series: choice(sizes[DN: dn].Series) = "heavy" "Series"
// refused: Series: 'light' is not offered. Choose from heavy.
```

### Tables as an input

For what a part has a different number of each time. The columns are written like
fields. On the command line and in a form the rows are typed with `;` between
rows and `/` between cells; in Python they are a list of `dict`. Every row
knows its number, `nr`.

```partparam
// with taps = "0 / 15; 90"
field taps: rows(angle: angle "Angle (deg)", depth: length? "Depth (mm)") "Taps"
let n = len(taps)                             // -> 2
let second = taps[1].angle                    // -> 90
let depth = first(taps[1].depth, 12)          // -> 12
```

```partparam
// with taps = "0; x"
field taps: rows(angle: angle "Angle (deg)") "Taps"
// refused: Taps, row 2, Angle (deg): 'x' does not fit.
```

A default is a list of rows: `field taps: rows(angle: angle) = [[0], [90]]`.

## rows

A table in the text. The column names stand in round brackets, each row in
square ones. A cell is a number, a text, `true`, `false` or `none`.

```partparam
rows sizes (DN, Bore, Note) =
  [20, 20, "stock"],
  [25, 25, none]
let bores = sizes.Bore                        // -> [20, 25]
```

```partparam
rows sizes (DN, Bore) = [20, 20], [25]
// error: Line 1: row 2 of 'sizes' does not have 2 values
```

A table can also come from outside, by [`--tables`](#command-line) or the
argument `table` in [Python](#python). The text uses both kinds alike.

## table

The first row that matches every key, or `none` if there is no such row. A
column of `none` is `none`.

```partparam
// with dn = 25
rows sizes (DN, Series, Bore) = [20, "a", 20], [25, "a", 24], [25, "b", 25]
field dn: choice(sizes.DN) = 20
table row = sizes[DN: dn, Series: "b"]
let bore = row.Bore                           // -> 25
table other = sizes[DN: dn, Series: "z"]      // -> none
let no_bore = other.Bore                      // -> none
```

`sizes[DN: dn]` alone means all matching rows, and `sizes[DN: dn].Bore` their
column.

## let

A computed value.

```partparam
field dn: choice(20, 25, 32) = 32
let collar = 50 + (8 if dn < 32 else 12)      // -> 62
let half = collar / 2                         // -> 31
```

A `let` may use a name again. The new value holds from there on. Its one good
use is to complete an empty field:

```partparam
rows sizes (DN, L) = [20, 25], [25, 30]
field l: length? "Length (mm)"                // -> 25
table row = sizes[DN: 20]
let l = first(l, row.L)                       // -> 25
```

A host may want to know what kind of number it is: `let w: angle = 360 / n`. This
computes and checks nothing.

## each, when and add

`each` repeats the statements in its braces: per row of a table, per entry of a
list, or for `1..n`. `when` runs them only if its condition holds. `add` appends
a row to a new table. Together they turn what was asked for into what is made:

```partparam
// with taps = "0 / 15; 90; 200 / 20"
field taps: rows(angle: angle "Angle (deg)", depth: length? "Depth (mm)") "Taps"
let r = 40
each t in taps {
  check t.depth == none or t.depth < 30 : "Tap {t.nr} is too deep: {t.depth:g} mm."
  add bores (x: round(r * cos(t.angle), 2), depth: first(t.depth, 12))
}
when len(bores) > 2 {
  warn r >= 50 : "{r} mm is small for that many bores."
}
let xs = bores.x                              // -> [40, 0, -37.59]
let deepest = max(b.depth for b in bores)     // -> 20
// warning: 40 mm is small for that many bores.
```

- A `let` inside `each` holds for that pass only. What should stay goes into a
  table with `add`. A `let` inside `when` stays.
- `add` also numbers its rows as `nr`. A column a row does not have is `none`.
- The opening `{` ends its line, the closing `}` has a line of its own.
- `#` after a name is the number of the pass: `hole_#` is `hole_1`, `hole_2`, …

```partparam
each i in 1..3 {
  let hole_# = i * 10
  add holes (z: hole_#)
}
let z = holes.z                               // -> [10, 20, 30]
```

Repetitions are limited: 200 rows, and a fixed amount of work for a whole text.
There is no loop that could go on for ever.

```partparam
each i in 1..1000 {
  add holes (z: i)
}
// error: Line 1: counting is from..to in whole numbers, at most 200
```

## Expressions

| | |
| --- | --- |
| Arithmetic | `+ - * /` and round brackets |
| Comparison | `< <= > >= == !=`, also `0 < b < l` |
| Logic | `and`, `or`, `not` |
| Condition | `a if test else b` |
| Membership | `x in [1, 2]`, `x not in t.Col` |
| Values | `3`, `0.5`, `"text"`, `[1, 2]`, `true`, `false`, `none` |
| Angles in degrees | `sin cos tan asin acos atan`, `atan2(y, x)`; `pi` |
| Numbers | `sqrt abs min max floor ceil round(x) round(x, digits)` |
| Lists and rows | `x[0]`, `x[-1]`, `x[1:3]`, `len sum any all min max` |
| A value per row | `max(b.depth for b in bores if b.depth > 5)`, `[b.x for b in bores]` |
| Text of a list, number in a text | `join(", ", list)`, `number("33")` |
| Pieces of a text | `split("30/90; 45", ";")` |
| Where a formula is zero | `root(x * x - 2 for x in [0, 2])`, see [below](#a-list-typed-as-text-and-a-root) |
| Missing values | `first(a, b, …)` |

There are no functions of your own, and nothing repeats except over rows, a list
or `1..n`.
`round` rounds a half to the even neighbour.

```partparam
let a = sin(30) < 0.51 and 2 in [1, 2]        // -> true
let b = round(2.5)                            // -> 2
let c = round(7.126, 2)                       // -> 7.13
let d = max(4, sqrt(25))                      // -> 5
let e = "M" + "8"                             // -> "M8"
let f = 1 == "1"                              // -> false
```

```partparam
rows bores (Angle, Depth) = [0, 12], [90, 20]
let deepest = max(b.Depth for b in bores)     // -> 20
let deep = [b for b in bores if b.Depth > 15] // -> 1 rows
let angle = deep[0].Angle                     // -> 90
let angles = join(", ", bores.Angle)          // -> "0, 90"
let a = number("33")                          // -> 33
let b = number("middle")                      // -> none
```

Computing with `none` is an error, so test for it first:

```partparam
let limit = none
let ok = limit == none or limit > 5           // -> true
```

```partparam
let limit = none
let ok = limit > 5
// error: Line 2: cannot compute 'limit > 5' ('>' not supported between instances of 'NoneType' and 'int')
```

### A list typed as text, and a root

`split` cuts a text at any of the characters it is given; `number` reads a piece.

```partparam
field bores: text = "30/0/10; 45/90/8" "Bores: height/angle/diameter"
each b in split(bores, ";") {
  let w = split(b, "/")
  check len(w) == 3 : "Bore {b}: three numbers are needed."
  add holes (z: number(w[0]), angle: number(w[1]), d: number(w[2]))
}
let count = len(holes)                        // -> 2
let highest = max(h.z + h.d / 2 for h in holes) // -> 49
```

`root` looks for the smallest value at which a formula is zero, where it cannot be
solved by hand. Here an arc of 100 mm is to rise 20 mm. After `if` stands what has to
hold there; without a root it is `none`.

```partparam
let length = 100
let rise = 20
let a = root(length * (1 - cos(x)) - rise * pi * x / 180 for x in [1, 90])
check a != none : "No such arc."
let angle = round(a, 3)                       // -> 23.235
```

## check and warn

The condition says what must **hold**. A failed `check` refuses the inputs. A
failed `warn` adds its message and goes on.

```partparam
// with b = 20
field l: length = 30 "Length (mm)"
field b: length = 6 "Collar (mm)"
check b < l / 2 : "A collar of {b:g} mm is too thick for {l:g} mm."
// refused: A collar of 20 mm is too thick for 30 mm.
```

```partparam
let wall = 3.5
warn wall >= 4 : "The wall is only {wall:.1f} mm."
// warning: The wall is only 3.5 mm.
```

In a message `{name}` is the value as it is, `{b.depth}` a cell of a row, `{name:g}` a number without
trailing zeros and `{name:.1f}` one with a fixed number of decimals.

A rule for one case only starts with the opposite of the case:

```partparam
field tapered: choice("yes", "no") = "yes"
field a: length = 3 "Wall (mm)"
check tapered == "no" or a > 5 : "A taper needs a wall above 5 mm."
// refused: A taper needs a wall above 5 mm.
```

## Into Partdown

PartParam computes values. A Partdown file takes them as `param`. The two meet
in the **names** and nowhere else:

1. Give the values the names of the part's parameters: `let bore = …` for
   `param bore: length = …`.
2. `partparam TEXT --for PART` prints those values as `--set=NAME=VALUE`, one per
   line, and `partup` takes them as they are.

```sh
partup info examples/sleeve.part \
  $(partparam examples/sleeve.partparam --set dn=32 --set l=60 --for examples/sleeve.part)
```

```text
Sleeve
  Size     62.000 × 62.000 × 60.000 mm
...
```

What `--for` does in detail:

- Other names of the text (`row`, `dn`, …) are left out.
- A value that is `none`, a text or a list is refused: a Partdown parameter is a
  number.
- A `param` with no value of that name keeps the default of the part. That is
  noted on stderr, because it may be a misspelt name.
- If the inputs are refused, the shell would go on and build the default size.
  To prevent that, `--for` then prints `--partparam-refused`, an option `partup`
  does not know, so the build fails as well.
- It only looks for `param NAME` in the file. It does not check the Partdown.

Keep rules where they belong: a rule between inputs (`b < l / 2`) in
PartParam, a rule about the finished body (`check min_wall >= 2 mm`) in the part.

### What Partdown has itself

Checked in [PartUp's reference](https://pzfreo.github.io/partup/partdown-2/reference/expressions/)
and with PartUp 0.2.27. PartUp is an independent implementation, so Anthropic's
own may know more.

| | Partdown | PartParam |
| --- | --- | --- |
| Inputs | `param`: length, angle, count, ratio, with a default | `field`: length, angle, count, text, choice, a table; may be required or optional |
| Range | `in low..high`, both ends; an end may use an earlier `param` | one end is enough; an end may be excluded |
| Computed values | `let`, `formula` | `let` |
| Lists | `sizes[0]`; the index is a literal, so an input cannot select an entry | lookup by any column |
| Conditions | none found | `a if test else b`, `and`, `or`, `not`, `when` |
| Repeating | patterns of a feature | `each` over rows or `1..n` |
| Rules | `check` on the finished body (`size.x`, `min_wall`) and on assemblies (`clearance`, `no_collisions`) | `check` and `warn` between any values, with a message |

If `param`, a range and `let` are enough for your part, you do not need PartParam.

## Command line

`partparam FILE`, then any of:

| Option | |
| --- | --- |
| `--set NAME=VALUE` | an input; may be repeated. `--set l=` counts as not given |
| `--for PART` | only the values this Partdown file declares as `param`, as options for `partup` |
| `--fields` | the inputs instead of the values, fitted to the inputs given |
| `--tables FILE` | tables from outside, as JSON: `{"name": [{"Column": 1}, …]}` |
| `--json` | data instead of lines |

The exit code is 0, 1 for refused inputs or a wrong text, 2 for wrong options.
Messages and warnings go to stderr.

```sh
partparam examples/sleeve.partparam --set dn=32 --fields
```

```text
dn: choice = 20 of 20, 25, 32 "Nominal size"
series: choice = "heavy" of "heavy" "Series"
l: length? in 10..200 "Length (mm)"
b: length = 6 in 2..20 "Collar thickness (mm)"
```

```sh
partparam examples/sleeve.partparam --set dn=25 --set series=light \
  --for examples/sleeve.part --json
```

```text
{"values": {"bore": 25, "outer": 32, "collar": 40, "l": 30, "b": 6}, "warnings": ["The wall of DN 25 light is thinner than 4 mm."]}
```

With `--json` a refusal is data as well (the message still goes to stderr, too):

```sh
partparam examples/sleeve.partparam --set l=11 --json 2>/dev/null
```

```text
{"error": {"kind": "refusal", "code": "check", "line": null, "field": null, "message": "A collar of 6 mm is too thick for a length of 11 mm."}}
```

`kind` is `refusal`, `text` (the text is wrong, `line` says where) or `file`. `code` says
what is wrong in one word that does not change, `field` which input a refusal is about.

## Python

```python
from partparam import Refusal, TextError, fields, resolve

text = """
field size: choice(threads.Size) = "T 10" "Thread"
table t = threads[Size: size]
let core = t.D - t.P
check core > 9 : "A core of {core:g} mm is too thin."
"""

# tables from outside: a function from a name to its rows
tables = {"threads": [{"Size": "T 10", "D": 10, "P": 1.5},
                      {"Size": "T 20", "D": 20, "P": 2.5}]}

values, warnings = resolve(text, {"size": "T 20"}, tables.__getitem__)
assert values["core"] == 17.5

assert fields(text, {}, tables.__getitem__) == [
    {"name": "size", "type": "choice", "optional": False, "default": "T 10",
     "label": "Thread", "options": ["T 10", "T 20"]}]

try:
    resolve(text, {}, tables.__getitem__)
except Refusal as e:
    assert str(e) == "A core of 8.5 mm is too thin."

try:
    resolve("let a = 1\nlet b = c")
except TextError as e:
    assert (e.line, str(e)) == (2, "Line 2: 'c' is not known")
    assert (e.kind, e.code, e.params) == ("text", "name", {"name": "c"})
```

`Refusal` and `TextError` are both a `PartParamError`. A field with a range also
has the key `range`: `min`, `max`, `min_excluded`, `max_excluded`. A field
`rows(…)` has `columns`, each described like a field.

### Messages in another language

An error has a `code` and in `params` the values of its message
([what else](../SPEC.md#what-an-error-carries)). `say` puts them into your words:

```python
from partparam import MESSAGES, PartParamError, resolve, say

FRENCH = {**MESSAGES,
          "line": "Ligne {line} : {message}",
          "name": "« {name} » est inconnu",
          "required": "{label} manque."}

try:
    resolve('field l: length "Longueur"')
except PartParamError as e:
    assert (e.code, e.field) == ("required", "l")
    assert say(e, FRENCH) == "Longueur manque."

try:
    resolve("let b = c")
except PartParamError as e:
    assert say(e, FRENCH) == "Ligne 1 : « c » est inconnu"
```

`MESSAGES` holds every code with its English message: a format string, or a function
of `params` where a list has to be joined. A program that speaks only one other language
can put its texts into `MESSAGES` once instead; `str(error)` then has them. The message
of a `check` is what the author wrote, in any case.
