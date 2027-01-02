# PartParam: specification (draft 0.4)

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
  `options`, for a range its ends and for `rows` its `columns`, described like fields. It evaluates the text with the inputs so far, so a choice,
  default or range that depends on an earlier field fits them. `check` and `warn` do not run; a
  field without a valid value is `none`, and what cannot be computed from it is empty.

In this repository they are in `partparam.py`, with the errors `Refusal` and `TextError`, both a
`PartParamError`.

### What an error carries

| | |
|---|---|
| `kind` | `refusal` or `text` |
| `code` | what is wrong, one word that stays the same when the message is reworded: `required`, `option`, `value`, `range`, `rows_text`, `rows`, `row`, `unknown_input` and `check` for a Refusal; for a TextError `syntax`, `name`, `compute`, `work` and the others in `partparam.MESSAGES`. `none` for an error the host's `table` raised with words of its own |
| `params` | the values in the message, by name: `{"name": "c"}` |
| `line` | of a TextError: the line, or `none` where the text as a whole is wrong (too long, a brace missing) |
| `field` | of a Refusal: the field it is about. A cell of a `rows` field adds `row`, `column` and `column_label` to `params` |
| `message` | the message in English, without the line; the error as text has both |

A host makes messages in its own language from `code` and `params`, never from the English text. The
message of a `check` is the author's own and is not translated.

### Functions for a host with statements of its own

A host may keep blocks of its own beside PartParam (section 3, embedded) and give them the same
expressions, `each` and `when`. In `partparam.py` it finds:

| Function | |
|---|---|
| `lines(text)`, `statements(text)` | `(line, statement)` without comments, continued lines joined; `(line, word, rest)` of a text or of the block `param` |
| `opens_block(line)`, `tree(statements)` | whether a line opens `each` or `when`; the statements with those in a block inside it |
| `run(nodes, values, do, table)` | gives each statement of a tree to `do(line, word, rest)`, one in `each` once per row |
| `each_over`, `number_of`, `numbered`, `pass_work` | the steps of that: what an `each` goes over, what `#` stands for, the names with it, the work of one pass |
| `statement(word, rest, values, inputs, table, warnings)` | runs one statement of section 6 |
| `field(rest, values, table)` | one `field` as `fields` describes it |
| `read(pattern, word, rest)` | takes a statement apart by a regular expression, as those in `STATEMENTS` and `BLOCKS` |
| `evaluate(expression, values, table)`, `fill_in(message, values)` | an expression; the placeholders of a message |
| `split(line, separator)`, `split_when(rest, values)` | cuts outside brackets and quotes; `… when cond` into the statement and whether it holds |
| `limited(f)`, `work(n, line)` | all under one function share the limit on work (section 8); counts work of the host's own |
| `say(error, messages)` | the error in the words of another table `messages`; such words may also be put into `MESSAGES` |
| `Table(rows, columns, kinds)` | rows that know their columns, also when empty |

`fields` also takes the `(line, word, rest)` of a text. An error raised here has a `line` only where
the function knows it; `error.at(line)` adds it. `Missing` (a Refusal, `required`) and `TooMuchWork`
(a TextError, `work`) are classes of their own.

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
closing `}`. The interpreter then reads the block `param` and skips all others, also a block
`build {` … `}` behind the part. Such a document is
not a Partdown file, although its first line looks like one, and Partdown programs refuse it. For a
Partdown part write a file of its own beside it.

## 4. Grammar

```ebnf
document  = { item } ;                   (* or embedded, section 3 *)
item      = ( field | rows | table ) nl | step ;
step      = ( let | add | check | warn ) nl | each | when ;
each      = "each" name "in" ( expr | expr ".." expr ) "{" nl { step } "}" nl ;
when      = "when" expr "{" nl { step } "}" nl ;

field     = "field" name ":" type [ "?" ] [ "=" expr ] [ "in" range ] [ string ] ;
range     = [ [ ">" ] expr ] ".." [ [ "<" ] expr ] ;     (* one end at least *)
type      = "length" | "angle" | "count" | "text"
          | "choice" "(" option { "," option } ")"
          | "rows" "(" cell { "," cell } ")" ;         (* no "?" and no range *)
cell      = name ":" type [ "?" ] [ "=" expr ] [ "in" range ] [ string ] ;   (* not rows *)
option    = expr ;                       (* a list, e.g. t.Col, gives its items *)
rows      = "rows" name "(" column { "," column } ")" "=" list { "," list } ;
table     = "table" name "=" select ;
select    = table-name "[" column ":" expr { "," column ":" expr } "]" ;
let       = "let" name [ ":" kind ] "=" expr ;
add       = "add" name "(" name ":" [ kind "=" ] expr { "," name ":" [ kind "=" ] expr } ")" ;
kind      = "length" | "angle" | "count" ;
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
postfix   = primary { "." column | "[" expr "]" | "[" [ expr ] ":" [ expr ] "]" } ;
primary   = select | table-name "." column | number | string | "none" | "true" | "false" | name | list
          | function "(" [ expr { "," expr } ] ")" | function "(" over ")" | "(" expr ")" ;
list      = "[" [ expr { "," expr } ] "]" | "[" over "]" ;
over      = expr "for" name "in" or-expr { "if" or-expr } { "for" name "in" or-expr { "if" or-expr } } ;

table-name = name { "." name } ;
name      = ( letter | "_" ) { letter | digit | "_" } ;       (* ASCII *)
column    = name ;
number    = digits [ "." digits ] [ ( "e" | "E" ) [ "+" | "-" ] digits ] ;
string    = '"' { any character except '"' and end of line } '"' ;
template  = string ;                     (* with placeholders, section 7 *)
```

Function names, keywords and `none true false` are reserved. There is no `%`, `**`, unary `+`, open
loop or definition of functions. Inside `each` a name may end in `#` (section 6).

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
end excluded, negative from the end; `x[0]` is one entry of a list or one row of a table, and an entry
that is not there is a TextError. The index of a table is a number written out, that of a list any
expression. `row.Col` is a cell, `table.Col` the list of a whole column.

**Over rows.** `cos(t.a) for t in taps if t.a > 0` gives one value per row, in square brackets a list,
as the only argument of a function what it takes. `[t for t in taps if …]` is a table again, with the
columns and numbers of `taps`. The name after `for` holds only there.

**Selecting.** `f[DN: dn, PN: pn]` is the table of all rows in which every key matches, perhaps
empty; `f[DN: dn].PN` is their column. Brackets on a table always select. A name of the document
hides an external table of the same name.

**Functions.** `sin cos tan` (degrees), `asin acos atan atan2(y, x)` (give degrees), `sqrt abs`, `min max` (several
arguments or one non-empty list), `first`, `round(x)`, `round(x, n)`. `round` works on the binary
value, ties to even: `round(2.5)` is 2, `round(3.5)` is 4, `round(2.675, 2)` is 2.67. Nothing else
rounds implicitly; a format only affects the message. `floor(x)`, `ceil(x)`, `len(list)`, `sum any all` over a
list, `join(", ", list)` a text of its entries, `number("33")` the number in a text or `none`. `split("3/4; 5", "/;")` cuts a
text at each of the characters given, `["3", "4", "5"]`: without the blanks around a piece and
without empty pieces; of `none` it is the empty list. `pi` is the number, unless the text has a `pi`
of its own.

**root(f for x in [a, b] if cond)** is the smallest `x` from `a` to `b` at which the expression `f`
is zero, `none` without one. `x` runs over 512 equal steps, `a` and `b` included; where `f` is zero
at a step, or changes its sign between two neighbouring ones, the root is there, halved down to the
last digit. At both steps `cond` has to hold. Two roots within one step, and one that `f` only
touches, are not seen. It needs `a <= b`, and every step counts as work (section 8).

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

- `let name: angle = …` states the kind of the value for the host. It computes and checks nothing.

**Tables as input.** `field taps: rows(angle: angle "Angle", depth: length?) "Taps"` takes a list of
rows: maps from column to value, lists in the order of the columns, or text, `0 / 15; 90` or the same
list as JSON. Each cell is validated like a field, with "row n" in the message. Every row gets its
number as the column `nr`, from 1; an `nr` in the input is ignored.

**add** appends a row to a table; the first `add` makes it. It numbers the rows as `nr`
too. A column missing in a row is `none`. A placeholder in a text cell is filled in. A table
from `rows` or outside cannot be extended; one from a `field` can, and the new cells are not checked
against its columns.

**each** `x in …` runs its statements once per row of a table, entry of a list, or whole number of
`1..n` (both ends). **when** `cond` runs its statements if the condition is true. They nest.

- Inside: `let add check warn each when`. An interpreter may accept others (*today*: all); a text must
  not use them.
- A `let` inside `each` holds for that pass only; afterwards its name is what it was before. A `let`
  inside `when` stays. A table made by `add` stays in both, and exists, empty, if no pass adds a row.
- `#` right after a name is the number of the pass: `nr` of the row (also of a selected one), the number
  counted, else the position. `hole_#` is `hole_1`, `hole_2`, …. In a nested `each` it is the inner one's.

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

Placeholders: `{name}` or a cell `{row.Col}`, `{name:g}` (shortest, no trailing zeros), `{name:f}`, `{name:.1f}`. Only a
name or a cell; any other brace is a TextError. Unknown names, lists and a number format on text or `none`
are TextErrors, found only when the message is needed. Always give numbers a format. Decimal sign is
the point.

## 8. Safety and limits

A text is data from an untrusted author. An interpreter never hands it to an evaluator of its host
language and reaches no host object by attribute or call (`.` selects columns only). It terminates:
`each` and `for` go over what is already there, `root` has a fixed number of steps, there is no open loop, recursion or user function, and
all work of a resolve is counted against one limit. It is counted, not timed, so a text runs
everywhere or nowhere. Any malformed text or input is a
TextError or Refusal, never a crash.

| Limit | Value |
|---|---|
| lines per document / characters per statement | 600 / 20 000 |
| text or list made by `+` | 5 000 |
| list nesting | 2 |
| values of one choice | 500 |
| entries of a list with those of its sublists | 20 000 |
| size of a number | 1e15 |
| digits of `round` | -12 … 12 |
| steps of one expression (nodes, plus entries and characters handled) | 100 000 |
| length of a finished message | 5 000 |
| rows of an input or of `add`, numbers of `from..to` | 200 |
| statements run in all | 20 000 |
| work of one resolve (statements, passes, steps of expressions; about 1 per microsecond) | 600 000 |

## 9. Proposed

Ordered by expected use. 9.1 (ranges) and 9.2 (composite keys, dependent choices) are implemented
and described above.

**9.3 Conditional fields.** `field ring: text? "Ring" when facing == "groove"`. While the condition is
false the field is not asked and is `none`; an input given for it is ignored and named in the
result's `ignored`. `check` and `warn` take `when` too.

**9.4 Smaller additions.**

- Option labels: `choice("cu": "Copper", "al": "Aluminium")`; the value is stored and compared, the
  label only shown.
- Text from values: `let spec = text("Ø{d:g} x {l:g}")` applies section 7's placeholders. Today only
  `join` and a text cell of `add` turn a number into text.
- Limits: `limit min_wall = 2 in 0.1..20 "Least wall (mm)"`, a value the operator may change, not
  the person filling in the part.

**9.5 Strict reading.** A parser of its own for section 4 with free spacing; before running, unknown
names, functions and placeholders are reported in every branch, also those not taken; reserved
names, a second `field` of a name, `let` before a `field` of that name and duplicate columns are
TextErrors; booleans are not numbers.

**9.6 Tighter bounds.** Numbers binary64 throughout; 64 nesting levels.

**9.7 A version line.** (What errors carry is implemented, section 2.) A document may start with `partparam 1`; an unknown version is refused, as Partdown does.

## 10. Conformance

`conformance/*.partparam`; the first line of each states status, inputs and expectation. `python
conformance/run.py` runs each in its own process with time and memory
limits, and fails if a `today` case breaks or a `defect` or `proposed` case starts to pass (then
change its status).
