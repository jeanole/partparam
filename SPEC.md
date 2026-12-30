# PartParam: specification (draft 0.1)

PartParam turns a few inputs and some tables into the named values of a part: fields, lookups,
formulas and rules. It draws nothing and builds nothing.

Sections 1-8 are **implemented today**; where the interpreter differs, the text says so (*today*).
Section 9 is **proposed**: nothing there may be relied on yet.

## 1. Purpose and boundaries

PartParam answers one question: which sizes does this part have, and may it exist? It reads inputs
and tables and gives values, warnings or a refusal. What a value is used for is not its business.

It is made to feed a parametric part, for instance one written in Partdown. A rule about the
finished body (`size.x <= 50`) belongs to the part, a rule between sizes (`d < D`) to PartParam.

Shared notions keep Partdown's meaning: the types `length`, `angle`, `count`, bare numbers as mm and
degrees, trigonometry in degrees, `//` comments, operator precedence. An input is a `field`, not a
`param`, because it may be optional, text or a choice. Only finite numbers cross into a Partdown
part, never text, booleans, lists or `none`; a value goes to the `param` of the same name.

## 2. Interface

An interpreter offers two functions.

| Function | Gives |
|---|---|
| `resolve(text, inputs, table)` | values and warnings, or a Refusal, or a TextError |
| `fields(text, inputs, table)` | the input fields, or a TextError |

- `inputs`: map from field name to value. An absent key and a null both mean "not given". The host
  turns form text into numbers and drops empty strings; only a `choice` accepts the text form of its
  value. An input no field names is a Refusal, given after the text has run without one.
- `table(name)`: supplied by the host. Returns the rows of that table in order, each a map with the
  same columns to number, text, boolean or none. An unknown table is a TextError. The function must
  be pure during one resolve. Selecting is the interpreter's work, so own and external tables behave
  alike.
- `values`: every name with its last value. `warnings`: messages in text order.
- **Refusal**: the text is sound, these inputs do not fit (required field empty, value not offered,
  `check` failed). **TextError**: the text is wrong; it names the line. The first of either ends the
  run; there is no partial result.
- `fields` gives, in text order, `name`, `type`, `optional`, `default`, `label`, for a choice its
  `options` and for a range its ends. It evaluates the text with the inputs so far, so a choice,
  default or range that depends on an earlier field fits them. `check` and `warn` do not run; a
  field without a valid value is `none`, and what cannot be computed from it is empty.

In this repository `partparam_en.py` has these functions. `partparam.py`, which does the work, names
them `auswerten(text, inputs, table)` and `felder(text, table, inputs)`, and its errors `TeilFehler`
and `TextFehler`, a subclass of the first.

## 3. Text and lines

```partparam
rows size (DN, d, D) = [15, 16, 24], [20, 21, 30]
field dn: choice(size.DN) = 20 "Nominal size"
field l: length = 25 "Length (mm)"
table z = size[DN: dn]
let wall = (z.D - z.d) / 2                    // -> 4.5
check l > 0 : "A length of {l:g} mm is not possible."
warn wall >= 4 : "The wall is only {wall:.1f} mm."
```

A text is a list of statements. A statement is one line; it continues while a `(` or `[` is open or
the line ends in `=` or `,`. `//` outside quotes starts a comment that ends with the line. Empty
lines count for line numbers only. A file is UTF-8 and is named `*.partparam`.

**Embedded.** A host that keeps several kinds of text in one document may wrap the statements: a
first line `part "…" {`, then blocks `name {` … `}` each closed by a `}` on a line of its own, then a
closing `}`. The interpreter then reads the block `param` and skips all others. Such a document is
not a Partdown file, although its first line looks like one, and Partdown programs refuse it. For a
Partdown part write a file of its own beside it.

## 4. Grammar

```ebnf
document  = { statement nl } ;           (* or embedded, section 3 *)
statement = field | rows | table | let | check | warn ;

field     = "field" name ":" type [ "?" ] [ "=" expr ] [ "in" range ] [ string ] ;
range     = [ [ ">" ] expr ] ".." [ [ "<" ] expr ] ;     (* one end at least *)
type      = "length" | "angle" | "count" | "text"
          | "choice" "(" option { "," option } ")" ;
option    = expr ;                       (* a list, e.g. t.Col, gives its items *)
rows      = "rows" name "(" column { "," column } ")" "=" list { "," list } ;
table     = "table" name "=" select ;
select    = table-name "[" column ":" expr { "," column ":" expr } "]" ;
let       = "let" name "=" expr ;
check     = "check" expr ":" template ;
warn      = "warn" expr ":" template ;

expr      = or-expr [ "if" or-expr "else" expr ] ;
or-expr   = and-expr { "or" and-expr } ;
and-expr  = not-expr { "and" not-expr } ;
not-expr  = "not" not-expr | compare ;
compare   = sum { ( "<" | "<=" | ">" | ">=" | "==" | "!=" | "in" | "not" "in" ) sum } ;
sum       = product { ( "+" | "-" ) product } ;
product   = unary { ( "*" | "/" ) unary } ;
unary     = "-" unary | postfix ;
postfix   = primary { "." column | "[" [ expr ] ":" [ expr ] "]" } ;
primary   = select | table-name "." column | number | string | "none" | "true" | "false" | name | list
          | function "(" [ expr { "," expr } ] ")" | "(" expr ")" ;
list      = "[" [ expr { "," expr } ] "]" ;

table-name = name { "." name } ;
name      = ( letter | "_" ) { letter | digit | "_" } ;       (* ASCII *)
column    = name ;
number    = digits [ "." digits ] [ ( "e" | "E" ) [ "+" | "-" ] digits ] ;
string    = '"' { any character except '"' and end of line } '"' ;
template  = string ;                     (* with placeholders, section 7 *)
```

Function names, keywords and `none true false` are reserved. There is no index (`x[0]`), `%`, `**`,
unary `+`, loop or definition of functions.

The present reader is stricter about spaces than this grammar: exactly one after the keyword and
after `:`, one on each side of `=` and before a message's `:`. It is laxer elsewhere, because it
borrows Python's parser: `0x10`, `1_000`, `'x'`, `"a" "b"`, `"\x41"`, `True`, `1 # x`, non-ASCII and
reserved names are accepted. None of that is PartParam, and a text must not use it.

## 5. Values

| Kind | Literal | Notes |
|---|---|---|
| number | `3`, `0.5`, `1e-3` | IEEE 754 binary64; no units in the text |
| text | `"G 1/2"` | Unicode, no escapes |
| boolean | `true`, `false` | from comparisons |
| none | `none` | "there is no value" |
| list | `[1, 2]` | at most lists of lists |
| table, row | `rows`, `table` | a table is a list of rows |

**none.** A column of `none` is `none`, so `z.L` is safe when the row is missing. `none` equals only
itself. Arithmetic, ordering, functions and number formats on `none` are TextErrors; test first (`z
== none or z.L > 5`).

**first(a, b, ...)** is the first argument that is not `none`; `none` if there is none. `0`, `""`
and `false` are values and are returned. All arguments are evaluated, so an error in a later one
still counts.

**Truth.** `none`, `false`, `0`, `""` and `[]` are false, all else is true. `and` / `or` evaluate
left to right, stop early and give the last operand evaluated: `0 or 5` is `5`. For "use the
default", write `first`, never `or`. `a if c else b` evaluates only the branch taken.

**Equality.** Numbers compare by value (`1 == 1.0`), text by code points; there is no tolerance
(`0.1 + 0.2 == 0.3` is false). A number never equals a text: `1 == "1"` is false. A lookup with a
key of the wrong kind is a TextError, one with `none` finds the rows whose cell is `none`. Text orders by code point. Ordering a number against text is a
TextError. `a < b < c` means `a < b and b < c`. `x in list` uses `==`; the right side is a list.
(*Today* `true == 1` holds; do not use booleans as numbers.)

**Operators.** `+` adds numbers or joins two texts or two lists; `*`, `/`, `-` take numbers only.
Division by zero and a non-finite result are TextErrors. `x[a:b]` cuts a text or list, zero-based,
end excluded, negative from the end. `row.Col` is a cell, `table.Col` the list of a whole column.

**Selecting.** `f[DN: dn, PN: pn]` is the table of all rows in which every key matches, perhaps
empty; `f[DN: dn].PN` is their column. Brackets on a table always select. A name of the document
hides an external table of the same name.

**Functions.** `sin cos tan` (degrees), `atan` (gives degrees), `sqrt abs`, `min max` (several
arguments or one non-empty list), `first`, `round(x)`, `round(x, n)`. `round` works on the binary
value, ties to even: `round(2.5)` is 2, `round(3.5)` is 4, `round(2.675, 2)` is 2.67. Nothing else
rounds implicitly; a format only affects the message.

## 6. Statements, order and names

Statements run from top to bottom; using a name above its statement is a TextError. All names share
one space.

- `field` takes the input, else the default, else `none` if marked `?`, else it refuses. The default
  passes the same validation as an input. A choice matches an offered value that is equal or has the
  same text (`"25"` finds `25`) and yields the **offered** value, of its own kind. Text
  that reads as an equal number matches too (`"25"` finds `25.0`).
- A range holds for input and default, both ends included; `>` before the lower or `<` before the
  upper end excludes it. Its ends are numbers and may be computed; an end that is `none` does not
  bound. A default with `in` or `if` stands in parentheses.
- A choice offers each value once. It may depend on an earlier field:
  `field pn: choice(f[DN: dn].PN) = 16`. Where nothing matches it offers nothing. A value no longer
  offered is refused, never replaced.
- `rows` makes a table; every row has as many cells as there are columns.
- `table` takes the **first** matching row, or `none`.
- `let` may reuse a name; the new value holds from there on, and the last one is the result. The one
  intended use is refining a field: `let l = first(l, z.L)`. Repeating a `field`, or a `field` over
  a `let`, runs today but has no use.

## 7. Constraints and messages

| Rule | Written as | When violated |
|---|---|---|
| required | a field without default and `?` | refusal "<label> missing" |
| kind | `length angle count` want a finite number, `text` a text | refusal naming the label |
| range | `in 50..150` | refusal naming label, value and what is allowed |
| offered values | `choice(...)` | refusal naming label, value and what is offered |
| between values | `check cond : "..."` | refusal with exactly this message |
| advice | `warn cond : "..."` | message collected, the run goes on |

`cond` states what must **hold**. A rule for one case only is written as an implication: `check not
tapered or a > 5 : "..."`. Put `none` tests first. A rule sees the values as of its line, so a rule
on a refined value stands after the `let`. The first failing `check` ends the run; order rules from
cause to effect.

A `count` must be whole. Without a range any of the three may be 0 or negative.

Placeholders: `{name}`, `{name:g}` (shortest, no trailing zeros), `{name:f}`, `{name:.1f}`. Only a
plain name; any other brace is a TextError. Unknown names, lists and a number format on text or `none`
are TextErrors, found only when the message is needed. Always give numbers a format. Decimal sign is
the point.

## 8. Safety and limits

A text is data from an untrusted author. An interpreter never hands it to an evaluator of its host
language and reaches no host object by attribute or call (`.` selects columns only). It terminates:
no loops, recursion or user functions, every statement runs once. Any malformed text or input is a
TextError or Refusal, never a crash.

| Limit | Value |
|---|---|
| lines per document / characters per statement | 400 / 20 000 |
| text or list made by `+` | 5 000 |
| list nesting | 2 |
| values of one choice | 500 |
| entries of a list with those of its sublists | 20 000 |
| size of a number | 1e15 |
| digits of `round` | -12 … 12 |
| steps of one expression (nodes, plus entries and characters handled) | 100 000 |
| length of a finished message | 5 000 |

## 9. Proposed

Ordered by expected use. 9.1 (ranges) and 9.2 (composite keys, dependent choices) are implemented
and described above.

**9.3 Conditional fields.** `field ring: text? "Ring" when facing == "groove"`. While the condition is
false the field is not asked and is `none`; an input given for it is ignored and named in the
result's `ignored`. `check` and `warn` take `when` too.

**9.4 Smaller additions.**

- Option labels: `choice("cu": "Copper", "al": "Aluminium")`; the value is stored and compared, the
  label only shown.
- Text from values: `let spec = text("Ø{d:g} x {l:g}")` applies section 7's placeholders; without it
  a designation cannot contain a number.
- Limits: `limit min_wall = 2 in 0.1..20 "Least wall (mm)"`, a value the operator may change, not
  the person filling in the part.
- Functions `floor ceil asin acos atan2` and `pi`, as in Partdown.

**9.5 Strict reading.** A parser of its own for section 4 with free spacing; before running, unknown
names, functions and placeholders are reported in every branch, also those not taken; reserved
names, a second `field` of a name, `let` before a `field` of that name and duplicate columns are
TextErrors; booleans are not numbers.

**9.6 Tighter bounds.** Numbers binary64 throughout; 64 nesting levels; one budget of steps for a
whole resolve instead of one per expression.

**9.7 Results for programs.** Errors carry `kind`, `code` (`required`, `range`, `option`, `check`,
`syntax`, `name`, `type`, `limit`), `line`, `field` and `message`, so a host can translate and place
them. A document may start with `partparam 1`; an unknown version is refused, as Partdown does.

## 10. Conformance

`conformance/*.partparam`; the first line of each states status, inputs and expectation. `python
conformance/run.py` runs each in its own process with time and memory
limits, and fails if a `today` case breaks or a `defect` or `proposed` case starts to pass (then
change its status).
