"""Resolve a PartParam text on the command line.

Without --for it lists all values. With --for it prints the values that a
Partdown part takes as parameters, as options for partup:

    partup build sleeve.part $(partparam sleeve.partparam --for sleeve.part)

Exit code 0, or 1 with the reason on stderr.
"""
import argparse
import json
import math
import re
import sys

import partparam_en as pp

# Printed by --for instead of options when there are no values. No program
# knows it, so "partup build x $(partparam ...)" fails instead of building
# the default size.
REFUSED = "--partparam-refused"


def number(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) \
        and math.isfinite(x)


def inputs(given: list, types: dict) -> dict:
    """``NAME=VALUE`` as inputs: a number where the field takes one; an
    empty value is not given."""
    out = {}
    for s in given:
        name, value = s.split("=", 1)
        if types.get(name) in ("length", "angle", "count") and re.fullmatch(
                r"[+-]?\d+(\.\d+)?([eE][+-]?\d+)?", value, re.A):
            value = float(value)
        if value != "":
            out[name] = int(value) if number(value) and value == int(value) \
                else value
    return out


def params(part: str) -> list:
    """The names of the ``param`` declarations of a Partdown file."""
    bare = re.sub(r'"(?:\\.|[^"\\\n])*"|//[^\n]*', " ", part)
    return re.findall(r"\bparam\s+([A-Za-z_]\w*)\s*[:=]", bare, re.A)


def for_part(values: dict, path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        names = params(f.read())
    out = {n: values[n] for n in names if n in values}
    if not out:
        raise pp.Refusal(f"{path} has no param named like a value.")
    for n, v in out.items():
        if not number(v):
            raise pp.Refusal(f"{path} takes '{n}', and that is {show(v)}, "
                             "not a number.")
    for n in names:
        if n not in values:
            print(f"note: '{n}' has no value here, {path} keeps its default",
                  file=sys.stderr)
    return out


def show(v) -> str:
    if v is None or isinstance(v, bool):
        return {None: "none", True: "true", False: "false"}[v]
    if isinstance(v, str):
        return f'"{v}"'
    if isinstance(v, dict):
        return ", ".join(f"{k} {show(x)}" for k, x in v.items())
    if isinstance(v, list) and v and isinstance(v[0], dict):
        return f"{len(v)} rows"
    if isinstance(v, list):
        return "[" + ", ".join(map(show, v)) + "]"
    # all digits: this is also what partup gets
    return str(int(v)) if v == int(v) else repr(v)


def show_field(f: dict) -> str:
    out = f"{f['name']}: {f['type']}{'?' if f['optional'] else ''}"
    if "columns" in f:
        out += f"({', '.join(map(show_field, f['columns']))})"
    if f["default"] is not None:
        out += f" = {show(f['default'])}"
    if "options" in f:
        out += " of " + (", ".join(map(show, f["options"])) or "nothing")
    if r := f.get("range"):
        lo, hi = ("" if r[k] is None else show(r[k]) for k in ("min", "max"))
        out += (f" in {'>' * r['min_excluded']}{lo}.."
                f"{'<' * r['max_excluded']}{hi}")
    return f'{out} "{f["label"]}"'


def run(a) -> None:
    with open(a.file, encoding="utf-8") as f:
        text = f.read()
    table = None
    if a.tables:
        with open(a.tables, encoding="utf-8") as f:
            table = json.load(f).__getitem__
    types = {f["name"]: f["type"] for f in pp.fields(text, None, table)}
    given = inputs(a.set, types)
    if a.fields:
        out = pp.fields(text, given, table)
        print(json.dumps(out, ensure_ascii=False) if a.json
              else "\n".join(map(show_field, out)))
        return
    values, warnings = pp.resolve(text, given, table)
    if a.part:
        values = for_part(values, a.part)
    if a.json:
        print(json.dumps({"values": values, "warnings": warnings},
                         ensure_ascii=False))
        return
    for w in warnings:
        print("warning:", w, file=sys.stderr)
    if a.part:
        print("\n".join(f"--set={n}={show(v)}" for n, v in values.items()))
        return
    width = max(map(len, values), default=0)
    for n, v in values.items():
        print(f"{n:<{width}}  {show(v)}")


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    try:
        return command(argv)
    except SystemExit as e:             # a wrong option
        if e.code and any(x.split("=")[0] == "--for" for x in argv):
            print(REFUSED)
        raise


def command(argv: list) -> int:
    ap = argparse.ArgumentParser(
        prog="partparam", description=__doc__, allow_abbrev=False,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", help="the PartParam text")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE",
                    help="an input; may be repeated")
    ap.add_argument("--for", dest="part", metavar="PART",
                    help="only what this Partdown file declares as param, "
                         "as --set options for partup")
    ap.add_argument("--fields", action="store_true",
                    help="list the inputs instead of the values")
    ap.add_argument("--tables", metavar="JSON",
                    help='tables from outside: {"name": [{"Column": 1}, ...]}')
    ap.add_argument("--json", action="store_true", help="print JSON")
    a = ap.parse_args(argv)
    if bad := [s for s in a.set if "=" not in s]:
        ap.error(f"--set needs NAME=VALUE, not {bad[0]!r}")
    if a.part and a.fields:
        ap.error("--for and --fields exclude each other")
    try:
        run(a)
        return 0
    except (OSError, UnicodeDecodeError, json.JSONDecodeError,
            pp.PartParamError) as e:
        if a.json:
            print(json.dumps({"error": {
                "kind": "refusal" if isinstance(e, pp.Refusal) else
                        "text" if isinstance(e, pp.TextError) else "file",
                "line": getattr(e, "line", None), "message": str(e)}},
                ensure_ascii=False))
        elif a.part:
            print(REFUSED)
        print(e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
