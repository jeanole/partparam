# Open questions

Where the language could still go either way. Each question says how it is today,
so that there is something to disagree with.

## 1. Which values go into the part?

- *Today:* the names decide. `--for` reads the `param` names of the Partdown file
  and takes the values of the same name. A `param` without a value keeps its
  default, with a note.
- *Alternative:* the text lists what it hands over, for instance
  `give bore, outer, l`. A misspelt name would then be an error.
- *Against:* one more statement, and the list repeats the file.

## 2. Where do large tables live?

- *Today:* in the text (`rows`), or outside as JSON or a function of the host.
- *For more:* a CSV file is easier to edit.
- *Against:* kinds have to be guessed: is `10` a number or a name?

## 3. Units

- *Today:* none. Numbers are mm and degrees, as Partdown reads bare numbers.
- *Alternative:* `6 mm`, `30 deg`, as Partdown allows.
- *Question:* does it prevent mistakes, or only add writing?

## 4. Fields that appear only sometimes

- *Today:* every field is always asked. A rule can only ignore it.
- *Proposed:* `field ring: text? "Ring" when facing == "groove"`
  ([9.3](../SPEC.md#9-proposed)).

## 5. Text made from values

- *Today:* a designation such as `Sleeve 25 x 35` needs a detour, `join(" x ",
  [dn, l])`, or a text cell of `add`; numbers do not turn into text by themselves.
- *Proposed:* `let spec = text("Sleeve {dn} x {l:g}")`.
- *Question:* who reads it? A Partdown parameter cannot be a text.

## 6. Should PartParam know the ranges of the part?

`param l: length = 30 in 10..200` states a range that `field l` states again.

- *Today:* both are written by hand; PartUp refuses what its own range excludes.
- *Alternative:* `--for` compares them and reports a difference.

## 7. A version line

- *Today:* a text does not say for which version it was written.
- *Proposed:* a first line `partparam 1`, as Partdown has `partdown 2`.

## 8. How do rows get into the part?

`each` and `add` give a table of holes, but a Partdown `param` is one number and
Partdown has no loop over a table.

- *Today:* `--for` refuses a table. The application PartParam comes from writes the
  repeated lines into the Partdown file before it builds it.
- *Alternative:* `--for` could hand over `bores_1_x`, `bores_2_x`, …, for a part with a
  fixed number of holes.
- *Question:* or should Partdown learn to repeat?

## 9. Two kinds of rules

Some rules hold for every such part ("the wall is at least 2 mm"), others only
help to choose a size ("our workshop takes 33 mm at this width").

- *Today:* both are `check` and `warn` in one text. Nothing keeps you from writing two
  texts, one that proposes the inputs of the other.
- *Alternative:* two blocks, `check { … }` and `build { … }`. The application PartParam
  comes from tries this. A finished part then keeps its numbers and the first kind only.
