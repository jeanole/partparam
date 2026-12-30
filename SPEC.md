# PartParam: specification (draft 0.1)

PartParam turns a few inputs and some tables into the named values of a part: fields, lookups,
formulas and rules. It draws nothing and builds nothing.

Sections 1-8 are **implemented today**; where the interpreter differs, the text says so (*Defect*).
Section 9 is **proposed**: nothing there may be relied on yet.

## 1. Purpose and boundaries

| Layer | Question | Reads | Gives |
|---|---|---|---|
| **PartParam** | which sizes does this part have, and may it exist? | inputs, tables | values, warnings, or a refusal |
| **Form / Partdown** | what body is that? | values | a solid |
| **PartDim** | what does its drawing state? | values, the form's points | dimensions, notes |

A layer knows only the ones before it. A rule about the finished body (`size.x <= 50`) belongs to
Partdown, a rule between sizes (`d < D`) to PartParam.

Partdown 2 already has typed parameters with range and label, `let`, arithmetic, lists and size
checks. Its guide knows no text values, choices, optional parameters, conditions, tables or messages
of a `check`: those are what PartParam is for. Shared notions keep Partdown's meaning: the types
`length`, `angle`, `count`, bare numbers as mm and degrees, trigonometry in degrees, `//` comments,
operator precedence. An input is a `field`, not a `param`, because it may be optional, text or a
choice. Only finite numbers cross into Partdown, never text or `none`.

## 2. Interface

```
resolve(text, inputs, table) -> values, warnings   | Refusal | TextError
fields(text, table)          -> the input fields   | TextError
```

- `inputs`: map from field name to value. An absent key and a null both mean "not given". The host
  turns form text into numbers and drops empty strings; only a `choice` accepts the text form of its
  value. An input no field names is a TextError.
- `table(name, column, value)`: supplied by the host. Returns the first row whose `column` equals
  `value` as a map from column name to number, text, boolean or none; `none` where there is no such
  row; for the special value COLUMN the distinct values of that column in table order. An unknown
  table or column is a TextError. `value` may be a list; what it then means is the host's matter.
  The function must be pure during one resolve.
- `values`: every name with its last value. `warnings`: messages in text order.
- **Refusal**: the text is sound, these inputs do not fit (required field empty, value not offered,
  `check` failed). **TextError**: the text is wrong; it names the line. The first of either ends the
  run; there is no partial result.
- `fields` gives, in text order, `name`, type, `optional`, `default`, `label` and for a choice its
  values. It reads only `field` and `rows` statements: a default or choice that uses a `let`, a
  `table` or another field resolves but makes `fields` fail. Until 9.2 a portable text avoids that.

## 3. Text and lines

```
part "Bush" {
  param {
    rows size (DN, d, D) = [15, 21.6, 30], [20, 27.2, 36]
    field dn: choice(size.DN) = 20 "Nominal size"
    field l: length = 25 "Length (mm)"
    table z = size[DN: dn]
    let wall = (z.D - z.d) / 2
    check l > 0 : "A length of {l:g} mm is not possible."
    warn wall >= 4 : "The wall is only {wall:.1f} mm."
  }
}
```

A statement is one line; it continues while a `(` or `[` is open or the line ends in `=` or `,`.
Later blocks (`shape`, `dim`) belong to the other layers. They are not
read. A text may also be the statements alone, without `part` and `param`.

## 4. Grammar

```ebnf
document  = "part" string "{" nl "param" "{" nl { statement nl } "}" nl
            { other-block } "}" ;
statement = field | rows | table | let | check | warn ;

field     = "field" name ":" type [ "?" ] [ "=" expr ] [ string ] ;
type      = "length" | "angle" | "count" | "text"
          | "choice" "(" option { "," option } ")" ;
option    = expr ;                       (* a list, e.g. t.Col, gives its items *)
rows      = "rows" name "(" column { "," column } ")" "=" list { "," list } ;
table     = "table" name "=" table-name "[" column ":" expr "]" ;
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
primary   = number | string | "none" | "true" | "false" | name | list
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
reserved names are accepted. None of that is PartParam, and a text must not use it. A column of an
external table as a choice option must name an undotted table (*Defect*).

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
(`0.1 + 0.2 == 0.3` is false). A number never equals a text: `1 == "1"` is false, and a lookup with
the wrong kind finds no row. Text orders by code point. Ordering a number against text is a
TextError. `a < b < c` means `a < b and b < c`. `x in list` uses `==`; the right side is a list.
(*Today* `true == 1` holds; do not use booleans as numbers.)

**Operators.** `+` adds numbers or joins two texts or two lists; `*`, `/`, `-` take numbers only.
Division by zero and a non-finite result are TextErrors. `x[a:b]` cuts a text or list, zero-based,
end excluded, negative from the end. `row.Col` is a cell, `table.Col` the list of a whole column.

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
- `rows` makes a table; every row has as many cells as there are columns.
- `table` takes the **first** matching row. A document's own table hides an external one of the same
  name.
- `let` may reuse a name; the new value holds from there on, and the last one is the result. The one
  intended use is refining a field: `let l = first(l, z.L)`. Repeating a `field`, or a `field` over
  a `let`, runs today but has no use.

## 7. Constraints and messages

| Rule | Written as | When violated |
|---|---|---|
| required | a field without default and `?` | refusal "<label> missing" |
| kind | `length angle count` want a finite number, `text` a text | refusal naming the label |
| offered values | `choice(...)` | refusal naming label and value |
| between values | `check cond : "..."` | refusal with exactly this message |
| advice | `warn cond : "..."` | message collected, the run goes on |

`cond` states what must **hold**. A rule for one case only is written as an implication: `check not
tapered or a > 5 : "..."`. Put `none` tests first. A rule sees the values as of its line, so a rule
on a refined value stands after the `let`. The first failing `check` ends the run; order rules from
cause to effect.

A `count` must be whole. Any of the three may be 0 or negative: a text needs its own `check`.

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

Ordered by expected use. The conformance cases with status `proposed` show 9.1 and 9.2.

**9.1 Ranges**, spelled as in Partdown: `field l: length = 100 in 1..2000 "Length"`. Inclusive;
either end may be left out; `in >0..` excludes the end. Checked for defaults and inputs, reported by
`fields`. No implicit range: a length may be 0 or negative unless the text
says otherwise. A default with `in`, `if` or a comparison stands in parentheses.

```ebnf
field = "field" name ":" type ["?"] ["=" sum] ["in" range] [string] [when] ;
range = [ [">"] expr ] ".." [ ["<"] expr ] ;
when  = "when" expr ;
```

**9.2 Composite keys and dependent choices.** `table z = f[DN: dn, PN: pn]` needs every key to
match. In an expression `f[DN: dn]` is the table of **all** matching rows, `f[DN: dn].PN` their
column, so `field pn: choice(f[DN: dn].PN)` narrows by an earlier field. Brackets on a table always
select; slices are for text and lists only. `fields(text, inputs, table)` then evaluates the block
with the inputs so far: checks do not run, a required field left empty is `none`, and what cannot be
computed from it is `none`. A value no longer offered is a refusal that lists what is. The host
function becomes `rows(name, {column: value, ...})` and `columns(name)`. A key of the wrong kind is a
TextError, not a silent `none`.

**9.3 Conditional fields.** `field ring: text? "Ring" when facing == "rtj"`. While the condition is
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

`conformance/*.part`; the first line of each states status, inputs and expectation. `python
conformance/run.py` runs each in its own process with time and memory
limits, and fails if a `today` case breaks or a `defect` or `proposed` case starts to pass (then
change its status).
