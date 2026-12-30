# partparam

Inputs, tables, formulas and rules of a parametric part as **text** instead
of code. The result is a set of named values, plus warnings, or a refusal
that says why.

```
rows sizes (DN, d, D, L) = [15, 21.6, 30, 25], [20, 27.2, 36, 30]
field dn: choice(sizes.DN) = 20 "Nominal size"
field l: length? in >0..500 "Length (mm)"
table row = sizes[DN: dn]
let l = first(l, row.L)
let wall = (row.D - row.d) / 2
check wall > 0 : "The bore of DN {dn} is too large."
warn wall >= 4 : "The wall is only {wall:g} mm."
```

```python
import partparam

values, warnings = partparam.auswerten(text, {"dn": 15})
fields = partparam.felder(text, eingaben={"dn": 15})   # what a form has to ask for
```

It is one of three layers, each knowing only the one before it:

1. **PartParam** – inputs become values (this repository)
2. the shape, e.g. as Partdown
3. **PartDim** – the dimensioned drawing of that shape

A choice may depend on an earlier field: `field pn: choice(f[DN: dn].PN) = 16`.

Tables from outside come in through a function `tabelle(name)` that returns the
rows as dicts; the package itself reads no file and no
database and needs only the Python standard library. Expressions are walked
over a whitelist, never passed to `eval`.

The language is defined in `SPEC.md`; `conformance/` holds the cases an
interpreter has to meet (`python conformance/run.py`). A full example is `examples/sleeve.partparam`. Early state: the language may
still change, and messages and function names are German for now.

```bash
python -m pytest
```

## Licence

Apache-2.0, see [`LICENSE`](LICENSE).
