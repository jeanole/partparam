# Tour

From one input to a part in several sizes, in six steps. Each step is a complete
text. Save it as `sleeve.partparam` and run `partparam sleeve.partparam`.

The comments `// -> …` say what a name comes out as. They are only comments; the
tests of this repository hold the examples to them.

## 1. One input

A `field` is something a person fills in. It has a type, and mostly a default, a
range and a label.

```partparam
field bore: length = 20 in 5..200 "Bore (mm)"     // -> 20
```

`--set bore=30` changes it. `--set bore=3` does not fit the range:

```partparam
// with bore = 3
field bore: length = 20 in 5..200 "Bore (mm)"
// refused: Bore (mm): 3 is not possible, allowed is at least 5 and at most 200.
```

## 2. A formula

`let` computes a value from the ones above it.

```partparam
field bore: length = 20 in 5..200 "Bore (mm)"
field wall: length = 7 in 1..50 "Wall (mm)"
let outer = bore + 2 * wall                       // -> 34
let collar = outer + (8 if bore < 32 else 12)     // -> 42
```

## 3. A table

Nobody chooses bore and wall freely if the sizes are fixed. `rows` holds them, a
`choice` offers one column, and `table` takes the row that fits.

```partparam
// with dn = 25
rows sizes (DN, Bore, Outer) =
  [20, 20, 34],
  [25, 25, 40],
  [32, 32, 50]
field dn: choice(sizes.DN) = 20 "Nominal size"
table row = sizes[DN: dn]
let bore = row.Bore                               // -> 25
let outer = row.Outer                             // -> 40
let collar = outer + (8 if dn < 32 else 12)       // -> 48
```

## 4. A value from the table that may be changed

A `?` lets a field stay empty. `first` takes what was entered, else the table.

```partparam
rows sizes (DN, Bore, Outer, L) =
  [20, 20, 34, 30],
  [25, 25, 40, 35]
field dn: choice(sizes.DN) = 25 "Nominal size"
field l: length? in 10..200 "Length (mm)"         // -> 35
table row = sizes[DN: dn]
let l = first(l, row.L)                           // -> 35
```

## 5. A rule

`check` states what must hold, and what to say if it does not. `warn` says it
and goes on.

```partparam
// with l = 11
rows sizes (DN, Bore, Outer, L) =
  [20, 20, 34, 30],
  [25, 25, 40, 35]
field dn: choice(sizes.DN) = 20 "Nominal size"
field l: length? in 10..200 "Length (mm)"
field b: length = 6 in 2..20 "Collar thickness (mm)"
table row = sizes[DN: dn]
let l = first(l, row.L)
check b < l / 2 : "A collar of {b:g} mm is too thick for a length of {l:g} mm."
// refused: A collar of 6 mm is too thick for a length of 11 mm.
```

## 6. A choice that depends on another

Not every size comes in every series. `sizes[DN: dn].Series` offers only those
that exist for the size chosen.

```partparam
// with dn = 32
rows sizes (DN, Series, Bore, Outer) =
  [25, "light", 25, 32],
  [25, "heavy", 25, 40],
  [32, "heavy", 32, 50]
field dn: choice(sizes.DN) = 25 "Nominal size"
field series: choice(sizes[DN: dn].Series) = "heavy" "Series"   // -> "heavy"
table row = sizes[DN: dn, Series: series]
let outer = row.Outer                                           // -> 50
```

Put together, this is [`examples/sleeve.partparam`](../examples/sleeve.partparam).

## The part

The shape is an ordinary Partdown file with its own parameters and defaults,
[`examples/sleeve.part`](../examples/sleeve.part):

```partdown
partdown 2
part "Sleeve" {
  param bore: length = 20 in 5..200 "Bore"
  param outer: length = 34 in 8..250 "Outer diameter"
  param collar: length = 42 in 10..300 "Collar diameter"
  param l: length = 30 in 10..200 "Length"
  param b: length = 6 in 2..20 "Collar thickness"

  sketch plan on xy { ring = circle(d: outer) - circle(d: bore) }
  sleeve = extrude(plan, l)
  sketch foot on xy { ring = circle(d: collar) - circle(d: bore) }
  rim = extrude(foot, b)

  check size.z <= 200 mm
  check min_wall >= 2 mm
}
```

`partparam … --for sleeve.part` hands over the values that have the name of a
`param`. This builds all three sizes:

```sh
for dn in 20 25 32; do
  partup build examples/sleeve.part -o sleeve-$dn.step \
    $(partparam examples/sleeve.partparam --set dn=$dn --for examples/sleeve.part)
done
```

```text
Wrote sleeve-20.step
Wrote sleeve-25.step
Wrote sleeve-32.step
```

Next: the [reference](reference.md), statement by statement.
